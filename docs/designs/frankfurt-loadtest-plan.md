# Frankfurt load test: plan, safety and cost (prepared 2026-12-03, not run)

**Status:** proposed 2026-12-03 (prepared, not run; waits for the owner's OK and budget).

Owner decision 2026-12-03 (Z6): "Frankfurt load test: prepare the script and the cost estimate, then ask me before
running it." This file is the preparation. **Nothing ran against Render, Neon or any paid resource**; no cloud resource
was created. Only a local dry run (section 9) ran. The question for the owner is in section 11.

Scripts: `loadtest/frankfurt/` (runner `run_frankfurt.sh` / `run_frankfurt.py`, seed `lt_seed.py`, sign-in burst
`login_burst.py`, guards `lt_common.py`, local byte counter `pg_byte_proxy.py`, `TEARDOWN.md`), Render Blueprint
`loadtest/render-loadtest.yaml`, and small opt-in extensions of `exam_load.py`, `exam_seed.py`, `exam_verify.py`.

## 1. Goal and what it proves

**Goal**: the real number of students one Render instance plus Neon can carry through a full ORT sitting, per Render
instance type, measured in Frankfurt (where both run), so the promise "6,000 at once" is either proven or replaced by
the measured number (`2026-12-03_PLATFORM_STRATEGY.md` §7.3 item 3; until then we promise 3,000).

It answers what local tests could not (`2026-12-03_PLATFORM_STRATEGY.md` §1.3 "Never measured"; `../archive/2026-12-03_PHASE_11_LOADTEST.md`):
- the real limit of Render CPU (Starter 0.5, Standard 1, Pro 2, Pro Plus 4 CPU) with Neon's pooler and network in the
  path, instead of the M1 estimate in `../archive/2026-10-23_PHASE_3_LOADTEST.md` §7;
- a **real sign-in burst** (bcrypt, `POST /auth/login`), staggered and simultaneous;
- the deadline submit burst, forward-only section closes, the start ramp, with readers and result views alongside;
- Neon autoscaling (0.25–2 CU) under a burst; whether the attempt sweep gets stuck behind the transaction pooler
  (`2026-12-03_PLATFORM_STRATEGY.md` §1.4: the runner records how long the last attempts take to finalize);
- Render bandwidth and Neon egress per student, which decide the paid plans.

It does **not** prove: the network from Kyrgyz mobile networks (Frankfurt to Frankfurt has almost no round trip;
add the real RTT to every client figure), real browsers, image delivery (section 5), the Vercel frontend, or several
API instances behind Render's balancer.

## 2. Design

| Part | Choice | Why |
|---|---|---|
| API under test | **New temporary Render web service `ort-loadtest-api`**, Frankfurt, same repo, branch `main` (production code), Blueprint `loadtest/render-loadtest.yaml`, `autoDeploy: false`. Ladder Starter → Standard → Pro → Pro Plus by changing the instance type (a redeploy of a few minutes) with `UVICORN_WORKERS` = CPU count (1, 1, 2, 4) | never production; same code; one service, four sizes |
| Database | **A separate new Neon project `ort-loadtest`** (Free, AWS Frankfurt, Postgres 18, autoscaling 0.25–2 CU like production), empty; the API migrates it on first boot; the seed adds synthetic data only. API uses the **pooled** URL (like production), the generator the **direct** URL | see 2.1 |
| Generator | **Render cron job `ort-loadtest-generator`**, Frankfurt, 4 CPU / 8 GB (`pro plus`), triggered by hand (dashboard "Trigger run" or the Render MCP `run_cron_job`); `LT_STEP` names the step, `LT_RUN_ID` makes each trigger run once; results go to the load-test database (`lt_results`) and the logs | no new vendor account; billed per minute only while a step runs ($0.00405/min); same region as the API, so the laptop is never the bottleneck. A VM elsewhere (Hetzner CPX22 about €17–20/month, `2026-12-03_PLATFORM_STRATEGY.md` §3.2) would need a new account |
| Scenarios | (1) sign-in burst, (2) full ORT sitting with (3) readers inside it; images skipped (section 5) | section 3 |
| Verdict | computed by the runner per run (section 4) | the same rules for every size |

### 2.1 Which Neon option

| | Branch on the production project `noisy-sound-20763725` | **Separate free project (chosen)** |
|---|---|---|
| Production data | a child of `production` copies minors' data: **forbidden**. A schema-only branch avoids the copy but still lives next to production | none; the project starts empty |
| Branch limit | 10 per project, about 8 used: one more slot, and none left for pre-deploy backups | own 10; Free allows **100 projects** per account (20 GB storage over all) [Neon plans, fetched 2026-12-03] |
| Compute | shares production's **100 CU-hours per project and month** | its own 100 CU-h; the test needs at most about 12 (2 CU × 6 h) |
| Egress | shares production's **5 GB per project and month; past it the compute is suspended until next month**: the test could switch production off | its own 5 GB; at worst the test project stops, never production |
| Cleanup | delete one branch | delete the project (owner) |

Free plan facts used here (neon.com/docs/introduction/plans, fetched 2026-12-03): 100 projects; 10 branches per
project; 100 CU-h per project per month; up to 2 CU; 1 GB storage per project; 5 GB egress per project per month,
then compute suspended (CU-hours exhausted: same). Launch: $0.106 per CU-hour, $0.35 per GB-month, no minimum.

**The one real limit is egress.** The API's own traffic to Neon counts (Render reaches Neon over the public
network). The local dry run measured **0.32 MB of database-to-API traffic per student and full sitting** (0.4 MB planned)
(section 6), so a 6,000-student run moves about 2.4 GB and the whole ladder about 11 GB: more than one free project's
5 GB. Two ways, both in the owner question: **(a)** a fresh free load-test project when the budget is used (the
runner refuses a run that would cross 4.5 GB by its estimate, `LT_DB_EGRESS_BUDGET_GB`; a new project needs one
redeploy plus a 5-minute seed; expect 3 projects), or **(b)** move the Neon account to Launch now (the strategy
recommends Launch before the first real students anyway); the test then costs about $1.3 of compute, and production's
own usage becomes billable too (a few dollars a month at today's size; `2026-12-03_PLATFORM_STRATEGY.md` §3.3).

## 3. Scenarios

Every run ends with `exam_verify.py` (integrity) and the verdict (section 4). The data is synthetic:
`lt_teacher@loadtest.example`, 6,200 students `lt_00001@loadtest.example` …, one published ORT-template course (ru),
the 150-question bank of `tests/fixtures/bundles/tsoomo19.zip` imported through the API. Passwords are random per seed
and live only in the load-test database (`lt_meta`).

1. **Real sign-in burst** (`run_frankfurt.sh login <n> simultaneous|staggered [spread_s]`): every student signs in
   with email and password (bcrypt cost 10, as production). *Simultaneous*: all at once, 1,000 open connections;
   *staggered*: spread evenly (default 600 s, a countdown page opening 10 minutes before the exam). Clients retry on
   429/503 after `Retry-After`, at most 3 tries. Recorded: sign-ins per second, p50/p95/p99, 503 share, failures. The
   tokens are stored (`lt_tokens`, 3-day lifetime) and reused by the exam runs, as a real student keeps their session.
2. **Full ORT sitting** (`run_frankfurt.sh exam <n>`, n = 1,000 / 2,000 / 3,000 / 4,500 / 6,000): `exam_load.py`
   unchanged in behaviour: fresh `ort_main` assessment (5 forward-only sections × 30 items, shuffled choices); starts
   over a 300 s ramp; one autosave of 1–5 answers every U(15, 25) s; at each section end a flush, `close`, next
   section's content; sections 1–4 last 180 s (compressed: closes and content run about 10 times more often than in a
   real 3-hour ORT, so this is harsher than reality); everyone shares one deadline and submits in its last 60 s (the
   deadline burst). Variants as in Phase 3: reloads, lazy closers, 60 s offline replays, abandons, second tabs,
   double-click submits, views after the deadline. Students without a fresh token sign in first at `LT_LOGIN_RATE`
   (set per plan, section 8). Before each run the attempts of the previous run are emptied (`LT_RESET`), which keeps
   the project under the Free 1 GB (one 6,000 run writes about 0.2 GB).
