# Guide for the ort-content-studio agent: titles, numbering and videos on BilimSpace

Written 2026-12-06 by the platform agent after the student UX review (`docs/STUDENT_UX_REVIEW_2026-12.md`).
Audience: the agents in `~/ort-content-studio` (lesson-author, curriculum-architect, publisher, video renderer).
The platform does not change your project; copy what you need into your own docs (`AUTHOR_KIT.md`, `PUBLISHING.md`,
`VIDEO.md`) and scripts.

The one principle: **content ships words and pictures; the platform owns numbers, order, time and progress.**
The platform numbers modules and lessons, shows durations, shows "N of M", runs timers, and draws progress bars.
Anything of that kind baked into a title or a video will sooner or later disagree with what the platform shows next
to it, and the student sees two different numbers for one thing.

## 1. Where titles appear (so you can judge length)

| Place | Width for the title | What fits per line (ru, ~15 px) | Behaviour |
|---|---|---|---|
| Course «Уроки» list, 1440 px | ~600 px | ~65 characters | one line, wraps if longer |
| Course «Уроки» list, 375 px | ~200 px next to the time chip | ~20–22 characters | wraps; 3 lines look heavy |
| Lesson page outline (right column), 1440 px | ~200 px | ~22–25 characters | wraps (it was cut with «…» until 2026-12-06) |
| Lesson page heading, 1440 / 375 px | ~730 / ~340 px | ~40 / ~18 characters at heading size | wraps |
| Sidebar «Мои курсы» (course titles) | ~180 px | ~22 characters | one line, cut with «…» |
| Quiz card inside a lesson | ~600 px | ~60 characters | wraps |
| Player top bar (tests) | ~450 px at 1440, ~150 px at 375 | — | one line, cut with «…» |

## 2. Title rules

**Lessons (page and video items)**
- Target **≤ 40 characters**, hard maximum **50**. Today the median is 30 (good) and 9 titles are 53–61; shorten those.
  Example: «Пять вариантов: I/II/III, «не может быть», проверка вариантов» (61) → «Пять вариантов и «не может быть»» (32).
