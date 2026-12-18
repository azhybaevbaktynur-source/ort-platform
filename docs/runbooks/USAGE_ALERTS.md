# Usage alerts by email
Design: `docs/archive/2026-12-05_USAGE_MONITORING_DESIGN.md` §5. Code: `backend/app/lms/infra/alerts.py` (evaluate, dedup, mail),
`alerts_router.py` (token route), email texts `backend/app/services/email_service.py` (`_USAGE_ALERT_TEXTS`,
`_METRIC_NAMES`). Workflow: `.github/workflows/usage-alerts.yml`.

**What alerts.** Every measured metric of Admin → Сервисы at `warning` (≥ 70 %) or `critical` (≥ 90 %), and every flag
at those levels (`backup.backup_stale`, `render.suspended`, `r2.counter_drift`, …). The database keeps its own levels
(warning 70 %, critical 85 %). R2 counts the larger of Cloudflare and our counter. Not alerted: metrics the provider does
not report (`measured=false`), `notice`, and `render.sleeps` (Render Free always sleeps; it would mail every day).

**Who gets it.** Every platform admin with a verified, enabled account: one email per admin per run listing all new
alerts, in the admin's interface language (en / ru / ky; none set = ky). The subject carries the worst level and the
count; the footer links to `{FRONTEND_URL}/{lang}/admin/services`. No token, URL with credentials or person in the mail.

**How often.** At most one email per `(metric, level)` per UTC day: the primary key of `infra_alerts`
`(metric_key, level, sent_on)` is the lock (`INSERT … ON CONFLICT DO NOTHING`). A metric stuck at 72 % mails once a
day; going from warning to critical the same day mails again. A retried workflow, a double cron and the admin's
"Обновить" never send the same alert twice. Trade-off: when the provider refuses the mail, the row stays and the alert
is not retried that day (the run lists `deliver_failed:<n>` in `errors`, the workflow opens its issue). Rows older than
90 days go with the daily maintenance task `infra_alert_purge`.

**Secrets (names only).** The maintenance token: Render `ATTEMPT_SWEEP_TOKEN`, GitHub repository secret `SWEEP_TOKEN`
(same value; see `MAINTENANCE.md`). Mail goes through the configured email provider (`EMAIL_PROVIDER`, Brevo today).

**Schedule.** Every 2 hours at :20 UTC (`20 */2 * * *`; GitHub may delay runs). Each run refreshes the snapshots that
are older than the 20-minute TTL, reads the panel and mails the new alerts. It wakes Neon for about 5 minutes
(≈ 0.02 CU-h): 12 runs a day stay far inside the free 100 CU-h. The admin's manual refresh on the Services page runs
the same check after the refresh (never fails the page). No timer inside the backend (Render Free sleeps).

**Run it by hand.**
- GitHub: Actions → Usage alerts → Run workflow; `dry_run = 1` evaluates and reports, writes no alert row, sends nothing (the panel snapshots still refresh)
  and does not update the "last check"; `0` sends.
- curl (token from the password manager, never pasted into chat or logs):
  `curl -X POST -H "X-Sweep-Token: $SWEEP_TOKEN" "$API_ORIGIN/api/v1/internal/infra/alerts?dry_run=1"`.
  Answer: `{checked_at, dry_run, candidates, sent: [{metric_key, level}], deduplicated, recipients, errors}`
  (keys and counts only). Without the right token the route answers 404.

**When the issue "Usage alerts: check failed" opens.**
- HTTP 404: `SWEEP_TOKEN` differs from `ATTEMPT_SWEEP_TOKEN`, or the latter is unset on Render. Happened from 2026-12-05 to
  2026-12-18 (issue #27): fixed by one new token in both places (`MAINTENANCE.md` "Secrets").
- HTTP 000 / 5xx twice: Render did not wake in time or the API is down; check `/health`, the next run usually passes.
- `deliver_failed:<n>`: the email provider refused n emails; check the Brevo card (daily cap 300) and the provider
  dashboard. Those alerts come again the next UTC day if the level holds.
The next clean run closes the issue.

**Where to see it.** Admin → Сервисы shows "Оповещения: проверено … · сегодня отправлено n" from
`platform_settings` `infra.alerts_last_check` and today's `infra_alerts` rows.
