# Consistency audit, 2026-12-08

**Status:** proposed (owner brief 2026-12-08, points 1–11). Docs and mockups only: nothing in code or production data
was changed. Production was read with SELECT queries only. Code is at `main` = `lms` 315df23.
Mockups: `docs/screens/consistency-audit-2026-12/`. Rules that come out of this audit: `docs/rules/UI_CONTRACT.md`.

---

## Owner summary (one page)

**What went wrong, in one sentence:** each new feature was designed and checked on its own (with local data shaped
the way the design expected), and nobody compared the live student journey on production with earlier decisions.

| # | Your point | What we found | Proposed fix |
|---|---|---|---|
| 1 | Lesson checks open the full player | **Not a code regression.** The inline check works, but on production **0 of 365** lesson checks are linked to their lesson (`lesson_item_id`). Unlinked checks fall back to the old behaviour: their own row plus a card that opens the player. Module 00's two «Диагностика» quizzes are 20 questions, which is over the inline limit of 10, and the diagnostic design says to delete them. The 45 module reviews are filed as lesson quizzes instead of tests. «00.» is in the stored titles. | **Studio data fix**, no code: link 316 checks and 24 videos, move 45 reviews to «Тесты», delete m00 l04/l05 (this also closes a 13-question leak into the diagnostic), strip «NN.» from 47 titles. **Platform fix:** an admin warning when a lesson course has unlinked checks, so this never stays invisible again. |
| 2 | Three question screens | There are actually **3 answer screens and 4 read-only ones**. The comparison columns are drawn in **7 different places**. The split causes 6 real defects. | **One question card** (`QuestionView`), and **one player** whose settings come from the server. Only lesson checks of up to 10 questions stay inline. One difference from your preference: «Не знаю — дальше» only in the diagnostic, never in ORT mocks or scored tests. |
| 3 | Plan reorders modules | Reordering **was written into the approved diagnostic design**. The approved text said "weak modules first *inside each stage*", but the course has no stages, so it reorders the whole course. 7 modules get «Начните здесь», all Pro. A free student's «Далее» is a locked module. Weak needs at least 2 answers, both wrong. The «1 ответ из 10» on the same screen comes from a different count that excludes the diagnostic. | Do it your way: **never reorder**. **One** «Начните здесь» (the earliest weak module the student can open). Other weak modules get a quiet «Слабая тема» chip. «Далее» never shows a locked module first. Show the evidence: «0 из 2 в диагностике». |
| 4 | Tabs | 5 text tabs need 453 px; a 360 px phone has 328 px. | **Сегодня · Уроки · Тесты · Повторение · Прогресс.** Below 640 px: icon over a 12 px label (302 px in ru, fits). |
| 5 | Internal names | see §5 | Two fields: internal code (staff only) + required display title; student APIs send only the title. |
| 6 | Helper texts | see §6 | Each grey sentence marked keep / remove / redesign; empty cards hidden. |
| 7 | Course page | «Уроки 1 из 92» is the **whole math subject**: the subject `math` maps to both Математика 1 and Математика 2. The part rows and the forecast appear on both Сегодня and Прогресс, and the mock appears 3 times. No exam countdown and no mistakes count. | Сегодня = countdown + one «Далее» + two tiles (mock, mistakes) + one forecast line. Lesson progress lives in «Уроки». Mockups at 375 and 1440. |
| 8 | Language | The footer switcher duplicates the header one. The **/ky/help bug** is a saved browser language that silently overrides the URL on every page. | Remove the footer switcher. The URL language always wins. |
| 9 | Mocks and old mistakes | Deleting a mock only hides it, and attempts are kept. The mistakes list and part accuracy forgot to skip deleted mocks, while the forecast and history skip them. | One filter line: mistakes from deleted mocks are hidden (restorable). |
| 10 | Process | 6 causes (§10). | `docs/rules/UI_CONTRACT.md` (done, referenced from AGENTS.md); a production data check and a production journey before "done"; the handoff cut to current state (done). |
| 11 | Docs | 161 docs: 101 history, 58 current, 7 partly outdated, 4 superseded. Only 4 paths are read by tests or CI. | `docs/` = `README.md` (index) + `rules/` + `designs/` + `runbooks/` + `legal/` + `research/` + `archive/`. The move happens only after your OK. |

**Decisions I need from you** (everything else follows your stated preferences):
- **D1** «Не знаю — дальше»: only in the diagnostic (my recommendation) or in every test?
- **D2** Mistakes from deleted mocks: hide (my recommendation) or keep with the label «Удалённый тест»?
- **D3** Stripping «NN.» from module titles: always, in the platform (my recommendation, as a safety net), or leave it to the studio?
- **D4** «Далее» for a free student whose weak modules are all Pro: the first free module plus the line «Pro открывает N модулей со слабыми темами» (my recommendation)?
- **D5** The docs structure in §11 (go / change).
- **D6** The build plan at the end (A, B, C).

---

## 1. Lesson checks

**What we decided.** STUDENT_UX_REVIEW §7 option B, built in Student step 1 (`student-lessons.md`, mockup
`docs/archive/2026-12-07_STUDENT_UX_REVIEW_2026-12_screens/mock_lesson_1440.png`):
- A lesson is one unit: page, then video, then an inline «Проверь себя», all in one plan row.
- A check is attached to its lesson by `module_items.lesson_item_id`.
- A check with more than 10 questions falls back to the card and the full player (`inline_too_long`).
- Module reviews are `placement = tests` and open the player.
- The studio links its existing items with `PATCH …/items/{i} {lesson_item_id}`, per `../rules/CONTENT_STUDIO_GUIDE.md` §6.
- Module titles carry no «NN.».

**What is live** (production, 2026-12-08):

| | ru «Подготовка к ОРТ (рус.)» (published, private) | ky «ЖРТга даярдоо (кырг.)» (draft) | Total |
|---|---|---|---|
| Lesson pages | 195 | 125 | 320 |
| Quizzes attached to a lesson | **0 of 222** | **0 of 143** | **0 of 365** |
| Checks of ≤ 10 questions shown as their own row, with a card that opens the full player | 193 | 123 | 316 |
| Module 00 «Диагностика: математика / аналогии, чтение, грамматика» (20 questions; design C.8 says to delete them) | 2 | 2 | 4 |
| Module reviews and the course final filed as `placement = lesson` instead of `tests` | 27 | 18 | 45 |
| Videos attached to their lesson | — | 0 of 24 | 0 |
| Quiz title equal to its lesson title, or «Проверь себя: » + the full lesson title | 6 | 2 | 8 |
| Module titles starting with «NN.» | 28 of 28 | 19 of 19 | 47 |
| Stages | 0 | 0 | 0 |

**Why they differ.**
1. **Missing studio linking (the main cause).** The platform shows an unattached check the pre-step-1 way:
   - its own row in the plan (`frontend/src/lib/lms/plan.ts:38-40`);
   - the «Тест к уроку · N вопросов» card, which opens the player (`components/lms/modules/LessonView.tsx:306,324-325`, `LessonQuizCard.tsx:117-125`).
   
   The inline path only runs for an attached check (`LessonView.tsx:361-369`), so on production it is never reached.
2. **Size rule (module 00 only).** «Диагностика: математика» has 20 questions. Even attached, it would use the card
   and the player (`inlineTypes.ts:116`, server 409 `inline_too_long`). By design it should not exist at all:
   `diagnostic.md` C.8 retires m00 l04/l05. They are still published, and **13 of their questions are
   identical to the live ru diagnostic form 1** (a leak; the agreed switch-over removes them when the diagnostic goes
   «Для всех»).
3. **Reviews filed as lesson quizzes.** 45 reviews are `placement = lesson`. As a result:
   - They show the label «Тест к уроку».
   - They are hidden from «Тесты» (`assignments/scopes.py:34-37`).
   - The plan does not count them as reviews (`plans/service.py:216`).
4. **«00.»** The studio stored a `subject` on every module on 2026-12-07 but left the «NN.» prefixes in. The platform
   strips «NN.» only from modules **without** a subject (`backend/app/lms/modules/plan.py:34-40`, design §1.2: a
   fallback for old content). Once the subjects landed, the prefix became visible.
5. **Not a regression.** No commit after the step 1 deploy (1a89cd8) changed the attach, inline or size logic.
6. **Why nobody noticed.** The step 1 journey check ran on a local production copy where the agent had *applied* the
   stages and links itself (`sux/contract.py`), so it showed the designed state. The handoff of 2026-12-07 recorded
   "production lesson course has no stored subjects/stages/links until the studio re-uploads", but no check followed up.

**Every lesson where live differs from the design.** Every lesson that has a check: all of them, because none is
linked. Per module (pages / checks shown as their own row; the own-row count includes the module review):

| ru module (tier) | Pages | Own-row checks | ky module (tier) | Pages | Own-row checks |
|---|---|---|---|---|---|
| 00 Как устроен ОРТ (free) | 5 | 5 (3 checks + 2 diagnostics) | 00 ЖРТ кандай түзүлгөн (free) | 5 | 5 |
| 01 Сравнение величин (free) | 7 | 8 | 01 Чоңдуктарды салыштыруу (free) | 7 | 8 |
| 02 Аналогии: метод (free) | 7 | 8 | 02 Аналогия (free) | 6 | 7 |
| 03 Числа, делимость | 7 | 8 | 03 Сандар, бөлүнүү | 7 | 8 |
| 04 Грамматика: лексика | 8 | 9 | 04 Грамматика: сөздүн мааниси | 7 | 8 |
| 05 Дроби, проценты | 8 | 9 | 05 Бөлчөктөр, пайыздар | 8 | 9 |
| 06 Аналогии и ДП | 8 | 9 | 06 Сүйлөм толуктоо | 5 | 6 |
| 07 Выражения и формулы | 7 | 8 | 07 Окуу: текст жана фактылар | 8 | 9 |
| 08 Чтение: факты | 8 | 9 | 08 Туюнтмалар | 7 | 8 |
| 09 Степени и корни | 8 | 9 | 09 Аналогия: бүтүн – бөлүк | 5 | 6 |
| 10 Аналогии: род и вид | 5 | 6 | 10 Даража жана тамыр | 8 | 9 |
| 11 Уравнения | 9 | 10 | 11 Грамматика: сөз айкашы | 5 | 6 |
| 12 Орфография | 5 | 6 | 12 Окуу: тыянак | 7 | 8 |
| 13 Треугольники | 9 | 10 | 13 Теңдемелер | 9 | 10 |
| 14 Чтение: вывод | 7 | 8 | 14 Сүйлөм мүчөлөрү | 5 | 6 |
| 15 Текстовые задачи | 7 | 8 | 15 Бурчтар, үч бурчтуктар | 9 | 10 |
| 16 Аналогии: функция | 7 | 8 | 16 Аналогия: милдет | 4 | 5 |
| 17 Среднее, вероятность | 8 | 9 | 17 Сүйлөм толуктоо: логика | 6 | 7 |
| 18 Суффиксы, Н/НН | 7 | 8 | 18 Тексттик маселелер | 7 | 8 |
| 19 Координаты, функции | 8 | 9 | | | |
| 20 Формы слова | 5 | 6 | | | |
| 21 Площадь, круг | 8 | 9 | | | |
| 22 Чтение: главная мысль | 6 | 7 | | | |
| 23 Построение предложения | 7 | 8 | | | |
| 24 Объёмные фигуры | 6 | 7 | | | |
| 25 Аналогии: особые случаи | 5 | 6 | | | |
| 26 Пунктуация | 7 | 8 | | | |
| 27 Стратегия (final 20 q.) | 6 | 7 | | | |

The full item-level evidence (titles, question counts, ids) is in the scratch report; the studio can recompute it
with `GET /courses/{c}/modules` and attach each check to the page directly above it.

**Proposed fix.**
1. **Studio, data only** (brief through `ort-content-studio-22`; production writes need your OK in its window):
   - Link 316 checks and the 24 ky videos (`PATCH …/items/{i} {lesson_item_id: <page above>}`).
   - Set the 45 reviews and finals to `placement: tests` and rename them «Обзор модуля: <тема>».
   - Delete m00 l04/l05 in both languages. This closes the leak and fits the E5 switch-over.
   - Remove «NN.» from 47 module titles.
   - Optionally add stages.
2. **Platform:**
   - Always strip a leading «NN.» for students (D3).
   - Add a warning card on Admin → Services (the gate card) and on the teacher course page: «N проверок не привязаны к урокам · M обзоров в разделе уроков».
   - Make the coverage endpoint report these counts so the studio's own gate fails.

## 2. Question screens

**What we decided.**
- Bluebook player (2026-11-01): one player for ORT and general exams.
- STUDENT_UX_REVIEW §7: short checks inline; tests, module reviews and mocks in the full player.
- The diagnostic design (C.0, C.6) made each block an ordinary untimed attempt that "reuses the inline-check
  components". It never decided *against* the player. The separate runner was an implementation shortcut.

**What is live.**

| # | Screen | Component | Answers? |
|---|---|---|---|
| 1 | Full-screen player (mocks, tests, reviews, practice, checks > 10, staff preview) | `player/PlayerShell` → `ItemView` | yes |
| 2 | Inline «Проверь себя» | `modules/InlineCheck` (own stem, columns and `OptionRow`) | yes |
| 3 | Diagnostic runner `/start/run` | `plan/DiagnosticRunner` (a copy of the inline one) | yes |
| 4 | Practice feedback | player + `practice/PracticeCheck` | yes |
| 5 | Result and answer review, Ошибки | `results/ReviewItemCard` | read-only |
| 6 | Bank «student view» preview | `content/StudentPreview` | read-only |
| 7 | Bank version history | `content/VersionView` | read-only |
| 8 | Отмеченные list line | `progress/SavedPage` | summary |

