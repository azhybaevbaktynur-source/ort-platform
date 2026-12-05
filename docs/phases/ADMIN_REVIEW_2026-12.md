# Admin pages review (owner item 10, 2026-12-05)

**What was tested.** I opened every platform-admin page (`frontend/src/app/[lang]/admin/**`: overview, Pro users,
paid exams, plans and settings, gift codes and one batch, audit log, catalog (4 tabs), courses and one course
(participants opened), exam templates and one template, health, organizations and one organization (all 9 tabs),
data requests, security, services, storage, the old teacher-requests link (it redirects), teachers (2 tabs), users and
one user (menus and dialogs)). I also tried bad IDs and an unknown admin URL.

**How.** I used the e2e scratch stack (`scripts/e2e_backend.sh`: `env -i`, fresh SQLite, `EMAIL_PROVIDER=console`,
the full e2e seed) on ports 8130/3130, with a production build of `lms` (`next start`). I added two gift-code batches,
3 manual Pro grants, one blocked account and a data request. Everything was in **ru**, at 1440 and 375 px, in the
system Chrome through Playwright. I logged browser console errors and failed requests and read the code only to confirm
findings. The console was clean on every page except the 404 page (row 7). No page scrolls sideways at 375 px.
Screenshots (not in git): `/tmp/admrev_shots/` (pages) and `/tmp/admrev_shots/act/` (actions, error states).

**Not tested:** the login that requires two-step verification (the scratch server runs `ADMIN_MFA_REQUIRED=false`;
`admin-mfa*.spec.ts` covers it), live usage numbers on Services (the scratch stack has no provider tokens), the R2
check and real email sending, ky/en, and the destructive confirmations (delete course, suspend organization, run the
cleanup). I opened those dialogs but did not confirm them.

## Ranked findings

Broken first, then by value to the owner. Size: S ≈ hours, M ≈ a day or two, L ≈ more.

