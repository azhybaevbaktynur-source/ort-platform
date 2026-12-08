"""Bundle discovery, image resolution and manifest checks (copy of the frozen bundle_service logic).

Pure: reads from a SafeZip, returns ParsedBundle objects and collects issues. No DB, no storage.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import posixpath
import re
from typing import Any, Optional

from app.core.config import settings
from app.lms.core.types import SUPPORTED_LANGUAGES

from .ort_csv import BUNDLE_COLUMNS, decode_bytes, parse_row, read_records
from .parsed import Issues, ParsedBundle, ParsedImage, ParsedPassage
from .schemas import ImportOptions
from .zipsafe import BundleError, SafeZip

BUNDLE_FORMAT = "ort-question-bundle"
BUNDLE_FORMAT_VERSION = 1
MAX_IMAGE_BYTES = 10 * 1024 * 1024
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".gif")
ACCEPTED_FORMATS = {"PNG", "JPEG", "WEBP", "GIF"}


def join(root: str, rel: str) -> Optional[str]:
    rel = (rel or "").replace("\\", "/").strip("/")
    joined = posixpath.normpath(posixpath.join(root, rel)) if root else posixpath.normpath(rel)
    if joined in (".", "") or joined.startswith("../") or joined == "..":
        return None
    return joined


def display_root(root: str) -> str:
    return root + "/" if root else "/"


def csv_header(data: bytes) -> Optional[list[str]]:
    """Header of a (possibly truncated) CSV prefix; only the first record is read."""
    try:
        text = data.decode("utf-8-sig", errors="ignore")
    except Exception:
        return None
    try:
        return next(csv.reader(io.StringIO(text, newline="")), None)
    except csv.Error:
        return None


def image_base_name(value: str) -> str:
    value = value.split("?", 1)[0].split("#", 1)[0]
    return re.split(r"[\\/]", value.strip())[-1].strip()


def is_external_image(value: str) -> bool:
    return bool(re.match(r"^https?://", value, re.IGNORECASE)) or value.startswith("/uploads/")


# ----- diagnostic (D2) --------------------------------------------------------------------------

DIAGNOSTIC_KIND = "diagnostic"
DIAGNOSTIC_FORM_MAX = 99


def manifest_test_title(manifest: dict, issues: Issues, bd: str, path: str):
    """Session A4: the optional manifest `title` ({lang: student title}) of the test an import fills; None when
    absent, False after an error (`manifest_title_invalid`)."""
    value = manifest.get("title")
    if value is None:
        return None
    if not (isinstance(value, dict) and value and all(
            k in SUPPORTED_LANGUAGES and isinstance(v, str) and v.strip() and len(v.strip()) <= 200
            for k, v in value.items())):
        issues.error("manifest_title_invalid", "manifest.json title must be an object {language: title} with "
                     "non-empty titles of at most 200 characters.", bundle=bd, file=path)
        return False
    return {k: v.strip() for k, v in value.items()}


def diagnostic_of(manifest: dict, issues: Issues, bd: str, path: str):
    """None for an ordinary bundle; {"form", "assessments", "titles"} for `kind: diagnostic`; False after an error.
    `assessments` ({part: stored assessment id}) makes a re-upload replace those blocks; `titles` ({part: title})
    names the blocks (staff-facing; the student UI names a block by its part)."""
    kind = manifest.get("kind")
    if kind in (None, "", "questions"):
        return None
    if kind != DIAGNOSTIC_KIND:
        issues.error("manifest_invalid", f"manifest.json kind must be '{DIAGNOSTIC_KIND}' (got {str(kind)[:40]!r}).",
                     bundle=bd, file=path)
        return False
    form = manifest.get("form")
    if not isinstance(form, int) or isinstance(form, bool) or not 1 <= form <= DIAGNOSTIC_FORM_MAX:
        issues.error("diagnostic_form_invalid", f"manifest.json form must be a whole number 1..{DIAGNOSTIC_FORM_MAX}.",
                     bundle=bd, file=path, params={"max": DIAGNOSTIC_FORM_MAX})
        return False
    out: dict = {"form": form, "assessments": {}, "titles": {}}
    for name in ("assessments", "titles"):
        value = manifest.get(name)
        if value is None:
            continue
        if not isinstance(value, dict) or len(value) > 20 or not all(
                isinstance(k, str) and isinstance(v, str) and 0 < len(v.strip()) <= 200 for k, v in value.items()):
            issues.error("manifest_invalid", f"manifest.json {name} must map a part key to a string.",
                         bundle=bd, file=path)
            return False
        out[name] = {k.strip(): v.strip() for k, v in value.items()}
    return out


def _cell(value: Any) -> str:
    if value is None or isinstance(value, bool):
        return ""
    return str(value) if isinstance(value, (str, int, float)) else ""


def read_jsonl(text: str, cap: int, issues: Issues, ctx: dict) -> tuple[list[dict], bool]:
    """Non-blank lines as JSON objects (the studio's quiz JSONL: the 15 columns plus `diag_topic_id`, `slot`,
    `q_num`). Returns (rows, truncated); a line that is not an object is an error on that row."""
    rows: list[dict] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        if len(rows) >= cap:
            return rows, True
        try:
            obj = json.loads(line)
        except (ValueError, RecursionError):
            obj = None
        if not isinstance(obj, dict):
            issues.error("jsonl_invalid", "This line is not a JSON object.", row=len(rows) + 1, **ctx)
            obj = {}
        rows.append(obj)
    return rows, False


# ----- discovery ------------------------------------------------------------------------------

def find_bundles(zf: SafeZip, issues: Issues, opts: ImportOptions) -> list[tuple[ParsedBundle, Optional[dict]]]:
    found: list[tuple[ParsedBundle, Optional[dict]]] = []
    for path in sorted(p for p in zf.entries if posixpath.basename(p) == "manifest.json"):
        root = posixpath.dirname(path)
        bd = display_root(root)
        if zf.entries[path].file_size > settings.IMPORT_MAX_MANIFEST_BYTES:
            issues.error("manifest_invalid", "manifest.json is too large.", bundle=bd, file=path,
                         params={"limit_mb": settings.IMPORT_MAX_MANIFEST_BYTES // (1024 * 1024)})
            continue
        try:
            manifest = json.loads(decode_bytes(zf.read(path), lenient=False) or "")
        except (ValueError, TypeError, RecursionError):
            issues.error("manifest_invalid_json", "manifest.json is not valid JSON.", bundle=bd, file=path)
            continue
        finally:
            zf.drop(path)
        if not isinstance(manifest, dict) or manifest.get("format") != BUNDLE_FORMAT:
            continue
        version = manifest.get("format_version")
        if not isinstance(version, int) or isinstance(version, bool) or version < 1:
            issues.error("manifest_invalid", "manifest.json has no valid format_version.", bundle=bd, file=path)
            continue
        if version > BUNDLE_FORMAT_VERSION:
            issues.error("manifest_version_unsupported",
                         f"Bundle format_version {version} is newer than this platform supports "
                         f"(max {BUNDLE_FORMAT_VERSION}). Update the platform or re-export the bundle.",
                         bundle=bd, file=path, params={"version": version, "supported": BUNDLE_FORMAT_VERSION})
            continue
        if isinstance(manifest.get("questions"), list) and len(manifest["questions"]) > settings.IMPORT_MAX_ROWS:
            issues.too_many_rows(bundle=bd, file=path)
            continue
        source_id = manifest.get("source_id")
        if not isinstance(source_id, str) or not source_id.strip():
            issues.error("manifest_invalid", "manifest.json has no source_id.", bundle=bd, file=path)
            continue
        language = manifest.get("language")
        if language is None:
            language = opts.language
        if language not in SUPPORTED_LANGUAGES:
            issues.error("manifest_language_invalid",
                         f"manifest.json language must be one of {list(SUPPORTED_LANGUAGES)} (got {language!r}).",
                         bundle=bd, file=path, params={"language": language})
            continue
        if opts.allowed_languages is not None and language not in opts.allowed_languages:
            issues.error("language_not_in_course", f"Language '{language}' is not enabled for this course.",
                         bundle=bd, file=path, params={"language": language})
            continue
        # --- D2 begin --- (DIAGNOSTIC_ONBOARDING_DESIGN C.3: `kind: diagnostic`, `form`; JSONL rows only there)
        diagnostic = diagnostic_of(manifest, issues, bd, path)
        if diagnostic is False:
            continue
        default_q = "questions.csv"
        if diagnostic is not None and not manifest.get("questions_file") and join(root, "questions.jsonl") in zf.entries:
            default_q = "questions.jsonl"
        qname = manifest.get("questions_file") or default_q
        if not isinstance(qname, str):
            issues.error("manifest_invalid", "manifest.json questions_file must be a path.", bundle=bd, file=path)
            continue
        if qname.lower().endswith(".jsonl") and diagnostic is None:
            issues.error("questions_file_unsupported", "A JSONL questions file is accepted only in a diagnostic bundle "
                         "(manifest kind: diagnostic).", bundle=bd, file=path)
            continue
        qpath = join(root, qname)
        # --- D2 end ---
        if not qpath or qpath not in zf.entries:
            issues.error("questions_file_missing",
                         f"Questions file '{manifest.get('questions_file') or 'questions.csv'}' named in manifest.json was not found.",
                         bundle=bd, file=path)
            continue
        test_title = manifest_test_title(manifest, issues, bd, path)  # session A4
        if test_title is False:
            continue
        found.append((ParsedBundle(root=root, has_manifest=True, source_id=source_id.strip(), language=language,
                                   questions_path=qpath, title=source_id.strip(), diagnostic=diagnostic,
                                   test_title=test_title), manifest))

    if found or issues.errors:
        seen: dict[str, str] = {}
        for b, _ in found:
            if b.source_id in seen:
                issues.error("duplicate_source_id",
                             f"Two bundles in this zip have the same source_id '{b.source_id}' "
                             f"({display_root(seen[b.source_id])} and {display_root(b.root)}).",
                             bundle=display_root(b.root), params={"source_id": b.source_id})
            seen[b.source_id] = b.root
        return found

    # Fallback: every folder with a CSV whose header is exactly the 15 columns.
    by_folder: dict[str, list[str]] = {}
    for path in sorted(zf.entries):
        if path.lower().endswith(".csv") and csv_header(zf.read_prefix(path, 64 * 1024)) == BUNDLE_COLUMNS:
            by_folder.setdefault(posixpath.dirname(path), []).append(path)
    for root, paths in by_folder.items():
        if len(paths) > 1:
            issues.error("multiple_question_csvs",
                         f"Folder {display_root(root)} has several question CSVs ({', '.join(paths)}); keep one per folder or add manifest.json.",
                         bundle=display_root(root), params={"files": paths})
            continue
        if opts.allowed_languages is not None and opts.language not in opts.allowed_languages:
            issues.error("language_not_in_course", f"Language '{opts.language}' is not enabled for this course.",
                         bundle=display_root(root), params={"language": opts.language})
            continue
        stem = posixpath.splitext(posixpath.basename(paths[0]))[0]
        found.append((ParsedBundle(root=root, has_manifest=False, source_id=None, language=opts.language,
                                   questions_path=paths[0], title=posixpath.basename(root) or stem), None))
    if not found and not issues.errors:
        issues.error("no_bundle_found", "no questions.csv / manifest.json found")
    return found


# ----- images ---------------------------------------------------------------------------------

def check_image(zf: SafeZip, path: str, manifest_images: dict[str, dict], issues: Issues, ctx: dict[str, Any],
                cache: dict[str, Optional[ParsedImage]]) -> Optional[ParsedImage]:
    """sha256 is checked against the manifest on the ORIGINAL bytes; then format and pixel cap from the header."""
    if path in cache:
        return cache[path]
    info = zf.entries[path]
    result: Optional[ParsedImage] = None
    if info.file_size > MAX_IMAGE_BYTES:
        issues.error("image_too_large", f"Image '{path}' is larger than {MAX_IMAGE_BYTES // (1024 * 1024)} MB.",
                     file=path, params={"limit_mb": MAX_IMAGE_BYTES // (1024 * 1024)}, **ctx)
    else:
        content = zf.read(path)
        zf.drop(path)
        sha = hashlib.sha256(content).hexdigest()
        expected = (manifest_images.get(posixpath.basename(path)) or {}).get("sha256")
        if expected and str(expected).lower() != sha:
            issues.error("image_sha_mismatch",
                         f"Image '{path}' does not match the sha256 in manifest.json (file changed or damaged).",
                         file=path, **ctx)
        else:
            fmt, w, h = None, 0, 0
            try:
                from PIL import Image
                with Image.open(io.BytesIO(content)) as img:
                    fmt, (w, h) = img.format, img.size
                    if fmt in ACCEPTED_FORMATS and w * h <= settings.ASSET_MAX_PIXELS:
                        img.verify()
            except Exception:
                fmt = None
            if fmt not in ACCEPTED_FORMATS:
                issues.error("image_invalid", f"'{path}' is not a readable PNG, JPEG, GIF or WebP image.", file=path, **ctx)
            elif w * h > settings.ASSET_MAX_PIXELS:
                issues.error("image_too_many_pixels", f"Image '{path}' has more than {settings.ASSET_MAX_PIXELS // 1_000_000} megapixels.",
                             file=path, params={"width": w, "height": h}, **ctx)
            else:
                result = ParsedImage(path=path, source_sha256=sha, content=content, format=fmt, width=w, height=h)
    cache[path] = result
    return result


def resolve_image(zf: SafeZip, root: str, images_dir: Optional[str], base: str, issues: Issues,
                  ctx: dict[str, Any]) -> Optional[str]:
    """images_dir, images/, bundle root, then anywhere (case-insensitive)."""
    dirs: list[str] = []
    if images_dir:
        d = join(root, images_dir)
        if d:
            dirs.append(d)
    d = join(root, "images")
    if d and d not in dirs:
        dirs.append(d)
    for d in dirs:
        if f"{d}/{base}" in zf.entries:
            return f"{d}/{base}"
    at_root = f"{root}/{base}" if root else base
    if at_root in zf.entries:
        return at_root
    matches = zf.files_named(base)
    if not matches:
        issues.error("image_missing", f"Image file '{base}' was not found in the zip.",
                     column="image_url", params={"image": base}, **ctx)
        return None
    if len(matches) > 1:
        digests = set()
        for m in matches:
            if zf.entries[m].file_size <= MAX_IMAGE_BYTES:
                digests.add(hashlib.sha256(zf.read(m)).hexdigest())
                zf.drop(m)
        if len(digests) > 1:
            issues.error("image_ambiguous", f"Several different files are named '{base}' ({', '.join(matches)}).",
                         column="image_url", params={"image": base, "files": matches}, **ctx)
            return None
    return matches[0]


# ----- parsing --------------------------------------------------------------------------------

def parse_bundle(zf: SafeZip, bundle: ParsedBundle, manifest: Optional[dict], issues: Issues, opts: ImportOptions,
                 used_images: set[str], image_cache: dict[str, Optional[ParsedImage]], row_limit: Optional[int] = None) -> bool:
    """Returns False when the upload-wide row limit was hit (the caller stops)."""
    broot = display_root(bundle.root)
    qfile = bundle.questions_path
    if zf.entries[qfile].file_size > settings.IMPORT_MAX_CSV_BYTES:
        mb = settings.IMPORT_MAX_CSV_BYTES // (1024 * 1024)
        issues.error("csv_too_large", f"The questions CSV is larger than {mb} MB.", bundle=broot, file=qfile,
                     params={"limit_mb": mb})
        return True
    text = decode_bytes(zf.read(qfile), lenient=False)
    zf.drop(qfile)
    if text is None:
        issues.error("csv_not_utf8", "The questions CSV is not UTF-8 text.", bundle=broot, file=qfile)
        return True
    limit = settings.IMPORT_MAX_ROWS if row_limit is None else row_limit
    # D2: a diagnostic bundle may ship the studio's quiz JSONL (one object per line) instead of the CSV
    jsonl = bundle.diagnostic is not None and qfile.lower().endswith(".jsonl")
    if jsonl:
        data_rows, truncated = read_jsonl(text, limit, issues, {"bundle": broot, "file": qfile})
        header = BUNDLE_COLUMNS
    else:
        try:
            header, data_rows, truncated = read_records(text, limit, plain=False)
        except csv.Error as e:
            issues.error("csv_unreadable", f"The questions CSV could not be parsed ({e}).", bundle=broot, file=qfile)
            return True
    del text
    if header != BUNDLE_COLUMNS:
        got = [str(c)[:40] for c in (header or [])[:20]]
        issues.error("csv_header_mismatch", "The questions CSV header must be exactly: " + ",".join(BUNDLE_COLUMNS),
                     bundle=broot, file=qfile, params={"expected": BUNDLE_COLUMNS, "got": got})
        return True
    if truncated:
        issues.too_many_rows(bundle=broot, file=qfile)
        return False

    m_questions: dict[int, dict] = {}
    m_images: dict[str, dict] = {}
    images_dir: Optional[str] = None
    if manifest is not None:
        images_dir = manifest.get("images_dir") or "images"
        for img in manifest.get("images") or []:
            if isinstance(img, dict) and img.get("file"):
                m_images[str(img["file"])] = img
        for pos, mq in enumerate(manifest.get("questions") or [], start=1):
            if isinstance(mq, dict):
                m_questions[mq.get("row") if isinstance(mq.get("row"), int) else pos] = mq
        if (not jsonl or "question_count" in manifest) and manifest.get("question_count") != len(data_rows):
            issues.error("manifest_count_mismatch",
                         f"manifest.json says {manifest.get('question_count')} questions, the CSV has {len(data_rows)}.",
                         bundle=broot, file=qfile, params={"expected": manifest.get("question_count"), "got": len(data_rows)})

    seen_external: dict[str, int] = {}
    passage_index: dict[str, ParsedPassage] = {}
    for n, record in enumerate(data_rows, start=1):
        ctx = {"bundle": broot, "row": n}
        obj: Optional[dict] = None
        if jsonl:  # D2
            obj = record
            raw = {c: _cell(obj.get(c)) for c in BUNDLE_COLUMNS}
        else:
            if len(record) != len(BUNDLE_COLUMNS):
                issues.error("csv_field_count", f"Row has {len(record)} fields, expected {len(BUNDLE_COLUMNS)}.",
                             file=qfile, params={"got": len(record)}, **ctx)
                continue
            raw = dict(zip(BUNDLE_COLUMNS, record))
        # D2: a diagnostic bundle is always the ORT format (its parts are the profile's ORT sections)
        item, row_errors, image_value = parse_row(raw, n, bundle.language, opts.ort or bundle.diagnostic is not None)
        for err in row_errors:
            issues.add_error(err.model_copy(update={"bundle": broot, "file": qfile}))

        ext_id: Optional[str] = None
        if jsonl and not m_questions:  # D2: the row carries its own stable id (`slot`, else `external_id`)
            ref = _cell(obj.get("slot")).strip()
            eid = f"{bundle.source_id}:{ref}" if ref else _cell(obj.get("external_id")).strip()
            if not eid:
                issues.error("diagnostic_slot_missing", "The row has no slot (its stable id).", file=qfile, column="slot",
                             **ctx)
            elif len(eid) > 190:  # the passage ref adds "#passage" (200 max)
                issues.error("diagnostic_slot_missing", "The row's slot is too long.", file=qfile, column="slot", **ctx)
            elif eid in seen_external:
                issues.error("duplicate_external_id", f"external_id '{eid}' is used by rows {seen_external[eid]} and {n}.",
                             file=qfile, params={"external_id": eid}, **ctx)
            else:
                seen_external[eid] = n
                ext_id = eid
                if item is not None:
                    item.source_ref = eid
                    q_num = _cell(obj.get("q_num")).strip()
                    item.q_num = q_num or None
        elif manifest is not None:
            mq = m_questions.get(n)
            if mq is None:
                issues.error("manifest_row_missing", "manifest.json has no entry for this row.", file=qfile, **ctx)
            else:
                if str(mq.get("section") or "") != raw["section"].strip():
                    issues.error("manifest_section_mismatch",
                                 f"Section '{raw['section']}' does not match manifest.json ('{mq.get('section')}').",
                                 file=qfile, column="section", params={"csv": raw["section"], "manifest": mq.get("section")}, **ctx)
                m_img = mq.get("image") or ""
                if (image_base_name(image_value) if image_value else "") != m_img:
                    issues.error("manifest_image_mismatch",
                                 f"image_url '{image_value}' does not match manifest.json ('{m_img or 'none'}').",
                                 file=qfile, column="image_url", params={"csv": image_value, "manifest": m_img}, **ctx)
                eid = mq.get("external_id")
                if not isinstance(eid, str) or not eid.strip():
                    issues.error("manifest_invalid", "manifest.json entry has no external_id.", file=qfile, **ctx)
                elif eid in seen_external:
                    issues.error("duplicate_external_id", f"external_id '{eid}' is used by rows {seen_external[eid]} and {n}.",
                                 file=qfile, params={"external_id": eid}, **ctx)
                else:
                    seen_external[eid] = n
                    ext_id = eid
                    if item is not None:
                        item.source_ref = eid
                        item.q_num = str(mq.get("q_num")) if mq.get("q_num") is not None else None
                        item.fixed = bool(mq.get("fixed"))
                        sp = mq.get("source_page")
                        item.source_page = sp if isinstance(sp, int) and not isinstance(sp, bool) else None
                        if bundle.diagnostic is not None:  # D2: the CSV form names the topic key in the manifest
                            item.diag_topic = _cell(mq.get("diag_topic_id")).strip() or None
        if item is not None and obj is not None:
            item.diag_topic = _cell(obj.get("diag_topic_id")).strip() or item.diag_topic

        if image_value:
            if is_external_image(image_value):
                issues.error("image_external_url",
                             f"image_url '{image_value}' is an external link; images must be included in the zip.",
                             column="image_url", params={"image": image_value}, file=qfile, **ctx)
            else:
                base = image_base_name(image_value)
                if not base:
                    issues.error("image_missing", f"image_url '{image_value}' has no file name.",
                                 column="image_url", params={"image": image_value}, **ctx)
                else:
                    path = resolve_image(zf, bundle.root, images_dir, base, issues, ctx)
                    if path:
                        used_images.add(path)
                        img = check_image(zf, path, m_images, issues, ctx, image_cache)
                        if img is not None:
                            bundle.images[path] = img
                            if item is not None:
                                item.image = img

        if item is not None:
            if item.passage_key:
                key = item.passage_key
                p = passage_index.get(key)
                if p is None:
                    p = ParsedPassage(key=key, text=key, first_row=n,
                                      source_ref=f"{ext_id}#passage" if ext_id else None)
                    passage_index[key] = p
                    bundle.passages.append(p)
            bundle.items.append(item)
    return True


def parse_zip(data: bytes, opts: ImportOptions, issues: Issues) -> list[ParsedBundle]:
    try:
        zf = SafeZip(data)
        found = find_bundles(zf, issues, opts)
        used: set[str] = set()
        cache: dict[str, Optional[ParsedImage]] = {}
        rows_left = settings.IMPORT_MAX_ROWS
        for bundle, manifest in found:
            ok = parse_bundle(zf, bundle, manifest, issues, opts, used, cache, rows_left)
            rows_left -= len(bundle.items)
            if not ok:
                break
    except BundleError as e:
        issues.error(e.code, e.message, params=e.params)
        return []
    for path in sorted(zf.entries):
        if path.lower().endswith(IMAGE_EXTENSIONS) and path not in used:
            issues.warning("image_unused", f"Image '{path}' is not used by any question.", file=path)
    return [b for b, _ in found]
