# Usage and cost monitoring in Admin → Services (design, 2026-12-05, Fable; owner item 9)

**Status:** built (slices usage-s1/s2/s3) and deployed 2026-12-05, `main` 14acffa, worker version fb9f4da4. Live
provider calls not yet checked: they wait for the owner's tokens (§9).

Owner goal: "I never want to pass a free or included limit by surprise." Extends `2026-11-09_INFRA_PANEL_DESIGN.md` (the
Services page, `app/lms/infra/`, `infra_snapshots`, migration 0031): every service against its plan limit with
% used and the reset date, levels 70 / 90 %, email alerts to platform admins at 70 and 90 % (one per metric and
level per day), last backup with an 8-day alert, read-only tokens only, en/ky/ru. Provider facts were read on
**2026-12-05** from the pages cited in §9; anything marked *unverified* was not found on an official page.

## 1. Levels (replaces 80 / 95)
`cards.WARNING_PERCENT = 70.0`, `CRITICAL_PERCENT = 90.0`: `ok` < 70 %, `warning` ≥ 70 %, `critical` ≥ 90 % for
every plan metric (`cards.level`). One rule, not two: the 80 / 95 constants, docstrings (`cards.py`, `schemas.py`,
`infra.ts`) and the test fixtures at 85 % change with it. **Exception, kept by default:** the database (Neon
storage metric and the capacity block) keeps `capacity.db_level` (notice 50, warning 70, critical 85 %, plus the
exams-that-fit rule, DB_STORAGE_REVIEW 7): a database that stops accepting writes is worse than an overage bill,
and 85 % of 1 GB leaves ~4 months of today's growth. Owner question Q1 (§8). `notice` stays database-only.

## 2. Metrics per provider (exact calls; fields kept are allow-listed, no personal data)
Provider key ≤ 16 chars = `infra_snapshots.provider`. Each module keeps the contract of `providers/__init__.py`
(`NAME`, `connection()`, `dashboard_url()`, `fetch(client) -> dataclass`). New: `period_end()` is computed in
`cards.py` from the payload (`reset_at` per metric, §4). A metric the provider's API does not expose keeps
`value=None, limit=<plan>, measured=False`: the card shows the limit, "the API does not report usage" and the link.

