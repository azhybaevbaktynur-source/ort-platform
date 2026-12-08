# Platform decisions 2026-12-03: progress

**Status:** built 2026-12-05 (Cloudflare Workers frontend in production since 2026-12-04; the Frankfurt load test still waits for the owner).

Owner brief: `docs/archive/2026-12-03_PLATFORM_STRATEGY.md` Appendix B. Decisions: same file, "Owner decisions 2026-12-03", and
`docs/rules/PRODUCT_DECISIONS.md`.

| Item | Branch | State |
|---|---|---|
| 5.3 #1 sweep lock + #7 statement timeout | `zero-z1-db` | merged to `lms`; `DB_STATEMENT_TIMEOUT_MS` default 15000 (0 = off), `DB_POOL_TIMEOUT` default 3 s; PgBouncer transaction-mode test catches the old leak |
| 5.3 #2 email off the request path | `zero-z2-email` | merged to `lms` (SQLite 4954 passed, PG 5050 passed); outbox table is a Stage 2 follow-up |
| 5.3 #3 Dockerfile + `render.yaml` | `zero-z3-docker` | merged to `lms`; image build not run (no Docker locally) |
| Weekly encrypted backup to B2 + drill; GitHub security; secret scan | `zero-z4-backup-sec` | merged to `lms`; round trip tested locally; waits for the owner's B2/age/Neon role/GitHub secrets |
| 72 h step in INCIDENT.md; plan-upgrade and exam-day runbooks | `zero-z5-runbooks` | merged to `lms` |
| Frankfurt load test: script + cost (not run) | `zero-z6-loadtest` | merged to `lms`; local dry run (200 students) passed; **waiting for the owner's OK to run** (`frankfurt-loadtest-plan.md`) |
| Frontend on Cloudflare Workers (OpenNext), link check per role | `cf-workers` | built and tested locally (role-links 12/12 twice on workerd, ORT e2e 3/3, pixel-identical screens); Vercel builds with Node 24; production since 2026-12-04 (`bilimspace.org`); **only frontend since 2026-12-05** (Vercel disconnected, deleted 2026-12-11) |

Gates on `lms` 95cde13 (all `zero-*` merged): SQLite 4955 passed / 60 skipped; PostgreSQL 18 5059 passed / 33 skipped;
`alembic upgrade head && alembic check` clean (no migration in this round).

**Deployed 2026-12-03**: `main` fast-forwarded to `5283e2e`, `/health` shows it, a DB-backed request answers normally through the pooler. Neon backup `backup-2026-12-03-before-zero-cost` (`br-ancient-hat-b2nc5wkf`, 9/10 branches). CI `ort-e2e` had 3 failing specs already before this round (lms 919a74c: modules-editor, modules ORT flags, teacher-to-student; outdated by the lesson videos/quizzes work); fixed on `fix-e2e-lessons` (tests only, no product bug). **CI fully green on `c4e8401`; `main` fast-forwarded to it 2026-12-03** (Render stays on `5283e2e`: no backend change). The owner can now turn on the `main` ruleset requiring CI.

**Owner setup done 2026-12-03** (B2 in **US East**, kept by the owner; age key; `backup_ro`; GitHub secrets and
variables; Sentry EU + `SENTRY_DSN`; UptimeRobot; GitHub security switches except the `main` ruleset; Firebase key
deleted). Agent checks: `backup_ro` = `pg_read_all_data` only (read on all 78 tables, no write); first backup run
47129926664 uploaded `db/ort-2026-12-03-08aaa1883a34.dump.age` (2.55 MB). Domain `bilimspace.org` bought: plan in
`runbooks/CUSTOM_DOMAIN.md` and `EMAIL_DOMAIN.md`.

**2026-12-04:** Sentry self-test arrived (issue ORT-BACKEND-1, resolved by the owner); `main` ruleset active (7
required checks, no bypass). **Email from `BilimSpace <no-reply@bilimspace.org>` is live**
(Brevo domain authenticated, SPF/DKIM/DMARC records on Cloudflare, Brevo key rotated to `render-2026-12`, old key
deleted; live sign-up email: DKIM, SPF and DMARC pass; `runbooks/EMAIL_DOMAIN.md` "Live since 2026-12-04"). Next for
email: delete the old Gmail sender 2026-12-11; DMARC to `p=quarantine` from 2026-12-18.

## Plan after the switch (owner 2026-12-04)
1. Google sign-in client (`runbooks/GOOGLE_SIGN_IN.md` "Create the client for BilimSpace"), owner creates it.
2. Platform name **BilimSpace** in the product (branch `platform-name`).
3. Usage and cost monitoring in Admin → Services (owner item 9: every service against its plan limit, % and reset
   date, green/yellow/red at 70/90 %, email alerts at 70 and 90 % once a day, last backup and an 8-day alert,
   read-only tokens only, en/ky/ru).
4. Admin pages review as platform admin: ranked list of missing/confusing/broken, one-line fix each; nothing built
   until the owner chooses (owner item 10).
5. **Landing page, step 3c** (`../archive/2026-11-13_FIX_ROUND_2026-11-12.md` 3c, `../archive/2026-11-13_LANDING_DESIGN.md` direction A with B's road, D2 and D5
   as decided): unblocked now that the name is final; plan it after items 3–4.
6. Frankfurt load test: approved with option (a), extra free Neon projects; the owner names the day.

## What the owner does (no agent can)
| Account / place | What | Names |
|---|---|---|
| Backblaze B2 | account, private bucket in EU Central, lifecycle 56 days on `db/`, write-only key | `runbooks/BACKUP.md` |
| age (own computer) | `age-keygen -o ort-backup.key`, key in the password manager + one offline copy | public key → variable `BACKUP_AGE_RECIPIENT` |
| Neon SQL editor (production) | role `backup_ro` with `pg_read_all_data`, direct (non-pooler) URL | secret `BACKUP_DATABASE_URL` |
| GitHub → Settings → Secrets and variables → Actions | secrets `BACKUP_DATABASE_URL`, `B2_KEY_ID`, `B2_APPLICATION_KEY`; variables `BACKUP_AGE_RECIPIENT`, `BACKUP_B2_BUCKET`, `BACKUP_B2_ENDPOINT` | |
| GitHub settings | `runbooks/GITHUB_SECURITY.md` (vulnerability reporting, Dependabot, secret scanning + push protection, `main` ruleset, read-only Actions token) | |
| Sentry | org in the **EU (Frankfurt) region** (irreversible), Developer plan, project Python/FastAPI | Render env `SENTRY_DSN` |
| UptimeRobot | free account; HTTP monitors on `https://ort-platform-w77q.onrender.com/health` (keyword `healthy`) and `https://ort-platform-nu.vercel.app/ru/login`, 5 min; **since 2026-12-05** `https://api.bilimspace.org/health` and `https://bilimspace.org/ru/login` (owner) | none in the app |
| Google Cloud | delete the old Firebase web API key or the unused Firebase project (`2026-12-03_SECRET_SCAN_2026-12.md`) | |
| Cloudflare (when OK to try Workers) | Workers Paid $5; `npx wrangler login` or API token "Workers Scripts: Edit" | `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID` (shell only); Render `ALLOWED_ORIGINS` + workers.dev |
