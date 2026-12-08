# Student experience review (owner, 2026-12-06)

**How I tested.** I made a copy of production (Neon branch `review-2026-12-06-student-ux`, restored into local
Postgres) and ran the current `lms` code on it: backend on the copy, a production build of the frontend. I used a local
student account with Pro, enrolled in «ОРТ (на русском)», «ОРТ (на кыргызском)» and «Подготовка к ОРТ (рус.)» (the
last one by hand, because the button fails: item 2). I walked through home, the course pages, the «Уроки» tab, a text
lesson, the video lesson, a «Проверь себя» test and the player, at 1440 and 375 px, in ru, with spot checks in ky and
en. I used the system Chrome through Playwright. I read the code and git history for causes, and the
`~/ort-content-studio` project read-only. I compared with Khan Academy, Coursera, Duolingo, Bluebook, Stepik,
Magoosh and Moodle (sources at the end). **Not tested:** real video playback (the local copy has no R2 keys, so the
player shows its error state) and the production login itself.

Screenshots: `docs/archive/2026-12-07_STUDENT_UX_REVIEW_2026-12_screens/` (`before_*` = today, `mock_*` = proposals).

**Part 1 (bugs and regressions) is fixed and deployed**; see "Part 1 results" at the end. **Part 2 waits for your
choices**: each item has options and a recommendation. Reply with item number + option (e.g. "3B, 4C, 5C, 7B, 9 yes").

---

## Data findings you should know first (no code problem)

- **Both ORT courses have 0 tests on production.** All four tests of «ОРТ (на русском)» (`ОРТ: ort_coomo_101_ru_mf_n`,
  `101_coomo`, `15`, `asa`) were deleted by a platform admin on 2026-11-04 and 2026-11-18; «ОРТ (на кыргызском)» never
  had one. So «0 тестов» was true. It was still a poor header, and Part 1 now hides a zero count.
- **«ОРТ (на русском)» shows a leftover module «1st quarter» with a video lesson «watch»** to every student. It looks
  like an upload test. Delete it, or tell me to (I need your OK: it is production content).
- **«Подготовка к ОРТ (рус.)» is `published` but `private`, listing off.** That is why the catalog does not show it and
  why «Записаться» failed. Its Russian videos are not uploaded yet (the studio rendered 112; only `l02_pace` is on
  the platform). Decide when to open it: Admin → Каталог, or the course's settings (visibility «В каталоге»). Until
  then the ORT «Уроки» tab no longer offers it (Part 1).
- **«ЖРТга даярдоо (кырг.)» is a draft** (24 Kyrgyz videos are uploaded). That is the only reason «ОРТ (на кыргызском)»
  has no «Уроки» tab. The tab appears when you publish it and open it like the Russian one.
- **`l02_pace`** was uploaded by a platform admin on 2026-12-05 through the course editor's «Видео» form with the
  name field empty; the form used the file name. Rename the item («Темп: два прохода и правило пропуска») in the course
  editor. The form now requires a name (Part 1).

---

## 1. Sidebar «Мои курсы» changes order

**Found.** The order was not from the server. The sidebar put the courses you visited last on top
(`recentFirst`, `lastPlace.ts`), and every visit to any course page rewrote that list in browser storage. This was a
deliberate rule from the 2026-11-13 redesign ("recent first, no pin control", STUDENT_IA_DESIGN decision N3), but a
list that moves while you use it is a navigation bug: you cannot learn where a course is.
Screens: `before_home_1440.png` (the order differs from the course page shots taken minutes earlier).

**Fixed in Part 1:** the sidebar keeps the server's order (stable). «Продолжить» on the home page still takes you to
the last place, which is what Coursera and Duolingo do (recency lives in one "continue" button, not in the list).

---

## 2. ORT «Уроки»: «Курсы с уроками к экзамену», «Записаться», «0 тестов», no Уроки tab in Kyrgyz

**Found.**
- The card lists every *published* lesson course linked to the exam and ignores whether a student may join it
  (`lesson_courses.py:104-112`). «Подготовка к ОРТ (рус.)» is private, so the join endpoint refuses, and every refusal
  is reported as `join_code_invalid` («Этот код не подошёл…») under the generic heading «Не удалось загрузить».
  Two wrong messages for a button that has nothing to do with a code or with loading.