3. **Readers alongside** (inside every exam run): 2 % extra students (`LT_READERS`) read `/me/home`,
   `/catalog/exams` and `/catalog/courses` every 2–5 s; half of the exam takers open their result
   (`/attempts/{id}/result`) right after submitting (`LT_RESULT_P=0.5`), the post-exam rush. Their latencies are
   reported apart and do not decide the verdict.

4. **«Сегодня» burst** (added 2026-12-07, owner: step 2 exam space; `run_frankfurt.sh today <n> simultaneous|staggered
   [spread_s]`, n = 6,000): every student opens the exam space as on an exam morning: `GET /me/bootstrap`, then
   `GET /courses/{exam}/space` (the «Сегодня» read), then 50 % open «Путь» (`GET /courses/{exam}/path`) and 20 %
   «Прогресс». *Simultaneous*: all within 60 s; *staggered*: over 600 s. Data on top of the exam seed: one linked
   lesson course (~200 lessons in 9 modules with `subject` set, 222 lesson checks, the production shape), implicit
   enrolments created by the seed through the real join path (so the space read finds every row and **writes
   nothing**), and a mix of histories: 40 % with 1–3 graded mocks (forecast shown), 30 % with lesson checks only,
   30 % new. Pass: space read p95 < 1 s and p99 < 2 s at 6,000; 503 < 0.5 %; **0** `exam_membership_missing`
   warnings in the log (the GET fallback never fires); Neon CPU and connections from the console. Runs on the type
   that passed the exam ladder, after the exam runs, the same day (no extra instance hours beyond ~15 minutes).
   The statement count per space read is asserted locally first (≤ 12, design C.2) with a SQL counter in the dry run.

