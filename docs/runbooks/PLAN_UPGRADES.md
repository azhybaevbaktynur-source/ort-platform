# Plan upgrades (the owner runs these)

Prepared steps for paid plans. **The owner clicks "buy". The agent never buys, never adds a card and never changes a
plan.** The agent checks the result afterwards and does the follow-up work.

Prices: list prices read on **2026-11-14** for `docs/archive/2026-12-03_PLATFORM_STRATEGY.md` (sources [11], [25], [29], [30] there),
excluding VAT. **Re-check the price page before you buy.** Dashboard paths marked **UNVERIFIED** come from the
vendors' docs or memory, not from a screen we saw; the real menu may differ a little.

| Upgrade | Price (2026-11-14) | When (trigger, strategy §6) |
|---|---|---|
| (a) Render Free → Starter | $7/month per instance | the first real students are invited, or any exam has a date (Stage 0 → 1) |
| (b) Neon Free → Launch | ≈$15–20/month at our size (usage based) | the week the first pass is sold, or before real students arrive |
| (c) Cloudflare Workers Free → Paid | $5/month minimum | **done** (owner, before the switch of 2026-12-04; Workers is the only frontend since 2026-12-05) |

---

## (a) Render: Free → Starter ($7/month)

**Cost.** Starter = 0.5 CPU, 512 MB, $7/month for an always-on service; Render bills per second [11]. The workspace
stays on **Hobby ($0)**. The $25 **Pro workspace** is needed only for autoscaling (several instances), not for one
bigger instance. Bigger sizes for exam windows: `EXAM_DAY.md`. Re-check https://render.com/pricing.

**Why.** Free sleeps after 15 idle minutes, wakes in about 60 s, "may restart any time", and has about 0.1 CPU. An
exam must never run on Free (strategy §3.2).

**When.** The first real students are invited, or an exam is announced with a date.

**Steps (owner).**
1. Render dashboard → the backend web service (`ort-platform-w77q`).
2. **Settings → Instance Type** (UNVERIFIED: in some versions the button is "Change instance type" on the service
   page or under "Scaling").
3. Choose **Starter**. Add a card if Render asks (Billing). Save.
4. Render redeploys the same commit. Zero downtime: the old instance serves until the new one is healthy [14].

**Check afterwards (agent).**
- `https://ort-platform-w77q.onrender.com/health` answers and shows the **same commit** as before.
- Response time: `/health` answers in well under 1 s several times in a row, also after 20 idle minutes (no 60 s wake).
- Render metrics show the new instance type (Render MCP or dashboard).

**What the agent does next.**
- Note the change in `docs/COSTS.md` and `docs/state/HANDOFF_NEXT_AGENT.md`.
- Note only (separate change, not part of this runbook): `.github/workflows/uptime.yml` now runs every 10 minutes
  partly to keep Render Free awake. On Starter the keep-awake role is not needed; the schedule can go back to a slower
  check (for example every 30 minutes) and the comment about the 750 free hours can go.

**Undo.** Same path, choose **Free**, save. Billing stops per second. The service sleeps again.

---

## (b) Neon: Free → Launch (≈$15–20/month)

**Cost.** Launch is usage based: compute **$0.106 per CU-hour** [30], history (restore window) **$0.20 per GB-month**
[30], plus storage (see the price page). At our size the strategy estimates **≈$15–20/month** with scale to zero on
(§3.3). Example: 0.25 CU always on for a month = 0.25 × 730 h × $0.106 ≈ $19.3; with scale to zero it is less.
Re-check https://neon.com/pricing.

**Why.** Free has a **6-hour** restore window (1 GB change cap) and **suspends compute after 5 GB egress a month**
[30]. Neither is acceptable with real users. Launch gives a **7-day** restore window.

**When.** The week the first pass is sold, or before real students arrive, whichever comes first.

