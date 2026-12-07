# Diagnostic onboarding: UI/UX research (2026-12-08)

Input for building C.6 of `docs/phases/DIAGNOSTIC_ONBOARDING_DESIGN.md` (OnboardingView, DiagnosticRunner, block-end
sheet, PlanResult, «Сегодня», «Путь», «Прогресс», teacher summary). Part B there covers the *mechanism*; this file is
only about screens, copy and drop-off. Constraints: phones at 375 px on slow 4G, ages 15–18, ru/ky/en (ky/ru ~30–40 %
longer), one colour family + gold, one primary button per screen (`docs/UX_GUIDELINES.md`), mobile rules
(`docs/MOBILE_REVIEW_2026-12.md` §3), existing components only (`Button`, `Card`, `Sheet`, `Meter`, `Badge`, `Skeleton`,
`EmptyState`, `Toast`). No new libraries.

**Evidence quality.** Western products have public teardowns and help pages (links below). CIS/KZ exam-prep products
(Умскул, Фоксфорд, Skysmart, Учи.ру, 100балльный, ЕНТ apps) publish almost nothing about their diagnostic screens:
reviews only mention a «стартовая диагностика» or a teacher-run intake, and ЕНТ apps in the App Store are question banks
without a plan. So the local market has no strong pattern to match; our flow is not competing with a familiar local one.
Where a point rests on a third-party teardown rather than the vendor, it says "(teardown)".

## 0. Five rules that run through every screen