The comparison (math_1) is drawn in 7 places with no shared component:
- **Player:** two columns when both are short, stacked otherwise; pill labels; large values.
- **Inline and diagnostic:** always two columns, never stacked, so long text or images overflow at 375 px.
- **Review card:** stacked, with **no А–Г letters**.
- **Staff preview:** uses the ky label «тилкеси», while the others use «колонкасы».

**Defects caused by the split:**
1. Inline and diagnostic columns never stack (`InlineCheck.tsx:375`, `DiagnosticRunner.tsx:241`).
2. Inline and diagnostic lose ORT line numbers and the passage image.
3. Practice explanations show raw LaTeX (`PracticeCheck.tsx:116`).
4. The review card has no letters for comparison answers.
5. VersionView uses Latin letters for ru/ky content.
6. ky column wording has three variants.

Also, comparison answer labels follow the UI language, not the test language.

**Why they differ.** Each feature built its own drawing because no rule said "one card". The diagnostic copied the
inline check because that was the quickest path.

**Proposed fix (your preference, with two differences).**
- **One card:** `components/lms/question/QuestionView` with modes `answer | feedback | review | preview`, extracted
  from `ItemView`. Its parts are `QuestionStem`, `ComparisonColumns` (one implementation), `ChoiceList`,
  `VerdictBox` and `PassageView`. Every screen above uses it.
- **One player:** the server sends a `player` settings object with each attempt. The settings are timer, navigation,
  header `section | block`, flag, question map, review page, «Не знаю», feedback, end of attempt, and hotkeys.
  - The server sets the **ORT preset** (deadline, forward-only, no «Не знаю»), and a contract test pins it, so ORT
    rules (AGENTS.md rule 9) cannot drift.
  - Mode mapping:
    - ORT mock → `exam`.
    - Tests, module reviews and checks of more than 10 questions → `test`.
    - Practice → `practice`.
    - Diagnostic block → `diagnostic` (no timer, block header «Блок 2 из 5 · Математика 2», «Не знаю — дальше»,
      block-end sheet, continue to the next block).
  - `/start/run` becomes a thin starter, and `DiagnosticRunner` is deleted.
- **Inline:** only lesson checks of up to 10 questions. The inline flow keeps its per-answer verdict and rate limits;
  only the card is shared.
- **Where I differ:**
  1. «Не знаю — дальше» **only in the diagnostic** (D1). The real ORT has no such button. In a scored test, blank and
     wrong both score 0, so the button would only mean "clear my answer". In the diagnostic it matters, because a
     blank is read as "не знаю", not as an error.
  2. **No question map and no flag in the diagnostic**: one task on screen, as the diagnostic research recommends.
     «Назад» stays.
- **Order of work:** see build plan A. The first step must show **zero pixel difference** on the 52 ORT baselines.

## 3. Plan order, «Начните здесь», weak topics

**What we decided.**
- STUDENT_STEP1: the studio order is the teaching order, with plan stages.
- DIAGNOSTIC_ONBOARDING_DESIGN, approved 2026-12-07: A.6 says «weak modules first **inside each stage**», C.5 orders
  start_here modules by weak weight, and C.6 says «module order inside a stage = plan position».
- EXAM_SPACE Q3: «Далее» shows the Pro lesson with a Pro button.

None of your 11 questions on the diagnostic design asked about order, so the reorder was approved without being
discussed.

**What is live.**
- The production course has **no stages**, so "inside each stage" means across the whole course (`plans/build.py:143`,
  `exam_prep/path.py:83`).
- Every module with a weak topic gets «Начните здесь», with no limit: **7 modules, all Pro**.
- Module 00 is at position 8.
- For a free student the main «Далее» card is the first plan module, a locked Pro module (`exam_prep/space.py:426-482`).
  Free work appears only as a secondary line.

**Weak rule.**
- A single answer can **never** make a topic weak.
- The minimum is **2 answers, both wrong**. All 6 weak topics in production are «0 из 2» from the diagnostic.
- «Чтение: 1 ответ из 10» is a different counter. The part strip leaves out diagnostic answers on purpose and rates a
  part only from 10 answers.
- So one screen mixes three thresholds (2 / 5 / 10) and two sets of answers, with nothing to tell them apart.

**Why they differ.** The design assumed about seven stages, and the course was uploaded without stages. The Q3 answer
("show the Pro lesson") was given when the path was in course order. Combined with the reorder, it produces a wall of
locked modules.

**Proposed fix (your preference).**
- **A. Never reorder.**
  - Plan position = course position.
  - `path.py` adds marks only.
  - `known` modules fold in place, `optional` modules are muted in place.
- **B. One «Начните здесь»,** worked out when the page loads (so a Pro purchase or a finished module updates it
  without a rebuild): the earliest module in course order that is weak, not finished and openable by this student.
  Other weak modules get a quiet slate chip «Слабая тема» / «Алсыз тема» / «Weak topic».
- **C. «Далее»**, in this order:
  1. Resume an open attempt.
  2. The «Начните здесь» module.
  3. The first unfinished openable module in course order.
  
  Never a locked module first. Locked weak modules become one line: «Pro открывает N модулей со слабыми темами» (D4).
  This reverses EXAM_SPACE Q3; record it in PRODUCT_DECISIONS.
- **D. Evidence.**
  - Keep the minimum of 2. The diagnostic gives exactly 2 per topic, so with 3 the diagnostic alone could never mark
    anything.
  - Say «Слабая тема» only for the `weak` band.
  - Show the evidence below 5 answers: «Слабая тема: Факты (0 из 2 в диагностике)».
  - The part strip says it excludes the diagnostic, or (better, §6) the strip moves off Сегодня.
  - A unit test pins "never weak from fewer than 2 answers".

## 4. Tabs

**What we decided.**
- 2026-11-13 (S8): «Повторение» was a course tab.
- EXAM_SPACE Part E (2026-12-07): Q9 put Повторение at the end of Прогресс, and Q10 set the tabs to «Сегодня · Путь ·
  Тесты · Прогресс».
- You now reverse both. The lesson page already says «← Уроки» (`LessonView.tsx:247`).

**Proposed final set.**

| Tab | ru | ky | en | Route |
|---|---|---|---|---|
| today | Сегодня | Бүгүн | Today | `/courses/{exam}` |
| lessons | **Уроки** | Сабактар | Lessons | `/path` kept, label changed (`/lessons` stays an alias) |
| tests | Тесты | Тесттер | Tests | `/tests` |
| review | **Повторение** | Кайталоо | Review | `/saved` becomes the tab again (`/progress#review` redirects there) |
| progress | Прогресс | Прогресс | Progress | `/progress` |

**Fit at 360 px.**
- 328 px are usable.
- 5 text tabs at 15 px need 453 px, and 4 tabs with «Уроки» already overflow (334 ru, 354 ky).
- Below 640 px the strip becomes a **5-slot icon-over-label row** (sun, open book, list-checks, flag, bar chart), with
  12 px labels: **302 px ru, 303 ky, 259 en**. Horizontal scroll stays only as a fallback for 320 px phones and
  enlarged system text.
- From 640 px, text tabs (about 432 px).
- See `mock_today_375.png`. A bottom navigation bar is not possible: the app's own bottom bar already uses it.

Strings: «Путь» appears in 10 ru keys (plus ky «Жол», en «Path»). Rename them all.

## 5. Internal names

**What we decided.**
- The content studio guide §2: «never a file name or key» in student titles.
- Studio NAMING.md: students never see publisher names.

There was no data-model rule; the title field serves both staff and students.

**What is live.**
- «ОРТ: ort_coomo_101_ru_mf_n» is the **actual `assessments.title`** of test `5950e0b1`. It was carried over from the
  pre-Phase-5 exam set on 2026-10-23. The test was deleted on 04.11 but has attempts.
- The mistakes list reads the live title (`progress/service.py:209-210` → `MistakesList.tsx:61`). So do the saved list
  and the score trend.
- Snapshots carry no title, so renaming the row also fixes history.
- Other student-visible codes or junk:
  - two more deleted tests with attempts, «101_coomo» and «asa»;
  - the catalog course «цоомо» (a publisher name);
  - file titles `ort_coomo_101_ru_mf_n` and `ort_sebat_12-13_1_kg_mf_n` in a catalog course;
  - the video `l02_pace`;
  - diagnostic block titles «Диагностика · math_1 …». The student sees the part name, but this still needs checking.
- Bank titles, `source_id`, `source_ref` and template keys never reach a student response (checked against every
  student schema).
- No real «Пробный ОРТ №N» is published yet.

**Why they differ.** One field, `title`, is both the staff name and the student name, and the old importer used the
exam code as the title.

**Proposed fix (your preference).**
1. **`assessments.code`**:
   - text matching `^[a-z0-9][a-z0-9_.-]*$`, unique among live tests, searchable;
   - staff and admin only;
   - fixed once set (only a platform admin can change it).
   - **Backfill:** 367 tests come from exactly one bank that has a `source_id`, so `code = bank.source_id`. Old
     «ОРТ: <code>» titles give their code.
2. **`assessments.title` is the student display title.**
   - Required at publish in the course language and in every language of the test (422 `title_required`).
   - Publish refuses a title that equals the code or looks like a code (422 `title_looks_like_code`).
   - `assignments.title` stays in sync as today.
3. **Responses.**
   - Staff responses gain `code` (tests list, admin access rows with code search, statistics, import summary).
   - Student schemas never carry it.
4. **Studio and bundle.**
   - The bundle `source_id` becomes `code`.
   - A new manifest field `title: {ru, ky?}` sets the student title; an import that creates a test without one is
     refused.
   - `../rules/BUNDLE_FORMAT.md` and `../rules/CONTENT_STUDIO_GUIDE.md` are updated.
5. **Guard tests.**
   - A schema walk over every student route asserts that no field is named `code`, `source_id`, `source_ref` or
     `external_id`.
   - A canary test: a test with code `zz_canary_code_1` taken by a student; every student endpoint's bytes must
     not contain `zz_canary`.
   - The publish refusals above.
6. **Data clean-up** (needs a Neon backup, and your OK for anything that deletes):
   - retitle the 3 deleted tests that have attempts «Пробный ОРТ (архив)»;
   - rename «цоомо» and the code-named files;
   - rename `l02_pace`.

   The migration number will be the next free one; 0044 is the current head.

## 6. Helper texts

**What we decided.** Nothing general. Each slice added its own explanation. Your rule from now on (in `../rules/UI_CONTRACT.md`):
- If an element needs a sentence to explain it, redesign the element.
- Hide empty cards instead of explaining them.
- Help only where a number could mislead, behind a «?».

**What is live.** There are **109** grey explanatory or empty-state texts on 10 student screens. Marks:

| Mark | Count | Meaning |
|---|---|---|
| remove | 24 | the element already says it |
| hide | 24 | the card, tab or section disappears while empty |
| redesign | 30 | the element changes so the sentence is not needed (a chip, a badge, a button, a lock + Pro pill) |
| keep | 25 | data, a status, an irreversible rule (ORT forward-only, "the timer starts now"), search or filter feedback |
| «?» | 6 | forecast ×3, the plan estimate, the ORT scaled score and percentile |

Your three examples:
- «Доля верных ответов в проверках и тестах» → **remove**: the part rows leave Сегодня (§7), and the values carry their own labels.
- «Пробные тесты появятся здесь» → **hide** the mock card while there is no mock.
- «Точки — сколько ответов по теме…» → **redesign**: no dots; a topic with fewer than 5 answers gets a «мало данных» chip.

**Why they differ.** It was cheaper to add a sentence than to change the element, and no rule said otherwise.

**Proposed fix.** Apply Appendix B in session B (one i18n pass in en/ky/ru, dead keys removed, parity script green).

The full list with key, file:line, mark and reason is in **Appendix B**.

## 7. The exam space as a student

**What is live** (tabs: Сегодня · Путь · Тесты · Прогресс; `/plan` has no entry after onboarding).

| Tab | Blocks |
|---|---|
| Сегодня | «Далее» card (+ Pro lock + «Бесплатно сейчас»), diagnostic nudge, «Пробный тест» card, «Точность по частям» (forecast + 5 part rows with «Уроки X из Y»), «Покинуть курс» |
| Путь | Pro bar, subject chips, lesson course(s) → modules → lessons with plan marks |
| Тесты | Pro bar, «Тесты · N», filters, cards, «Тренировки» |
| Прогресс | «Оценка балла» + history, «Темы» (plan), «По частям» (same rows as Сегодня + actions), «Повторение» at the very end |

**Duplicated or confusing.**