| Provider (key) | Calls per refresh | Metric key: value / limit, unit | Reset |
|---|---|---|---|
| **Cloudflare Workers (`workers`, new)** `providers/workers.py` | 1 × `POST https://api.cloudflare.com/client/v4/graphql`, `Authorization: Bearer CLOUDFLARE_API_TOKEN`; query `viewer.accounts(filter:{accountTag}) { workersInvocationsAdaptive(limit: 10000, filter: {scriptName: $script, datetime_geq: $start, datetime_leq: $now}) { sum { requests errors } dimensions { date } } }`, `$script = CLOUDFLARE_WORKER_NAME` (default `ort-web`), `$start` = period start. CPU: the docs tutorial shows only `quantiles { cpuTimeP50 cpuTimeP99 }`; a `sum { cpuTimeUs }` field is reported by a third-party schema mirror only (*unverified*). S1 runs one introspection query (`__type(name: "AccountWorkersInvocationsAdaptiveSum")`) against the live schema before fixing the field; if absent, `cpu_ms` = Σ(requests × cpuTimeP50)/1000 per day, flagged `estimated` | `requests`: Σ requests / 10,000,000 `requests`; `cpu_ms`: Σ CPU / 30,000,000 `ms`; `errors`: Σ errors, no limit | Workers Paid included usage is monthly and resets on the subscription renewal day (the day the owner subscribed; the pricing page says so for D1, Workers "monthly basis"). Setting `WORKERS_BILLING_DAY` (int, default 1); the card shows "сброс {date}" |
| **Render (`render`)**, extended | existing 2 GETs + `GET https://api.render.com/v1/metrics/bandwidth?resource={RENDER_SERVICE_ID}&startTime={month start}&endTime={now}` → `[{labels, values: [{timestamp, value}], unit}]`; keep Σ `value` and `unit` (the spec does not fix the unit; `GB` in the example): convert to bytes by `unit` ∈ {B, KB, MB, GB}, else `bad_response` | `bandwidth`: Σ / 5 GB (Hobby workspace, 5,000,000,000 B decimal) `bytes`; `instance_hours`: not in the API → `measured=False`, limit 750 h (Free instance; `None` when `plan != free`); `build_minutes`: not in the API → `measured=False`, limit 500/month | Calendar month (Render: "reset to 750 at the start of each month"); bandwidth and build minutes "per month", day not stated → first of next month (*assumed*) |
| **Neon (`neon`)**, extended | existing 2 GETs | existing `storage` (db_level), `compute` / 100 CU-h, `branches`; `data_transfer`: `data_transfer_bytes` / 5,000,000,000 (Free: "5 GB per project per month") `bytes` | `consumption_period_end` (already in the payload as `period_end`) for compute and transfer; storage and branches have no reset (`reset_at=None`, `period="none"`) |
| **R2 (`r2`)** | existing 1 GraphQL POST | existing `storage` / 10 GB, `class_a` / 1,000,000, `class_b` / 10,000,000 | First of next month (R2: "included usage is on a monthly basis"; the query already starts on the 1st) |
| **Backup = Backblaze B2 + GitHub (`backup`, new)** `providers/backup.py` | (a) B2 native API, read-only key: `GET https://api.backblazeb2.com/b2api/v3/b2_authorize_account` (Basic `keyId:applicationKey`) → `apiInfo.storageApi.apiUrl`, `allowed.buckets[0].id` (a bucket-restricted key returns its bucket); `POST {apiUrl}/b2api/v3/b2_list_file_names` `{bucketId, prefix: "db/", maxFileCount: 1000}` → per file keep `fileName` (our own pattern `db/ort-YYYY-MM-DD-<12 hex>.dump.age`), `contentLength`, `uploadTimestamp`. 2 Class C calls, free. (b) `GET https://api.github.com/repos/{GITHUB_REPO}/actions/workflows/backup.yml/runs?per_page=5&status=completed` (+ `Authorization: Bearer GITHUB_API_TOKEN` when set; `X-GitHub-Api-Version: 2022-11-28`); keep per run `conclusion`, `run_started_at`, `html_url`, `event` | `storage`: Σ contentLength / 10,000,000,000 `bytes` (B2 "first 10 GB always free"; the bucket holds only backups); `copies`: count, no limit; details: `last_backup_at` (newest uploadTimestamp), `last_backup_bytes`, `last_backup_key`, `last_run_conclusion`, `last_run_at`, `last_run_url`, `days_since` | None (storage is not periodic). Flags: `backup_stale` (critical) when no object newer than 8 days (`BACKUP_STALE_DAYS = 8`; B2 is the truth: a green run that uploaded nothing counts as missing); `backup_failed` (warning) when the newest completed run is not `success` but a fresh object exists; `no_backup_yet` (warning) when the listing is empty. GitHub unreachable or rate-limited → B2 figures stay, flag `runs_unavailable` (ok level) |
| **Brevo (`email`)**, extended | existing `GET /v3/account`; replace `aggregatedReport?days=1` by `?startDate={today}&endDate={today}` (UTC) so "today" is a calendar day, not a rolling 24 h | existing `sent_today` / 300 (Free; the API does not return the cap) | Next 00:00 UTC (Brevo: "resets daily", time zone not stated, *assumed UTC*); `period="day"` |
| **Sentry (`sentry`, new)** `providers/sentry.py` | `GET {SENTRY_API_BASE}/api/0/organizations/{SENTRY_ORG_SLUG}/stats_v2/?field=sum(quantity)&groupBy=category&groupBy=outcome&category=error&outcome=accepted&start={period start}&end={now}&interval=1d`, `Authorization: Bearer SENTRY_API_TOKEN`; keep `groups[].totals["sum(quantity)"]` | `errors_month`: Σ accepted errors / 5,000 (Developer plan) `count` | Monthly on the billing period; its day is not in the API → `SENTRY_BILLING_DAY` (default 1). Off (`SENTRY_DSN` empty) → `unavailable` |
| **Vercel (`vercel`)**, rollback until 2026-12-18 | existing 3 GETs; no usage API on Hobby | plan + last production deploy (D-I5-6); card lists the Hobby allowances as `measured=False` metrics: `fast_data_transfer` 100 GB, `cdn_requests` 1,000,000, `function_invocations` 1,000,000, `active_cpu` 4 h | Hobby "has no billing cycles"; a 30-day pause when exceeded → `period="none"`. Flag `rollback_until` (ok) with the date; the card is dropped when the owner removes `VERCEL_TOKEN` |

