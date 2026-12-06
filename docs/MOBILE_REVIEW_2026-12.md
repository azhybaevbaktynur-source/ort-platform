# Mobile review (2026-12-07)

Owner brief 2026-12-07, job 1: most students use cheap Android phones on mobile data; the platform is well adapted to
laptops but not to phones ("fonts and elements feel too big, the layout is not truly mobile-native"). Audit, rules,
system fix, before/after at 360 and 390 px.

Screens: `docs/MOBILE_REVIEW_2026-12_screens/` (`before/`, `after/`; file names `<screen>_<width>.png`).

## 1. How the audit was done

- Local copy of production data (DB `sux`, migrated to 0039), production build of `lms` 6a0af70, system Chrome via
  Playwright, phone emulation (`isMobile`, touch) at **360 × 740, 390 × 844, 412 × 915**, ru.
- Screens: landing, login, sign-up, student home, catalog, ORT course, lessons plan, lesson page, video lesson, inline
  check, mock intro, exam player (question, palette, section review), teacher course page, admin overview, admin users.
- Per screen: font sizes in use, page gutter, tap targets under 40 px, horizontal overflow, height of the chrome above
  the first useful content.
- Speed: cold cache, **Slow 4G** (150 ms RTT, 1.6 Mbit/s) + **4× CPU slowdown** (the Lighthouse mobile profile), 360 px,
  DPR 2. Public pages measured on production (bilimspace.org), signed-in pages on the local production build.

## 2. What is wrong and why

Body text is not the problem: it is 16 px, the size Android and iOS use for body text. The "too big" feeling comes from
everything around it. The desktop layout was shrunk instead of designed for a phone:

| # | Problem | Where | Why it hurts |
|---|---|---|---|
| P1 | **Boxes inside boxes.** Page gutter 16 + card padding 16 + inner card 16: the text column on a 360 px phone is 264–296 px, while the screen is 360. | lesson page (`lesson-card` inside the page), exam player (question card inside the page card), inline check, mock intro, admin | Long Russian/Kyrgyz words break onto 2–4 lines; every option becomes two lines; less fits on one screen. |
| P2 | **Headings sized for desktop.** h1 24 px bold, lesson h2 24 px, landing hero 32 px, greeting 24 px with a 56 px mascot. | everywhere | Titles wrap to 2–3 lines and push content down. |
| P3 | **Repeated chrome.** The course title is shown twice (top bar and again above the tabs), then the tabs, then a back link: ~190 px of a 740 px screen before the content. | course pages (lessons, lesson, tests, mock intro) | A quarter of the first screen shows nothing new. |
| P4 | **One item per row** where two fit: admin stat tiles (4 rows of ~75 px), catalog covers 150 px tall decoration. | admin overview, catalog, home | Long scrolling for little information. |
| P5 | **Chunky controls.** Buttons 48 px with 16–17 px bold text, tab bar 64 px, filter chips 48 px. | everywhere | Big targets are good; big *text* on every control makes the screen shout. Platform UIs use 14–15 px labels on 44–48 px targets. |
| P6 | **Exam player on a phone**: the section title is cut to «Математика I…», Column A / B boxes are stacked 130 px each, so the fourth answer is below the fold on 360 px. | player | A student must scroll on every comparison question; the section name is unreadable. |
| P7 | **Sticky start card covers content** on the mock intro (the info card ends under the floating «Начать тест» panel). | mock intro | Looks broken. |
| P8 | **Teacher module rows**: a 3-control row (lock, switch, ⋯) squeezes the module title into 3–5 lines. | teacher course page | Unreadable outline on a phone. |
| P9 | **Speed**: signed-in pages ship 290–425 KB of compressed JavaScript; LCP 2.9–4.7 s on Slow 4G + 4× CPU (budget 2.5 s). The lesson page is the heaviest (425 KB JS, KaTeX + video + check). | signed-in pages | Cheap phones on mobile data wait 3–5 s for the lesson text. |

Speed table (before):

