# Diagnostic onboarding and the personal study plan (design, 2026-12-07)

Owner request (2026-12-07): instead of the studio's manual first module («пройди диагностику и сам выбери модули по
ошибкам»), the student takes a diagnostic while onboarding and the platform proposes the study program itself.
Builds on step 1 (`STUDENT_STEP1_DESIGN.md`: stages, `course_modules.subject`, one lesson = one page + check) and
step 2 (`EXAM_SPACE_DESIGN.md`, E1 deployed: `GET /courses/{exam}/space` with `next`, `free_next`, `parts`,
`forecast`; E2 «Сегодня» and «Путь» = `GET /courses/{exam}/path` in progress). Nothing here is built yet.

**General by construction.** Every rule below reads two pieces of data from the generality audit's model
(`COURSE_GENERALITY_AUDIT.md`, slices G1 and G2): the exam's *profile* (parts, subjects, `part_of_answer`) with its
*topic list* (`taxonomy_topics`, with an exam weight per topic added here) and the *topic → module map*
(`module_topics`). ORT is the first configuration; an olympiad or НЦТ profile gets a diagnostic and a plan by
supplying the same data. Nothing ORT-specific is in these code paths beyond the ORT profile itself.

## Part A. For the owner

**What the student sees, step by step** (ru strings; ky/en in Part C.7).

1. **Catalog → «Выбрать»** an exam (as today). The first time the exam opens, instead of «Сегодня» the student lands on
   a three-step onboarding; every step has «Пропустить».
2. **«Когда экзамен?»** Date (prefilled from the course's exam date) and «Сколько часов в неделю?» (chips 2 · 4 · 6 ·
   8+). Both optional. Used only to size the plan.
3. **«Диагностика»** card: «≈ 45 минут, 48 заданий по 5 блокам (М1 · М2 · Аналогии · Чтение · Грамматика). Можно
   прерваться после любого блока и продолжить позже. Без таймера, без оценки в баллах.» Buttons: **«Начать»**,
   «Пропустить: начать с первого урока». Skippers get a small «Пройти диагностику (45 мин) → личный план» card on
   «Сегодня» until they do it.
4. **The test**: one question per screen in the normal inline style, no feedback between questions, a progress line
   «Блок 2 из 5 · Математика 2 · 3/8». After every block: «Продолжить» / «Закончить сейчас» / «Сохранить и выйти».
   Unanswered questions are never counted as wrong; a block the student did not reach stays «не измерено».
5. **«Твой план»** (the result page, free): per part a row «Математика 1 · 6 из 8 · уверенно», then **«С чего начать»**
   (2–4 weak topics, the modules that teach them), **«Скорее знаешь»** (modules offered as a short review instead of
   lessons), **«Уже знаешь»** (modules folded in the path; one tap restores any), and when a date is set: «До ОРТ
   22 недели · ≈ 3 ч в неделю · план помещается» or «не помещается: уберём N модулей тем, которые ты знаешь, в
   «если останется время»». One primary button «Открыть Путь», secondary «Начать первый урок».
6. **«Путь»** afterwards is the same path (stages, modules, lessons) with the plan drawn over it: chips «С этого
   начни» / «Короткая проверка» / «Уже знаешь» / «Если останется время» on modules, weak modules first inside each
   stage, folded modules collapsed. «Сегодня → Далее» follows the plan order. Pro modules keep the Pro mark; «Сегодня»
   keeps its free step.
7. **The plan keeps itself up to date**: every lesson check, section practice and mock moves the topic estimates
   (a mock counts fully, a lesson check half: it is five untimed questions right after the explanation). No second
   diagnostic needed. «Пройти диагностику заново» exists in «Прогресс» (after 30 days).
8. **Honesty**: with two questions per topic the page says «ориентир по 2 заданиям», shows words and dots, never a
   percent per topic; «Уже знаешь» is auto-applied only when the evidence is strong (4+ answers), otherwise the module
   becomes a 15-question «Обзор модуля» the student can pass to skip it. The forecast (Прогноз) is untouched: the
   diagnostic is not a mock and gives no score.

**Size**: five slices (Part D), ~1.5 weeks of agent work after E2 and the generality audit's G1/G2 (exam profile,
topic list); flag `LMS_DIAGNOSTIC` (allowlist, like exam space). **Studio**: tags topics per module (they already have them), uploads one diagnostic test per exam language,
retires m00 l04/l05 as lessons (Part C.8). Owner questions with defaults: Part E.

