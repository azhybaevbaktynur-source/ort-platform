# Guide for the ort-content-studio agent: titles, numbering and videos on BilimSpace

Written 2026-12-06 by the platform agent after the student UX review (`docs/archive/2026-12-07_STUDENT_UX_REVIEW_2026-12.md`).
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

**Tests: code vs title** (session A4, owner 2026-12-08; `docs/rules/BUNDLE_FORMAT.md` §3.3)
- Every test has an internal **`code`** (staff and admin only, searchable, never shown to students) and a student
  **`title`**. Send both when you create a test: `POST /api/v1/courses/{c}/assessments {"code": "ort_coomo_15_ru_mf_y",
  "title": {"ru": "Пробный ОРТ №1"}, ...}`. `code` = the key in `state/tests.json` (for a mock: the bundle
  `source_id`); `title` = its `student_title`.
- `code`: lower-case Latin letters, digits, `_ . -`, ≤ 120 characters, unique among live tests (409 `code_taken`).
  Once set it is fixed; only a platform admin changes it (`PATCH` with `code`; 403 `code_locked` otherwise).
- `title` is required in the course language and in every language of the test before publishing (422
  `title_required`); a title equal to the code or shaped like a key (`ort_mock_1`) is refused (422
  `title_looks_like_code`). Students only ever see the title.
- A bundle manifest may carry `title: {"ru": …, "ky": …}`; where an import fills a test (exam-template attach,
  diagnostic blocks) it sets the title and the bundle `source_id` becomes the code.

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
re-publish the course with the contract below. Exact request shapes: `docs/designs/student-lessons.md` §3 and §8.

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

### 6.1 Topics, roles and the diagnostic plan (D1, DIAGNOSTIC_ONBOARDING_DESIGN C.3)

The ORT topic list is **one list shared by both ORT courses** (profile `ort`). You draft it, the platform admin
imports it; you never invent a topic string that is not in the list (propose new topics to the admin instead). Every
module and every lesson page carries its topics with a **role**: `primary` = the module/lesson teaches the topic,
`secondary` = it mentions or uses it (`m27_strategy`-style modules). The plan, «С чего начать» and «Далее» read primary
links only. A module without a primary topic must have `subject: general` (intro, strategy); a `general` module is
**never** primary for a topic (the API accepts it, `plan-coverage` reports it and the go-live gate fails on it).

Exact requests (all JSON; `{c}` course id, `{m}` module id, `{i}` item id, `{t}` topic id):

| Step | Request | Notes |
|---|---|---|
| Topic list (platform admin) | `POST /api/v1/admin/taxonomy/ort/topics/import[?dry_run=true]` body `{"profile": "ort", "parts": {"<part>": [{"id": "<key>", "title": {"ru": "…", "ky": "…", "en": "…"}, "aliases": ["…"], "weight": {"ru": 6.6, "ky": 4.2}, "diag_items": 2}]}}` (or `{"topics": [{"key", "part_key", …}]}`) | Upsert by key, file order = list order. A re-import of the same file changes nothing; a row without `weight` / `diag_items` keeps the stored values. `weight` = expected items of the topic per test **per language** (a missing language counts 1); `diag_items` 1..4 (default 2; analogies 4, sentence completion 2). Answer `{dry_run, created, updated, unchanged}`. |
| One topic (platform admin) | `POST /api/v1/admin/taxonomy/ort/topics {"key", "part_key", "title", "aliases"?, "weight"?, "diag_items"?}`; `PATCH /api/v1/admin/taxonomy/ort/topics/{t} {"weight"?, "diag_items"?, "title"?, "aliases"?, "position"?, "archived"?}` | `weight` replaces the whole object (`null` clears). Topics are archived (`DELETE` = archive), never deleted. |
| Topic ids (staff) | `GET /api/v1/taxonomy/ort/topics?limit=100` | Map your exact strings (title or alias) to `id`; matching is case-folded, whitespace-collapsed, «ё» = «е». |
| Module topics | `PATCH /api/v1/courses/{c}/modules/{m} {"topics": [{"topic_id": "{t}", "role": "primary"}, {"topic_id": "{t2}", "role": "secondary"}]}` | ≤ 10; `[]` clears; 422 `topic_invalid` (unknown, archived, other profile, bad role, one topic with two roles, > 10). `{"topic_ids": [...]}` is the old all-primary shorthand: never send both. The staff module shape returns `topics: [{topic_id, role}]` (and `topic_ids`). |
| Lesson topics | `PATCH /api/v1/courses/{c}/modules/{m}/items/{owner page item} {"topics": [{"topic_id": "{t}", "role": "primary"}]}` | Page items only (422 `item_kind_invalid` on a video/check/url item); ≤ 10; same 422 `topic_invalid` rules. The item shape returns `topics`. Source: `topic_map.json.lessons.<lesson>.topics`. |
| Coverage checklist (staff of the exam course) | `GET /api/v1/courses/{exam}/plan-coverage` | Per exam course (= language) over the exam and its lesson courses: per topic `weight` (this language), `diag_items`, primary/secondary modules and lessons (published, and the `*_draft` counts of live but unpublished ones, which the gate ignores), diagnostic items per form; `topics_without_primary_module`; `modules_without_primary_topic` (drafts listed with `published: false`); `neutral_modules_with_primary`; `forms` (blocks per part, `parts_missing`, `items_without_topic`, `topics_under_covered`); `lessons_without_video(_items)`; `mocks_published`; the block funnel (counts only); `leaked_items` (diagnostic items whose text also sits in a published, reachable lesson check / test / practice of the exam or its lesson courses: must be 0, gate check `no_leak`) and `leaked_assessments` (≤ 20 `{assessment_id, title, count}`). |
| Question topic backfill (platform admin) | `POST /api/v1/admin/taxonomy/ort/backfill?dry_run=true` then `?dry_run=false` | Sets `bank_questions.topic_id` from the question's topic text (key, title or alias; case-folded, «ё» = «е») in the ORT courses and their lesson courses only; never clears a link; a second run changes nothing. Answer `{totals: {questions, with_topic, matched, unmatched, already_linked, changed}, courses: [...], unmatched_texts: [{text, questions}]}`. Fix the unmatched texts by adding aliases, then run again. |

