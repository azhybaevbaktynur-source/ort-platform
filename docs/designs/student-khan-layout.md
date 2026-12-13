# Student area with a top bar and a course grid (Khan-style layout)

Status: approved (owner 2026-12-14: logo B1 «Чистый», palette «Ледник + акценты» with Beetle/Fox for Аналогии/Грамматика, Inter, Khan-style content icons)

Mockups: https://claude.ai/artifact/EryMihQpPV6sN1DsKpoLaU (private to the owner; copy `docs/screens/student-redesign-2026-12/mockups.html`; one page, views `#logo`, `#icons`, `#explore`, `#course`, each screen at 1440 and
375 px, ru). Owner decision: `docs/rules/PRODUCT_DECISIONS.md`, section «Owner 2026-12-13: speed, teacher lesson
rows, Khan-style student area, icons and logo». Order: speed, then the teacher outline, then this.

## 1. Goal

- Give the student the whole width. The fixed 264 px teal sidebar of 2026-11-07 goes; one slim top bar replaces it.
- Make the course page answer «where am I and what is next» at a glance: a scrolling list of parts and modules on
  the left, and one row of squares per module (one square per lesson, a star for the module review) on the right.
- Give the product its own visual language: a real logo (the graduation cap goes), coloured subject badges and
  content-type icons in the Sky / teal + gold palette. Lucide stays for buttons and menus.
- Take Khan Academy's structure only. The names, art, colours and mastery model are ours.

## 2. Layout

### 2.1 Top bar (every student page, replaces the sidebar and the phone bottom bar outside a course)

| Width | Content |
|---|---|
| ≥ 1024 px | 64 px, white: logo + wordmark → `/home` · **«Обзор»** dropdown · search field (max 420 px) · language switcher (the one per page, UI_CONTRACT §8.2) · Pro pill · avatar menu (account, other areas, install, getting started, sign out) |
| 640–1023 px | the same row; the search field shrinks to an icon from 768 px down |
| < 640 px | 56 px: logo mark · search icon · avatar. The search icon opens a sheet with the search field and the «Обзор» catalog under it. Language moves into the avatar menu (still one switcher per page) |