| # | Issue | Cause |
|---|---|---|
| D1 | «Уроки 1 из 92» identical under Математика 1 and Математика 2 | Lessons are counted per module *subject*. The ORT profile maps `math` to both parts (`taxonomy/profiles/ort.py:22`, `exam_prep/space.py:583-587`). The 92 lessons are the 12 math modules. Путь shows one «Математика» chip, so the two screens disagree. |
| D2 | Part rows drawn on Сегодня and again on Прогресс | the same component in both |
| D3 | Forecast on Сегодня and on Прогресс | the same |
| D4 | The mock in three places | «Далее», the «Пробный тест» card and Тесты; an open mock has two buttons on one screen |
| D5 | Повторение is below the fold of Прогресс; Сегодня never mentions mistakes | Q9 |
| D6 | Two names for one measure: «Точность по частям» / «По частям» | i18n |
| D7 | Deleted mocks count in accuracy and mistakes but not in the forecast | §9 |
| D8 | The study plan has no entry point after onboarding | only a link inside Прогресс → Темы |

**Missing for the student:**
- The exam countdown. The date is collected in onboarding but never shown.
- The next mock. ORT (ru) has **no live mock** right now: all 4 were deleted, so the card says «Пробные тесты появятся здесь».
- A mistakes count with a way into Повторение.
- A link from the last mock's score to its result.
- A plan summary.

**Proposed** (mockups `docs/screens/consistency-audit-2026-12/mock_{today,lessons}_{375,1440}.png`):

| Tab | Blocks, in order |
|---|---|
| Сегодня | 1. «До ОРТ 54 дня · цель 180» (one line) · 2. **one** «Далее» card (+ one quiet Pro line) · 3. two tiles: «Пробный тест» (next, or last score → result) and «Ошибки: N» → Повторение · 4. one forecast line with «?» → Прогресс. No part rows, no lesson counts. |
| Уроки | course order, one «Начните здесь», quiet «Слабая тема» chips, one Pro bar where the locked part starts, checks as chips on their lesson row, the module review as the last row (opens the player); «Изменить план» link; lesson progress per module only |
| Тесты | «Пробные тесты» first (free/paid, last score), then tests by part, then «Тренировки» |
| Повторение | Ошибки · Отмеченные, filters by part (a tab again) |
| Прогресс | Оценка + goal + history · По частям (accuracy, topics, actions; **no lessons line**) |

## 8. Language

- **Two switchers** on public pages: the header select (`components/landing/PublicHeader.tsx:14-27`) and the footer
  buttons (`PublicFooter.tsx:53-64`). Keep the header one. Remove the footer column and the
  `landing.footer.languages.*` keys. The footer grid goes from 4 to 3 columns.
- **/ky/help in English.**
  - The server sends correct Kyrgyz HTML (checked with curl), so the page itself is fine.
  - The cause is `frontend/src/lib/i18n/context.tsx:163-168`. On load, `LanguageProvider` applies the language saved in
    `localStorage` from an earlier switch and ignores the URL.
  - So any browser that once chose English shows every `/ky/...` page in English. Links built from it then lead to
    `/en/...`.
  - This affects the whole site, not only help.
  - **Fix:** the URL language always wins and is written back to storage. The saved preference is used only at the
    language-less entry `/` (which today always redirects to `/ky`).

## 9. How mocks are stored, and what deleting one does

**In short.** A full mock is a **question bank** (the questions, each with frozen versions) plus a **test**
(«assessment») in the ORT course.
- The test takes those questions in ORT order (Математика 1, Математика 2, Аналогии, Чтение, Грамматика), with ORT
  timers and scoring, marked «полный ОРТ» and free or paid.
- Publishing freezes a **snapshot**. Every attempt points to that snapshot and keeps its own answers, so later edits
  never change old results.
- «Тесты» lists every published, not-deleted test of the course. «Сегодня» picks one full mock to suggest.
- Deleting a mock only **hides** it: the test and its bank are marked deleted and can be restored. Attempts, answers
  and scores stay.
- The forecast and score history skip deleted mocks. The **mistakes list and part accuracy do not**
  (`progress/service.py:73-88` has no `deleted_at` filter).
- That is the mistake you saw. It is one wrong Чтение answer from the mock «ОРТ: ort_coomo_101_ru_mf_n», deleted on
  04.11, made by your test account.
- It was answered at 23:06 Bishkek time on 01.11. Dates show in the browser's time zone, and your browser is later than
  UTC+6, so it showed as 02.11.

**Proposed rule (D2).**
- Mistakes and accuracy from deleted mocks are hidden: one filter in `visible_assessments_in`. Restoring the mock
  brings them back.
- The attempt's own result page stays reachable from the student's history, labelled «Удалённый тест».
- Student dates are shown in Asia/Bishkek time. Production right now has 3 deleted mocks with final attempts:
  9 attempts by 5 people.

## 10. Process: why this happened and what prevents it

| Cause | Example |
|---|---|
| 1. A design depends on data that someone else must deliver, and the platform falls back **silently** when the data is missing | 0 of 365 checks linked; the old behaviour shows, and no screen says why |
| 2. Checks ran on local data shaped by the agent, not on production data | the step 1 journey ran on a local copy with links applied by the agent's script |
| 3. Every slice checks only its own changed screens; nobody walks the whole student journey on production | the diagnostic runner, Сегодня and Путь each passed their own UX check |
| 4. A new design does not list the earlier decisions it touches | the plan reorder contradicted "studio order"; Q3 and Q9 were answered without seeing the combined result |
| 5. No shared rules for UI building blocks | 3 question screens, 7 comparison drawings, grey sentences added to explain unclear elements |
| 6. Docs grow by date; the handoff keeps old resume notes; decisions are spread over 160 files | the agent writing the diagnostic design could not easily see the step 1 decisions |

**Prevention.**
- **`docs/rules/UI_CONTRACT.md`** (written; referenced from AGENTS.md): one player, one question card, naming, tabs, the
  helper-text rule, no reordering, live data checks. Every design gets a "Contract check" section, and every slice
  report says which rules it touched.
- **A live check before "done"**, for any feature that depends on content. The report to the owner shows a production
  read-only count of the data the feature needs (for example «привязано проверок: 0 из 365») and the student journey
  walked on production with the test account at 375 and 1440.
- **Fallbacks are visible to staff:** an admin or teacher warning, never a silent old behaviour.
- **Each design lists the earlier decisions it changes**, as explicit owner questions.
- **The handoff holds current state only** (cut today; old resume notes moved to `docs/archive/HANDOFF_HISTORY_2026-10_to_12.md`).

## 11. Docs clean-up (proposal only; nothing moved)

### a) Inventory

There are 161 `.md` files under `docs/`, plus AGENTS.md, CLAUDE.md (a symlink), SECURITY.md, `loadtest/` and
`.claude/agents/`.

| Folder | Files | Status |
|---|---|---|
| `docs/` root | 25 | 10 current, 5 partly outdated, 1 superseded, 9 history |
| `docs/phases/` | 99 | 14 current, 82 history, 3 superseded |
| `docs/runbooks/` | 19 | 18 current, 1 history (drill report) |
| `docs/legal/` | 6 | 5 current (drafts for a lawyer), 1 history |
| `docs/research/` | 5 | all history (reference) |
| `docs/strategy/`, `docs/oneprep_design/` | 7 | private, git-excluded |
| Memory files | 16 | 13 current, 2 partly outdated (`codebase-map`, `lms-direction-decisions`), several duplicate AGENTS.md |

The full table (path, purpose, last change, status) is in **Appendix A** below.

Folder sizes:
- `docs/phases/` is about 212 MB, mostly screenshots.
- `.claude/worktrees/` holds 749 stale copies of docs from old agent worktrees. These should be cleaned up, but that
  is a worktree clean-up, not part of the move.

**Read by tests, CI or scripts (they stay put or get updated in the same commit):**

| Path | Read by |
|---|---|
| `docs/PERSONAL_DATA.md` | `backend/tests/lms/test_pd_registry.py:15` (generated file) |
| `docs/COSTS.md` | `backend/tests/lms/test_infra.py:817,835` |
| `docs/phases/ORT_BASELINE/` | `frontend/e2e/helpers.ts:254`, `ort-visual.spec.ts`, CI job «ORT browser e2e» |
| `docs/phases/*_screens/` | some e2e specs write screenshots there (lesson-video, lesson-course, scrolling-player, modules, phase8c, exam-constructor) |
| `docs/mascot/mascot_sheet.png` | `scripts/mascot_crop.py:15` |

Nothing reads `docs/legal/` at runtime: the app serves its own copies in `backend/app/lms/privacy/policies/`.

About 190 more mentions are in code comments, workflow messages and other docs. They get updated in the move commit,
but nothing breaks if one is missed.

### b) Proposed structure

```
docs/
  README.md            index: what is where, what a new agent reads first, the docs rule
  rules/               always true, few files:
                       ../rules/UI_CONTRACT.md, ../rules/PRODUCT_DECISIONS.md, ../rules/BUNDLE_FORMAT.md, ../rules/CONTENT_STUDIO_GUIDE.md,
                       ../rules/UX_GUIDELINES.md, ../rules/SECURITY_AUDIT.md (register), PERSONAL_DATA.md*, COSTS.md*
  state/               HANDOFF.md (current state only), ROADMAP.md, LAUNCH_CHECKLIST.md
  designs/             one file per feature, status line on top: proposed / approved / built / replaced by X
                       e.g. exam-space.md, diagnostic.md, student-lessons.md, question-card.md, subscription.md
  runbooks/            unchanged
  legal/               unchanged
  research/            DIAGNOSTIC_UX_RESEARCH, canvas-*, platform-concerns
  screens/             mockups and review screenshots by topic (ORT_BASELINE stays where CI reads it)
  archive/             history: phase reports, old designs, fix rounds, owner feedback briefs, handoff history,
                       each file name prefixed with its date: 2026-10-22_PHASE_0.md
```
`*` = read by a test: move it and update the test in the same commit, or leave it at its path.

**Why this structure:** a new agent reads `README.md` → `state/HANDOFF.md` → `rules/` (about 8 files, always true)
→ the one design it works on. Everything dated goes to `archive/`, so the folder no longer grows by date.

**Naming rule:**
- Rules and state files: UPPER_SNAKE without a date.
- Designs: kebab-case feature names, without a date. The date goes in the status line.
- Archive: `YYYY-MM-DD_<old name>`.

### c) Index and the docs rule

`docs/README.md` (to write at move time) has three parts:
1. Where everything is: one line per folder.
2. Read first: AGENTS.md → `state/HANDOFF.md` → `rules/UI_CONTRACT.md` → `rules/PRODUCT_DECISIONS.md` (latest
   sections) → the design you work on.
3. The rule below.

**Docs rule (proposed for AGENTS.md):**
1. The handoff holds current state and next steps only, at most about 80 lines. When a session ends, replace it; do
   not append. Old notes go to `archive/`.
2. Every owner decision goes to `rules/PRODUCT_DECISIONS.md` the moment it is made.
3. A design is one file per feature, with a status line on top. When it is built or replaced, update the status
   line. Do not start a second file for the same feature: add a dated section, or replace the file and archive the
   old one.
4. Results of a slice go into its design file under "Results", not into a new file.
5. Never delete a doc. Move it to `archive/` with `git mv`.

**Safety plan for the move** (after your OK, D5):
- `git mv` only.
- One commit with only the moves and the link fixes; no content edits in that commit.
- Before moving, run a repo-wide search for every moved path (code, scripts, `.github/`, `.claude/`, memory files,
  docs), and update each reference in the same commit.
- The 5 test, CI and script readers above either stay at their path or are updated in that commit.
- AGENTS.md, CLAUDE.md, `backend/` and `frontend/` files and the served policy files are not moved.
- After the move:
  - Full CI green.
  - A link checker over all `.md` files (a small script: every relative link and every `docs/...` path in code
    resolves).

---

## Build plan (at most 3 sessions; nothing starts before your OK)

**Before session A (studio, data only, needs your OK in the studio window):** link the checks and videos, move the
reviews to `tests`, delete m00 l04/l05, strip «NN.». This fixes point 1 on production without any code.

**Session A: one test-taking experience.**
1. Quick fixes first (small, one deploy):
   - the URL language wins (/ky/help);
   - remove the footer switcher;
   - hide mistakes from deleted mocks;
   - student dates in Bishkek time;
   - the admin warning for unlinked checks;
   - strip «NN.» (D3).
2. `QuestionView`: extract it from `ItemView` with 0 pixel difference on the ORT baselines. Then the inline check,
   the review card, practice feedback and the previews all use it. This fixes the 6 defects.
3. Player settings from the server, with an ORT contract test. The diagnostic moves into the player in `diagnostic`
   mode, and `DiagnosticRunner` is deleted.
4. Internal code + display title (§5): migration, backfill, every student response uses the title, and a guard test.

Gates: full suites, ORT parity, ORT baselines (re-approve only the review card), e2e, UX check at 375/1440/1920 ru.

**Session B: course page rework.**
1. Tabs: Сегодня · Уроки · Тесты · Повторение · Прогресс, with the icon row below 640 px; «Путь» renamed «Уроки».
2. Plan: never reorder, one «Начните здесь», quiet «Слабая тема», «Далее» never locked first, evidence wording.
   Record the reversal of Q3, Q9 and Q10.
3. Сегодня per the mockup (countdown, one «Далее», mock and mistakes tiles, a forecast line). Уроки per the mockup.
   Lesson counts per module only.
4. The helper-text clean-up per §6 (hide empty cards, «?» only on the forecast).

Gates as in A, plus a production journey with the test account (diagnostic → plan → Уроки → lesson → check → mock →
Повторение) at 375 and 1440.