**The diagnostic form upload (D2; format: `docs/rules/BUNDLE_FORMAT.md` §9).** One zip per exam language and form, uploaded
into the **exam course** (ru `f2a2186b-f8b4-5c06-af1f-7205b865c48f`, ky `faf4c969-a1a6-54dc-a279-060bcc005618`) as a
staff user of it. The zip holds `manifest.json`, the form file **as it is** renamed to `questions.jsonl`
(`work/diagnostic/form_a_<lang>_final.jsonl`: the 15 columns + `diag_topic_id`, `slot`, `q_num`; `origin` is ignored)
and that language's figures folder **as `figures/`** (ru `figures_ru/`, ky `figures_ky/`; never mix them).

```
manifest.json = {"format": "ort-question-bundle", "format_version": 1, "kind": "diagnostic", "form": 1,
                 "source_id": "diag_ort_<lang>_f1", "language": "<lang>", "questions_file": "questions.jsonl",
                 "images_dir": "figures", "question_count": 50,
                 "titles": {"math_1": "Диагностика: Математика 1", ...}}          # titles optional (staff only)
```

| Step | Request | Notes |
|---|---|---|
| 1. Check | `POST /api/v1/courses/{exam}/imports/preview` multipart `file=@diag_ort_<lang>_f1.zip`, `language=<lang>` (send Content-Length) | Nothing is saved. Fix every `errors` entry. Read `diagnostic.coverage` (`items` vs `planned` = `diag_items` per topic) and the warnings `diag_under_covered`, `topic_unmatched` (the row's `diag_topic_id` and `topic` match no topic: fix the key or ask the admin for an alias), `topic_other_part`, `part_missing`. Coverage must be clean before production (gate check 1). |
| 2. Import | `POST /api/v1/courses/{exam}/imports` with the same body | Creates the five blocks (published, untimed, one attempt each, free). Store `diagnostic.blocks[].assessment_id` per part in `platform.json`. |
| 3. Re-upload (corrections) | the same two calls with `"assessments": {"math_1": "<id>", "math_2": "<id>", "analogies": "<id>", "reading": "<id>", "grammar": "<id>"}` added to `manifest.json` | Without the ids the import answers **409 `diagnostic_exists`** (`error.details.blocks` lists them). Same block ids; questions upserted by `slot`; a new block version only when content changed (students who already started keep theirs). |
| 4. Verify | `GET /api/v1/courses/{exam}/plan-coverage` | `forms[0].complete`, `parts_missing = []`, `topics_under_covered = 0`, `items_without_topic = 0`. |

Errors to handle: `diagnostic_not_supported` (not an exam course), `diagnostic_part_unknown` (a `section` outside the
five parts), `diagnostic_slot_missing`, `duplicate_external_id` (two rows with one `slot`), `diagnostic_assessment_mismatch`
(a wrong id in `assessments`), the usual row and image errors of the bundle import. Form 2 later: the same calls with
`"form": 2` (a new `source_id`), 0 overlap with form 1, checks and mocks. Its items never go into the public repo (C.8).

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
language). Full rules and what students see until then: `docs/designs/ort-mock-upload.md`.

