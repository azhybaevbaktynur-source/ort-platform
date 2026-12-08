# Course generality audit: what is ORT-only, what is general, and one model for both

**Status:** built 2026-12-08 (G0, G1, G2 deployed).

Owner request 2026-12-07: "Are the features we integrate applied to any course or only to ORT? ORT-specific things
must stay, but general features must apply properly to all courses." Audit of branch `lms` at `f1b2a9e` (migration head
`0040_exam_space`). Docs only; no code changed. Inputs for: exam space E2/E3 (`exam-space.md`) and the
diagnostic onboarding (`diagnostic.md`, branch `diag-design`).

## 0. For the owner (one page)

**What is general and works for every course.** Courses, modules, pages, videos, lesson checks, stages ("этапы"),
tests, practice sets, Повторение (mistakes and saved questions), quiz statistics, the gradebook, Pro/free modules,
the catalog and course icons. A chemistry or olympiad teacher gets all of this.

**What is ORT-only, and correctly so.** The exam rules: the order and timers of the five sections, forward-only
sections, scaled score, percentile, golden certificate, the ORT import format. They are switched on by the ORT course
template. A new teacher course never gets them. The exam-prep page and the new exam space (Сегодня / Путь / Прогресс,
the forecast) are only on ORT exam courses and their lesson courses, so a teacher course does not see them either.

