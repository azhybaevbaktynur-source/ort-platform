# ORT question bundles (.zip): format and import

Format of the question bundles produced by **ort-digitizer** and how **ort-platform** imports them. The platform accepts one `.zip` (or a plain CSV); it creates the questions, stores their images and links every image to the right question. It works even if the zip or the folders inside it have been renamed. The import is implemented (Phases 2 and 5).

## 1. Target model (as built in Phases 2 and 5)

This file specifies the bundle format (sections 2-3) and the import behaviour (sections 4-8). The original task list for the old platform is obsolete; the old CSV/`questions` table is gone. Where the text below says "question", "storage" or "transaction", read it with this mapping:

- **Code**: `backend/app/lms/content/importers/` (`bundle.py` zip discovery and manifest, `zipsafe.py` zip-slip and size caps, `ort_csv.py` the 15-column CSV, `parse.py`/`parsed.py`, `rules.py` section rules, `service.py` upsert and image handling, `report.py`). Routes: `POST /courses/{course_id}/imports/preview` (nothing saved) and `POST /courses/{course_id}/imports` (`app/lms/content/import_router.py`).
- **Where questions go**: a teacher's course **question bank** (`question_banks`). Each row is a `bank_questions` row (stable identity, `position`, `q_num`, `section`, `topic`, `difficulty`, `tags`) with an immutable `question_versions` row holding the content (`stem`; `comparison` with `column_a`/`column_b` for `math_1`, `single_choice` with choices A-D or A-E otherwise; `explanation`; image refs). Reading passages become shared `passages`/`passage_versions` (identical text is stored once).
- **Idempotency**: the manifest/`external_id` (`<source_id>:<section>:<q_num>`) is stored as `bank_questions.source_ref`; re-importing the same source updates by `source_ref` (a changed question gets a new version) instead of duplicating. Questions missing from a newer bundle are left alone and reported as a warning.
- **Images**: each image is validated and converted (WebP), de-duplicated by SHA-256 into the `assets` table, and stored through the storage driver (`db`/`local`/`r2`; on R2 under `img/<sha>.webp`, public bucket, served immutably from `R2_PUBLIC_BASE_URL`). Max 2 MiB per image; the R2 free-tier guard can refuse an import with `storage_full`. Identical files share one asset and are written once.
- **Atomicity**: validation covers all bundles first; nothing is saved on any error. Rows and asset records are written in one DB transaction (blobs are content-addressed, so orphaned blobs are harmless).
- **Plain CSV** (`ort_csv.py`) still imports into a bank; a non-`http(s)` `image_url` without a zip is reported as a missing image.

## 2. What ort-digitizer delivers

For every source PDF, ort-digitizer writes `output/<source_id>/` containing two deliverable folders:

```
output/tsoomo19/
├── upload/
│   └── tsoomo19.zip          ← THE ONLY FILE THE PLATFORM RECEIVES
└── review/                   ← for people; never uploaded
    ├── manifest.json         ┐
    ├── questions.csv         ├ identical to the zip contents
    ├── images/…              ┘
    └── review_needed.csv     ← review report (only here, never in the zip)
```