| # | Page | Problem | One-line fix | Size |
|---|------|---------|--------------|------|
| 1 | Audit log (+ Organization → Журнал) | **Broken (English in ru):** most actions show as raw codes: `access.grant`, `access.batch_create`, `access.tier_set`, `course.listing.approve`, `course.listing.request`, `organization.member.add`, `organization.create`, `exam_template.publish`, `invitation_created`. Only 19 of the ~60 audited actions have a label (`platformAdmin.auditActions`). | Add en/ky/ru labels for every audited action, plus a test that fails when an action has no label. | M |
| 2 | Audit log | **Broken for a non-technical reader:** the object column shows `user usr_13275b01248f` or `course 990c9077-…` (no name, no link), and «Детали» opens raw JSON (`pass_id`, `ends_at`, `null`). | Show the target's name with a link to its admin page, and show the details as labelled rows in ru. | M |
| 3 | Organization → Журнал | **Broken:** the tab lists only entries whose target is the organization, so «добавлен в организацию» and other member events for that school are missing. The seeded lyceum shows 1 entry; 4 member additions exist with `details.organization_id`. | Filter by organization id, either on the target or in the details. | S |
| 4 | Course → Участники | **Broken:** the «Статус» column prints the raw value `active` for everyone, and the participant rows do not link to the person's page. | Translate the enrolment state, and link each row to `/admin/users/{id}`. | S |
| 5 | Users/[id], Organizations/[id], batches/[id] | **Broken message:** a wrong or old user link says «Пользователь с таким email не найден». A broken organization link says «Некоторые поля заполнены неверно. Проверьте форму». Every not-found page offers «Повторить», which cannot help. | Use a 404 empty state that says the item was not found and links back to its list. | S |
| 6 | Gift codes → batch | **Broken breadcrumb:** «Админ-панель › Пользователи Pro › Подарочные коды › …». A batch does not belong under Pro users. | Use the crumb «Админ-панель › Подарочные коды › batch». | S |
| 7 | Any unknown URL (incl. `/ru/admin/…`) | **Broken:** the 404 page throws React error #418 (hydration mismatch) on every route I tried, and inside `/admin` it drops the admin navigation. | Fix the text mismatch on the not-found page, and add `admin/not-found.tsx` so the admin navigation stays. | S |
| 8 | Overview → «Требует внимания» | **Missing:** the box shows teacher requests, the catalog, code reveals, health and the database, but not the item 9 usage cards in yellow or red, a failed or missing backup, or deletion requests near or past their deadline. The owner has to open three pages to learn that something is wrong. | Add those three rows; each links to Services or Data requests. | M |
| 9 | Users/[id] | **Missing:** the page shows only a count («Активные записи: 1»). It does not say which courses the person is in, and the admin cannot add or remove them from a course. This is the most common support question. | Add a «Курсы» card listing the person's enrolments (course, since, status, link), with add and remove actions. | M |
| 10 | Audit log, Users/[id] | **Missing:** the log filters need raw input («Действие» = `course.delete`, «ID исполнителя» = `usr_…`), and there is no date range. A person's page has no «what happened to this account». | Filter by person (name or email), pick the action from a list, add a date range, and add a «История» link on the user page filtered to that person. | M |
| 11 | Pro / codes | **Missing:** there is no sales view. The owner cannot see how many codes were sold or redeemed, how much Pro was granted by hand, or the expected income per month. Prices exist in «Тарифы», but nothing adds up sales. | Add a «Продажи» card on Pro users: codes sold and redeemed, and manual grants per month, multiplied by the plan prices. | M |
| 12 | Overview | **Missing:** the overview has only totals. There is no trend for sign-ups, active students or tests per day or week, so the owner cannot see whether the launch is growing. | Add one small 30-day chart (sign-ups, active students, submitted tests) from existing tables. | M |
| 13 | Courses, Course/[id] | **Missing:** the admin course page has no «Открыть курс» link to the course content, and it does not show the organization. The course list has no organization column and no status or catalog filter (22 courses, search only). | Add «Открыть курс» and an organization row on the course page, and an organization column with status and catalog filters on the list. | S |
| 14 | (no page) | **Missing:** the admin cannot reach all students: no banner on the student home and no email to everyone (for example, «the new ORT test is out» or downtime). | Add a platform announcement (banner on the student home, optional email through `email_queue`), with en/ky/ru. | L |
| 15 | Платные экзамены | **Confusing:** each course row shows the label «Тренировки бесплатны» next to a switch that is **off**. It reads as if practice is already free. | Rename the label to «Сделать тренировки бесплатными» and show the state («Платные» / «Бесплатные») next to the switch. | S |
| 16 | Запросы о данных | **Confusing:** export requests sit under «Ожидают» with only «Отклонить», but the student downloads the export without the admin. They look like work for the owner. | Show exports as «Ученик скачивает сам» (no action), or keep them out of «Ожидают», and link each email to the person's page. | S |
| 17 | Users/[id] | **Confusing:** the main button on every student's page is «Сделать преподавателем», and a large «Добавить в организацию» card defaults to the role «Преподаватель». Both work against the decision to keep teacher and student accounts separate, and they are easy to click by mistake. | Move both into the «…» menu; make «Выдать Pro» the main button for students. | S |
| 18 | Navigation, several pages | **Confusing names:** «Pro» vs «Доступ к экзаменам» (user card) vs «Есть доступ к экзаменам» (filter). «Подарочные коды» are actually «проданы». The menu item «Состояние сервиса» opens a page titled «Состояние системы». «Хранилище» opens «Файловое хранилище». | Choose one name each (Pro, «Коды Pro», «Состояние системы», «Хранилище») and use it in the menu, page titles and filters. | S |
| 19 | Catalog «В каталоге», Courses | **Confusing:** an unpublished draft («Мастеркласс E2E», 0 tests, 0 lessons) is marked «В каталоге» and has no «Открыть» button, unlike the other rows. | Mark it «В каталоге после публикации» (or hide it until published) and keep «Открыть» on every row. | S |
| 20 | Teachers | **Confusing:** organization admins who do not teach are listed with status «—». The platform's ORT system account shows a red «Заблокирован» badge, which looks like an incident. | List only people with a teacher status, or label admins «Админ организации»; show the system account as «Системный» without the red badge. | S |
| 21 | All pages at 375 px | **Confusing on a phone:** the admin menu is one horizontal strip of 17 tabs without groups. «Запросы о данных» sits 16 swipes away. | On phones, use the area menu as a sheet with the four groups (Люди, Контент, Pro, Система). | S |
| 22 | Хранилище vs Сервисы | **Duplicate:** the storage page repeats the R2 card on Services, with technical text («Драйвер хранилища: db», «Этот месяц (2026-12)»). | Fold the storage page into Services (keep the R2 check button there); write the month as «декабрь 2026». | S |
| 23 | Сервисы | **Developer text:** the costs card says «Источник: docs/COSTS.md, на 2026-12-05». | Write «Цены тарифов на 05.12.2026» without the file path. | S |
| 24 | Overview | **Duplicate:** one health problem appears twice, as an attention row («Проверки состояния с ошибкой 1») and as the status line («Проблем: 1»). The «…» menu only repeats two menu items. | Keep only the attention row (with a link), and drop the status line and the «…» menu. | S |
| 25 | Organizations | **English in ru:** the platform organization is called «Platform» / `platform` (`PLATFORM_ORG_NAME` default) unless it is set on Render. | Rename it to «BilimSpace» in the organization settings (data only) and change the config default. | S |
| 26 | Exam templates | **Confusing:** the list has no owner or organization column, so the owner cannot tell whose template it is. The editor ends with a raw «Дополнительно (JSON)» field, which a non-technical owner can break. | Add an «Организация / автор» column; show the JSON field only behind an «Для разработчиков» toggle. | S |

## Fine as is