**What is wrong today.** The lesson plan from the step-1 redesign (subject chips, subject icons, "Математика · Урок 2
из 11") is a general feature, but its list of subjects is ORT's: Математика, Аналогии, Чтение, Грамматика, Общее.
This list is built into the database and every screen. In practice:

1. In any course the teacher's module settings offer only these five subjects. "Химия" is rejected (checked: 422).
2. When a module has no subject, the system guesses it from the first word of the title. In a literature course
   "Reading list: Tolstoy" becomes "Чтение", and in a chemistry course "Math warm-up" becomes "Математика", with
   ORT chips and icons (checked with a test run). Every other module shows "Общее" with a light-bulb icon.
3. The question editor in every course suggests ORT section names (math_1, analogies, ...).
4. When a teacher uses their own section names (e.g. "Органика"), the student's mistakes, saved questions and weak
   topics show a raw label `sections.Органика`. The study-time chart shows only ORT sections and puts everything
   else into "Другое".
5. The exam space code writes the ORT part list, "ort_main" and the 60–245 scale as constants. The older exam-prep
   page reads them from the ORT template, so the exam space is a step backwards. A second exam (НЦТ, olympiad) would
   mean editing code in many places.
6. Topics are free text in the question's language. The Kyrgyz and Russian ORT courses cannot share topic
   statistics, and the diagnostic cannot link a weak topic to the lessons that teach it.

**The fix (one model).** Each exam gets one **exam profile**: its parts (for ORT the five sections), its lesson
subjects (Математика covers М1 and М2) and its topics. ORT is the first profile. It is written in code, locked, and
built from today's ORT constants, so ORT behaves exactly as now. Topics live in the database because they are
content, and modules and questions link to topic ids. A course gets the profile of its template (the ORT courses) or
of the exam it is linked to (ORT lesson courses). An ordinary teacher course has no profile: no ORT subjects, no
guessing, no ORT chips. Its sections show under the names the teacher wrote. Every feature (plan chips, exam space
parts, analytics, practice, diagnostic) reads the profile instead of constants. A test with a non-ORT course fails
if any ORT name leaks.

Questions for you are in §8, each with a recommended default.

## 1. Taxonomies found (the root cause)

There are five separate "which subject" notions. Only one of them reads from data:

| # | Name | Where | Values | Driven by |
|---|---|---|---|---|
| T1 | question section | `bank_questions.section` (`content/models.py:189`, free text ≤ 40) and `assessment_sections.key` | ORT keys suggested; anything allowed | data (good) |
| T2 | module subject | `course_modules.subject` (`modules/models.py:87`, CHECK at `:93`) | `math, analogies, reading, grammar, general` (`modules/ids.py:105`) | **constant, every course** |
| T3 | course subject + exam family | `courses.subject`, `courses.exam_family` (`courses/exam_families.py:9-12`) | `ort, nct` / 10 school subjects | code registry (fine) |
| T4 | exam parts | `exam_prep/space_schemas.py:14` `PART_KEYS` | the 5 ORT main sections | **constant** |
| T5 | template exam sections | `CourseTemplate.exam_prep_sections` (`templates/base.py:66-67`, `templates/ort.py:42-44`) | ORT main sections | **template data (the right pattern)** |
| T6 | analytics groups | `frontend/.../progress/analyticsData.ts:10-24` | math / language / other, ORT colours | **constant, every course** |
| T7 | topic | `bank_questions.topic` (`content/models.py:187`, free text, import default "General"/"Салыштыруу", `importers/ort_csv.py:220`) | per language text | data, no ids |

Two different "math"s exist: T2 `math` (an ORT lesson subject covering М1 + М2) and T3 `math` (a catalog subject
course). They never meet in code today, but a design that merges "subject" names must keep them apart.

## 2. Inventory and classification

Classes: **(a)** correctly ORT-only (fixed exam rules, AGENTS §6.9): keep. **(b)** general feature with an ORT-shaped
taxonomy: generalize. **(c)** general and fine. **(d)** broken or surprising for a non-ORT course.

### 2.1 Backend

| Place | What | Class |
|---|---|---|
| `assessments/rules.py:11-28` `ORT_MAIN_SECTIONS`, `ORT_SUBJECT_KEYS`, `ORT_SECTION_RULES`; `:91` rules applied only for `ORT_PRESETS` | section order, timers, type rules (М1 comparison) | a |
| `templates/ort.py` (locked, `lock_scope=ALL_LOCK_FIELDS`), `templates/general.py`, `templates/registry.py` | template = code; general courses get preset `none` only | a / c |
| `grading/seeds.py` `ort_main`/`ort_subject` schemes; `assessments/schemas.py:20` `Preset` | scaled score, percentile, certificate | a |
| `content/importers/ort_csv.py`, `importers/rules.py`, `content/types/choices.py:271` | ORT import format, М1 column rule | a |
| `ort/seed.py` | two platform ORT courses | a |
| `exam_prep/layout.py:21-23` `is_exam_prep` (template `student_layout`) | exam-prep page only for template courses | c (pattern) |
| `exam_prep/service.py:114-116, 174, 341` | section bars, scale, weakest section read from the template | c (pattern) |
| `exam_prep/space_router.py:42-43` | space: flag, member, then `require_exam_prep` (404 for others) | c |
| `exam_prep/space.py:54` `MOCK_PRESET = "ort_main"` (used `:215`, `:391`) | the mock = ORT preset, not `template.exam_prep_preset` | b |
| `exam_prep/space.py:271-301` `_lessons_by_part`, `:304-314` `part_of` | `math` -> М1 + М2; `comparison` -> М1; T2 -> T4 mapping in code | b |
| `exam_prep/space.py:322, 337, 362, 426`, `space_schemas.py:14` | `PART_KEYS` constant for parts, accuracy, practice order | b |
| `exam_prep/forecast.py:25-26` `SCALE_MIN/MAX = 60/245` | ORT scale as constant (the exam-prep page reads it from the scheme) | b |
| `exam_prep/space.py:374-375` | `_usable_mocks` reads `template.exam_prep_sections` | c (pattern) |
| `modules/ids.py:105-116`, `modules/models.py:86-93`, `modules/schemas.py:38` | module subject enum + DB CHECK for every course | **b / d** |
| `modules/plan.py:33-48` `fallback_subject` | title first-word guess, any course, any language | **d** |
| `modules/schemas.py:406` `ModuleStudentOut.subject` never null | every module of every course has a subject (`general`) | d |
| `courses/exam_families.py`, `courses/service.py:372-398`, `catalog_router.py:84, 162` | catalog by exam, platform-admin only | c |
| `courses/service.py:345-367` `_check_exam_link`, `courses/lesson_courses.py` | lesson course -> exam-prep target | c |
| `courses/service.py:186-190` | an ORT course gets `exam_family="ort"` | c (family and template are two keys for one exam: §3.5) |
| `courses/service.py:424`, `catalog_router.py:213`, `enrollment_forms/service.py:53`, `applications.py:216`, `organizations/shared_banks.py:59,149`, `content/permissions.py:33`, `content/shared_banks_router.py:142`, `assignments/service.py:99`, `modules/service.py:1233` | `template_key == "ort"` checks | a in effect; low-grade b (should be template capabilities) |
| `progress/service.py:265-286`, `:442-516`; `practice/service.py:257`; `statistics/*`; `analytics/*` | group by `bq.section` / `bq.topic` as data | c |
| `access/*` Pro passes, `module.access_tier` | platform-path rule, not ORT | c |
| `modules` stages (`course_stages`), lesson units, inline checks | general | c |

### 2.2 Frontend

| Place | What | Class |
|---|---|---|
| `lib/lms/templates.ts` `templateUi()` | "components never test for ort"; general = no section list | c (pattern) |
| `lib/lms/stages.ts:8`, `lib/lms/inlineTypes.ts:64-65`, `lib/lms/modulesTypes.ts:19-20` | three copies of the ORT subject list | b |
| `components/lms/modules/OutlineDialogs.tsx:102-104` | module settings: subject select with the ORT list, every course | **d** |
| `components/lms/modules/plan/plan.ts:17` `CHIP_SUBJECTS`, `SubjectChips.tsx:21-60`, `LessonRow`, `ModuleRow`, `NextCard.tsx:70` | chips and badges from the ORT list | b |
| `components/lms/modules/LessonView.tsx:271-272, 402` | meta "Общее · Урок N" in any course | d |
| `lib/lms/contentTypes.ts:29-32` `ORT_SECTIONS` used by `QuestionCardForm.tsx:157-158`, `BankFilters.tsx:41-42` | ORT suggestions in every course (bypasses `templateUi().sectionKeys`) | d |
| `components/lms/practice/PracticeList.tsx:24-28` | section tags only for ORT keys | d (minor) |
| `components/ui/SectionTag.tsx:32` used by `MistakesList.tsx:57`, `SavedPage.tsx:78`, `TopicCards.tsx:62` | `t("sections.<key>")`; a missing key renders the raw key (`lib/i18n/context.tsx:192`) | **d** |
| `components/lms/progress/analyticsData.ts:10-24, 130-134`, `ActivityCards.tsx:138-156`, `TopicCards.tsx:122-128` | ORT colours/order; others lumped into "Другое"; math/language split | b / d |
| `lib/lms/courseMarkKey.ts:14-31`, `lib/lms/examFamilies.ts`, `CatalogView.tsx` | course icons and catalog chips from T3 | c |
| `components/lms/examPrep/*` (`SectionBars`, `NextCard`) | read sections from the API | c |
| ~15 `ui.key === "ort"` checks (`assessments/page.tsx:28`, `bank/page.tsx:32`, `useQuestionTypes.ts:10`, `ModuleOutlineEditor.tsx:178`, ...) | ORT behaviour switched by key, not capability | a in effect; low-grade b |
| i18n `sections.*` (12 ORT keys), `modules.plan.subject.*` (5) | labels of T1/T2 ORT values | a (labels) / b (the only labels) |

## 3. What a teacher sees today (a chemistry course, an olympiad course)

Checked by reading the code paths and by a scratch TestClient run on SQLite (general course, `template_key = NULL`;
the script was not committed):

```
STUDENT module {'en': 'Reading list: Tolstoy'}      -> reading  (title)
STUDENT module {'en': 'Math warm-up for chemists'}  -> math     (title)
STUDENT module {'en': 'Organic chemistry'}          -> general  (title)
STUDENT module {'en': 'Grammar of chemical names'}  -> grammar  (title)
teacher POST module subject=chemistry -> 422 (literal_error: math|analogies|reading|grammar|general)
teacher POST module subject=analogies -> 201 (accepted in a chemistry course)
```

1. **Course creation.** The general template is used. No presets, no ORT import, no exam-prep page (fine).
2. **Module settings.** "Предмет": Математика / Аналогии / Чтение / Грамматика / Общее. A chemistry teacher either
   leaves it empty or picks a wrong ORT label. "Химия" cannot be chosen.
3. **Student Уроки tab** (`PlanView`, the general lesson page for every course). Chips appear for whichever ORT
   words start module titles. Every other module gets a light-bulb "Общее" badge, and the lesson meta says "Общее".
   For an olympiad course with modules "Математика: комбинаторика" and "Чтение задач" the student gets ORT chips
   "Математика", "Чтение" that mean nothing in that course.
4. **Question bank.** The section field suggests "Математика I (Сравнение)", "Аналогии и дополнения", ... If the
   teacher picks one, the analytics then split the course into ORT "Математика" and "Язык" cards. If they type their
   own ("Органика"), students see pills `sections.Органика` in Ошибки, Отмеченные and Слабые темы, and the study-time
   chart shows a single grey "Другое" bar.
5. **Exam space, forecast, exam-prep page.** Not shown (404 / standard layout). Correct for a teacher course. But
   an НЦТ exam course (family `nct` exists in the catalog) cannot get them without code edits in `space.py`,
   `forecast.py` and the frontend constants.

## 4. Proposed model: the exam profile

### 4.1 Decision

One **exam profile** per exam: a code-defined, locked description of the exam's parts and lesson subjects, plus a
DB list of topics. The course template points to it, and courses resolve it at read time. Reasons, compared with
the alternatives:

- *Parts and subjects in the DB, editable* (against): ORT parts are fixed exam rules (§6.9), and scoring, timers and
  the import format are code already. A DB copy could drift from `ORT_MAIN_SECTIONS` without anything failing.
  Templates are code (`registry.py:1`) and the profile belongs with them.
- *Keep constants and gate everything by `is_exam_prep`* (against): this fixes nothing for general courses (T2 and T6
  are not gated) and leaves NCT and olympiads as copy-paste work.
- *Topics in code* (against): topics are content. The content studio writes and changes them, they need three
  languages, and modules and questions must link to stable ids. So topics go in the DB, keyed by profile.

### 4.2 Shape (code, `backend/app/lms/taxonomy/`)

```python
@dataclass(frozen=True)
class Part:            # a scored part of the exam (ORT: the 5 main sections)
    key: str           # == assessment section key / bank_questions.section ("math_1")
    label_key: str     # i18n "sections.math_1"
    short_key: str     # i18n "exam.parts.math_1" («М1»)
    icon: str          # icon name, frontend maps name -> component

@dataclass(frozen=True)
class Subject:         # a lesson grouping of modules (ORT: math, analogies, reading, grammar)
    key: str           # == course_modules.subject
    label_key: str     # "modules.plan.subject.math"
    icon: str
    parts: tuple[str, ...]                    # math -> ("math_1", "math_2")
    split_by_type: dict[str, str] = {}        # {"comparison": "math_1"}; else parts[-1]

@dataclass(frozen=True)
class ExamProfile:
    key: str                                  # "ort" (== template key == exam_family, §3.5 / Q4)
    parts: tuple[Part, ...]                   # display + practice order
    subjects: tuple[Subject, ...]
    neutral_subject: Optional[str]            # "general": intro/strategy, counts nowhere
    mock_preset: Optional[str]                # "ort_main" (== template.exam_prep_preset)
    legacy_title_words: dict[str, str] = {}   # today's SUBJECT_FALLBACK_WORDS; ORT only, removed after backfill

    def part_of_answer(self, section, module_subject, qtype) -> Optional[str]: ...   # today's space.part_of
    def parts_of_subject(self, subject) -> tuple[str, ...]: ...
```

- `taxonomy/profiles/ort.py` builds `ORT_PROFILE` **from** `ORT_MAIN_SECTIONS` and today's `MODULE_SUBJECTS`. It
  defines no new constants, so the ORT parity tests keep proving the same thing.
- `CourseTemplate` gains `profile: Optional[ExamProfile]` (ORT: `ORT_PROFILE`; general: None).
  `exam_prep_sections` becomes `tuple(p.key for p in profile.parts)` (same value).
- **Resolver** `taxonomy.profile_for(db, course) -> Optional[ExamProfile]`:
  1. the course's template profile;
  2. else, if `course.exam_course_id` is set, the profile of that exam course's template (ORT lesson courses: they
     have no template by rule, `courses/service.py:360`);
  3. else None.
  The resolver does one `db.get` at most. Bulk readers (space, home) pass the exam's profile down and never resolve
  per row.