Request budget: ≤ 16 provider requests per refresh (was 12); GitHub unauthenticated is 60/h per IP and Render's
egress IP is shared, so `GITHUB_API_TOKEN` is **recommended but optional** (5,000/h when set); without it a 403/429
only sets `runs_unavailable`, never an error card. B2 and GitHub calls run in the same 6 s bound, in one thread.

## 3. Plugging in
`service.PROVIDERS = {"neon", "render", "vercel", "r2", "email", "workers", "backup", "sentry"}` (order = card order);
`_ensure_rows` inserts the new rows on first read, `cards.build` gains `_workers`, `_backup`, `_sentry` branches
(`_render`, `_neon`, `_email` extended); `providers/__init__.py` gains `ERROR_CODES += ("partial",)` for the backup
card when GitHub failed but B2 answered. `InfraSnapshot` is unchanged (payload = dataclass `asdict`). Config
(`config.py`, I5a block): `CLOUDFLARE_WORKER_NAME="ort-web"`, `WORKERS_BILLING_DAY=1`, `BACKUP_B2_KEY_ID`,
`BACKUP_B2_APPLICATION_KEY`, `BACKUP_B2_BUCKET` (name, for the dashboard link), `GITHUB_REPO=
"azhybaevbaktynur-source/ort-platform"`, `GITHUB_API_TOKEN=""`, `SENTRY_API_TOKEN`, `SENTRY_ORG_SLUG`,
`SENTRY_API_BASE="https://de.sentry.io"` (EU region org; *not re-read*), `SENTRY_BILLING_DAY=1`,
`BACKUP_STALE_DAYS=8`. Dashboard links: Workers `https://dash.cloudflare.com/{account}/workers/services/view/{name}`,
B2 `https://secure.backblaze.com/b2_buckets.htm`, Sentry `https://{org}.sentry.io/settings/billing/`.

## 4. Schema changes (`schemas.py`, `infra.ts`)
`MetricOut` += `reset_at: Optional[datetime]`, `period: Literal["month","day","none"] = "none"`, `measured: bool = True`,
`estimated: bool = False`; `unit` += `ms`, `minutes`, `hours`. `FlagOut` += `at: Optional[datetime]` (backup dates).
`InfraOut` += `alerts: {last_check_at: Optional[datetime], sent_today: [{metric_key, level, sent_at}], thresholds:
{warning: 70, critical: 90}}` (read from `infra_alerts`, §5). `CardStatus` unchanged. `capacity.level` unchanged.

## 5. Alerts
**What alerts.** Every metric with `measured=True` and `level ∈ {warning, critical}` (key `{provider}.{metric}[.{source}]`,
R2 uses the larger of Cloudflare/counter as today) and every flag of level warning/critical (`backup.backup_stale`,
`render.suspended`, …). The database follows its own level (so `neon.storage` warns at 70 % and is critical at 85 %).
**Dedup**: at most one email per `(metric_key, level)` per UTC day, so a metric stuck at 72 % mails once a day
(Q3: owner may prefer "on change only"). Going from warning to critical the same day mails again (another level).

