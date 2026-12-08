"""The diagnostic bundle import (DIAGNOSTIC_ONBOARDING_DESIGN C.0 (b), C.3, C.8; docs/rules/BUNDLE_FORMAT.md §9).

A zip whose `manifest.json` says `"kind": "diagnostic", "form": N` goes through the ordinary bundle import
(`POST /courses/{exam}/imports[/preview]`, `course:content.manage`) and becomes **one published block per part**
present in it: an assessment with `placement = diagnostic`, `diagnostic_part` = the rows' `section`, `diagnostic_form`
= N, untimed, free navigation, `allowed_attempts = 1`, `results_policy = after_submit`, `show_correct_answers` (keys
only for answered items), `shuffle_choices`, `access_tier = free`, preset none, no quiz assignment (so no gradebook row
and no assignment list ever sees it). Each block's questions live in its own **quiz bank** (`question_banks.assessment_id`
= the block), which keeps them out of every other quiz, practice set and bank list; rows are upserted by
`source_ref` (`<source_id>:<slot>`), and every question gets `topic_id` from its `diag_topic_id` (a topic key), else
from its topic text.

`plan` (preview and commit, before anything is written): one bundle, an exam course whose profile has a diagnostic,
parts known to the profile; 409 `diagnostic_exists` for a (form, part) that has a live block the manifest does not
name in `assessments` (a re-upload names them: the block keeps its id, gets the new items and a new version when the
content changed; attempted students keep their version). It splits the bundle into one bundle per part and computes
the coverage report: per topic the bundle's items vs `diag_items` (warning `diag_under_covered`), rows whose topic
matches nothing (`topic_unmatched`), rows whose topic belongs to another part (`topic_other_part`), and parts with no
block (`part_missing`). Coverage never refuses an import (the plan degrades, C.4)."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Optional

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.lms.assessments.models import Assessment, AssessmentItem, AssessmentSection, AssessmentVersion
from app.lms.content.importers.parsed import ParsedBundle, ParsedUpload
from app.lms.content.importers.schemas import (
    DiagnosticBlockImportOut, DiagnosticCoverageOut, DiagnosticImportOut, ImportOptions,
)
from app.lms.content.models import BankQuestion, QuestionBank
from app.lms.core import clock
from app.lms.core.errors import Conflict
from app.lms.diagnostic.service import PLACEMENT, profile_of
from app.lms.taxonomy.base import ExamProfile
from app.lms.taxonomy.models import TaxonomyTopic
from app.lms.taxonomy.topics import matcher_for

# default title of a block without `titles[part]` in the manifest: «Диагностика: <part name>» in the course language
# (session A4; never the part key; the names come from the exam profile's `Part.titles`)
DEFAULT_TITLE = {"ru": "Диагностика", "ky": "Диагностика", "en": "Diagnostic"}
ROWS_SHOWN = 50


@dataclass
class DiagPlan:
    profile: ExamProfile
    form: int
    language: str
    source_id: str
    titles: dict
    parts: list[str]                                   # parts present, profile order
    bundles: dict[str, ParsedBundle]                   # part -> its bundle
    existing: dict[str, Assessment]                    # part -> live block of this form
    out: DiagnosticImportOut
    blocks: dict[str, Assessment] = field(default_factory=dict)


def _live_blocks(db: Session, course_id, form: int, *, lock: bool = False) -> dict[str, Assessment]:
    stmt = select(Assessment).where(Assessment.course_id == course_id, Assessment.placement == PLACEMENT,
                                    Assessment.diagnostic_form == form, Assessment.deleted_at.is_(None))
    if lock:
        stmt = stmt.order_by(Assessment.id).with_for_update().execution_options(populate_existing=True)
    return {a.diagnostic_part: a for a in db.execute(stmt).scalars()}


def _split(b: ParsedBundle, part: str) -> ParsedBundle:
    items = [it for it in b.items if it.section == part]
    keys = {it.passage_key for it in items if it.passage_key}
    used = {id(it.image) for it in items if it.image is not None}
    return ParsedBundle(
        root=b.root, has_manifest=b.has_manifest, source_id=b.source_id, language=b.language,
        questions_path=b.questions_path, title=f"{b.source_id} · {part}", items=items,
        passages=[p for p in b.passages if p.key in keys],
        images={path: img for path, img in b.images.items() if id(img) in used},
        diagnostic=b.diagnostic, part=part)


def plan(db: Session, course: Any, up: ParsedUpload, opts: ImportOptions) -> Optional[DiagPlan]:
    """Validate a diagnostic upload and split it per part (see the module doc). Errors go to `up.issues` (nothing is
    written); 409 `diagnostic_exists` is raised. Replaces `up.bundles` by the per-part bundles."""
    issues = up.issues
    profile = profile_of(course)
    if profile is None:
        issues.error("diagnostic_not_supported", "This course has no diagnostic (it is not an exam course with a "
                     "diagnostic profile).")
        return None
    if len(up.bundles) != 1:
        issues.error("diagnostic_single_bundle", "A diagnostic upload holds exactly one bundle (one form of one "
                     "language).", params={"bundles": len(up.bundles)})
        return None
    if opts.attach_to_assessment_id or opts.target_bank_id:
        issues.error("diagnostic_options_invalid", "A diagnostic bundle creates its own blocks; attach and target "
                     "bank options are not allowed.")
        return None
    b = up.bundles[0]
    meta = b.diagnostic or {}
    form = int(meta["form"])
    known = set(profile.part_keys)
    for it in b.items:
        if it.section not in known:
            issues.error("diagnostic_part_unknown", f"Section '{it.section}' is not a part of the exam.",
                         row=it.row, column="section", params={"section": it.section, "parts": list(profile.part_keys)})
    if issues.errors:
        return None
    parts = [p for p in profile.part_keys if any(it.section == p for it in b.items)]
    existing = _live_blocks(db, course.id, form)
    named = meta.get("assessments") or {}
    conflicts = []
    for p in parts:
        ex = existing.get(p)
        want = named.get(p)
        if ex is not None and want is None:
            conflicts.append({"part": p, "assessment_id": str(ex.id)})
        elif want is not None and (ex is None or str(ex.id) != want):
            issues.error("diagnostic_assessment_mismatch",
                         f"manifest.json names assessment {want} for part '{p}', which is not this course's live "
                         f"block of form {form}.", params={"part": p, "form": form})
    if conflicts:
        raise Conflict("This form already has blocks; name their ids in manifest.json `assessments` to replace them",
                       code="diagnostic_exists", details={"form": form, "blocks": conflicts})
    if issues.errors:
        return None

    out = _coverage(db, profile, b, parts, existing, issues)
    out.form = form
    bundles = {p: _split(b, p) for p in parts}
    from app.lms.quiz_editor.quiz_banks import live_quiz_bank

    for p, ex in existing.items():  # the preview counts created / updated against the stored block's bank
        if p in bundles:
            bundles[p].fixed_bank = live_quiz_bank(db, ex)
    up.bundles = [bundles[p] for p in parts]
    return DiagPlan(profile=profile, form=form, language=b.language, source_id=b.source_id or "",
                    titles=meta.get("titles") or {}, parts=parts, bundles=bundles, existing=existing, out=out)


def _coverage(db: Session, profile: ExamProfile, b: ParsedBundle, parts: list[str], existing: dict,
              issues) -> DiagnosticImportOut:
    m = matcher_for(db, profile)
    topics = list(db.execute(select(TaxonomyTopic).where(TaxonomyTopic.profile_key == profile.key,
                                                         TaxonomyTopic.archived_at.is_(None))
                             .order_by(TaxonomyTopic.position, TaxonomyTopic.id)).scalars())
    by_id = {t.id: t for t in topics}
    counts: dict = {}
    unmatched: list[int] = []
    unmatched_texts: list[str] = []
    other_part: list[int] = []
    for it in b.items:
        tid = (m.match(it.diag_topic) if it.diag_topic else None) or m.match(it.topic)
        if tid is None:
            unmatched.append(it.row)
            text = (it.diag_topic or it.topic or "")[:80]
            if text not in unmatched_texts and len(unmatched_texts) < 20:
                unmatched_texts.append(text)
            continue
        counts[tid] = counts.get(tid, 0) + 1
        t = by_id.get(tid)
        if t is not None and t.part_key != it.section:
            other_part.append(it.row)
    if unmatched:
        issues.warning("topic_unmatched", f"{len(unmatched)} question(s) match no topic of the list (diag_topic_id "
                       "or topic text); they feed their part only.",
                       params={"count": len(unmatched), "rows": unmatched[:ROWS_SHOWN], "texts": unmatched_texts})
    if other_part:
        issues.warning("topic_other_part", f"{len(other_part)} question(s) sit in a block other than their topic's "
                       "part.", params={"count": len(other_part), "rows": other_part[:ROWS_SHOWN]})
    coverage = []
    for t in topics:
        n = counts.get(t.id, 0)
        coverage.append(DiagnosticCoverageOut(topic_id=str(t.id), key=t.key, part=t.part_key, items=n,
                                              planned=int(t.diag_items)))
        if n < t.diag_items and t.part_key in parts:
            issues.warning("diag_under_covered", f"Topic '{t.key}' has {n} of {t.diag_items} planned questions.",
                           params={"topic": t.key, "items": n, "planned": int(t.diag_items)})
    missing = [p for p in profile.part_keys if p not in parts and p not in existing]
    for p in missing:
        issues.warning("part_missing", f"Part '{p}' has no block in this form.", params={"part": p})
    blocks = [DiagnosticBlockImportOut(part=p, items=sum(1 for it in b.items if it.section == p),
                                       assessment_id=str(existing[p].id) if p in existing else None,
                                       replaces=p in existing) for p in parts]
    return DiagnosticImportOut(form=0, blocks=blocks, coverage=coverage, parts_missing=missing,
                               items_without_topic=len(unmatched))


# ------------------------------------------------------------------ commit

def default_title(profile: ExamProfile, part: str, lang: str) -> str:
    base = DEFAULT_TITLE.get(lang, DEFAULT_TITLE["en"])
    p = next((x for x in profile.parts if x.key == part), None)
    label = p.title(lang) if p is not None else None
    return f"{base}: {label}" if label else base


def _old_default(a: Assessment, part: str) -> bool:
    """A title the importer wrote before session A4 («Диагностика · math_1»): a re-upload replaces it."""
    return any(v == f"{DEFAULT_TITLE.get(k, DEFAULT_TITLE['en'])} · {part}" for k, v in (a.title or {}).items())


def _title(dp: DiagPlan, part: str, course: Any) -> dict:
    """The block title in the bundle language and in the course default language (publish needs both, A4)."""
    t = dp.titles.get(part)
    langs = [dp.language] + ([course.default_language] if course.default_language != dp.language else [])
    return {lang: t[:200] if t else default_title(dp.profile, part, lang) for lang in langs}


def ensure_blocks(db: Session, actor_id: str, course: Any, dp: DiagPlan) -> None:
    """Commit only, before the questions are written: lock or create each block and its quiz bank, and point the
    part's bundle at that bank. Flushes, never commits."""
    from app.lms.quiz_editor.quiz_banks import live_quiz_bank

    locked = _live_blocks(db, course.id, dp.form, lock=True) if dp.existing else {}
    position = None
    for part in dp.parts:
        a = locked.get(part)
        if a is None:
            if position is None:
                position = (db.execute(select(func.max(Assessment.position))
                                       .where(Assessment.course_id == course.id)).scalar() or 0)
            position += 1
            a = Assessment(
                course_id=course.id, created_by_id=actor_id, title=_title(dp, part, course), preset="none",
                languages=[dp.language], status="draft", position=position, navigation="free",
                results_policy="after_submit", show_correct_answers=True, allowed_attempts=1, score_policy="highest",
                shuffle_choices=True, omit_from_total=True, access_tier="free", placement=PLACEMENT,
                diagnostic_part=part, diagnostic_form=dp.form)
            db.add(a)
            db.flush()
            db.add(AssessmentSection(assessment_id=a.id, position=1, key=part, rules={}))
            db.flush()
        elif dp.titles.get(part) or _old_default(a, part):
            a.title = _title(dp, part, course)
        from app.lms.assessments.builder import assign_import_code

        assign_import_code(db, a, f"{dp.source_id}.{part}" if dp.source_id else None)  # session A4
        bank = live_quiz_bank(db, a, for_update=True)
        if bank is None:
            bank = QuestionBank(owner_id=actor_id, course_id=course.id, assessment_id=a.id,
                                title=(dp.titles.get(part) or f"{dp.source_id} · {part}")[:200],
                                default_language=dp.language)
            db.add(bank)
            db.flush()
        dp.bundles[part].fixed_bank = bank
        dp.blocks[part] = a


