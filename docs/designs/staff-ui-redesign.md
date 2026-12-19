# Staff UI redesign (teacher, organization admin, platform admin)

**Status:** audit done 2026-12-19 (§4); preview v1 answered by the owner 2026-12-20 (§6: all six accepted, more audit before code); R1–R3 audits done (§7, `class-journal.md`); preview v2 published 2026-12-20 (R4), waiting for the owner. Afterwards return to the landing
(`landing.md`): its «Учителям и репетиторам» and «Школам и учебным центрам» cards and the teacher section must show
these real, redesigned pages instead of mockups.

## 1. Why

The student area was redesigned (brand rework Phase 1 + 2, `brand-rework.md`, live since 63d89683). Phase 1 changed
the tokens everywhere (Onest, Лазурит #0369da, `slate` = zinc, Phosphor in shared marks), but the teacher, organization
admin and platform admin pages keep their old layouts (AppHeader, old cards, lucide icons, older spacing). The owner
wants them audited and redesigned in the same language before they appear on the landing.

## 2. Steps

1. **Audit** every staff page at 1440 and 375 (ru): teacher (`/[lang]/courses` as teacher, course page, modules, grades,
   assignments and grading, quiz editor, bank, people, analytics, settings), organization admin (`/[lang]/org/[orgId]`
   and teachers, courses, departments, analytics, roster import, shared banks, settings), platform admin
   (`/[lang]/admin/**`). Check against `../rules/UI_CONTRACT.md` (where it applies to staff), `../rules/UX_GUIDELINES.md`
   and the brand rules in `brand-rework.md` §1 (white canvas, zinc, Лазурит only for actions/active/links, Phosphor,
   icon rule, no grey boxes as decoration, sentence case, no arrows after button text). Write findings into §3 here.
2. **Redesign** what is needed (design first as a preview artifact, owner approval, then build in slices with e2e and
   the UX check at 375 / 1440 / 1920 ru). Use the architect agent for the hard parts (navigation, gradebook, editor).
3. **Landing:** replace the «Для кого» teacher and school mockups and the teacher section with real screens of the
   redesigned pages (`landing.md` §2 items 4 and 8).

## 3. How to get screenshots quickly

A worktree `~/ort-wt-audit` (branch `staff-audit`, off lms 7abdbd25) holds an uncommitted temporary spec
`frontend/e2e/zz-staff-audit.spec.ts` that signs in the seeded teacher (`seed().landing.teacher`, «Гулзат Мамбетова»,
two courses with modules, assignments, a quiz result and a hand-in), the organization admin (`seed().org_admin`,
«Лицей») and the platform admin (`seed().admin`) and saves full-page PNGs to `/tmp/staff_audit/`. Run it on a build
copy (AGENTS.md §5):

```bash
rsync -a --exclude node_modules --exclude .next ~/ort-wt-audit/frontend/ /tmp/agy_fe_audit/ && ln -s ~/ort-platform/frontend/node_modules /tmp/agy_fe_audit/node_modules
cd /tmp/agy_fe_audit && NEXT_PUBLIC_API_URL=http://127.0.0.1:8765 npm run build
cd ~/ort-wt-audit/frontend && E2E_WEB_DIR=/tmp/agy_fe_audit E2E_DIR=/tmp/ort_e2e_audit \
  E2E_PYTHON=~/ort-platform/backend/venv/bin/python npx playwright test e2e/zz-staff-audit.spec.ts --project=default
```

Remove the worktree after the work (keep the branch only if it carries commits).

## 4. Findings

«Before» screenshots (2026-12-19, lms 7abdbd25, seeded e2e data): `../screens/staff-audit-2026-12/before/`
(t-* teacher, o-* organization admin, a-* platform admin; 1440, and 375 for the home/course/grades pages).
Audit 2026-12-19 (orchestrator, against `../rules/UX_GUIDELINES.md`, `../rules/UI_CONTRACT.md` where it applies,
`brand-rework.md` §1). The three areas share one frame (`components/ui/AppHeader.tsx`, `AreaShell.tsx`,
`components/lms/LmsShell.tsx`), so most problems are fixed once in the frame.

**Shared frame (all three areas)**

| # | Finding | Rule |
|---|---|---|
| S1 | Grey canvas: `app/layout.tsx:48` and `LmsShell.tsx:267/330` paint `bg-slate-50`; every block is a white card with a shadow on grey. The student area is pure white with hairlines. | brand §1 canvas, no grey boxes |
| S2 | Icons are lucide (about 100 staff/ui files); Phosphor only in the shared marks. The course sidebar has an icon per link, the org and admin sidebars have none; stat tiles carry icons in tinted squares. | brand icons + icon rule |
| S3 | Sidebar group labels are uppercase letter-spaced («АДМИН-ПАНЕЛЬ», «ЛЮДИ», «ЕЩЁ», «ОРГАНИЗАЦИЯ»; `AreaShell.tsx:78`, `SidebarNav.tsx:98`). | sentence case |
| S4 | Two phone patterns: org = a scrolling tab row that cuts «Отдел…» at 375; course and admin = a «Меню · …» button. | one design system |
| S5 | Explainer sentences under page titles (gradebook, users, courses, teacher requests, analytics, services). | UI contract §5 (applied to staff) |
| S6 | Course title, status chip and «Режим ученика» repeat above every course page and take ~90 px before the page title; on a phone they take three rows. | UX §4 organized |

**Teacher**

| # | Finding |
|---|---|
| T1 | «Мои курсы»: generic placeholder covers (grey circles + a picture icon), «Преподаватель» on the teacher's own course, truncated meta («2 теста · 3 …»), no students or work to check; «Создать курс» twice (sub-nav tab and button). Nothing says what to do next. |
| T2 | Course outline: each row has a switch, a «⋯» and a drag handle; the switch has no label (it means «видно ученикам»); a «+ мин» ghost pill on lessons; the module count says «1 урок» for a module with three items. «На проверку» is a small card in a third column. |
| T3 | Outline at 375: every item breaks into two lines (title; type + switch), each module adds a «1 урок» row with its own switch; the page is ~1600 px for 7 items. |
| T4 | Gradebook: a three-line explainer and a nine-entry legend above the table; «100 % / итоговый 5.88 %» under «Итог»; grey «опубликовано 0/1» chips in headers. **At 375 the whole page scrolls sideways (582 px wide): a hard failure (UX §3).** |
| T5 | Assignment page: a «← Вернуться в раздел «Задания»» button where the quiz page uses breadcrumbs; three stacked cards of label/value pairs with dashes; the main action «Оценить работы (1)» is a secondary button inside the second card. |
| T6 | Quiz page: seven buttons (Попытки, Изменить, Посмотреть как ученик, Проверить перед публикацией, Сохранить как шаблон, Снять с публикации, Опубликовать изменения); technical words «Версия 1», «Опубликованные версии», «1. Часть 1». |
| T7 | Ученики: filters plus a separate «Поиск» button; two accordions at the bottom (add a teacher, special conditions) that hide features. |
| T8 | Analytics: six tiles and a histogram with one bar for one graded student; fine as data, heavy for a small class. |
| T9 | Settings: one Save button per card (three saves on one tab); the card preview shows the generic placeholder. |
| T10 | Question bank: one card with bare Изменить / Удалить; no counts in a list. |

**Organization admin**

| # | Finding |
|---|---|
| O1 | Overview: three icon tiles and pending invitations only; no courses, no teachers' activity, no work waiting. |
| O2 | Analytics shows an empty dashed box «Пока нечего показать» and an empty distribution (hide empty sections, contract §5.2). |
| O3 | Departments: the root organization shown as a row above an empty state (mascot on a dashed box). |
| O4 | Phone: the tab row (S4). |

**Platform admin**

| # | Finding |
|---|---|
| A1 | Sidebar: 18 links in 5 uppercase groups; acceptable count for the owner, but the labels break S3. |
| A2 | Overview: icon tiles, «По дням (UTC)…» explainer; otherwise the right content (attention list, quick actions, 30-day chart, new exams). |
| A3 | Users and courses: a status chip on every row («Нет», «Активен», «Системный аккаунт» black pill, «В каталоге после публикации»): only exceptions should carry a chip. |
| A4 | Services: one 4,100 px page (costs, cleanup, rollout switches, diagnostic readiness, eight provider cards). Owner-only, but it needs sections or tabs. |

Not broken: tables have counts and pagination, dangerous actions confirm, labels are visible, Russian fits.

## 5. Redesign preview (step 2)

**Preview v1** (2026-12-19): https://claude.ai/artifact/5gapfVU3xzPYejQRjdLMKY. Sources:
`../screens/staff-audit-2026-12/redesign/src/` (`tpl_v1.html`, `build.py v1 <out>`, Phosphor sheet from `icons.py`;
a new round gets `tpl_v2.html`). Screens: Мои курсы, course Содержание (with the open «⋯» menu), Оценки, assignment and
quiz headers, organization overview, platform admin overview, three phones (outline, gradebook, the section sheet).

One frame for all three areas: white canvas, top bar with the areas as text tabs (Лазурит underline), a 232 px side
menu with sentence-case groups and no icons, the course (or organization) named once at the top of the menu; sections
divided by hairlines, not cards; figures without icon tiles; one primary button per page, rare actions in «⋯»;
breadcrumbs everywhere; tables scroll inside their own box with a sticky first column; on phones one «section» button
opens the menu as a bottom sheet in every area.

**Contract check** (`../rules/UI_CONTRACT.md`, staff pages only): §5 helper texts (explainers and the gradebook legend
behind «Обозначения»; empty blocks hidden), §3.4 one name per thing (breadcrumbs instead of «Вернуться в раздел»),
§8.2 one language switcher (unchanged). Student pages: no change. Earlier decisions it changes (owner questions):
the 8c course page layout with the «На проверку» column (`PRODUCT_DECISIONS.md` 8c-1..8) and the 6b area header.

**Owner questions** (recommendation first):
1. «Мои курсы» as rows with the subject mark instead of cover cards. Recommended.
2. A side menu for the teacher area too (Курсы · На проверке · Схемы оценивания · Шаблоны тестов). Recommended.
3. Item visibility: the per-row switch becomes a «Скрыто» chip + «Скрыть от учеников / Показать» in «⋯». Recommended.
4. Assignment page tabs «Работы · Инструкция · Настройки» (submissions first), primary «Проверить работы». Recommended.
5. Phones: the section button + bottom sheet in all three areas (the org tab row goes). Recommended.
6. Admin → Сервисы split into tabs (Расходы · Включение функций · Готовность диагностики · Провайдеры). Recommended.

After the answers: build in slices (frame + navigation → course + outline → gradebook + assignment/quiz headers →
organization → platform admin), e2e and the UX check at 375 / 1440 / 1920 ru, «after» screenshots next to «before».

## 6. Owner round 2026-12-20: answers, more audit, the plan

**Answers:** all six recommendations of §5 accepted (`../rules/PRODUCT_DECISIONS.md`, owner 2026-12-20). The owner
asks for more audit and a detailed plan before any code.

**Why the menus differed** (owner question):
- In preview v1 the assignment frame had a shortened course menu (four links, no course title or back link). That was
  a drawing shortcut, not a design.
- In the app every teacher course page uses `CourseSidebar`, except:
  - the result and review pages under `/attempts/**`, which show only the course bar
    (`courses/[courseId]/layout.tsx` «attemptsPage», 8c P8C-8);
  - the template constructor sandbox, which has no frame.
- One more source of being lost: a test is reached from «Содержание» (its module) and from «Задания», but its
  breadcrumbs always say «Задания».
- Preview v2 and the build: **one course menu on every teacher course page** (attempt results included). The
  breadcrumbs follow the course structure («Содержание / Дроби и проценты / Тест: дроби»).

**Subtasks** (each one a design check, then build; nothing starts before its owner questions are answered):

| # | Subtask | Output | State |
|---|---|---|---|
| R1 | Linkage audit: backend routes with no screen, screens calling missing routes, orphan pages | §7 findings, fixes folded into R4–R8 | done (§7) |
| R2 | Teacher test audit: from «Содержание» into «Тест: дроби», edit the sheet, preview, publish, results, retake | §7 findings, fix list | done (§7) |
| R3 | Class journal research (e-Kundoluk, official school journal, other gradebooks) | `class-journal.md` | done, owner questions |
| R4 | Preview v2: one course menu everywhere, the journal, the test editor screen, fewer steps | https://claude.ai/artifact/FvSP4NteVjHRUYMxKpCE2H (`tpl_v2.html` from `gen_v2.py`, `build.py v2`) | published 2026-12-20, owner OK pending (5 questions in the preview) |
| R5 | Build slice 1: frame + navigation (white canvas, sentence-case groups, Phosphor, one phone pattern, teacher side menu) | code, e2e, UX check; «after» shots `../screens/staff-audit-2026-12/after/r5/` | built 2026-12-21 (branch `r5-staff-frame`) |
| R6 | Build slice 2: course + outline + tests (editor fixes from R2) | code, e2e, UX check | after R5 |
| R7 | Build slice 3: class journal (gradebook) + assignment and quiz headers | code, e2e, UX check | after R6 |
| R8 | Build slices 4–5: organization admin, platform admin (Сервисы tabs) | code, e2e, UX check; «after» shots `../screens/staff-audit-2026-12/after/r8/` | built 2026-12-21 (O1–O3, A2–A4, S5; shared bank page, roster import history) |
| R9 | Landing: real screenshots in place of the preview images | landing v7 | after R8 |
| N1 | Ranking + student profile + school statistics | `rankings.md`, owner questions | proposed |
| N2 | Discussions on lessons and mock questions | `discussions.md`, owner questions | proposed |
| N3 | Invite campaign to olympiad students (separate chat) | `student-outreach.md`, owner questions | proposed |

Every build slice:
- lists the backend functions it touches and proves each has a screen (R1);
- runs backend tests, `tsc`, i18n parity, e2e, the build copy and the UX check at 375/1440/1920 ru;
- records «after» screenshots.

## 7. Audit results R1–R2 (2026-12-20)

### R1 Linkage (agent audit 2026-12-20, sample checked)

**Coverage**
- 496 backend routes; about 450 have a live frontend caller, including every teacher area: quiz editor, banks,
  exam templates, assessments, gradebook, grading, accommodations, modules, statistics.
- **No frontend call hits a missing route or the wrong method** (412 of 424 call sites resolved; the 12 dynamic ones
  checked by hand).
- No orphan pages: the unlinked ones are redirects, e-mail links, OAuth or payment returns, and offline.

**Gaps users can see** (each goes into the slice named)
- R6: `POST …/assessments/{a}/structure-unlock`. The wrapper `unlockAssessmentStructure` is never called, so the
  template owner has no unlock button.
- R8: org shared bank detail (`GET /org/{o}/shared-banks/{b}`, questions, passages). The wrappers are unused, and a
  shared bank cannot be opened.
- R6: course videos. Teachers can only upload: there is no list, rename, delete or captions in the UI (the content
  studio renames and uploads captions by API).
- R5: `PATCH /me/lms` {locale} (`patchMe`) is never called. Switching the language does not change the language of
  e-mails.
- R8: roster import history (`GET /org/{o}/roster-imports*`) has no screen.
- Later: admin taxonomy writes and the two retention sweeps (owner/ops tools; the sweeps also run in maintenance).

**Found during the sign-in check (2026-12-20, pre-existing):** React `useId` values differ between the server and
the client on the auth pages (form field ids too). This gives a hydration error in the console: some component
renders a different tree on the server than in the browser. Fix in R5, with a test that the console has no
hydration error.

**Cleanup** (R5)
- Dead wrappers: `createQuizQuestion`, `getMyAssignment`, `listTranslations`, `getMyAccess`, `listPlatformTemplates`.
- The unused component `examPrep/TestLibrary.tsx`.
- The legacy `POST /courses/{c}/files` (replaced by course-files): retire it with its route inventory entry and tests.

### R2 Teacher tests (agent audit, key claims checked in code)

**Verdict**
- The question card editor is good: types incl. comparison, `$…$` math with preview, images, points, order, sections,
  drafts, «Проверить на ошибки», preview.
- What is around it is not:
  - four staff pages per test;
  - two kinds of «publish»;
  - no retake button;
  - no rescore after a key fix;
  - ORT exams cannot open a question from the test.

**Page map**
- Outline row → `/assessments/{id}/edit` (tabs Вопросы / Настройки / Предпросмотр).
- Overview `/assessments/{id}`: a second publish panel with five buttons, «Версия 1», «1. Часть 1».
- The Задания list → `/assignments/{id}`: its own Настройки, the only place with «Исключения для учеников».
- Results under `/attempts`.
- The same questions can also be edited in «Банки вопросов».
- Per-question statistics are reachable only from Аналитика.

**Clicks from «Содержание»**

| Job | Clicks | Friction |
|---|---|---|
| New test with 3 questions | about 14 | inline create does not open the editor |
| Fix a typo | 4–6 | ORT: about 9+, through the bank |
| Add an image | 7–8 | — |
| Change the time limit | 4–5 | needs a republish nobody mentions |
| See scores | 2 | — |
| One student retake | 7–8 | hidden in Задания → Настройки → Исключения |

**Broken**
1. No rescore of submitted attempts after a key fix: `regrade.py` recomputes scheme and late values only. The teacher
   edits points by hand, attempt by attempt.
2. ORT/preset exams: `SectionBuilder` rows can only edit random groups (`ItemRow.tsx:127`). A question cannot be
   opened from the test.
3. Retake: tests allow 1 attempt (`allowed_attempts` default 1). The extra-attempt override is not linked from the
   editor or the results. «Аннулировать» (irreversible) is the visible substitute.

**Confusing**
4. Publishing and settings live on two pages each; results on three; preview in three.
5. The outline switch is item visibility, not the test's state: a draft test shows a blue ON switch.
6. Words:
   - «Конструктор экзамена» for a small quiz; «Редактирование»; «Версия N»;
   - «Есть новая версия» (means: edited in the bank, republish);
   - «Проверить на ошибки» vs «Проверить перед публикацией»;
   - «Текст» (= reading passage);
   - «Попытки» vs «Результаты».
7. Saving a date marks «Неопубликованные изменения», although dates apply without republishing.
8. The editor tab is not in the URL.

**Fix plan (into R6; rescore needs the architect)**
- **One test screen**: `/assessments/{id}` with tabs in the URL Вопросы · Настройки · Результаты · Статистика.
  - Header: state chip, «Как видит ученик», one publish button.
  - `/edit`, `/attempts` and the quiz assignment page redirect into it. The overview and its second panel go.
  - Version history moves into Настройки, collapsed.
- **One Настройки form**: the assignment fields merged in, «Исключения для учеников» at the end, «Сохранить как
  шаблон» in «⋯».
- **Результаты**: «Дать ещё попытку» on each row; «Аннулировать» only inside an attempt, with plain words.
- **Rescore**: when a republish changes keys or points, the confirm dialog offers «Пересчитать сданные работы».
  Grade events stay append-only; architect design first.
- **ORT/preset exams** use the same card editor with the structure locked (section order, timers and scoring stay
  fixed, rule 9). ORT screenshot baselines are re-approved. The minimum fallback is an «Изменить» link per row.
- Inline create opens the editor.
- Date and code changes do not need a republish; after a save that does, the toast says so.
- The outline row shows «Черновик» / «Есть изменения» from the test itself.
- One word per thing: «Результаты», «Тест не опубликован», «Текст для чтения».
- **e2e to add**:
  - outline → editor; image upload; math and comparison cards;
  - time limit;
  - republish after attempts, with the rescore;
  - results → extra attempt → retake; the ORT card editor.