- The forecast scale comes from the mock preset's scheme version (`exam_prep/service._scales`). It is passed into
  `forecast.forecast(..., scale=(lo, hi))`, so 60/245 are no longer literals.

### 4.3 Topics (DB, migration `0041_taxonomy_topics`, additive)

```
taxonomy_topics   id uuid pk, profile_key varchar(32) not null, part_key varchar(40) not null,
                  key varchar(64) not null, title json not null ({en,ky,ru}), aliases json not null default '[]',
                  position int not null, archived_at timestamptz null, created_at, updated_at
                  UNIQUE (profile_key, key); INDEX (profile_key, part_key, position)
module_topics     module_id fk course_modules ON DELETE CASCADE, topic_id fk taxonomy_topics ON DELETE RESTRICT,
                  PRIMARY KEY (module_id, topic_id); INDEX (topic_id)
bank_questions    + topic_id uuid null fk taxonomy_topics ON DELETE SET NULL; INDEX (topic_id)
```

- `part_key` must be a part of the profile (service check; the profile is code, so there is no FK). Max 300 topics
  per profile (`limit_reached`), and lists are paginated.
- `aliases`: the free-text topic strings that already occur in imports, in any language ("Бөлчөктөр", "Дроби").
  Import (ORT CSV, bundle, general CSV) sets `topic_id` when the bank's course resolves to a profile and the text
  equals the key, a title value or an alias (case-folded). The ORT import format does not change. `topic` stays as
  free text for display and for courses without a profile.