## Part B. Research (what others do, what fits us)

| System | Mechanism | Take for us |
|---|---|---|
| **Khan Academy** mastery and course challenge: skills at Not started → Attempted → Familiar → Proficient → Mastered; course challenge / unit test answers move several skills at once; Mastery Challenges use **2 questions per skill**: both right → level up, both wrong → down, split → unchanged ([mastery levels](https://support.khanacademy.org/hc/en-us/articles/115002552631), [mastery challenges](https://support.khanacademy.org/hc/en-us/articles/360037494231)). | The 2-per-topic rule is cheap, explainable and robust with tiny banks. Our estimate is a Beta posterior per topic (C.4), which is the same rule with a memory. |
| **Duolingo** placement: ~10-minute adaptive test that places the learner in the course; «Jump here» = a short quiz to skip a unit without losing progress ([placement](https://blog.duolingo.com/partial-credit-improvements-to-duolingos-placement-test/), [jump here](https://lingoly.io/duolingo-jump-here/)). | Skipping is *offered*, then *confirmed* by a short unit quiz. Our «Скорее знаешь → Обзор модуля» is the same idea; auto-skip only on strong evidence. |
| **ALEKS** (Knowledge Space Theory, Doignon & Falmagne 1985): the initial Knowledge Check asks 20–30 adaptive questions and infers the whole knowledge state from the prerequisite structure ([what is a knowledge check](https://www.mheducation.com/prek-12/support/knowledge/what-is-a-knowledge-check.html), [KST perspective](https://www.mheducation.com/content/dam/mhe/research/prek-12/essa-tier-4/aleks-practical-perspective-knowledge-space-theory.pdf)). | Inference through prerequisites needs a validated knowledge structure and large response data; we have neither. We take the *idea* (a weak prerequisite module stays before its dependants) via `module_prerequisites`, not the inference. |
| **College Board Bluebook + Khan Academy**: full-length practice test in Bluebook → score report → linked Khan practice by skill; the personalised plan comes from the linked test results ([Bluebook practice](https://satsuite.collegeboard.org/practice/practice-tests/bluebook), [Khan + Bluebook](https://blog.khanacademy.org/how-to-use-bluebook-tests-to-drive-real-sat-gains/)). | The mock is the gold signal and feeds the plan; we already have mocks with `section`/`topic` per question. Our mocks update the plan automatically (C.5). |
| **PrepScholar**: 60-question diagnostic over 45 skills, then a weekly guided plan that keeps adapting; recommends ≥ 40 study hours ([how it works](https://www.prepscholar.com/sat/s/how-it-works)). **Magoosh**: diagnostic quiz → recommended schedule (1/3/6-month, math- or verbal-focused), «take a diagnostic at the start and again at the end» ([GRE diagnostic](https://magoosh.com/gre/magoosh-gre-quantitative-diagnostic-test/), [schedules](https://magoosh.com/gre/6-month-gre-study-schedule/)). | A plan is a *schedule*: time to exam × weekly hours decides what fits; diagnostic length ≈ 1 question per skill is the industry norm for a one-sitting diagnostic. |
| **CAT / IRT**: adaptive tests need calibrated items; calibration error grows with small samples and small banks; the usual rule of thumb is 500–2000 responses per item ([Olea et al.](https://personal.unizar.es/barrada/papers/12_SJP_Olea.pdf), [review](https://pmc.ncbi.nlm.nih.gov/articles/PMC9228691)). Bayesian knowledge tracing (Corbett & Anderson 1995, [doi](https://doi.org/10.1007/BF01099821)) tracks per-skill mastery from a sequence of right/wrong answers with four parameters. | No IRT in v1: our banks are 20–150 items per topic and uncalibrated. A Beta-Bernoulli estimate per topic with source weights and time decay is BKT-light, runs in one GROUP BY and is explainable to a student. Adaptive selection can come later as a change inside one function once response data exists. |

**What fits a ~$30/month platform with a ~150-question exam and small banks**: a fixed, part-stratified form with
2 items per topic (ORT: 48), resumable in blocks; Beta estimates per topic; a plan that is an *overlay* on the
existing path (marks and order), sized by time to exam; updated from every graded answer; no model training, no
per-request heavy computation.

## Part C. Design

### C.1 Taxonomy: what this design reads (from the generality audit, slices G1 and G2)

Dependencies, not redesigned here (`COURSE_GENERALITY_AUDIT.md` §4, branch `generality-audit`):
- **G1, `ExamProfile` in code** (`app/lms/taxonomy/`): `profile.parts` (ordered `Part {key, label_key, short_key,
  icon}`; ORT = the five section keys from `ORT_MAIN_SECTIONS`), `profile.subjects` (`Subject {key, parts,
  split_by_type}`), `profile.neutral_subject`, `profile.mock_preset`, `profile.part_of_answer(section,
  module_subject, qtype)`. Resolver `profile_for(db, course)`: the template's profile, else the linked exam's, else
  None. The audit's optional `diagnostic_preset` field is taken as **`profile.diagnostic: DiagnosticSpec | None`** =
  `{items_per_topic: 2, seconds_per_item: 55, blocks: "parts"}`; ORT sets it, a profile without it has no diagnostic
  (plan from checks and mocks only).
- **G2, topics in the DB** (migration `0041_taxonomy_topics`): `taxonomy_topics (profile_key, part_key, key,
  title{en,ky,ru}, aliases, position, archived_at)`, **one list per profile shared by both ORT language courses**
  (studio drafts, platform admin approves over `/admin/taxonomy/{profile}/topics`); `module_topics (module_id,
  topic_id)` across the exam and its lesson courses (`PATCH /modules/{m} {topic_ids}` ≤ 10, 422 `topic_invalid`);
  `bank_questions.topic_id` set by every import when the text equals a key, a title or an alias. ORT: 24 topics
  (7+6+2+4+5) from the studio's `config/topics.json`; the ru and ky strings are the two titles of one row.

What this design **adds** to G2's table (migration `0042_diagnostic_plan`, C.2): `taxonomy_topics.weight` =
expected items per exam (ORT: the syllabus «на тест» column, e.g. «Алгебра: Уравнения и неравенства» 8.5, «Системы
уравнений» 1; default 1) and `taxonomy_topics.diag_items` (default `profile.diagnostic.items_per_topic`; ORT
analogies 4 + 2). Both editable on the admin topic API. A question's topic is `bank_questions.topic_id`; an answer
without one feeds its part only (`profile.part_of_answer`). No fuzzy matching anywhere.

**Scope of v1**: every course that resolves to a profile (ORT ru and ky today; an НЦТ or olympiad profile when added).
A teacher's course without a profile gets the same functions once the audit's G3 (teacher-defined parts, topics as
rows under the same resolver) exists; nothing in C.4–C.6 reads ORT constants.

### C.2 Data model (migration `0042_diagnostic_plan`, after G2's `0041`, additive)

```
taxonomy_topics     + weight NUMERIC(5,2) NOT NULL DEFAULT 1, + diag_items SMALLINT NOT NULL DEFAULT 2   (C.1)

assessments         placement CHECK gains 'diagnostic'      # not in «Тесты», not a lesson check, no grades
                    (preset none; untimed; `allowed_attempts` -1; `results_policy = after_submit`,
                     `show_correct_answers = false` until the plan page's «Разбор» is opened: C.6)

topic_estimates     user_id, course_id (the exam course), topic_id fk taxonomy_topics RESTRICT  PK
                    w_correct NUMERIC(8,3), w_total NUMERIC(8,3), n_answers INT, n_diag INT,
                    p NUMERIC(5,4), lo NUMERIC(5,4), hi NUMERIC(5,4), band VARCHAR(8), last_answer_at, updated_at
                    INDEX (user_id, course_id)

study_plans         user_id, course_id  PK; exam_date DATE NULL, weekly_minutes INT NULL,
                    diagnostic_attempt_id UUID NULL, diagnostic_state VARCHAR(12)   # none|skipped|partial|done
                    fits BOOL NULL, needed_minutes INT, available_minutes INT NULL, built_at, updated_at

study_plan_modules  plan (user_id, course_id) + module_id  PK; lesson_course_id;
                    mark VARCHAR(12)        # start_here | normal | review_first | known | optional
                    position INT            # plan order inside the module's stage
                    reason JSON             # {weak: [topic ids], strong: [...], unknown: [...]} for the UI text
                    overridden BOOL         # student restored / folded by hand; the builder never changes it
```
No new per-request computation: `topic_estimates` and `study_plan_modules` are written by events (C.5) and read by
`GET /plan`, «Сегодня» and «Путь» with one SELECT each. Both are derived data: a nightly or on-demand rebuild
(`scripts/rebuild_plans.py`, bounded per user) restores them from `attempt_items`. Privacy registry: both tables are
personal data (`delete_with_user`, exported as JSON); `study_plans.exam_date` is the student's own date.

### C.3 Staff and studio API (upload contract; to be copied into `docs/CONTENT_STUDIO_GUIDE.md` §6)

G2 already gives: `GET /taxonomy/{profile}/topics` (the studio maps its exact strings → `topic_id`), `PATCH
/courses/{c}/modules/{m} {topic_ids}` (≤ 10, 422 `topic_invalid`), the admin topic API, and `topic_id` set on every
imported question whose text matches a title or alias. This design adds:

| Route | Body → result | Rules |
|---|---|---|
| `/admin/taxonomy/{profile}/topics` (G2) | `+ weight?, diag_items?` on create/patch | platform admin, audited as G2 does; a topic referenced by `topic_estimates` can be archived, never deleted (G2's `RESTRICT`). |
| bundle zip import (existing) with manifest `kind: diagnostic` | → one assessment `placement = diagnostic`, title «Диагностика», items ordered by part (profile order) then by position | `course:content.manage`; the response carries `coverage: [{topic_id, items, planned: diag_items}]` and warnings `diag_under_covered` / `topic_unmatched` (a question whose text matched no topic); never refuses on coverage (the plan degrades, C.4). Items go to the exam course's bank with `source_ref` from the bundle; the engine, autosave and resume are the existing ones. 409 `diagnostic_exists` unless the manifest names the stored assessment id (re-upload = replace the version). |
| `GET /courses/{c}/plan-coverage` | staff: topics with no module (across the exam's lesson courses), modules with no topics (except `neutral_subject`), diagnostic coverage per topic, questions in the diagnostic without `topic_id` | the content checklist for the studio. |

Studio contract (one paragraph for the guide): every module carries `topic_ids` (the union of its lessons'
front-matter `topics`, resolved through `GET /taxonomy/ort/topics` by exact string; lesson-level topics stay in the
studio's `platform.json` for now, v2 may add them to page items); the diagnostic is one bundle per exam language with
`diag_items` questions per topic (ORT ru/ky: 48), its `topic` strings exact topic titles and `section` the part key,
**disjoint by text hash from every lesson check and every mock** (the studio already enforces 0 overlap for ru mocks;
ky de-overlap is in progress); re-upload is a PATCH by stored id. New topics: the studio proposes them to the platform
admin (one shared ORT list); it never invents a string that is not in the list.

### C.4 The diagnostic

- **Form**: fixed, stratified by part in `profile.parts` order; `diag_items` per topic (default
  `profile.diagnostic.items_per_topic` = 2); ORT = 48 questions ≈ 45 min (М1 14, М2 12, Аналогии 6, Чтение 8 = 2
  passages × 4, Грамматика 10; `minutes` = items × `seconds_per_item` 55 s, shown
  as «≈ 45 мин»). Fixed form (no adaptivity, no shuffle across parts) because the banks are uncalibrated and a fixed
  form makes two students' plans comparable and testable. `shuffle_choices` on.
- **Blocks**: one per part = the items' `section`; a pure UI grouping over the ordinary attempt (positions are
  contiguous per part). «Закончить сейчас» submits with the rest unanswered; «Сохранить и выйти» leaves the attempt
  open (resume via `next.kind = resume` as today; the sweep leaves untimed attempts alone). No time limit, no
  feedback until submit (so the plan page is the first place the key is seen).
- **When offered**: at the first open of an exam (onboarding), from the «Сегодня» nudge card while
  `diagnostic_state ∈ {none, skipped, partial}`, from «Прогресс → Пройти диагностику заново» when the last diagnostic
  is ≥ 30 days old (`DIAG_RETAKE_DAYS`) or the plan is ≥ 50 % done. A retake is a new attempt of the same form; its
  answers enter the estimates with full weight and the earlier diagnostic's answers keep decaying (C.5). Not offered
  while an open diagnostic attempt exists (resume instead).
- **Leakage**: a dedicated bank per exam, disjoint from checks and mocks (studio contract); the diagnostic never
  appears in «Тесты», practice facets (`BankQuestion` filters exclude the diagnostic's bank) or «Повторение»'s
  mistakes list (its answers are explained on the plan page's «Разбор», which is the existing `/review` after
  submit). A second form (B) is a later upload; the platform picks form `attempt_no % forms` when more than one exists.
- **Not an ORT mock**: `placement = diagnostic`, preset `none`, no sections/timers, no scaled score, no grade event,
  excluded from `_usable_mocks`, `history`, the forecast and `assessments_done`. ORT exam rules stay untouched.
- **Honesty on the result page**: per part «6 из 8» (counts, never a percent for < 10 answers, the E1 rule); per
  topic a word + dots (●●○ weak / ●●● mixed / ●●●● strong) and the line «Ориентир по 2 заданиям на тему. Точнее станет
  после проверок в уроках и пробного теста.»; unreached parts: «не измерено». No percentile, no score, no «готов на
  N %».

### C.5 Estimates and the plan (pure functions in `app/lms/plans/{estimate,build}.py`; constants in `plans/ids.py`)

**Topic estimate** (per student, course scope = exam + its linked lesson courses, or the standalone course):
```
evidence per graded answer (the one answer definition of progress/service.py; blank never counts):
  value v = 1 (correct) | 0.5 (partial) | 0 (wrong)
  source weight s = 1.0 diagnostic | 1.0 mock (ort_main / ort_subject, placement tests) | 0.8 section practice
                    | 0.5 lesson check (placement lesson: untimed, right after the explanation, best-of)
  age weight a = 0.5 ** (days_since / 90)   # half-life 90 days; answers older than 270 days are dropped
  w = s × a;  w_correct = Σ w·v;  w_total = Σ w;  n_eff = w_total
posterior Beta(α0 + w_correct, β0 + w_total − w_correct), α0 = β0 = 1.5
  p = mean; lo, hi = 10th / 90th percentiles
band: unknown  if n_eff < 1.5
      weak     if hi ≤ 0.60
      strong   if lo ≥ 0.60 and n_eff ≥ 4
      mixed    otherwise (sub-label «скорее знаешь» when p ≥ 0.65, «скорее нет» when p ≤ 0.4)
```
With exactly two diagnostic answers: both wrong → weak (hi ≈ 0.58); both right → mixed/«скорее знаешь» (p = 0.7,
lo ≈ 0.42: not enough to call it strong); one each → mixed. Four right (e.g. two diagnostic + a passed review) →
strong. The topic of an answer = `bank_questions.topic_id` (G2); an answer without one feeds only its part
(`profile.part_of_answer`, as `by_topic`'s «no topic» bucket today). The computation is one GROUP BY over the
student's `attempt_items` (the `progress.by_topic` statement grouped by `topic_id` with `answered_at` buckets for the
age weight), bounded by one student's answers; it runs on events, never on page reads.

**Module mark** (`build_plan`), for each published module with `module_topics` rows, in stage/position order:
- `start_here`: any topic `weak`, or ≥ half of its topics «скорее нет». Ordered inside its stage by
  Σ weight(weak topics) desc. The first `start_here` module of the current stage is what «С чего начать» names.
- `known`: every topic `strong` (needs n_eff ≥ 4 each: never from the diagnostic alone) → folded in «Путь», skipped
  by «Далее»; its lessons remain openable; «Вернуть в план» sets `overridden`.
- `review_first`: every topic `strong` or «скорее знаешь» and the module has a review quiz (`placement = tests`,
  «Обзор модуля»): «Далее» offers the review instead of the lessons; ≥ 80 % correct → the topics gain evidence,
  the next rebuild usually makes the module `known`; < 80 % → `normal` (the lessons). Without a review quiz → `normal`.
- `normal`: everything else, including every module with `unknown` topics and every module without topics
  (`profile.neutral_subject`, ORT `general`: intro, strategy; they are never skipped or demoted).
- Prerequisites: `module_prerequisites` and `sequential` stay authoritative (the gating evaluator is unchanged); the
  plan never orders a dependant before its prerequisite and never marks a prerequisite `known` while a dependant is
  `start_here` unless its own evidence is strong (the student still gets the shorter `review_first`).
- Pro: marks ignore `access_tier`; «Далее» keeps today's `next` (locked → `pro`) and `free_next` rules, now walking
  the plan order. The plan page shows «Pro открывает N модулей твоего плана» once.

**Time budget** (only when `exam_date` is known; `weekly_minutes` default 240 if unset, shown as an assumption):
`available = weeks_left × weekly_minutes`; `needed = Σ duration of lessons in modules not known (review_first counts
20 min) + reviews + MOCKS_PLANNED × mock minutes` (ORT: 3 × 215). If `needed > available`: mark modules `optional`
(«если останется время») in ascending order of Σ weight(topics) among `normal` modules whose topics are all
«скорее знаешь» or `mixed` with p ≥ 0.5, until it fits or no candidate remains; `start_here` and `unknown`-topic
modules are never demoted; `fits = needed ≤ available`. Weeks left < 2: the plan says «Сосредоточься на пробных
тестах и разборе ошибок» and marks only `start_here` modules.

**Rebuild triggers** (one function `plans.refresh(db, user_id, course_id)`, idempotent, in the same transaction):
diagnostic submit; any finalize of a check/practice/mock in the exam's courses (`engine.submit`/release hook; already
the place `module_states` are touched); module done; `PUT /plan` (date, hours, overrides). Cost: 1 GROUP BY + ≤ 100
modules × ≤ 20 topics in Python + 2 upserts. Debounce: `study_plans.updated_at` within 60 s → skip (a mock finalize
and its release hook fire twice). No celery, no cron; the rebuild script is for migrations/repairs. 6,000 concurrent
students = at most a few hundred finalizes per minute, each one bounded statement.

### C.6 Student API and UI

| Route (policy `course:course.read`, caller's own data) | Returns |
|---|---|
| `GET /courses/{c}/plan` | `PlanOut {diagnostic: {state, assessment_id, attempt_id?, minutes, blocks: [{part, items, answered}]}, exam_date, weekly_minutes, weeks_left, fits, needed_minutes, available_minutes, parts: [{key, diag: {correct, answered, planned}, band}], topics: [{topic_id, part, title, band, lean, n_answers, dots}], modules: [{module_id, course_id, mark, position, reason, overridden}], pro_locked_in_plan}` |
| `PUT /courses/{c}/plan` | `{exam_date?, weekly_minutes?, overrides?: [{module_id, mark: normal|known}]}` → `PlanOut`; validates date ≥ today, minutes 30..2400; triggers refresh |
| `POST /courses/{c}/plan/diagnostic/start` | start/resume the diagnostic attempt (engine `start_attempt`; 409 `diagnostic_missing` when the exam has none); `attempt_start_limit` applies |
| `POST /courses/{c}/plan/diagnostic/skip` | `diagnostic_state = skipped` |
| existing `GET /courses/{exam}/space` | `next`/`free_next` walk the plan order and skip `known`; `+ plan: {state: none|skipped|partial|done, nudge: bool}` |
| existing `GET /courses/{exam}/path` | `+ modules[].plan: {mark, reason}`; module order inside a stage = plan position |
| staff `GET /courses/{c}/people/{u}/plan` | the student's `PlanOut` (teacher/admin of the course; `course:grades.read`) |

UI (ru; 375 and 1440 px):
- `OnboardingView` (`/courses/{exam}/start`, shown by `ExamFrame` when `plan.state = none` and no override):
  three cards stacked at 375, side by side at 1440; date input + hour chips; the diagnostic card with the three
  figures (minutes, items, blocks) and the two buttons; «Пропустить» as text links. Returns to «Сегодня».
- `DiagnosticRunner`: reuses the inline-check components (one question, Cyrillic options, KaTeX) with no feedback,
  a block header and a progress line; passage questions show the passage above (scrolling on 375, two columns at
  1440 as the player does); the block-end sheet with the three choices. Autosave per answer (existing `PUT /answers`).
- `PlanResult` (`/courses/{exam}/plan`): part rows (counts + band word), «С чего начать» list (module title, weak
  topics as chips), «Скорее знаешь» list with «Пройти обзор (15 вопросов)», «Уже знаешь» folded list, the time line,
  «Разбор ответов» (→ `/attempts/{id}/review`), «Открыть Путь». At 375 px each list is a collapsible section.
- «Путь»: module row gains a mark chip; `known` modules collapse into one row «Уже знаешь: N модулей» per stage with
  «Показать»; `optional` modules render muted at the end of their stage.
- «Сегодня»: the «Далее» card follows the plan; the nudge card (secondary) while the diagnostic is not done; the
  greeting line names the plan step («Слабая тема: дроби. Сегодня урок 1 из модуля».)
- «Прогресс»: «Темы» block per part from `topics` (dots + word), «Пройти диагностику заново» when allowed.
- Teacher (platform course staff, person page): the plan summary (parts, marks); no class heatmap in v1 (Q6).

### C.7 i18n (en/ky/ru, parity script; namespace `plan.*`)

`plan.onboarding.{title,when,whenHint,hours,hoursChips,diagTitle,diagLine,start,skipToLesson,skip}`,
`plan.diag.{block,of,finishNow,saveExit,continue,notMeasured,unansweredNote}`,
`plan.result.{title,startHere,likelyKnown,known,optional,review15,restore,fold,openPath,firstLesson,timeFits,
timeNoFit,weeksLeft,perWeek,assumedHours,honesty,noScore,proOpens,retake,retakeWhen}`,
`plan.band.{unknown,weak,mixed,likelyYes,likelyNo,strong}` («не измерено / слабо / смешанно / скорее знаешь /
скорее нет / уверенно»; ky «ченелген эмес / алсыз / аралаш / билесиң окшойт / билбейсиң окшойт / ишенимдүү»; en
«not measured / weak / mixed / probably known / probably not / strong»), `plan.mark.*`, `plan.today.nudge`,
`errors.{topic_unmatched,diag_under_covered,diagnostic_exists,diagnostic_missing}`. Accessibility: dots carry the band word
as text; the block progress is `aria-live="polite"`; the mark chips are text, not colour only.

### C.8 What the studio changes (m00 l04/l05)

- m00 l04 «Диагностика: математика» and l05 «Диагностика: вербальная часть» (20 + 20, frozen) stop being lessons: the
  «найди номера ошибок в таблице» instruction contradicts the automatic plan. Their 40 items become the core of the
  diagnostic bundle (they were written for it: 10 М1 + 10 М2, verbal 20) and are **removed from m00** (the lesson
  checks' bank, so no item is in both); the studio adds the missing items to reach `diag_items` per topic (ORT ru: 8 more
  math for under-covered topics, analogies 6, reading 8, grammar 10 → 48) and uploads one `kind: diagnostic` bundle
  per language. l01–l03 (format, pace, how to use the course) stay as the free intro module.
- Every module gets `topic_ids` (union of its lessons' front-matter `topics`, resolved by exact string through
  `GET /taxonomy/ort/topics`; the studio's gates already force exact `topics.json` strings, which become the ru/ky
  titles of the shared ORT list). `GET /courses/{c}/plan-coverage` is their checklist: no topic without a module, no
  module without topics (except `general`), diagnostic coverage complete, no diagnostic question without `topic_id`.
- Mock bundles: unchanged (ru 37 bundles, 0 overlap with checks; ky de-overlap continues). Reviews «Обзор модуля»
  stay `placement = tests` (they are the `review_first` instrument).

### C.9 Performance, privacy, failure cases

- Reads: `GET /plan` 3 statements (plan, modules, estimates); «Сегодня»/«Путь» +1 each; all keyed by (user, course).
- Writes on events only (C.5), bounded; concurrent finalizes of one student: `study_plans` row lock
  (`SELECT … FOR UPDATE`, skip on SQLite) + upserts `ON CONFLICT DO UPDATE`.
- Failure cases: no profile → no diagnostic and no plan (the course behaves as today; G3 extends it); a profile
  without `diagnostic` or an exam without an uploaded diagnostic → onboarding shows only the date step and the plan
  is built from checks/mocks (`state = none`, no nudge); an archived topic → its `module_topics` and estimates are
  kept and ignored (logged once per rebuild as `plan_topic_archived`); a student in two exams (ru and ky) has two
  independent plans over the one shared ORT topic list.
- Privacy: estimates and plans are personal, exported, deleted with the user; never shown to other students;
  staff see them only through course-scoped permissions from the DB; test students (Student view) get a plan from
  their own attempts and no diagnostic nudge persistence beyond the reset.
- Never overclaim: no percent per topic below 10 answers; `known` never from the diagnostic alone; the result page
  and «Прогресс» repeat the one-sentence honesty line; the forecast rules of E1/Q4 are unchanged and the diagnostic
  is not an input to them (asked in Q8 only as a confirmation).

## Part D. Slices and tests (each behind `LMS_DIAGNOSTIC`, allowlist like `LMS_EXAM_SPACE`; off by default)

| | Slice | Contents | Tests that must pass |
|---|---|---|---|
| D1 | profile + topic extras (after G1, G2) | migration 0042 (`weight`, `diag_items`, placement value, the three tables of C.2), `profile.diagnostic` on `ExamProfile` (ORT set), `weight`/`diag_items` on G2's admin topic API, ORT weights data step from the syllabus «на тест» column, `plan-coverage`, route inventory, studio guide §6 text | unit: ORT profile has `diagnostic`, a profile without it yields no diagnostic; API: weight/diag_items validation, archive keeps estimates; coverage report rows; `alembic check` on PG |
| D2 | diagnostic import + attempt | bundle `kind: diagnostic` → assessment, coverage warnings; start/skip/resume; exclusion from Тесты, practice facets, mistakes, `_usable_mocks`, forecast, `assessments_done` | import coverage report; unanswered never graded wrong; the diagnostic never in any list or in the forecast (assert on JSON); ORT parity, scoring parity, exam-rule e2e unchanged |
| D3 | estimates + plan builder | `estimate.py`, `build.py`, `refresh` on finalize/release/module-done/PUT, `GET/PUT /plan`, staff plan read, rebuild script | unit tables: Beta bands at n = 0/1/2/4 (both-wrong → weak, both-right → mixed-likely, 4 right → strong), source and age weights, `known` never from diagnostic only, prerequisite order kept, `optional` cut never touches `start_here`/unknown, weeks < 2 rule, debounce; isolation (A never reads B); idempotent refresh; PG concurrency of two finalizes |
| D4 | «Сегодня»/«Путь» integration | `next`/`free_next` walk the plan, skip `known`; `path.modules[].plan`; nudge | `free_next` still free with a plan; `known` skipped, restored on override; `space` statement count unchanged + 1 |
| D5 | frontend | onboarding, runner, result page, path chips and folds, Прогресс topics, teacher person page; i18n; e2e `diagnostic-onboarding.spec.ts` (choose exam → date → 2 blocks → finish now → plan → Путь marks → a check moves a band) at 375/1440 | `tsc`, parity, e2e; UX check at 375 / 1440 / 1920 in ru (hard rule 10); ORT baselines re-approved only where the frame changed deliberately |

Order D1 → D2 → D3 → D4 → D5; D1–D3 in parallel worktrees are possible (D3 needs D1's tables). Flag on for the owner
and test accounts first, then everyone, as E1's `platform_settings` allowlist.

## Part E. Owner questions (recommended default in bold)

| # | Question | Default |
|---|---|---|
| Q1 | Diagnostic length: 2 questions per topic in resumable blocks (ORT 48 ≈ 45 min), or a short 1-per-topic form (24 ≈ 22 min) with weaker topic signals? | **2 per topic, blocks, «Закончить сейчас» after any block** |
| Q2 | Skippable at onboarding, with a persistent (secondary) nudge on «Сегодня» until done? | **yes** |
| Q3 | m00 l04/l05: retire them as lessons and move their 40 frozen items into the diagnostic bundle (no item in both), or keep them as optional self-checks and write 48 new items? | **retire and reuse** (one source of truth; students should not do the same 40 twice) |
| Q4 | May the plan demote modules to «если останется время» when the time to the exam is too short? (Never weak or unmeasured topics.) | **yes** |
| Q5 | «Уже знаешь» auto-skip only on strong evidence (4+ answers); with diagnostic-only evidence offer the 15-question «Обзор модуля» instead of the lessons? | **yes** |
| Q6 | Teacher view in v1: per-student plan on the person page only, class topic heatmap later? | **per student only** |
| Q7 | Ask exam date and weekly hours during onboarding (both skippable; course exam date as default)? | **yes** |
| Q8 | Forecast stays exactly E1/Q4 (the diagnostic never moves it)? | **yes** |
| Q9 | Retake allowed after 30 days or when ≥ 50 % of the plan is done; same form; old answers decay (90-day half-life)? | **yes** |
| Q10 | Topics: one shared ORT list (G2), the studio drafts, the platform admin approves; `weight` and `diag_items` live on that list; teacher courses get diagnostics only after the audit's G3? | **yes** |
| Q11 | Source weights: mock 1.0, diagnostic 1.0, practice 0.8, lesson check 0.5? | **yes**, constants in one file, revisit after the first 200 students |