**«Обзор» dropdown:** the catalog grouped by exam family (ОРТ, Олимпиады, НЦТ; data: `exam.family.*` and the
catalog's exam grouping). Each course: display title, one meta line, «Вы учитесь» tag if enrolled. Families without
courses are hidden (UI_CONTRACT §5.2); «Скоро» rows in the mockup are placeholders to show the layout. Footer: «Весь
каталог →» (`/courses/catalog`) and «Войти по коду».

### 2.2 Home `/home`

Greeting, one «Продолжить» card (the last place, `lastPlace.ts` + server fallback, as today), «Мои курсы» cards
(subject badges, progress bar, a tiny strip with one dot per module), «Экзамены в каталоге» tiles. The course card keeps what the hub shows
today (countdown to the exam, last mock score, `ExamHubCards.tsx`), plus «К выполнению» and a small footer (help, about,
contacts, documents).

### 2.3 Course page, tab «Уроки»

| Width | Layout |
|---|---|
| ≥ 1024 px | two columns: **course menu** 312 px (course title, «28 модулей · 193 урока», then each part with its badge and module count, its modules as numbered links with a done tick / current dot / lock) and **main** (crumb, course title, the five text tabs, summary «Пройдено N%» + bar + «X из 193 уроков · Y из 28 модулей», legend, then per part a heading and one row per module). The menu scrolls with the page (not sticky); a menu link scrolls to its module row |
| 640–1023 px | the menu becomes the «Модули» button + sheet (as on phones); text tabs stay |
| < 640 px | course header (title, bar, «Модули» button that names the current module), legend, module cards (title, squares, meta); the menu is a left slide-out sheet; the five tabs are a fixed bottom icon row with 12 px labels (UI_CONTRACT §4) |

**Module row:** «Модуль N» (the UI prints the number, UI_CONTRACT §3.3) + one status chip at most («Пройден», «Слабая
тема»), title, «d из t уроков · duration», then the squares. One square per lesson in studio order (attached video and
check are part of their lesson, never squares of their own: the one lesson rule), a thin divider, a star square for
the module review («Обзор модуля»). Hover / focus / tap on a square shows the lesson title, minutes, «проверка», state.

**«Дальше для вас»:** the module that holds the next lesson is highlighted **in place** (border, light fill) and grows a
footer: eyebrow, «Урок 3 · Обратная пропорциональность», content-type icons with minutes (видео 9 мин · текст 4 мин ·
проверка, 6 вопросов) and one «Продолжить урок» button. The next square gets a ring. Nothing is reordered (§2.1).

**Pro:** locked modules show lock squares; one gold line «Ещё 3 модуля математики открываются в Pro» sits above the first
locked module only (UI_CONTRACT §2.3).

**Other tabs** (Сегодня, Тесты, Повторение, Прогресс) keep their current content in the new frame, full width, no course
menu. Lesson pages show the course menu on desktop so a student can jump between modules.

## 3. Components

- `StudentTopBar` (new): logo, `ExploreMenu` (dropdown on desktop, sheet section on phones), `SearchField`, the
  existing language switcher, `AccessPill`, account menu (moved from the sidebar's bottom block).
- `CourseMenu` (new): parts → modules, reads the same `GET /courses/{id}/modules` payload the page already loads; used
  inline on desktop and inside `Sheet` on phones.
- `ModuleGridRow` + `LessonSquare` + `SquareTip` (new): replace the expanded module list in Уроки; the row expands into
  the existing lesson list on click (keeps today's lesson rows for detail, chips and minutes).
- `SubjectBadge`, `ContentTypeIcon` (new, inline SVG on a 24 px grid, 2 px stroke; tokens per subject and type).
- `Logo` (new SVG) + favicon / PWA icons regenerated by `scripts/pwa_icons.mjs` from the chosen mark.
- Kept: `TabBar` (moves into the course for phones), `Sheet`, `GoldPill`, `QuestionView`, the player (no frame).

## 4. What changes vs today

| Area | Today | Proposed |
|---|---|---|
| Global frame | `StudentShell` (`frontend/src/components/lms/student/StudentShell.tsx`): 264 px teal sidebar from 1024 px (comment :28–37, `STUDENT_FRAME` `lg:pl-[264px]` :43); phone top bar + bottom bar Главная · Продолжить · Каталог · Ещё (`StudentTabBar` :366–392; student-ia.md §2.1) | `StudentTopBar` everywhere; no sidebar; no global bottom bar on phones. «Мои курсы» rows move to `/home` and the «Обзор» menu («Вы учитесь»); «Продолжить» is the home card; «Ещё» items go to the avatar menu |
| Catalog entry | sidebar «Каталог», catalog page | «Обзор» dropdown + the same catalog page («Весь каталог») |
| Routes | `/[lang]/home`, `/[lang]/courses/catalog`, `/[lang]/courses/{id}` (+ `/path`, `/tests`, `/progress`, `/saved`) | same pages; `/path` becomes `/lessons` with `/path` redirecting (Session B); `/saved` is the Повторение tab again |
| Course tabs | `examTabs.ts`: Сегодня · Путь · Тесты · Прогресс | Сегодня · Уроки · Тесты · Повторение · Прогресс (UI_CONTRACT §4, already approved, not yet built) |
| Part chips (Мой план, Математика, …) above the path | filter chips | the course menu's part groups replace them as navigation; «Мой план» marks stay as marks on rows («Начните здесь», «Слабая тема») |
| Module body | expanded lesson rows | grid row first; click expands into today's lesson rows |
| Logo | lucide graduation cap on blue (`frontend/public/icons/icon.svg`) | one of four options (owner picks) |

No backend change is needed for the layout. The grid needs one new per-lesson field (`started`, §7 Q4) and the
check percentage that already exists.

## 5. Slices (each deploys alone)

1. **Session B first** (already approved, waiting): tabs «Сегодня · Уроки · Тесты · Повторение · Прогресс», `/path` →
   `/lessons` redirect, strings «Путь» → «Уроки» (10 ru keys + ky «Жол», en «Path»), no-reorder plan marks.
2. **Logo + icons:** chosen mark → `icon.svg`, favicon, PWA PNGs; `SubjectBadge`, `ContentTypeIcon`; use them on
   existing screens (module rows, Тесты cards, Прогресс parts). No layout change.
3. **Top bar:** `StudentTopBar` + `ExploreMenu` + search (courses first, over the catalog data; lessons and tests later);
   remove the sidebar and the phone bottom bar; move account, Pro, install, getting started. ORT player untouched.
4. **Course grid:** `CourseMenu`, `ModuleGridRow`, squares + tip, «Дальше для вас» in place, legend; phone sheet and
   bottom icon tabs. Backend: `started` per lesson (from `item_progress.viewed` / `video_done`) if Q4 says yes.
5. **Home:** new home layout (continue card, course cards, exam tiles); the hub's course list moves here.

Gates per slice: tsc, i18n parity, full backend suite if the backend changes, ORT browser suite (player and exam rules
unchanged), UX check at 375 / 1440 / 1920 ru (AGENTS.md rule 10), production journey with the test account (§7.3).

## 6. Contract check (UI_CONTRACT)

| Rule | Effect |
|---|---|
| §2.1 studio order | kept: rows and squares follow studio order; the highlight is in place |
| §2.2 one «Начните здесь» | kept as a mark; «Дальше для вас» must point to the same module when a plan exists (Q5) |
| §2.3 locked | one Pro line above the first locked module; «Дальше» never points to a locked lesson |
| §3.1 display titles | squares' tips and menu use display titles only; numbers printed by the UI |
| §3.4 one name per thing | **touched:** «Дальше для вас» is a new name next to «Далее» (Сегодня) and «Начните здесь» (Q5) |
| §4 tabs | kept as written; icon row below 640 px moves to the bottom of the screen inside a course (Q6) |
| §5 helper texts | the legend replaces explanations; empty families hidden; no sentence under the grid |
| §6 one place per fact | home keeps today's hub facts (countdown, last mock score) without a mock start button; forecast and per-part accuracy stay in Прогресс |
| §7 live data | depends on: lesson rows per module (one lesson rule), `subject` per module, check scores, module reviews at the end of modules; report production counts before «done» |
| §8.2 one language switcher | top bar on desktop, avatar menu on phones |

## 7. Owner questions (earlier decisions this design changes)

1. **Drop the 2026-11-07 sidebar shell?** (Student UI redesign `docs/archive/2026-11-13_STUDENT_UI_DESIGN.md`, student-ia
   §2.1 v3: sidebar Главная · Каталог · Мои курсы; phone bottom bar Главная · Продолжить · Каталог · Ещё, V6.) Proposal:
   yes, top bar everywhere; «Мои курсы» live on `/home` and in «Обзор»; no global bottom bar on phones.
2. **Tab names.** UI_CONTRACT §4 (owner 2026-12-08, `PRODUCT_DECISIONS.md:1159`: «Путь» renamed back to «Уроки»,
   «Повторение» its own tab, reverses EXAM_SPACE Q9/Q10) says «Сегодня · Уроки · Тесты · Повторение · Прогресс».
   Production shows «Сегодня · Путь · Тесты · Прогресс» because the rename is part of **Session B, not built yet**
   (`docs/state/HANDOFF_NEXT_AGENT.md:59`, `docs/state/CONSISTENCY_AUDIT_2026-12.md:593`). The code still carries the
   older EXAM_SPACE Q10 names (`docs/designs/exam-space.md:347`): `frontend/src/lib/lms/examTabs.ts:11` (`ExamTabKey =
   "today" | "path" | "tests" | "progress"`), `:29` (`EXAM_TAB_ORDER`), `:31` (`/path`), labels
   `frontend/src/lib/i18n/ru.json:8120` (`exam.tabs.path: "Путь"`). Mockups use the contract names. Confirm, and build
   Session B before or with slice 4?
3. **Where does the hub `/home` go?** Proposal: it stays as the logo target and the page after sign-in, with the
   continue card and the course cards that leave the sidebar. Alternative: send a student with one course straight to
   that course's Сегодня and keep `/home` only for 2+ courses.
4. **Square semantics vs our data.** Khan's five mastery levels come from skill practice; we have no per-skill mastery.
   What the backend has per lesson row: `done` (met requirement, or viewed when there is none:
   `backend/app/lms/exam_prep/space.py:531-539` `_lesson_done`; `ItemStudentOut.done/locked/locked_reason`
   `backend/app/lms/modules/schemas.py:407-421`), `lesson.video_done` (`schemas.py:390-392`), the attached check's
   `state none|done` and `points/points_possible` once released (`LessonCheckOut`, `schemas.py:380-386`; met states
   `modules/ids.py:39`), `viewed` events (`item_progress`, `modules/models.py:164-179`, `ids.py:26`). Per module:
   `state locked|unlocked|started|completed`, `access_locked`, `done/total` (`schemas.py:27`, `:425-447`); plan mark
   `start_here|normal|review_first|known|optional` (`exam_prep/space_schemas.py:138-142`); «up next» `ItemRefOut`
   (`schemas.py:460`, `:475`). Proposed squares: **Не начат** · **Начат** (viewed or video watched, lesson not done; needs
   a small `started` field) · **Пройден** · **Проверка на 85%+** (lesson done and check ≥ 85 %, the existing `acc.high`
   band) · **Закрыт** (Pro or module lock) · star = module review (done / not). Keep four levels, or drop
   «Проверка на 85%+» and show only Не начат / Начат / Пройден?
5. **One name for «next».** «Дальше для вас» (Khan's «Up next») would be a third name beside «Далее» (Сегодня, `exam.next`)
   and «Начните здесь» (plan, UI_CONTRACT §2.2). Proposal: use «Далее» on the highlighted row and keep «Начните здесь» as
   the plan chip, both pointing at the same module (§2.2 rule).
6. **Phone tab position.** UI_CONTRACT §4 fixes the icon row below 640 px but not where. Proposal: a fixed bottom row
   inside a course (thumb reach), replacing the global bottom bar. OK?
7. **Part chips.** Retire the «Мой план / Математика / …» filter chips in favour of the course menu groups? Note: modules
   carry one subject `math` for both ORT math parts (`backend/app/lms/taxonomy/profiles/ort.py:31-32`), so the menu shows
   one «Математика» group; the two math icons (Сравнение, Задачи) appear where parts are shown (Прогресс, mock sections).
8. **Logo:** pick A Түндүк, B Китеп-Тоо, C Шаги or D Орбита (round 1). Answered: B family, round 2 below.

### Answers (owner, round 1, 2026-12-13)

- **Q1 yes:** top bar everywhere; the 2026-11-07 sidebar shell and the global phone bottom bar go.
- **Q3:** `/home` stays (logo target, page after sign-in, continue card + course cards).
- **Q6 yes:** inside a course on phones the five tabs are a fixed bottom icon row with 12 px labels.
- **Q4 (left to the agent; agent chose):** 4 lesson states, Не начат · Начат · Пройден · Проверка на 85%+, plus
  Закрыт (Pro / module lock) and the star for the module review. «Начат» needs the small per-lesson `started` field
  (slice 4).
- **Q8:** the B family («Китеп-Тоо»). Round 2 in progress: B1 symmetric book-mountains, B2 the mascot's head (snow
  leopard in a kalpak) in place of the sun, B3 ak-kalpak between the peaks, B4 the book as the leopard's face (ears =
  peaks, page lines = whiskers, kalpak between the ears). Agent's pick was B4; **owner chose B1** (round 3). Every option is
  mirror-symmetric by construction (left half drawn, right half `matrix(-1 0 0 1 512 0)`).
- **Colours (owner: «нужны лучшие градиенты»):** three directions in the mockup's «Цвета» view, generated in OKLCH
  (multi-stop, no grey middle; white on every subject badge ≥ 5:1, gold-deep ≥ 4.7:1): **Ледник** (ice blue → Issyk-Kul
  teal), **Сумерки** (indigo → violet → coral), **Луг** (green → emerald → deep teal), each + gold. Owner chose
  **Ледник**, then asked for a brighter version (round 3). The whole mockup switches between them. On build, the chosen
  direction replaces the `.student-theme` variables in `frontend/src/styles/globals.css` and the gradient tokens.
- Still open: Q2 (build Session B before or with slice 4), Q5 (one name for «next»), Q7 (retire part chips).

### Answers (owner, round 3, 2026-12-13/14)

- **Logo: B1 «Китеп-Тоо»** (replaced in round 4: too close to Khan Academy; symmetric book-mountains, snow line, gold sun on the axis). Final asset: `logo-b1.svg`
  (one file, tile gradient, sheen and shade inside, 512 viewBox). Favicon 16/32 and PWA PNGs are rendered from it by
  `frontend/scripts/pwa_icons.mjs` when built. B2–B4 stay in the mockup under «Другие варианты».
- **Palette: «Ледник», brighter** (owner: more light). Logo tile #5cd0ea → #1a7acb (no navy end); page tint
  oklch(0.985 0.010 220); primary #0081d3, buttons #0078c9 (white text 4.6:1); continue card #13559b → #0079bd (white
  text ≥ 4.7:1). The round-2 «Ледник» stays in the mockup as «было»; Сумерки and Луг under «Другие направления».

### Answers (owner, round 4, 2026-12-14)

- **B1 looks like a copy of Khan Academy's mark** (light figure, round head over a curved body, on a coloured tile).
  Replaced by four new one-colour concepts (§8.6); B1 kept under «Было» in the mockup. Agent's pick: **1 «Тоо-B»**,
  runner-up 3 «Ойму».
- **Icon colours:** round-3 set withdrawn; three systems A / B / C (§8.1), default A.
- **Fonts:** keep Inter (§8.2).

### Answers (owner, round 5, 2026-12-14)

- **Logo = the letter «B»** for BilimSpace; no pictogram or story. «B1 was good, only too close to Khan.» Round-4
  concepts withdrawn (kept under «Было»). Six B monograms × six colour treatments (§8.7). Agent's pick was «Шаг»
  on the theme gradient tile (superseded in round 6).
- **Colours: adopt proven platforms.** Four themes built from published palettes plus «Ледник» for comparison (§8.8).
  One theme switch recolours everything (icons, buttons, squares, continue card, logo tile). Agent's pick was «как
  Khan» (superseded in round 6: one palette). Only colours are adopted, never logos, mascots or names.
- **Font:** Inter (unchanged).

### Answers (owner, round 6, 2026-12-14)

- **Logo: back to B1 «Китеп-Тоо», without the sun** (the circle over the book made it read like Khan). Round-5 B
  monograms and round-4 concepts withdrawn (kept under «Было» in the mockup). Four sunless variants (§8.9); agent's
  pick was «Крупный»; **the owner chose «Чистый»** (page lines and a light snow line).
  Final asset `logo-b1.svg` (one file, gradient, sheen and shade inside); used in every top bar of the mockup.
- **One palette:** «Ледник», brighter, stays the brand (tile, buttons, page). Subject accents follow Duolingo without
  green (§8.10). The theme switch is gone; round-5 themes only under «Другие темы» in the Цвета view.
- **Content types like Khan Academy:** monochrome outlined squares in the text colour, identical in every row (lesson
  or text = page, video = play triangle, check or exercise = pencil, mock = stopwatch, module review = star,
  Повторение = arrows). Colour only for subjects (solid circles) and states.
- **Dark mode:** the soft tints of rounds 3–5 mixed with the dark surface and looked muddy. Subjects are now solid
  circles (same in both themes), content types take the text colour of the surface; the Иконки view shows a light and a
  dark panel side by side.

- **Final (owner, 2026-12-14):** logo **B1 «Чистый»** (`logo-b1.svg`, rewritten); palette «Ледник + акценты» with
  **Аналогии = Beetle #CE82FF** and **Грамматика = Fox #FF9600** (replacing pink and red, which did not sit with
  «Ледник»).

