# Student area with a top bar and a course grid (Khan-style layout)

Status: proposed (owner 2026-12-13: mockups first)

Mockups: https://claude.ai/artifact/EryMihQpPV6sN1DsKpoLaU (private to the owner; one page, views `#logo`, `#icons`, `#explore`, `#course`, each screen at 1440 and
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
(subject badges, progress bar, a tiny strip with one dot per module), «Экзамены в каталоге» tiles. No countdown, mock or
forecast here: they live in the course's Сегодня / Прогресс (UI_CONTRACT §6).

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
| §6 one place per fact | home shows no mock, countdown or forecast |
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
  peaks, page lines = whiskers, kalpak between the ears). Agent's pick: **B4**, B1 as the calm fallback. Every option is
  mirror-symmetric by construction (left half drawn, right half `matrix(-1 0 0 1 512 0)`).
- **Colours (owner: «нужны лучшие градиенты»):** three directions in the mockup's «Цвета» view, generated in OKLCH
  (multi-stop, no grey middle; white on every subject badge ≥ 5:1, gold-deep ≥ 4.7:1): **Ледник** (ice blue → Issyk-Kul
  teal), **Сумерки** (indigo → violet → coral), **Луг** (green → emerald → deep teal), each + gold. Agent's pick:
  **Ледник** (closest to the current brand, richer). The whole mockup switches between them. On build, the chosen
  direction replaces the `.student-theme` variables in `frontend/src/styles/globals.css` and the gradient tokens.
- Still open: Q2 (build Session B before or with slice 4), Q5 (one name for «next»), Q7 (retire part chips).

## 8. Results

(filled after the owner's answers and each slice)
