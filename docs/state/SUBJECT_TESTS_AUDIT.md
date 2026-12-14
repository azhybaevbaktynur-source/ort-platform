# ORT subject tests (предметные тесты): audit of the existing code

Read-only audit, 2026-12-14 (brief: `~/ort-content-studio/state/handoff/PLATFORM_SUBJECTS_BRIEF.md` §2; research
`SUBJECTS_PLAN.md`). Scope = meaning **A** (ORT subject *tests*: preset `ort_subject`, `ORT_SUBJECT_KEYS`,
`subject_key`, `exam_type=subject`, 60–150 scoring). Meaning **B** (`courses.subject`, module `subject`, chips on
Уроки) is live in both ORT courses and is only mentioned where A must map onto it. Design: `docs/designs/ort-subject-tests.md`.

## Verdict

**Keep and fix.** The core is sound and proven end to end on a scratch DB: bundle import with `exam_type=subject`
(0 errors), `ort_subject` assessment with one section and the `ort_subject` v1 scheme (60–150), bulk add, validate 0/0,
publish (timer in the immutable snapshot), teacher preview in `exam` player mode, numbered passage display. Nothing
needs a rebuild and nothing needs a migration.

What is dead or half-done (all fixable in small slices):
1. **No course shape for subject tests.** A subject test can only be created in an ORT-template course, and there it is
   *invisible* to students: the Тесты tab, the «Сегодня» mock card, the hub card and the forecast read only the
   template's mock preset `ort_main` (`exam_prep/service.py:66-86`, `space.py:475`, `hub.py:137`). Probe: the student's
   `/exam-prep` page lists 0 tests while `/assessments` lists 1. The space shows the five main-test bars for any
   ORT-template course (`taxonomy/profiles/ort.py`, `hub.py:218`).
2. **Timer fixed at 60 min** for every subject (`rules.py:15`); the official covers say 80 for math, physics, chemistry.
3. **Passages not grouped** in subject sections (`rules.py:24` `allow_passages: False`): questions still carry their
   passage (`snapshot.py:206` `pv`, player `playerUtils.ts:46-48`), so nothing is lost, but there is no passage header
   item as in «Чтение».
4. **`ort_subject` allowed inside the two main ORT courses** (`templates/ort.py:28-30`): a dead end after «Тесты = full
   mocks only» (PRODUCT_DECISIONS «Owner 2026-12-09/10»).
5. **Dormant legacy path**: `ort/seed.py:455-500` converts old `legacy_ort_exports` rows of `exam_type=subject`
   (Phase 5); harmless, covered by tests, never runs on today's data.
6. **No e2e spec** touches `ort_subject` (`grep -rn ort_subject frontend/e2e` → nothing).
7. Label `sections.advanced_math` = «Высшая математика» (ru) / «Advanced mathematics» (en): the ORT subject test is
   «Математика» (the deeper subject test), not higher mathematics.

## Verification

- Existing tests, SQLite scratch (`/tmp/agy_sub`): `test_assessment_builder test_templates test_course_generality
  test_grading_schemes_service test_ort_parity test_ort_import_golden test_ort_seed test_player_settings
  test_lesson_placement test_accommodations test_grading_settings test_ort_expressibility test_exam_hub test_exam_space
  test_catalog_exams test_taxonomy_profile test_import_format test_exam_template_spec test_exam_prep` →
  **285 passed, 7 skipped**.
- Scratch probe (not committed; `scratchpad/probe/test_zz_subject_probe.py` of this session): ORT-template course (ru),
  bundle of 30 `english` rows with passages → `imports/preview` + `imports` `exam_type=subject`: ok, 30 created →
  `POST assessments {preset: ort_subject, subject_key: english, languages: [ru], placement: tests}`: section
  `english` 3600 s, rules `{single_choice, allow_passages: false}`, scheme `…0404` (`ORT_SUBJECT_V1_ID`) → `items/bulk
  {bank_id, filter {section: english}, group_passages: true}`: 30 added, 0 skipped, item kinds `{question: 30}` (no
  passage header) → validate 0/0 → publish 200, snapshot `[("english", 3600)]` → `PATCH section time_limit_s` → 409
  `template_locked` → teacher preview 201, player mode `exam`, passage display `numbered`, content sections
  `[{key: english, time_limit_s: 3600, item_count: 30}]` → student: `/exam-prep` tests = 0, `/space` mock `none`, parts
  `[math_1, math_2, analogies, reading, grammar]`, next `open_path`; `/me/home` exam card `part_icons` = the five ORT
  icons, `last_mock` null; `/assessments` = 1.
