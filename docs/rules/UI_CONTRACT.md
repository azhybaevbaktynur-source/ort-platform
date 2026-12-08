# UI contract (student area)

**Status:** approved by the owner 2026-12-08 (audit `docs/state/CONSISTENCY_AUDIT_2026-12.md`, answers D1–D6 in
`PRODUCT_DECISIONS.md`). Every design and every slice checks this list. A design gets a
**«Contract check»** section listing each rule it touches. A slice report says «UI contract: no change» or names the
rule it changed, with the owner's OK. To change a rule: owner decision → `PRODUCT_DECISIONS.md` → this file.

## 1. One player, one question card
1. **One question card** (`QuestionView`) draws every question a student sees: player, inline check, review,
   mistakes, practice feedback and previews. No screen draws its own stem, options, comparison columns or passage.
2. **One full-screen player** runs everything that is a test: mocks, tests, module reviews, practice sets, the
   diagnostic, and any check of more than 10 questions. Differences between these are **settings sent by the
   server** (timer, navigation, header, flag, map, review page, feedback, end), never a new screen.
3. **Only lesson checks of up to 10 questions stay inline**, on their lesson page.
4. **ORT rules are server settings**, pinned by a contract test: section order, timers, forward-only
   (AGENTS.md rule 9).
5. **No «Не знаю — дальше» anywhere** (D1). «Далее» without an answer is always allowed; in the diagnostic an empty
   answer is never counted as wrong. The diagnostic has no question map and no flag.
6. **Reading passages always show line numbers** in the margin (every 5th line) and their images, on every screen,
   through the one `PassageView`.

## 2. Order and marks
1. **Studio order is the teaching order.** No screen reorders modules or lessons. A plan only adds marks, folds known
   modules in place and mutes optional ones in place.
2. **One «Начните здесь»** per course: the earliest module in course order that is weak, unfinished and openable by
   this student. Other weak modules get the quiet «Слабая тема» chip.
3. **«Далее» never points to a locked item first.** Locked content shows at most one Pro line.
4. A topic is called weak from **at least 2 answers**. Below 5 answers the screen shows the evidence («0 из 2 в
   диагностике»).

## 3. Naming
1. Students see **display titles only**. Internal codes (`code`, `source_id`, `source_ref`, file names, slugs, keys,
   publisher names) never appear on a student screen or in a student API response. A guard test enforces it.
2. Every test has a required display title in each of its languages, checked at publish.
3. Titles carry no numbering such as «NN.». The UI prints numbers, and the platform strips a leading «NN.» for
   students as a safety net (D3).
4. One name per thing across screens. If a tab is called «Уроки», every back link and mention says «Уроки».

## 4. Exam space tabs
**Сегодня · Уроки · Тесты · Повторение · Прогресс** (ky Бүгүн · Сабактар · Тесттер · Кайталоо · Прогресс; en Today ·
Lessons · Tests · Review · Progress).
- Below 640 px the tabs are an icon row with 12 px labels. Above it, text tabs. Nothing may need horizontal scrolling at 360 px.
- Adding a tab or renaming one needs the owner's OK and a fit check at 360 px in ru and ky.

## 5. Helper texts
1. If an element needs a sentence to explain it, **redesign the element** (a chip, a badge, a button, a lock + Pro pill).
2. **Hide empty cards, tabs and sections** instead of explaining that they are empty. Exception: search and filter
   feedback.
3. Help text only where a number could mislead (forecast, estimates, scaled score), behind a «?».
4. Keep: data, status, and irreversible rules (e.g. ORT forward-only, «таймер запустится сразу»).

## 6. One place per fact
A block appears on one screen only. Per-part accuracy and the forecast live in Прогресс; Сегодня links to them in one
line. A mock has one start button per screen.

## 7. Live data and fallbacks
1. A feature that depends on content data (links, stages, subjects, placements, titles) states that dependency in its
   design. Before "done", the report shows a **read-only production count** of that data (e.g. «привязано проверок:
   N из M»).
2. A fallback for missing data must be **visible to staff**: an admin or teacher warning. It must never silently
   bring back an older behaviour.
3. "Done" includes the **student journey on production** with the test account at 375 and 1440 px (ru), not only the
   changed screens on local data.

## 8. Language and time
1. The URL language always wins. A saved preference is used only at the language-less entry `/`.
2. One language switcher per page, in the header.
3. Every string exists in en, ky and ru (AGENTS.md rule 3).
4. Student dates are shown in Asia/Bishkek time.