- `bank_questions` is the mutable head and versions stay immutable, so topic linking never needs a new version.
- Backfill: `scripts/backfill_topic_ids.py --dry-run` reports matched and unmatched counts per profile. There is no
  automatic run in the migration (Neon data, owner-visible). `module_topics` starts empty; the studio fills it.
- Who writes topics: platform admins (`/admin/taxonomy/{profile}/topics`, audited) and the content studio over the
  same API. Teachers of ORT lesson courses link modules to existing topics but never create them.
- General courses: no topics table rows; `topic` free text as today.

### 4.4 API changes

| Endpoint | Change |
|---|---|
| `CourseOut` | + `profile: ProfileOut \| null` = `{key, parts[{key,label_key,short_key,icon}], subjects[{key,label_key,icon,parts}], neutral_subject}`. Small and code-defined; no extra request. Resolved by §4.2 (lesson courses get the exam's). |
| `POST/PATCH /courses/{c}/modules` | `subject`: `str \| null`, validated against `profile.subjects` (+ neutral). Course without a profile: non-null → 422 `subject_not_available`. Unknown key → 422 `subject_invalid`. + `topic_ids: list[uuid] \| null` (≤ 10, same profile, not archived; 422 `topic_invalid`). |
| `ModuleStudentOut` / `ModuleStaffOut` | `subject: str \| null` (null without a profile; a stored value outside the profile reads as null and never 500s); `subject_source` stays; + `topic_ids`. Title fallback only when `profile.legacy_title_words` is non-empty (ORT) |
| `GET /taxonomy/{profile}/topics?part=&cursor=&limit=` | course members of a course with that profile, and staff; paginated |
| `POST/PATCH/DELETE(archive) /admin/taxonomy/{profile}/topics` | platform admin, audited `taxonomy.topic_*` |
| `GET /courses/{exam}/space`, E3 `GET /progress` | parts from `profile.parts` in profile order; each step carries `part` (server-mapped), the frontend never maps subject → part |
| analytics `by_section`, `by_topic` | + `topic_id` when set; general courses unchanged (raw strings) |

The `course_modules.subject` CHECK stays while ORT is the only profile with subjects (it equals the ORT list). When a
second profile brings other subject keys, a migration drops the CHECK and the service validation (above) is the only
gate. On SQLite the model's `CheckConstraint` is removed at the same time.

### 4.5 Frontend changes

- `lib/lms/profile.ts`: `useProfile()` reads `course.profile`. It replaces `SUBJECTS` (×3), `CHIP_SUBJECTS`,
  `SECTION_ORDER`, `SECTION_FILL`, `MATH_SECTIONS`, `LANGUAGE_SECTIONS`, `SubjectIcon`'s key map (now name → icon).
- One label helper `sectionLabel(t, key)`: `t("sections."+key)` if the key exists, else the raw key. `SectionTag`,
  `ActivityCards`, `TopicCards`, `PracticeList`, `NextCard` and the mistakes filter use it, so a raw
  `sections.X` never shows again.
- Without a profile: `ModuleSettingsDialog` hides the subject and topic fields, `PlanView` shows no chips (stages
  only), badges show the module number instead of an icon, and `LessonView` meta drops the subject.
- With a profile (ORT and its lesson courses): exactly today's screens, plus a topic multi-select under the subject.
- Question editor and bank filter datalists use `templateUi().sectionKeys` (ORT: today's list; general: the bank's
  own used sections from `GET /practice/facets`-style facets, or none).
- Analytics: profile courses use profile parts for order, colours and grouping (math/language cards become the
  profile's subject groups: М1+М2 → Математика). General courses colour their own sections in first-seen order
  from one fixed categorical ramp (max 5 + "Другое") and show one topic card.

### 4.6 Teacher UI summary

| Course | Module "Предмет" | Topics | Section suggestions | Student chips |
|---|---|---|---|---|
| ORT exam course / ORT lesson course | the ORT 4 + Общее | ORT topics (pick) | ORT keys | as today |
| Teacher course (chemistry, olympiad) | hidden | hidden (free-text topic on questions) | own used sections | none; stages only |
| Future НЦТ/olympiad template | its profile's subjects | its topics | its section keys | its chips |

## 5. Tests that guard it

1. **Non-ORT course end to end** (`tests/lms/test_course_generality.py`). A general course with modules titled
   "Reading list", "Math warm-up", "Grammar of names". Questions with sections "Органика" and `math_1`. One
   student with answers. Assert:
   - the student outline `subject` is null everywhere, with no title guessing;
   - module PATCH `subject: "analogies"` → 422 `subject_not_available`;
   - `CourseOut.profile` is null;
   - `GET /space` → 404;
   - analytics `by_section` returns the raw keys;
   - practice facets return the raw keys;
   - no field anywhere in these payloads holds a value from the ORT part or subject lists, except where the
     teacher typed it (`math_1` section).
2. **ORT unchanged.** Snapshot the ORT exam space, the ORT student outline (subjects, `subject_source`) and the
   exam-prep page payload before G1. G1 must reproduce them byte for byte. The existing scoring, importer and
   exam-rule parity tests stay green.
3. **Lesson course inherits.** A platform lesson course linked to an ORT exam resolves `profile.key == "ort"`, keeps
   the title fallback, and accepts subject `math`. After unlinking: profile null, and a stored subject reads as null.
4. **Constant leak guard (backend)** `tests/test_no_ort_constants.py`. Scans `app/**/*.py` for the string literals
   `"math_1" "math_2" "analogies" "grammar" "ort_main"` and fails outside an allow-list (`taxonomy/profiles/ort.py`,
   `assessments/rules.py`, `content/importers/*`, `content/types/choices.py`, `ort/*`, `grading/seeds.py`,
   `assessments/schemas.py`, `templates/ort.py`).
5. **Constant leak guard (frontend)** `scripts/check_ort_constants.py` (CI next to the i18n parity check). Does the
   same over `frontend/src/**/*.ts(x)`. Allow-list: `lib/lms/contentTypes.ts` (LEGACY_UI only), `assessmentTypes.ts`,
   `gradingTypes.ts`, `*.check.ts`, `app/[lang]/dev/**`.
6. **Topics.** Profile scoping (an ORT topic cannot attach to a general course's module: 422). Archive keeps links.
   The import alias mapping covers ky and ru texts mapping to one id. Pagination. Audit rows.

## 6. Slice plan (order, size)

| Slice | Contents | Size | Depends |
|---|---|---|---|
| **G0 stop the leak** | Backend: title fallback only for ORT-resolved courses (an inline resolver, same rule as §4.2), subject write refused without a profile, student `subject` nullable. Frontend: `sectionLabel` helper, datalists from `templateUi`, hide the subject select and chips without a profile, analytics colours for own sections. Tests 1 (partial), 4, 5. No migration. | S–M | none; coordinate the plan components with E2 (Путь likely reuses `PlanView`) |
| **G1 profile in code** | `app/lms/taxonomy/` (+ ORT profile from today's constants), resolver, `CourseOut.profile`, exam space reads the profile (`PART_KEYS`, `MOCK_PRESET`, `part_of`, forecast scale), frontend `useProfile()` replaces the list copies. Tests 2, 3. No migration. | M | before E3 if possible |
| **G2 topics** | migration 0041, admin/studio topic API, module topic select, import alias mapping, backfill script (dry run), analytics by `topic_id`. Test 6. | M–L | G1; unblocks the diagnostic |
| G3 (owner Q1) | teacher-defined parts for ordinary courses: `course_parts` rows behind the same resolver (profile from DB, `locked = false`) | M | G1 |
| G4 cleanup | template capabilities instead of `key == "ort"` (`forms_allowed`, `shared_banks_allowed`, `preset_exams_on_course_page`, `question_types`) | S | none |

Breaking change to watch: G0 makes `ModuleStudentOut.subject` nullable. The ORT frontend already treats missing as
`general` (`plan.ts:51-53`). New code (E2 Путь) must accept null.

## 7. What exam space E2/E3 must not hard-code

1. No part list in the frontend. Render `parts[]` in API order and label it with `exam.parts.<key>` through one
   helper with a raw-key fallback. No `["math_1", ...]` arrays, and no `SECTION_ORDER` reuse.
2. No subject → part mapping in the frontend. The server sends `part` on steps and rows (`part_of` stays server-side
   and moves into the profile in G1).
3. New queries use `template.exam_prep_preset`, never `"ort_main"` or `MOCK_PRESET`. Section history comes from
   `template.exam_prep_sections`.
4. No 60 / 245 / 150 / 30 in new code. Read the scale from the scheme (`exam_prep/service._scales`). The E3
   forecast help text takes the numbers as parameters.
5. Icons for parts and subjects come from one name → icon map keyed by the profile's `icon`, not by part key.
6. `GET /path` and the Путь page must work with `subject: null` and with modules without a stage.
7. The mistakes and saved section filter (E3) takes any section string. Labels go through the helper.
8. Do not add more sentinel values to `SpaceStepOut.subject` (today `"mock"`; and `practice` puts a section key
   there). Use `kind` and a separate `part` field.
9. No `template_key == "ort"` checks. Use `is_exam_prep(course)` or the profile.
10. i18n: new part labels go under `exam.parts.*` for the ORT keys only. Other profiles add theirs; there is no
    generic "five parts" copy.

What the diagnostic design can rely on (after G1 + G2): `profile.parts` (ordered), `profile.subjects` with
`parts`/`split_by_type`, `taxonomy_topics` per part with three-language titles, `module_topics` (topic → modules
teaching it, across the exam and its lesson courses), `bank_questions.topic_id` (question → topic), and
`profile.part_of_answer()` for answers without a topic. A diagnostic preset per profile, if needed, is one more
optional field (`diagnostic_preset`) on `ExamProfile`.

## 8. Owner questions (recommended default in bold)

1. **Ordinary teacher courses: should the teacher be able to define their own sections (chips, analytics groups)?**
   **Not now: hide subjects in teacher courses (G0). Add G3 when a teacher asks; the model allows it without
   rework.**
2. **Who writes the ORT topic list, and is it one list for the Kyrgyz and Russian ORT courses?** **The content studio
   drafts it and a platform admin approves it in the admin area. One list per exam with en/ky/ru titles, shared by
   both ORT courses.**
3. **Title guessing ("Математика" in the title → subject Математика):** **set stored subjects on all ORT and
   ORT-linked modules once (studio/admin, dry run first), then remove the guessing. Until then it works only in ORT
   courses.**
4. **Make "exam family" (catalog) and the exam profile one key, so an НЦТ course gets the exam-prep page and exam
   space only when an НЦТ profile with its rules exists?** **Yes. The НЦТ profile is added when its rules (sections,
   timers, scoring) are known. Until then НЦТ courses are catalog-grouped ordinary courses.**
5. **Ordinary courses that already use ORT section keys on questions (e.g. `math_1`):** **keep them and their
   labels. No data change.**