- Official covers (read-only, `~/ort-digitizer/output/*/…/report.md`): «Время – 80 минут, 40» for math (tkg_901/902
  ru_s_m), physics (coomo_604, tkg_902 ru/kg_s_f), chemistry (tkg_902_ru_s_ch); «60 минут, 40» for biology (coomo_805,
  807, 810, 806_kg), history (tkg_902_ru_s_h), Russian (tkg_902_ru_s_r), Кыргыз тили (tkg_902_kg_s_kg); «60 minutes,
  50» English (tkg_902_ru_s_eng); Мамлекеттик тил «60 мүнөт» (tkg_902_kg_s_st; 50 rows in the zip).

## Table

Verified = `test` (existing test run above), `probe` (scratch probe above) or `trace` (code path read).
Fits = fits today's product (exam space, hub, one course per exam, Khan tabs).

| # | Piece | file:line | What it does | Works e2e? | Fits? | Verdict |
|---|---|---|---|---|---|---|
| 1 | `ORT_SUBJECT_KEYS`, `ORT_SUBJECT_MINUTES = 60`, `preset_section_specs` | `backend/app/lms/assessments/rules.py:14-15,49-55` | the 7 subject section keys; `ort_subject` = one section of 60 min | yes (probe: `english` 3600 s) | partly: timer wrong for advanced_math / physics / chemistry (covers: 80) | **FIX**: minutes per key (`{advanced_math: 80, physics: 80, chemistry: 80}`, default 60) |
| 2 | subject section rules `allow_passages: False` | `rules.py:24`; grouping `builder.py:689,711` | passages are never grouped under a header in a subject section | partly (probe: 30 questions added flat, each still carries its passage `pv`) | no for english / native_language (official tests have passages) | **FIX**: `allow_passages: True` for `english`, `native_language`; numbered lines come from the template (`passage_display`) |
| 3 | `AssessmentCreateIn.subject_key` + validator | `assessments/schemas.py:55,74-75`; same for quiz assignments `assignments/schemas.py:34,43-44` | `ort_subject` needs a key in `ORT_SUBJECT_KEYS`, 422 otherwise | yes (test_assessment_builder `test_preset_ort_subject_and_none`) | yes | **KEEP**; S2 adds: the key must equal the course's subject (`template_settings.subject_key`) |
| 4 | `create_assessment` preset sections, `ort_rules` | `builder.py:186,210-212` | creates the preset's sections with rules and timer | yes (probe) | yes | **KEEP** |
| 5 | `preset_valid` CHECK | `assessments/models.py:124` | DB accepts `none / ort_main / ort_subject` | yes | yes | **KEEP** |
| 6 | `ort_subject` v1 scheme 60–150, mean 105, SD 20, no thresholds; `PRESET_SCHEME_VERSIONS` | `grading/seeds.py:30,35,54,63-66` | CEATM subject scaling by ratio (same curve family as the main test) | yes (`test_ort_parity` with `fixtures/ort_parity_subject.json`; probe scheme id `…0404`) | yes (works for 35–50 items) | **KEEP**. Commit 2657ab91 was the pre-Phase-5 `ScoringService`; the parity fixture pins it |
| 7 | section aliases `math_subject → advanced_math`, `kyrgyz_lang_lit / russian_lang_lit → native_language` (A10, commit aba9fc7b) | `content/importers/rules.py:11-16,42-43,70-73` | bundle section keys of BUNDLE_FORMAT map to preset keys; old spellings accepted | yes (`test_ort_import_golden::test_a10_*`) | yes | **KEEP** |
| 8 | `exam_type` form field / option (`full_main`, `subject`, `practice_bank`) | `content/import_router.py:36,71`; `importers/schemas.py:14,30`; `service.py:616,632` | `exam_type` switches the ORT format on and is checked against the template's importer profiles; `subject` adds no extra validation (a mixed-section zip would pass) | yes (probe: preview + commit 0 errors) | yes | **KEEP** (optional later: 1 section per subject bundle warning) |
| 9 | CSV passages in any section | `importers/ort_csv.py:218-226`, `bundle.py:477-484` | `passage_text` becomes a bank passage for every section | yes (probe) | yes | **KEEP** |
| 10 | ORT template: presets incl. `ort_subject`, importer profiles incl. `subject`, section keys main + subject | `templates/ort.py:28-30` | the main ORT course accepts subject tests and subject imports | yes technically | **no**: in an ORT course a subject test never reaches students (row 14-16); contradicts «Тесты = full mocks only» | **FIX (remove)** once the subject template exists: presets `(none, ort_main)`, profiles `(full_main, practice_bank)`, main section keys only; A15: existing rows untouched. Owner Q2 |
| 11 | template guards `preset_not_available`, `import_profile_not_available` | `templates/service.py:31-43`, `general.py:8` | no ORT preset or ORT import outside a template that declares it | yes (test_templates general course 422) | yes | **KEEP** (the new template declares `ort_subject` + `subject`) |
| 12 | lock of section timers / rules / keys | `templates/base.py:11-34`, `builder.py:410-416` | ORT-locked: a teacher cannot change a subject test's timer (409) | yes (probe 409 `template_locked`) | yes (timers must be template-locked) | **KEEP** |
| 13 | B registry `exam_families.SUBJECTS`, `exam_family` on ORT create, platform-admin PATCH | `courses/exam_families.py:9-12`; `courses/service.py:179-190,349-375` | catalog grouping; `exam_family = ort` for new ORT courses; `subject` needs a family | yes (test_catalog_exams) | yes | **KEEP** (B, untouched). S2 maps B key → A key in code (`math → advanced_math`, `russian / kyrgyz → native_language`, others equal) |
| 14 | hub exam cards | `exam_prep/hub.py:45-63,133-145,205-227` | every course of an `exam_prep` template is an exam card; mock step / last result by `profile.mock_preset`; part icons from the profile | yes for `ort_main` | **no** for a subject course: five main-test icons, no last result (probe) | **FIX** via a subject template + profile (no hub edit: the hub already reads `template.profile`) |
| 15 | exam space «Сегодня» | `exam_prep/space.py:460-497` (mock rows by `profile.mock_preset`), `688-697` (parts), `792-799` (forecast), `802-850` | mock card, five bars, forecast built from the profile | yes for `ort_main` | **no** for a subject course (probe: mock `none`, 5 bars) | **FIX** via profile: `mock_preset = scale_preset = ort_subject`, one part per course, diagnostic None |
| 16 | Тесты list = mocks only | `exam_prep/service.py:59-86` (`mock_only_sql`, `_visible_test`), `136-150` (`preset_scale`) | in a template course only tests of `template.exam_prep_preset` are tests | yes (`test_exam_prep`) | yes: a subject template with `exam_prep_preset = ort_subject` lists subject tests with no code change | **KEEP** |
| 17 | Прогресс | `exam_prep/exam_progress.py:100-127` | parts, mock history, forecast, goal scale from the profile | yes for `ort_main` | same as 15 | **FIX** via profile (history + goal on 60–150 come free: `preset_scale(scale_preset)`) |
| 18 | ORT profile and resolver | `taxonomy/profiles/ort.py:33-62`, `taxonomy/resolver.py:17-22`, `profiles/__init__.py:9` | one profile per template, resolved by `template_key` | yes | no subject profile exists; a per-course part needs the resolver to look at the course | **FIX**: `CourseTemplate.profile_of(course)` (default `self.profile`); subject profiles keyed by `template_settings.subject_key` |
| 19 | legacy export conversion for `exam_type = subject` | `ort/seed.py:70,375,455-500` (+ `_old_minutes` 438-446) | old `legacy_ort_exports` subject sets become `ort_subject` exams (timer from the old export) | yes (`test_ort_seed:214`, `test_ort_import_golden:295`) | dormant (Phase 5 data; production rows: see placeholder) | **KEEP** for now; remove together with `legacy_ort_exports` later (not this work) |
| 20 | player mode `exam` for both ORT presets | `attempts/player.py:6,23` | deadline timer, section header, no feedback | yes (`test_player_settings`; probe) | yes | **KEEP** |
| 21 | snapshot carries section timers; engine reads the snapshot | `assessments/snapshot.py:181`; `attempts/timing.py:22-27`; `engine.py:220` | published versions and attempts keep their timer when rules change | yes (trace; probe snapshot `3600`) | yes | **KEEP** (so a timer change never touches existing attempts) |
| 22 | `save_as` refuses presets | `exam_templates/save_as.py:3` | no «save as template» for ORT exams | yes | yes | **KEEP** |
| 23 | exam-template expression of subject tests | `tests/lms/exam_template_support.py:77` + `test_ort_expressibility.py:103`, `test_import_format.py`, `test_spec_diff.py`, `test_template_upgrade.py`, `test_exam_template_*` | proves a parametrised exam template can express the subject presets | yes (tests) | not used by the studio (the preset path is simpler) | **KEEP** (tests only) |
| 24 | ORT-preset guards elsewhere | `quiz_editor/service.py:18`, `assignments/service.py:181`, `organizations/bootstrap.py:118-120` | no quiz editor on ORT exams; scheme pinned; count of ORT presets outside templates (A15 report) | yes | yes | **KEEP** |
| 25 | `ASSESSMENT_PRESETS`, `ORT_SUBJECT_KEYS`, template UI | `frontend/src/lib/lms/assessmentTypes.ts:8-9,19-21`; `templates.ts:67,78` | presets and subject keys filtered by the course template's `section_keys` | yes (trace; `tsc` in CI) | yes (a subject template with one section key shows one option) | **KEEP** |
| 26 | create dialogs | `components/lms/assessments/CreateAssessmentDialog.tsx:35-40,63,92-96`; `assignments/AssignmentEditorDialog.tsx:85,154` | subject select for `ort_subject` | yes (trace) | yes | **KEEP** |
| 27 | import UI `exam_type` | `lib/lms/contentImport.ts:10,90` | sends `subject` | yes | yes | **KEEP** |
| 28 | grading UI | `lib/lms/gradingTypes.ts:133`; `components/lms/results/ResultSummary.tsx:48` | system scheme keys; thresholds data-driven (no golden flag for 60–150) | yes (trace) | yes | **KEEP** |
| 29 | i18n | `sections.{chemistry…native_language}`, `assessments.presets.ort_subject.*`, `exam.subject.*` (B), `exam.family.*` in en/ky/ru | labels | yes (parity script) | partly: `sections.advanced_math` «Высшая математика» | **FIX** label (Owner Q9) |
| 30 | `ExamPath.tsx` | `components/lms/exam/ExamPath.tsx:145,172,226-235` | lesson grid by profile parts and B subjects | yes | B only; a subject course without lessons shows nothing | **KEEP** (untouched) |
| 31 | analytics section groups | `components/lms/progress/analyticsData.ts:10-11` | `advanced_math` counted as math, `native_language`/`english` as language | yes | yes | **KEEP** |
| 32 | hub card and today/progress empty states | `components/lms/home/HomeCourseCard.tsx:165-172`; `exam/ExamToday.tsx:238`; `exam/ExamProgress.tsx:182` | icons or the course mark; parts strip hidden when empty | yes (trace) | yes | **KEEP** |
| 33 | e2e | `frontend/e2e/` | nothing covers `ort_subject` | n/a | — | **FIX**: add `ort-subject.spec.ts` (S3) |
| 34 | docs | `PRODUCT_DECISIONS.md` I10 (~324), ~705 OPEN Q4 «subject courses from the ORT template», ~1276 «Тесты = full mocks only»; `student-ia.md:777`; `exam-space.md:202` (subject tests never move the main forecast); `BUNDLE_FORMAT.md:76` | decisions | — | ~705 / student-ia OPEN Q4 is superseded by the design (Owner Q1); the rest stays true | **FIX** docs in S4 |