(Other files in `output/<source_id>/` are the digitizer's working files. Ignore them.)

- **`upload/<source_id>.zip`** is what an admin uploads to the platform.
- **`review/`** is for a human reviewer: the same content, unzipped so it can be opened directly,
  plus `review_needed.csv`. That file lists every question whose source had a defect, and for
  each one says what the digitizer fixed (those questions ARE in `questions.csv`) or why it was
  held back (those are NOT in `questions.csv`). The platform does not import `review_needed.csv`.
  If someone zips the `review/` folder by mistake, the importer must still work and must skip
  `review_needed.csv`. Its header is different from the question CSV, so the discovery rule in
  section 5 already ignores it.

Sample for testing: `output/tsoomo19/upload/tsoomo19.zip` in the ort-digitizer repository
(150 questions, 14 images, Russian main test). If you work in another repository, ask the user
to copy that zip and this file into it.

## 3. Inside the zip

```
tsoomo19.zip                  ← file name is arbitrary; never rely on it
├── manifest.json             ← describes everything below (format version 1)
├── questions.csv             ← the 15 platform columns, one row per question
└── images/
    ├── tsoomo19_math_1_q03.png
    └── …
```

Image file names are `<source_id>_<section>_q<NN>.png`: unique per source, always PNG today.
`image_url` in the CSV holds the **bare file name**, not a folder path. This is deliberate: the
importer finds the image by name wherever it sits in the zip, so renamed folders do not break
the links.

Real uploads will not always be this tidy. People rename the zip, re-zip the folder (adding a
wrapper folder), zip on macOS (adding `__MACOSX/` and `._*` files), or put several sources
into one zip. The importer must handle all of these.

### 3.1 questions.csv

- UTF-8 without BOM, comma-separated, RFC 4180 quoting. Fields contain newlines (reading
  passages), commas and quotes, so use a real CSV parser, never line splitting.
- The header is exactly:
  `section,topic,difficulty,stem,column_a,column_b,option_a,option_b,option_c,option_d,option_e,correct_option,passage_text,image_url,explanation`
- One row is one question. Row order is the official test order.

| Column | Content |
|---|---|
| `section` | `math_1`, `math_2`, `analogies`, `reading`, `grammar`, or a subject test: `biology`, `chemistry`, `physics`, `math_subject`, `history`, `english`, `kyrgyz_lang_lit`, `russian_lang_lit` (also Мамлекеттик тил; both map to `native_language`). A subject bundle is imported with `exam_type=subject` into the subject course of its language and subject (`docs/designs/ort-subject-tests.md`), never into the main ORT course |
| `topic` | exact string from the official topic classifier (Russian or Kyrgyz list) |
| `difficulty` | `easy` / `medium` / `hard` |
| `stem` | question text; may be empty for `math_1` |
| `column_a`, `column_b` | only for `math_1` (quantity comparison); empty otherwise |
| `option_a`…`option_e` | answer options; all empty for `math_1`. `option_e` is empty when the question has 4 options (verbal sections always, some `math_2`) |
| `correct_option` | Latin `A`–`E`. For `math_1`: A = column A is larger, B = column B is larger, C = equal, D = cannot be determined |
| `passage_text` | reading passage, identical in every row of the same passage; empty otherwise |
| `image_url` | bare image file name (e.g. `tsoomo19_math_1_q03.png`) or empty |
| `explanation` | worked explanation, never empty |

The platform must render this content:
- math: LaTeX between `$…$` with single backslashes (`$\frac{3}{4}$`, `$35^\circ$`). Render with KaTeX or MathJax.
- `<u>…</u>` and `<b>…</b>` (grammar questions depend on underlining). Render these two tags and escape all other HTML.
- passages keep their printed line breaks, and every 5th line starts with `[5] `, `[10] `, …
  (questions cite line numbers). Show the line breaks.

### 3.2 manifest.json

```json
{
  "format": "ort-question-bundle",
  "format_version": 1,
  "source_id": "tsoomo19",
  "source_file": "input/ЦООМО19.pdf",
  "language": "ru",
  "created_at": "2026-10-12T03:44:17+00:00",
  "questions_file": "questions.csv",
  "images_dir": "images",
  "question_count": 150,
  "sections": {"math_1": 30, "math_2": 30, "analogies": 30, "reading": 30, "grammar": 30},
  "questions": [
    {"row": 3, "external_id": "tsoomo19:math_1:3", "section": "math_1", "q_num": "3",
     "source_page": 2, "image": "tsoomo19_math_1_q03.png", "fixed": false}
  ],
  "images": [
    {"file": "tsoomo19_math_1_q03.png", "path": "images/tsoomo19_math_1_q03.png",
     "mime": "image/png", "bytes": 2787, "sha256": "bcaca2e7…", "width": 420, "height": 75,
     "used_by_rows": [3]}
  ]
}
```

| Field | Meaning |
|---|---|
| `questions_file`, `images_dir` | paths relative to the folder that contains `manifest.json` (the **bundle root**), not to the zip root |
| `questions[].row` | 1-based data row in `questions.csv` (header not counted) |
| `questions[].external_id` | `<source_id>:<section>:<q_num>`, stable across rebuilds of the same source. Use it to make re-imports update questions instead of duplicating them |
| `questions[].image` | the image this row uses, or `null` (same value as the row's `image_url`) |
| `questions[].fixed` | the digitizer corrected a defect in the source question. Informational; store it if there is a natural place |
| `images[].sha256` | verify the file, and use it as the storage key (deduplication) |
| `images[].used_by_rows` | rows that use this image (an image may be shared) |
| `title` | optional `{"ru": "Пробный ОРТ №1", "ky": "…"}`: the **student title** of the test the import fills (session A4, §3.3). Each value non-empty, ≤ 200 characters, keys `ru`/`ky`/`en`; anything else is the error `manifest_title_invalid` |

Ignore unknown extra fields. Refuse `format_version` greater than 1 with a clear message.
Bundles from ort-digitizer always contain a manifest. Zips made by hand may not, so section 5
has a fallback for that case.

### 3.3 Test code and student title (session A4, owner 2026-12-08)

Every test (`assessments`) has two names:
- **`code`**: the internal code, staff and admin only, never in a student response. Lower-case Latin letters,
  digits and `_ . -`, starting with a letter or digit, ≤ 120 characters, unique among live tests. Set while empty by
  anyone who edits the test; once set, only a platform admin changes or clears it (403 `code_locked`); a duplicate is
  409 `code_taken`. Staff lists search it (`?q=`).
- **`title`**: the student display title. Publishing needs a non-empty title in the course's default language and in
  every language of the test (422 `title_required`) and refuses a title equal to the code or shaped like a key
  (`^[a-z0-9]+(_[a-z0-9]+)+$`, 422 `title_looks_like_code`).

The bundle **`source_id` becomes the test's `code`** wherever an import creates or fills a test: the attach step of an
exam-template import (`attach_to_assessment_id`; the code is set while the test has none and the value is free) and
the diagnostic blocks (`<source_id>.<part>`, e.g. `diag_ort_ru_f1.math_1`). The manifest `title` sets the student
title there. A plain bundle import fills a bank, not a test: the test is created afterwards through the API with
`code` (the bundle's `source_id`) and `title` in the same call (`docs/rules/CONTENT_STUDIO_GUIDE.md` §2). No import
creates a test without a title: the diagnostic blocks always get one (below), and the create endpoints require it.

## 4. Admin flow (what the user sees)

1. The admin chooses a `.zip` (or a `.csv`, as today) on the import page.
2. The platform validates everything and shows a **preview**: source ID, questions per section,
   images found, and every error or warning. Nothing is saved yet.
3. If there are errors, the import is blocked and the full list is shown (row number, column, message).
4. If it is clean, the admin confirms. The platform uploads the images and creates or updates
   the questions in one transaction, then shows the result: questions created/updated per
   section, and images uploaded or reused.
5. Re-uploading a corrected zip of the same source updates the existing questions (matched by
   `external_id`) instead of creating duplicates.

If the platform has no preview step today, it is fine to validate and import in one request,
as long as nothing is saved when any error exists.

## 5. Import algorithm

1. **Open the zip safely.**
   - Reject entries with absolute paths or `..` (zip slip).
   - Cap total uncompressed size and file count (suggested: 200 MB, 5,000 files).
   - Skip `__MACOSX/`, `._*`, `.DS_Store`, `Thumbs.db`.
2. **Find the bundle roots.**
   - Every folder, at any depth, containing a `manifest.json` with `"format": "ort-question-bundle"` is a bundle root.
   - If there is no manifest, every folder containing a `.csv` whose header equals the 15
     columns is a bundle root, and that CSV (any file name) is its questions file. CSVs with
     any other header, such as `review_needed.csv`, are ignored.
   - A zip may contain several bundle roots (several sources in one batch). Import each one.
   - No bundle root at all → error «no questions.csv / manifest.json found».
3. **Parse and validate the questions** with the existing CSV validation, plus:
   - the header must match exactly;
   - `correct_option` must be allowed for the section (`math_1`: A–D; 4-option rows: A–D; 5-option rows: A–E);
   - with a manifest: the row count must equal `question_count`, and row N's `section` and
     `image_url` must match `questions[N-1]`.
4. **Resolve every non-empty `image_url`** to a file in the zip:
   1. take the base name (accept `x.png`, `images/x.png`, or a path/URL ending in `x.png`);
   2. look in `<bundle root>/<images_dir>/` (from the manifest), or `<bundle root>/images/`;
   3. then in `<bundle root>/`;
   4. then anywhere in the zip, matching the base name case-insensitively;
   5. several matches with different content, or no match → error on that row.

   Then check each found image: if the manifest lists it, its `sha256` must match; it must
   decode as an image (png/jpg/webp); and its size must be under a cap (suggested 10 MB).
   Images in the zip that no row uses → warning, not error.
5. **Validate everything before writing anything.** Collect all errors across all bundles and
   report them together. If any error exists, save nothing.
6. **Upload the images** under a content-addressed key such as
   `question-images/<sha256>.<ext>`. Identical files share one key and are uploaded once, and
   an image from another source with the same name can never overwrite it. Skip the upload if
   the key already exists.
7. **Create or update the questions in one transaction**, replacing `image_url` with the
   storage URL from step 6.
   - With a manifest: upsert by `external_id` (add a unique column for it if the table has
     none). Questions of the same `source_id` that are missing from the new bundle are left
     alone; report them as a warning, never delete them silently.
   - Without a manifest: plain insert, as with CSV upload today.
   - If storage upload succeeded but the DB transaction fails, the orphaned images are
     harmless (content-addressed). No cleanup is required.
8. **Report** the results as described in section 4.

## 6. Backward compatibility

- Uploading a plain `.csv` works as today.
- In a plain CSV, a non-empty `image_url` that is not an `http(s)` URL means the image file is
  missing. Report «image not included — upload the zip bundle» instead of saving a broken link.
- An `image_url` that is already an `http(s)` URL is kept as it is, in both CSV and zip imports.

## 7. Things not to do

- Do not rely on the zip's file name or folder names.
- Do not import `review_needed.csv` or any CSV whose header is not the 15 columns.
- Do not store images under their original file names in a shared folder (collisions between sources).
- Do not save partial imports.
- Do not change the meaning of the 15 columns. If the platform needs a new field, take it from
  `manifest.json` rather than adding a CSV column, because ort-digitizer and other tools write
  this exact CSV.

## 8. Acceptance tests

Use `output/tsoomo19/upload/tsoomo19.zip`:

1. Upload as is → 150 questions (30 per section) and 14 images; math_1 q3 shows the number-line picture.
2. Rename the zip to `batch final (2).zip` → same result.
3. Unzip, rename the folder to `whatever`, zip the folder (adds a wrapper folder) → same result.
4. Compress it with macOS Finder (adds `__MACOSX/`) → same result, no junk imported.
5. Zip the `review/` folder instead (contains `review_needed.csv`) → same 150 questions; `review_needed.csv` ignored.
6. Delete `manifest.json`, rename `questions.csv` to `ort.csv` and `images/` to `pics/` → same questions and images (fallback discovery).
7. Change one `image_url` to `images/tsoomo19_math_1_q03.png` → still resolves.
8. Delete one image → import refused; the error names the row and the missing file; nothing saved.
9. Upload the same zip twice → still 150 questions (upsert by `external_id`) and 14 stored images.
10. Put two bundle folders in one zip (e.g. `tsoomo19/` and a copy with a different `source_id`) → both imported.
11. Upload a plain `questions.csv` → works as before.
12. Open a reading question and a grammar question with `<u>` → line breaks, `[5]` markers, underline and LaTeX render correctly.

## 9. Diagnostic bundles (`kind: diagnostic`, slice D2)

Design: `docs/designs/diagnostic.md` C.0 (b), C.3, C.8. Code: `backend/app/lms/diagnostic/importer.py`
(on top of the importer above). A diagnostic bundle is an ORT bundle whose manifest adds `kind` and `form`; it goes
through the same routes (`POST /courses/{exam}/imports/preview`, then `POST /courses/{exam}/imports`, multipart
`file` + `language`; `exam_type` may be omitted or `full_main`) into the **exam course** (an ORT course, ru or ky), and
becomes **one published block per part** present in it instead of a question bank of the teacher.

```
diag_ru_form1.zip
├── manifest.json        ← {"kind": "diagnostic", "form": 1, ...}
├── questions.jsonl      ← the studio's form file as it is (one JSON object per line), or questions.csv + manifest questions[]
└── figures/
    └── fa_parabola.png  ← `image_url` = "figures/fa_parabola.png" (resolved by base name, §5 step 4)
```

```json
{
  "format": "ort-question-bundle", "format_version": 1,
  "kind": "diagnostic", "form": 1,
  "source_id": "diag_ort_ru_f1", "language": "ru",
  "questions_file": "questions.jsonl", "images_dir": "figures",
  "titles": {"math_1": "Диагностика: Математика 1"},
  "assessments": {"math_1": "<stored block id>", "...": "..."}
}
```

| Field | Meaning |
|---|---|
| `kind` | `diagnostic` (absent or `questions` = an ordinary bundle). Any other value is an error. |
| `form` | 1..99. Form 1 is the first diagnostic; form 2 (later) enables retakes. |
| `questions_file` | `questions.jsonl` (default when present) or `questions.csv`. JSONL is accepted only in a diagnostic bundle. |
| `titles` | optional `{part: title}`: the block titles. Without one a block is titled «Диагностика: <part name>» in the course language (e.g. «Диагностика: Математика I (Сравнение)»; never the part key; a re-upload replaces the old default «Диагностика · math_1»). Each block's `code` is `<source_id>.<part>` (§3.3). |
| `assessments` | `{part: assessment id}` of the blocks stored by an earlier upload of this form (the ids come back in the response). Required to replace a block: without it a second upload of a (form, part) is **409 `diagnostic_exists`** (`details.blocks` lists the stored ids). A wrong id is the error `diagnostic_assessment_mismatch`. |
| `question_count` | optional for JSONL (checked when present). |

JSONL rows: the 15 columns of §3.1 as keys (`section`, `topic`, `difficulty`, `stem`, `column_a`, `column_b`,
`option_a`…`option_e`, `correct_option`, `passage_text`, `image_url`, `explanation`) plus `diag_topic_id` (the topic
**key** of `GET /taxonomy/ort/topics`, e.g. `math_1.numbers`), `slot` (stable id inside the form, e.g.
`math_1.numbers#2`; the question's `source_ref` becomes `<source_id>:<slot>`), `q_num`; other keys (`origin`) are
ignored. The ORT row rules always apply (math_1 = comparison A–D; others 4 or 5 options). With `questions.csv` the
manifest's `questions[]` entries carry `external_id` and `diag_topic_id`.

What the import does (nothing is written on any error; the preview writes nothing at all):
- Every row's `section` must be a part of the exam's profile (`diagnostic_part_unknown` otherwise); rows are grouped by
  `section` into blocks in the profile's part order (math_1, math_2, analogies, reading, grammar); a row's block is
  its `section`, whatever its topic's part (a different part is the warning `topic_other_part`).
- Each block = an assessment with `placement = diagnostic`, `diagnostic_part`, `diagnostic_form`, untimed, free
  navigation, `allowed_attempts = 1`, results after submit with keys for answered items only, shuffled choices,
  `access_tier = free`, preset none, no quiz assignment (never in a list or the gradebook). Its questions live in the
  block's own quiz bank (never usable by another quiz or a practice set), upserted by `source_ref`; reading rows of one
  passage are grouped under it; figures become images as in §5.
- `topic_id` of every question = the topic of `diag_topic_id`, else of its `topic` text (title or alias).
- A re-upload with `assessments` keeps the block ids, upserts the questions, sets the block's items to the file's
  order and publishes a new version only when the content changed (attempts keep their version).

Response (`ImportReport` + `diagnostic`): `banks` (one per block), `errors`, `warnings`, and
`diagnostic: {form, blocks: [{part, items, assessment_id, replaces, version_no}], coverage: [{topic_id, key, part,
items, planned}], parts_missing, items_without_topic}`. Coverage warnings never refuse the import:
`diag_under_covered` (a topic of a part in the file has fewer items than its `diag_items`), `topic_unmatched` (rows
whose `diag_topic_id` and topic text match no topic; they feed their part only), `part_missing` (a part with no block
in this form), `topic_other_part`.

Diagnostic items never enter the public repository (C.8): tests build synthetic rows in code
(`backend/tests/lms/diag_fixtures.py`: `diagnostic_rows`, `make_diagnostic_zip`).
