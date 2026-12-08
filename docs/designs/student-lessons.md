# Student step 1: plan by stages, one lesson = one unit, inline checks (design, 2026-12-06)

**Status:** built 2026-12-07 (student step 1 deployed).

Owner-approved items of `docs/archive/2026-12-07_STUDENT_UX_REVIEW_2026-12.md`: **3B** («О курсе» only on Обзор; «Далее» + two figures),
**4C** (plan by stages + subject chips), **5C** (one lesson = page + video + check on one page, with A's player),
**7B** (inline checks). Approved visuals: `docs/archive/2026-12-07_STUDENT_UX_REVIEW_2026-12_screens/mock_lessons_{1440,375}.png`,
`mock_lesson_{1440,375}.png`. Content comes from `~/ort-content-studio` through the API (§8). ORT exam rules, the
full-screen player and the ORT importers are untouched.

Vocabulary. **Lesson unit** = a page item that may own one video item and one check (a quiz item whose assessment has
`placement = lesson`). **Attached item** = a video or check with `lesson_item_id` set. **Own row** = any non-header
item that is not attached (legacy lessons, module reviews, unattached checks keep working as own rows).

## 1. Decisions

1. Stages are stored rows (`course_stages`, trilingual title), subject is a column on `course_modules`; both optional.
2. **Fallback is computed at read time, never written**: the studio's re-upload is the source of truth. Subject from the
   module title's first word; modules without a stage are shown ungrouped; a leading «NN. » is stripped from a module
   title in student outputs only while that module has no stored `subject` (= pre-step-1 content).
   «Only while no subject» was replaced by owner D3 2026-12-08: the student title always loses a leading «NN. ».
3. Lesson link = `module_items.lesson_item_id` (self FK, same module, owner is a page, ≤ 1 video + ≤ 1 check).
4. **Lesson done = the page item is done** as today (`viewed` fact, or its completion requirement). The check and the
   video are shown as states, never required for «done»: one fact, no new writes, gating/evaluator unchanged.
5. The outline keeps attached items in `items` (with `lesson_item_id`) so older clients, home «next» and the gating
   evaluator do not change; `up_next` and `progress` skip them on the server.
6. Progress figures: `progress.done/total` = own rows that are not lesson checks (for the lesson course: lessons);
   `checks_done/checks_total` = lesson checks (attached or not). Never a mixed total; the header uses `done/total`.
7. Inline checks reuse the attempt engine (start/resume, autosave, `practice.check_item`, `submit`). One new
   policy name `attempt_owner+ratelimit`. Inline only for `placement = lesson` with ≤ `INLINE_MAX_QUESTIONS` = 10
   questions; module reviews (15–20) stay `placement = tests` in the full player under «Тесты».
8. Staff writes use the modules permission `course:content.manage` (the brief's "course:update": module structure has
   always been `content.manage`; `course:update` is the settings permission).
9. Stage delete detaches its modules (one UPDATE) and returns 204; FKs stay `RESTRICT` as in the rest of the package.
10. Pro: the existing rule stays (first published module must be free, warning `first_module_pro`; the S3 access Gate
    locks `paid` modules). Locked lessons: lock icon + muted row, still a link to the lesson page; one `ProCallout`
    per screen (plan: under the «Далее» card; lesson page: the existing `ProLockCard`). No per-row buttons.

## 2. Data model: migration `0039_lesson_plan` (revises `0038_platform_announcements`)

Additive, short DDL; SQLite `create_all` through the models.

```
course_stages        id UUID PK, course_id UUID FK courses RESTRICT, position INT (dense 1..n, service-owned),
                     title JSON (LocalizedText, ≤ 200 chars per language), created_at, updated_at
                     INDEX ix_course_stages_course_id_position (course_id, position)
course_modules       + subject VARCHAR(16) NULL  CHECK subject IN ('math','analogies','reading','grammar','general')
                     + stage_id UUID NULL FK course_stages RESTRICT, INDEX ix_course_modules_stage_id
module_items         + lesson_item_id UUID NULL FK module_items RESTRICT, INDEX ix_module_items_lesson_item_id
```
`ids.py`: `MODULE_SUBJECTS`, `STAGES_PER_COURSE_MAX = 30`, `STAGE_TITLE_MAX = 200`, `INLINE_MAX_QUESTIONS = 10`,
subject fallback words (§4.2), error codes `lesson_link_invalid` (422), `lesson_linked` (409), `stage_not_found`
(404), `stage_other_course` (422). Downgrade drops the three columns/indexes and the table.

Invariants (service, tests): `lesson_item_id` → a live page item of the same module; the attached item is `video` or
an `assignment` whose assessment has `placement = lesson`; an owner has ≤ 1 attached video and ≤ 1 attached check; an
owner is never itself attached (no chains); a stage belongs to the module's course. None of this bumps
`rules_version` (nothing here is a gating rule; everything derived is read-time).

## 3. Staff API (S1; all `course:content.manage`, not in a sandbox, `limit_reached` caps as elsewhere)

| Method, path | Body → result | Errors |
|---|---|---|
| `GET /courses/{c}/stages` | → `{stages: [StageOut]}` (≤ 30, by position; no cursor needed) | |
| `POST /courses/{c}/stages` | `{title, position?}` → 201 `StageOut` | 422 `limit_reached` |
| `PATCH /courses/{c}/stages/{s}` | `{title?}` → `StageOut` | 404 `stage_not_found` |
| `PUT /courses/{c}/stages/order` | `{ids: [..all live ids..]}` → 204 | 422 `order_incomplete` |
| `DELETE /courses/{c}/stages/{s}` | → 204; its modules get `stage_id = NULL` | 404 |
| `PATCH /courses/{c}/modules/{m}` | + `subject?: Subject \| null`, `stage_id?: UUID \| null` (explicit null clears) | 404 `stage_not_found`, 422 `stage_other_course` |
| `PATCH /courses/{c}/modules/{m}/items/{i}` | + `lesson_item_id?: UUID \| null` | 422 `lesson_link_invalid` `details.reason ∈ {self, not_same_module, owner_not_page, owner_attached, kind_not_attachable, owner_has_video, owner_has_check}` |
| `PUT .../items/{i}/move` (existing) | moving an owner or an attached item to another module | 409 `lesson_linked` (detach first) |
| `DELETE .../items/{i}` (existing) | deleting an owner detaches its items (one UPDATE); deleting an attached item needs nothing | |
| `PATCH /courses/{c}/assessments/{a}` (existing) | `placement: tests` while a live attached item references the quiz | 409 `lesson_linked` |

`StageOut {id, position, title, modules_count}`. `ModuleStaffOut` + `subject`, `stage_id`; `ItemStaffOut` +
`lesson_item_id`; `ModuleIn`/`ModuleUpdateIn` + `subject`, `stage_id`; `ItemIn`/`ItemUpdateIn` + `lesson_item_id`
(on create too, so the studio can attach in one call). `duplicate_module` copies subject, stage and links (old id → new
id map). Routes in `modules/policies.py` (block `# --- STUDENT_STEP1 S1 ---`) and registered through
`route_inventory.py` as today.

## 4. Student read model (S1): `GET /courses/{c}/modules` (`ModulesStudentOut`)

No new endpoint: the plan, the «Уроки» hero, the lesson page and the header already read this payload (≤ 100 modules ×
≤ 200 items, one request, cached per enrollment by the evaluator). The whole evaluated outline stays one payload; the
client collapses stages. Additions:

```
ModulesStudentOut + stages: [{id, position, title, modules_total, modules_done}]   # by position; [] when none
                  + progress: {done, total, duration_s, checks_done, checks_total}  # §1.6
ModuleStudentOut  + subject: Subject            # stored, else fallback (never null in student output)
                  + subject_source: "stored"|"title"
                  + stage_id: UUID | null        # null = ungrouped (shown without a stage heading)
                  + number: int                  # = position; the UI prints it, never a title prefix
                  title: strips a leading /^\d{1,3}\.\s*/ from every language value (§1.2, owner D3)
ItemStudentOut    + lesson_item_id: UUID | null  # attached rows carry their owner
                  + lesson: {video_item_id, video_done, check_item_id, check: {assessment_id, questions,
                             state: "none"|"done", points, points_possible} | null} | null   # on an owner page only
                  (an attached quiz row keeps `link.assessment_id`; a locked row carries no `lesson` details)
ItemRefOut (up_next): never an attached row; module_title = the display title above
```
`check.points/points_possible` from the latest submission in `SUBMIT_MET_STATES` (`Memory.subs`, already loaded; the
UI shows «Проверка 4/5» when `points_possible` is an integer count of questions, else a percent). `questions` =
the published version's item count (already in `ItemRow` via the assessment target; S1 adds it to the row).

### 4.1 Evaluator and service changes
`evaluator.ItemRow` + `lesson_item_id`, `questions`; `Structure` + `stages` (one SELECT). `module_student_out`
computes `done/total` over own rows that are not lesson checks; `_progress` adds the checks figures; `_up_next` skips
attached rows. Staff `lessons_count` keeps `LESSON_KINDS` minus attached videos. `home/service.py` «next» cards
and any other reader of module titles for students use the same display-title helper (`modules/plan.py`
`display_title(module)`; S1 greps `module_title`/`.title` consumers and lists them in its report).

### 4.2 Subject fallback (`modules/plan.py`, pure)
Only when `subject IS NULL`: strip `^\d{1,3}\.\s*`, take the first word of the title in the course default language
(then any language), lower-case, map: `математика|math|mathematics → math`, `аналогии|аналогиялар|analogies →
analogies`, `чтение|окуу|reading → reading`, `грамматика|grammar → grammar`, anything else (`Стратегия`, `Как
устроен ОРТ`, `ОРТ`, …) → `general`. A strategy lesson can never become «Математика»: the word must be the first
token. Unit-tested table.

## 5. Inline checks (S2): endpoints, security, limits

### 5.1 Endpoints (new router `attempts/inline.py`; `_C = /courses/{c}/assessments/{a}`, `_T = /attempts/{t}`)

| Route, policy | Behaviour |
|---|---|
| `POST {_C}/inline-attempt` — `course:assessment.take+ratelimit` | Start or resume. Loads the assessment; 409 `not_inline` unless `placement = lesson`; 409 `inline_too_long` when the published version has > 10 questions (the client then uses the lobby/player path as today). Calls `engine.start_attempt` (module gate, Pro gate, max attempts, the existing start limit all apply). When it **creates** an attempt it also hits `inline_start_limit()` keyed `f"{user.id}:{assessment.id}"` (≤ `INLINE_START_RATE_PER_DAY` = 5 / 24 h); a resume is free. → `InlineStateOut`. |
| `GET {_T}/inline` — `attempt_owner` | `InlineStateOut` for a reload: state + the current question + feedback of answered items. |
| `POST {_T}/inline/answer` — `attempt_owner+ratelimit` | Body `{position, response, client_ts?}`. `inline_answer_limit()` keyed by user (≤ `INLINE_ANSWER_RATE_PER_MIN` = 30 / 60 s). Steps: (1) the attempt must be the caller's, in progress, lesson placement, else 404/409 as the engine does; (2) save the one answer through the autosave path (`PUT /answers` semantics for one item: the `correctness IS NULL` guard refuses a re-answer with 409 `item_locked`); (3) `practice.check_item` writes `correctness`/`score` once (row lock; idempotent on repeat) and returns verdict + `key` + `explanation`; (4) if no unanswered item remains, `engine.submit` finalizes in the same request and the response carries `summary`. → `InlineAnswerOut`. |

```
InlineStateOut  {attempt_id, status: "in_progress"|"submitted", total, answered,
                 question: {position, qv, type, data: student_view, choice_order} | null,   # the first unanswered
                 feedback: [InlineFeedback],                                                # answered items only
                 summary: {correct, total, points, points_possible, percent} | null}       # only when submitted
InlineAnswerOut {feedback: InlineFeedback, next_position: int | null, summary: ... | null}
InlineFeedback  = PracticeFeedbackOut {position, correctness, score, points, key, explanation}
```
`question.data` comes from the cached student payload (`cache.get_student_payload`, the same stripped view the
player uses), picked by position; never from `question_versions` directly.

### 5.2 Security review of the existing surface (S2 verifies each with a test)
- `/attempts/{t}/content`: `student_view` only (no key, no explanation) — already safe; left as is.
- `AttemptStateOut.items`: `response`, `choice_order`, `points`, no key — safe.
- `/result`, `/review`: 403 `results_not_available` until the attempt is final; `/review` keys only when
  `show_correct_answers` — after finalize only, so no pre-answer leak. Unchanged.
- `/practice-feedback` and `/items/{p}/check`: today 409 `not_practice` for lesson quizzes. S2 relaxes
  `_practice_attempt` to `attempt.is_practice or env.assessment.placement == "lesson"`; feedback is only ever built for
  rows whose `correctness` is written, i.e. items the student answered. Unanswered items of a submitted attempt are
  `unanswered`, excluded as today.
- A re-answer after feedback: refused by the `correctness IS NULL` guard in autosave (P3-22). Test it.
- `PUT /answers` of a lesson attempt from the old player: still allowed (no feedback there), harmless.
- Timed/ORT: `placement_lesson_plain` already forbids presets; inline attempts are untimed and unsectioned; the
  sweep is untouched.

### 5.3 Rate limits and inventory
`core/ratelimit.py`: `inline_start_limit()` → `Limit("inline_start_24h", settings.INLINE_START_RATE_PER_DAY, 86400)`,
`inline_answer_limit()` → `Limit("inline_answer_1m", settings.INLINE_ANSWER_RATE_PER_MIN, 60)`.
`core/config.py`: the two ints. `route_inventory.py`: block `# --- STUDENT_STEP1 S2 ---` adds
`attempt_owner+ratelimit` to `POLICY_NAMES`; `attempts/policies.py` lists the three routes.

## 6. Frontend

### 6.1 Types (S3 owns `lib/lms/modulesTypes.ts`): the §4 fields. S4 keeps inline types in a new
`lib/lms/inlineTypes.ts` + client `lib/lms/inline.ts`; S5 keeps staff stage types + client in a new `lib/lms/stages.ts`
(module/item staff fields go into `lib/lms/modules.ts`, S5).

### 6.2 «Уроки» tab (S3) — `mock_lessons_*`
- `lessons/page.tsx`: unchanged shell; `StudentSyllabus` → `PlanView` for course spaces with modules.
- `StudentSyllabus.tsx`: `AboutCard` removed from the tab (it stays in `CourseOverview.tsx` and the catalog). `Hero`
  becomes `NextCard`: «ДАЛЕЕ» + lesson title + kind/duration + one primary «Продолжить» (or «Начать» / «Повторить с
  начала» as today), then two figures `Уроки {done} из {total}` and `Проверки {checks_done} из {checks_total}`
  (bars; the checks figure is hidden when `checks_total = 0`). Under it one `ProCallout variant="course"` when any
  visible lesson is `access_required`.
- New `components/lms/modules/plan/`: `PlanView.tsx` (chips row + body), `SubjectChips.tsx` («Мой план» ·
  Математика · Аналогии · Чтение · Грамматика; `general` has no chip, it only appears in «Мой план»; chip = toggle
  group, URL `?subject=` so it survives reload), `StageCard.tsx` (one row per stage: number, title, «Пройден» /
  «Модуль k из n» / «n модулей»; only the current stage expanded — the stage holding `up_next`, else the first
  unfinished; finished stages one line; ungrouped modules listed after the stages without a heading), `ModuleRow.tsx`
  (subject icon, display title, duration, `done/total`; the current module expanded), `LessonRow.tsx` (status icon,
  title, duration, check chip «Проверка 4/5» / «Проверка ›» / ✓, lock icon + muted when locked), `plan.ts` (pure:
  `lessonUnits(modules)` = own rows minus lesson checks, `bySubject`, `currentStage`, `checkLabel`).
  By-subject view: the same lesson rows grouped by module, modules in course order, no stages.
- 375 px: chips scroll horizontally (`overflow-x-auto`, no page scroll), rows wrap the title, duration and check chip
  on one meta line; stage/module heads are 44 px targets.
- `CourseFrame.tsx`, `CourseOverview.tsx` (`LessonsTeaser`): use `progress.done/total` from the server
  (`courseProgress` keeps its client fallback over `lessonUnits`).
- `lessons.ts`: `lessonList` keeps every non-header row (used by legacy readers); add `lessonUnits` and make
  `nextOpen`/`lessonHref` skip attached rows.

### 6.3 Lesson page (S4) — `mock_lesson_*`
- `LessonView.tsx`: an attached item id in the URL redirects (`router.replace`) to its owner's URL. For an owner page:
  `LessonVideo` (the attached video item, `/play` as today) → `PageLessonBody` → `InlineCheck` (the attached check) →
  `LessonPager` over `lessonUnits`. Meta line «Математика · Урок 2 из 11 в модуле · 10 мин» (subject from the module).
  Outline (`LessonOutline`): lesson units only. Legacy own rows (video item, unattached check) render as today.
  `LessonQuizCard` stays for an unattached lesson quiz, for `inline_too_long`, and inside `InlineCheck` as the locked /
  no-attempts-left fallback.
- `LessonVideo.tsx` + new `VideoControls.tsx`: native `controls` removed; own bar inside the frame: play/pause,
  current / total time, seek bar (buffered + played, keyboard ←/→ 5 s, Home/End), speed menu 0.75·1·1.25·1.5·2
  (`localStorage` as today), captions toggle (only with `captions_url`), full screen on the container
  (`requestFullscreen`, iOS falls back to the element's `webkitEnterFullscreen`). The separate «Скорость» select and the
  «Просмотрено» button are removed; «Просмотрено» is a state chip after the 90 % fact (`lesson.video_done` on reload).
  Focus order and `aria-label`s on every control; at 375 px the bar is one row of 44 px targets.
- New `InlineCheck.tsx`: card «Проверь себя» with a 5-dot progress; `POST inline-attempt` on first expand or on
  «Начать»; one question (`ItemView`-compatible rendering of `student_view`, Cyrillic letters via `optionLabel`);
  choose → «Ответить» → `POST inline/answer` → the chosen option turns green/red, the correct one green, the
  explanation below, «Следующий вопрос»; after the last: «Результат N из M» + «Ещё раз» (a new inline-attempt; 429 →
  «Сегодня попыток больше нет») and «Разобрать ошибки» (the existing review page). Reload restores from `GET inline`.
  Errors: `item_locked` → re-fetch state; `access_required`/`item_locked` from the start → the lobby's messages.
  Analytics and «Повторение» keep working because every inline check is a normal attempt.

### 6.4 Staff UI (S5)
- `OutlineDialogs.tsx` `ModuleSettingsDialog`: «Предмет» select (— · Математика · Аналогии · Чтение · Грамматика ·
  Общее) and «Этап» select (— + stages) → `PATCH modules/{m}`.
- `ItemEditDialog` for a `video` item or a lesson-placement quiz item: «Часть урока: …» select listing the page items
  of the same module (— = own row) → `PATCH items/{i} {lesson_item_id}`; 422 reasons shown as one line each.
- New `StagesDialog.tsx` from an «Этапы» button in `ModuleOutlineEditor.tsx` header: list, add (title per course
  language), rename, up/down (`PUT stages/order`), delete (confirm: «Модули останутся без этапа»). The staff outline
  shows the stage name and subject as small chips on each module head (`ModuleOutlineEditor.tsx`).
- `StudentPreview`/Student view needs nothing: it reads the student payload.

### 6.5 i18n
Every string in `en.json`, `ky.json`, `ru.json`; parity script. Namespaces per slice to avoid merge conflicts:
S3 `modules.plan.*` (`myPlan`, `subject.math|analogies|reading|grammar|general`, `stage`, `stageDone`, `stageModuleOf`,
`stageModules`, `lessonsFigure`, `checksFigure`, `check`, `checkScore`, `ungrouped`), S4 `modules.lesson.video.*`
(controls) and `modules.inline.*` (`title`, `start`, `answer`, `next`, `correct`, `wrong`, `result`, `again`,
`noAttemptsToday`, `questionOf`, `reviewMistakes`), S5 `modules.stages.*`, `modules.moduleSettings.subject|stage`,
`modules.itemEdit.lessonPart*`, `errors.lesson_link_invalid.*`, `errors.lesson_linked`.

## 7. Tests

S1 (`tests/lms/test_modules_stages.py`, `test_modules_lesson_plan.py`, `test_migrations.py` runs as is): stage CRUD,
order, delete detaches; module subject/stage validation (other course 422); link rules (each `reason`), create with
link, move 409, delete owner detaches, placement PATCH 409, duplicate copies links; student payload: `stages`,
`subject_source`, title stripping only in fallback mode (strategy → `general`, never `math`), `lesson` block with check
points, `up_next` skips attached rows, `progress` figures (lessons vs checks, legacy course unchanged), locked owner
carries no `lesson` details; `alembic check` on PG.
S2 (`tests/lms/test_inline_check.py`): start/resume, `not_inline` for a tests quiz, `inline_too_long`, question payload
has no `key`/`explanation` (assert on the JSON), answer → verdict + key + explanation, second answer 409, last answer
finalizes and returns `summary`, reload state after a finalize, Pro-locked and module-locked 403, both rate limits
(settings overridden), `/content`, `/review` and `/result` behaviour before and after finalize, the old player's
`PUT /answers` on an inline attempt.
S3/S4/S5: `tsc`, `*.check.ts` for `plan.ts` and `inlineTypes`, e2e `frontend/e2e/lesson-plan.spec.ts` (stages collapse,
chips, two figures, no About card on Уроки, locked row + one Pro button), `lesson-inline-check.spec.ts` (answer,
feedback, finish, reload), `lesson-video.spec.ts` updated for the control bar; `lessons.spec.ts`,
`lesson-course.spec.ts`, `ort.spec.ts`, `ort-visual.spec.ts` stay green. UX check at 375 / 1440 in ru (hard rule 10).

## 8. Upload contract for the content studio (to be copied into `docs/rules/CONTENT_STUDIO_GUIDE.md`)

One lesson = one page + optional video + optional check, inside a module that carries a subject and a stage. The studio
keeps the platform ids it receives in `platform.json` (that is the idempotency key: modules, pages, items and stages have
no external id; videos dedupe by SHA-256 within the course; re-running a step with a stored id is a PATCH).

Order of calls per course (all as a staff user of the course):
1. Stages once: `GET /courses/{c}/stages`; for each planned stage without a stored id, `POST /courses/{c}/stages {title:
   {ru, ky?, en?}}`; `PUT /courses/{c}/stages/order {ids}` when the order changed. Titles are names («Знакомство с ОРТ»),
   not numbers: the platform prints «Этап N».
2. Module: `POST /courses/{c}/modules` (or `PATCH .../modules/{m}`) with `title` **without «NN.»** (guide §2),
   `subject` (`math|analogies|reading|grammar|general`; intro and strategy → `general`), `stage_id`, `access_tier`.
3. Per lesson, in the module: (a) page `POST /courses/{c}/pages` → `POST .../modules/{m}/items {kind: page, page_id,
   published: true, duration_s}` → owner item id; (b) video `POST /courses/{c}/videos` (multipart; 200 with the existing
   row on a duplicate) + `PUT .../videos/{v}/captions` → `POST .../items {kind: video, video_id, title_override,
   lesson_item_id: <owner>}`; (c) check `POST .../modules/{m}/quiz {kind: quiz, quiz: {placement: lesson, title:
   «Проверь себя», …}}` → `PATCH .../items/{quiz item} {lesson_item_id: <owner>}` (or `lesson_item_id` in the create
   body once S1 lands it on `ItemIn`). Item order inside the module: owner, then its video and check.
4. Module reviews (15–20 questions): `quiz.placement = tests`, title «Обзор модуля: <topic>»; they appear under «Тесты»
   and as their own row in the module, in the full player.
5. Re-publishing titles or subjects: PATCH with the stored ids; no deletes needed. A lesson removed from the plan:
   `DELETE` the owner item (its video and check become own rows; delete them too if unwanted).
Errors the studio must handle: 422 `lesson_link_invalid` (`details.reason`), 409 `lesson_linked` on a cross-module
move, 422 `stage_other_course`, 409 `inline_too_long` is a student-side code (a lesson check must have ≤ 10 questions,
5–8 recommended).

## 9. Slices and file ownership (each in its own worktree from `lms`; the orchestrator merges in the order S1, S2, S3, S4, S5)

| Slice | Owns (nobody else edits these) | Needs |
|---|---|---|
| **S1** backend structure | `backend/alembic/versions/0039_lesson_plan.py`; `app/lms/modules/{models,ids,schemas,service,evaluator,router,policies}.py`; new `app/lms/modules/plan.py`; the placement hook in `app/lms/assessments/builder.py`; the display-title call sites in `app/lms/home/service.py`; `tests/lms/test_modules_stages.py`, `test_modules_lesson_plan.py`, `modules_support.py` helpers | — |
| **S2** inline checks | new `app/lms/attempts/inline.py`; `app/lms/attempts/{router,policies,schemas,practice}.py`; `app/lms/core/ratelimit.py`; `app/core/config.py` (two settings); `app/core/route_inventory.py` (one delimited block); `tests/lms/test_inline_check.py` | the mounted router in `app/api/v1/router.py` (S2 adds one line) |
| **S3** plan + «Уроки» + 3B | `frontend/src/app/[lang]/courses/[courseId]/lessons/page.tsx`; `components/lms/modules/{StudentSyllabus.tsx,lessons.ts}`; new `components/lms/modules/plan/*`; `components/lms/course/{CourseFrame.tsx,CourseOverview.tsx}`; `lib/lms/modulesTypes.ts`; i18n keys `modules.plan.*`; `e2e/lesson-plan.spec.ts` | S1 payload (§4) |
| **S4** lesson page | `components/lms/modules/{LessonView.tsx,LessonVideo.tsx,LessonQuizCard.tsx}`; new `VideoControls.tsx`, `InlineCheck.tsx`; new `lib/lms/{inline.ts,inlineTypes.ts}`; i18n `modules.lesson.video.*`, `modules.inline.*`; `e2e/lesson-inline-check.spec.ts`, `e2e/lesson-video.spec.ts` | S1 §4 (`lesson`, `lesson_item_id` — read through `modulesTypes.ts` after S3, or a local type until then), S2 §5 |
| **S5** staff UI | `components/lms/modules/{OutlineDialogs.tsx,ModuleOutlineEditor.tsx}`; new `StagesDialog.tsx`; `lib/lms/modules.ts` (staff client + staff fields); new `lib/lms/stages.ts`; i18n `modules.stages.*`, `modules.moduleSettings.*`, `modules.itemEdit.lessonPart*`, `errors.lesson_*` | S1 §3 |

Shared files nobody owns in this step: `en.json`/`ky.json`/`ru.json` (each slice adds only its namespaces; the merge
is additive), `app/api/v1/router.py` (S2, one line). Each slice runs the SQLite suite (backend slices also PG +
`alembic check`), `tsc`, parity, and its e2e; reports files changed, tests run, open questions.

## 10. Open questions for the orchestrator
- Kyrgyz words for the subject fallback (`аналогиялар`, `окуу`) need the native check that `pages/ids.py` labels also
  wait for; only pre-step-1 content hits the fallback.
- Whether the lesson course's module reviews are already `placement = tests` on production (if `lesson`, the inline
  cap sends them to the player anyway; the studio should re-set them).
