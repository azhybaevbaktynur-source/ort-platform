# ORT player and results: UX audit (2026-10-24)

Source: `docs/archive/2026-10-25_PHASE_6_screens/audit/student-{14..31,90}-*.jpg` (phone 375 px, desktop 1440 px; en/ky/ru). Standard: `docs/rules/UX_GUIDELINES.md` §2, §3, §5, §6. Code: `frontend/src/components/lms/player/**`, `components/lms/results/**`, `components/lms/NumberedPassage.tsx`, `components/lms/assessments/LobbyView.tsx`.

**What works well (keep):** the exam screen is calm (question, answers, timer, palette, save state, nothing else); the comparison card, KaTeX, section timers, forward-only flow and autosave all work; the save pill already has saving / saved / offline / error states with Retry; dialogs count unanswered and flagged questions and say "cannot return"; the timer is server-corrected and announces the 5-minute and 1-minute marks to screen readers; review cards mark correct/incorrect with color, icon and text; phone layouts have no cut text in any language inside the player itself.

Severity: **blocker** (cannot finish / data risk), **major** (confusing, slow, inaccessible), **minor** (polish).

---

## Bugs

| # | Severity | Screen | Problem | Fix |
|---|---|---|---|---|
| B1 | blocker | `student-90-error-player-crash-*` (`/courses/<C>/attempts/<id>`) | A general assessment whose section has a teacher-set title crashes the player (React #31): the content API returns `sections[].title` and `instructions` as `{ru, ky}` objects, `lib/lms/attemptTypes.ts` types them as `string`, and `PlayerShell.tsx:253` (`sectionTitle`), `PlayerShell.tsx:565` (instructions) and `Palette.tsx:38` render them directly. The student sees a bare "Application error" page. | Type them as `string \| Localized \| null`; resolve with `pickLocalized(title, lang, courseDefaultLang)` in `sectionTitle()` and for instructions. Add `app/[lang]/courses/[courseId]/attempts/[attemptId]/error.tsx` (friendly message, Retry, back to course) so a future crash never shows the Next.js page. Add a test with a localized section title. |
| B2 | major | `student-24-result-ort-*` questions 11-13 (and the same questions in the player) | LaTeX in the ru sample content is double-escaped: `sample_ort_questions_ru.csv` line 7 has `$\\frac{3}{4}$`. KaTeX reads `\\` as a line break, so the student sees "frac34 +" on two lines, in italics, and `\\times` as "times0.20". | Content fix: single backslash in both sample CSVs (check `sample_ort_questions.csv` too). Optionally the CSV importer warns on `\\\\` followed by a letter. Not a player bug. |
| B3 | major | `student-24/29-result-*` "Сдано: 23.10.2026, 17:03:34" | The API returns naive ISO datetimes (no `Z`); `components/lms/assessments/format.ts:29-33` does `new Date(iso)`, so UTC is shown as local time (9 hours off in the screenshots). | Backend: serialize with an offset (`Z`). Frontend guard: if the string has no offset, append `Z` before parsing. Affects every date on the platform. |
| B4 | major | `student-24-result-ort-phone-{ru,ky,en}`, `student-29-result-general-phone-ky` | Result pages scroll sideways on a phone (full-page shots are 381-414 px wide for a 375 px viewport). Cause: `ReviewItemCard.tsx:106` gives the "Ваш ответ · Верный ответ" label `shrink-0`, so the long ky label pushes the card past the viewport. | Remove `shrink-0`; let the label wrap under the choice text on small screens (`flex-wrap`, label `basis-full sm:basis-auto`). Re-shoot ky at 375 px. |

---

## Part 1. Allowed improvements (keep exam fidelity, planned for implementation)

### Player (`PlayerShell.tsx`, `Palette.tsx`, `ItemView.tsx`, `DeadlineTimer.tsx`, `PlayerDialogs.tsx`)

| # | Severity | Screen | Problem | Why it hurts | Fix |
|---|---|---|---|---|---|
| P1 | major | `student-16/17-player-*-phone-ru` | On the phone the palette and the outline "Завершить раздел" button sit below the question (y ≈ 500-800 px). The student never sees which questions are unanswered without scrolling, and the finish action is duplicated (bottom-right primary + outline below the palette). | A teenager on a phone loses orientation inside a 45-minute section; two "finish" buttons on one screen break "one main action per screen". | Phone layout only: add a compact "Вопросы 3/7" button in the sticky header that opens the palette as a bottom sheet (same `Palette` component, same states); keep one finish button (the primary one in the navigation row). Desktop keeps the side panel. `PlayerShell.tsx:614-620`. |
| P2 | major | `student-16-player-flagged-desktop-ru`, `student-18-section-end-dialog-desktop-ru` | Palette states hide each other: flagged wins over answered (`Palette.tsx:43-45`), and the current question shows neither the flag dot (`:56`) nor the answered state. In the screenshot Q3 is answered and flagged but reads only as "current"; Q3 later reads only as "flagged", so the student cannot tell whether it has an answer. | Flagged questions are exactly the ones the student comes back to; not seeing "answered or not" costs time at the end of a section. | Make the states additive: fill = answered (green) / unanswered (grey), ring = current, amber dot (or small bookmark icon) = flagged, shown always, including on the current button. Update the legend to show the dot. Keeps colors + icon ("color never the only signal"). |
| P3 | major | all player phone shots | Touch targets under 44 px: palette buttons `h-10` (40 px, `Palette.tsx:53`), flag button `py-1.5 text-xs` (~30 px, `ItemView.tsx:61`), Prev/Next `py-2` (~38 px, `PlayerShell.tsx:594,605`). | Mis-taps on a phone during a timed section. | `min-h-11` (44 px) for these buttons on phones; keep the desktop sizes. |
| P4 | major | `student-15..22-player-*` header | The timer has no visible label (the `label` prop exists in `DeadlineTimer.tsx:17` but is never passed from `PlayerShell.tsx:531`), and the only visual change at 5 and 1 minutes is the pill color (`:61-63`). | A student in a forward-only section must know this is the *section* clock; a color change alone is missed by color-blind students and in sunlight. | Pass `label={t("player.timer.sectionLeft")}` ("Осталось в разделе" / "Осталось") and under 5 minutes swap the clock icon for a warning icon and make the pill bold; keep the existing aria-live announcements. |
| P5 | major | `student-18-section-end-dialog-*`, `student-23-submit-dialog-*` | Wording: the button says "Завершить раздел", the dialog title "Завершить раздел «…»?", but the confirm button says "Закрыть раздел" (`player.sectionEnd.confirm`). On the phone the two dialog buttons stack right-aligned with different widths (`PlayerDialogs.tsx:30`). The modal has no focus trap and does not return focus (`:16-24`). | Different words for the same action in the most dangerous dialog of the exam; stacked uneven buttons look broken; keyboard users can tab behind the dialog. | `sectionEnd.confirm` = "Завершить раздел" / "Бөлүмдү аяктоо" / "Finish section" (same as the button). Phone: `flex-col-reverse` with full-width buttons, primary at the bottom. Replace `Modal` with the Phase 6 `Dialog` (focus trap, return focus, Esc). |
| P6 | major | `student-21-player-passage-phone-ru`, `student-27-player-multiple-answers-phone-ru` | On the phone the passage card is above the question and scrolls away; with 3 questions per passage the student scrolls up and down for every question. The passage pane is only scroll-locked on `lg:` (`PassagePane.tsx:9`). | Slow and tiring on a small screen; the real exam keeps the text next to the questions. | Phone layout only: make the passage a collapsible card (open by default) with a sticky summary "Текст" showing the title, or a two-tab switch "Текст / Вопрос" above the question. Keep `NumberedPassage` as is (line numbers stay). |
| P7 | minor | `student-15-player-comparison-*` vs `student-19/20` | Mixed typefaces in one card: stem and choice text are serif (`ItemView.tsx:72, 222`), the comparison answer labels, true/false buttons and inputs are sans (`:175, :140`). | Looks accidental; §5 asks for one family. | Decide once (sans at 16-18 px is the safer choice for Cyrillic on phones) and apply it to stem, choices, comparison labels and the review cards. If serif is kept on purpose, apply it to the comparison labels too. |
| P8 | minor | `student-15-player-comparison-*-ky` | ky answer labels are in capitals ("КОЛОНКА А чоңураак") while ru/en use sentence case ("Значение в Колонке А больше"). `ky.json` `bank.types.comparison.labels`. | Shouting capitals read as different options; inconsistent with the column badges. | Sentence case with the same structure as ru: "А колонкасындагы маани чоңураак", "Б колонкасындагы маани чоңураак", "Эки маани барабар", "Аныктоого маалымат жетишсиз". |
| P9 | minor | desktop player, shortcut hint | Shortcuts use `e.key` (`PlayerShell.tsx:471-476`): with a Russian or Kyrgyz keyboard layout F/A-E produce Cyrillic letters and nothing happens, although the hint promises them. | The promised extra does not work for most of the audience. | Use `e.code` (`KeyF`, `KeyA`-`KeyE`, `Digit1`-`Digit5`). |
| P10 | minor | all player shots | Save pill text "Нет сети, в очереди: 3" / "Ошибка сохранения, в очереди: 3" (`player.save.offline/error`). | "Queue" is technical; the student needs to know the answers are safe. | "Нет сети. Ответы сохранены на устройстве и отправятся позже (3)" / "Не удалось сохранить, повторяем (3)"; same meaning in ky/en. Keep the Retry link. |
| P11 | minor | not captured (`PlayerShell.tsx:502-507, 572`) | Loading is a centered sentence on an empty page ("Загрузка теста..."). | §5: skeleton in the page layout, never a blank page; on a slow phone this lasts seconds. | Render the header skeleton + a question-card and palette `Skeleton` from the design system; same for the per-section load at `:572`. |
| P12 | minor | `student-27-player-multiple-answers-*` | Selected checkbox options replace the letter with "✓" (`ItemView.tsx:118`). | The letter the hint refers to disappears when selected. | Keep the letter; show the check next to it or fill the badge. |

### Lobby (`LobbyView.tsx`)

| # | Severity | Screen | Problem | Why it hurts | Fix |
|---|---|---|---|---|---|
| L1 | major | `student-14-lobby-ort-*` | "Начать" says nothing about what happens next (the first section's 45-minute timer starts immediately, sections cannot be revisited). The forward-only sentence is above, separated from the button. §2: "say what happens next". On the phone the button is at ≈1150 px, under the course header and tabs. | A student presses Start to "look" and loses section 1. | Under the button: "Таймер раздела 1 запустится сразу после нажатия." Button text "Начать тест". On phones make the button row sticky at the bottom of the lobby. |
| L2 | minor | `student-14-lobby-ort-*` | Label "Попытки" above value "Попытки 0 из 1" (`LobbyView.tsx:58-59` + `assessments.student.attemptsOf`). | Duplicate word. | Value "0 из 1" or label "Использовано попыток". |
| L3 | minor | `student-14-lobby-ort-phone-ky` | Section rows wrap badly: "7 суроо · 45 мүн" breaks over two lines, right column narrow (`LobbyView.tsx:74-80`). | Hard to scan the 5 sections. | `grid grid-cols-[1fr_auto]` with `whitespace-nowrap` on the meta, or stack the meta under the name on phones. |

### Results (`ResultSummary.tsx`, `OrtResultView.tsx`, `GradeBadge.tsx`, `ReviewItemCard.tsx`)

| # | Severity | Screen | Problem | Why it hurts | Fix |
|---|---|---|---|---|---|
| R1 | major | `student-25-review-ort-phone-ru` | The section table is cut on the phone: "Шкальный бал…", "Процентил… 1.8" (table `min-w-[20rem]` inside `overflow-x-auto`, `OrtResultView.tsx:29-30`); the scroll affordance is invisible. | The section breakdown is the main value of the ORT result and it is unreadable on the device students use. | Drop `min-w`, let section names wrap, put the percentile on its own line under the total (`block`), shorter phone headers ("Сырой", "Шкала"). Alternatively stacked cards per section on phones (§3). |
| R2 | minor | `student-24/29-result-*` | "Засчитанная попытка" / "Эсепке алынган аракет" badge (`results.grade.kept`) and "Сырой балл" are jargon for a student. | §5: no technical words in student UI. | "Идёт в зачёт" / "Баллы" (raw) with "Шкальный балл" kept, since ORT students know that term. |
| R3 | minor | `student-24-result-ort-*` top | The ORT result opens with the raw "4 / 25" above the scaled score card; the scaled score and percentile are what the student came for. No short positive line (§2 "small celebrations"). | The first number the student sees is the least meaningful one. | Show the scaled card first, raw "4 из 25" as a small line under it; add one line "Тест завершён. Ваш результат:" on top. Golden certificate banner stays where it is. |
| R4 | minor | `student-24-result-ort-*` (13 000 px page) | 25 review cards on one page with KaTeX each. | Heavy on a slow phone; hard to find the mistakes. | Group the review by section (collapsible, open the first), and a filter chip "Только ошибки и без ответа". Content of each card unchanged. |

### Cross-cutting (design system)

- **Colors**: three alert tones inside one dialog (red "no return", amber bullets, blue primary); keep red only for the irreversible sentence. Golden banner for achievements is correct (`OrtResultView.tsx:21-26`).
- **Type**: pick one family (P7). Phone body text is 16 px (ok); the palette legend is 11 px (`Palette.tsx:64`) — raise to 12 px.
- **Spacing/components**: the player and results re-style raw buttons and a local `Modal`; Phase 6 should swap them for `Button`, `Dialog`, `Skeleton`, `Badge`, `Table` without changing the layout.
- **States**: loading (P11) and crash (B1) are the two missing states; empty and error states exist.
- **Dates**: B3 affects every screen.

### Status after Phase 6b S7b (2026-10-25)

Screenshots: `docs/archive/2026-10-25_PHASE_6_screens/6b/ort-*-{before,after}.jpg` (section `## S7b` of its `INDEX.md`); baselines updated in `docs/phases/ORT_BASELINE/`.

| ID | Status |
|---|---|
| B1 | Done earlier (H1: localized section titles, `attempts/[attemptId]/error.tsx`). |
| B2 | Content fix, not player code (sample CSVs); unchanged here. |
| B3 | Done in 6a (`parseApiDate` appends `Z` to naive timestamps; every date goes through it). |
| B4 | Done (label wraps since 6a S8; S7b also removed the section table's minimum width). `ort-visual.spec.ts` asserts the phone result page is no wider than 375 px. |
| P1 | Done: phones and tablets get a "Questions n/total" header button (amber dot when something is flagged) that opens the same `Palette` as a bottom sheet (`Dialog`); the finish action moved into the sheet, so the question screen has one finish button (the primary one on the last question). Finishing early from any question still works (sheet, then finish). Desktop unchanged. |
| P2 | Done: fill = answered / not, ring = current, amber dot = flagged, all at once, including on the current question; legend shows the dot. |
| P3 | Done: palette buttons, flag button, Prev/Next and answer rows are at least 44 px on phones. |
| P4 | Done: "Left in section" / "Time left" label (desktop and tablet); under 5 minutes an alarm icon and bold digits besides the colour; aria-live announcements unchanged. |
| P5 | Done: confirm = "Finish section" in en/ky/ru; Phase 6 `Dialog` (focus trap, Esc, focus return); full-width stacked buttons on phones (the library puts the primary on top). |
| P6 | Done: below `xl` the passage sits under a sticky "Text" bar that folds it away and back (open by default, remembered per passage); `NumberedPassage` untouched. |
| P7 | Done: stem, choices, comparison labels and review cards are sans-serif. The passage text keeps its serif `TemplatePassage` (line numbers, unchanged on purpose). |
| P8 | Not done in S7b: the labels live in the `bank` i18n group (`bank.types.comparison.labels`), which S7b does not own (it also changes the teacher editor). Proposed ky values: A "А колонкасындагы маани чоңураак", B "Б колонкасындагы маани чоңураак", C "Эки маани барабар", D "Аныктоого маалымат жетишсиз". |
| P9 | Done: `e.code` (`KeyF`, `KeyA`-`KeyE`, `Digit1`-`Digit5`, `Numpad1`-`Numpad5`); same keys, now independent of the keyboard layout. |
| P10 | Done: "Offline. Answers are saved on this device and will be sent later (n)" / "Could not save, retrying (n)" in en/ky/ru; Retry kept. |
| P11 | Done: header + question card + palette skeleton on the first load, question-card skeleton on the per-section load. |
| P12 | Done: the letter stays in the filled badge; a check mark at the end of the row. |
| L1 | Done: "Start test", hint "The timer for section 1 starts as soon as you press the button" (or the whole-test variant), sticky start row on phones. |
| L2 | Done: value "0 из 1" under the label "Попытки". |
| L3 | Done: two-column grid, meta on one line. |
| R1 | Done: no minimum width, names wrap, numbers do not, short "Scale" header on phones, percentile on its own line. |
| R2 | Done: "Идёт в зачёт" / "Эсепке кирет" / "Counts toward your grade"; raw column "Баллы" / "Упай" / "Points"; "Шкальный балл" kept. |
| R3 | Done: "Test finished. Your result:" line, scaled card first, raw points as a small line under it; golden banner stays above the card. |
| R4 | Done (presentation only): grouped by section in folding groups (all open by default, so nothing shown today is hidden), per-section "n of m correct", filter "Only mistakes and unanswered" (off by default). Lazy KaTeX not done (it belongs to `MathRenderer`, outside S7b). |
| Cross-cutting | Done: red only for the irreversible sentence in the dialogs; legend 12 px; `Button`, `Dialog`, `Skeleton`/`LoadingState`, `Badge`, `LinkButton` in the player, lobby and results. `Table` not used for the ORT section table (the DOM walk reads its `caption`/`tbody` rows, and the table now fits at 375 px). |

### Status after Phase 6b S11a (UX review fixes, 2026-10-25)

Look, phone layout and accessibility only; navigation, timing, question layout and scoring are unchanged. Screenshots: `docs/archive/2026-10-25_PHASE_6_screens/6b/*-s11a.jpg` (section `## S11a` of its `INDEX.md`); baselines updated in `docs/phases/ORT_BASELINE/`.

| ID | Status |
|---|---|
| F4 | Done: in the phone palette sheet "Finish section / Finish test" is pinned in the sheet footer; only the palette scrolls. |
| F5 | Done: after the sheet closes, focus goes to the header "Questions n/total" button before the finish dialog opens, so "Stay in section" returns focus to it (`ort.spec.ts`, phone walk). |
| F6 | Done: ky section-end title uses «» quotes. |
| F7 | Done: below `sm` the offline pill says "Нет сети, ответы сохранены (n)" (ky/en equivalents); the full sentence stays as the tooltip and for screen readers. In a problem state (offline, error) the pill may take its own header line on phones. |
| F8 | Done (readability, phones only): `NumberedPassage` below `sm` uses 15 px text and a narrower number gutter, the passage card `p-3`; most printed ORT lines now fit one screen line at 375 px. Numbering and line breaks unchanged; `sm` and up unchanged. Before/after: `ort-passage-phone-{ru,ky}-{before,after}-s11a.jpg`. |
| F3 | Done: the lobby no longer repeats "No attempts left" under the "My attempts" panel; info list is the design-system `DescriptionList`, language picker the `Select`. |
| Loading | Baseline `player-loading-phone-ru.png` added (the player skeleton, attempt requests held). |

---

## Part 2. Ideas that change how the exam works (owner decides)

| # | What would change | Pros | Cons | How it differs from the real ORT |
|---|---|---|---|---|
| O1 | A "Раздел 2 начинается. Нажмите Начать" screen between sections; the next section's timer starts on that press, not immediately after closing the previous one (`PlayerShell.tsx:416-418`). | Natural pause, no lost seconds while the student reads the new instructions, less panic. | Students could stretch the exam indefinitely; total time no longer predictable. | In the real ORT sections follow the proctor's command with no student-controlled pause. |
| O2 | Show all five sections in the palette, closed ones greyed (today only the current section is listed in forward-only mode). | Overall progress is visible ("section 2 of 5" becomes tangible). | More to look at; closed sections cannot be opened, which may tempt taps. | The paper booklet contains all sections, but the student may only work in the current one; the header already says "Раздел 1 из 5". |
| O3 | Strike-through (eliminate) answer options with a long press / small "x". | Mirrors crossing out on paper; speeds up guessing strategies. | New interaction to learn; stored per attempt (new data). | Possible on paper, not an on-screen feature of the real exam. |
| O4 | Auto-advance to the next question after choosing an answer (optional setting). | Fewer taps on a phone. | Accidental taps move the student on; changes the rhythm of the test. | Not how the paper test works. |
| O5 | Total exam time remaining in the header next to the section timer. | Helps plan the 215 minutes. | Two clocks compete for attention; real students only see the section clock. | The real ORT has only per-section time. |
| O6 | Scaled score shown for a section with raw 0 is "0" on a 60-245 scale (`student-24-result-ort-*`); either show "—" / "60" or keep the current `zero_raw` rule. | A "0" next to "Шкала 60–245" looks like a bug to students. | Changing the display touches the scoring presentation, which is owner-defined data. | The official certificate never shows a section below the scale minimum. |
| O7 | Vibration (phone) at the 5-minute and 1-minute marks. | Not color-only; works with the phone face down. | Guidelines say no sounds in exams; vibration is borderline and not available on desktop. | No such signal in the paper exam. |
| O8 | Swipe left/right between questions on the phone. | Fast one-handed navigation. | Accidental swipes while scrolling long passages. | Navigation freedom inside a section is the same; only the gesture is new. |
| O9 | Let the student pause an in-progress attempt (stop the clock). | Phone calls, poor network. | Breaks timing integrity; opens cheating paths. | Impossible in the real ORT. |

---

## Idea: answer elimination (owner, 2026-11-01; optional, not built)
A Bluebook-style toggle to cross out an answer option. Needs decisions on persistence across devices and hotkeys, so it stays an idea.

