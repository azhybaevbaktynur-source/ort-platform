# One course per exam language (lessons + mocks in the ORT course)

**Status:** built 2026-12-10 (slices 1, 2 and 4 deployed: main 9374cd9, data moved on production; slice 3 cleanup built on
branch `one-course-s3`).

## Owner direction (2026-12-09)

Inside one course students learn lessons and take full mock tests. Two separate courses (exam + linked lesson course)
are not the architecture the owner wanted: students would have to be registered in both, which confuses. One course per
language: «ОРТ (на русском)» `f2a2186b` and «ОРТ (на кыргызском)» `faf4c969`. The Тесты tab must not mix full mocks
with small quizzes.

Replaces: Agent 2026-11-08 «lesson courses are separate platform courses attached by `exam_course_id`» and student-IA D5
(`PRODUCT_DECISIONS.md`); the linked-lesson-course parts of `exam-space.md` (implicit `source='exam'` membership,
several lesson courses per exam). The content studio's runbook E («Lesson course») changes with it.

## What moves

| From | To | Rows (2026-12-09) |
|---|---|---|
| «Подготовка к ОРТ (рус.)» `4d064ee8` (published) | `f2a2186b` | 28 modules, 196 pages, 222 quizzes (assessments + assignments + banks), 60 videos, 851 assets, 11 attempts, 4 enrolments |
| «ЖРТга даярдоо (кырг.)» `06b0955e` (draft, all unpublished) | `faf4c969` | 30 modules, 192 pages, 221 quizzes, 50 videos, 458 assets; stays unpublished until the native check |

Ids are kept (`UPDATE course_id`), so the studio's ids stay valid; only its `course_id` changes. Enrolments are merged
(a student keeps one enrolment, in the exam course; attempts, progress and grades are re-pointed to it). The empty
lesson courses are unlinked and soft-deleted. The 2 junk modules of `f2a2186b` were deleted first (owner, 2026-12-09).

## Slices

1. **Code that works in both states** ("lesson scope of an exam" = the exam itself + any still-linked course):
   exam space «Далее» / plan / Путь / hub progress, diagnostic plan coverage (`plans/coverage.py` lesson count, else the
   gate goes red), Тесты shows only full mocks (`ort_main`), lesson-quiz and review lobbies/results belong to Уроки
   (tab, back link, no «Следующий тест»). Tests on both fixtures.
2. **Data move** (one transaction per language, Neon backup first, studio paused): merge enrolments, move rows,
   renumber module positions, `grade_events` via the purge switch, recompute course grades, unlink + soft-delete.
   Counts checked before/after.
3. **Cleanup** (next release): implicit exam membership, `/lesson-courses` endpoint, lesson-course cards and the
   «К экзамену» link picker, `study_plan_modules.lesson_course_id`, i18n keys, docs; studio runbook E.
4. **UX check** 375/1440/1920 ru + production journey (UI contract).

## Questions for the owner

- **Q1 Module reviews — answered 2026-12-10: inside Уроки** at the end of their module (`placement = 'lesson'`);
  Тесты = full mocks only. Reverses 2026-12-08 D3 «reviews → tests».
- **Q2 Diagnostic tests** (5 «Диагностика · …» blocks in `f2a2186b`): stay where they are (part of onboarding, never in
  Тесты) — no change proposed.

## Result (2026-12-10)

- Code (slices 1 + e2e fixes) on main 9374cd9; CI 8/8 green; backend 5541 passed locally.
- Data move on production (backup `backup-2026-12-10-before-one-course-merge`, studio paused): ru 28 modules, 196
  pages, 222 quizzes, 60 videos, 851 assets, 11 attempts moved, 3 of 4 enrolments merged, 27 reviews → lesson; ky 31
  modules, 198 pages, 228 quizzes, 50 videos, 30 reviews → lesson. After-checks OK; a second run is a no-op.
- Live check as a student at 1440 and 375 (ru): Сегодня offers a lesson, Путь lists the 28 modules, Тесты shows only
  «Пробный ОРТ №1», a lesson and a review open under Путь. Old lesson-course URLs 404 (owner: no redirect needed, no
  students yet).

## Result slice 3 (cleanup, 2026-12-10, branch `one-course-s3`)

- Removed: the implicit exam membership (`enrollments/exam_membership.py`, its hooks in courses, enrolments and
  enrolment forms), `GET /courses/{exam}/lesson-courses`, the exam space flag (`exam_prep/space_flag.py`,
  `LMS_EXAM_SPACE`, `GET/PUT /admin/features/exam-space`, the exam row of Admin → Services «Включение функций»; the
  space is on for every reader of an exam), the lesson-course cards (hub, exam Уроки, course Обзор «Уроки к экзамену»),
  the «К экзамену» link picker in Settings → Доступ и Pro, `lesson_course_ids` / `lesson_courses` in `/me/home` and
  `/me/bootstrap`, `exam_course_id` in the course output, and their i18n keys.
- Kept: `courses.exam_course_id` (column; a PATCH can only clear it, `exam_link_retired` for a new link) and its reads
  in the taxonomy resolver, passage display, content links and topics; `study_plan_modules.lesson_course_id` (NOT NULL,
  always the exam itself; dropped by a later migration). The audit label of old `features_exam_space_update` rows stays.
- E2E: exam-space, exam-hub, diagnostic-onboarding, teacher-to-student and the rollout card tests rewritten for lessons
  inside the exam; `item3-s2-screens.spec.ts` (linked lesson course screens) deleted. With the flag gone every student
  of the seeded ORT course gets the exam frame, so access, course-cards, exam-prep, modules, role-links (the designed
  `GET /plan` 404 while the diagnostic is off is allowed), student-analytics, -home, -saved and -shell now check the
  exam frame (Сегодня / Путь / Тесты / Прогресс, «Мои экзамены»; no getting-started checklist), and lessons /
  lesson-plan run on a lesson course of their own. ORT baseline `lobby-phone-ky.png` re-approved (exam tabs in the
  header). `hubCourses.ortKyrgyzId` finds «ЖРТ (кыргыз тилинде)» through the catalog (no Latin title since the rename).
- Studio runbook E (`~/ort-content-studio`) is outside this repo: the orchestrator updates it.
