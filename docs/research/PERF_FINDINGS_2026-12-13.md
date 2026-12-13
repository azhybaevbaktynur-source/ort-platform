# BilimSpace "platform is slow": findings (2026-12-13, read-only investigation)

Production commit on Render: `a810013`. No code, config or data was changed. Measurements from Korea (owner's machine).
Prior audit with more numbers: `docs/archive/2026-11-12_PERFORMANCE_AUDIT.md` (§10 = last review, P1-P4 done). This file
covers what is new since then (Cloudflare Workers switch 2026-12-04, exam space / one course per exam) and re-measures.

## 1. Hosting facts

| item | value | source |
|---|---|---|
| Render | **Free instance**, Frankfurt, ~0.1 CPU, 512 MB, sleeps after 15 idle min (≈60 s wake), 1 uvicorn worker (no `--workers`) | `render.yaml:10-16`, `docs/COSTS.md:10` |
| Render keep-awake | GitHub `uptime.yml` `*/10` + UptimeRobot every 5 min on `/health` -> Render effectively never sleeps now. `/health` returns `"database":"not_checked"`, so it does NOT keep Neon awake | `.github/workflows/uptime.yml:11`, `platform-decisions-2026-12.md:56`, curl |
| Neon | project `noisy-sound-20763725`, `aws-eu-central-1` (Frankfurt, same region as Render), `free_v3`, autoscale 0.25-2 CU, `suspend_timeout_seconds: 0` = plan default 5 min (cannot be disabled on Free) | Neon MCP `describe_project`, `list_branch_computes` |
| Neon state at check | compute `ep-floral-band-b2es6v33` **idle (suspended)** since 2026-12-12 14:50 UTC; last active 14:45 -> the site had no DB traffic for ~16 h | `list_branch_computes` |
| Neon use this month | compute 38,602 s (10.7 CU-h of 100), active 41 h in 13 days; **egress 1.48 GB of the 5 GB Free cap** (projected ≈3.5 GB/month; above 5 GB Neon suspends compute = outage) | `describe_project` |
| Data size | production branch 67 MB; ORT ru course 28 modules / 611 items, ORT ky 31 / 450; 8 + 6 active enrolments | `get_default_branch`, `run_sql` |
| DB pool | pool_size 5, max_overflow 5, recycle 300 s, `pool_pre_ping=True`, `SET LOCAL statement_timeout` per transaction (one extra DBAPI round trip per txn, ≈1 ms Render<->Neon) | `backend/app/db/session.py:30-75` |
| Frontend | Cloudflare Worker `ort-web` (OpenNext), Workers Paid; prerendered pages read from static assets; browser calls `https://api.bilimspace.org` directly (cross-origin, `Authorization: Bearer`) -> **no SSR->API double hop** (no server data, no relative `/api/v1` fetch left) | `frontend/open-next.config.ts`, `wrangler.jsonc`, `src/lib/apiBase.ts`, grep |
| `api.ts` | no timeout, no retry; `cache: "no-store"`; `Content-Type: application/json` + `Authorization` on every call -> every new URL needs a CORS preflight | `frontend/src/lib/api.ts:133-173` |
| CORS | `access-control-max-age: 600` (Starlette default) -> preflight per distinct URL, re-done every 10 min | `backend/app/main.py:170-179`, curl OPTIONS |

## 2. Measurements (curl from Korea, 2026-12-13 ~06:45 UTC)

API (`server-timing` = app time on Render):

| request | TTFB s | Server-Timing | reading |
|---|---|---|---|
| `/health` ×3 | 0.29-0.35 | total 2 ms | floor = network Korea<->Frankfurt + Render proxy; the app takes 2 ms |
| `/api/v1/privacy/policies/current` 1st | **1.45** | **total 1158 ms**, db 16 ms n=1 | **Neon cold resume + new connection ≈ 1.1 s** (not counted in `db`, it is the connect/pre-ping) |
| same, next 3 | 0.31-0.34 | total 30 ms, db 4-5 ms | warm |
| `/api/v1/auth/ping` ×4 | 0.29-0.38 | total 6-8 ms, n=1 | |
| `/api/v1/auth/providers` ×4 | 0.28-0.80 | total 1.2 ms | 0.80 = proxy jitter |
| `/api/v1/catalog/exams` (no token) | 0.28-0.31 | 401 | catalog needs auth; no public data endpoint to time |
| CORS preflight `OPTIONS /me/home` | 0.31 | | a preflight costs a full round trip, same as a GET |

Frontend (Worker): Korea is routed to Cloudflare **LAX**, not ICN (`/cdn-cgi/trace`: `colo=LAX loc=KR`; Render's own
Cloudflare edge for api.* is ICN). TCP connect 140 ms, so every bilimspace.org number from Korea carries ~3 × 140 ms.
This is the known Cloudflare Free-zone routing for Korea and does **not** apply to Kyrgyzstan; the owner should check
`https://bilimspace.org/cdn-cgi/trace` from Bishkek (colo should be FRU/ALA or a European one).

| request | TTFB s | note |
|---|---|---|
| static chunk (`cf-cache-status: HIT`, immutable) ×3 | 0.47-0.54 | pure Korea->LAX network floor |
| `/ru`, `/ru/home` (prerendered, `x-nextjs-cache: HIT`) | 0.46-0.53 | ≈ the static floor: the Worker adds ~nothing |
| `/ru/login` (prerendered) | 0.48-1.77 (first calls 1.1-1.4) | outliers on first hits (Worker isolate start / asset read) |
| `/ru/courses/<id>/…` (dynamic, `no-store`, SSR on Worker each time) | 0.57-0.68 | +100-200 ms over prerendered pages |

JS (gzip, from production HTML): login ≈220 kB incl. the ru core dictionary chunk (`7442`, 51 kB gz; was 44.9 after P4,
grew back with new keys); course `/path` page 33 scripts **288 kB gz**; `/home` 30 scripts 272 kB gz. Immutable-cached
after the first visit.

Backend CPU per endpoint (local bench, SQLite, Apple-silicon core, full ASGI stack, a world shaped like ORT ru:
30 modules × 21 items = 630 items; script `scratchpad/bench/test_bench_path.py`, run with the repo's test fixtures):

| endpoint | statements | response | CPU ms locally | est. on Render Free (0.1 CPU, cgroup-throttled ≈ ×10) |
|---|---|---|---|---|
| `GET /courses/{exam}/path` (Путь) | 12 | **281 KB JSON** | **32** | **≈ 0.3-0.6 s** |
| `GET /me/bootstrap?include=home&course=` | 45 | – | 37 | ≈ 0.35-0.7 s |
| `GET /me/home` | 26 | 2.3 KB | 30 | ≈ 0.3-0.6 s |
| `GET /courses/{exam}/space` (Сегодня) | 13 | 1.3 KB | 14 | ≈ 0.15-0.3 s |
| `GET /courses/{id}` | 8 | 2.3 KB | 5 | ≈ 0.05-0.1 s |

No N+1: statement counts are flat in content size (tests `test_exam_path.py:149`, `test_exam_space.py:429`). The DB is
not the problem when warm (≈1-5 ms per statement on Render). The problem is CPU on 0.1 vCPU, round trips, and the Neon
resume. Parallel browser requests are serialised on the single 0.1-CPU worker.

## 3. Request waterfalls (code reading)

- **Student course page `/[lang]/courses/[id]` (exam course -> «Сегодня»)**: HTML (Worker SSR, no API) -> JS + ru core
  dictionary (hydration waits for it) -> round 1: `/me/bootstrap` (LmsShell) ∥ `GET /courses/{id}`
  (`courses/[courseId]/layout.tsx:48`, `useCached`, 60 s TTL, sessionStorage) -> only after the course arrives does
  `ExamSpace` render `ExamToday` -> round 2: `GET /courses/{id}/space` (`ExamToday.tsx:295`, `examSpace.ts:181-197`,
  15 s TTL and **always revalidated on mount**).
- **`/[lang]/courses/[id]/path`**: same round 1, then round 2 `GET /courses/{id}/path` (281 KB, the heaviest endpoint);
  `usePlan` (`ExamPath.tsx:242`) only when a sheet is opened.
- **`/[lang]/home`**: one `GET /me/bootstrap?include=home` (P2/P3 of the prior audit) + `/auth/me`; 1 round.
- Each new URL costs a CORS preflight first (cache 10 min per URL) -> a cold course page = 2 rounds × (preflight + GET).
- **Round 2 is a pure waterfall**: the `courseId` is in the URL, but `/space` and `/path` wait for `GET /courses/{id}`
  only to learn that it is an exam course (`examSpaceFor(course)`).

Rough cold cost of the course `/path` page from Kyrgyzstan (assume ~100-150 ms RTT to Frankfurt): Neon resume 1.1 s (if
idle 5 min) + round 1 (preflight + bootstrap ≈ 0.6-1 s on 0.1 CPU) + round 2 (preflight + path ≈ 0.6-0.9 s) + JS
≈ 2-3.5 s; warm and cached ≈ 0.5-1 s.

## 4. Per-endpoint latency from Render logs (Render MCP was down)

Yes: `RequestLogMiddleware` (`backend/app/core/request_log.py:139-146`) writes JSON lines `{request_id, method, route
(template), status, ms, user_id, rss_mb, rss_delta_mb}`; **5xx and > 1 s always logged**, 2xx sampled 10 %
(`LOG_SAMPLE_2XX=0.1`, `config.py:252`). In the Render log search filter `app.request` and `"ms":` / the route; Free
log retention is short (days). Every answer also carries `Server-Timing: total, db;desc="n=…"` (DevTools ->
Network -> Timing). Workers observability is on (`wrangler.jsonc`), so the Cloudflare dashboard shows Worker wall/CPU
time per request. pg_stat_statements is **not installed** on neondb (installing it is a write; ask the owner).

## 5. Ranked fixes

| # | fix | gain | cost |
|---|---|---|---|
| 1 | **Render Starter** (0.5 CPU, never sleeps; Standard $25 = 1 CPU). Every endpoint's app time drops ~5×; parallel requests stop queueing; path/bootstrap ≈0.5 s -> ≈0.1 s. Biggest single server-side win; already the documented Stage-1 plan | high | **$7/month** (owner OK) |
| 2 | **Neon Launch, scale-to-zero off** (0.25 CU always on): removes the measured ≈1.1 s on the first request after 5 idle min, which with ~14 students hits almost every session start; also lifts the 5 GB egress cap risk | high for real users at low traffic | **≈$15-20/month** (owner OK) |
| 3 | **Kill round 2 on course pages**: start `/courses/{id}/space` or `/path` (by pathname) in parallel with `GET /courses/{id}` (e.g. a prefetch in `CourseLayout` keyed by pathname when the cached/remembered course is an exam course, or `GET /courses/{id}?include=space|path`). One API round less on every course page | ≈0.3-0.8 s per cold course page | $0 |
| 4 | **CORS `max_age=86400`** in `CORSMiddleware` (`main.py:170`; Chrome caps at 7200 s, Firefox 86400). Fewer preflights; each one is a full round trip | ≈0.15-0.3 s on many page loads | $0, 1 line |
| 5 | **Slim / cache `/path`**: 281 KB for 630 items and the heaviest CPU; drop fields the list does not draw (or paginate by stage), and/or keep the evaluator's per-course structure (`evaluator.load_structure`, identical for all students) in a small in-process cache keyed by course id + content version | ≈0.2-0.4 s on 0.1 CPU; less Neon egress | $0 |
| 6 | **Don't always revalidate on mount** (`examSpace.ts:181-188` `usePageRead`): within the 15 s TTL a tab switch Сегодня<->Путь re-asks the server; revalidate only when stale or after a lesson fact (the code already `put`s local changes) | fewer requests, less CPU queueing | $0 |
| 7 | **Neon keep-awake on Free: not viable 24/7** (0.25 CU × 730 h = 182 CU-h > 100 CU-h cap; exceeding suspends the DB). A daytime-only ping (e.g. 08:00-20:00 Bishkek ≈ 93 CU-h) is borderline and risky — do not do it without the owner; #2 is the real fix | – | $0 but risky |
| 8 | Dictionary core chunk regrew to 51 kB gz (ru): re-run the P4 staff-prefix pass | ≈0.1-0.3 s on slow mobile, first visit | $0 |
| 9 | Dynamic course routes are SSR'd on the Worker per request (`no-store`, +100-200 ms vs prerendered). Low priority; they render only client shells | small | $0 |
| 10 | Owner check from Kyrgyzstan: `https://bilimspace.org/cdn-cgi/trace` (colo) and DevTools Network on the course page (Server-Timing per call) to confirm the split network vs app vs Neon | diagnosis | $0 |

Not recommended (unchanged from the prior audit): dropping `pool_pre_ping`, new indexes (tables are tiny, no slow
query found), Redis/process cache for `/me/*`, more uvicorn workers on 0.1 CPU.

Risk noted in passing: Neon egress 1.48 GB in 13 days of the 5 GB Free monthly cap (on track for ≈3.5 GB); `/path`
re-reads all 611 items per call, so traffic growth pushes this toward the cap (Free suspends compute at the cap).