- «0 тестов»: true data (see above), shown because the course header did not hide zero.
- No «Уроки» tab on «ОРТ (на кыргызском)»: correct behaviour; its only lesson course is a draft and the exam course has
  no lessons of its own.

**Fixed in Part 1:** the card shows only lesson courses the student can join or is already in; a failed join says
«Сейчас записаться на этот курс нельзя…»; the header hides «0 тестов».

**Your decision (data, not code):** when to open «Подготовка к ОРТ (рус.)» and publish the Kyrgyz one. Item 9 also
proposes that a student should not have to "enrol" in a second course for the same exam at all.

---

## 3. «О курсе» card and «Пройдено 3 из 417»

**Found.**
- «О курсе» (description, language, modules, lessons, tests, duration) is shown on **both** «Обзор» and «Уроки», on
  every visit (`before_prep_lessons_1440.png`, `before_ort_ru_lessons_1440.png`). It is information for deciding
  whether to take a course; after enrolling it is read once. On «Уроки» it also pushes the program into a narrower
  column at 1440 and below the fold at 375.
- «Пройдено N из 418» counts 196 lessons + 222 tests as one number. A student cannot tell what "3" means, and 418 is a
  discouraging number. The same number appears again in each module chip («0 из 15») and in the header.
- None of the reference platforms show a flat "items done of items". Khan shows skill mastery per unit, Coursera a bar
  per week plus a "next item" button, Duolingo the position on the path, and Stepik separate theory and practice steps.

**Options**
- **A. Light fix.** Collapse «О курсе» to a one-line «О курсе ›» link after the first visit; split the counter into
  «Уроки 3 из 196 · Проверки 0 из 222». *Pro:* small. *Con:* still two cards on «Уроки», and 222 stays daunting.
- **B. One place for each thing.** «О курсе» lives only on «Обзор» (and the catalog page). «Уроки» starts with one
  «Далее» card and the program. Progress counts lessons only («Уроки 3 из 196», with a bar); the checks show as a state on
  each lesson (item 4/7), not as a second total. *Pro:* clear, less to read, matches Coursera and Khan. *Con:* the
  test count disappears from the summary (it stays in «Аналитика»).
- **C. Progress by ORT part.** Replace the counter with five small bars (М1, М2, Аналогии, Чтение, Грамматика) showing
  lessons done and check accuracy. *Pro:* the most useful for ORT (where am I weak?). *Con:* needs item 4's part grouping
  and a little backend; more work.

**Recommendation: B now, C together with item 4.** Mockup: `mock_lessons_1440.png`, `mock_lessons_375.png`.

---

## 4. Course structure: 28 modules, 196 lessons, 222 tests in one list

**Found.** The course is a spiral plan: modules alternate between subjects (00 intro, 01 math, 02 analogies, 03 math,
04 grammar … 27 strategy). That order is pedagogically sound (spacing), but the page shows it as 28 equal cards with
418 rows inside. Three things make it heavy:
1. every lesson has its quiz as a **separate row** («Пять частей ОРТ…» then «Проверь себя: Пять частей ОРТ…»), which
   doubles the list;
2. **two numbers per module**: the platform's «1» and the title's «00.» (`before_prep_lessons_1440.png`);
3. nothing shows which ORT part a module trains, except a word in its title, and there is no way to say "only
   analogies today".

Reference: Khan's SAT course is units by test domain, with quizzes inside each unit; Magoosh lets you practise by
section; Duolingo shows a path with sections and one "jump to where I am" button; Coursera shows week summaries, not
every item.

**Options**
- **A. Keep the list, make it lighter.** Lesson + its check in one row, no «NN.» in titles, subject icon per module,
  finished modules collapsed. *Pro:* small, no new concepts. *Con:* still 28 cards to scroll; no "by part" view.
- **B. Restructure by ORT part.** Five tracks (Математика, Аналогии, Чтение, Грамматика, plus «Старт» and
  «Стратегия») as the top level; modules inside in order. *Pro:* matches the exam, easy to find a topic. *Con:* loses the
  spiral plan the studio designed; students tend to do one part only.
