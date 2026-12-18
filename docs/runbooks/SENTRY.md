# Sentry (backend error tracking)

On since 2026-12-03: the owner made a Sentry org in the **EU** region and set `SENTRY_DSN` on Render. Code:
`backend/app/core/sentry.py` (off without a DSN). Privacy: no request bodies, headers, cookies, query strings, user block
or local variables leave the server (`_scrub_event`, `include_local_variables=False`); no tracing (`traces_sample_rate=0`).
Only the backend reports; the frontend has no Sentry SDK.

## Test that events arrive (self-test)
1. [agent, Render MCP] add env `SENTRY_SELF_TEST=<a label, e.g. drill-2026-12-03>` → Render redeploys.
2. On start each process raises and captures one `SentrySelfTestError("Sentry self-test from production: <label>")`,
   flushes, and logs `sentry self-test sent` with the `event_id` (Render logs).
3. [owner] Sentry → Issues (environment `production`) shows the issue `SentrySelfTestError`; its event id matches the log.
   Resolve it.
4. [agent] set `SENTRY_SELF_TEST` to empty (Render MCP merges, it cannot delete) or delete it in the dashboard; else
   every restart sends one more event (the free instance restarts after each idle sleep).

Done 2026-12-03 (commit `7afa37c`): log `sentry self-test sent`, `event_id a0f1fbbac9c5497491233ad161a745eb`, label
`drill-2026-12-04`; the variable was set back to empty right after.
Owner confirmed 2026-12-04: the event arrived in Sentry as issue **ORT-BACKEND-1** (production) and was resolved.

No event in Sentry but the log line is there: wrong DSN (copy it again from Sentry → Project → Client Keys), or the DSN
points to another project. No log line: `SENTRY_DSN` is not set, or the log says `sentry-sdk is not installed`.

## Settings worth knowing
- Allowed Domains (Project → Settings → Security & Privacy) filter browser events only; our server events are not
  affected, so the domain switch (`CUSTOM_DOMAIN.md`) needs no change here.
- A new Sentry org starts on a 14-day Business trial; it ended 2026-12-17 and the org fell back to the free Developer
  plan by itself. Never add a payment method or click Upgrade (owner: stay free).
- Free plan: 5,000 errors/month. A crash loop can use that up; Sentry drops events above quota (no bill).
