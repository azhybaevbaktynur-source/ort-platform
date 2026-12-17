# ORT subject tests: subject courses, timers, passages

Status: built (deployed 2026-12-17, main 12931b9; approved by the owner 2026-12-17; answers in §7 and `PRODUCT_DECISIONS.md` «Owner 2026-12-14/17»)

Audit: `docs/state/SUBJECT_TESTS_AUDIT.md` (verdict: keep and fix). Request: `~/ort-content-studio/state/handoff/
PLATFORM_SUBJECTS_BRIEF.md`. Meaning A (subject *tests*) only; meaning B (`courses.subject`, module subjects, chips)
stays as it is. The two live ORT courses (`f2a2186b`, `faf4c969`), their mocks and attempts are not touched.

## 1. Goal

13 subject courses (one per subject per language, names from the studio's `docs/NAMING.md`) in which students take
official-format ORT subject tests (40 items; English and Мамлекеттик тил 50), timed as the official covers, scored
60–150, with passages where the official test has them; the studio uploads with today's routes; the hub, catalog and
the course space show a subject course as what it is, never as a main ORT course.

## 2. Course shape: options

| | (a) ORT template + variant keyed off course data | (b) new locked template `ort_subject` (recommended) | (c) general platform course + `exam_family = ort` + `subject` |
|---|---|---|---|
| How a course is recognised | `template_key = ort` and `courses.subject IS NOT NULL` (B column, set by a platform admin after creation) | `template_key = ort_subject`, `template_settings = {language, subject_key}` set at creation | no template; B columns only |
| `ort_subject` preset + `exam_type = subject` import | already allowed | declared by the new template (and only there); `ort_main` / `full_main` refused in a subject course | refused (`preset_not_available`, `templates/general.py:8`): would need a template anyway |
| Hub (`exam_prep/hub.py:45-63,205-227`) | needs `if course.subject` branches in `my_exams`, `_mock_steps`, `_last_mocks`, `exam_cards` (part icons) | no edit: the hub reads `template.profile`; the subject profile gives 1 icon, `mock_preset = ort_subject` → last result «112 / 150», next step = the next subject test | the course becomes a general card («Мои курсы»): subject mark, last grade; no countdown / goal |
| «Сегодня» (`space.py:460-497,688-697,792-799`) | branches in mock rows, parts, forecast, free_next | no edit: mock card = the next subject test; parts = one row (the subject); forecast on 60–150 from subject tests (Owner Q5) | no space at all (`CourseFrame`: Обзор · Уроки · Тесты · Аналитика · Сохранённые) |
| Тесты (`exam_prep/service.py:66-86` mocks only) | branch: subject courses list `ort_subject` | no edit: `exam_prep_preset = ort_subject` | general Тесты tab lists every test (fine) |
| Прогресс / forecast / goal (`exam_progress.py:100-127`) | branches | no edit: scale from `scale_preset` (60–150), history of subject tests | general Аналитика |
| Diagnostic / study plan | would offer the 5 ORT diagnostic blocks in a chemistry course unless branched | profile `diagnostic = None` → none | none |
| Catalog `/catalog/exams` (`catalog_router.py:150-185`) | works (groups by B subject) | works | works |
| Khan tabs | five tabs, Уроки and Повторение empty | same; §6 proposes hiding empty ones (Owner Q4) | different frame from the main course |
| Risk to the two live ORT courses | every branch edits files that build the live space | none: new files + 3 small hooks (`profile_of`, `exam_family` from the template, grant) | none |
| Before the admin sets `subject` | the course looks like a main ORT course (5 bars) | never: the subject is part of the course from creation | — |
| B key ≠ A key (`math` vs `advanced_math`, `russian`/`kyrgyz` vs `native_language`) | mapping needed at read time | mapping once, at seed time (`template_settings.subject_key`) | — |

**Recommendation: (b).** A subject course is an exam-prep course like the main one (countdown, goal, the same five-tab
frame, the same player and result), but its profile is its own. Everything the hub and the space do for `ort_main`
they do for `ort_subject` by reading the profile; the main-test code is not edited. (c) is cheapest but gives students
two different frames for «ОРТ» and «ОРТ: Химия» and no countdown; (a) spreads `if subject` through the live space.

## 2b. Option (d): one subject-test course per language (owner question 2026-12-14)

Two courses, «ОРТ: предметные тесты» (ru) and «ЖРТ: предметтик тесттер» (ky), each holding every subject; template as
(b) but **one profile with 7 parts** (one per subject key), `mock_preset = scale_preset = ort_subject`. What the code
does then, read from today's sources:

| Criterion | (b) 13 courses, one subject each | (d) 2 combined courses, 7-part profile | Cost / risk of (d) |
|---|---|---|---|
| Hub card (`hub.py:133-145,205-227`) | 1 icon; last result = newest subject test (one subject); next = the untaken test of this subject | 7 icons (`HomeCourseCard.tsx:97-103` wraps, 7 × 24 px at 375 px); last result = newest attempt of **any** subject (`_last_mocks` by preset only); next step = `_pick_mock`: the first untaken test by `Assessment.position` regardless of subject → a chemistry student is sent to «Математика №1» | needs «my subjects» (row 7) to be right; new code in `_mock_steps`, `_last_mocks` |
| «Сегодня» mock card (`space.py:470-497`) | the next test of this subject | same `_pick_mock`: any subject | as above |
| Parts strip (`space.py:688-697`, `answers_by_part` by `bank_questions.section`) | 1 bar | 7 bars, 4–6 of them empty for a student with 1–3 subjects (hidden only when `graded = 0`) | filter by «my subjects» |
| «Оценка» / forecast (`space.py:722-752` `usable_mock_rows`) | one 60–150 band for the subject | **never shown**: a usable mock needs `closed >= len(keys)` sections (7) and every part answered ≥ `SECTION_MIN_GRADED`; a one-section subject test has 1 of 7 → `usable = []`, `forecast = None`, `forecast_stale = False`. A per-subject band means a per-part forecast model (`forecast.py` takes one scale and one score list), per-part `_usable`, 7 `ForecastOut`, new UI | medium: new per-part forecast path in space, exam_progress, hub |
| Прогресс (`exam_progress.py:100-127`) | history + goal of the subject on 60–150 | history mixes subjects (`_released_results` by preset); **one goal per course** (`ExamGoal` PK `user_id, course_id`, `exam_prep/models.py:15-24`) → one target for chemistry and history | per-subject goals = new table or key column (migration) + UI |
| Тесты tab (`exam_prep/service.py:59-86`, `library` 380-420; `TestsPage.tsx:162-190`) | one subject's tests, ordered by position | all subjects mixed, ordered by `position`; the only server filter is `source` (module id / other), status is client-side; no section/subject chips | small-medium: a `section` filter param + chips; teacher keeps 7 groups in order by hand |
| Diagnostic / plan | `diagnostic = None` → none | none | — |
| Student picks «my subjects» | implicit: enrol in the courses you need (`/catalog/exams`, `choose`) | nothing exists today: no per-student setting in a course (`Enrollment` has no settings column; `ExamGoal` holds one score; B chips are a page anchor `ExamPath.tsx:172`) | new table `exam_subject_choices` (migration), route, UI, and every surface above reads it |
| Access / payment (`access/service.py:81-109`, `/platform/access/exams/{id}`) | tier per **assessment**; Pro pass is per user (`has_active_pass(db, uid)`), not per course | same | none either way; «first test per subject free» = one PATCH per assessment in both |
| Catalog (`catalog_router.py:150-185`, search `q` line 120) | 7 cards under ОРТ after the main course, in `SUBJECTS` order; search «Химия» finds the course | 1 card; its `subject` is NULL so it sorts among the **main** courses (`_subject_group`), search finds nothing by subject | small: a card label; search by subject lost |
| Lessons later (B) | one subject per course: chips trivial | works: modules with `subject = chemistry …` need the 7 keys in `MODULE_SUBJECTS` → the `course_modules.subject_valid` CHECK (`modules/models.py:93`) changes → **migration** | migration + B chip order |
| «One course per exam» (`one-course-per-exam.md`) | a subject test is its own official exam (own cover, timer, 60–150 certificate): one course per exam holds | one course per exam *family* | reading of the rule: Owner Q11 |
| Teacher / studio | import per bundle into the subject course; `code` live-unique globally (`assessments/models.py:150`); numbering per course = per subject | same routes; «№N» must carry the subject in the title (NAMING already does); gradebook / course grade mixes 7 subjects; `Statistics` per assessment unchanged | small; gradebook of a combined course is noise |
| Enrolments / hub | 1–3 enrolments per student, `HUB_EXAMS_MAX = 20` | 1 | none |

**Hybrid worth noting:** (b) plus a hub/catalog group «Предметные тесты» (cards of `exam_family = ort, subject IS NOT
NULL` folded into one collapsible row): a frontend-only grouping, no model change, keeps every per-subject surface.

**Recommendation: (b), 13 courses.** With (d) every subject-aware surface is missing or wrong today: no forecast at
all (7-part rule), one goal, mixed history, «Далее» and the mock card pick another subject's test, 7 bars for a
student with 2 subjects, no subject filter in Тесты, no search by subject, and «my subjects» does not exist (new table
+ migration + UI). Each fix is new code in the files that build the live ORT space. In (b) the course *is* the
subject choice and all of this comes from the existing profile mechanism with no edits to the live space; the catalog
row count (7 under ОРТ) is handled by the hybrid grouping if the owner wants a shorter list.

## 3. Design

### 3.1 Template `ort_subject` (`backend/app/lms/templates/ort_subject.py`, registered in `registry.TEMPLATES`)

```python
ORT_SUBJECT = CourseTemplate(
    key="ort_subject", version=1, title_key="templates.ort_subject.title",
    assessment_presets=("none", "ort_subject"), importer_profiles=("subject",),
    section_keys=ORT_SUBJECT_KEYS, scheme_version_by_preset={"ort_subject": ORT_SUBJECT_V1_ID},
    result_view="ort", passage_display="numbered", lock_scope=ALL_LOCK_FIELDS, default_settings={},
    seed=_seed_subject_courses, default_home_kind="assignments", refused_question_types=STRUCTURED_TYPES,
    student_layout="exam_prep", exam_prep_preset="ort_subject", exam_prep_sections=(),
    profile=None, exam_family="ort")           # profile per course: profile_of(course), below
```

- `CourseTemplate.exam_family: Optional[str] = None` (new field): `courses/service.py:189-190` sets
  `exam_family = template.exam_family` instead of `if data.template_key == "ort"`. `template_settings` gets
  `{"language": …, "subject_key": …}` (`subject_key` required for this template: 422 `subject_key_required`).
- `CourseTemplate.profile_of(course) -> Optional[ExamProfile]` (default returns `self.profile`); `resolver.template_profile`
  calls it. `ORT_SUBJECT.profile_of` returns `ORT_SUBJECT_PROFILES[course.template_settings["subject_key"]]`.
- `KNOWN_TEMPLATE_KEYS` (`organizations/service.py:28`) picks the template up from the registry; `bootstrap.py:85`
  grants it to the platform organization like `ort` (one more row; idempotent).
- Guard in `builder.create_assessment` (and the assignment path): in an `ort_subject` course `data.subject_key` must
  equal `template_settings.subject_key` (422 `subject_mismatch`). Imports: no change (a bundle's section is the key;
  the bulk filter picks it).

### 3.2 Profiles (`taxonomy/profiles/ort_subject.py`)

One `ExamProfile` per key in `ORT_SUBJECT_KEYS`: `key = f"ort_subject:{k}"`, `parts = (Part(key=k,
label_key=f"sections.{k}", short_key=f"sections.{k}", icon=…),)`, `subjects = ()`, `neutral_subject = None`,
`mock_preset = scale_preset = "ort_subject"`, `diagnostic = None`, `passage_display = "numbered"`, plus a new optional
`mock_label_key` («Предметный тест» instead of «Пробный тест»; the ORT profile keeps `exam.mock.title`). Effects, with
no edit of `space.py` / `hub.py`: one part row named by the subject (accuracy + topics from `bank_questions.section =
k`, `space.answers_by_part`), the mock card = the next subject test, Тесты = the subject tests, the history and goal on
60–150. `PROFILES` (`profiles/__init__.py:9`) gains the 7 entries; `MODULE_SUBJECTS` is unchanged (`subjects = ()`).

### 3.3 Rules (`assessments/rules.py`)

- `ORT_SUBJECT_MINUTES: dict[str, int] = {"advanced_math": 80, "physics": 80, "chemistry": 80}`, default 60
  (`preset_section_specs`: `ORT_SUBJECT_MINUTES.get(subject_key, 60) * 60`). Covers: audit «Verification».
- `ORT_SECTION_RULES["english"]["allow_passages"] = True`, same for `native_language`. Lengths (40 / 50) stay
  unenforced (ORT rules never set counts): the bundle manifest states the count and the studio's preview checks it.
- Timers are locked (`LOCK_SECTION_TIME_LIMIT`, probe 409), live in the published snapshot (`snapshot.py:181`) and are
  read from it by the engine (`timing.py:22-27`, `engine.py:220`): changing the constant changes only assessments
  created afterwards; existing versions and attempts keep theirs. Production has none today (audit placeholder).

### 3.4 Seeded courses (`ort/seed.py`, `ensure_ort_subject_courses`, run from the lifespan after `ensure_ort_courses`)

Code table (13 rows): `(lang, B subject, subject_key, title)`. ru: math→`advanced_math` «ОРТ: Математика», physics,
chemistry, biology, history, english «ОРТ: Английский язык», russian→`native_language` «ОРТ: Русский язык». ky: math,
physics «ЖРТ: Физика», chemistry, biology, history «ЖРТ: Тарых», kyrgyz→`native_language` «ЖРТ: Кыргыз тили (адабият
жана мамлекеттик тил)». Fixed ids `uuid5(NS, f"ort-subject-course:{lang}:{subject}")`, owner = the demo teacher,
platform organization, `template_key = ort_subject`, `template_settings = {language, subject_key}`, `exam_family =
ort`, `subject = <B key>`, `languages = [lang]`, status **draft**, `enrollment_mode = open`, `listing` as the ORT seed
(the admin publishes a course when its first test is published). Idempotent: existing rows are not renamed (owner edits
win), as `ensure_ort_courses`. No English course for ky (owner; the catalog has no language filter, so ky students see
«ОРТ: Английский язык» under ОРТ anyway, Owner Q7). Who creates: the platform (seed), not the studio; the studio keeps
its routes for tests (`imports`, `assessments`, `items/bulk`, `validate`, `publish`, `/platform/access/exams/{id}`).

### 3.5 Data model

No migration. `courses.template_key` is `String(32)` without a value CHECK (`courses/models.py:56`); `assessments.preset`
already allows `ort_subject`; `organization_template_grants.template_key` is free text. Templates and profiles are code.

### 3.6 Frontend

- `templates.ts`: `ort_subject` template → `subjectKeys` = its one section key (already derived from `section_keys`),
  `defaultImportProfile = subject`; i18n `templates.ort_subject.title` (en/ky/ru).
- Hub card: `part_icons` = one icon; `exam.mock.title` / `exam.next.kindLabel.mock` read `profile.mock_label_key`.
- Tabs (`examTabs.ts`): §6.
- Admin course page: shows template `ort_subject` and `subject_key` (read-only).
- `sections.advanced_math` label fix (Owner Q9).

### 3.7 Hard-coded `"ort"` checks (orchestrator review 2026-12-14)

A new template key silently bypasses every place that tests `template_key == "ort"`. Today (grep 2026-12-14):
backend `organizations/shared_banks.py:59,170`, `content/shared_banks_router.py:145`, `assignments/service.py:99`,
`courses/catalog_router.py:216`, `courses/service.py:187,189,402`, `enrollment_forms/service.py:53`,
`enrollment_forms/applications.py:204`; frontend ≈ 20 `ui.key === "ort"` / `template?.key === "ort"` (e.g.
`CreateAssessmentDialog.tsx:34` — without it the subject picker does not show — `AssignmentEditorDialog.tsx:42`,
`useQuestionTypes.ts:10`, `QuestionEditor.tsx:33`, `QuestionCard.tsx:208`, `StaffGate.tsx:32`, bank pages,
`StaffAssignmentList.tsx`, `StaffAttemptList.tsx:33`, `AccommodationsSection.tsx:91`, `ModuleOutlineEditor.tsx:201`,
`StudentAssignmentList.tsx:64`, `StudentCourseHome.tsx:91`, `assessments/page.tsx:28`).
Rule: replace each with a family check — backend `template.exam_family == "ort"` via a helper `is_ort_course(course)`
/ `is_ort_template(key)` (`templates/registry.py`), frontend `ui.family === "ort"` (template UI payload gains `family`).
Each site is decided one by one (most mean «ORT-locked course» and must hold for subject courses too; `courses/
service.py:187-189` becomes template-driven per §3.1). S2 does the backend sites, S3 the frontend ones; a test greps
for `== "ort"` / `=== "ort"` outside the registry and fails on new ones.

## 4. Slices

| # | Content | Tests |
|---|---|---|
| S1 backend rules (Sonnet) | per-subject minutes; `allow_passages` for english / native_language | `test_assessment_builder`: `ort_subject` sections 4800 s for advanced_math / physics / chemistry, 3600 others; bulk add of english questions with passages creates a passage header (`kind = passage`, children) and the snapshot carries it; a published version keeps its own `time_limit_s` (`test_attempt_engine` timer from snapshot, exists); parity, golden, exam-rule e2e unchanged |
| S2 template, profiles, seed (Opus) | §3.1, §3.2, §3.4, §3.7 backend; `profile_of`; `exam_family` from the template; grant; `subject_mismatch` guard | `test_templates` (new template out, presets, profiles, locks; `ort_main` refused in a subject course); `test_taxonomy_profile` (7 profiles, `MODULE_SUBJECTS` unchanged); `test_ort_seed` (13 courses idempotent, titles not overwritten); `test_exam_hub` (subject course: 1 icon, last result from `ort_subject`, next = the untaken subject test); `test_exam_space` (mock = subject test, one part, no plan); `test_exam_prep` (Тесты lists `ort_subject` only); `test_exam_progress` (scale 60–150); `test_catalog_exams` (subject courses under ОРТ after the main course); `test_route_inventory` unchanged; PG: `alembic check` no-op, `test_pg_concurrency*` unchanged |
| S3 frontend (Opus) | §3.6, §3.7 frontend; e2e `ort-subject.spec.ts` (teacher: create + preview a subject test with passages and the 80-min timer; student: hub card «ОРТ: Математика», Тесты list, result 60–150); UX check 375 / 1440 / 1920 ru | `tsc`, parity, `examTabs.check.ts`, ORT baselines zero diff |
| S3b hub + catalog group (Opus) | owner 2026-12-17: the subject courses (`exam_family = ort`, `subject IS NOT NULL`) fold into one «Предметные тесты» card on the hub and one group in the catalog that opens the subject list; frontend-only (backend only if a field is missing) | `tsc`, parity, e2e hub/catalog, UX check 375 / 1440 / 1920 ru |
| S4 cleanup + docs (Sonnet) | ORT template drops `ort_subject` / `subject` (Owner Q2); label fix; `PRODUCT_DECISIONS.md` (this design replaces OPEN Q4 / ~705), `HANDOFF`, `BUNDLE_FORMAT.md:76` note («`kyrgyz_lang_lit` also for Мамлекеттик тил»), `CONTENT_STUDIO_GUIDE`; reply in `~/ort-content-studio/state/platform_requests.md` | full SQLite suite; `check_doc_links.py` |

Deploy order S1 → S2 → S3 → S4, each alone; Neon backup before S2 (seed writes 13 course rows and one grant).

**Acceptance (brief §5), after S2:** draft «ОРТ: Математика» exists (id fixed); `POST /courses/{c}/imports/preview`
`exam_type=subject` on `ort_coomo_703_ru_s_m_y` → 0 errors; `POST /courses/{c}/assessments {preset: ort_subject,
subject_key: advanced_math, languages: [ru], placement: tests}` → one section `advanced_math` 4800 s; bulk → 40 added;
validate 0/0; teacher preview OK. Student space: one part, no five bars, mock card = «Математика: предметный тест №1»;
hub card «ОРТ: Математика» with one icon. An English test shows its passages with numbered lines under a passage
header. B tests and the live mocks unchanged.

## 5. Contract check (UI_CONTRACT)

§1 one player / one question card: no change (same player, `exam` mode). §3 naming: display titles from the studio.
§4 tabs: **touched** if empty tabs are hidden (Owner Q4). §5.2 hide empty sections: the parts strip and plan are
already hidden when empty. §5.3: the 60–150 estimate needs the same «?» help as the main forecast if shown (Q5). §6: one
place per fact kept. §7: before «done», the report shows the production count of subject courses / tests and the student
journey on production. §8 unchanged.

## 6. Earlier decisions this design changes → owner questions

1. **Course shape (b)**: a new locked template `ort_subject`, 13 draft courses seeded by the platform (fixed ids), the
   studio uploads tests into them. Replaces student-IA OPEN Q4 / `PRODUCT_DECISIONS.md` ~705 («subject courses from the
   ORT template»). OK?
2. Remove `ort_subject` and the `subject` import profile from the **main** ORT template (6a allowed them; nothing on
   production uses them: audit placeholder). Existing rows would stay (A15). OK?
3. Timers: 80 min for advanced_math, physics, chemistry; 60 for the rest (covers checked, audit «Verification»).
   Template-locked. OK?
4. Tabs in a subject course: hide **Уроки** and **Повторение** while the course has no lessons (UI_CONTRACT §5.2), so
   Сегодня · Тесты · Прогресс; or keep all five. (§4 says a tab change needs your OK.)
5. «Оценка» band in a subject course from its subject tests, on 60–150, labelled «по предметным тестам» — show (comes
   free) or hide in v1? Recommendation: show. It never touches the main ORT forecast (`exam-space.md:202` stays true).
6. Мамлекеттик тил: same course «ЖРТ: Кыргыз тили…», key `native_language`, numbered separately (NAMING). A separate
   key would be a new section key + labels + bundle alias; recommendation: no.
7. English: ru course only. The catalog has no language filter, so ky students see it under ОРТ. OK, or hide it for the
   ky interface?
8. Free / paid: new subject tests start paid (`default_access_tier`). The studio proposes the first test per subject
   free; your mock rule («free = sets not solved on the official site») leaves none free. Decide.
9. Label `sections.advanced_math`: «Высшая математика» → «Математика (предметный)», ky «Математика (предметтик)», en
   «Mathematics (subject test)». OK?
10. The studio may create tests in the seeded courses with the owner's token (as for mocks); course creation and
    publishing of a course stay with the platform admin. OK?
11. Course granularity: 13 courses (one per subject per language, §2 (b)) or two combined courses (§2b (d))? Recommendation
    (b); optionally the §2b hybrid (hub/catalog group «Предметные тесты»).

## 7. Owner answers (2026-12-17)

All recommendations accepted: (b) 13 courses (Q1, Q11) **with the §2b hybrid grouping «Предметные тесты» on the hub
and in the catalog** (new slice S3b, frontend-only), Q2–Q7, Q9, Q10 as recommended. Q8: the first test of each subject
course is free, the next ones paid (the studio sets the tier per test after publish; no code change).

## 8. Results (2026-12-17)

- S1 `subject-s1` f3717461, S2 `subject-s2` da897836, S3 + S3b `subject-s3` 25d3e71a + 615f9801, S4 docs 12931b9e;
  merged into `lms`, deployed together as `main` 12931b9 (backup `backup-2026-12-17-before-subject-courses`). Backend
  suite 5529 passed / 67 skipped; CI all 7 checks green (e2e after reruns of unrelated flaky specs).
- Production check: 13 `ort_subject` courses, all draft, `exam_family=ort`, B `subject` math/physics/chemistry/biology/
  history/english/russian (ru) and math/physics/chemistry/biology/history/kyrgyz (ky), `template_settings.subject_key`
  as §3.4; grants `ort, ort_subject`; main ORT courses unchanged (ru 10, ky 4 published mocks).
- Agent decisions: §3.7 sites decided one by one (all mean «locked ORT course»; also `content/permissions.py`,
  `modules/service.py`); legacy `subject` exports convert into the subject course; a subject course's template block
  lists only its own section key; seeded titles identical in en/ky/ru; mock label «Предметный тест» across Сегодня, hub,
  Прогресс; the «Откройте Уроки» card hidden while Уроки is hidden; `examTabs.check.ts` created.
- UI_CONTRACT touched: §4 (tabs, owner Q4), §5.2 (empty card hidden), §5.3 (estimate help), §6 (one heading per group).
- Not built: subject picker for `ort_subject` in the create-course UI. Production journey (§7.3) after the first upload.