**Storage: new table `infra_alerts`, migration `0037_infra_alerts`** (head after `0036_course_videos`):
`metric_key varchar(64), level varchar(16), sent_on date, sent_at timestamptz not null, percent float null,
value float null, recipients int not null, PRIMARY KEY (metric_key, level, sent_on)`. The PK is the lock:
`INSERT … ON CONFLICT DO NOTHING` (pg/sqlite dialect insert as `service._ensure_rows`), rowcount 1 → this caller
sends; the admin button, a retried workflow and a double cron can never send twice. Rejected: a JSON row in
`platform_settings` (read-modify-write races between the cron and an admin refresh; no per-row history). A new
maintenance task `infra_alert_purge` (safe, `maintenance/service.TASKS`) deletes rows older than 90 days.
SQLite picks the table up via `create_all`; downgrade drops it. No personal data (keys and numbers only).

**Endpoint** `POST /api/v1/internal/infra/alerts` (new `infra/alerts_router.py`, header `X-Sweep-Token` =
`ATTEMPT_SWEEP_TOKEN`, same `_check_token` 404 as `/internal/maintenance`; policy row
`("POST", "/api/v1/internal/infra/alerts"): "internal_token"` in `INFRA_ALERT_POLICIES`, merged in
`route_inventory.py` like `MAINTENANCE_POLICIES`). Body none; `?dry_run=1` evaluates and reports without inserting
or sending. Flow: `service.refresh(db)` (TTL 20 min honoured; a 2-hourly cron is always stale) → `service.read(db)`
→ `alerts.evaluate(out) -> [Candidate(metric_key, level, percent, value, reset_at, provider)]` → per candidate
the dedup insert → recipients = `users` with `is_platform_admin AND disabled_at IS NULL AND email_verified`,
grouped by `locale` (`_auth_lang`: en/ru/ky, fallback ky) → **one email per admin per run** listing all new
candidates (subject carries the worst level and count) via `email_queue.deliver("infra_alert",
email_service.send_usage_alert_email, to_email, lang, lines)` with `background=None`; `deliver` never raises.
Response `{checked_at, candidates: n, sent: [{metric_key, level}], deduplicated: n, recipients: n, errors: [...]}`.
Also stored in `platform_settings` key `infra.alerts_last_check` (`{checked_at, candidates, sent, errors}`) for
the page's "last check". Audit: a token run has no actor (as maintenance); nothing to audit.

**Email text**: backend emails are Python dicts per language (`email_service._VERIFY_TEXTS` pattern), not the
frontend JSON; add `_USAGE_ALERT_TEXTS[lang]` with `subject_warning`, `subject_critical`, `intro`, `line`
(`{service} · {metric}: {value} из {limit} ({percent} %), сброс {reset}`), `backup_line`, `footer_link`
(`{FRONTEND_URL}/{lang}/admin/services`), plus `_METRIC_NAMES[lang][metric_key]`. Metric values are formatted
server-side (bytes → GB with one decimal). The mail names no token, URL with credentials or person.

**Schedule**: new `.github/workflows/usage-alerts.yml`, cron `20 */2 * * *` (every 2 h at :20; GitHub cron is free
on a public repo and may delay runs), `workflow_dispatch`, pattern of `maintenance.yml` (secret `SWEEP_TOKEN`,
`vars.API_ORIGIN`, two tries, one issue "Usage alerts: check failed" opened/closed). Why 2 h and not hourly: each
run wakes Neon (`infra_snapshots`, `infra_alerts`) and a wake costs about 5 idle minutes × 0.25 CU ≈ 0.02 CU-h;
12 runs/day ≈ 7.5 CU-h/month worst case against 100 (Q4; hourly would be 15). Why not 04:30 only: Brevo's cap
is daily and R2/Workers can move 20 % in a day during an exam. The admin's manual refresh also evaluates alerts
(same dedup) so an owner looking at the page gets the mail too. No in-process fallback timer (Render Free sleeps).