| Page | JS (KB, compressed) | Total (KB) | FCP | LCP |
|---|---|---|---|---|
| landing (prod) | 264 | 450 | 1.8 s | 1.8 s |
| login (prod) | 264 | 326 | 1.9 s | 3.5 s |
| sign-up (prod) | 260 | 320 | 0.7 s | 2.5 s |
| home | 294 | 439 | 0.5 s | 2.9 s |
| lessons plan | 328 | 486 | 0.5 s | 3.7 s |
| lesson page | 425 | 595 | 0.6 s | 4.7 s |
| exam player | 399 | 511 | 4.3 s | 4.4 s |

## 3. Rules (the mobile system)

Sources: Material 3 type scale (body 16/24, label 14/20, title 22/28), Apple HIG (44 pt targets, 17 pt body), WCAG 2.2
SC 2.5.8 (24 px minimum target), iOS Safari zooms into inputs under 16 px, Core Web Vitals (LCP ≤ 2.5 s, INP ≤ 200 ms,
CLS ≤ 0.1), Alex Russell's 2026 budget (≈ 300 KB critical JS for a 3 s load on a mid-range Android). Learning products
(Duolingo, Khan Academy, Stepik) use full-width answer rows of 48–56 px and one pinned primary button at the bottom of a
question; College Board's Bluebook does not support phones at all, so our phone player has no model to copy and follows
the same rules.

### 3.1 Type scale (Tailwind tokens, `tailwind.config.ts` + `globals.css`)

| Token | Use | Phone (< 640 px) | Desktop (≥ 640 px) |
|---|---|---|---|
| `text-display` | landing hero only | 28 / 34 | 36 / 40 |
| `text-title` | the page h1 | 22 / 28 | 24 / 32 |
| `text-heading` | section h2, card title | 18 / 24 | 18 / 28 |
| `text-body` | reading text, questions, inputs | 16 / 24 | 16 / 24 |
| `text-ui` | buttons, tabs, list rows | 15 / 20 | 14 / 20 |
| `text-meta` | meta lines, captions, tab-bar labels | 13 / 18 | 13 / 18 |

- Lesson text (`.page-body`): 16 px / 1.6 on phones (18 px from 640 px); lesson h2 20 px, h3 17 px on phones.
- Inputs, selects and textareas: never under 16 px on phones (iOS zoom).
- Headings: `overflow-wrap: break-word`, no automatic hyphenation (it splits short words in titles), no heading above 22 px on a phone
  except the landing hero.

### 3.2 Spacing and surfaces

- Page gutter `px-page`: 16 px on phones, 24 px from 640 px.
- Gap between page sections `gap-section` / `space-y-section`: 16 px on phones, 24 px desktop.
- Card padding `p-card`: 16 px on phones, 24 px desktop.
- **One surface level on phones**: no bordered card inside a bordered card. Inner groups use a divider or a tinted
  background (`bg-slate-50`, 12 px padding). The exam player question and the lesson text sit directly on the page on
  phones (no outer card).
- Two items per row where they fit at 360 px (stat tiles, small facts).
- Decorative images (course covers) ≤ 96 px tall on phones.

### 3.3 Touch targets

- Every tappable control ≥ 44 × 44 px on phones (Button sizes already guarantee this); dense list rows ≥ 40 px with the
  whole row tappable; never under 24 px (WCAG 2.5.8); ≥ 8 px between neighbouring targets.
- Answer options: full-width rows, ≥ 48 px, 12 px padding, 16 px text, the whole row is the target.

### 3.4 Navigation

- Student: top bar 56 px (title of the current place) + bottom tab bar **56 px** (4 items, icon + 12 px label,
  safe-area padding); secondary places in «Ещё». Hidden in the exam player.
- The course title appears **once** on phones (in the top bar); the course tabs follow directly.
- One pinned primary action at the bottom only where the screen is a task (exam player, inline check on phones is
  inline, mock intro start bar must not cover content: the page gets bottom padding equal to the bar).
- Staff (teacher, admin): the same top bar + area menu; tables become stacked rows; row controls collapse into «⋯» on
  phones so titles keep the width.

### 3.5 Speed budget (per page, Slow 4G + 4× CPU, cold cache)

- JS ≤ 300 KB compressed on the critical path (now 290–425 KB); total ≤ 600 KB before images.
- LCP ≤ 2.5 s, INP ≤ 200 ms, CLS ≤ 0.1.
- KaTeX, charts, the video player and editors load only on pages that use them, after the text.
- One font family subset (Cyrillic + Latin), `font-display: swap`.