**Steps (owner).**
1. Neon console → the organization → **Billing → Change plan** (UNVERIFIED path) → **Launch**. Add a card.
2. Compute of the production branch: project `noisy-sound-20763725` → **Branches** → production branch → **Computes**
   → **Edit** (UNVERIFIED path):
   - normal days: autoscaling **min 0.25 CU, max 2 CU**;
   - exam windows: **min 0.5 CU, max 4 CU** (raise on T-24 h, lower after, `EXAM_DAY.md`).
3. **Scale to zero**: ON on normal days while traffic is light (saves money; the first request after an idle period
   waits a moment for the database to wake). **OFF for exam windows** and when students use the site all day.
4. **Restore window** (history retention): project **Settings → Instant restore / History retention** (UNVERIFIED
   path) → **7 days**.
5. **Branch limit**: Free allows 10 branches; we use 9 of 10 (`HANDOFF_NEXT_AGENT.md`). Read the Launch branch
   limit and any per-branch price on the plan page (check: may differ from Free).

**Check afterwards (agent).**
- Neon MCP: project plan shows Launch; compute min/max and scale to zero as set; history retention 7 days.
- `/health` still shows the same commit; sign in as a QA account and open a course (database reached).
- Record the restore window in `docs/runbooks/RESTORE_DRILL.md` (open item in `LAUNCH_CHECKLIST.md` B).

**What the agent does next.**
- Update `docs/COSTS.md`, `docs/state/HANDOFF_NEXT_AGENT.md` (Neon plan, branch limit).
- Update `DEPLOY.md` step 2 if the branch limit changed.
- Changing compute size later changes the bill: the agent does it only with the owner's OK for that window.

**Undo.** Billing → Change plan → **Free**. Before that, check the Free limits still fit (storage, branches): Neon
may refuse the downgrade while the project is over a Free limit. The restore window goes back to 6 hours.

---

## (c) Cloudflare Workers: Free → Workers Paid ($5/month)

**Cost.** **$5/month minimum.** Includes 10 million requests and 30 million CPU-ms a month; above that $0.30 per
million requests and $0.02 per million CPU-ms; static assets are free and unlimited [25]. Re-check
https://developers.cloudflare.com/workers/platform/pricing/.

**Why.** Workers Free gives **10 ms CPU per request**: too little for server-side rendering of our Next.js pages. Free
is also meant "for personal or hobby projects that aren't business-critical" [25][53]. This upgrade is needed only if
the frontend moves from Vercel to Cloudflare Workers (the alternative is Vercel Pro, $20; strategy §3.1).

**When.** Before production traffic runs on Workers (before the DNS switch of the frontend).

**Steps (owner).**
1. Cloudflare dashboard → **Workers & Pages → Plans** (UNVERIFIED path) → **Workers Paid** → Purchase.
2. It is the **same Cloudflare account that holds R2** (and DNS, when the domain moves). The card is the same.

**R2.** R2 is billed separately. As far as we know the R2 free allowances (10 GB storage, 1 million Class A and
10 million Class B operations a month) stay the same with Workers Paid. **UNVERIFIED**: re-check the R2 pricing page
[42] (https://developers.cloudflare.com/r2/pricing/). The app's R2 guard (warn at 8,000,000,000 bytes, refuse at
9,500,000,000) stays as it is.

**Check afterwards (agent).**
- The Worker's preview deploy renders the student home and a test page; no "CPU time limit exceeded" in the Worker logs.
- After the DNS switch: the site loads at 375 / 1440 / 1920 px; `/health` of the API is unchanged.

**What the agent does next.**
- Carry out the Workers move (1–2 days, adapter, `wrangler.toml`, CI) on a branch. Done 2026-12-04; Vercel was dropped
  as a rollback on 2026-12-05 (owner) and is deleted on 2026-12-11.
- Update `docs/COSTS.md` and `docs/state/HANDOFF_NEXT_AGENT.md`.

**Undo.** Not available any more: Workers is the only frontend and Free gives 10 ms CPU per request (too little).
A bad deploy is rolled back to an earlier Worker version (`CUSTOM_DOMAIN.md` "Rollback").