## 6. Last backup (card `backup`, §2)
Source of truth is the B2 listing (size, date, count), not the run: GitHub's runs API has neither size nor the
uploaded key, step summaries are not readable through REST, and artifact download needs auth. The runs API adds
"OK / failed" and the run link. Cost: 2 Class C calls per refresh (free on B2), ≤ 1 GitHub request. Public repo:
the runs API works unauthenticated (checked 2026-12-05: 200, `x-ratelimit-limit: 60`, latest run 47129926664
`success`). Rule: `backup_stale` critical when `now − last_backup_at > 8 days`; the alert key is `backup.backup_stale`.
The card: "Последняя копия: 3 дек. 2026, 2,55 МБ, OK · 2 дня назад · 1 копия · B2 2,55 МБ из 10 ГБ".

## 7. Frontend (S3)
`ServiceCard`: a reset line per metric (`infra.resetAt` "сброс {date}" / `infra.resetsDaily`), `measured=false`
renders the limit with `infra.notMeasured` and no bar, `estimated` adds "≈". New `BackupCard` branch inside
`ServiceCard` for `provider === "backup"` (details above; tone from flags). Page header: `AlertsLine`
("Оповещения: проверено {when} · сегодня отправлено {n}" or "ещё не проверялось", with the 70/90 thresholds).
`infra.ts`: types of §4, `INFRA_ENV` += `workers: ["CLOUDFLARE_API_TOKEN","CLOUDFLARE_ACCOUNT_ID","CLOUDFLARE_WORKER_NAME"]`,
`backup: ["BACKUP_B2_KEY_ID","BACKUP_B2_APPLICATION_KEY","GITHUB_API_TOKEN"]`, `sentry: ["SENTRY_API_TOKEN","SENTRY_ORG_SLUG"]`.
i18n (`infra.*`, en/ky/ru, parity script): `provider.{workers,backup,sentry}.{name,role}`, `metric.{requests,cpu_ms,
errors,bandwidth,instance_hours,build_minutes,copies,errors_month,fast_data_transfer,cdn_requests,function_invocations,
active_cpu}`, `flag.{backup_stale,backup_failed,no_backup_yet,runs_unavailable,rollback_until}`, `resetAt`,
`resetsDaily`, `notMeasured`, `estimated`, `units.{ms,minutes}`, `backup.{last,size,ok,failed,daysAgo,copies}`,
`alerts.{title,lastCheck,never,sentToday,none,thresholds}`, `error.partial`, `level.*` texts updated for 70/90.
UX check 375 / 1440 / 1920 ru by the orchestrator (cards grid is 1 / 2 / 3 columns already).

