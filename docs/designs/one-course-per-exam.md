# One course per exam language (lessons + mocks in the ORT course)

**Status:** proposed 2026-12-09 (owner direction given; questions Q1–Q2 open).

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

- **Q1 Module reviews** (the 45 «Обзор модуля» tests; 2026-12-08 D3 put them in Тесты): move them into Уроки at the end
  of their module (recommended; Тесты = full mocks only), or keep them in Тесты under the mocks?
- **Q2 Diagnostic tests** (5 «Диагностика · …» blocks in `f2a2186b`): stay where they are (part of onboarding, never in
  Тесты) — no change proposed.