**Ladder rule** (owner): one run per size; on each instance type start at the first size the previous type failed
(Starter starts at 1,000); stop a type at its first failing size; **stop the ladder at the first type that passes
6,000**. Expected from `../archive/2026-10-23_PHASE_3_LOADTEST.md` §7: Starter 1,000 ✓ / 2,000 ✗; Standard 2,000 ✓ / 3,000 ✗; Pro 3,000 ✓
/ 4,500 ? / 6,000 ✗; Pro Plus 6,000 ✓. That is about **8 exam runs** (5 at best, 11 at worst). If Pro Plus fails
6,000, the ladder ends and the next step (two instances or a code change) is a separate owner decision.

**Sign-in runs**: Starter, `login 200 simultaneous` (the cheap plan's sign-in capacity); Pro Plus, after its exam
run, `login 6000 staggered 600`, `login 1000 simultaneous`, `login 6000 simultaneous` (a national start without a
countdown page).

## 4. Pass criteria (owner, 2026-12-03), computed by the runner

| Check | Rule | Source |
|---|---|---|
| Lost answers | 0 (every acknowledged autosave/submit answer stored or superseded) | `exam_verify.py` |
| Autosave | p95 < 500 ms over the whole run | generator |
| Start | p95 < 2 s | generator |
| Submit | every student started, every attempt finalized, none `in_progress` after the wait (300 s, the runner opens a few attempts as students do; this also lets the app's sweep run) | `exam_verify.py`, runner |
| 503 | < 0.5 % of all requests (`server_busy` from the admission gate) | generator |
| Other integrity | one attempt per user, every item graded, raw score = sum, no answer after grading, no open section, key matches | `exam_verify.py` |
| Generator | event-loop lag p99 ≤ 250 ms, else the run is **invalid** (rerun), not failed | generator |

Remote limits: the counting hook of the local harness (`exam_verify.hooked_app`) cannot run on the real service, so
the double-grading check rests on one-attempt-per-user, `graded_at` and the per-item checks (`LT_HOOKS=0`). Server CPU
comes from Render's metrics (Render MCP `get_metrics`), not from the generator.

## 5. Images: skipped, with reasons

- The API under test never serves exam images in production: browsers load them from R2's public URL. Reading them
  through the API (`/api/v1/media`, the `db` driver of the temporary service) would load the API with traffic it never
  gets.
- Reading the production R2 bucket via r2.dev from Frankfurt measures neither Bishkek's network nor the future cached
  custom domain (`2026-12-03_PLATFORM_STRATEGY.md` §3.4, the must-do before a big exam); r2.dev is rate-limited and "not for
  production".
- Cost would be small but not zero: a 6,000 sitting is about 96,000 GETs (1 % of R2's free 10 M Class B a month); the
  whole ladder about 440,000 (4.4 %), and production's usage guard (`files/usage.py`) shares that budget.
- So the temporary service has **no R2 keys at all**. If the owner wants the r2.dev throttle measured, a separate
  probe of at most 2,000 GETs of one public image (0.02 % of the free reads) is enough; not prepared.

## 6. Payload sizes (measured in the local dry run)

| Per student, full sitting | Bytes | Counts against |
|---|---|---|
| API → client (gzip as sent, + headers) | 0.09 MB (87 KB) | Render bandwidth |
| client → API | 0.04 MB (37 KB) | Render bandwidth if inbound counts (UNVERIFIED) |
| database → API | 0.32 MB measured (317 KB), **0.4 MB planned** (TLS, protocol and margin) | **Neon egress** |
| API → database | 0.45 MB | ingress, free |
| one sign-in | 0.65 KB down, 0.5 KB up | Render bandwidth |

Measured with `pg_byte_proxy.py` in front of the local Postgres (plain TCP; Neon's TLS adds a few per cent) and the
generator's byte counters, full Frankfurt timeline, 200 students (section 9). Expected ladder (about 27,500
student-runs plus about 20,000 sign-ins): Render about 2.4 GB down and 1 GB up; Neon egress about 9 GB measured,
11 GB planned.

## 7. Cost estimate

Prices: Render pricing page fetched 2026-12-03 (Hobby "$0/month + compute", compute "prorated to the second";
Starter $7, Standard $25, Pro $85, Pro Plus $175 per month; cron 4 CPU/8 GB $0.00405 per minute; bandwidth 5 GB
included on Hobby, then $0.15/GB), Neon plans page fetched 2026-12-03. Hourly = monthly ÷ 730 (Render's exact
divisor is UNVERIFIED). Times from section 8.

| Item | Rate | Expected | High (reruns, slow steps) |
|---|---|---|---|
| API Starter (setup, seed, tokens, 2 runs) | $0.0096/h | 2 h → $0.02 | 3 h → $0.03 |
| API Standard (2 runs) | $0.034/h | 1 h → $0.03 | 2 h → $0.07 |
| API Pro (3 runs) | $0.116/h | 1.5 h → $0.17 | 3 h → $0.35 |
| API Pro Plus (1 run + sign-in runs) | $0.240/h | 1.25 h → $0.30 | 3 h → $0.72 |
| Generator cron, 4 CPU (only while running) | $0.243/h | 4.5 h → $1.09 | 7.5 h → $1.82 |
| Render bandwidth (shared with production's month) | 5 GB free, then $0.15/GB | 2.4 GB → $0 | 3.4 GB, both ways, all past the free 5 GB → $0.51 |
| Neon compute | Free 100 CU-h per project | ≤ 12 CU-h → $0 | Launch: 12 CU-h × $0.106 → $1.27 |
| Neon egress | 5 GB per free project | 3 fresh free projects → $0 | Launch: included (UNVERIFIED amount) → $0 |
| Neon storage | 1 GB free per project | < 0.5 GB → $0 | Launch: 0.5 GB for a day → $0.01 |
| R2 | not used | $0 | $0 |
| **Total** | | **about $1.6** | **about $4.8** |

- **Render workspace**: the test uses one instance at a time and no autoscaling, so the Pro workspace ($25 a month
  flat) should not be needed; the pricing page lists Hobby as "$0/month + compute" without a restriction on instance
  types. **UNVERIFIED**: if the dashboard demands Pro to pick these instance types for the cron job or the web
  service, add up to $25 (proration of the workspace fee is also UNVERIFIED) and downgrade after the test.
- **If Neon moves to Launch** (option b), production's own usage becomes billable too: today about 22 CU-h a month
  (8.9 CU-h in 12 days, `2026-12-03_PLATFORM_STRATEGY.md` §1.2) ≈ $2.3 a month plus storage cents.
- **Worst case, services forgotten for a week**: API left on Pro Plus 168 h × $0.240 = **$40**; the cron job costs
  nothing while idle (a stuck run is ended by Render after its maximum run time, about 12 h, UNVERIFIED: ≤ $2.90);
  Neon Free $0 (scales to zero after 5 idle minutes). **About $43 a week**, about $178 a month. The teardown
  (`loadtest/frankfurt/TEARDOWN.md`) is the last step of the day, and the agent checks the service list the next day.

## 8. The day, step by step

Times: one exam step ≈ 27 min (20 s lead, 300 s ramp, 4 × 180 s sections, 120 s last part, 45 s grace, up to 150 s
tail, finalize wait, verify of up to 900,000 rows). A 6,000 staggered sign-in ≈ 11 min. Total ≈ 5–6 hours.

Before the day (agent): merge `zero-z6-loadtest` into `main` (scripts and docs only; the Blueprint builds the
generator from `main`), or set the cron job's branch to `zero-z6-loadtest` in the dashboard.

| # | Who | What |
|---|---|---|
| 1 | owner | Neon console: **New project** `ort-loadtest`, AWS Europe Central 1 (Frankfurt), Postgres 18, default autoscaling 0.25–2 CU. Keep the pooled and the direct connection strings for step 2 (do not paste them in chat) |
| 2 | owner | Render: **New > Blueprint**, this repo, file `loadtest/render-loadtest.yaml`. Fill `DATABASE_URL` (pooled) on `ort-loadtest-api`; `API_ORIGIN` (the URL Render gives the API) and `LT_DATABASE_URL` (direct) on `ort-loadtest-generator`. Apply. Confirm the instance types are billable on the workspace |
| 3 | agent | Wait for `/health` of the API (it migrates the empty database on boot); check `commit` equals production's |
| 4 | agent | Generator `LT_STEP="seed 6200"`, `LT_RUN_ID=seed-1` (Render MCP `update_environment_variables`, then `run_cron_job`); read the log (`list_logs`). The guard and the handshake must pass |
| 5 | agent | Starter: `LT_LOGIN_RATE=2`, `exam 1000`, then `exam 2000`; `login 200 simultaneous` |
| 6 | owner | Instance type → **Standard**; agent sets `UVICORN_WORKERS=1`, `LT_PLAN_NAME=standard` | 
| 7 | agent | Standard: `LT_LOGIN_RATE=4`, `exam 2000` (if Starter failed it), `exam 3000` |
| 8 | owner | Instance type → **Pro**; agent sets `UVICORN_WORKERS=2`, `LT_PLAN_NAME=pro` |
| 9 | agent | Pro: `LT_LOGIN_RATE=8`, `exam 3000`, `exam 4500`, `exam 6000` (stop at the first failure; stop the ladder on a pass at 6,000) |
| 10 | owner | Instance type → **Pro Plus** (only if Pro failed 6,000); agent sets `UVICORN_WORKERS=4`, `LT_PLAN_NAME=pro_plus` |
| 11 | agent | Pro Plus: `exam 6000`; then `login 6000 staggered 600`, `login 1000 simultaneous`, `login 6000 simultaneous` |
| 12 | agent | Between runs: Neon usage of the load-test project (read only) against the 5 GB egress; if near, owner creates a fresh project (repeat 1–4 with the new URLs) or option (b) |
| 13 | agent | `run_frankfurt.sh fetch` and `summary` from a worktree; write the table into `../archive/2026-12-03_PHASE_11_LOADTEST.md`; record the decision in `PRODUCT_DECISIONS.md` |
| 14 | owner + agent | Teardown (`loadtest/frankfurt/TEARDOWN.md`) the same day |

Each step is the cron job with `LT_STEP` = the command line after `run_frankfurt.sh` and a new `LT_RUN_ID`. The agent
needs no connection string on the laptop except for step 13 (the direct URL of the load-test project in an env var,
from the Neon MCP `get_connection_string` of that project; never printed, never in a file of the repo).

## 9. Local dry run (2026-12-03)

Laptop, worktree of this branch, local PG 18 (DB `z6_dry`) behind `pg_byte_proxy.py`, API started with `env -i`
from `/tmp/agy_z6` (no `.env` can load), `ENVIRONMENT=production`, a random `SECRET_KEY` (the generator cannot mint
tokens, so every token came from a real sign-in), `LMS_STORAGE_DRIVER=db`, 2 workers. Generator on the same machine.

| Step | Result |
|---|---|
| `seed 240` | 240 students, course, 150-question bank imported through the API; guard and handshake passed; 1 s |
| `login 200 simultaneous` | 200/200 signed in, 54.7 per second (2 workers, M1), p50 1.8 s, p95 3.4 s, 0 % 503 |
| `login 200 staggered 20` | 200/200, 9.8 per second, p95 392 ms |
| `exam 200`, compressed (60 s ramp and sections) | **pass**: 0 lost, autosave p95 271 ms, start p95 567 ms, submit p95 881 ms, 0 % 503, 200/200 finalized, generator lag p99 42 ms |
| `exam 200`, the Frankfurt timeline (300 / 180 / 120 s; 4 readers, half open their result) | **pass**: 13,234 requests, 27,521 acknowledged answers, 0 lost; autosave p95 189 ms, start p95 814 ms, submit p95 100 ms; 0 % 503; all finalized (0.2 s wait); readers home p95 594 ms, catalog p95 228–235 ms, result p95 20 ms; 1,268 s wall |
| Bytes per student (Frankfurt timeline) | API → client 87 KB, client → API 37 KB; database → API 317 KB (+ 8 KB for verify), API → database 450 KB |

Results: `loadtest/results/frankfurt_dry_local_*.json` (verdicts) and `exam_dry_local_*.json` (raw per endpoint and
phase). A laptop at 200 students says nothing about Render's limits; it shows the pipeline works end to end.

Guards checked: the production host, a non-"loadtest" host, plain http to a remote host, a database with too many
non-load-test users and a database without the schema are all refused before any request.

## 10. Safety

- **No production data, ever**: separate Neon project, empty at creation, synthetic rows only. The guard refuses a
  database with more than 10 users outside `@loadtest.example` (production has real students). The 2026-10-22 test
  branch was a copy of production; that path is closed.
- **No production service**: the runner refuses the production host and any remote host without "loadtest" in its
  name, and requires https. Before any load it signs in as the seeded teacher through `API_ORIGIN` (the handshake):
  that only works if the API and `LT_DATABASE_URL` are the same synthetic database.
- **No shared secrets or keys**: the temporary API gets its own random `SECRET_KEY`, no R2, email, Google or Sentry
  keys, `LMS_STORAGE_DRIVER=db`. Production tokens do not work there and the test cannot write to R2 or send email.
  No connection string or password is in the repository; passwords are random per seed and stored in the load-test
  database only. The generator refuses to run where a `.env` exists.
- **The app's own limits** (`lms/core/ratelimit.py`, `api/v1/endpoints/auth.py`): a successful sign-in never counts
  (only failures do), so 6,000 sign-ins from one generator address trip nothing; attempt start is 20 per user per
  10 minutes (each virtual student starts once per run); autosave is 30 per user per 30 s (they save every 15–25 s).
  IP rules could only trip on wrong passwords; the temporary service sets the existing switch
  `RATE_LIMIT_IP_ENFORCE=false` (count and log, never deny). **Production keeps `True`**; no app code changes and no
  bypass flag were added. The admission gate (503 after 20 s) is left exactly as in production, because it is part of
  what is measured.
- **Cost guards**: per-minute generator billing; `autoDeploy: false`; the Neon egress budget check; teardown the same
  day; the agent checks the next day that the services are gone.

## 11. Question for the owner

> **May I run the Frankfurt load test on a day you choose, as in this plan?** You would (1) create a new free Neon
> project `ort-loadtest` in Frankfurt and (2) apply the Render Blueprint `loadtest/render-loadtest.yaml` (a temporary
> API on Starter, which you switch to Standard, Pro and Pro Plus when I ask, plus a Pro Plus cron job as the load
> generator), and delete both the same day. Expected cost about **$2**, at most about **$5**; if the services were
> forgotten for a week, about **$43**. Because a full ladder moves about 11 GB from Neon and a free project stops at
> 5 GB, please also choose: **(a)** you create up to two more free Neon projects during the day when I ask (cost $0),
> or **(b)** you move the Neon account to Launch now (the test then costs about $1.3 more, and production's own
> usage, about $2–3 a month today, becomes billable).