No findings on: Security (two-step setup, sessions), «Тарифы и настройки», the gift code list and the new-batch
dialog, the code reveal and «Ещё» menu (CSV, revoke), «Пользователи Pro» (tabs, search, the «Выдать Pro» dialog with
search by name or email), the organizations list and «Создать организацию», the other organization tabs, the users
list and search (works at 375 px), the teacher requests tab, the old `/admin/teacher-requests` redirect, and the health
page's checks.

## Session 1 results (2026-12-05; branches adm-a…adm-d merged into `lms`, deployed from 2310658)

| # | Before | After |
|---|--------|-------|
| 1 | 19 of 98 audited actions labelled; the rest raw codes | all 98 in `audit/actions.py` with en/ky/ru labels; `test_audit_actions.py` fails on an unlabelled write; unknown → «Другое действие» |
| 2 | object = raw id, «Детали» = raw JSON | name + link to its admin page (user, course, organization, batch), deleted → «удалено»; details as labelled rows, JSON behind «Для разработчиков» |
| 3 | org Журнал matched only the org itself | also entries with `details.organization_id` (paginated) |
| 4 | status `active`, only active people, no link | every state translated, each name links to the person page |
| 5 | «email не найден» / «поля заполнены неверно» + «Повторить» | API 404 (`organization_not_found`, `batch_not_found`) and one not-found state with a link back to the list |
| 6 | batch under «Пользователи Pro» | «Админ-панель › Коды Pro › batch» |
| 7 | React #418 on every unknown URL (404 page prerendered once in Kyrgyz); admin nav lost | 404 rendered on the server in the URL's language; admin 404 keeps the admin navigation |
| 15 | «Тренировки бесплатны» next to an off switch | «Сделать тренировки бесплатными» + «Платные» / «Бесплатные» badge |
| 16 | exports under «Ожидают» with «Отклонить» | «Ожидают» lists only deletions (`?kind=`); exports «Ученик скачивает сам»; emails link to the person |
| 17 | «Сделать преподавателем» main button, add-to-org card | «Выдать Pro» main for students; both actions in «…», add-to-org dialog without a preselected staff role |
| 18 | mixed names | «Pro», «Есть Pro», «Коды Pro», «Состояние системы», «Хранилище» in menu, titles, filters (ru/en/ky) |
| 19 | draft marked «В каталоге», no «Открыть» | «В каталоге после публикации»; «Открыть» on every row |
| 20 | org admins with status «—», system account red «Заблокирован» | «Админ организации» label; neutral «Системный» |
| 21 | 17-tab strip on phones | «Меню · page» button opening a sheet with four groups |
| 22 | separate storage page with developer text | R2 card on Services (objects, limits, «декабрь 2026», R2 check); `/admin/storage` → Services |
| 23 | «Источник: docs/COSTS.md» | «Цены тарифов на 05.12.2026» |
| 24 | health problem twice + «…» menu | one attention row |
| 25 | «Platform» | «BilimSpace» in production (backup `backup-2026-12-05-before-org-rename`) and the config default |
| 26 | no owner column, raw JSON field | «Организация / автор» column; JSON behind «Для разработчиков» |

Checks: backend SQLite 5093 passed / 61 skipped, PostgreSQL 5197 passed / 34 skipped + migrations and concurrency 48
passed, `alembic check` clean; tsc and i18n parity (6312 keys) clean; 83 e2e passed (all admin specs incl. new
admin-audit, admin-not-found, admin-people, role-links, student-links, privacy, access, person, mobile-sheets); screens
checked in ru/ky/en at 375 and 1440 px. Small leftovers: unknown admin URLs answer HTTP 200 (the admin shell renders in the
browser; the page itself is right); the R2 card data still carries an unused `storage_page` field.

## Session 2 results (2026-12-06; branches adm-e…adm-h merged into `adm-int2`, then `lms`)

| # | Before | After |
|---|--------|-------|
| 8 | attention box without usage, backups or deletion deadlines | rows for each Services card in yellow/red (worst metric, %), a failed/missing/stale (> 8 days) backup, and deletion requests overdue or due within 3 days; links to Services / Data requests |
| 9 | user page: only «Активные записи: 1» | «Курсы» card: every enrolment (course link, role, status, since), «Добавить в курс» (published course, as student) and «Убрать из курса»; audited |
| 10 | raw «Действие» / «ID исполнителя» inputs, no dates | person picker (name or email; acted or is the subject), action list with labels, UTC date range, filters in the URL; «История» on the user page |
| 12 | totals only | «Последние 30 дней» chart: sign-ups, active students, submitted tests per UTC day |
| 13 | no link to the course, no organization, search only | «Открыть курс» (when the admin can open it) and «Организация» row; list with organization column, status and catalog filters |
| 14 | no way to reach all students | Admin → Объявления: banner on the student home (ru/ky/en, info/warning, dates, archive) and optional email, 200 a day, progress «отправлено N из M», cancel |

Checks: see the deploy note in `docs/HANDOFF_NEXT_AGENT.md` §0. Not in this round: #11 sales view (Finik payments work).