Commits: aba9fc7b (A10 aliases) = row 7, live. 2657ab91 = old platform scoring, superseded by row 6. cf030352 (G0) and
69a7744c (G1) = B and the profile mechanism the design extends; nothing to remove.

## Production data using A

Read-only Neon queries (project noisy-sound-20763725, default branch) 2026-12-14: **nothing stored uses A.** The only A row is the seeded system scheme `ort_subject` (id …0403, version …0404), which no assessment uses. Removing or rebuilding A loses no production data.

```sql
SELECT count(*) FROM assessments WHERE preset = 'ort_subject' AND deleted_at IS NULL;              -- subject tests
SELECT count(*) FROM attempts a JOIN assessments s ON s.id = a.assessment_id WHERE s.preset = 'ort_subject';
SELECT section, count(*) FROM bank_questions WHERE deleted_at IS NULL
  AND section IN ('chemistry','biology','physics','history','english','advanced_math','native_language') GROUP BY 1;
SELECT count(*) FROM legacy_ort_export WHERE exam_type = 'subject';                             -- dormant seed path
SELECT id, title->>'ru', template_key, exam_family, subject FROM courses WHERE subject IS NOT NULL AND deleted_at IS NULL;
SELECT count(*) FROM assessments WHERE grading_scheme_version_id = '00000000-0000-4000-8000-000000000404';
```

| Query | Result (date) |
|---|---|
| `ort_subject` assessments | 0 (2026-12-14; any status, incl. deleted) |
| attempts on them | 0 |
| bank questions in subject sections | 0 (incl. math_subject / *_lang_lit aliases) |
| legacy subject exports | 0 (1 legacy export in total, not subject) |
| courses with `subject` set | 0 (only the 2 main ORT courses have exam_family=ort) |
| assessments on the `ort_subject` scheme | 0 |