- **C. Plan + filter (hybrid).** Default «Мой план» keeps the spiral order but groups the 28 modules into ~7 stages
  (4 modules each), shows only the current stage open and finished stages as one line; chips «Математика · Аналогии ·
  Чтение · Грамматика» switch to a by-part view of the same lessons. One lesson = one row with a small check state
  («Проверка 4/5»). *Pro:* keeps the plan, gives the "by part" view, the visible list drops from 418 rows to ~25.
  *Con:* needs a `subject` per module and a `stage` grouping (small migration, or derived from the module title's first
  word as a stopgap), and the studio must stop putting «NN.» in titles (guide §2).

**Recommendation: C.** Mockup: `mock_lessons_1440.png`, `mock_lessons_375.png`. Size: M (a day or two), plus a short
content change in the studio.

---

## 5. Video lesson page

**Found** (`before_video_1440.png`, `before_video_375.png`):
- **«l02_pace»**: a data problem with a form cause (see the data findings; the form is fixed).
- **Cut titles in the outline** («Пять частей ОРТ: что, сколько, в каком…»): the outline clamped titles to two
  lines. **Fixed in Part 1:** titles wrap in full.
- **Doubled numbering:** the breadcrumb showed the item position «11/11» while the outline next to it showed the module's
  completed count «1 из 11». Two "of 11" numbers meaning different things. **Fixed in Part 1:** the breadcrumb no longer
  shows a position (the outline highlights the current lesson).
- **Doubled time:** the page shows «2 мин» (the real file length, correct), while the video draws its own clock
  «9:00 → 7:00 → … 0:00» and «6 заданий · 9 минут». Those are teaching content of that lesson (how to pace six tasks),
  but they look like a UI timer. The video also burns in «Математика · урок N» and its own progress bar under the
  player's progress bar. That is fixed at the source: `docs/rules/CONTENT_STUDIO_GUIDE.md` §3.
- **Raw design:** a separate «Скорость» select below the player (the player itself should have speed), a «Просмотрено»
  button although the platform already marks a video watched at 90 %, a dark box that does not match the light page,
  and the video, its text and its check being three separate pages.

**Options**
- **A. Polish the video page.** Our own control bar (play, time, speed, captions, full screen) inside the player, no
  separate select, «Просмотрено» only as a state, light frame. *Pro:* S. *Con:* the student still clicks through three
  pages per lesson.
- **B. Video + transcript/notes** (Coursera, Magoosh): A plus the captions as a readable transcript under the video.
  *Pro:* good for revision and for students with no headphones. *Con:* more UI, and our text lessons already are the
  readable version.
- **C. One lesson page = video on top + text + inline check.** The lesson is one row in the program and one page; the
  video (if any) sits at the top, the explanation below, and «Проверь себя» at the end (item 7). Player as in A.
  *Pro:* the biggest simplification of the whole course (list ÷2–3, no "which page am I on"), the way Magoosh and Khan
  pair a video with its practice. *Con:* needs a link between a lesson page and its video and quiz (today they are three
  module items; a small migration `module_items.lesson_item_id` or similar), and the studio uploads them as one lesson.