## 8. Alternatives to discuss (owner), each with the safe default
- **Q1** Database thresholds: keep 50/70/85 + exams-that-fit (default) or 70/90 like the rest.
- **Q2** Billing days: `WORKERS_BILLING_DAY`, `SENTRY_BILLING_DAY` default 1; the owner reads the renewal day in each dashboard and sets the env, else month-to-date from the 1st is shown (an under-count late in the cycle).
- **Q3** Daily repeat while a metric stays ≥ 70 % (default, as asked) vs. mail only on level change.
- **Q4** Cron every 2 h (default) vs hourly (≈ +7.5 CU-h/month on Neon) vs 4-hourly.
- **Q5** GitHub token: optional (default: none; unauthenticated 60/h shared IP, degrades to `runs_unavailable`) vs. a fine-grained read-only token for 5,000/h.
- **Q6** Render key: a scoped key with Services/Deploys/Monitoring Read only (default) vs. the "Read only" preset (it can also read env var values and DB credentials: Render's own article says so).
- **Q7** Sentry errors from `stats_v2` (default) vs. no Sentry card until the first paid plan.
- **Q8** Vercel card: keep until 2026-12-18 then the owner removes `VERCEL_TOKEN` (default) vs. drop now.

## 9. Tokens the owner creates (read-only wherever the provider allows it)
| Service | Where (dashboard path) | Token type | Minimum permissions | Render env |
|---|---|---|---|---|
| Cloudflare (Workers + R2) | dash.cloudflare.com → My profile → API tokens → Create custom token | Account API token, TTL 1 year | **Account · Account Analytics · Read** (existing). The GraphQL auth page names only this permission; it does not list datasets, so Workers coverage is confirmed by the first call (S1 smoke; *unverified in docs*) | `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID` (existing), `CLOUDFLARE_WORKER_NAME` (default `ort-web`), `WORKERS_BILLING_DAY` |
| Render | Dashboard → Account settings → API keys → Create API key → workspace of `ort-platform` | Scoped (fine-grained) API key | Start from **Clear all**, then **Services: Read**, **Deploys: Read**, **Monitoring: Read**. A read-only key exists (preset "Read only") but it also reads env var values and Postgres credentials: do not use the preset | `RENDER_API_KEY`, `RENDER_SERVICE_ID` (existing; replace the current key if it is unscoped) |
| Neon | Console → organization → Settings → API keys → Create new → Project-scoped → `noisy-sound-20763725` | Project-scoped key | **Editor on that project** (Neon has no read-only keys; project scoping is the narrowest; it cannot delete the project or manage members) | `NEON_API_KEY`, `NEON_PROJECT_ID` (existing) |
| Backblaze B2 | secure.backblaze.com → Account → Application Keys → Add a New Application Key | Application key | Bucket = the backup bucket, **Type of access: Read Only**, File name prefix `db/` (capabilities listBuckets, listFiles, readFiles; the panel only lists) | `BACKUP_B2_KEY_ID`, `BACKUP_B2_APPLICATION_KEY`, `BACKUP_B2_BUCKET` |
| GitHub (optional, Q5) | github.com → Settings → Developer settings → Personal access tokens → Fine-grained → repository `ort-platform` | Fine-grained PAT, 1 year | Repository permission **Actions: Read-only** (metadata read is implied); needed only to raise 60/h to 5,000/h | `GITHUB_API_TOKEN`, `GITHUB_REPO` |
| Brevo | app.brevo.com → profile → SMTP & API → API keys → Generate a new API key → **Restricted access** | Restricted API key, named `panel-2026-12` | Resources **Account: Read** and **Transactional emails / statistics: Read**, everything else None (Brevo restricted keys exist since 2025; the exact resource labels are read in the dialog). The sending key `render-2026-12` is **not** reused: a leak of the panel key then cannot send mail | `BREVO_PANEL_API_KEY` (new; `providers/email.py` prefers it and falls back to `BREVO_API_KEY` so the card keeps working until the owner creates it) |
| Sentry | sentry.io (EU org) → Settings → Developer Settings → Custom Integrations → Create new internal integration (permissions editable later) | Internal integration token | **Organization: Read** (`org:read`, required by `stats_v2`); Project: Read optional | `SENTRY_API_TOKEN`, `SENTRY_ORG_SLUG`, `SENTRY_API_BASE` (default `https://de.sentry.io`), `SENTRY_BILLING_DAY` |
| Vercel (until 2026-12-18) | Account → Settings → Tokens, scope = the account/team of the project, expiry ≤ 2026-12-31 | Access token | Vercel tokens have no read-only flag (existing situation); delete it when the rollback ends | `VERCEL_TOKEN`, `VERCEL_PROJECT_ID`, `VERCEL_TEAM_ID` (existing) |

Services without a usage API (the card shows the limit, the link and says so): Render instance hours and build
minutes, Vercel Hobby usage, Brevo's daily cap (constant 300), B2 account usage (derived from the listing).

## 10. Costs rows (`costs.py`, `docs/COSTS.md`, together; the drift test)
`AS_OF = "2026-12-05"`. Change: `vercel` → plan "Hobby (rollback until 2026-12-18)", 0; `sentry` → plan "Developer",
0 (`SENTRY_DSN` set since 2026-12-03), next "Team", 29, "month" (verified on the pricing page). Add:
`CostRow("workers", "Cloudflare Workers (frontend)", "Paid", 5, None, None, "usage", verified=True)` ($5 minimum,
10 M requests + 30 M CPU-ms included, then $0.30/M requests, $0.02/M CPU-ms), `CostRow("b2", "Backblaze B2 (backups)",
"Free tier", 0, None, None, "usage", verified=True)` (10 GB free, egress free to 3× storage, Class A/B/C free).
`docs/COSTS.md` gets the same two rows and the two edits; total current = **$5/month**. Render stays "Free" (0)
until the API payload says otherwise; the Render card shows the live `plan`.

## 11. Tests (mocked HTTP; pattern of `tests/lms/test_infra.py`)
- Providers (`httpx.MockTransport`): Workers GraphQL (sum, errors list → `graphql_error`, estimated CPU path);
  Render bandwidth (unit GB / bytes, empty series, 404 → the card keeps service data with `partial`); Neon
  transfer limit; B2 authorize + list (bucket-restricted `allowed`, pagination `nextFileName` ignored above 1,000),
  GitHub runs (success, failure, 403 rate limit → `runs_unavailable`); Brevo `startDate/endDate`; Sentry `stats_v2`
  totals; token strings never in payloads, errors or `caplog`.
- Cards and levels: 69.9 / 70 / 89.9 / 90 → ok/warning/warning/critical; `reset_at` per period type with a frozen
  clock (`WORKERS_BILLING_DAY=15` on the 14th and the 16th); `measured=False` rows have `percent=None`;
  `backup_stale` at 8 days + 1 s, not at 7 days 23 h; `no_backup_yet`; db_level unchanged.
- Alerts: `evaluate` picks only measured warning/critical metrics and hot flags; dedup insert (second run same
  day sends nothing, next day sends; warning→critical same day sends); one email per admin per run, in the
  admin's locale, disabled and unverified admins skipped; `dry_run=1` inserts nothing; the internal route is 404
  without the token; `deliver` failure is listed in `errors` and the dedup row stays (no double mail on retry;
  documented trade-off); isolation: 404/403 for students, teachers, org admins; route inventory lists the route.
- Migration `tests/test_migration_0037.py` (pattern of 0031): table, PK, down/up; SQLite + PG.
- Maintenance: `infra_alert_purge` counts and deletes rows older than 90 days.
- Costs drift test passes against the edited `docs/COSTS.md`; i18n parity; tsc; e2e `admin-services.spec.ts` adds
  a backup card (stale), a `measured=false` metric and the alerts line.

## 12. Slices (strict file ownership)
| Slice | Owns | Depends on |
|---|---|---|
| **S1 backend providers + cards + migration** | `app/lms/infra/{cards,schemas,service,costs}.py`, `providers/{workers,backup,sentry,render,neon,email,__init__}.py`, `models.py` (+ `InfraAlert`), `alembic/versions/0037_infra_alerts.py`, `config.py` I5a block, `docs/COSTS.md`, `tests/lms/test_infra.py`, `tests/test_migration_0037.py` | nothing; **first** |
| **S2 alerts + workflow** | `app/lms/infra/{alerts,alerts_router}.py` (new), `app/api/v1/api.py` one include, `route_inventory.py` one import, `email_service.py` (`send_usage_alert_email`, texts), `maintenance/service.py` (one TASKS row) + `tasks.py` (`infra_alert_purge`), `.github/workflows/usage-alerts.yml`, `docs/runbooks/USAGE_ALERTS.md`, `tests/lms/test_infra_alerts.py` | S1's `InfraAlert` model and `MetricOut` fields (this doc fixes both: S2 can start in parallel against the spec and rebase on S1's first commit) |
| **S3 frontend + i18n** | `frontend/src/lib/lms/infra.ts`, `components/lms/admin/infra/*`, `app/[lang]/admin/services/page.tsx`, `en/ky/ru.json` `infra.*`, `e2e/admin-services.spec.ts` | the §4 schema only (mock API); runs in parallel with S1 |