**Session C:**
1. **Finik preparation behind a flag** with a fake provider:
   - payment intent, webhook handler, Pro grant and a sales view (#11) against a local fake;
   - flag off on production;
   - the real keys only after your contract.
2. **Landing redesign:**
   - rebuild `landing-3c` on the new screens, whose screenshots come from sessions A and B;
   - the mascot at most once;
   - D5 counter (migration 0045, which needs a Neon slot: your OK to delete one old backup).

**Docs move (point 11)** after your OK on D5: one separate commit, whenever convenient. It can run in parallel with A.

---

## Appendix A: docs inventory

Read-only inventory, 2026-12-08. Status: current / partly outdated / superseded by X / history only.

#### Counts
- docs/ Markdown: 161 (root 25, phases 99, runbooks 19, legal 6, strategy 6 git-excluded, research 5, oneprep_design 1 git-excluded).
- Whole table below (docs + SECURITY.md, loadtest, .handoff, AGENTS/CLAUDE, .claude/agents): 170 rows. Status: current 58, history only 101, partly outdated 7, superseded 4.
- No README.md at repo root. CLAUDE.md is a symlink to AGENTS.md.
- `.claude/worktrees/` holds 749 stale .md copies (AGENTS, docs, SECURITY, loadtest of old subagent worktrees); not listed, candidates for cleanup (memory rule: remove worktree after merge).
- Memory files: 16 (listed at the end).

### Non-md folders under docs/
| Folder | Size | Files | Note |
|---|---|---|---|
| docs/phases/*_screens + ORT_BASELINE | ~212 MB (whole phases/) | 2717 files in phases/ | screenshots of finished phases; ORT_BASELINE (3.8 MB, 52 files) is read by e2e/CI |
| docs/archive/2026-12-07_STUDENT_UX_REVIEW_2026-12_screens | 5.9 MB | 94 | review screenshots |
| docs/screens/mobile-review-2026-12 | 3.5 MB | 30 | review screenshots |
| docs/screens/example-canvas-quiz | 5.4 MB | 3 | Canvas quiz screenshots (2026-10-27) |
| docs/mascot | 4.8 MB | 2 | mascot_sheet.png, read by scripts/mascot_crop.py |
| docs/oneprep_design | 17 MB | 42 | OnePrep screenshots + research_web.md; git-excluded |
| docs/legal, research, runbooks, strategy | 80K / 136K / 156K / 204K | md only | |

### docs (root) (25 files)

| Path | Purpose | Last changed | Status |
|---|---|---|---|
| docs/rules/BUNDLE_FORMAT.md | ORT question bundles (.zip): format and import | 2026-12-07 | current (read by importer code comments; ORT import format) |
| docs/archive/2026-10-23_CAPACITY_REVIEW.md | Capacity review (interim, 2026-10-22) | 2026-10-23 | history only (Oct 22 interim; Vercel/Render; superseded by PHASE_11_LOADTEST, PLATFORM_STRATEGY) |
| docs/archive/2026-10-22_CAPACITY_REVIEW_BRIEF.md | Capacity review brief (task for the next agent) | 2026-10-22 | history only (task brief for CAPACITY_REVIEW) |
| docs/designs/content-protection.md | Content protection audit (2026-12-08) | 2026-12-08 | current |
| docs/rules/CONTENT_STUDIO_GUIDE.md | Guide for the ort-content-studio agent: titles, numbering and videos on BilimSpace | 2026-12-08 | current |
| docs/COSTS.md | Costs | 2026-12-05 | current (TESTED: test_infra.py reads it) |
| docs/archive/2026-10-24_DISCUSSION.md | Discussion: accounts, course structure, and the plan after Phase 5 | 2026-10-24 | history only (decisions moved to PRODUCT_DECISIONS) |
| docs/archive/2026-11-03_DISCUSSION_ACCOUNTS.md | Accounts, teachers and organizations: discussion | 2026-11-03 | history only (implemented in ../archive/2026-11-03_ACCOUNTS.md; cited in code comment) |
| docs/archive/2026-11-06_DISCUSSION_ADMIN_CENTER.md | Admin control center: review and suggestions | 2026-11-06 | history only (S1-S5 done; cited in backend docstrings) |
| docs/state/HANDOFF_NEXT_AGENT.md | Handoff for the next agent | 2026-12-08 | current (entry point) |
| docs/archive/2026-11-12_IMPLEMENTATION_PLAN.md | Implementation Plan (phase by phase) | 2026-11-12 | partly outdated (Phases 0-11 plan, Vercel mention; direction now ROADMAP_EXAM_PREP) |
| docs/state/LAUNCH_CHECKLIST.md | Launch checklist (for the owner) | 2026-12-05 | current |
| docs/rules/LMS_ARCHITECTURE.md | LMS Architecture (target design) | 2026-11-12 | partly outdated (target design of Oct; one Vercel mention in ops) |
| docs/archive/2026-10-22_LOAD_TEST_PRE_PHASE3.md | Pre-Phase-3 load test (free resources only), 2026-10-22 | 2026-10-22 | history only (Oct 22 measurement) |
| docs/rules/MOBILE_REVIEW_2026-12.md | Mobile review (2026-12-07) | 2026-12-07 | partly current (type-scale tokens §3 cited by frontend code); review itself history |
| docs/archive/2026-11-01_ORT_PLAYER_IDEAS.md | ORT player and results: UX audit (2026-10-24) | 2026-11-01 | history only (Oct 24 audit; player redesigned in Bluebook/Phase 11) |
| docs/PERSONAL_DATA.md | Personal data | 2026-12-08 | current (TESTED: generated, test_pd_registry.py compares it) |
| docs/archive/2026-12-03_PLATFORM_STRATEGY.md | Platform strategy study: from prototype to a professional product | 2026-12-03 | partly outdated (Vercel-era study; decisions in phases/PLATFORM_DECISIONS_2026-12) |
| docs/rules/PRODUCT_DECISIONS.md | Product decisions (owner answers, 2026-10-21) | 2026-12-08 | current (largest; 1148 lines, 23 Vercel mentions are historical) |
| docs/archive/2026-10-22_PROJECT_UNDERSTANDING.md | Project Understanding: ORT Platform → Canvas-style LMS | 2026-10-22 | superseded by LMS_ARCHITECTURE and HANDOFF_NEXT_AGENT (Oct 22) |
| docs/state/ROADMAP.md | Exam-prep roadmap (owner direction 2026-11-06) | 2026-11-07 | current (direction; S1-S5 results in ../archive/2026-11-06_EXAM_PREP.md) |
| docs/archive/2026-12-03_SECRET_SCAN_2026-12.md | Full-history secret scan, 2026-12-03 | 2026-12-03 | history only (one-off scan report) |
| docs/rules/SECURITY_AUDIT.md | Security audit (Phase 11 S4) | 2026-11-02 | current (findings register; cited by next.config.ts, CI) |
| docs/archive/2026-12-07_STUDENT_UX_REVIEW_2026-12.md | Student experience review (owner, 2026-12-06) | 2026-12-07 | history only (owner review; work tracked in phases/*) |
| docs/rules/UX_GUIDELINES.md | UX guidelines | 2026-10-26 | partly outdated (Oct 26; student palette now STUDENT_UI_DESIGN; cited by agents and tailwind) |

### docs/phases (99 files)

| Path | Purpose | Last changed | Status |
|---|---|---|---|
| docs/archive/2026-11-03_ACCOUNTS.md | Accounts and teacher sign-up (Step 2; owner accepted the defaults Q1–Q7 of… | 2026-11-03 | history only (deployed 2026-11-03) |
| docs/archive/2026-11-12_ADMIN_ORGS_DESIGN.md | Admin → Organizations: platform-admin control of every organization (design) | 2026-11-12 | history only |
| docs/archive/2026-12-06_ADMIN_REVIEW_2026-12.md | Admin pages review (owner item 10, 2026-12-05) | 2026-12-06 | history only |
| docs/archive/2026-12-04_AUTH_SOCIAL_DESIGN.md | Sign-up and login redesign, Google and Apple sign-in (owner round 2026-11-09, item… | 2026-12-04 | history only (built; runbook GOOGLE_SIGN_IN is current) |
| docs/archive/2026-11-02_BLUEBOOK_PLAYER.md | Exam player in Bluebook style (owner, 2026-11-01): design | 2026-11-02 | history only |
| docs/archive/2026-11-13_CATALOG_AND_TEACHERS_DESIGN.md | Catalog and teachers without a school (fix round 2026-11-12, step 3b) | 2026-11-13 | history only |
| docs/archive/2026-10-28_CHECKPOINT_8B.md | Owner checkpoint after 8b (2026-10-28) | 2026-10-28 | history only |
| docs/designs/course-generality.md | Course generality audit: what is ORT-only, what is general, and one model… | 2026-12-07 | current (G0-G2 taxonomy; cited by backend, scripts) |
| docs/archive/2026-11-12_COURSE_LESSONS_DESIGN.md | Course lessons: one course experience on top of modules (problem 5) | 2026-11-12 | history only |
| docs/archive/2026-11-12_DB_STORAGE_REVIEW.md | Database storage review (fix round 2026-11-12, step 2) | 2026-11-12 | history only |
| docs/designs/diagnostic.md | Diagnostic onboarding and the personal study plan (design v2, 2026-12-07) | 2026-12-08 | current (in progress) |
| docs/designs/e5-rollout.md | E5: rollout switches (exam space, diagnostic) | 2026-12-08 | current (rollout switches) |
| docs/archive/2026-11-06_EXAM_PREP.md | Exam-prep roadmap: results (ROADMAP.md) | 2026-11-06 | history only (S1-S5 results) |
| docs/designs/exam-space.md | Exam space: «один экзамен — одно пространство» (design, s | 2026-12-07 | current (E1-E5 rollout, flags off by default) |
| docs/archive/2026-10-25_EXAM_TEMPLATES_DESIGN.md | Exam template constructor: evaluation and design (architect, 2026-10-24) | 2026-10-25 | history only |
| docs/archive/2026-11-13_FIX_ROUND_2026-11-12.md | Fix round 2026-11-12 | 2026-11-13 | history only |
| docs/designs/frankfurt-loadtest-plan.md | Frankfurt load test: plan, safety and cost (prepared 2026-12-03, not run) | 2026-12-07 | current (plan, not run; owner decision) |
| docs/archive/2026-11-09_INFRA_PANEL_DESIGN.md | Infrastructure panel "Система → Сервисы" (design, 2026-11-09, Fable; own | 2026-11-09 | history only |
| docs/archive/2026-11-13_LANDING_DESIGN.md | Landing page: directions and recommendation (fix round 2026-11-12, step 3c) | 2026-11-13 | history only |
| docs/designs/lesson-course-requests.md | Lesson course structure and page design (content studio requests R1–R7, 2026-11-22) | 2026-11-22 | current |
| docs/designs/lesson-videos.md | Lesson videos hosted on the platform (content studio request R8, 2026-11-22) | 2026-12-08 | current |
| docs/phases/ORT_BASELINE/README.md | ORT screenshot baselines | 2026-12-07 | current (harness for ORT e2e and CI) |
| docs/designs/ort-mock-upload.md | ORT mock tests on production: what to upload (2026-12-07) | 2026-12-07 | current |
| docs/archive/2026-11-09_OWNER_FEEDBACK_2026-11-09.md | Owner feedback round 2026-11-09 | 2026-11-09 | history only |
| docs/archive/2026-11-12_PERFORMANCE_AUDIT.md | Performance audit: speed and flicker (owner round 2026-11-09, item 1) | 2026-11-12 | history only |
| docs/archive/2026-10-22_PHASE_0.md | Phase 0 — Foundations | 2026-10-22 | history only |
| docs/archive/2026-10-22_PHASE_1.md | Phase 1 — Courses, enrollment, authorization | 2026-10-22 | history only |
| docs/archive/2026-11-01_PHASE_10.md | Phase 10: report | 2026-11-01 | history only |
| docs/archive/2026-11-01_PHASE_10_DESIGN.md | Phase 10: design (practice, student tools, new question types, statistics, analytics) | 2026-11-01 | history only |
| docs/archive/2026-11-02_PHASE_11.md | Phase 11: report | 2026-11-02 | history only |
| docs/archive/2026-11-02_PHASE_11_DESIGN.md | Phase 11: design (parents, privacy, hardening, performance, operations, launch) | 2026-11-02 | history only |
| docs/archive/2026-11-02_PHASE_11_EXPLAIN.md | Phase 11: EXPLAIN review (S5) | 2026-11-02 | history only (cited by progress/service.py) |
| docs/archive/2026-12-03_PHASE_11_LOADTEST.md | Phase 11: mixed load test (S5) | 2026-12-03 | partly current (6,000 not proven) |
| docs/archive/2026-10-22_PHASE_1_DESIGN.md | Phase 1 design: courses, enrollment, authorization | 2026-10-22 | history only |
| docs/archive/2026-10-22_PHASE_2.md | Phase 2 — Files and content library | 2026-10-22 | history only |
| docs/archive/2026-10-22_PHASE_2_DESIGN.md | Phase 2 design: files and content library | 2026-10-22 | history only |
| docs/archive/2026-10-23_PHASE_3.md | Phase 3 — Assessments, attempt engine, grading, player | 2026-10-23 | history only |
| docs/archive/2026-10-22_PHASE_3_DESIGN.md | Phase 3 design: assessments and attempts | 2026-10-22 | history only |
| docs/archive/2026-10-23_PHASE_3_LOADTEST.md | Phase 3 merge-gate load test (local, free resources), 2026-10-23 | 2026-10-23 | history only (cited by admission.py) |
| docs/archive/2026-10-23_PHASE_4.md | Phase 4 — Grading schemes, submissions, gradebook | 2026-10-23 | history only |
| docs/archive/2026-10-23_PHASE_4_DESIGN.md | Phase 4 design: grading and results | 2026-10-23 | history only |
| docs/archive/2026-10-23_PHASE_5.md | Phase 5 — ORT cutover | 2026-10-23 | history only |
| docs/archive/2026-10-23_PHASE_5_DESIGN.md | Phase 5 design: ORT cutover (delete the old system, ORT becomes course… | 2026-10-23 | history only |
| docs/archive/2026-10-23_PHASE_5_SLICE_RULES.md | Phase 5 slice rules (for implementer agents) | 2026-10-23 | history only |
| docs/archive/2026-10-25_PHASE_6A.md | Phase 6a: organizations foundation, course templates (ORT first), invitations | 2026-10-25 | history only |
| docs/archive/2026-10-25_PHASE_6A_SLICE_RULES.md | Phase 6a slice rules (for implementer agents) | 2026-10-25 | history only |
| docs/archive/2026-10-26_PHASE_6B.md | Phase 6b: design system, app header with areas, student home, ORT player… | 2026-10-26 | history only |
| docs/archive/2026-10-25_PHASE_6B_SLICE_RULES.md | Phase 6b slice rules (for implementer agents) | 2026-10-25 | history only |
| docs/archive/2026-10-25_PHASE_6_DESIGN.md | Phase 6 design: organizations, course templates (ORT first), invitations, design system, | 2026-10-25 | history only (still cited 18x: design-system tokens) |
| docs/archive/2026-10-25_PHASE_6_screens/6a/INDEX.md | Phase 6a UX-gate screenshots (branch phase-6a, 2026-10-25) | 2026-10-25 | history only |
| docs/archive/2026-10-25_PHASE_6_screens/6a/WALKTHROUGH.md | Phase 6a: ORT walkthrough and browser check (2026-10-25) | 2026-10-25 | history only |
| docs/archive/2026-10-25_PHASE_6_screens/6b/INDEX.md | Phase 6b UX-gate screenshots | 2026-10-25 | history only |
| docs/archive/2026-10-25_PHASE_6_screens/audit/INDEX.md | UX audit screenshots: current app (branch lms, 2026-10-24) | 2026-10-24 | history only |
| docs/archive/2026-10-25_PHASE_6_screens/audit/REVIEW_admin.md | UX audit: platform admin area (current app, branch lms, 2026-10-24) | 2026-10-24 | history only |
| docs/archive/2026-10-25_PHASE_6_screens/audit/REVIEW_student.md | UX audit: public + student (current app, branch lms, screenshots 2026-10-24) | 2026-10-24 | history only |
| docs/archive/2026-10-25_PHASE_6_screens/audit/REVIEW_teacher.md | UX audit: teaching area (current app, branch lms, 2026-10-24) | 2026-10-24 | history only |
| docs/archive/2026-10-26_PHASE_7A.md | Phase 7a: assignments and the general gradebook | 2026-10-26 | history only |
| docs/archive/2026-10-26_PHASE_7A_DESIGN.md | Phase 7a design: assignments and the general gradebook | 2026-10-26 | history only |
| docs/archive/2026-10-26_PHASE_7B.md | Phase 7b: exam templates I (data model, versions, general import format) | 2026-10-26 | history only |
| docs/archive/2026-10-26_PHASE_7B_DESIGN.md | Phase 7b design: exam templates I (data model, versions, create/save, general import… | 2026-10-26 | history only |
| docs/archive/2026-10-28_PHASE_7C.md | Phase 7c: quiz editor (write questions inside the quiz) | 2026-10-28 | history only |
| docs/archive/2026-10-28_PHASE_7C_DESIGN.md | Phase 7c design: quiz editor (questions written inside the quiz, quiz banks,… | 2026-10-28 | history only |
| docs/archive/2026-10-28_PHASE_7C_PROPOSAL.md | Phase 7c proposal: quiz editor (write questions inside the quiz) | 2026-10-28 | superseded by 2026-10-28_PHASE_7C_DESIGN.md |
| docs/archive/2026-10-28_PHASE_7C_screens/INDEX.md | Phase 7c UX gate screenshots | 2026-10-28 | history only |
| docs/archive/2026-10-26_PHASE_7_screens/7a/INDEX.md | Phase 7a screenshots (S6 UX gate) | 2026-10-26 | history only |
| docs/archive/2026-10-26_PHASE_7_screens/7a/WALKTHROUGH.md | Phase 7a walkthrough (S6 integration) | 2026-10-26 | history only |
| docs/archive/2026-10-26_PHASE_7_screens/7b/INDEX.md | Phase 7b screenshots (S5 UX gate, re-shot after the S7 UX fixes) | 2026-10-26 | history only |
| docs/archive/2026-10-26_PHASE_7_screens/7b/WALKTHROUGH.md | Phase 7b walkthrough (S5 integration, re-run after the S7 UX fixes) | 2026-10-26 | history only |
| docs/archive/2026-10-28_PHASE_8A.md | Phase 8a: course structure (modules, pages, course files, announcements, gating) | 2026-10-28 | history only |
| docs/archive/2026-10-28_PHASE_8A_DESIGN.md | Phase 8a design: course structure (modules, pages, course files, announcements, gating) | 2026-10-28 | history only |
| docs/phases/PHASE_8A_screens/INDEX.md | Phase 8a UX-gate screenshots | 2026-10-28 | history only |
| docs/phases/PHASE_8A_screens/ort-review/README.md | Phase 8a ORT review | 2026-10-28 | history only |
| docs/archive/2026-10-28_PHASE_8B.md | Phase 8b: exam templates II (visual constructor, sample questions with preview, scrollin | 2026-10-28 | history only |
| docs/archive/2026-10-28_PHASE_8B_DESIGN.md | Phase 8b design: exam templates II (visual constructor, display modes, live preview) | 2026-10-28 | history only |
| docs/phases/PHASE_8B_screens/INDEX.md | Phase 8b screens | 2026-10-28 | history only |
| docs/archive/2026-10-31_PHASE_8C.md | Phase 8c: teacher navigation redesign | 2026-10-31 | history only |
| docs/archive/2026-10-31_PHASE_8C_DESIGN.md | Phase 8c design: teacher navigation redesign (course sidebar, course page, one page… | 2026-10-31 | history only |
| docs/archive/2026-10-31_PHASE_8C_NAVIGATION_PROPOSAL.md | Phase 8c: teacher navigation redesign (final decisions), then Phase 9 | 2026-10-31 | superseded by 2026-10-31_PHASE_8C_DESIGN.md |
| docs/phases/PHASE_8C_screens/INDEX.md | Phase 8c UX-gate screenshots (PHASE_8C_DESIGN section 15) | 2026-10-31 | history only |
| docs/phases/PHASE_8C_screens/ort-before-after/README.md | ORT before / after (Phase 8c, PHASE_8C_DESIGN section 11) | 2026-10-31 | history only |
| docs/archive/2026-10-31_PHASE_9.md | Phase 9: organizations completion, enrollment forms, invitations | 2026-10-31 | history only |
| docs/archive/2026-10-31_PHASE_9_DESIGN.md | Phase 9 design: organizations completion, enrollment forms, invitations | 2026-10-31 | history only |
| docs/archive/2026-10-31_PHASE_9_screens/INDEX.md | Phase 9 UX-gate screens | 2026-10-31 | history only |
| docs/designs/platform-decisions-2026-12.md | Platform decisions 2026-12-03: progress | 2026-12-05 | current (platform decisions progress) |
| docs/archive/2026-11-06_S3_ACCESS_DESIGN.md | S3: free and paid exams (design, 2026-11-06) | 2026-11-06 | superseded by subscription.md (code-first access) |
| docs/archive/2026-11-08_STAFF_FEEDBACK_2026-11-08.md | Owner feedback round, 2026-11-08 (verbatim brief) | 2026-11-08 | history only |
| docs/archive/2026-11-08_STAFF_UX_AUDIT.md | Staff UX audit: teacher and admin areas (owner item 5, 2026-11-08) | 2026-11-08 | history only |
| docs/designs/student-ia.md | One student interface: hub + course spaces (fix round 2026-11-12, step 3a) | 2026-11-13 | current (named in AGENTS.md; hub part refined by EXAM_SPACE_DESIGN) |
| docs/designs/student-lessons.md | Student step 1: plan by stages, one lesson = one unit, inline… | 2026-12-06 | current (built; cited by code) |
| docs/archive/2026-11-13_STUDENT_UI_DESIGN.md | Student area redesign: design and slice plan | 2026-11-13 | partly superseded by student-ia.md (v3) and exam-space.md |
| docs/archive/2026-11-07_STUDENT_UI_FEEDBACK_2026-11-07.md | Owner feedback on the student redesign, 2026-11-07 (verbatim brief) | 2026-11-07 | history only |
| docs/archive/2026-11-07_STUDENT_UI_FIX_PLAN.md | Student UI fix plan: the owner's 7 problems (2026-11-07) | 2026-11-07 | history only (SF-1 done) |
| docs/archive/2026-11-07_STUDENT_UI_REVIEW.md | Student area: coherence review (U9 input) | 2026-11-07 | history only |
| docs/designs/subscription.md | Subscription (Free vs Pro) instead of code-first access (design, 2026-11-07, Fable) | 2026-11-12 | current (Pro; overrides S3_ACCESS_DESIGN) |
| docs/archive/2026-11-13_TEACHER_TO_STUDENT_MAP.md | Teacher course → student view: map, structure design, e2e, slices (owner item… | 2026-11-13 | history only |
| docs/archive/2026-12-05_USAGE_MONITORING_DESIGN.md | Usage and cost monitoring in Admin → Services (design, 2026-12-05, Fable; owner… | 2026-12-05 | history only |
| docs/archive/2026-11-01_UX_REWORK.md | UX rework: report | 2026-11-01 | history only |
| docs/archive/2026-11-03_UX_REWORK_2.md | UX rework, part 2 (owner feedback 2026-11-03, items 7–12) | 2026-11-03 | history only |
| docs/archive/2026-11-03_UX_REWORK_DESIGN.md | UX rework: design (owner decisions UR-1…8, docs/rules/PRODUCT_DECISIONS.md) | 2026-11-03 | history only |

### docs/runbooks (19 files)

| Path | Purpose | Last changed | Status |
|---|---|---|---|
| docs/runbooks/BACKUP.md | Off-vendor backup (weekly, encrypted, Backblaze B2) | 2026-12-04 | current |
| docs/runbooks/CLOUDFLARE_WORKERS.md | Frontend on Cloudflare Workers (OpenNext): build, preview, deploy, rollback | 2026-12-05 | current (22 Vercel mentions are migration history) |
| docs/runbooks/CUSTOM_DOMAIN.md | Custom domain: bilimspace.org | 2026-12-05 | current (Vercel rollback notes historical) |
| docs/runbooks/DEPLOY.md | Deploy | 2026-12-05 | current |
| docs/runbooks/DOCKER.md | Docker image of the backend (portability insurance) | 2026-12-03 | current |
| docs/runbooks/EMAIL_DOMAIN.md | Email from our own domain (Brevo + Cloudflare Email Routing) | 2026-12-05 | current |
| docs/runbooks/EXAM_DAY.md | Exam day | 2026-12-05 | current |
| docs/runbooks/GITHUB_SECURITY.md | GitHub security switches (owner only, one time, $0) | 2026-12-05 | current |
| docs/runbooks/GOOGLE_SIGN_IN.md | Google sign-in: keys, rotation, what to check | 2026-12-05 | current |
| docs/runbooks/INCIDENT.md | Incident | 2026-12-05 | current |
| docs/runbooks/IP_CHAIN.md | Runbook: verify the client IP chain, then enforce IP rate limits | 2026-12-05 | current |
| docs/runbooks/MAINTENANCE.md | Daily database maintenance | 2026-11-12 | current |
| docs/runbooks/PLAN_UPGRADES.md | Plan upgrades (the owner runs these) | 2026-12-05 | current |
| docs/runbooks/RESTORE.md | Restore the database (Neon) | 2026-11-02 | current |
| docs/runbooks/RESTORE_DRILL.md | Restore drill report | 2026-12-04 | history only (drill report) |
| docs/runbooks/ROLLBACK.md | Rollback | 2026-12-05 | current |
| docs/runbooks/SENTRY.md | Sentry (backend error tracking) | 2026-12-04 | current |
| docs/runbooks/SERVICE_WORKER.md | Service worker: switch it off (S5, 2026-11-06) | 2026-11-06 | current |
| docs/runbooks/USAGE_ALERTS.md | Usage alerts by email | 2026-12-05 | current |

### docs/legal (6 files)

| Path | Purpose | Last changed | Status |
|---|---|---|---|
| docs/legal/CONSENT.md | Согласие на обработку персональных данных (прое | 2026-12-08 | current (draft for lawyer) |
| docs/legal/PRIVACY_POLICY.md | Политика конфиденциальности BilimSpace (проект, верс | 2026-12-08 | current (draft for lawyer) |
| docs/legal/PUBLIC_OFFER.md | Публичная оферта на предоставление доступа Pro (п | 2026-12-08 | current (draft for lawyer) |
| docs/legal/README.md | Юридические проекты BilimSpace (для юриста) | 2026-12-08 | current (lawyer brief) |
| docs/legal/REVIEW_2026-12.md | Legal review of the drafts, 2026-12-08 (agent, not a lawyer) | 2026-12-08 | history only (agent review of drafts; cited by a test docstring) |
| docs/legal/USER_AGREEMENT.md | Пользовательское соглашение BilimSpace (проект, верс | 2026-12-08 | current (draft for lawyer) |

### docs/research (5 files)

| Path | Purpose | Last changed | Status |
|---|---|---|---|
| docs/research/DIAGNOSTIC_UX_RESEARCH.md | Diagnostic onboarding: UI/UX research (2026-12-08) | 2026-12-08 | history only (input to built design; cited by code) |
| docs/research/canvas-assessments.md | Canvas assessments: what the real code does, and what we should build | 2026-10-22 | history only (Oct 22 Canvas research; reference) |
| docs/research/canvas-core-domain.md | Canvas core domain: courses, enrollments, roles, soft delete, copy | 2026-10-22 | history only (Oct 22 Canvas research; reference) |
| docs/research/canvas-modules-grading.md | Canvas modules, sequencing and grading: what the real code does, and what… | 2026-10-22 | history only (Oct 22 Canvas research; reference) |
| docs/research/platform-concerns.md | Platform concerns: how Canvas and other LMSs handle them, and what we… | 2026-10-22 | history only (Oct 22 Canvas research; reference) |

### docs/strategy (6 files)

| Path | Purpose | Last changed | Status |
|---|---|---|---|
| docs/strategy/reports/Kyrgyzstan edtech strategy.md | Sell ORT mock exams through teachers first | untracked/git-excluded | current (private research, git-excluded) |
| docs/strategy/research_notes/Kyrgyzstan edtech strategy/ai_and_mobile.md | AI features and mobile strategy research | untracked/git-excluded | current (private research, git-excluded) |
| docs/strategy/research_notes/Kyrgyzstan edtech strategy/business_models.md | Business models and go-to-market research | untracked/git-excluded | current (private research, git-excluded) |
| docs/strategy/research_notes/Kyrgyzstan edtech strategy/competitors.md | Competitors of ORT prep platforms in Kyrgyzstan | untracked/git-excluded | current (private research, git-excluded) |
| docs/strategy/research_notes/Kyrgyzstan edtech strategy/exam_prep_ux.md | Exam-prep student and teacher needs research | untracked/git-excluded | current (private research, git-excluded) |
| docs/strategy/research_notes/Kyrgyzstan edtech strategy/market_kyrgyzstan.md | Kyrgyzstan education and ORT market | untracked/git-excluded | current (private research, git-excluded) |

### docs/oneprep_design (1 files)

| Path | Purpose | Last changed | Status |
|---|---|---|---|
| docs/oneprep_design/research_web.md | OnePrep web research | untracked/git-excluded | history only (git-excluded; competitor research) |

### repo root / other (6 files)

| Path | Purpose | Last changed | Status |
|---|---|---|---|
| .handoff/TASK_student_mode.md | Task for Antigravity: finish admin student mode | untracked/git-excluded | history only (untracked task brief for another agent) |
| SECURITY.md | Security policy | 2026-12-05 | current |
| loadtest/HANDOFF.md | Load test handoff | 2026-10-22 | history only (Oct 22) |
| loadtest/frankfurt/TEARDOWN.md | Frankfurt load test: teardown checklist | 2026-12-03 | current (needed if the Frankfurt test is run) |
| AGENTS.md | Agent guide: stack, rules, verification, roadmap | 2026-12-07 | current |
| CLAUDE.md | Symlink to AGENTS.md | - | current (symlink) |

### .claude/agents (3 files)

| Path | Purpose | Last changed | Status |
|---|---|---|---|
| .claude/agents/architect.md | Hard-part design agent brief | - | current |
| .claude/agents/implementer.md | Slice implementer agent brief | - | current |
| .claude/agents/ux-reviewer.md | UX reviewer agent (retired by owner rule 2026-11-01) | - | history only (agent unused per ux-gate rule; still defined) |

### Agent memory (/Users/baktynurazhybaev/.claude/projects/-Users-baktynurazhybaev-ort-platform/memory/), mtime
| File | Purpose | Last changed | Status |
|---|---|---|---|
| MEMORY.md | Index of memory files | 2026-12-05 | current |
| task-progress.md | Current task state, read first on "continue" | 2026-12-08 | current |
| production-stack.md | Cloudflare Workers + Render + Neon facts | 2026-12-05 | current |
| content-studio.md | ort-content-studio separate agent project | 2026-11-22 | current |
| ort-exam-rules-fixed.md | Only ORT exam rules fixed | 2026-11-12 | current |
| teacher-student-separate.md | Teacher/student separate accounts | 2026-11-12 | current |
| worktree-cleanup.md | Remove subagent worktree after merge | 2026-11-08 | current |
| design-taste.md | Student UI design preferences | 2026-11-07 | current |
| model-setup.md | Orchestrator/implementer model split | 2026-11-01 | current |
| ux-gate.md | Orchestrator checks screens, no ux-reviewer | 2026-11-01 | current |
| codebase-map.md | Where things live (post Phase 5) | 2026-10-23 | partly outdated (duplicates AGENTS.md section 3) |
| dev-db-shared-with-tests.md | Run pytest with scratch DB | 2026-10-23 | current (duplicates AGENTS.md section 5) |
| agent-autonomy.md | Push/merge/deploy without asking | 2026-10-22 | current (duplicates AGENTS.md rule 7) |
| lms-direction-decisions.md | Early LMS direction answers | 2026-10-22 | partly outdated (exam-prep direction since 2026-11-06) |
| reference-handoff.md | Pointer to HANDOFF_NEXT_AGENT.md | 2026-10-22 | current |
| math-section-rule.md | math_1 comparison, math_2 multiple choice | 2026-10-12 | current (in AGENTS.md section 4) |

### Runtime / CI / test references to docs/ (grep of the whole repo, worktrees excluded)

#### (a) Read at runtime, in CI or in tests (moving these breaks something)
- backend/tests/lms/test_pd_registry.py:15 reads docs/PERSONAL_DATA.md (generated file; regenerate via `python -m app.lms.privacy.registry --markdown > ../docs/PERSONAL_DATA.md`).
- backend/tests/lms/test_infra.py:817, 835 read docs/COSTS.md (asserts "**Current total: $5/month**" and table rows). Backend app/lms/infra/costs.py names it as SOURCE string only (not read).
- frontend/e2e/helpers.ts:254 and ort-visual.spec.ts read/write PNG baselines in docs/phases/ORT_BASELINE/ (CI job "ORT browser e2e", .github/workflows/ci.yml:198-209). Other e2e specs (lesson-video, lesson-course, scrolling-player, modules, phase8c, exam-constructor) write or compare screenshots in docs/phases/*_screens/.
- scripts/mascot_crop.py:15 reads docs/mascot/mascot_sheet.png.
- NOT found: no backend serving of docs/legal/*, no test reading ../rules/BUNDLE_FORMAT.md (importer uses the constant BUNDLE_FORMAT), no admin-panel GitHub links to docs/ (CostCard.tsx mentions COSTS.md in a comment only; the UI shows the price date, no path). test_diagnostic_d1.py only walks the repo for forbidden diag data files.

#### (b) Links in code comments / docstrings / workflow messages (about 190 hits, moving docs only makes them stale)
- backend/app: ~80 files (mostly docs/phases/*_DESIGN.md, ROADMAP.md, ../archive/2026-11-06_DISCUSSION_ADMIN_CENTER.md, ../designs/content-protection.md, runbooks/IP_CHAIN.md, EMAIL_DOMAIN.md).
- frontend/src and frontend/e2e: ~100 files (STUDENT_IA_DESIGN, STUDENT_UI_DESIGN, EXAM_SPACE_DESIGN, SUBSCRIPTION_DESIGN, ORT_BASELINE/README, runbooks/CLOUDFLARE_WORKERS, MOBILE_REVIEW_2026-12).
- .github/workflows: ci.yml, backup.yml, maintenance.yml, usage-alerts.yml, codeql.yml, dependency-review.yml, uptime.yml; .github/dependabot.yml (runbooks/*, SECURITY_AUDIT, ORT_BASELINE; also user-visible ::notice text pointing to runbooks/BACKUP.md, USAGE_ALERTS.md, MAINTENANCE.md).
- scripts/ (restore_drill.py, check_ort_constants.py, rebuild_plans.py, backfill_topic_ids.py, e2e_backend.sh, e2e_oauth_stub.py), render.yaml (DOCKER.md), backend/.env.example (GOOGLE_SIGN_IN.md, 2026-12-04_AUTH_SOCIAL_DESIGN.md), frontend/{wrangler.jsonc,open-next.config.ts,.env.example,.gitignore,next.config.ts,tailwind.config.ts}.
- .claude/agents/architect.md and ux-reviewer.md reference docs/research/* and docs/rules/UX_GUIDELINES.md; AGENTS.md links HANDOFF_NEXT_AGENT, ROADMAP_EXAM_PREP, IMPLEMENTATION_PLAN, LMS_ARCHITECTURE, PRODUCT_DECISIONS, PHASE_N, BUNDLE_FORMAT, runbooks, STUDENT_IA_DESIGN.
- No Makefile or package.json references.

#### (c) Doc-to-doc link counts (mentions by file name across docs/ and AGENTS.md, top)
PRODUCT_DECISIONS 128, IMPLEMENTATION_PLAN 31, HANDOFF_NEXT_AGENT 31, COSTS 27, UX_GUIDELINES 24, STUDENT_IA_DESIGN 22, LMS_ARCHITECTURE 22, PHASE_6_DESIGN 18, ROADMAP_EXAM_PREP 13, ORT_PLAYER_IDEAS 13, PLATFORM_STRATEGY 12, BUNDLE_FORMAT 11, CONTENT_STUDIO_GUIDE 10, runbooks/IP_CHAIN 9, EXAM_TEMPLATES_DESIGN 9, PHASE_7C_DESIGN 8, LAUNCH_CHECKLIST 8.
External consumer: ~/ort-content-studio is told to follow ../rules/CONTENT_STUDIO_GUIDE.md and ../rules/BUNDLE_FORMAT.md (per memory content-studio.md; not verified in this repo).

## Appendix B: grey helper texts in the student area (109 rows)


Scope: the student-facing components that are mounted (exam space Сегодня/Путь/Тесты/Прогресс/Повторение, plan and diagnostic, lessons, hub and catalog, analytics for non-exam courses, lobby/player/result, Pro). "Muted" here means `text-slate-500/600`, `text-meta`, `EmptyState description`, `AnalyticsCard subtitle/hint` and `STUDENT_SUBTITLE` (`student/StudentPageHeader.tsx:23`). Staff-only texts are excluded (practice.staffHint, exam.path.listingNote, ProgressDrawer, CourseHomeSection). So are status and error lines (save retry, voided, not found).

Marks: **keep**, **remove**, **redesign** (the element changes so the sentence is not needed), **hide** (the card or tab is hidden while empty), **?** (keep, but behind a "?" disclosure because a number could mislead).

### Сегодня (`components/lms/exam/ExamToday.tsx`)
| ru text | key | line | mark | reason |
|---|---|---|---|---|
| Доля верных ответов в проверках и тестах. | exam.strip.subtitle | 237 | remove | the title «Точность по частям» plus "72 % верно" on each meter explain it |
| точность · {count} ответов | exam.strip.accuracyLine | 202 | redesign | show "{pct} % · {count} ответов" next to the meter, no word "точность" |
| Мало данных: {n} ответов из {min} | exam.strip.fewData | 203 | redesign | grey "мало данных" chip and no % (the % would mislead) |
| Ещё нет ответов | exam.strip.noAnswers | 210 | redesign | an empty meter plus "—" |
| Уроки {done} из {total} | exam.strip.lessonsLine | 222 | keep | data |
| Подробнее во вкладке «Прогресс» | exam.strip.moreIn | 240 | redesign | the card header becomes a link "Прогресс →" |
| Полный тест как на экзамене: все части по порядку, таймер на каждую. | exam.mock.body | 169 | remove | meta "5 частей · N заданий · 3 ч" says it |
| Пробные тесты появятся здесь | exam.mock.empty | 149 | hide | hide the mock card when there is no mock |
| Сейчас пройти нельзя. | exam.mock.unavailable | 160 | redesign | a disabled button with the reason as a badge (or hide) |
| Уроки и тесты появятся здесь, когда будут готовы. | exam.next.openPathLine | 123 | hide | hide the «Далее» card when there is no step |
| Пройдите пробный тест полностью, чтобы увидеть оценку. | exam.forecast.none | ExamForecast.tsx:39 | hide | Today: no forecast line until one exists |

### Прогресс (`exam/ExamProgress.tsx`, `exam/ExamForecast.tsx`, `plan/PlanTopics.tsx`)
| ru text | key | line | mark | reason |
|---|---|---|---|---|
| Точность — доля верных ответов в проверках и тестах; уроки — отдельной строкой. | exam.progress.partsHint | ExamProgress:186 | remove | same as the strip; label values instead |
| мало ответов: {n} | exam.progress.topicFew | ExamProgress:112 | keep | short data chip (protects against a misleading %) |
| Выберите балл, к которому стремитесь. | examPrep.goal.noTarget | ExamProgress:57 | redesign | only the button «Поставить цель» |
| Оценка по пробным тестам BilimSpace: примерно {low}–{high} баллов. | exam.forecast.label | ExamForecast:41 | redesign | big "{low}–{high}" plus a "?" |
| Это не прогноз официального результата {exam}. | exam.forecast.disclaimer | ExamForecast:42/51 | ? | the forecast can mislead, so this goes behind "?" |
| Пробных тестов в оценке: {n}, последний — {date}. | exam.forecast.basedOn | ExamForecast:52 | ? | behind "?" |
| Как считается оценка / Мы берём до {mocks}… | exam.forecast.howTitle / help | ExamForecast:66/70 | ? | already a disclosure; becomes the "?" icon |
| Оценка устарела: пройдите новый пробный тест. | exam.forecast.stale | ExamForecast:39 | keep | short "устарела" badge plus a CTA (the number would mislead) |
| Пройдите пробный тест полностью, чтобы увидеть оценку. | exam.forecast.none | ExamForecast:39 | redesign | the Progress card shows the CTA «Пройти пробный тест» |
| Точки — сколько ответов по теме у нас есть (до 5). Слово — как пока получается. | plan.topics.hint | PlanTopics:59 | redesign | drop the dots; topics with < 5 answers get a "мало данных" chip |

### Повторение (`progress/SavedPage.tsx`, `progress/MistakesList.tsx`)
| ru text | key | line | mark | reason |
|---|---|---|---|---|
| Отмечайте вопросы флажком во время теста — они появятся здесь… | student.saved.emptyHint | SavedPage:64 | hide | hide the empty «Отмеченные» tab and open «Ошибки»; teach the flag via its tooltip in the player |
| Вопросы из тестов, результаты которых ещё закрыты, появятся позже. | student.saved.hiddenOnPage | SavedPage:102 | redesign | auto-load the next page instead of explaining an empty one |
| Показаны вопросы части: | exam.review.filteredBy | SavedPage:160 | redesign | a removable filter chip «Математика ×» |
| Открытых ошибок нет. Неверные ответы из тестов появятся здесь — их можно будет повторить. | progress.mistakes.emptyOpen | MistakesList:50 | redesign | keep only «Ошибок нет» (celebration) |
| Сюда попадают вопросы, на которые вы ответили верно после ошибки. | progress.analytics.mistakes.emptyFixedHint | MistakesList:51 | hide | hide «Исправленные» while empty |
| «ОРТ: ort_coomo_…» (test title line) | (data) | MistakesList:61 | redesign | point (5): display title only |

### Путь (`exam/ExamPath.tsx`, `modules/plan/*`)
| ru text | key | line | mark | reason |
|---|---|---|---|---|
| Уроки появятся здесь / Когда к экзамену добавят курс с уроками… | exam.path.emptyTitle / emptyBody | ExamPath:169 | hide | hide the «Путь» tab when there is no lesson course |
| Вы отметили этот модуль как «знаю»… | plan.path.why.knownByYou | ExamPath:254 | keep | on-demand "why" sheet |
| Темы: {topics} (reason line) | plan.path.why.topics | ModuleRow:91 | keep | data |
| Здесь пока ничего нет. | modules.noItemsStudent | ModuleRow:95 | hide | hide the empty module |
| Отличная работа! К любому уроку можно вернуться. | modules.syllabus.doneBody | modules/plan/NextCard:86 | redesign | keep «Отличная работа!», drop the second sentence |
| Уроки появятся здесь, когда их опубликуют. | modules.overview.emptyBody | plan/NextCard:94 | hide | |
| Остальные уроки открываются с доступом Pro. / Следующие уроки откроются позже. | modules.overview.proLeft / later | plan/NextCard:81/83 | redesign | lock icons plus a Pro pill |

### Тесты (`examPrep/TestsPage.tsx`, `practice/PracticeList.tsx`)
| ru text | key | line | mark | reason |
|---|---|---|---|---|
| Результат появится после публикации. | examPrep.library.pending | TestsPage:89 | redesign | a "Результат позже" badge |
| Результата пока нет | examPrep.tests.noScore | TestsPage:89 | remove | show nothing (or "—") |
| Тестов пока нет. Они появятся здесь после публикации. | examPrep.library.empty | TestsPage:236 | hide | hide the section or tab |
| В этом источнике тестов нет. / Тестов с таким статусом нет. | examPrep.library.emptyFilter / tests.emptyStatus | TestsPage:236/239 | keep | filter feedback |
| Заданий пока нет. / Преподаватель добавит их сюда. | assignments.student.empty / emptyHint | TestsPage:315 | hide | hide the «Задания» tab when it is empty |
| Наборов для практики пока нет. | practice.empty | PracticeList:112 | hide | hide «Тренировки» |
| Для тренировки нужен доступ | practice.locked | PracticeList:136 | redesign | lock plus Pro pill |
| Последняя попытка {date} / Лучший результат {percent}% | practice.lastAt / best | PracticeList:127-131 | keep | data |

### План, онбординг, диагностика (`plan/OnboardingView.tsx`, `plan/DiagnosticRunner.tsx`, `plan/PlanResult.tsx`)
| ru text | key | line | mark | reason |
|---|---|---|---|---|
| Два коротких ответа и короткая диагностика: план начнётся там, где вам нужнее всего. | plan.onboarding.lead | Onboarding:121 | remove | the steps are visible |
| Обычно в мае. Поправьте, если у вас иначе. | plan.onboarding.whenHint | Onboarding:127 | remove | prefill the May date |
| ≈ {minutes} мин в день | plan.onboarding.perDay | Onboarding:141 | keep | number |
| По блоку на каждую часть экзамена… можно остановиться… | plan.onboarding.diagLine | Onboarding:157 | remove | the block list with minutes shows it |
| Всего ≈ {minutes} мин, можно частями | plan.onboarding.totalLine | Onboarding:171 | keep | number |
| Для этого экзамена диагностики пока нет… | plan.onboarding.noDiag | Onboarding:152 | hide | hide the diagnostic section |
| План будет общим, пока вы не пройдёте блоки. | plan.onboarding.skipCost | Onboarding:184 | remove | the button «Пропустить» is clear |
| Здесь не показываем, верно ли. Разбор — после блока. | plan.diag.noFeedback | Diagnostic:227 | remove | same behaviour as any test |
| {count} вопросов без ответа: они не считаются ошибкой. | plan.diag.unansweredNote | Diagnostic:273 | keep | prevents misreading the count |
| Осталось {count} блоков · ≈ {minutes} мин | plan.diag.remaining | Diagnostic:326 | keep | number |
| Оценка по ответам диагностики, а не балл ОРТ. Уроки и пробные тесты её уточняют. | plan.result.honesty | PlanResult:124 | ? | the estimate could mislead |
| Укажите дату экзамена — и план подстроится под ваше время. | plan.result.noDate | PlanResult:135 | redesign | the button «Указать дату» |
| Считаем {h} ч в неделю — можно поменять. | plan.result.assumedHours | PlanResult:150 | redesign | "{h} ч/нед" chip with an edit icon |
| Времени хватает… / Не хватает ≈ {short} ч… | plan.result.timeFits / timeNoFit | PlanResult:146/147 | keep | data |
| Начните с модуля… / Осталось {count} блоков… / План готов… | plan.result.leadStart / leadBlocks / leadPath | PlanResult:282-290 | keep | the card's action line |
| Срочного нет: идите по «Пути» по порядку. | plan.result.startHereEmpty | PlanResult:329 | hide | hide «С чего начать» when empty |

### Урок (`modules/LessonView.tsx`, `InlineCheck.tsx`, `LessonQuizCard.tsx`, `StudentSyllabus.tsx`, `ProLockCard.tsx`)
| ru text | key | line | mark | reason |
|---|---|---|---|---|
| {count} вопросов. Ответ и пояснение — сразу после каждого. | modules.inline.intro / introNoCount | InlineCheck:351 | redesign | "{count} вопросов" chip only |
| Сегодня попыток больше нет. Возвращайтесь завтра. | modules.inline.noAttemptsToday | InlineCheck:325 | keep | status |
| Эта проверка открывается с Pro. | modules.inline.proLocked | InlineCheck:68, LessonQuizCard:161 | redesign | lock plus Pro pill |
| Ссылка откроется в новой вкладке. | modules.lesson.externalBody | LessonView:337 | remove | the external-link icon (sr-only text at :340 stays) |
| Файл к этому уроку. | modules.lesson.fileBody | LessonView:347 | remove | file name plus icon |
| Сначала выполните элементы выше | modules.reason.sequentialItem | LessonView:314, InlineCheck:68 | keep | reason on a locked item |
| Элементы открываются по порядку | modules.sequentialHint | StudentModulesView:187 | remove | the lock icons show it |
| Уроки этого модуля открываются с доступом. Сейчас видны только их названия. | modules.overview.proModuleBody | StudentSyllabus:244 | redesign | lock icons plus a Pro pill |
| Откройте доступ, чтобы смотреть все уроки и сдавать все платные экзамены. | modules.overview.proLockBody | ProLockCard:15 | redesign | title plus Pro button |
| Модулей пока нет / Преподаватель ещё не опубликовал модули… | modules.emptyStudentBody | StudentSyllabus:474, StudentModulesView:310 | hide | |
| Уроков пока нет / Уроки появятся здесь… | modules.overview.emptyBody | StudentSyllabus:473 | hide | |

### Главная, каталог, курсы с уроками
| ru text | key | line | mark | reason |
|---|---|---|---|---|
| Несколько шагов, чтобы подготовка пошла легко. | student.gettingStarted.intro | student/gettingStarted.tsx:198 | remove | the checklist speaks for itself |
| Пока нет дел. | home.hub.todoEmpty | home/StudentHub:145 | hide | |
| Откройте каталог, выберите экзамен и запишитесь на курс. | home.hub.emptyBody | StudentHub:189 | redesign | the title plus the CTA «Открыть каталог» |
| Курсы с уроками к этому экзамену. | home.prep.lessonCourses.subtitle | home/LessonCourses:72 | remove | the title says it |
| Здесь появятся курсы с уроками к этому экзамену. | student.lessonCourses.emptyBody | app/[lang]/courses/[courseId]/lessons/page.tsx:84 | hide | hide the tab |
| Добро пожаловать! Выберите экзамен и запишитесь на курс. | catalog.welcome | home/CatalogView:76 | remove | |
| Курсы, открытые для всех учеников платформы. | catalog.subtitle | CatalogView:236 | remove | |
| Попробуйте другие слова или сбросьте фильтры. | catalog.noResults.body | CatalogView:274 | keep | search feedback |
| Есть код от преподавателя? Войдите по нему. | home.catalogEmpty.body | CatalogView:278 | keep | the only way in |
| Вход по коду от преподавателя / Запись закрыта | catalog.needsCode / closed | CatalogView:215 | keep | status |
| Описания пока нет. | catalog.landing.noDescription / courses.home.noDescription | catalog/CourseLanding:210, home/StudentCourseHome:116 | hide | |

### Аналитика, non-exam courses (`progress/AnalyticsOverview.tsx`, `TopicCards.tsx`, `ActivityCards.tsx`, `AnalyticsCard.tsx`)
| ru text | key | line | mark | reason |
|---|---|---|---|---|
| Пройдите первый тест, и мы покажем, где вы сильны… | progress.analytics.empty.pageBody | AnalyticsOverview:148 | redesign | title plus «Перейти к тестам» |
| вопросов с флажком | tiles.savedHint | AnalyticsOverview:58/137 | remove | the tile «Отмечено» has a flag icon |
| верно {correct} из {total} / Рекорд: {count} дней | tiles.accuracyHint / streakBest | AnalyticsOverview:135/140 | keep | data |
| Укажите, какой процент верных ответов вы хотите набирать. | goal.hint | AnalyticsOverview:171 | redesign | the button «Поставить цель» |
| Начните с них: здесь больше всего ошибок | weak.subtitle | TopicCards:48 | remove | |
| Ответьте на несколько вопросов, и мы покажем темы… / Ответьте ещё на несколько… | weak.empty / notEnough.weakBody | TopicCards:41/50 | hide | |
| Точность по темам (subtitle = title) | topics.subtitle | TopicCards:136 | remove | duplicate of the title |
| Тема оценивается, когда по ней есть хотя бы 5 ответов. | notEnough.topicsBody | TopicCards:139 | redesign | "мало данных" chip per topic |
| Мало данных · {graded} из {min} ответов | lowDataCount | TopicCards:113 | keep | short and protects the % |
| Решайте вопросы каждый день, и здесь вырастут столбики. | activity.empty | ActivityCards:116 | hide | |
| Здесь появится время, проведённое в тестах и практике. | time.empty | ActivityCards:166 | hide | |
| Мы покажем часы, когда вы занимаетесь чаще всего. | hours.empty | ActivityCards:204 | hide | |
| За последние 7 дней занятий не было… | sessions.empty | ActivityCards:229 | hide | |
| Каждый день, когда вы решаете вопросы, будет подсвечен здесь. | heat.empty | ActivityCards:273 | hide | |
| Ответы по дням / Последние 7 дней | activity.byDay / sessions.subtitle | ActivityCards:113/227 | keep | unit or period label |
| Откройте доступ, чтобы видеть этот разбор. | lock.body | AnalyticsCard:33 | redesign | lock plus Pro pill |

### Лобби, тест, результат
| ru text | key | line | mark | reason |
|---|---|---|---|---|
| Таймер запустится сразу после нажатия. | assessments.lobby.startHint(Section) | assessments/LobbyView:45/141 | keep | consequence of the action |
| Разделы идут по порядку. После завершения раздела вернуться к нему нельзя. | lobby.forwardOnly | LobbyView:94 | keep | ORT rule, irreversible |
| Между вопросами можно свободно переходить. | lobby.freeNav | LobbyView:94 | remove | the default needs no note |
| Выберите вопрос, чтобы вернуться к нему. | player.review.hint | player/SectionReview:38 | remove | the grid is clickable |
| Выберите все верные ответы. | player.multipleHint | player/ItemView:134 | keep | question-type instruction |
| Тест завершён. Ваш результат: | results.finishedIntro | results/ResultSummary:60 | remove | |
| Ни одного верного ответа, поэтому балл 0. Шкала начинается с {min}… | results.hero.zeroRaw | results/ExamResultHero:87 | ? | the scaled score could mislead |
| Выше, чем {value} % участников (по модели шкалы) | results.hero.percentile | ExamResultHero:90 | ? | keep the number; "(по модели шкалы)" goes behind "?" |
| Результат появится здесь после проверки или публикации преподавателем. | results.grade.mine.pendingHint | results/StudentGrades:66 | redesign | "Ждёт проверки" badge |
| Схема оценивания: {title}. | results.grade.mine.scheme | StudentGrades:143 | remove | staff concept |

### Pro (`app/[lang]/pro/page.tsx`)
| ru text | key | line | mark | reason |
|---|---|---|---|---|
| Pro открывает все платные тесты и уроки Pro… | access.pro.intro | 199 | keep | sales page copy |
| Бесплатные тесты и аналитика открыты. Pro откроет всё остальное. | access.pro.status.freeHint | 134 | remove | repeats the intro |
| 12 символов, например ABCD-EFGH-JKMN. Пробелы и дефисы не важны. | access.unlock.codeHint | 172 | redesign | input mask or placeholder `ABCD-EFGH-JKMN` |

**Totals: 109 rows** (one row per key, or per pair of related keys, on each screen): redesign 30, keep 25, remove 24, hide 24, "?" 6 (forecast ×3, plan estimate, ORT scaled score ×2). Shared i18n keys are counted per screen.

## Appendix C: question screens in detail

### Inventory (paths under `frontend/src/`)

| # | Screen (route / entry) | Component(s) | Endpoint(s) | Stem / math / images | Passage | Comparison (math_1) | Answer UI | Feedback | «Не знаю» | Timer / header |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **Full-screen player**: `/courses/{c}/attempts/{t}`, used for ORT mocks, tests, module reviews («обзор 15 вопросов», `PlanResult.tsx:206`), per-part practice (`ExamProgress.tsx:163`), lesson checks > 10, staff preview (quiz editor Preview tab `QuizEditor.tsx:303`, exam constructor) and Student view | `player/PlayerShell.tsx` (933 lines) → `ItemView.tsx` (one per page) or `ScrollingItems.tsx:142` (scrolling); `PlayerTopBar`, `PlayerBottomBar`, `QuestionMap`, `SectionReview`, `SplitPassage`, `PassagePane` | `GET /attempts/{t}`, `GET content_url`, `PUT /attempts/{t}/answers` (AutosaveQueue), `POST …/sections/{pos}/close`, `POST …/submit` | `MathRenderer` `text-base md:text-lg` (`ItemView.tsx:100-104`); stem image `max-h-80`; choice images `max-h-40` | `TemplatePassage` in `PassagePane` (numbered + serif for ORT, plain otherwise; passage image yes, `PassagePane.tsx:43`); lg: split pane with draggable divider; phone: sticky «Текст» toggle | `ItemView.tsx:179-215`: **compact heuristic** (`:33-41`: both ≤ 40 visible chars and no image → 2 columns at every width, else stacked below `md`); label = pill `bg-slate-100 text-[11px]→sm:text-xs tracking-widest`; value `text-lg`/`text-base` → `sm:text-xl semibold`; boxes `sm:border-2 rounded-2xl md:p-6`; then 4 option buttons with letter badge + `bank.types.comparison.labels.*` | `OPTION_BASE` buttons `min-h-12 / sm:min-h-11`, `OptionBadge` h-7 round (square for multi); hotkeys 1–5 / A–E / F / arrows (`PlayerShell.tsx:600-620`) | none (exam); practice: «Проверить» under the item → `PracticeCheck` | no | Top bar: section title + «Раздел n из N», Directions, `DeadlineTimer` (hide/show), save status, «Сохранить и выйти»; card header «Вопрос n из N» + «Отметить для проверки»; bottom bar Back / map / Next; review page |
| 2 | **Inline lesson check** («Проверь себя», ≤ 10 questions): lesson page | `modules/InlineCheck.tsx` (own stem + comparison `:366-394`, `OptionRow` `:102-131`); falls back to `ItemView` for non-choice types (`:395-401`) and to `LessonQuizCard` → player for > 10 | `POST …/inline-attempt`, `GET /attempts/{t}/inline`, `POST …/inline/answer` (verdict + key + explanation) | `MathRenderer` `text-base sm:text-lg`; stem image same as player | **`MathRenderer` of the whole body** in a `max-h-72` box, `text-sm`, **no line numbers, no passage image** (`:360-365`) | `:374-385`: **always `grid-cols-2`**, plain label `text-xs uppercase`, value `text-lg semibold`, phone `bg-white p-2.5`; options via `choiceOptions()` (`lib/lms/inlineTypes.ts:147-165`) | `OptionRow` buttons (same size/tones as player's but a separate implementation); no hotkeys; «Ответить» | per answer: option green/red, correct one green, «Правильный ответ: В.» (letters), explanation `MathRenderer` (`:403-424`) | no | Card header «Проверь себя» + progress dots; «Вопрос n из N» in the footer |
| 3 | **Diagnostic runner**: `/courses/{exam}/start/run` (from `OnboardingView.tsx:96`, `PlanResult.tsx:113,287`) | `plan/DiagnosticRunner.tsx` (own `Passage` `:31-38`, own stem + comparison `:234-251`, imports `OptionRow` from InlineCheck `:24`; `ItemView` fallback `:263-267`) | `POST /courses/{c}/plan/diagnostic/start`, `getAttemptContent`, `PUT /attempts/{t}/answers` (own mini queue, not `AutosaveQueue`), `POST …/submit` | `MathRenderer` `text-body sm:text-lg` | own `Passage`: `MathRenderer`, `text-body`, **no line numbers, no passage image**; phones `max-h-72` scroll box above, lg 2 columns sticky | `:240-251`: copy of the inline one (always 2 columns, label `text-meta`, value `text-lg semibold`, `bg-slate-50 p-3`) | `OptionRow`, tone `selected` only; no hotkeys | none (by design) | **yes** (`:174-180`, clears and goes to the next) | Own header «Диагностика · Блок n из N · <part>», per-block bar «7/14», «Сохранить и выйти», «Здесь не показываем…»; Prev/Next; block-end `Sheet` with «Продолжить: <part> · ≈ N мин» |
| 4 | **Practice set**: `/courses/{c}/practice` → player (`PracticeList.tsx:66`) | player #1 + `practice/PracticeCheck.tsx` | `POST /practice/…/check` (`checkPracticeItem`), `getPracticeFeedback` | as #1 | as #1 | as #1 | as #1 (item locked after the check) | box under the item; key as **option text** (comparison: label text); **explanation as plain `<p>`, not `MathRenderer`** (`PracticeCheck.tsx:116`) | no | as #1, timer slot shows "no time limit" |
| 5 | **Result / answer review**: `/attempts/{t}/result` (student), `/assessments/{a}/attempts/{t}` (staff) | `results/StudentResult.tsx:290`, `results/StaffAttemptDetail.tsx:115` → `results/ReviewItemCard.tsx` | `GET /attempts/{t}/review` | `MathRenderer text-base`; image `max-h-72` | collapsed `<details>` + `TemplatePassage` with `passage_display` (line numbers kept); **no passage image** | `:156-171`: columns `sm:grid-cols-2` (**stacked on phones**), label `text-xs bold`, value default size; **no A–D rows or letters**, a `<dl>` «Ваш ответ: <label text> / Правильный ответ: <label text>» | read-only rows with `OptionBadge` + ✓/✗ (choice types) | correctness badge, score, explanation, teacher feedback | n/a | card header «Вопрос n» |
| 6 | **Повторение → Ошибки**: course `saved?tab=mistakes`, exam «Прогресс #review» (`ExamProgress.tsx:196`) | `progress/MistakesList.tsx` → `ReviewItemCard` | `GET …/mistakes` | as #5 | as #5 | as #5 | as #5 | as #5 | n/a | — |
| 7 | **Повторение → Отмеченные** (saved list) | `progress/SavedPage.tsx:73-74` | `GET …/saved` | `MathRenderer line-clamp-2` | none | a **text line** «Колонка А: x · Колонка Б: y» | link «Открыть» to #5 | — | — | — |
| 8 | Bank question page, staff "student view" preview: `/courses/{c}/bank/q/{id}` | `content/StudentPreview.tsx` | `GET` student view of the version | `MathRenderer` default size | `TemplatePassage` (course template) **+ passage image** | `:31-51`: `sm:grid-cols-2`, labels `bank.editor.columnA` (ky «А тилкеси»), option rows `text-sm`, badges h-6 `text-xs` | static list | — | — | — |
| 9 | Bank version history (staff key view) | `content/VersionView.tsx` | version list | `MathRenderer` | — | `:51-54` labels `bank.editor.*`; correct shown as **Latin `A.`** (no `optionLabel`); choices `{c.id}.` Latin (`:32`) | static | key shown | — | — |
| 10 | Quiz editor card (collapsed) | `quiz/QuestionCard.tsx` (name clash!) | quiz editor API | `renderRichText` one-line stem | — | — | — | — | — | — (its "Preview" tab = player #1 preview) |

Not question screens: the lobby (`LessonQuizCard`, assessment page), `TestsPage`, `ExamProgress` (links), landing (no sample question).

### Side-by-side: the comparison question (comparison item, ru content, phone 375 / desktop)

| Aspect | Player `ItemView` | Inline check | Diagnostic runner | Review card | Staff preview |
|---|---|---|---|---|---|
| Column layout 375 | 2 columns if both short (≤ 40 chars, no image), else stacked | **always 2 columns, no `min-w-0`**: long text, images or wide KaTeX overflow or squeeze | same as inline | **stacked** (`sm:grid-cols-2`) | stacked |
| Column layout ≥ md | 2 columns | 2 | 2 | 2 | 2 |
| Column label | pill, `text-[11px]`→`xs`, `tracking-widest`, key `player.comparison.columnA` | plain `text-xs` | plain `text-meta` | `text-xs bold`, key `results.columnA` | `text-xs bold`, key `bank.editor.columnA` |
| Value size | `text-lg` / `text-base` → `sm:text-xl` semibold | `text-lg` semibold | `text-lg` semibold | body default | body default |
| Box | `rounded-xl`, `sm:border-2 rounded-2xl`, `md:p-6`, `bg-slate-50/60` | `rounded-xl p-3`, phone `bg-white p-2.5` | `rounded-xl p-3 bg-slate-50` | `rounded-xl p-3 bg-slate-50` | `rounded-xl p-3` white |
| A–D answers | 4 buttons, badge А Б В Г + label | 4 `OptionRow`, same letters + label | same as inline | **no rows, no letters**, `<dl>` with label text | 4 static rows, badge h-6 `text-xs` |
| Letter source | `optionLabel(id, content lang)` | same | same | (none) | same | 
| Answer label language | **UI language** (`t()`), letters follow **content** language, so en UI + ru content gives «А · Column A is greater» | same | same | same | same |
| ky labels | «А колонкасы» / answers «КОЛОНКА А чоңураак» (caps, different word form) | same | same | «А колонкасы» | **«А тилкеси»** |
| Hotkeys 1–5 / A–D | yes | no | no | — | — |
| Question number | pill «Вопрос n из N» in the card | «Вопрос n из N» in the footer (ky word order differs: `modules.inline.questionOf` «{total} суроонун {n}-суроосу» vs player «Суроо {n} / {total}») | «n/N» next to the bar only | «Вопрос n» | — |

Passage: player and review show **ORT line numbers** (serif, `NumberedPassage`). Inline and diagnostic render the body as one `MathRenderer` (sans, no numbers). ORT reading items can cite lines, and the diagnostic's Чтение block is 8 items. Passage images appear only in the player and the staff preview.

Option rows: player `OPTION_BASE` (`ItemView.tsx:15-17`) and `OptionRow` (`InlineCheck.tsx:113`) look almost the same (`min-h-12`/`min-h-11`, `px-3`/`px-4`, the same selected tone), but they are two implementations. Two choice-order helpers also exist: `orderedChoices` (`player/playerUtils.ts:53`) and `choiceOptions` (`lib/lms/inlineTypes.ts:147`).

Feedback styles: inline gives green/red rows and «Правильный ответ: В.» (a letter). Practice gives a coloured box and the key as **option text** with an unrendered explanation. Review gives ✓/✗ rows and labels «Ваш ответ / Правильный ответ».