## 4. Fixes (built 2026-12-07, branch `mobile-1`)

Built as a system: tokens first, then the shared components every page uses, then the few page layouts that the
components cannot reach. Desktop (≥ 640 px) keeps its sizes: every phone change is a token or a `max-sm:` class.

| Layer | What changed | Fixes |
|---|---|---|
| Tokens (`tailwind.config.ts`, `globals.css`) | `text-display/title/heading/body/ui/meta`, `p-card`, `px-page`, `gap-section` with phone and desktop values; `cn()` (tailwind-merge) taught the new names so they are never dropped | all |
| Lesson text (`.page-body`) | 16 px on phones (was 17), h2 20 px (was 24), h3 17 px; lesson cards flat on phones (a rule between them, no border/padding), tighter callouts and worked examples | P1, P2 |
| Shared components (`components/ui/*`) | PageHeader h1 22 px, Card title 18 px + `p-card`, Button labels 15 px (44/48 px targets kept), Tabs/sidebar labels 15 px, StatTile compact (two per row), Dialog/Sheet 16 px paddings, EmptyState smaller | P2, P4, P5 |
| Shells | student tab bar 64 → 56 px (12 px labels, safe area), top bar title 17 px on one line; staff menu button one 44 px line; `<html lang>` set before first paint | P5 |
| Course frame | the course title shows once on phones (top bar); tab strip fades at the edges; content starts ~135 px from the top (was ~190) | P3 |
| Student screens | course cards are rows with a 64 px tile on phones; home «Продолжить» card compact; lessons plan without card-in-card; lesson page meta 13 px; inline check without a card, 48 px answer rows; video edge to edge; mock intro: the start block is a normal block (no floating panel), facts two per row | P1, P4, P7 |
| Exam player | top bar 57 px with the full section name on two lines («Математика I (Сравнение)»), exit as an icon with the accessible name «Сохранить и выйти»; question without a card on phones; Column A / B side by side when short (stacked when a column is long or has an image); 48 px answer rows; 56 px bottom bar; palette sheet with 44 px cells, six per row; passages 16 px | P1, P6 |
| Staff and public | landing hero 28 px on phones; login fits one screen at 360 × 740; admin stat tiles two per row, compact attention rows and quick actions; users list tap areas; teacher outline: title and «⋯» on line one, meta/lock/switch on line two | P2, P4, P8 |
| Speed | KaTeX (76 kB compressed) loads only when a text contains `$…$`, after the page is interactive; the player preloads it | P9 |

ORT exam rules untouched (section order, timers, forward-only sections, scoring, save-and-exit); the ORT phone
baselines were re-approved because their layout changed on purpose (`docs/phases/ORT_BASELINE/README.md`).

Result at 360 px (same data): page height home 1623 → 1251, catalog 1511 → 999, lesson 9593 → 7951, mock intro
1138 → 926 (start button on the first screen); the last answer of a comparison question moved from below the fold
(y ≈ 820) to y = 500; no horizontal scroll on any audited screen at 360/390/412 (ru and ky).

**Speed after**: lesson page JS 425 → 351 kB (home 294, lessons plan 329, player 400 unchanged; the player needs
KaTeX for every question). LCP on Slow 4G + 4× CPU is still 3–5 s on signed-in pages: the pages render on the client
after the bootstrap and data requests, so the content waits for two API round trips (~150 ms RTT each plus the
backend). The next speed step is not CSS: cache the bootstrap in the service worker / `localStorage` and render the
shell and the last known content at once (stale-while-revalidate), and split the 46 kB core dictionary. Proposed
as a follow-up, not built in this round.

## 5. Before / after

Side-by-side images (before left, after right), `docs/MOBILE_REVIEW_2026-12_screens/<screen>_<width>.png`, at 360
and 390 px (the exam player and inline check at 360; their 375 px baselines are in `docs/phases/ORT_BASELINE/`):
landing, login, register, home, catalog, ort-course, lessons, lesson, video, mock-intro, check-start,
player-q1-answered, player-palette, player-q4 (section review), admin, admin-users, teacher-course.