1. **Ask only what changes the plan.** Education apps ask ~2 onboarding questions on average, health apps ~6
   ([Lazyweb](https://lazylanding-labs.onrender.com/research/which-app-categories-use-onboarding-quizzes.md)); Adapty:
   "unless it's essential for personalization… save it for later or don't ask at all"
   ([Adapty](https://adapty.io/blog/how-to-personalize-onboarding-and-paywalls-in-your-mobile-app/)). We ask two: date, hours.
2. **Show real questions early.** Brilliant puts real problems at ~0:30 of onboarding so personalisation "feels earned"
   (teardown, [ScreensDesign](https://screensdesign.com/showcase/brilliant-learn-by-doing)).
3. **Progress must feel fast at the start.** A meta-analysis of 32 experiments: a constant progress bar does not reduce
   drop-off; fast-then-slow reduces it, slow-then-fast increases it; discouraging early feedback raises break-off
   ([Villar, Callegaro & Yang 2013](https://research.google/pubs/where-am-i-a-meta-analysis-of-experiments-on-the-effects-of-progress-indicators-for-web-surveys/),
   [Conrad et al. 2010](https://pmc.ncbi.nlm.nih.gov/articles/PMC2910434)). Our five short blocks are the honest way to
   get this: each block is a small whole that ends quickly.
4. **Words, not fake numbers.** With 2 items per topic we cannot show a percentage per topic. College Board itself shows
   coarse *bands* per content domain, not exact per-skill scores
   ([Knowledge and Skills](https://satsuite.collegeboard.org/help-center/what-knowledge-and-skills-report)); Khan shows
   named levels, not percentages, per skill ([mastery levels](https://support.khanacademy.org/hc/en-us/articles/115002552631)).
5. **Every screen ends in one next step.** Duolingo's 2022 path redesign removed choice from the home screen: "a path
   that you'll follow step by step", a floating arrow returns you to your spot
   ([Duolingo blog](https://blog.duolingo.com/new-duolingo-home-screen-design/)); Speak marks the next lesson with one
   "blue pulsing bubble" ([Speak help](https://help.speak.com/en/articles/11430473-explore-your-new-home-screen)).

## 1. Onboarding (`/courses/{exam}/start`)

1. **One screen, three stacked cards, not a 6-step wizard.** At 375 px: card 1 «Когда экзамен?» (date), card 2 «Сколько
   времени в неделю?» (chips), card 3 the diagnostic with the block list; primary button pinned at the bottom. Wizards
   with a progress bar that measures *questions about you* rather than the test lose people
   ([uxdesign.cc Duolingo review](https://uxdesign.cc/the-duolingo-diaries-an-honest-ux-review-part-1-onboarding-ed0165d44c58));
   ours has only two inputs, so one scrolling page is shorter than any wizard. Pre-fill the date with the next main ORT
   session if known, and say so («обычно в мае — поправь, если иначе»).
2. **Hours as 4 chips, not a number input.** Duolingo sets a daily goal with 4–5 preset chips (5/10/15/20 min)
   ([Appcues teardown](https://goodux.appcues.com/blog/duolingo-user-onboarding)); Magoosh/UWorld plans are sized by
   timeline × weekly hours and tell you to choose a longer timeline if the daily load feels unrealistic
   ([Magoosh](https://magoosh.com/gre/study-schedules), [UWorld MCAT planner](https://gradschool.uworld.com/mcat/study-planner/)).
   Chips: «1–2 ч», «3–4 ч», «5–7 ч», «8+ ч» (store the middle, 30..2400 min), each with a meta line translating to days
   («≈ 20–30 мин в день»). Default selected: none; if the student skips, use 3 h and say «считаем 3 ч в неделю — можно
   поменять» on the plan (key `assumedHours`).
3. **Show the whole diagnostic before it starts.** Five rows: part, `N вопросов`, `≈ M мин`, total line
   «Всего ≈ 50 мин, можно частями». Survey research: progress feedback helps only when the length matches expectations
   ([Qualtrics summary](https://www.qualtrics.com/university/researchsuite/misc-pages/misc/avoid-being-marked-as-spam/));
   stating it up front sets the expectation. Primary: «Начать блок 1 · ≈ 10 мин» (the first block only, not "start the test").
4. **Offer an honest skip, as a link, with its cost.** Duolingo offers "start from scratch" vs placement test; Speak's
   self-rating guidance: if users can skip, tell them the level can change later without losing progress
   ([ScreensDesign language onboarding](https://screensdesign.com/articles/language-learning-app-onboarding/)). Link
   «Пропустить — начну с первого урока» + meta «План будет общим, пока ты не пройдёшь блоки». No confirm dialog (nothing
   is lost).
5. **No sign-up wall, no paywall, no "building your plan" spinner between onboarding and block 1.** Brilliant's paywall
   before the core product is called out as a drop-off risk (teardown, ScreensDesign above). Fake "analysing your
   answers…" screens are a labour-illusion trick ([Built for Mars](https://builtformars.com/tooltips/the-labour-illusion));
   only 9 of ~751 apps use them ([Lazyweb](https://www.lazyweb.com/research/building-your-plan-loading-screen-prevalence)).
   Our plan is computed in one request: show a `Skeleton` only while it actually loads.

## 2. Diagnostic runner (one question per screen)

1. **Header = place, not percentage.** «Блок 2 из 5 · Математика 2» + a thin bar for *this block only* ("7 / 10").
   Per-block bars restart at zero and fill quickly (fast-then-slow perception, rule 3). Never a global "14 %" at question 7.
2. **No right/wrong, and say so once.** Before question 1 of each block, one muted line: «Здесь не показываем, верно ли —
   разбор будет после блока». Bluebook/College Board practice reports right/wrong only at the end
   ([My Practice](https://satsuite.collegeboard.org/practice/my-practice-101)). After answering, the option shows
   *selected* (brand border + check), never green/red.
3. **«Не знаю» is a real option.** A secondary text button under the options: «Не знаю — дальше». Guessing pollutes a
   2-item estimate; Speak's guidance warns about over- or under-stating level (teardown,
   [lingtuitive](https://lingtuitive.com/blog/speak-review)). Record it as unanswered; the plan shows it as «не знаю», not «ошибка».
4. **«Сохранить и выйти» always visible, and true.** Top-right text button (not an icon), autosave per answer with the
   existing "сохранено / нет сети, повторим" states. Bluebook practice tests can pause and resume for 90 days
   ([Build your study plan](https://satsuite.collegeboard.org/practice/build-your-study-plan)). Exit lands on «Сегодня»
   where the nudge card already says «Блок 2: осталось 6 вопросов».
5. **Answer rows are the target.** Full-width option rows ≥ 48 px, 16 px text, whole row tappable; «Далее» pinned at the
   bottom with page padding equal to its height (mobile review §3.3–3.4). Passage questions: passage first with a
   sticky «К вопросу ↓» chip at 375; two columns from 1024.
6. **No timer per question.** Show elapsed only in the block-end sheet, as information. The diagnostic is not the ORT
   timed run (ORT rules stay in mocks). Timers raise anxiety and push guessing.

## 3. Block break (the block-end `Sheet`)

1. **Close the block as a finished thing.** Title «Блок 2 готов», one fact line «10 вопросов · 9 мин». No score yet: a
   per-block score from 10 items invites over-reading. Khan's results summary is "which skills leveled up / down / stayed"
   ([mastery levels](https://support.khanacademy.org/hc/en-us/articles/115002552631)); our equivalent comes on the plan.
2. **Two buttons, one filled.** Primary «Дальше: Аналогии · ≈ 8 мин»; secondary «Закончить сейчас → мой план». Name the
   next part and its minutes, not "Continue". Optional third: link «Разбор ответов» (opens `/attempts/{id}/review`).
3. **Remaining time, honestly.** «Осталось 3 блока · ≈ 26 мин». Use measured minutes when we have them (`minutes_source:
   measured`) and keep the `≈`.
4. **Encourage effort, not results.** Copy rotates between 3 calm lines tied to what is true («Ещё один блок — и план
   станет точнее», «Половина пройдена», «Можно продолжить завтра — ничего не потеряется»). No "Отлично!" when we have not
   checked answers (that would be a lie in no-feedback mode). Учи.ру praises effort, never grades in diagnostics
   ([mel.fm/Учи.ру](https://mel.fm/blog/uchi-ru/37095-neprosto-pyat-kakiye-otmetki-nuzhny-vshkole-inuzhnyli)).
5. **The mascot, if used, is small and silent.** `Mascot.tsx` exists; ≤ 64 px, no animation on slow devices
   (`prefers-reduced-motion`), never sad.

## 4. Plan result (`/courses/{exam}/plan`)

1. **Top: one sentence + one button.** «Начни с модуля «Дроби» — здесь больше всего ошибок» + primary «Открыть урок 1».
   Everything else is below the fold. Speak/Duolingo pattern: one marked next step (rule 5). PrepScholar and Khan both
   turn the diagnostic into "what to practise next", not a report first
   ([PrepScholar](https://www.prepscholar.com/sat/s/how-it-works)).
2. **Parts as rows with counts and a word, not a chart.** «Математика 1 · 6 из 10 · смешанно». Unmeasured part:
   «не измерено» + link «пройти блок · ≈ 8 мин» (the row *is* the nudge). College Board shows bands per domain
   ([Knowledge and Skills](https://satsuite.collegeboard.org/help-center/what-knowledge-and-skills-report)); we show raw
   counts (honest) plus the band word from `plan.band.*`.
3. **An honesty line, once.** Under the part rows, meta text: «Это оценка по 50 вопросам, а не балл ОРТ. Каждый урок и
   пробник уточняют план». No predicted ORT score from the diagnostic (`noScore`); a score prediction belongs to full mocks.
4. **Three collapsible lists, ordered by action.** «С чего начать» (open; module title, ≤ 3 weak-topic chips, first
   lesson link), «Скорее знаешь» (open; each row has secondary «Проверить: обзор 15 вопросов»), «Уже знаешь» (folded,
   count in the header). Duolingo's "Jump here" lets you skip only after a short test you pass
   ([lingoly](https://lingoly.io/duolingo-jump-here/)); Khan's Course Challenge moves skills up only on correct answers.
   So «Скорее знаешь» never hides a module by itself; the student confirms by a review quiz or by the explicit mark
   «Я это знаю» (with undo «Вернуть в план»).
5. **The time line.** «До ОРТ 21 неделя · по 3 ч в неделю хватает на план» or, when it does not fit, «Не хватает ≈ 12 ч.
   Добавь 1 ч в неделю или начни с «С чего начать» — остальное по возможности». Never red alarm; amber icon + text.
   Magoosh's advice is the same trade-off (longer timeline or more hours). Edit links for date and hours inline.
6. **Пробник later, not now.** One link at the bottom: «Через 2–3 недели — пробный ОРТ, он уточнит план». College Board
   recommends a full practice test first and then again after ≥ 2 weeks of targeted work
   ([Build your study plan](https://satsuite.collegeboard.org/practice/build-your-study-plan)).

## 5. «Сегодня»: next-step card and the diagnostic nudge

1. **«Далее» stays the only primary card.** The nudge is a secondary card *below* it, tinted (`bg-sky-50`), one line +
   link: «Диагностика: осталось 3 блока · ≈ 26 мин» → «Продолжить блок 3». If no block has been started at all, the
   nudge replaces nothing; the «Далее» card itself becomes «Начать блок 1 · ≈ 10 мин».
2. **Size the next step by time.** College Board sorts practice by session length ("15 minutes or less, 15–60, over an
   hour"; [Build your study plan](https://satsuite.collegeboard.org/practice/build-your-study-plan)). Card meta: «≈ 12 мин».
3. **Greeting names the reason, not a streak.** «Слабая тема: дроби. Сегодня — урок 1 из модуля». One line, plain.
4. **Nudge decays.** Show it while blocks remain, for at most 14 days after the last diagnostic activity; then only
   the «не измерено · пройти блок» rows on the plan and «Прогресс» remain (`plan.nudge` flag). Duolingo's guilt notifications ("You made Duo sad") are widely criticised and can drive users
   away ([Decision Lab](https://thedecisionlab.com/fr-CA/insights/consumer-insights/streak-creep-the-perils-of-too-much-gamification),
   [deceptive.design](https://deceptive.design/articles/teaching-or-manipulating-on-the-adoption-of-bright-and-deceptive-patterns-by-duolingo)).
   Close «×» on the nudge hides it for 7 days (localStorage, try/catch).

## 6. «Путь»: marks and folded units

1. **Mark = small text chip, left of the module meta.** «Начни здесь» (brand), «Повторить» (amber), «Скорее знаешь»
   (slate outline), «Знаешь» (slate). Text always, colour second (a11y rule). Gold is reserved for achievements.
2. **Fold known modules per stage into one row.** «Уже знаешь: 4 модуля · Показать». Duolingo marks completed levels
   gold but keeps them tappable ([Duolingo blog](https://blog.duolingo.com/new-duolingo-home-screen-design/)); folding
   keeps the path short at 375 px without deleting anything.
3. **"You are here" anchor.** The «Начни здесь» module auto-scrolls into view on open; a floating «К текущему» button
   appears when scrolled away (Duolingo's floating arrow, same source).
4. **Optional modules muted at the end of a stage** with the meta «по желанию», not hidden.
5. **Why-tooltip as text, not hover.** Tap the chip → small `Sheet`: «Отмечено по диагностике: 2 из 2 верно в теме
   «Проценты». Пройди обзор, чтобы проверить» + «Вернуть в план». (No hover-only UI.)

## 7. «Прогресс»: topics

1. **Per part, a list of topics with 0–5 dots + band word**: «Дроби ●●○○○ слабо». Dots = evidence count, not mastery %,
   so 2 answers show 2 dots and the student *sees* how little we know. Khan shows named levels per skill and keeps
   "Not started" visible ([mastery levels](https://support.khanacademy.org/hc/en-us/articles/115002552631)).
2. **"Not measured" is a state, not a zero.** Grey text «ещё не измерено», no empty bar. Sort: weak, mixed, unknown,
   strong; strong collapsed.
3. **Change over time in words.** When a topic moves band: «Дроби: было «слабо», стало «смешанно»» in a short list
   «Что изменилось за неделю» (max 3 rows). This is Khan's "leveled up / down / same" summary without points.
4. **Retake only when allowed**, as a link with its condition: «Пройти диагностику заново — доступно с 15 января».

## 8. Teacher: student plan summary (person page)

1. **Same data, denser.** A 5-row part table (part, correct/answered, band) + marks count («Начни здесь 3 · Знает 6 ·
   Отмечено учеником 2»). Учи.ру shows teachers per-section results right after the work
   ([Учи.ру methodical PDF](https://sh-ryabinkovskaya-r66.gosweb.gosuslugi.ru/netcat_files/30/50/Servisy_Uchi.ru_dlya_uchitelya_1_.pdf)).
2. **Show the student's overrides explicitly** (who marked «Знаю», when): the teacher's main question is "did they skip
   honestly".
3. **Diagnostic status with dates**: «Блоки 1–3 пройдены 2 дек, 4–5 не начаты».
4. **No class heatmap in v1** (design Q6); `Heatmap.tsx` exists, keep it for later.

## 9. Avoid (all screens)

- **Fake precision**: no "73 % mastery of Дроби" from 2 answers; no predicted ORT score from the diagnostic; no decimals.
- **Fake work**: no "Анализируем твои ответы…" spinner with a timer; no confetti or "Отлично!" in no-feedback mode.
- **Guilt and fear**: no streak-loss warnings, sad mascot, red "Ты отстаёшь!", countdown in red to the exam date.
- **Forced flow**: no onboarding that cannot be skipped; no sign-up or paywall between onboarding and block 1;
  no auto-hiding of modules without the student's confirmation.
- **Overwhelming dashboards**: no radar/spider charts, no per-topic bar grid on «Сегодня», no more than one filled
  button per screen, no 3+ cards competing above the fold at 375 px.
- **Choice overload at 375 px**: ≤ 4 chips per row, ≤ 2 actions in a sheet, lists > 5 rows collapsed with a count.
- **Inconsistent words**: one glossary (§11): «блок», «диагностика», «план», «модуль», «урок», «пробный ОРТ».

## 10. Gamification: what we skip and why

| Skip | Why |
|---|---|
| Streaks, streak freeze, leagues, XP for the diagnostic | Rewards opening the app, not accuracy; streak-saving crowds out real study for teens ([ScreenWise](https://screenwiseapp.com/guides/duolingo-and-the-streak-obsession)); exam product must stay calm (UX_GUIDELINES §2). |
| Hearts/lives | Punishes wrong answers, which the diagnostic needs to see. |
| Push "you made X sad" reminders | Criticised as guilt-based (§5.4 sources). |
| Points per diagnostic block | Would make students rush or guess. |
| **Keep**: «N из 5 блоков» completion, «Блок готов» close, band-change line on «Прогресс», gold only for real achievements (golden certificate, finished mock). | Honest, small, does not delay the next action. |

## 11. Microcopy (ru, «ты», calm; keys from C.7 where they exist)

| Place | ru |
|---|---|
| onboarding.title | Составим план к ОРТ |
| onboarding.when / whenHint | Когда экзамен? · Обычно в мае. Поправь, если у тебя иначе |
| onboarding.hours | Сколько времени в неделю готов уделять? |
| onboarding.diagTitle | Сначала короткая диагностика |
| onboarding.diagLine | 5 блоков по 8–12 минут. Можно частями — всё сохраняется |
| onboarding.startBlock | Начать блок 1 · ≈ 10 мин |
| onboarding.skip | Пропустить — начну с первого урока |
| runner intro line | Здесь не показываем, верно ли. Разбор — после блока |
| runner «не знаю» | Не знаю — дальше |
| diag.saveExit | Сохранить и выйти |
| block-end title / line | Блок 2 готов · Ещё один блок — и план станет точнее |
| diag.continueNext / finishNow | Дальше: Аналогии · ≈ 8 мин · Закончить сейчас и посмотреть план |
| diag.remaining | Осталось 3 блока · ≈ 26 мин |
| result.startHere | С чего начать |
| result.likelyKnown / review15 | Скорее знаешь · Проверить: обзор из 15 вопросов |
| result.known / restore | Уже знаешь · Вернуть в план |
| result.honesty | Это оценка по 50 вопросам, а не балл ОРТ. Уроки и пробники её уточняют |
| result.timeFits / timeNoFit | Времени хватает на весь план · Не хватает ≈ 12 ч. Добавь час в неделю или начни с главного |
| today.nudge | Диагностика: осталось 2 блока · ≈ 18 мин |
| band words | не измерено · слабо · смешанно · скорее знаешь · скорее нет · уверенно (C.7) |
| teacher | Отмечено учеником как «знаю»: 2 модуля |

Avoid in ru: «Отлично!» before checking, «Ты отстаёшь», «Осталось всего!», «Срочно», «Ваш» (use «твой»),
«уровень владения», «результат анализа», «алгоритм подобрал».

## 12. 375 px checklist (Tailwind)

- Page: `px-4`, sections `space-y-4`, one surface level (no card in card; inner groups `bg-slate-50 p-3 rounded-lg`).
- Chips: `min-h-11 px-3 rounded-full text-[15px]`, `flex flex-wrap gap-2`; 4 hour chips fit 2 × 2 at 360 px in ky.
- Date input `text-base` (16 px, avoids iOS zoom), native `<input type="date">` (no date-picker library).
- Runner: options `min-h-12 w-full text-base p-3`, sticky bottom bar `pb-[env(safe-area-inset-bottom)]`, page
  `pb-24`; header 56 px with «Сохранить и выйти» as text (ky label can wrap to 2 lines: allow it, no truncation).
- Progress bar `h-1.5` with `aria-valuenow` and visible «7 / 10» text; region `aria-live="polite"`.
- Block-end: existing `Sheet` from the bottom, buttons stacked full width, primary first.
- Plan lists: native `<details>/<summary>` with a count in the summary (no accordion library), ≥ 44 px summary row.
- Weak-topic chips: max 3 per module row, then «+2»; chip text never truncated mid-word.
- Speed: no KaTeX on onboarding/plan pages; load KaTeX only in the runner; skeletons in final layout (CLS ≤ 0.1).

## Sources (accessed 2026-12-08; others are linked inline above)

Khan [digital SAT courses](https://support.khanacademy.org/hc/en-us/articles/23298985511821); Quizlet
[study path](https://help.quizlet.com/hc/en-ca/articles/360048314692-Setting-up-a-study-path); Elevate
[quiz onboarding](https://screensdesign.com/articles/quiz-onboarding-examples/). CIS/KZ (thin):
[Умскул](https://dtf.ru/id2190357/3671611-umsakul-obzor-onlajn-shkoly), [Фоксфорд](https://apps.apple.com/ru/app/1667476549),
[Учи.ру](https://www.m24.ru/news/20032026/884425), [ЕНТ app](https://apps.apple.com/us/app/id6461865840),
[НЦТ РК trial test](https://www.gov.kz/memleket/entities/edu/press/news/details/359575?lang=ru).