def _current_question_ids(db: Session, aid: uuid.UUID) -> list:
    rows = db.execute(select(AssessmentItem.id, AssessmentItem.parent_item_id, AssessmentItem.position,
                             AssessmentItem.kind, AssessmentItem.question_id)
                      .where(AssessmentItem.assessment_id == aid)).all()
    children: dict = {}
    for r in rows:
        if r.parent_item_id is not None:
            children.setdefault(r.parent_item_id, []).append(r)
    out = []
    for r in sorted((r for r in rows if r.parent_item_id is None), key=lambda r: r.position):
        if r.kind == "question":
            out.append(r.question_id)
        elif r.kind == "passage":
            out.extend(c.question_id for c in sorted(children.get(r.id, []), key=lambda c: c.position))
    return out


def _publish(db: Session, actor_id: str, course: Any, a: Assessment) -> None:
    """Publish without the quiz-assignment mirror (as practice sets do): a new version only when the content changed;
    an attempt keeps the version it started on."""
    from decimal import Decimal

    from app.lms.assessments import publish as pub
    from app.lms.assessments.snapshot import build_snapshot, canonical_hash

    pub.check_title(course, a)  # session A4
    snap, problems = build_snapshot(db, a, now=clock.now())
    pub._raise_invalid(problems)
    content_hash = canonical_hash(snap)
    cur = db.get(AssessmentVersion, a.published_version_id) if a.published_version_id else None
    now = clock.now()
    if cur is None or cur.content_hash != content_hash:
        a.last_version_no += 1
        v = AssessmentVersion(assessment_id=a.id, kind="published", version_no=a.last_version_no, snapshot=snap,
                              content_hash=content_hash, draft_rev=a.draft_rev, item_count=snap["item_count"],
                              points_possible=Decimal(snap["points_possible"]), created_by_id=actor_id)
        db.add(v)
        db.flush()
        a.published_version_id = v.id
        a.published_at = now
    elif a.published_at is None:
        a.published_at = now
    a.status = "published"
    a.published_draft_rev = a.draft_rev
    db.flush()