Material: one ORT question bundle zip per mock in the format of `docs/rules/BUNDLE_FORMAT.md` (ort-digitizer output:
`manifest.json` + `questions.csv` with the 15 columns + `images/`), **150 questions: 30 math_1 (comparison, answers
A–D), 30 math_2, 30 analogies, 30 reading (with passages), 30 grammar**, every question with an explanation,
`language` = `ru` for «ОРТ (на русском)» and `ky` for «ОРТ (на кыргызском)» (Kyrgyz mocks must be Kyrgyz content).
Never reuse the questions of the lesson checks; each mock is a different source.

Per mock (`{c}` = the ORT course id: ru `f2a2186b-f8b4-5c06-af1f-7205b865c48f`, ky
`faf4c969-a1a6-54dc-a279-060bcc005618`):
1. `POST /api/v1/courses/{c}/imports/preview` (multipart: `file` = the zip, `language`, `exam_type=full_main`;
   send a Content-Length header); fix every error it lists; then the same body to `POST /api/v1/courses/{c}/imports`.
   Note the bank id it returns. Re-importing a corrected zip updates the questions (no duplicates).
2. `POST /api/v1/courses/{c}/assessments {"code": "<the bundle source_id>", "title": {"ru": "Пробный ОРТ №1"},
   "preset": "ort_main", "languages": ["ru"], "placement": "tests"}` (§2: code vs title) (ky: Kyrgyz title, `["ky"]`). The five sections with the official
   timers are created automatically; do not change them.
3. For each of the five sections: `POST .../assessments/{a}/sections/{s}/items/bulk {"bank_id": <bank>,
   "filter": {"section": "math_1"}, "group_passages": true}` (the section key matches the section). Check that each
   section reports 30 added.
4. `POST .../assessments/{a}/validate` (must report no errors), then `POST .../assessments/{a}/publish`.
5. The first mock of each language free: `PATCH /api/v1/platform/access/exams/{a} {"access_tier": "free"}` (platform admin);
   the others stay `paid`.
6. Check as a student: the mock appears under «Тесты», the lobby shows 5 sections, 150 questions, 3 ч 35 мин.
Titles: «Пробный ОРТ №N» / «Сынамык ЖРТ №N» (≤ 40 characters, no dates or file names).

### 8.4 Upload ORT subject tests (owner 2026-12-17; `docs/designs/ort-subject-tests.md`)

Subject tests live in **13 subject courses** created by the platform (draft; template `ort_subject`; one subject each;
never in the two main ORT courses, which refuse them). The studio creates tests in them, it never creates courses.
The platform admin publishes a course when its first test is published.

| lang | course | `subject_key` | course id |
|---|---|---|---|
| ru | ОРТ: Математика | `advanced_math` | `ebbf64dd-ff06-58cd-8532-e290935abaf6` |
| ru | ОРТ: Физика | `physics` | `43dd7db9-8415-5bb4-8633-39db1a3cab56` |
| ru | ОРТ: Химия | `chemistry` | `8c72c978-8e08-5a5c-8ed4-e1ee83977859` |
| ru | ОРТ: Биология | `biology` | `1d5d6a99-ad1e-5ad9-acf1-8a1e058a833e` |
| ru | ОРТ: История | `history` | `879778c6-40e3-5cd3-bb35-8f6095d73c4b` |
| ru | ОРТ: Английский язык | `english` | `072e4b50-b272-5f8b-916e-1a299475f72a` |
| ru | ОРТ: Русский язык | `native_language` | `a13e2fee-925c-5ddc-80cf-7aa9212dcf17` |
| ky | ЖРТ: Математика | `advanced_math` | `76427e3c-3b0c-51aa-9e1c-41def491c2f4` |
| ky | ЖРТ: Физика | `physics` | `719e46a2-7537-5eae-835a-03f3bd3df03e` |
| ky | ЖРТ: Химия | `chemistry` | `1dce15c1-897a-5225-9e33-89d2fd9ef0e4` |
| ky | ЖРТ: Биология | `biology` | `7fa6b001-ace6-5bd5-9e44-bdacaa3fb944` |
| ky | ЖРТ: Тарых | `history` | `019b337a-e20d-57c5-9bb8-98747716e614` |
| ky | ЖРТ: Кыргыз тили (адабият жана мамлекеттик тил) | `native_language` | `7e4f528a-987f-589c-9855-7346ce23315a` |

Per test, as §8.3 with these differences: import with `exam_type=subject`; create with `"preset": "ort_subject",
"subject_key": "<the course's key>"` (any other key → 422 `subject_mismatch`), title «<Предмет>: предметный тест №N» /
«<Предмет>: предметтик тест №N»; one section, timer set automatically (80 min math, physics, chemistry; 60 min others;
locked); one `items/bulk` with `filter.section` = the bundle's section key and `group_passages: true` (English and
native-language tests get passage headers). Мамлекеттик тил tests go in the ky Кыргыз тили course, numbered separately.
English only in the ru course. **The first test of each subject course free**, the next ones paid
(`PATCH /api/v1/platform/access/exams/{a}`). Check every test in teacher preview before publishing.