## 8. Round 3–6 details

### 8.1 Icon colours (round 4: three systems, default A)

Round 3's muted set (brown reading, plum grammar) read as muddy next to the bright «Ледник»; it is withdrawn. Three
systems are shown side by side on the same 7 subject and 9 type icons, each in a module row and the course menu, each
with a deuteranopia row (Machado 2009 via an SVG filter). A page switch «Значки A · B · C» recolours the whole mockup.

| System | Idea | Closest pair, normal / deuteranopia (ΔE OKLab × 100) | Glyph on its tint |
|---|---|---|---|
| **A Холодная семья** (agent's pick, default) | only «Ледник» hues: sky, cyan, teal, indigo, blue-violet at different lightness; one warm gold for mocks and module reviews; «пройдено» calm green-teal | subjects 8.8 / 7.9 | ≥ 3.0 : 1 |
| B Свежая пастель | sky, mint, lilac, peach, rose; light tint (24 % in OKLCH) + mid-tone glyph; no browns | subjects 14.1 / 5.4 | ≥ 2.8 : 1 |
| C Дуотон | white tile, thin brand ring, glyph in two tones of brand blue; gold and green kept for mock / done | colour does not separate subjects; the drawings do | brand blue on white |

Colour is never the only cue: every subject and type has its own drawing. Values: A and B are generated in OKLCH
(see the mockup's `[data-ic]` token blocks); C reuses the palette's `--p-sky600 / --p-sky100 / --p-sky300`.

### 8.2 Fonts

- **Decision (owner 2026-12-14): the font stays Inter.** Round 3 compared Onest, Golos Text, Inter, IBM Plex Sans and
  Nunito Sans; the owner saw no real difference. The mockup is set in Inter everywhere (formulas in a serif math face).
- Today: student shell Inter (`frontend/src/lib/fonts.ts:13-18`, `--font-inter` → `font-sans` in
  `frontend/tailwind.config.ts`), lesson text Noto Sans (`fonts.ts` `noto`, `.page-body` in
  `frontend/src/styles/globals.css:155-176`), staff frames the system stack (`frontend/src/app/layout.tsx:46`).
  Inter carries Ң ң Ө ө Ү ү (checked in its cmap; `cyrillic-ext` subset).
- **Open question:** move lesson text from Noto Sans to Inter for one consistent font? (One font file less; Noto Sans
  was chosen in R6/C6 for long reading.)

### 8.3 Phone sizes (owner: «слишком огромно»)

| Element | Production today | Proposed |
|---|---|---|
| Top bar | 56 px (`StudentShell.tsx:340` `h-14`) | 48 px; logo 28, icons 20, avatar 30 |
| Bottom bar | 56 px row + 72 px reserved (`TabBar.tsx:32`, `:42`) | 56 px, only inside a course; icons 20, labels 12 (UI_CONTRACT §4) |
| Page title | 22/28 (`globals.css:56` `--fs-title`) | 18/24 |
| Section heading | 18/24 (`globals.css:58`) | 15/20 |
| UI text (buttons, rows, tabs) | 15/20 (`globals.css:60` `--fs-ui`) | 13.5–14 |
| Meta lines | 13/18 | 11.5–12 |
| Reading text, inputs | 16 | 16 (kept; inputs never below 16 px: iOS zoom) |
| Page gutter / card padding / section gap | 16 / 16 / 16 (`globals.css:61-63`) | 12 / 12 / 14 |
| Lesson squares | 20 (round-1 mockup) | 18, gap 5 |
| Mockup frame | 375 px at 100 % | shown at 80 % on screen |

### 8.4 Lesson reading view

- Today (`LessonView.tsx`, `.page-body`): Noto Sans 16 px phone / 18 px from 640 px, line-height 1.6, text column
  `--pb-col` 40 rem (≈ 65–70 Cyrillic characters at 18 px), figures and tables up to 45 rem, h2 24/20 px, h3 19.2/17 px,
  KaTeX 1.05 em, display math margin 0.75 em; desktop puts a 320 px module column on the right (`LessonView.tsx:412`).
- Proposed: same 40 rem column and 1.6 line-height; 18 px desktop / 16 px phone (font: Inter or today's Noto Sans, §8.2 open question); h2 24 px desktop,
  19 px phone; display math 1.35 em with 1.1 em above and 1.3 em below; figures 1.6 em apart with a 14 px caption;
  tables tabular figures; callouts (key / tip / trap) as tinted blocks with an icon label. The course menu moves to the
  left (current module expanded with its lessons) and replaces the right column; «Назад / Дальше» cards at the end.
  The video keeps our controls (captions, speed). The lesson check stays inline (≤ 10 questions) and uses the one
  `QuestionView` (UI_CONTRACT §1.1, §1.3); display titles only (§3.1).

### 8.5 Карта функций (nothing gets lost)

Built from the code (routes under `frontend/src/app/[lang]/`, `StudentShell.tsx`, `studentNav.ts`, `examTabs.ts`,
`courseTabs.ts`, lesson, player, account). Status: «на месте» = same place in the new frame; «переезжает» = new place;
«пробел закрыт» = today reachable only by a direct link, now has a place; «нет и сейчас» = does not exist today.
The staff header (teacher, organization, admin) stays as is.

| Раздел | Функция | Сейчас | Новое место | Статус |
|---|---|---|---|---|
| Рамка | Логотип → главная | бренд в боковой панели (`StudentShell.tsx`) | логотип в верхней строке | переезжает |
| Рамка | Главная | боковая панель, нижняя панель | логотип; «Главная» в меню профиля | переезжает |
| Рамка | Каталог | «Каталог» в панели, `/courses/catalog` | «Обзор» → «Весь каталог»; поиск | переезжает |
| Рамка | Мои экзамены и курсы (строки, кольцо прогресса, последняя вкладка) | группы панели, лист «Ещё» (`courseRows`) | главная «Мои курсы»; «Вы учитесь» в «Обзоре» | переезжает |
| Рамка | «Продолжить» (последнее место) | нижняя панель (`continueTarget`) | карточка «Продолжить» на главной; «Далее» в курсе | переезжает |
| Рамка | Pro | золотая плашка в панели → `/pro` | плашка Pro в верхней строке; меню профиля | переезжает |
| Рамка | Установить приложение | панель / «Ещё» (`PwaProvider`) | меню профиля | переезжает |
| Рамка | Другие разделы (Родитель) | панель / «Ещё» (`OtherAreas`) | меню профиля | переезжает |
| Рамка | Язык EN / KY / RU | лист аккаунта (`AccountPanel`) | кнопка в верхней строке; на телефоне в меню профиля | переезжает |
| Рамка | Аккаунт и конфиденциальность | лист аккаунта → `/privacy` | меню профиля | переезжает |
| Рамка | Выйти | лист аккаунта | меню профиля | переезжает |
| Рамка | Баннеры: приглашения, согласие, конфиденциальность, объявления платформы | под шапкой | под верхней строкой | на месте |
| Рамка | «Начало работы» (сейчас выключено) | `gettingStarted.tsx`, `enabled: false` | меню профиля, если включат | на месте |
| Рамка | Помощь, О нас, Контакты, Стать преподавателем | только публичный подвал | меню профиля «Помощь» + подвал ученика | пробел закрыт |
| Главная | Приветствие, серия дней | `StudentHub.tsx` | главная, под приветствием | на месте |
| Главная | Карточки экзаменов: отсчёт, последний пробный, «Далее» | `ExamHubCards.tsx` | карточка «Мои курсы» | на месте |
| Главная | Мои курсы по группам ОРТ · НЦТ · Другие | `CourseGroups.tsx`, `/home#courses` | главная «Мои курсы» | на месте |
| Главная | К выполнению, объявления курсов | `TodoList.tsx` | блок «К выполнению» | на месте |
| Главная | Заявка в преподаватели, статус заявок | `TeacherApplicationNotice.tsx` | главная | на месте |
| Каталог | Каталог: семейства, поиск, фильтры, вступить / заявка | `CatalogView.tsx` | «Обзор» по экзаменам + страница каталога | на месте |
| Каталог | Страница курса в каталоге, анкета | `CourseLanding.tsx`, `ApplyPage.tsx` | из каталога | на месте |
| Каталог | Войти по коду | шапка каталога, `/courses/join` | «Обзор» → «Войти по коду»; каталог | на месте |
| Каталог | Приглашения | баннер, `/invitations`, `/invite/[token]` | баннер под верхней строкой; письмо | на месте |
| Курс-экзамен | Сегодня: «Далее», пробный тест, прогноз, диагностика | `ExamToday.tsx` | вкладка «Сегодня» | на месте |
| Курс-экзамен | Путь: план, «Начните здесь», Pro | `ExamPath.tsx`, `/path` | вкладка «Уроки»: меню курса + сетка | переезжает |
| Курс-экзамен | Фильтр по предметам (чипы) | `ExamPath` `?subject=` | группы частей в меню курса | переезжает |
| Курс-экзамен | Мой план | `/plan`, ссылки только после диагностики | «Мой план» в меню курса | пробел закрыт |
| Курс-экзамен | Тесты: библиотека, тренировки | `TestsPage.tsx` | вкладка «Тесты» | на месте |
| Курс-экзамен | Прогресс: оценка, по частям, темы, история | `ExamProgress.tsx` | вкладка «Прогресс» | на месте |
| Курс-экзамен | Повторение: отмеченные, ошибки | Прогресс `#review` (`SavedPage.tsx`) | вкладка «Повторение» (UI_CONTRACT §4) | переезжает |
| Курс-экзамен | Онбординг и диагностика | `/start`, `/start/run` | без изменений | на месте |
| Курс-экзамен | Объявления, файлы, преподаватели курса | только по прямой ссылке | «Материалы курса» в меню курса | пробел закрыт |
| Курс-экзамен | Покинуть курс | Сегодня | низ меню курса | переезжает |
| Обычный курс | Обзор · Уроки · Тесты/Задания · Аналитика · Сохранённые | `CourseFrame.tsx` | те же вкладки в новой рамке; Уроки = сетка | на месте |
| Уроки и тесты | Урок: видео, текст, ссылки, файлы, назад / дальше | `LessonView.tsx` | вид «Урок»: меню курса слева, назад / дальше внизу | на месте |
| Уроки и тесты | Проверка в уроке (до 10 вопросов) | `InlineCheck.tsx` | в конце урока, та же карточка вопроса | на месте |
| Уроки и тесты | Лобби теста, мои попытки | `LobbyView.tsx`, `MyAttemptsPanel.tsx` | без изменений | на месте |
| Уроки и тесты | Плеер | `PlayerShell.tsx` | без изменений, без рамки | на месте |
| Уроки и тесты | Результат и разбор | `StudentResult.tsx` | без изменений | на месте |
| Уроки и тесты | Сдача задания | `StudentAssignmentView.tsx` | без изменений | на месте |
| Аккаунт | Pro, подарочный код | `/pro` | плашка Pro; меню профиля | на месте |
| Аккаунт | Конфиденциальность: почта, данные, родители, код родителя | `/privacy` | меню профиля | на месте |
| Аккаунт | Родительский раздел | `/parent` | меню профиля (если вы родитель) | на месте |
| Аккаунт | Документы | `/policies/[kind]` | подвал ученика; страница конфиденциальности | на месте |
| Аккаунт | Смена имени или пароля в приложении | нет (только «Забыли пароль») | без изменений; вопрос владельцу | нет и сейчас |
| Аккаунт | Офлайн, обновление приложения | `PwaProvider`, `/offline` | без изменений | на месте |
| Аккаунт | «Глазами ученика» (тестовый ученик) | `StudentViewBanner.tsx` | баннер в новой рамке; без Каталога и Pro | на месте |
| Персонал | Шапка преподавателя, организации, админа | `AppHeader` | без изменений | вне объёма |

Gaps found today and closed by the design: `c/plan` had no entry (now «Мой план» at the top of the course menu);
announcements, files and teachers had no link in the exam space (now «Материалы курса» at the bottom of the course
menu); help, about, contacts and «Стать преподавателем» were only in the public footer (now the profile menu «Помощь»
and a small student footer). Still missing in the product and out of this design's scope: changing the name or the
password in the app (owner question). The getting-started checklist is coded but switched off
(`gettingStarted.tsx`, `enabled: false`); its place would be the profile menu.

### 8.6 Logo concepts (round 4)

Rules: no circle over a shape, no hexagon, no white silhouette centred on a saturated rounded square; each mark works in
one colour, at 16 px, on light and dark. In the mockup each is shown at 512 (app icon: the mark in brand blue on a
near-white tile, and a dark tile), 64 / 32 / 16, in one colour, as a «BilimSpace» lockup, and next to simple outlines
of Khan Academy, Duolingo and Coursera drawn in the mockup («похож на…?»).

| # | Concept | Idea | Risk |
|---|---|---|---|
| **1** | **Тоо-B** (agent's pick) | solid «B» whose two counters are Ala-Too peaks | a single letter mark (like Quizlet's «Q») if put on a saturated tile; keep it coloured on light |
| 2 | bilim | wordmark-led: «m» drawn as a mountain range, the dot of the first «i» a four-point star; the favicon is the m-mountain with the star | weaker as an app icon than as a wordmark |
| 3 | Ойму | koshkar-muiuz (ram's-horn) curls growing from a book spine into the pages; the most Kyrgyz | thin curls merge at 16 px; needs a heavier favicon cut |
| 4 | Түндүк-B | line «B» with a bent tunduk slat woven through each bowl | line marks are weak at 16 px; the slat reads as a crack in one colour |

What other education brands use (avoid; from memory: the sites of Khan, Duolingo, Udemy, Quizlet, Учи.ру and
Фоксфорд refused automated fetches, Coursera confirmed only as a wordmark):
- Khan Academy: hexagon tile with a figure (round head over a leaf-like body), white on colour.
- Coursera: blue wordmark «coursera» with linked «co»; app icon a blue «C».
- Duolingo: green owl mascot, chunky rounded wordmark.
- Udemy: purple «U» with a small cap/triangle above.
- Quizlet: one bold «Q» on a blue rounded tile.
- Brilliant: faceted geometric shape (unverified).
- Учи.ру: wordmark «учи.ру» with a dot, mascot characters.
- Skysmart: wordmark «skysmart» in blue-violet.
- Фоксфорд: orange fox head.

### 8.7 Logo: letter-B monograms (round 5)

Six B letterforms drawn as paths (one colour, `currentColor`; optional gold accent): **Гео** (geometric, two half-round
bowls, lower wider), **Срез** (one chamfered top-left corner), **b** (lowercase), **Золотое окно** (upper counter
filled gold), **Вершина** (lower counter is a peak, the only trace of B1), **Шаг** (offset bowls, the lower one steps
forward). Each is shown at 512 / 64 / 32 / 16 on light and dark, as a «BilimSpace» lockup, and in six colour treatments:
theme gradient tile, theme solid tile, deep navy with a white B and gold, white tile with a blue B, teal, indigo. The
first two follow the selected theme. A click on a treatment puts that B and colour into every top bar of the mockup.
**Agent's pick: «Шаг» on the theme gradient tile** (a plain letterform, reads as «B» at 16 px, the step makes it ours;
«Вершина» if the owner wants a trace of B1). After the choice: one SVG with the tile inside, favicon 16/32, PWA PNGs.

### 8.8 Colours adopted from proven platforms (round 5)

Research (text only; the npm package was read as text from unpkg in its own directory, never run):

| Platform | Values used | Source and confidence |
|---|---|---|
| Khan Academy | blue #1865f2, darkBlue #0b2149, purple #9059ff, teal #14bf96, gold #ffb100, green #00a60e, red #d92916, offBlack #21242c, offWhite #f7f8fa | `@khanacademy/wonder-blocks-tokens` 18.4.0, `dist/es/index.js` `baseColors` (unpkg): **verified** |
| Duolingo | Feather Green #58CC02, Macaw #1CB0F6, Bee #FFC800, Cardinal #FF4B4B; Humpback #2B70C9, Beetle #CE82FF, Fox #FF9600, Mask Green #89E219, Eel #4B4B4B, Wolf #777777, Hare #AFAFAF, Polar #F7F7F7 | design.duolingo.com/identity/color (now redirects to blog.duolingo.com/hub/design); Feather Green confirmed there; Macaw/Bee/Cardinal from third-party summaries (brand-atoms, Mobbin); the rest from memory: **partly verified** |
| Brilliant | coral #fc6e51 / #ff8268 / #e25738, backgrounds #0c0e16 #13151f #1c1f2c, accents #ffd44d #5ac3e5 #b582ff, muted #a8acba | webdesignhot.com «design.md» extraction of brilliant.org: **unofficial**; no public brand guide found |
| Quizlet | #4255FF, Midnight Indigo #1A1D5C, Highlighter Yellow #FFCD1F, Card Grey #EDEFF4, Ebony Clay #303545; aqua #3CCFCF | Mobbin colour page, a third-party brand-guide page; aqua from a palette site: **unverified** |
| Coursera | blue #0056D2 (black, white) | about.coursera.org/brand-guide: **verified** |
| Учи.ру, Skysmart | none found | Skysmart logo files exist (light/dark SVG on a Skyeng CDN) but no colour values; Учи.ру page blocked |

Themes (each sets brand, page background, ink, buttons, «отлично» squares, gold, logo gradient, continue card, 7
subject and 7 content-type colours; soft icon tiles at 16 %):

| Theme | White on button | Subjects apart, normal / deuteranopia (ΔE OKLab × 100) | Values adjusted |
|---|---|---|---|
| как Khan | 5.0 : 1 | 14.0 / 5.1 | 5 |
| как Duolingo | 4.6 : 1 | 7.8 / 5.4 | 16 |
| как Brilliant | 16.4 : 1 | 11.6 / 6.5 | 12 |
| как Quizlet / Coursera | 5.3 : 1 | 8.2 / 6.6 | 7 |
| Ледник, ярче (наш) | 4.6 : 1 | 8.6 / 8.0 | 0 |

Adjustments (a value changed only where a check failed: white text ≥ 4.5 : 1, icon glyph on its tint ≥ 3 : 1, or
deuteranopia separation):
- **как Khan:** значок «ana»: #14bf96 → #00966f (рисунок на подложке до 3 : 1); значок «lang»: #00a60e → #009900 (рисунок на подложке до 3 : 1); значок «sci»: #5b95f8 → #4c85e7 (рисунок на подложке до 3 : 1); значок «mock»: #ffb100 → #bf7500 (рисунок на подложке до 3 : 1); значок «done»: #00a60e → #009900 (рисунок на подложке до 3 : 1)
- **как Duolingo:** карточка «Продолжить», шаг 2: #2780d5 → #1a77cb (белый текст 4.1 → 4.6 : 1); карточка «Продолжить», шаг 3: #2390e1 → #007ac9 (белый текст 3.4 → 4.5 : 1); карточка «Продолжить», шаг 4: #1ea0ec → #007ac4 (белый текст 2.9 → 4.6 : 1); карточка «Продолжить», шаг 5: #1cb0f6 → #007bbd (белый текст 2.4 → 4.6 : 1); кнопка: #58CC02 → #008800 (белый текст 2.1 → 4.6 : 1); значок «cmp»: #1CB0F6 → #008dd1 (рисунок на подложке до 3 : 1); значок «ana»: #FF9600 → #cf6a00 (рисунок на подложке до 3 : 1); значок «lang»: #89E219 → #419700 (рисунок на подложке до 3 : 1); значок «sci»: #1899D6 → #008cc9 (рисунок на подложке до 3 : 1); значок «video»: #1CB0F6 → #008dd1 (рисунок на подложке до 3 : 1); значок «check»: #CE82FF → #b166e0 (рисунок на подложке до 3 : 1); значок «mock»: #FFC800 → #b07c00 (рисунок на подложке до 3 : 1); значок «repeat»: #FF4B4B → #f43f42 (рисунок на подложке до 3 : 1); значок «done»: #58CC02 → #1d9b00 (рисунок на подложке до 3 : 1); значок «Грамматика»: Cardinal #FF4B4B → #c42b3a (иначе при дейтеранопии сливается с Fox #FF9600); значок «Чтение»: Beetle #CE82FF → #7a36b8 (темнее, иначе при дейтеранопии сливается с Macaw и Humpback)
- **как Brilliant:** значок «cmp»: #5ac3e5 → #1890b1 (рисунок на подложке до 3 : 1); значок «math»: #b582ff → #9f6ce7 (рисунок на подложке до 3 : 1); значок «ana»: #fc6e51 → #e3573b (рисунок на подложке до 3 : 1); значок «read»: #2ea86b → #12985c (рисунок на подложке до 3 : 1); значок «gram»: #ff7eb6 → #d55891 (рисунок на подложке до 3 : 1); значок «lang»: #2ea86b → #12985c (рисунок на подложке до 3 : 1); значок «sci»: #5ac3e5 → #1890b1 (рисунок на подложке до 3 : 1); значок «video»: #5ac3e5 → #1890b1 (рисунок на подложке до 3 : 1); значок «check»: #b582ff → #9f6ce7 (рисунок на подложке до 3 : 1); значок «mock»: #ffd44d → #a77e00 (рисунок на подложке до 3 : 1); значок «repeat»: #fc6e51 → #e3573b (рисунок на подложке до 3 : 1); значок «done»: #2ea86b → #12985c (рисунок на подложке до 3 : 1)
- **как Quizlet / Coursera:** значок «ana»: #3CCFCF → #009696 (рисунок на подложке до 3 : 1); значок «gram»: #e5508a → #e14d87 (рисунок на подложке до 3 : 1); значок «lang»: #23b26d → #009956 (рисунок на подложке до 3 : 1); значок «sci»: #6f7dff → #6c7afb (рисунок на подложке до 3 : 1); значок «mock»: #FFCD1F → #ad7e00 (рисунок на подложке до 3 : 1); значок «repeat»: #e5508a → #e14d87 (рисунок на подложке до 3 : 1); значок «done»: #23b26d → #009956 (рисунок на подложке до 3 : 1)
- **как Brilliant:** buttons use Brilliant's dark surface #1c1f2c (coral with white text is 2.6 : 1); green #2ea86b and
  pink #ff7eb6 were added (Brilliant publishes no green or pink).
- **как Quizlet / Coursera:** green #23b26d and pink #e5508a added; continue card goes Midnight Indigo → Coursera blue →
  Quizlet blue.

**Agent's pick: «как Khan».** It has the most complete published system (a real token package), and the blue is close
to ours. White text passes without changes (5.0 : 1). It has a calm off-white page, purple and teal for variety and gold
for mocks, and only five small icon darkenings. «как Duolingo» needed the most changes: its green fails white text
(2.1 : 1) and two icon colours collide for colour-blind students.

### 8.9 Logo: sunless B1 (round 6; owner chose «Чистый»)

Variants, all strictly mirror-symmetric (left half drawn once, right half `matrix(-1 0 0 1 512 0)`), the book centred
and enlarged (scale 1.12, «Крупный» 1.24) so it balances the tile without the sun:

| Variant | What changes | 16 / 32 px |
|---|---|---|
| **Чистый** (owner's choice) | page lines and a light snow zig-zag on both peaks | lines merge at 16 |
| Золотой снег | the snow line is gold (the only warm accent, not a circle) | gold reads at 32 |
| Золотой корешок | light snow, thin gold spine in the gap between pages | spine is lost at 16 |
| Крупный (agent's pick) | larger book, no page lines, gold snow line | cleanest silhouette at 16 and 32 |

Each is shown on the «Ледник» tile, a white tile (blue book) and a dark tile, at 512 / 64 / 32 / 16 and as a lockup.

### 8.10 Palette: «Ледник» + Duolingo accents (round 6, final)

- Brand, buttons, page background, continue card, logo tile: «Ледник», brighter (white on buttons 4.6 : 1).
- Subject circles (solid; glyph white where white reaches 3 : 1, else dark ink #1b2a3a):

| Subject | Colour | Glyph |
|---|---|---|
| Математика: сравнение | Macaw #1CB0F6 → #009de2 | white |
| Математика: задачи | Humpback #2B70C9 | white |
| Аналогии | **Beetle #CE82FF** (final round; was pink) | dark |
| Чтение | Bee #FFC800 | dark |
| Грамматика | **Fox #FF9600** (final round; was Cardinal red) | dark |
| future: язык / наука | indigo #5b5bd6 / deep blue #0b6aa8 | white |

- No pink, red or green. Closest pair of the five ORT subjects: **11.9 normal / 7.8 deuteranopia** (ΔE OKLab × 100;
  normal: Bee/Fox, deuteranopia: Macaw/Beetle); every subject is ≥ 20 from «пройдено» teal #008388 in both.
  Beetle and Fox were chosen from the Duolingo hues by search over pairs; a derived lilac would give 8.9 in
  deuteranopia but is not a Duolingo colour.
- Adjustments: Macaw #1CB0F6 → #009de2 (белый рисунок 2.4 → 3,0 : 1, светлота −0.06); Beetle #CE82FF: цвет без изменений, рисунок тёмный #1b2a3a (5.7 : 1); затемнение до белого рисунка сливало бы его с Macaw при дейтеранопии; Bee #FFC800: цвет без изменений, рисунок тёмный #1b2a3a (9.4 : 1), белый был бы 1.6 : 1; Fox #FF9600: цвет без изменений, рисунок тёмный #1b2a3a (6.7 : 1), белый был бы 2.2 : 1.
- Content types: no colour (text colour, outlined square). States: done = «Ледник» teal #008388 (white 4.6 : 1),
  locked = grey outline, next = sky ring, Pro and the module-review star = gold.

## 9. Results

(filled after the owner's answers and each slice)

- **Slice 1 (tabs), 2026-12-14, branch `redesign-s1-tabs`:** five exam tabs, `/lessons` (old `/path` redirects with
  the query), `/review` (old `/saved` and `/progress#review` redirect), phone icon row with 12 px labels; details in
  `PRODUCT_DECISIONS.md` («Result, slice 1 of 5»). Feature map §8.5: «Путь» → «Уроки» and «Повторение» → its own tab
  done; everything else in place.
- **Slice 2, brand, logo and icons (branch `redesign-s2-brand`, 2026-12-14), no layout change.**
  - Logo: `frontend/public/icons/icon.svg` = `logo-b1.svg`; favicon 32, apple-touch, PWA 192/512 and maskable 512
    re-rendered from it by `scripts/pwa_icons.mjs` (it now reads `icon.svg`; maskable/apple full bleed with the book
    at 82 % / 92 %). `LogoMark` (`frontend/src/components/ui/Logo.tsx`, inline, ids from `useId`) replaces the
    graduation cap in the staff / auth / landing `Brand`, the landing footer and the student shell. Manifest
    `theme_color` #0078c9, `background_color` #f3fcff; the SVG is also linked as a favicon.
  - Palette: `--brand-*` in `globals.css` is the «Ледник» scale for every frame (500 #0081d3, 600 #0078c9 buttons,
    700 #0067ad links); staff pages follow the brand blue and nothing else. Student frame: navy #005b8b → #0073af,
    page `bg-page` #f3fcff; the hub's «Продолжить» card is `continue` #13559b → #0079bd with white text and a white
    button. New Tailwind tokens `subject.*`, `state.done` #008388 / `state.lock`.
  - Icons: `frontend/src/components/lms/SubjectBadge.tsx` (`SubjectBadge`, `ContentTypeIcon`, glyphs ported from the
    mockup). Subject circles in module rows, subject chips, the Сегодня step line and parts strip, Прогресс parts, the
    lesson header and subject course covers (the course's own mark in the subject colour); content-type squares in
    lesson rows and Тесты cards; done ticks teal. The lucide `ProfileIcon` map is gone. The ORT profile names part
    `math_1` `compare` (М1 = Сравнение circle, М2 = Задачи).
  - No dark mode exists in the app, so none was added. Lessons keep Noto Sans (open question).
  - ORT baselines re-approved: `lobby-phone-ru.png`, `teacher-attempts-desktop-ru.png` (logo plus earlier tab and
    sidebar changes); every other ORT screen stays within the 0.5 % tolerance with the new colours.
- **Slice 3, top bar (branch `redesign-s3-topbar`, 2026-12-14).** `StudentTopBar`
  (`frontend/src/components/lms/student/StudentTopBar.tsx`) replaces the 264 px sidebar and the phone bottom bar
  Главная · Продолжить · Каталог · Ещё on every student page; `StudentShell.tsx` keeps the frame constants only.
  - Sizes: 64 px from 1024 px, 56 px from 640 px (the search field from 768 px, an icon below), 48 px below 640 px
    (logo mark 28, icons 20, avatar 30; §8.3). The bar is sticky at every width; sticky parts of pages (lesson module
    column, syllabus card) add its height (`--bar-h` on the frame), the Student view banner sticks under it.
  - «Обзор»: `GET /catalog/exams` (families with listed open platform courses, cached 5 min per token, asked on the
    first hover / focus / open); per family 6 courses + «Ещё N» → `/courses/catalog?exam=…`; each course: display title,
    one meta line (subject, lessons and tests, else the language), «Вы учитесь» from the server flag or the
    student's own course list; enrolled courses open the course, others their catalog page. Footer «Весь каталог →»
    and «Войти по коду». The panel is as wide as its families (one family: one column).
  - Search (courses only): the student's own courses and the families' courses at once, then the catalog's own search
    (`GET /catalog/courses?q=`, 250 ms debounce, 8 results); arrows move through the results, Enter opens the first.
    Below 768 px the search icon opens one sheet with the field and «Обзор»; typing replaces «Обзор» with the results.
  - Account menu (popover from 640 px, sheet below): name and email; phones: the language (the page's one switcher);
    Главная · Pro («Открыть всё с Pro» / «Pro до …») · «Аккаунт и конфиденциальность» · other areas (Родитель …) ·
    «Установить приложение» (when the browser can) · «Начало работы» (when enabled) · Помощь · «О нас · Контакты» ·
    Выйти. From 640 px the language is a «RU ▾» button in the bar.
  - Inside an exam course below 640 px the five tabs are a fixed bottom icon row (56 px + safe area, icons 20 px,
    labels 12 px; `ExamTabBar`, rendered after the page with a spacer). Outside a course there is no bottom bar.
    The exam frame and the course frame show the course title at every width (the top bar no longer names it).
    General courses keep their text tab strip (their tab set varies; not the five exam tabs).
  - Test student (Student view): no «Обзор», search, Pro or install; the banner stays.
  - **Feature map §8.5, every row checked:** Рамка: logo → /home ✓; Главная (logo + menu) ✓; Каталог («Обзор» →
    «Весь каталог», search; the catalog page) ✓; Мои экзамены и курсы (home «Мои экзамены» / «Мои курсы» cards,
    «Вы учитесь» in «Обзор» and search) ✓; «Продолжить» (home continue card; «Далее» on Сегодня) ✓; Pro (pill +
    menu) ✓; install (menu) ✓; other areas (menu) ✓; language (bar from 640 px, account sheet below) ✓; account and
    privacy (menu) ✓; sign out (menu) ✓; banners (invitations, consent, privacy line, platform notices: under the bar,
    unchanged) ✓; «Начало работы» (menu row when enabled; still `enabled: false`) ✓; help, about, contacts (menu; «Стать
    преподавателем» via Помощь) ✓ (the small student footer is slice 5). Главная, Каталог, Курс-экзамен, Обычный
    курс, Уроки и тесты, Аккаунт rows: unchanged pages, all reachable (documents via Конфиденциальность; Родитель via
    the menu; Student view banner kept). No row lost its place.
  - Not in this slice: course grid and course menu (slice 4), home layout (slice 5), lessons and tests in the search.
  - Bottom-row labels: 12 px medium, tracking −0.03 em, no side padding (lms fix 416f928f: «Повторение» measured
    77 / 75 px at 375 with CI's Linux fonts in semibold).
  - Gates: backend SQLite 5508 passed, 67 skipped; tsc, i18n parity, doc links, `studentNav` / `nav` checks green;
    e2e (production build, 8905/3905) of the slice's specs green after the fixes. ORT baselines re-approved:
    `lobby-{desktop,phone}-{ru,ky}`, `review-{desktop,phone}-{ru,ky}`, `result-phone-{ru,ky}` (frame only;
    `docs/phases/ORT_BASELINE/README.md`). Not done here: production journey with the test account (no deploy in
    this slice; UI_CONTRACT §7.3 before «done»).
- **Slice 4, course menu and lesson-square grid (branch `redesign-s4-grid`, 2026-12-14).**
  - Backend (derived, no migration): `ItemStudentOut.started` (viewed, or for a lesson any attached part viewed /
    its video watched / its check submitted, while not done), `ItemStudentOut.review` (`plans.review.is_review`, also
    on locked rows), `LessonCheckOut.best_percent` (best released percent: the requirement's stored best and the latest
    released submission; the `acc.high` band ≥ 85 % gives «Проверка на 85%+»), `PathCourseOut.next` (`path.lessons_next`:
    Сегодня's lesson rule over the evaluated outline: plan order with a plan, `start_here` → `first_item_id`,
    `review_first` → its review, else the first not-done row, an attached part names its lesson; locked modules and
    rows are skipped, UI_CONTRACT §2.3). No new statement: everything comes from the evaluator's loaded memory; «Уроки»
    leaves `started` / `review` out while false. Tests `tests/lms/test_lesson_grid.py`.
  - «Уроки» (`ExamPath.tsx`, `components/lms/exam/grid/`): from 1024 px `CourseMenu` (312 px, scrolls with the page)
    + main (summary, legend, parts by subject in first-appearance order, one `ModuleGridRow` per module in studio order).
    Squares: one per lesson (own rows that are neither lesson checks nor reviews), a divider, a star per review;
    states Не начат · Начат · Пройден · Проверка на 85%+ (deep teal with a tick) · Закрыт (grey with a lock). One fixed
    tip per page, clamped to the viewport (hover, focus; on touch the first tap shows it, the second opens the lesson).
    «Далее» (Q5 name) = `next`; its module is highlighted in place with «Урок N · title», content types with minutes
    and «Продолжить урок», its square ringed. Chips: «Пройден», else the one «Начните здесь» (earliest unfinished
    openable `start_here`, §2.2), «Слабая тема» on other `start_here` modules, other plan marks as before (the
    reason sheet). Known / optional modules stay in place, muted (the «Уже знаете» fold is gone, §2.1). One gold Pro
    line above the first Pro-locked module (the Pro callout at the top is gone). The row's chevron expands into
    today's `LessonRow`s. Below 1024 px a «Модули» button (naming the current module) opens the menu in a left
    sheet; squares 18 / 20 / 22 px. `?subject=` and `#part-{subject}` scroll to the part; `#module-{id}` opens and
    scrolls to its module; `#c-{course}` kept.
  - Course menu: title, «N модулей · M уроков», «Мой план» (with «Начните с модуля N») when a plan exists, parts with
    their subject circle and count, numbered module links (done tick, current dot, lock), «Материалы курса»:
    Объявления, Файлы курса, Преподаватели (a sheet with the teachers, «Платформа» for platform courses), Покинуть
    курс (not for the test student). Feature map §8.5 gaps «Мой план» and «Объявления, файлы, преподаватели» closed;
    «Покинуть курс» now in the menu as well as on Сегодня.
  - Exam lesson pages (`LessonView.tsx`): the menu on the left from 1024 px (sticky, as the old module column), the
    current module expanded to its lessons and review with mini squares; below 1024 px one button «Модуль N · урок k
    из t» opens the menu sheet; prev / next kept; the column max 45 rem (text column 40 rem as before); the meta line
    numbers lessons as the grid does. General courses keep their Уроки (`StudentSyllabus`) and lesson layout: the
    menu depends on exam parts and the plan, so sharing it was not trivial.
  - Gates: backend SQLite 5515 passed + the allow-list fix, 67 skipped; PostgreSQL 18 scratch 5623 passed, 37 skipped;
    `alembic check` clean; tsc, i18n parity (7056 keys), doc links green; e2e (production build, 8915/3915) of
    exam-space, lessons, lesson-plan, lesson-inline-check, lesson-video, diagnostic-onboarding, modules, student-saved,
    course-nav, ort, ort-visual and the new `lesson-grid.spec.ts`: 43 passed, 1 skipped (screens only). No ORT baseline
    changed. Not done here: the production count (UI_CONTRACT §7.1, SQL in the slice report) and the production
    journey (§7.3); both need a deploy.
- **Slice 5, home `/home` (branch `redesign-s5-home`, 2026-12-14).**
  - Backend (no migration): `HomeExamOut` gains `part_icons` (the exam profile's part icon names, code only),
    `modules` (lessons done / total per module with lessons, studio order: `space.module_progress`, which replaces the
    per-course `lesson_progress` statement on the hub and gives its sums) and `next_lessons` (item id + done of the
    lessons of an open «Далее» lesson's module: `space.module_lessons`, one statement for every exam, only when a
    next step is an open lesson; a Pro step names none). The hub's statement count still does not grow with the
    number of exams. Tests: `tests/lms/test_exam_hub.py::test_hub_card_strips_part_icons_modules_and_next_lessons`.
  - Layout (`StudentHub.tsx`): greeting with the streak line under it (N ≥ 2, as before; the mascot left the greeting,
    it stays in the empty state); first row «Продолжить» (deep «Ледник» gradient: eyebrow «Продолжить · course»,
    the lesson as the title, its module under it, a strip of the «Далее» module's lessons with the next one ringed
    in gold and «N из M уроков модуля» when the target is that module, the white button) + «К выполнению» (from
    1024 px side by side, 1.6 : 1); «Мои курсы»: the exams' cards first (enrolment order), then the other courses
    grouped ОРТ · НЦТ · Другие курсы as before (4 per group, «Все курсы …»); «Экзамены в каталоге» tiles (one per
    family of `GET /catalog/exams`, the «Обзор» cache, read only when the section nears the screen, to
    `/courses/catalog?exam=…`; «Весь каталог →»); the student footer (Помощь · О нас · Контакты · Документы →
    `/privacy`; no «Стать преподавателем»: a student never gets a teacher link, owner rule tested by teacher-signup.spec). Phones (§8.3): title 18/24, section headings 15/20, card
    padding 12, gutter 12, section gap 14.
  - Card (`HomeCourseCard.tsx`, the home's own card; catalog and Teaching keep `CourseCard` with its cover): exam =
    subject circles of its parts + countdown pill, title, bar «Пройдено N% · X из M уроков», one dot per module (done
    teal, started light sky, else grey; drawn from 2 modules), «Далее: …» unless «Продолжить» names the same step,
    the newest mock, «Открыть курс»; other course = subject circle (or its mark / cover thumbnail) left of the title,
    meta and teacher, requirements bar or description, countdown, next due, last result, its next-step button.
  - Empty states: a new student sees the greeting, one empty card with «Выбрать экзамен» (→ the catalog) and the
    footer, no other section; the test student (Student view): as before (no add link, no tiles, no button in the
    empty state), the footer without «Стать преподавателем» and with Документы → the privacy policy.
  - UI_CONTRACT: §6 one place per fact (home keeps countdown, last mock and «Далее»; no mock start button, no
    forecast, no per-part accuracy), §5 helper texts (no sentence under any section; empty sections are left out),
    §5.2 empty families hidden (tiles), §3.1 display titles. No rule changed.
  - **Feature map §8.5, every row that names the home:** Рамка «Главная» (logo + menu) ✓; «Мои экзамены и курсы» →
    home «Мои курсы» (one section now; «Вы учитесь» in «Обзор») ✓; «Продолжить» → the home card ✓; «Помощь, О нас,
    Контакты, Стать преподавателем» → profile menu + the **student footer (gap closed)** ✓; Главная «Приветствие,
    серия дней» ✓; «Карточки экзаменов: отсчёт, последний пробный, «Далее»» → the «Мои курсы» exam card ✓; «Мои курсы
    по группам ОРТ · НЦТ · Другие» ✓; «К выполнению, объявления курсов» ✓; «Заявка в преподаватели, статус заявок» ✓
    (notice and pending applications kept); Аккаунт «Документы» → student footer ✓; banners (invitations, consent,
    platform notices) unchanged ✓. Nothing lost its place.
  - Gates: backend SQLite 5517 passed, 67 skipped; tsc, i18n parity (7076 keys), doc links green; e2e (production
    build, 8925/3925) of student-home, student-shell, shell-stable, exam-hub, exam-space, pwa, course-cards, privacy,
    parent, exam-prep, teacher-to-student, pro-courses, ort and ort-visual: all green (1 screens-only skip). No ORT
    baseline changed. Spec changes are deliberate (one «Мои курсы» section, `#exams` is a list inside it, the to-do
    beside «Продолжить», «Выбрать экзамен», the exam card's part circles; P2 ignores the deferred tiles read). UX
    screens (home with courses, new student, Student view at 375 / 1440 / 1920 ru and 360 ky) checked; fixes: the
    lesson as the continue title with its module under it, the subject circle left of a course title, phone headings
    15 px, the tiles on the card grid. Not done here: the production journey (UI_CONTRACT §7.3) needs a deploy.