def finish(db: Session, actor_id: str, course: Any, dp: DiagPlan, issues, *, write: bool) -> DiagnosticImportOut:
    """Commit: set each block's items to the bundle's questions in file order (passages grouped) when they differ,
    then publish it. Preview: the report only."""
    if not write:
        return dp.out
    from app.lms.assessments import builder

    out_blocks = []
    for part in dp.parts:
        a, sub = dp.blocks[part], dp.bundles[part]
        bank = sub.fixed_bank
        refs = [it.source_ref for it in sub.items if it.source_ref]
        found = {q.source_ref: q for q in db.execute(select(BankQuestion).where(
            BankQuestion.bank_id == bank.id, BankQuestion.source_ref.in_(refs),
            BankQuestion.deleted_at.is_(None))).scalars()} if refs else {}
        ordered = [found[r] for r in refs if r in found]
        if _current_question_ids(db, a.id) != [q.id for q in ordered]:
            db.execute(delete(AssessmentItem).where(AssessmentItem.assessment_id == a.id,
                                                    AssessmentItem.parent_item_id.is_not(None)))
            db.execute(delete(AssessmentItem).where(AssessmentItem.assessment_id == a.id))
            sec = db.execute(select(AssessmentSection).where(AssessmentSection.assessment_id == a.id)
                             .order_by(AssessmentSection.position).limit(1)).scalar_one()
            skipped: list = []
            builder._add_questions(db, a, sec, ordered, skipped, points=None, group_passages=True)
            if skipped:
                issues.warning("diagnostic_items_skipped", f"{len(skipped)} question(s) could not be added to the "
                               f"'{part}' block.", params={"part": part, "count": len(skipped),
                                                            "codes": sorted({s.code for s in skipped})})
            a.draft_rev += 1
        _publish(db, actor_id, course, a)
        out_blocks.append(DiagnosticBlockImportOut(part=part, items=len(ordered), assessment_id=str(a.id),
                                                   replaces=part in dp.existing, version_no=a.last_version_no))
    dp.out.blocks = out_blocks
    return dp.out


__all__ = ["plan", "ensure_blocks", "finish", "DiagPlan"]
