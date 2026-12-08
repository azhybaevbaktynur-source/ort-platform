# ORT mock tests on production: what to upload (2026-12-07)

**Status:** approved 2026-12-07 (upload task for the content studio; open until production has the mocks).

Production has **zero** full ORT mock tests (`preset = ort_main`) in «ОРТ (на русском)» and «ОРТ (на кыргызском)».
Step 2 («Сегодня», «Пробный ОРТ» card, Прогноз) needs them before it is switched on for everyone.

## What to upload

| Course | Language | Minimum before step 2 goes live for everyone | Good |
|---|---|---|---|
| ОРТ (на русском) | ru | **2 full mocks** (1 free, 1 paid) | 4–6 (one per week before the exam) |
| ОРТ (на кыргызском) | ky | **2 full mocks** (1 free, 1 paid) | 4–6 |

One mock = one ORT question bundle zip (format `docs/rules/BUNDLE_FORMAT.md`, produced by ort-digitizer): `manifest.json` +
`questions.csv` (the 15 columns) + `images/`, **150 questions: 30 × math_1 (comparison, answers A–D), 30 × math_2,
30 × analogies, 30 × reading (with passages), 30 × grammar**, `language` = `ru` or `ky` matching the course, every
question with an explanation. Kyrgyz bundles must be Kyrgyz content (the ky course shows only ky versions).
Why two: the Прогноз needs a full mock; a free student needs one free mock to see it at all (owner Q3: «Сегодня»
always offers a free step); the second lets a student retake or see a ±10 band.

## Steps per mock (UI; the same calls work by API with a staff token)

1. Course → Банк вопросов → Импорт (`/ru/courses/{course}/bank/import`): choose the zip, language, format «ОРТ»,
   preview, confirm (`POST /courses/{c}/imports/preview`, then `/imports`; multipart `file`, `language`,
   `exam_type=full_main`, optional `target_bank_id`). Re-uploading a corrected zip updates questions, no duplicates.
2. Course → Тесты → Создать: preset «ОРТ (основной)», language ru/ky, placement Тесты
   (`POST /courses/{c}/assessments {title, preset:"ort_main", languages:["ru"], placement:"tests"}`); the five
   sections with ORT timers are created automatically.
3. Each section → «Добавить вопросы» → the bank, filter by section → add all
   (`POST .../sections/{s}/items/bulk {bank_id, filter:{section:"math_1"}, group_passages:true}`), five times.
4. Проверить → Опубликовать (`POST .../validate`, `POST .../publish`).
5. Admin → Доступ → Экзамены: set the first mock **free** (`PATCH /access/exams/{assessment_id}
   {access_tier:"free"}`); new tests in platform courses start as paid.

The platform does not check "exactly 30 per section"; the digitizer's manifest is the guarantee. The content studio
can do all five steps by API with a staff account of the course.

## What students see until then

- Flag off (everyone except the owner and test accounts): today's screens, unchanged.
- Flag on with no mock: «Сегодня» shows the «Пробный ОРТ» card as «Пробные тесты появятся здесь» (no button), no
  Прогноз, the five part bars from lesson checks only (with «мало данных» where under 10 answers), and the «Далее»
  card with the next lesson or a free step. Nothing breaks.
