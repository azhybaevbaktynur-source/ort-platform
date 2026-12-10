# Exam space: «один экзамен — одно пространство» (design, step 2; 2026-12-06)

**Status:** built 2026-12-08 (E1–E5 deployed behind the allowlist switch, see `e5-rollout.md`; the switch, the linked lesson courses and the implicit exam membership removed 2026-12-10 by `one-course-per-exam.md` slice 3); the text below predates the build. Tabs and «Сегодня» change per `../state/CONSISTENCY_AUDIT_2026-12.md` §4 and §7.

Context: `docs/archive/2026-12-07_STUDENT_UX_REVIEW_2026-12.md` item 9 (direction approved), mockups
`docs/archive/2026-12-07_STUDENT_UX_REVIEW_2026-12_screens/mock_exam_space_{1440,375}.png`. Step 1 (items 3B, 4C, 5C, 7B inside the
lesson course: stages, `course_modules.subject`, one lesson = one page, inline checks) is assumed built. Nothing here
is built yet: the owner reviews this document first.

## Part A. For the owner (plain summary)

**What changes for a student.** Today ORT in Russian is two courses the student must join one by one («ОРТ (на
русском)» with the tests, «Подготовка к ОРТ (рус.)» with the lessons), two sidebar rows, two progress numbers and a
«Записаться» button inside a course they already chose. After this step the student has **one exam**: the sidebar
group **«Мои экзамены»** shows «ОРТ (рус.)» (and «ОРТ (кырг.)» if chosen); inside it four tabs:

| Tab | What it is |
|---|---|
| **Сегодня** | one «Далее» card (the next lesson or the open test), one «Пробный ОРТ» card, five bars М1 · М2 · Аналогии · Чтение · Грамматика, and the **Прогноз** (an estimated score range, only after a full mock) |
| **Путь** | the lesson course(s) of the exam as the plan by stages from step 1; the student never joins them: being in the exam is enough; Pro modules show the Pro mark as today («первый модуль бесплатно» stays the studio's choice) |
| **Тесты** | today's test library: mocks and section practice in the full player, ORT rules untouched |
| **Прогресс** | one block per ORT part (lessons done, check accuracy, weak topics, mock history, «Повторить ошибки»), then today's «Повторение» (Отмеченные · Ошибки) over the whole exam |

Teacher and school courses stay courses («Мои курсы» under the exams). Nothing about the ORT exam itself changes: the
section order and timers, the player, the scoring (60–245, percentile, golden certificate) and the import format are
the same code, only read.

**The two decisions behind it.**
1. *How lessons get into the exam without a second join.* The platform creates the lesson-course membership itself
   (an ordinary enrolment with the source «через экзамен») the first time the student opens the exam space, and
   again whenever a new lesson course is linked. The student never sees it; every feature that is counted per course
   (progress, analytics, mistakes, Pro locks, privacy export) keeps working unchanged. See B.1 for why this beats
   "reading through the exam".
2. *What the Прогноз is.* The score of the latest full mock, as a range («примерно 150–170 баллов»), using at most the
   last three full mocks of the last 60 days. Lesson checks and section practice do **not** move it (they are short,
   untimed and uneven), they move the five bars. It disappears when the newest full mock is older than 60 days. B.4.

**What the owner needs to answer** (defaults in effect if silent): section D, Q1–Q10.

**Size and order.** Five slices (section C.5), each deploys alone behind a flag; the old screens stay until the flag
is on. About a week of agent work after step 1. Risks: C.6.

## Part B. Design

### B.1 The exam is the unit

**Data model stays.** An exam = an exam-prep course (`courses.template_key = 'ort'`, `student_layout = exam_prep`).
Its lesson courses = published platform courses with `courses.exam_course_id = exam` (TEACHER_TO_STUDENT_MAP 2.2;
only platform courses can be linked, so a teacher's course never becomes part of an exam). Nothing is merged in the
database; the student *sees* one space.

**Membership: implicit enrolment, not read-through.** Chosen: an active exam student gets a real `enrollments` row in
every published linked lesson course (`role = student`, `state = active`, new `source = 'exam'`,
`content_language` copied from the exam enrolment). Why not "read access through the exam enrolment": everything
per-student is keyed by `enrollment_id`, not by course: `module_item_progress`, `module_states` (gating evaluator),
`attempts.enrollment_id` (the engine, `not_test_enrollment` in every staff aggregate), submissions and grades, the Pro
`Gate` (`is_test_student`), `course_goals`, the privacy registry. Read-through would mean a second identity in each of
those paths (and in `can(ctx, A.COURSE_READ)`), with a new class of bugs; implicit enrolment changes one thing, who
creates the row and when.

Rules (service `enrollments/exam_membership.py`, one idempotent function `ensure_exam_enrolments(db, user, exam)`):
- Runs (a) inside `join_open` / catalog join of an exam course; (b) at the start of `GET /courses/{exam}/space`
  (B.2), the one read that may write: at most `LESSON_COURSES_MAX` = 20 EXISTS checks, an INSERT only when a row is
  missing (first visit after deploy, or after a new link). No backfill migration: existing students are healed on
  their next visit. (c) Removed lesson courses (unpublished, unlinked, deleted) are left as they are: the row is
  harmless and keeps the student's progress if the course comes back.
- Only `source = 'exam'` rows are implicit. A student who joined «Подготовка к ОРТ (рус.)» by hand earlier keeps that
  row (`source = open`); the function sees an active row and does nothing. Both look the same in the space.
- Leaving the exam (`POST /courses/{exam}/leave`, today's «Покинуть курс») also removes (`state = removed`) that student's
  `source = 'exam'` rows in its lesson courses, in the same transaction; hand-joined rows stay. There is no «Покинуть»
  for a lesson course inside the space.
- `UniqueConstraint(course_id, user_id)` makes concurrent first visits safe: INSERT … ON CONFLICT DO NOTHING (PG) /
  `OR IGNORE` (SQLite), as `seeds.py` already does.
- Test students (Student view) get **no** implicit rows (the unique "one active test student per course" index would
  collide with the lesson course's own test student). Student view of an exam shows the four tabs with the test
  student's exam data; «Путь» is a listing; opening a lesson there goes to that lesson course's own Student view (Q7).

Effects, feature by feature (all unchanged in code; the exam space reads several courses at once):
- *Progress, analytics, Повторение*: today per course. The exam space passes the list `[exam] + linked` to the
  functions that already take several courses (`visible_assessments_in`, `activity_in`, `_progress`, `_modules_next`)
  and to `count_open` / the mistakes page via `_in_courses`. Grades: lesson checks are `placement = lesson`
  (no grades, as today); mocks keep their released grades.
- *Teachers and admins*: the lesson course's People page shows the student with the source «Через экзамен» (new label);
  rosters, hand-ins, announcements work as for any student. No change for teacher courses.
- *Pro*: untouched. A paid module (`course_modules.access_tier = paid`) is locked for a student without an active pass
  by `modules/gate.py`; «первый модуль бесплатно» is simply the first module being `free`. «Путь» draws the Pro mark
  and the course Pro callout once (top of the tab), as the Уроки tab does today.
- *Privacy*: `enrollments` are already in the registry (`keep_tombstone`); `source` is a fixed code. Export shows one
  more enrolment row per lesson course. Nothing new to register.
- *Data on production*: the two ORT exam courses get nothing written; «Подготовка к ОРТ (рус.)» (private, published)
  gets student rows as students open the space. The Kyrgyz lesson course joins when it is published and linked.

**Several lesson courses per exam.** «Путь» stacks them in today's order (`published_at` ascending, `lesson_courses()`),
each as one block «<course title>» with its stages inside; with exactly one course the block header is dropped
(the mockup). Stage numbering restarts per course. The «Далее» card takes the first not-done lesson of the first
course that has one. An explicit admin order (`courses.exam_path_position`) is deferred until a second course exists
(Q2).

**Sidebar and hub.** Group **«Мои экзамены»** = the student's exam-prep courses in enrolment order (`activated_at`
ascending; stable, SUX-1), then group **«Мои курсы»** = the remaining courses minus linked lesson courses of exams the
student is in (a lesson course joined by hand *without* its exam stays a course). The hub `/home` shows one card per
exam: progress = lessons done over the linked courses, next step = the «Далее» of the space, last result = the
newest mock. `BootstrapStudentOut.lesson_courses` and the exam's «Курсы с уроками к экзамену» section go away in
slice E4. Phone bottom bar unchanged (Главная · Продолжить · Каталог · Ещё).

**Catalog.** A linked lesson course is not a catalog entry any more: the exam's catalog card carries «N уроков · M
тестов» summed over its linked courses, and «Выбрать» joins the exam only (the lesson rows follow on first open).
`/courses/catalog/{lc}` of a linked course redirects to `/courses/catalog/{exam}`. Unlinked lesson courses stay as
they are. `GET /courses/{exam}/lesson-courses` stays for staff (the admin link screen) and goes out of the student
bootstrap.

**URLs** (the exam keeps its id; frontend redirects in the old route's `page.tsx`, query kept, as STUDENT_IA 3.7):

| Route | Becomes |
|---|---|
| `/courses/{exam}` | **Сегодня** |
| `/courses/{exam}/path` (new) | **Путь**; `#c-{lc}` a course block, `#m-{id}` a module |
| `/courses/{exam}/tests` | **Тесты** (kept) |
| `/courses/{exam}/progress` | **Прогресс** (the route exists; today it redirects to analytics); `#review` = Повторение, `?tab=mistakes` kept |
| `/courses/{exam}/lessons` | → `/path` |
| `/courses/{exam}/analytics`, `/saved` | → `/progress`, `/progress#review` (`?tab=` kept) |
| `/courses/{lc}`, `/courses/{lc}/lessons` (exam student of a linked course) | → `/courses/{exam}/path#c-{lc}` |
| `/courses/{lc}/modules/{m}/items/{i}`, `/pages/{id}`, `/assessments/{a}`, `/attempts/{id}[/result]` | kept (one lesson = one page), rendered inside the exam frame with Путь current |
| `/courses/{lc}/*` for a non-exam student (hand-joined, no exam) | today's course space, unchanged |
| teacher / general courses | unchanged (`CourseFrame`) |

**Step 3 (duplicates that go when the flag is on).** The «Курсы с уроками к экзамену» section and `LessonCourses`
cards; «Записаться» inside a linked course; the hub cards of linked lesson courses; «О курсе» on the lesson course's
Уроки (step 1 already moves it to Обзор; the exam's Обзор is now Сегодня, so «О курсе» lives only on the catalog
card); the exam's `ExamHeaderBlock` progress bar (the strip replaces it); the second Pro callout; «Готовы начать» and
«Начало работы» cards on the exam Обзор (their content becomes the «Далее» card's empty states); the title shown three
times at 375 px (header once, no breadcrumb, h1 = tab content).

### B.2 Сегодня

One read, `GET /courses/{exam}/space` → `ExamSpaceOut`:
```
greeting: {name, line}                          # «Сегодня один урок и короткая проверка.» from `next`
next: {kind: resume|lesson|mock|open_path|pro,  # exactly one
       title, subject, minutes, href, locked}
mock: {assessment_id, title, minutes 215, items 150, status: none|not_started|in_progress|done,
       attempt_id, last: {value, at}, locked, available: bool}
parts: [{key: math_1|math_2|analogies|reading|grammar, mastery: 0..100|null,
         lessons: {done,total}, accuracy: {graded, value}|null}]        # B.5
forecast: {low, high, based_on: n, newest_at} | null                      # B.4
```
«Далее» (`next`), in this order: (1) `resume`: the student's open attempt in any of the exam's courses (mock first,
else a check; `_open_attempt` over the course list); (2) `lesson`: the first not-done lesson of the path
(`_modules_next` over the linked courses, path order), with its inline check as part of the lesson; a Pro-locked lesson
is still shown, with the Pro mark and the button «Открыть Pro» (kind `pro`; Q3); (3) `mock`: no lesson left (or no
lesson course yet) and a mock not taken or taken longest ago (today's `start` / `retake`); (4) `open_path`: nothing to
do («Откройте Путь»: no linked course, no tests; the production state of «ОРТ (на кыргызском)» today). One primary
button on the card («Продолжить»); the greeting line names what the card holds.

«Пробный ОРТ»: the exam's `ort_main` assessments, `placement = tests`, not practice, published and live. The card
shows the one that applies: an open attempt («Продолжить», timer still running), else the first not taken (free
first, then paid with the lock as today), else the one taken longest ago («Пройти ещё раз», with «Последний: 143 ·
12 ноя»). `minutes` = the sum of the published version's section minutes (ORT: 215 = «3 ч 35 мин»), `items` = its
item count. No mock published (production today): the card stays with «Пробные тесты появятся здесь» and no button.
Starting one opens today's full player (ORT rules, «Сохранить и выйти»).

The strip: five rows from `parts` (B.5); the Прогноз pill at the top of the strip (B.4), or the hint «Пройдите
пробный тест полностью, чтобы увидеть оценку» when null. «Подробнее во вкладке Прогресс» links to `/progress`.

### B.3 Путь and Тесты

«Путь» = `GET /courses/{exam}/path` → `PathOut {courses: [{id, title, stages: [...step 1's shape...], pro: bool}]}`;
the stage/lesson/check shapes, the by-part chips and the «Текущий этап» rule are step 1's (item 4C), read per linked
course with the student's own (implicit or hand) enrolment, concatenated. The chips filter across courses. «Тесты»
is today's `TestsPage` on the exam course (`/exam-prep` + `/exam-prep/library`), unchanged, with the Пробный card's
status chips; section practice sets stay there («Тренировки»).

### B.4 Прогноз (predicted score)

Owner rules: only after at least one **full mock**; labelled as an estimate; a range, never one number.

**What counts as a full mock (usable).** An attempt where: the assessment is `preset = 'ort_main'`, `placement =
tests`, not practice, in the exam course; `status = graded`, not a preview, not a test student; all five
`attempt_sections` rows are closed (`closed_at` set, any `close_reason`: `manual`, `timeout`, `submit`: a section
that ran out of time is finished); each of the five sections has at least `SECTION_MIN_GRADED` = 10 answered items
(`attempt.result.sections[*].answered`, the rule `SectionBar.rated` already uses), so a mock where a section was
skipped is "finished" but not usable; the submission is released and the results policy shows results now
(`_released`, `assessment_results_visible`: the same rule as every score the student sees). Voided attempts never
count.

**Inputs** (all stored already): the attempt's scaled score `attempt_grades.display_value` (60–245, the `ort_main`
scheme v1: raw ratio → piecewise curve, half-even rounding; `grading/seeds.py`, `registry.py`), `submitted_at`.
Per-section values (`attempt_grades.sections`, `result.sections`) are used by B.5, not by the forecast.

**Computation** (pure function `exam_prep/forecast.py`, no DB; ≤ 3 rows read by one statement):
1. Take the usable mocks of the last **60 days**, newest first, at most **N = 3**: scores s₁ (newest), s₂, s₃.
2. Centre c = recency-weighted mean: weights 3, 2, 1 (one mock: c = s₁; two: (3s₁ + 2s₂)/5).
3. Half-width h: one mock → **10 points**; two or three → max(8, (max − min)/2), capped at 25.
   Why 10: the scheme's percentile block says SD = 30 on the 60–245 scale; a 150-item test with reliability about
   0.9 has a standard error of about 30 × √0.1 ≈ 9.5 points. Two mocks of the same student that differ by more than
   that widen the band; the floor 8 keeps the range honest when two mocks happen to agree.
4. low = c − h, high = c + h, each rounded to the nearest 5 and clipped to 60..245. Equal ends are moved apart by 5.
5. Output `{low, high, based_on: n, newest_at}`; the UI shows «Оценка: примерно 150–170 баллов» (ky/en equivalents),
   with the tooltip/line «по N пробным тестам, последний 12 ноября; это оценка, не прогноз результата ОРТ».

**What does not move it (v1).** Lesson checks (5 untimed questions of one topic), section practice sets and
`ort_subject` tests: they are not the exam, their difficulty is uneven, and mixing them would make the band look
more precise than it is. They move the five bars (B.5). Trend arrows («+8 к прошлому») are deferred; the history
chart in Прогресс shows the mocks.

**Hidden when**: no usable mock in the last 60 days (also when an older one exists: «Прогноз устарел: пройдите
новый пробный тест»); the student has an open mock attempt (the pill stays; nothing changes until it is graded).
Never shown to staff in Student view with the test student's data unless the test student has a usable mock (same
rule).

**Limits (stated in the help text, one sentence).** The platform's mocks use its own question bank and the
platform's conversion table (`ort_main` v1), not the official test or the official table; the official result may
differ by more than the band. A band of ±10 covers roughly two of three retakes, not all. No percentile in the pill
(Q4): the percentile block is a normal model (mean 150, SD 30) of the scale, not the distribution of this year's
candidates, and a second number would weaken the "estimate" message.

### B.5 Прогресс per ORT part

Five parts in ORT order: `math_1` (М1), `math_2` (М2), `analogies`, `reading`, `grammar`. Two signals per part, both
over the exam course **and** its linked lesson courses:

1. **Lessons done, L** = done lessons / total lessons of published modules whose `course_modules.subject` (step 1;
   values `math`, `analogies`, `reading`, `grammar`, `general`) maps to the part. A `math` module counts toward **both**
   М1 and М2 (the module cannot tell them apart); `general` counts nowhere (the intro and strategy modules). Done =
   today's `module_item_progress` facts (`lesson_courses` already sums them). Locked (Pro) modules count in the total,
   so a free student sees the honest ceiling (Q5).
2. **Check accuracy, A** = correct / graded over answers in the last **90 days**, with the one answer definition of
   `progress/service.py` (final, non-preview attempts on assessments whose results are visible; `correct` = 1,
   `partial` = 0.5; blank never counts), grouped by part. The part of an answer: `bank_questions.section` when it is
   one of the five keys (mocks and section practice carry it); otherwise the module's subject of the check's lesson,
   and for `math` the question type decides: `comparison` → М1, anything else → М2 (the content rule: М1 is always
   quantitative comparison, М2 always multiple choice). Lesson checks therefore split math the same way the tests
   do. `rated` = at least 10 graded answers (`SECTION_MIN_GRADED`); below that A is shown as «мало данных».

**Mastery %** (the number on the bars) = round(0.5 × L + 0.5 × A); with A unrated, mastery = round(0.5 × L) and the
Прогресс row says «пройдите проверки, чтобы учесть точность». No lessons and no answers → null, the row shows «—».
Simple on purpose: no decay, no difficulty weights; if the owner wants Khan-style mastery later it is a new formula
in one function.

The Прогресс tab, per part: the bar and the two numbers («Уроки 12 из 20 · Точность 71 % (34 ответа)»), the mock
section history (the per-section scaled values of the last three usable mocks from `attempt_grades.sections`, in
ORT section order), weak topics of that part (today's `by_topic` filtered by part, rated first), and two buttons:
«Повторить ошибки» (→ `/progress#review?tab=mistakes&section=<key>`, today's mistakes list with a section filter) and
«Тренировать» when a practice set of that section exists (`_section_practice`). Below the parts: the mock history
chart (today's `history`), the goal (`exam_goals`, target score), then **Повторение** (today's `SavedPage`, Отмеченные
· Ошибки, over all the exam's courses).

### B.6 i18n and accessibility

New keys (en/ky/ru, parity script): `student.nav.myExams` («Мои экзамены» / «Менин экзамендерим» / «My exams»),
`exam.tabs.{today,path,tests,progress}` («Сегодня / Бүгүн / Today», «Путь / Жол / Path», «Прогресс / Прогресс /
Progress»), the Далее kinds, the mock card strings, `exam.forecast.{label,range,basedOn,stale,none,limits}`,
`exam.parts.{math_1,math_2,analogies,reading,grammar}` (short: «М1», «М2», …), `exam.mastery.{fewData,noData,
lessonsOf,accuracy}`, `enrollment.source.exam` («Через экзамен»). Tabs are a `<nav aria-label>` of links with
`aria-current`, as today; the bars are `<meter>`-like rows with the text value, never colour only; the forecast
pill has the full sentence as its accessible name.

## Part C. Data, API, slices, risks, rollout

### C.1 Migration (`0040_exam_space`, after step 1's `0039`)

- `enrollments.source` CHECK `source_valid`: add `'exam'` (drop and recreate the constraint; SQLite `create_all`
  reads the model). No new table, no new column, no data step. Forecast and mastery are computed on read.
- If step 1 did not add `course_modules.subject` (varchar(16), nullable, CHECK in the five values), it is added here.

### C.2 Backend (additive; `route_inventory.py` policies on the exam course, `course:course.read`)

| Route | Shape | Statements |
|---|---|---|
| `GET /courses/{exam}/space` | `ExamSpaceOut` (B.2) | ensure (≤ 20 EXISTS), open attempt (1), next lesson (2, `_modules_next`), mock card (2), parts (2: lessons by subject, answers by part), forecast (1), goal (1) |
| `GET /courses/{exam}/path` | `PathOut` (B.3) | step 1's outline read × linked courses (≤ 20; today ≤ 2) |
| `GET /courses/{exam}/progress` | `ExamProgressOut`: `parts[]` with topics and mock sections, `history`, `goal`, `open_mistakes` | parts (2), topics (1), mocks (1), history (1), mistakes count (1) |
| `GET /courses/{exam}/mistakes`, `/saved` | today's per-course routes gain `?scope=exam` (the course list) and `&section=` | unchanged + 1 predicate |
| `GET /me/bootstrap` | `student.courses`: linked lesson courses of the caller's exams dropped; `features.exam_space` flag; `HomeCourseOut` adds `exam_space: true` on exam courses; `lesson_courses` kept until E4 | 0 new |
| `POST /courses/{exam}/leave` | also removes `source = 'exam'` rows (B.1) | +1 UPDATE |

Authorization: every read checks `can(ctx, A.COURSE_READ, exam)` from the DB (`lesson_courses.require_member`);
lesson-course reads keep their own enrolment check (the implicit row satisfies it). No new claims, no client state.
Performance: the space read is ≤ 12 statements, each bounded (`HISTORY_MAX`, 3 mocks, 20 courses); no per-item
loops; the answers-by-part statement is today's `progress` GROUP BY with a course list (PG index
`ix_attempts_user_course_final` applies per course).

### C.3 Frontend

`ExamFrame` (header: title, subtitle «Общереспубликанское тестирование · основной тест», four tabs; compact variant
for object pages) replaces `CourseFrame` when `course.student_layout = exam_prep && features.exam_space`, and for a
linked lesson course's object pages when the caller is an exam student (the course's `exam_course_id` is in the
bootstrap's exam list). Pages: `courses/[courseId]/page.tsx` (Сегодня), new `path/page.tsx`, `progress/page.tsx`
(replaces the redirect), redirects in `lessons`, `analytics`, `saved`. `StudentShell`: two groups. `CourseFrame`
and today's pages stay for every other course and for the flag off.

### C.4 Tests to require

Backend: implicit row created on exam join and on first space read, idempotent, concurrent-safe (PG test), never
for test students, never in a non-linked or unpublished course; leave removes only `source = 'exam'` rows; a
hand-joined row untouched; isolation (student A never reads B's forecast or rows; `tests/lms/isolation.py`); route
inventory; forecast unit tests (0/1/2/3 mocks, stale, skipped section, unreleased, void, clipping and rounding, equal
ends); mastery unit tests (math split by type, `general` ignored, unrated accuracy, locked modules in the total);
ORT parity, scoring parity and exam-rule e2e unchanged (`test_ort_parity.py`, `ort.spec.ts`); privacy export shows
the new rows. Frontend: `tsc`, i18n parity, `ort-visual.spec.ts` baselines re-approved only where the frame changed
deliberately; a new `exam-space.spec.ts` walking sign-up → catalog → exam → first lesson → first mock → Прогноз at
375 and 1440 px (the journey check, not single screens).

### C.5 Slices (each deploys alone, behind `LMS_EXAM_SPACE`, default off)

| | Slice | Contents |
|---|---|---|
| E1 | membership + space read | migration 0040, `ensure_exam_enrolments`, leave rule, `GET /space` with `next`, `mock`, `parts`; forecast function; tests |
| E2 | frame + Сегодня + Путь | `ExamFrame`, sidebar groups, Сегодня page, `GET /path` + page, redirects for `/lessons`; journey e2e |
| E3 | Прогресс | `GET /progress`, the tab, mistakes/saved scope and section filter, forecast pill with help text |
| E4 | hub, catalog, duplicates | hub cards per exam, catalog rule and landing redirect, `lesson_courses` out of the bootstrap, the step 3 list of B.1 removed |
| E5 | switch | flag on in production after the journey check on a copy of production data; flag code removed one release later |

### C.6 Risks

- *Reads that write* (E1): the space read inserts on first visit. Bounded and idempotent, but it is the one exception
  to "GET never writes"; documented in the module docstring and the route inventory comment. Alternative if the owner
  dislikes it: a `POST /courses/{exam}/open` the frontend calls once per session (Q1).
- *Content assumptions*: mastery needs `course_modules.subject` set by the studio; until then every module is
  `general` and the bars show only accuracy. The studio guide (`docs/rules/CONTENT_STUDIO_GUIDE.md` §2) gets the field.
- *Zero mocks on production* (review data finding): Сегодня shows the empty mock card and no forecast; nothing breaks,
  but the owner should re-upload at least one `ort_main` test before E5.
- *Analytics scope change*: cross-course numbers must match the per-course ones summed; a test asserts it.
- *Teacher-side surprise*: platform-course staff see students appear without a join action; the «Через экзамен» source
  label and a line in the course People header explain it.
- *Baselines*: ORT screenshot baselines of the exam Обзор/Уроки change; re-approve deliberately (AGENTS §6.9).

### C.7 Unchanged

ORT section order, timers, forward-only sections, the player, `ort_main`/`ort_subject` scoring and percentile,
golden certificate, CSV/zip import, the attempt engine, grading, gating, Pro passes and codes, the course/module data
model, teacher courses and their frames, organisations, the catalog data model (`exam_family`, `subject`).

## Part D. Owner questions (recommended default in bold)

| # | Question | Default |
|---|---|---|
| Q1 | Membership: implicit enrolment with `source = 'exam'` created on exam join and on first open (a GET that writes once), or an explicit `POST /open` from the frontend? | **implicit, on join + first open** |
| Q2 | Several lesson courses: order by publish date, or an admin-set position now? | **publish date; position when a second course exists** |
| Q3 | «Далее» points to a Pro-locked lesson: show it with «Открыть Pro», or skip to the next free lesson? | **show it with Pro** (the path is sequential; skipping hides what Pro gives) |
| Q4 | Forecast parameters: one mock ±10, 60-day window, at most 3 mocks, no percentile, no trend arrow in v1? | **yes to all** |
| Q5 | Mastery = 50 % lessons + 50 % accuracy, math lessons count for both М1 and М2, locked modules in the total? | **yes** |
| Q6 | Linked lesson courses leave the catalog as separate entries (the exam card carries their counts)? | **yes** |
| Q7 | Student view of an exam: listing only in «Путь», lessons open in the lesson course's own Student view? | **yes** |
| Q8 | Rollout: the agent switches the flag on after the journey check (no owner wait, AGENTS §6.10), or the owner looks first on a preview? | **agent switches on; owner may ask for a preview** |
| Q9 | Повторение as a block at the end of Прогресс (four tabs as in the mockup), or a fifth tab? | **block** |
| Q10 | Names: «Мои экзамены», tabs «Сегодня · Путь · Тесты · Прогресс»; Kyrgyz «Бүгүн · Жол · Тесттер · Прогресс»? | **as listed** |

## Part E. Owner answers (2026-12-07) and how they are built

| # | Owner answer | Built / proposed |
|---|---|---|
| Q1 | Create implicit enrolments on exam join and when an admin links a lesson course (for all its students), plus a one-time fill, so reads stay read-only; keep the GET self-heal only as a logged fallback if needed | **Built (E1).** Write hooks on every path that makes an exam enrolment active (open/catalog join, join code, invitation, admin add, enrollment form, role change) and on every change that makes a lesson course eligible (link, publish/reopen, visibility/enrollment mode, relist); one set-based `INSERT … ON CONFLICT DO NOTHING`; fill in migration 0040. **Kept the GET fallback, logged** (`exam_membership_missing`): an organisation being resumed has no hook, and a missed path would otherwise silently hide the whole Путь from a student; in the normal case the read writes nothing, and the load test treats any warning as a failure. Eligible = the existing student rule (linked, published, open-joinable): the private «Подготовка к ОРТ (рус.)» gets no rows until it is opened. With the flag off for a student, implicit rows are invisible on every student screen (their screens do not change); a hand join turns the row into a normal one. |
| Q2 | Publish date for now | as designed |
| Q3 | Show the Pro-locked lesson with «Открыть Pro», and «Сегодня» always also offers a free step | **Built (E1)**: `free_next` = a free mock (not taken, or taken longest ago) → a free section practice → mistakes review (open mistakes) → a free lesson not done; the card shows it as a second, secondary action under the Pro lesson. |
| Q4 | One mock ±15, two or three never narrower than ±10, 60 days, ≤ 3 mocks, no percentile, no trend; labelled an estimate from BilimSpace mock tests | **Built (E1)**: one mock ±15; two/three max(10, (max − min)/2) capped 25; label in E3: «Оценка по пробным тестам BilimSpace: примерно 150–180 баллов. Это не прогноз официального результата ОРТ.» |
| Q5 | No blended mastery; the bar = skill (check and test accuracy); lessons shown separately; honest when too little data; propose the display | **Proposed display below** (built in E3). API: `parts[] = {accuracy: {graded, correct, value, rated}, lessons: {done, total}}`, no mastery field. |
| Q6, Q7 | Yes | E4 / E2 |
| Q8 | Per-user flag first: on for the owner and test accounts, owner checks, then everyone | **Built (E1)**: `LMS_EXAM_SPACE` off / allowlist / on + allowlist in `platform_settings` (`GET/PUT /admin/features/exam-space`, audited). |
| Q9 | Block | E3 |
| Q10 | Names as listed; owner checks the Kyrgyz | E2 |

**Q5 display (proposal).** One row per ORT part, in ORT order, the same on «Сегодня» (compact) and «Прогресс»
(with details):

```
Математика 1 · сравнение          71 %
[███████████████░░░░░░]            точность · 34 ответа
Уроки 12 из 20
```

- The bar and the big number are **accuracy only** (correct ÷ graded, checks and tests of the last 90 days), coloured
  by the existing accuracy bands (< 60 % red, 60–84 % amber, ≥ 85 % green) plus the number as text.
- **Too little data** (fewer than 10 graded answers): no percentage and no coloured bar; a grey dotted bar and the
  text «Мало данных: 4 ответа из 10» / «Азырынча аз: 10 жооптун 4ү» / «Not enough yet: 4 of 10 answers», with a
  link «Пройти проверку» to the part's next check or practice. Zero answers: «Ещё нет ответов».
- **Lessons** are a separate plain line under the bar («Уроки 12 из 20»), never coloured and never part of the
  percentage; hidden when the part has no lessons (e.g. no `subject` set yet by the studio).
- On «Сегодня» at 360 px each row is two lines (label + number, bar); on «Прогресс» the row adds the mock section
  history and the weak topics.