- Say what the student will be able to do or recognise: «Проверочное предложение в аналогиях», not «Урок 3».
- One idea, at most one colon. No lists of three things after the colon (put those in the lesson's first paragraph).
- Sentence case, no full stop, no quotes around the whole title, no emoji.
- **No numbers that describe position**: no «Урок 3», «l02», «m08-l03», «Часть 2 из 4». The platform numbers items.
- **Never a file name or key.** Every upload must pass an explicit title; `scripts/render_module.py:178`
  (`title=fm.get("title") or lesson`) and `upload_video.py --title` should refuse to run without a front-matter
  title instead of falling back to the file stem. (A platform admin uploaded `l02_pace` by hand on 2026-12-05 and it
  went live with that name; the platform upload form now requires a name too.)
- A video and the page it belongs to may share the title only if they are the same lesson; otherwise make the video
  title name what the video shows («Темп на примере: 6 заданий за 9 минут»).

**Modules**
- Target **≤ 35 characters**, hard maximum **45**. Form: «Математика: дроби и проценты» (subject, colon, topic).
- **No «NN.» prefix.** The platform already prints the module number in front of the title, so today students read
  «1  00. Как устроен ОРТ…» and «28  27. Стратегия…»: two numbers that differ by one. Remove the prefixes from
  `platform.json modules[].title` and re-publish the titles.
- Keep the subject word first and exactly one of: «Математика», «Аналогии», «Чтение», «Грамматика», «ОРТ» (intro and
  strategy). If the owner picks the "by ORT part" structure in the review (item 4), the platform will group by it;
  until a real `subject` field exists the platform may read it from this first word.

**«Проверь себя» quizzes**
- The lesson quiz card already says «Тест к уроку» and «N вопросов», and the quiz sits right under its lesson. Repeating
  «Проверь себя: » + the full lesson title makes 31–74-character titles that are cut in the player bar.
- Use **«Проверь себя»** alone, or «Проверь себя: <topic ≤ 25 characters>» when a module has two quizzes for different
  topics. Module review quizzes: «Обзор модуля: <topic>» without the module number.
- Diagnostics keep their names («Диагностика: математика»): those are fine.

## 3. Numbers and time: what must NOT be inside videos

The student sees the platform's own numbers right around the player: lesson position in the outline, «2 мин» from the
file's real length, «Пройдено 1 из 11», and the player's own time and progress bar. So inside the video:

| Do not burn in | Why | Instead |
|---|---|---|
| Lesson numbering in the corner («Математика · урок N», `anim.py:756-785` TAG) | the platform order changes when modules are re-arranged; the number then contradicts the outline | drop the TAG, or keep only the subject word («Математика») if you want a corner label |
| A whole-video progress bar (`anim.py:781-783`, 5 px at the bottom) | the player already has a progress bar right under it; two bars, one of them not seekable | remove it |
| Running countdowns that look like UI («9:00 → 7:00 → … 0:00» in `l02_pace.anim.py`) | a student reads a corner clock as a real timer and compares it with «2 мин» on the page; the owner did exactly that | if timing is the lesson's subject, draw it as a labelled illustration inside the scene («Пример: 6 заданий · 9 минут»), not a big clock; never tick a clock in real time |
| Counters of the platform's kind («Задание 3 из 6», «Вопрос 2/5») over the whole video | same confusion as above | name the example instead («Пример с дробями») |
| The video's own length or «N минут» as a promise | the platform shows the real length | — |

Facts about the ORT itself are content, not UI, and are fine: «30 заданий · 45 минут» on a slide about the parts of the
test is teaching material. Keep such facts inside a table or a card in the scene, never in a screen corner where UI
usually sits.

## 4. Video design that fits the player and the brand

**Format.** Keep 1280×720, 16:9, 30 fps, H.264 + AAC, `+faststart`, ≤ 50 MiB (platform limit), loudness about −16
LUFS. The player is 16:9 with the platform's own controls (play, time, speed, captions, full screen).

**Readable on a phone.** At 375 px the video is about 343 px wide, i.e. shown at ~27 % of 1280. Text that is 18 px in
the source (the current corner TAG) becomes ~5 px: unreadable. Rules at 1280×720:
- body text ≥ 40 px, headings ≥ 56 px, formulas ≥ 48 px; nothing smaller than 32 px;
- at most ~8 words or one formula line per screen moment;
- keep 64 px clear on the left and right, and the **bottom 15 %** (108 px) free of important content: captions and the
  player's controls sit there.

**Length.** 1–5 minutes per video (today: 70–235 s, median 108 s; good). One idea per video. If a topic needs more,
split it into two lessons rather than one long video.

**Look.** Your «Teal & sun» palette is close to the platform but brighter and warmer. To look like one product:
- background: white or the platform's very light sky (#F0F7FF-like) rather than a mint→cream gradient, so the video
  does not look like a different site inside the page;
- ink: dark navy/slate; accent: teal or the platform blue for highlights; **one** warm accent (gold/yellow) only for the
  key answer or rule, as on the platform (gold = the important thing);
- green/red only for correct/incorrect;
- no logo, no title card, no end card: the platform shows the title above the player and «Следующий урок» below it.
  Start on the first idea within the first second.

**Captions.** Always upload the VTT (you already do). Captions are what students on a bus with no headphones use.
Keep caption lines ≤ 42 characters, two lines at most.

**First frame.** The first frame is what students see before pressing play (and the platform may use it as a poster):
make it meaningful (the key visual of the lesson), not a blank background.

## 5. Durations and lesson metadata

- `minutes` in a lesson's front matter becomes the «10 мин» chip. Set it to the honest reading-and-doing time of the
  page (without its quiz and video, which have their own times), rounded to 5 minutes.
- The platform reads a video's length from the file; do not set it by hand.

## 6. Upload contract: one lesson = video + text + check (from 2026-12, step 1 of the student redesign)

The platform now shows one row and one page per lesson: the video on top, the text, then the «Проверь себя» check
answered inline on the page (the server checks each answer; correct answers never reach the browser early). Modules carry
a stored **subject** and **stage**; the student plan groups modules by stage and filters by subject. Until you
re-upload, the platform guesses the subject from the module title's first word and shows modules without stages: please
re-publish the course with the contract below. Exact request shapes: `docs/phases/STUDENT_STEP1_DESIGN.md` §3 and §8.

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

**Stages for «Подготовка к ОРТ (рус.)».** You choose them (the platform does not invent names). About 7 stages of ~4
modules, each named by what the student achieves, e.g. «Знакомство с ОРТ», «Метод для каждой части», …, «Стратегия и
пробные тесты». Keep stage names ≤ 30 characters.

## 7. Checklist before publishing a module

1. Every lesson, video and quiz has an explicit title; no file names, keys or numbers of position.
   The module has `subject` and `stage_id`; every video and check is attached to its lesson page (`lesson_item_id`);
   a lesson check has 5–8 questions (≤ 10), no time limit, free navigation, `allowed_attempts: -1` (unlimited; the
   platform limits retries to 5 a day) and `show_correct_answers: true` (else students see only right/wrong); module
   reviews are `placement = tests`.
2. Lesson titles ≤ 50 characters (aim ≤ 40), module titles ≤ 45 without «NN.», quiz titles short.
3. Videos: no corner lesson number, no progress bar, no countdowns that look like UI; text ≥ 32 px at 720p; bottom 15 %
   free; VTT attached.
4. Look at the module once on the platform at 375 px and 1440 px (course «Уроки» list, one lesson page, one quiz card)
   before telling the owner it is done.

## 8. Current tasks from the owner (2026-12-07)

State on production (checked 2026-12-07): «Подготовка к ОРТ (рус.)» (`4d064ee8-7068-4077-a34b-ceb0eb4c9253`) is
**published but private**, 28 modules, 1 video uploaded, **no lesson has its video yet**; «ЖРТга даярдоо (кырг.)»
(`06b0955e-b0bf-4050-a5c9-7a9cd417e605`) is a **draft**, private, 19 modules all unpublished, 50 videos uploaded, 24
lessons with a video. Neither course has module subjects or stages yet. Do the tasks in this order and report each
one to the owner.

### 8.1 Finish both lesson courses (contract of §6)

1. Re-upload with the §6 contract: stages, `subject` on every module, every video and check linked to its lesson
   (`lesson_item_id`). Russian: upload the rendered videos (112) and attach them. Kyrgyz: finish the missing videos.
2. Fix the known content issues: module 4's reviews are numbered «Обзор модуля 02/03» (off by one); titles per §2.
3. Keep the first module(s) free (`access_tier: free`), the rest `paid`, as now (3 free modules in each course).
4. Run the §7 checklist and look at both courses at 375 px and 1440 px.

### 8.2 Open the courses to students (only after 8.1 is done for that course)

Use the API with the owner's staff account, **never direct database edits**: the platform enrols the exam's students
in the lesson course automatically when a course becomes visible, and that only runs through the API.
- Russian: `PATCH /api/v1/courses/4d064ee8-7068-4077-a34b-ceb0eb4c9253 {"visibility": "catalog"}`.
- Kyrgyz: publish the modules (`PATCH .../modules/{m} {"published": true}` for each), then
  `POST /api/v1/courses/06b0955e-b0bf-4050-a5c9-7a9cd417e605/publish`, then
  `PATCH /api/v1/courses/06b0955e-b0bf-4050-a5c9-7a9cd417e605 {"visibility": "catalog"}`.
- Leave `enrollment_mode: open` and no `enrollment_limit` (a seat limit stops the automatic enrolment).
- Check as a student account: the course appears under the exam (ru: «ОРТ (на русском)», ky: «ОРТ (на
  кыргызском)») and the first lesson opens.

### 8.3 Upload full ORT mock tests

Production has **no** full ORT mock test. Needed: **at least 2 per language, 1 of them free** (good: 4–6 per
language). Full rules and what students see until then: `docs/phases/ORT_MOCK_UPLOAD.md`.

Material: one ORT question bundle zip per mock in the format of `docs/BUNDLE_FORMAT.md` (ort-digitizer output:
`manifest.json` + `questions.csv` with the 15 columns + `images/`), **150 questions: 30 math_1 (comparison, answers
A–D), 30 math_2, 30 analogies, 30 reading (with passages), 30 grammar**, every question with an explanation,
`language` = `ru` for «ОРТ (на русском)» and `ky` for «ОРТ (на кыргызском)» (Kyrgyz mocks must be Kyrgyz content).
Never reuse the questions of the lesson checks; each mock is a different source.

Per mock (`{c}` = the ORT course id: ru `f2a2186b-f8b4-5c06-af1f-7205b865c48f`, ky
`faf4c969-a1a6-54dc-a279-060bcc005618`):
1. `POST /api/v1/courses/{c}/imports/preview` (multipart: `file` = the zip, `language`, `exam_type=full_main`;
   send a Content-Length header); fix every error it lists; then the same body to `POST /api/v1/courses/{c}/imports`.
   Note the bank id it returns. Re-importing a corrected zip updates the questions (no duplicates).
2. `POST /api/v1/courses/{c}/assessments {"title": {"ru": "Пробный ОРТ №1"}, "preset": "ort_main",
   "languages": ["ru"], "placement": "tests"}` (ky: Kyrgyz title, `["ky"]`). The five sections with the official
   timers are created automatically; do not change them.
3. For each of the five sections: `POST .../assessments/{a}/sections/{s}/items/bulk {"bank_id": <bank>,
   "filter": {"section": "math_1"}, "group_passages": true}` (the section key matches the section). Check that each
   section reports 30 added.
4. `POST .../assessments/{a}/validate` (must report no errors), then `POST .../assessments/{a}/publish`.
5. The first mock of each language free: `PATCH /api/v1/access/exams/{a} {"access_tier": "free"}` (platform admin);
   the others stay `paid`.
6. Check as a student: the mock appears under «Тесты», the lobby shows 5 sections, 150 questions, 3 ч 35 мин.
Titles: «Пробный ОРТ №N» / «Сынамык ЖРТ №N» (≤ 40 characters, no dates or file names).