S1 ∥ S3 from the start; S2 in parallel on the spec, merged after S1. Gates: full backend suite on a scratch DB,
`alembic upgrade head && alembic check` on PG, Neon backup branch before the `main` merge (migration), tsc + parity,
UX check. After deploy the owner creates the §9 tokens; the orchestrator confirms each card turns `ok`, triggers
`usage-alerts.yml` by hand with `?dry_run=1` once, then for real, and checks the mail arrives in the admin's language.

## 13. Sources (read 2026-12-05)
Cloudflare Workers pricing https://developers.cloudflare.com/workers/platform/pricing/ ($5 min, 10 M req, 30 M CPU-ms,
$0.30/M, $0.02/M); Workers GraphQL tutorial https://developers.cloudflare.com/analytics/graphql-api/tutorials/querying-workers-metrics/
(`workersInvocationsAdaptive`, `sum {requests errors subrequests}`, `quantiles {cpuTimeP50 cpuTimeP99}`, scriptName filter);
Analytics token https://developers.cloudflare.com/analytics/graphql-api/getting-started/authentication/api-token-auth/
(Account Analytics Read); R2 pricing https://developers.cloudflare.com/r2/pricing/ (10 GB, 1 M A, 10 M B, monthly).
Render pricing https://render.com/pricing (Hobby: 5 GB bandwidth then $0.15/GB, 500 pipeline minutes); free
https://render.com/docs/free (750 instance hours, reset at the start of each month, sleeps after 15 min); API
https://render.com/docs/api, scoped keys https://render.com/docs/scoped-api-keys (Services/Deploys/Monitoring Read,
"Read only" preset), https://render.com/articles/what-a-read-only-render-api-key-can-still-see; bandwidth endpoint
https://api-docs.render.com/reference/get-bandwidth (`resource`, `startTime`, `endTime`, `[{labels, values, unit}]`).
Neon plans https://neon.com/docs/introduction/plans (1 GB/project, 100 CU-h, 5 GB transfer, 10 branches, monthly
reset of compute and transfer); keys https://neon.com/docs/manage/api-keys (no read-only; project-scoped = Editor).
Backblaze pricing https://www.backblaze.com/cloud-storage/pricing (10 GB free, egress 3×), transactions
https://www.backblaze.com/cloud-storage/transaction-pricing (A/B/C free; `b2_authorize_account`, `b2_list_file_names`,
ListObjectsV2 = Class C), keys https://www.backblaze.com/docs/cloud-storage-application-keys (bucket, Read Only, prefix).
Brevo keys https://help.brevo.com/hc/en-us/articles/209467485 (Restricted access, per-resource Read; via search, page
403 to the fetcher), Free limits https://help.brevo.com/hc/en-us/articles/208580669 (300/day, resets daily), account
https://developers.brevo.com/reference/getaccount (`plan[].type/credits/creditsType`, no daily cap). Sentry pricing
https://sentry.io/pricing/ (Developer 5,000 errors, Team $29/$26), stats https://docs.sentry.io/api/organizations/retrieve-event-counts-for-an-organization-v2/
(`org:read`), tokens https://docs.sentry.io/account/auth-tokens/, scopes https://docs.sentry.io/api/permissions/.
Vercel Hobby https://vercel.com/docs/plans/hobby (100 GB, 1 M CDN requests, 1 M invocations, 4 CPU-h, no billing
cycle). GitHub rate limits https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api (60/h
unauth, 5,000/h PAT), runs https://docs.github.com/en/rest/actions/workflow-runs. **Unverified**: Workers
`sum.cpuTimeUs`; Workers analytics under Account Analytics Read; Render bandwidth unit and the reset day of
bandwidth/build minutes; Brevo reset time zone and the exact restricted-key resource names; Sentry EU base
`de.sentry.io` and the quota reset day; GitHub fine-grained permission name "Actions: Read-only".