**Recommendation: C (with A's player).** Mockup: `mock_lesson_1440.png`, `mock_lesson_375.png`. Size: M–L.

---

## 6. Content studio guide

Written: **`docs/rules/CONTENT_STUDIO_GUIDE.md`**. In short: content ships words and pictures; the platform owns numbers,
order, time and progress. Lesson titles ≤ 40 characters (max 50), modules ≤ 35 (max 45) without «NN.», quizzes just
«Проверь себя»; never a file name; no corner lesson number, progress bar or UI-like countdowns in videos; text ≥ 32 px
at 720p so it is readable on a 375 px phone (the current 18 px corner label shrinks to ~5 px); bottom 15 % free for
captions; a lighter background closer to the platform; no title or end cards. Pass it to the studio agent (it should
also make its upload scripts refuse a missing title).

---

## 7. «Проверь себя» opens the full exam player

**What happens now.** The 2026-11-22 work for the studio (R1–R7, migration 0035) added `placement = lesson`: those
quizzes are hidden from «Тесты» and grades, and a card inside the lesson starts them. But starting one opens the **same
full-screen player** as a 3.5-hour ORT mock: no course navigation, «Отметить для проверки», a question map, a review
page, «Завершить тест» (`before_quiz_card_1440.png`, `before_quiz_player_1440.png`). Nothing was "merged" by mistake:
there has only ever been one player, and the studio's request asked only for the card and the way back. The result is
that a 5-question check feels like an exam.

Reference: Khan, Stepik and Magoosh put short practice inside the lesson with instant feedback; Coursera places
in-video questions; a full-screen, distraction-free player is used for timed, scored, one-way tests (Bluebook, Khan
unit test / course challenge).

**Options**
- **A. Keep the separate player, make it light for lesson checks.** Same route, but in "practice" mode: course header
  kept, no mark-for-review or map, instant feedback after each answer. *Pro:* reuses the engine. *Con:* still leaves
  the lesson; two modes of one player to maintain.
- **B. Inline on the lesson page.** One question at a time inside the lesson, answer → instant «Верно/Неверно» + the
  explanation, «Следующий вопрос», a result line at the end, «Ещё раз». Still saved as an attempt (analytics,
  «Повторение» keep working). The full player stays for tests in «Тесты», module reviews (15–20 questions) and mocks.
  *Pro:* the check is part of learning, not an event; matches Khan/Stepik/Magoosh. *Con:* a new inline component (M).
- **C. Leave as is.** *Con:* the problem you saw stays.

**Recommendation: B.** Mockup: `mock_lesson_1440.png` (bottom block).

---

## 8. No way out of the exam page

**Found.** The player had no exit at all; «Ещё» held only the keyboard-shortcuts sentence
(`before_player_more_1440.png`). History: the old (pre-LMS) mock-test player had «Сохранить и выйти» next to the timer;
it was deleted with the old portal in the Phase 5 cutover (`4351f44`, 2026-10-23). The new player (Phase 3,
`376dce3`) was built without one, and the Bluebook redesign (`db91405`, 2026-11-01) planned "leave/back link" in
«Ещё» but never added it. So it is a regression compared with the old product, never hidden in «Ещё».

**Fixed in Part 1:** a visible «Сохранить и выйти» in the player's top bar (also at 375 px). It saves pending answers,
asks for confirmation and returns to the lesson or the test page. ORT rules are unchanged: the confirmation says the
timer keeps running; sections stay forward-only; server deadlines are absolute; the student can continue from the
course until time runs out.

---

## 9. Why the student side still feels raw, and one direction

**My honest view of the main reasons**
1. **The student side is a skin over a teacher data model.** The platform was built as an LMS (organisations, modules,
   items, assessments, pages: Canvas-like). The student screens show that structure directly: 28 modules, 418 items,
   item kinds, a lesson and its quiz as two rows, positions and counters. Good learning apps design the student's path
   first and hide the authoring structure.
2. **One exam is split into several courses.** For ORT in Russian the student has «ОРТ (на русском)» (tests, now 0)
   and «Подготовка к ОРТ (рус.)» (lessons), plus the Kyrgyz pair: three or four sidebar entries, two enrolments, a
   "join" button inside a course they already joined, and two places for progress. That one decision causes items 2 and
   3 and much of the confusion.
3. **Changes came screen by screen.** Each round fixed the screens named in that round and added a card (О курсе,
   Готовы начать, Курсы с уроками к экзамену, Начало работы, the Pro badge, Продолжить). Nobody owned the whole journey,
   so the same information now appears two or three times (the course title three times at 375 px, progress in three
   places, «О курсе» on two tabs).
4. **No contract with the content.** The studio could not know how titles render, that the platform numbers modules,
   or that the player has its own time and progress bar, so numbers and timers got doubled.
5. **One player for every kind of test**: a 5-question check and a 3.5-hour mock feel the same.
6. **Checks were per screen** (screenshots of changed screens) instead of walking the student journey from sign-up
   to the third lesson and the first mock.

**One direction: «один экзамен — одно пространство»** (mockup `mock_exam_space_1440.png`, `mock_exam_space_375.png`)
- **The exam is the unit, not the course.** The sidebar lists the student's exams («ОРТ (рус.)», «ОРТ (кырг.)»), in a
  stable order. Inside an exam: **Сегодня · Путь · Тесты · Прогресс**. Lesson courses linked to the exam appear in
  «Путь» automatically (Pro gives access); no second enrolment, no "Курсы с уроками" card. Teacher courses keep working as
  courses.
- **Сегодня** = one «Далее» (next lesson), one «Пробный ОРТ», a five-part progress strip and a predicted score.
- **Путь** = item 4C (plan by stages + by-part view), one lesson = one row = one page (5C), checks inline (7B).
- **Тесты** = mocks and section tests in the full player, which keeps the ORT rules and now has «Сохранить и выйти».
- **Прогресс** = per ORT part (3C), mistakes to review (today's «Повторение»).
- **Rules for every screen:** one primary button; every number shown once and owned by the platform; no card that
  repeats another; titles never cut; checked as a journey at 375 and 1440 px, not as single screens.

**How to get there without another big-bang redesign:** (1) 4C + 3B + 5C + 7B inside the current lesson course (they
are useful on their own); (2) then the exam space (merge the exam course and its lesson courses in the student view;
the data model stays, the student sees one space); (3) then remove the cards that become duplicates. Each step ships on
its own and is checked as a journey.

**Recommendation:** yes to the direction, in that order. I will write the design for step (1) first and show it to
you before building.

---

## What I need from you

1. Item 3: A / B / C (recommended B, then C with item 4).
2. Item 4: A / B / C (recommended C).
3. Item 5: A / B / C (recommended C).
4. Item 7: A / B / C (recommended B).
5. Item 9: the direction yes/no, and the order.
6. Data: delete «1st quarter / watch» from «ОРТ (на русском)»? When to open «Подготовка к ОРТ (рус.)» and publish
   the Kyrgyz one? (Rename «l02_pace» yourself, or tell me to do it.)

## Sources (research 2026-12-06)

- Coursera progress and "next item": https://blog.coursera.org/new-progress-tracking-features-on-coursera
- Duolingo path and "jump to current": https://blog.duolingo.com/new-duolingo-home-screen-design ,
  https://blog.duolingo.com/find-previous-units-on-duolingo/
- Khan mastery: https://support.khanacademy.org/hc/en-us/articles/115002552631 ; SAT course by domain:
  https://support.khanacademy.org/hc/hy/community/posts/28046654990221 ; video length and design:
  https://blog.khanacademy.org/how-khan-academy-videos-are-made-to-help-you-learn/
- Bluebook timing and breaks: https://bluebook.collegeboard.org/help-center/how-does-timing-work-bluebook ,
  https://bluebook.collegeboard.org/help-center/how-do-breaks-work-bluebook ; practice tests can be paused and resumed:
  https://satsuite.collegeboard.org/practice/practice-tests/bluebook
- Magoosh lesson + quiz + transcript: https://schools.magoosh.com/schools-blog/introduction-to-the-magoosh-student-platform
- Moodle course sorting: https://docs.moodle.org/503/en/My_courses
- In-video questions (Coursera guidance via Vanderbilt): https://www.vanderbilt.edu/bold/?p=286
- Not verified: the exact Bluebook «Save and Exit» label; the order of Khan/Coursera/Stepik enrolled-course lists.

## Part 1 results

Commits on `lms`: `12a8967` (fixes), `36aef9b` (Kyrgyz dates), `4ba2853` (one ORT baseline), merged and **deployed 2026-12-06
(`main` 6d53a93; Render `/health` and the Worker `SW_VERSION` show it; `/ru/login` 200)**. No migration, no data change.

| # | Problem | Fix | Check |
|---|---|---|---|
| 1 | Sidebar «Мои курсы» reorders on every visit | Sidebar keeps the server order; recency only in «Продолжить» | visited 3 courses + home: same order every time |
| 2 | ORT «Уроки» offers a course nobody can join; «Не удалось загрузить: Этот код не подошёл…» | Students see a linked lesson course only if enrolled or able to join (same rules as the join); a refused join says «Не удалось записаться · Сейчас записаться на этот курс нельзя…» | backend test; screen |
| 2 | «0 тестов» in the ORT header | Zero count hidden | screen |
| 5 | Breadcrumb «11/11» next to «1 из 11» | Position counter removed from the breadcrumb | `after_video_1440.png` |
| 5 | Outline titles cut («…в каком…») | Full titles wrap | `after_video_1440.png` |
| 5 | «l02_pace» from an empty name field | Video name required in the course editor; no file-name fallback | — (data: rename the item) |
| 8 | No way out of the test player | Visible «Сохранить и выйти» (375 px: «Выйти» under the title); saves, confirms (timed: "the timer keeps running"), returns to the lesson or test page; ORT rules unchanged | `after_exit_dialog_1440.png`, `after_player_375.png`, `after_back_in_lesson_1440.png`; e2e in `bluebook-player.spec.ts` |
| — | Lesson quiz left mid-way made «Продолжить» point to a Тесты tab the lesson course does not have | The player remembers the lesson, not the lobby, for lesson quizzes | code review |
| — | Kyrgyz dates in English in Chrome («Pro 6 March 2027 чейин») | Kyrgyz month names from CLDR when the browser has none (13 places) | `after_ky_sidebar_1440.png` («Pro 2027-ж., 6-март чейин») |

Gates: SQLite suite 5143 passed / 63 skipped; `tsc`; i18n parity (6463 keys); `ort.spec.ts`, `ort-visual.spec.ts`
(only `comparison-phone-ky` re-recorded: the new «Чыгуу» link plus answer letters that were already stale) and
`role-links.spec.ts` 22/22; `bluebook-player.spec.ts` with the new exit check; UX check at 1440 and 375 px in ru (+ ky
sidebar) on a copy of production data.

## Step 1 results (lesson plan, lesson page, inline check)

Owner brief of 2026-12-06 (3B now, 4C, 5C with A's player, 7B). Design `docs/designs/student-lessons.md`; studio
upload contract `docs/rules/CONTENT_STUDIO_GUIDE.md`. **Deployed 2026-12-07 (`main` 1a89cd8; Render `/health` and the Worker `SW_VERSION` show it; Neon head `0039_lesson_plan`)** (migration `0039_lesson_plan`; Neon backup
before the deploy: `backup-2026-12-07-before-step1-0039` br-patient-sound-b2p5anfb).

| # | What changed | Where to look |
|---|---|---|
| 1 | «Проверь себя» runs inside the lesson, one question at a time: the server sends the verdict and explanation only after the answer (never the key before), attempts are kept, retries are rate-limited; tests and mocks stay in the full player with ORT rules | `after_lesson_*` |
| 2 | Subjects and stages are real module data (`course_stages`, `course_modules.subject/stage_id`); title fallback only for content uploaded before the contract; strategy lessons never get «Математика» | `after_lessons_*` |
| 3 | A lesson is one unit: page + video + check (`module_items.lesson_item_id`); the studio links existing items with `PATCH …/items/{i} {lesson_item_id}` (no video re-upload) | `after_lesson-full_*`, `after_video_*` |
| 4 | Pro: the first module stays free; locked lessons look locked; one Pro label everywhere, «Открыть всё с Pro» | journey `pro_locked_lesson` |
| — | Journey fixes (`sux-fix1`): lesson checks follow their module's tier (all 222 production checks are `paid`, so free-module checks were closed to non-Pro students; a check no module holds keeps its own tier); a locked check says so up front; 375 px plan: titles no longer break mid-word, «0 из 8» counts the rows shown; 375 px pager stacked; the check card is as wide as the text; in-text callout renamed «Подумай сам» / «Өзүң ойлонуп көр» / «Think first» (it clashed with the check's name); the last answer's verdict stays visible above the result | journey shots; `lesson-inline-check.spec.ts` |

Checks: SQLite suite 5207 passed / 63 skipped; PostgreSQL 5312 passed / 35 skipped; `alembic check`; `tsc`; i18n parity
(6551 keys); affected e2e specs (lesson-plan, lesson-inline-check, lessons, lesson-course, teacher-to-student,
pro-courses, access, modules) and the full CI e2e suite; journey on a copy of production data at 1440 and 375 px
(sign-up → join → first lesson → check of 5 → third lesson → Pro-locked lesson → ORT mock: start, save and exit,
resume, all five sections, result): every step passed, no horizontal scroll, no console errors. Before/after shots in
ru, ky, en at 1440 and 375: `docs/archive/2026-12-07_STUDENT_UX_REVIEW_2026-12_screens/step1/`.

Content findings for the studio: module 4's review quizzes are numbered «Обзор модуля 02/03» (off by one); the
production lesson course has no stored subjects/stages/lesson links until the studio uploads with the contract (until
then students see the fallback: no stages, subject from the title, checks as their own rows). Opening a lesson marks it
done even if its check is not done (design decision 4).

Next: step 2 design `docs/designs/exam-space.md` (one exam, one space; «Прогноз» only after a full mock, as a
range) waits for the owner's review; 10 questions in its Part D.
