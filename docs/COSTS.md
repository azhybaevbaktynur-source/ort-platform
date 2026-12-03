# Costs
Plans in use come from the repo and docs; **no service dashboard was read for this file**. Anything not in the repo is
marked **unknown**. Prices are **list prices read on 2026-11-14** for `docs/PLATFORM_STRATEGY.md` (numbers in brackets
are its Sources list), excluding VAT. **Re-check the price page before buying.** How and when to upgrade:
`docs/runbooks/PLAN_UPGRADES.md`; sizes for exam windows: `docs/runbooks/EXAM_DAY.md`. The agent never buys.

| Service | Plan now | Free limit | Current use | Price if upgraded |
|---|---|---|---|---|
| Render (API) | Free instance, Frankfurt, ~0.1 CPU, 512 MB, sleeps after 15 idle min, ≈60 s wake; workspace Hobby $0 [12] | 750 instance hours/month; 5 GB bandwidth/month on Hobby, then $0.15/GB [11] | unknown | Starter **$7** (0.5 CPU, 512 MB), Standard **$25** (1 CPU, 2 GB), Pro **$85** (2 CPU), Pro Plus **$175** (4 CPU) per month, **billed per second** [11]. Pro workspace **$25 flat**, needed only for autoscaling [9][10] |
| Neon (database) | `free_v3`, 0.25-2 CU, Postgres 18, 1 manual snapshot (`HANDOFF_NEXT_AGENT.md`) | 6 h restore window (1 GB change cap), 100 CU-hours, 5 GB egress/month then compute is suspended [30]; 10 branches | 9 of 10 branches (`HANDOFF_NEXT_AGENT.md`); data small | Launch: **$0.106/CU-hour**, history **$0.20/GB-month**, 7-day restore, ≈**$15–20/month** at our size [29][30]. Scale: $0.222/CU-hour, 30-day restore, 99.95 % SLA [30][34] |
| Vercel (frontend) | Hobby, region `fra1` | 1 M CDN requests, 100 GB, 1 M function calls, 4 h CPU [2]. **Personal or non-commercial use only** (Terms §4) [1] | unknown | Pro **$20/month** incl. $20 usage credit [3][5]; or Cloudflare Workers Paid **$5/month** (10 M requests + 30 M CPU-ms included) [25] |
| Cloudflare R2 | Standard class, free tier | 10 GB stored, 1,000,000 Class A, 10,000,000 Class B operations per month [42] | The app counts bytes (`storage_usage`); warn at 8,000,000,000 B, refuse at 9,500,000,000 B. The current value is in `/admin/storage`; not read here | Beyond the free tier: see [42]. R2 has no spending cap, hence the app limits |
| Resend / Brevo / SMTP (email) | One provider chosen by env (`EMAIL_PROVIDER`) | Brevo free: 300 emails/day (UNVERIFIED in the strategy §3.5 [48]) | unknown | Brevo Starter ≈$9/month for 5,000 (UNVERIFIED [48]) |
| GitHub (CI, uptime) | Public repo, GitHub-hosted runners | Free for public repos | CI, uptime every 10 minutes, daily maintenance | None expected |
| Sentry | Not used until `SENTRY_DSN` is set | Developer plan free: 1 user, 5k errors, EU region chosen at creation [60] | Off | Team $26/month annual [60]; not needed at Stage 1 |

**Stage 1 total (strategy §6):** Render Starter $7 + Vercel Pro $20 + domain ≈$2.5 = **≈$29.5/month** (≈$14.5 with
Cloudflare Workers instead of Vercel Pro). Neon Launch adds ≈$15–20 from the week the first pass is sold. Exam windows:
cents to a dollar each (Pro Plus for 3 hours ≈ $0.70).

## At 6,000 students
1. Render: an exam of that size needs Pro Plus (4 CPU) for the window only, ≈$0.70 per 3 hours, per our extrapolation
   (`PHASE_3_LOADTEST.md` §7). Not proven until the Frankfurt load test.
2. Neon: compute is not the limit (≈0.05 CU at 6,000); storage is (≈0.2 GB per 6,000-student exam). Launch before
   real students (7-day restore, no egress suspension).
3. Vercel Hobby is non-commercial: Vercel Pro or Cloudflare Workers before anyone is charged.
4. R2 backup: R2 has no restore (`runbooks/RESTORE.md`). Strategy Stage 1: a copy to Backblaze B2 ($0 at our size).
5. Email quota at 6,000 invitations or notices: Brevo free is too small for one big send; spread it or upgrade (owner).
