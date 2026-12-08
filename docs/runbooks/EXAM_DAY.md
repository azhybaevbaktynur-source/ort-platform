# Exam day

For a big exam window (a mock ORT day, a school's exam). **All prices are list prices of 2026-11-14 (strategy §5.2,
§6, source [11]); re-check before you scale.** Capacity numbers are an extrapolation from laptop tests
(`docs/archive/2026-10-23_PHASE_3_LOADTEST.md` §7) **until the Frankfurt load test replaces them**.

Who decides: the **owner** (scaling up costs money, extending a window, telling students). The agent prepares,
watches and checks.

## One-screen checklist

| When | Do | Who |
|---|---|---|
| T-7 days | Announce the window and the start times. Read the latest load-test result. Plan the instance size (table below). Content checked in a preview. | owner + agent |
| T-48 h | **Change freeze**: no merge to `main`, no migration, no env change. Neon backup branch `backup-<date>-before-exam`. | agent |
| T-24 h | Scale Render up. Raise Neon compute max (Launch only). Check workers. `/health` + sign in as a test student. | owner (scale), agent (check) |
| T-30 min | Countdown page / cohorts as planned. Dashboards open: Render metrics, Admin → Сервисы, Sentry, UptimeRobot. | agent |
| During | **Do not restart** unless the API is down. 503 `server_busy` = wait, do not restart. Status message ready. | agent watches, owner decides |
| After | Scale down **the same day**. Results checked. 5-line report. Freeze ends. | owner (scale), agent (rest) |

---

## T-7 days

1. **Announce the window**: date, start time (Bishkek, UTC+6), how long it stays open. A wide window or start
   cohorts (for example every 15 minutes by class) spread the login burst (strategy §5.2 "Spread the start").
2. **Load test**: read the newest result (`docs/archive/2026-12-03_PHASE_11_LOADTEST.md`, later the Frankfurt test). If the
   expected number of students is above the last proven number, tell the owner in plain words.
3. **Plan the size** with the table in T-24 h. Tell the owner the cost of the window.
4. **Content check**: the test is published, the right language versions exist, timers are right, the test opens in
   Student view. No edit to the test after the freeze starts.
5. **Change freeze from T-48 h**: no deploy to `main`, no migration, no env change on Render or in the Workers build variables, no Neon plan
   change. Only a rollback of a broken deploy is allowed (`ROLLBACK.md`).
6. At T-48 h: create a Neon backup branch `backup-<date>-before-exam` (Neon MCP; branch limit: `DEPLOY.md` step 2).

## T-24 h

**1. Scale Render up (owner).** Render dashboard → backend service → **Settings → Instance Type** (UNVERIFIED path,
see `PLAN_UPGRADES.md` (a)) → choose the size → Save. It is a redeploy of a few minutes with zero downtime. Render bills
**per second**, so the bigger size costs only for the hours it runs.

| Expected students at the same time | Instance | CPU | List price (month rate) | One 3-hour window |
|---|---|---|---|---|
| up to ≈800 | Starter (normal size) | 0.5 | $7 | already paid |
| ≈800–1,600 | Standard | 1 | $25 | ≈$0.10 |
| ≈1,600–3,200 | Pro | 2 | $85 | ≈$0.35 |
| ≈3,200–6,000 | Pro Plus | 4 | $175 | ≈$0.72 |

The lower end of each estimate is used (strategy §6 Stage 1: Starter ≈800–1,100, Standard ≈1,600–2,300, Pro
≈3,200–4,600, Pro Plus 6,000 with headroom). Window cost = month price ÷ 730 hours × hours used. Above 6,000: not
proven; ask the agent for a plan with several instances (needs the $25 Render Pro workspace).

**2. Workers (owner sets one env var).** One Python worker uses about one CPU. The start command (read on
2026-12-03: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, see `render.yaml`) has no `--workers`, so it runs
**one** worker. uvicorn reads the env var **`WEB_CONCURRENCY`** as its worker count, so the start command never needs
editing: Render → service → Environment → add `WEB_CONCURRENCY` = number of CPUs (Pro: 2, Pro Plus: 4). Each worker
opens up to 26 database connections
(pool 20 + rate limit 5 + sweep 1, `2026-10-23_PHASE_3_LOADTEST.md` §7): the backend must use Neon's **pooled** URL. A start
An env change is one more redeploy; do it together with the size change.

**3. Neon.** On **Launch**: raise compute max to **4 CU**, min **0.5 CU**, scale to zero **OFF** (`PLAN_UPGRADES.md`
(b)). On **Free**: nothing to change (max 2 CU); the load test showed Neon compute is not the limit (≈0.05 CU at 6,000),
but storage is (≈0.2 GB per 6,000-student exam).

**4. Check (agent).**
- `/health` shows the expected commit (the freeze commit).
- Render metrics show the new instance type.
- Sign in as a **test student** (a QA account enrolled in the course), open the test lobby, start and leave a practice
  attempt if one exists. Never start the real exam as a test student unless that test is a copy.
- If `RATE_LIMIT_IP_ENFORCE` is on and a whole school signs in from one address: read `IP_CHAIN.md` "Kill switch"
  and "What each limit can and cannot stop" before the day.

## T-30 min

- Countdown page or cohort start, as announced. Students open the site 15–30 minutes early.
- Open and keep open:
  - Render dashboard → service → **Metrics** (CPU, memory) and **Logs**;
  - Admin panel → **Сервисы** (`/ru/admin/services`, API `/platform/infra`);
  - Sentry issues (only if `SENTRY_DSN` is set);
  - UptimeRobot (if set up) and GitHub issues ("Uptime: site check failed").
- Have the status message (below) ready to paste.

## During the exam

**Do not restart** the backend while students are saving, unless it is down (`INCIDENT.md` "During an exam").
Answers already acknowledged are in the database; a restart drops only in-flight requests and costs every student a
reconnect.

**503 `server_busy`.** The server's admission gate answers 503 `server_busy` with `Retry-After: 2` when a request
waited more than 20 s for a slot (`2026-10-23_PHASE_3_LOADTEST.md` §11). It means "full", not "broken". The player keeps unsaved
answers in its queue and retries. Do: watch CPU. If CPU stays near 100 % for minutes, the owner may scale up one size
(a redeploy with zero downtime; still not a restart). Do not: restart, deploy a fix, or change env during the window.

**A student lost time or could not finish.** What exists today (checked in the code on 2026-12-03):
- An open attempt's deadline is fixed **when the attempt starts** (`attempts/engine.py`: started + time limit + extra
  time, capped by "Доступно до"). **There is no UI or API to extend the deadline of an attempt that is already open.**
  The server allows writes for a 45-second grace after the deadline (`ATTEMPT_GRACE_S`).
- **Extend the window for everyone (new starts only):** the test's edit page `/ru/courses/<courseId>/assessments/<assessmentId>/edit`
  → field **«Доступно до»** → later time → save. Students who have not started yet get the longer window. Check on the
  ORT course before the day whether the ORT template lets you edit this field.
- **One student, extra time or a later window (new starts only):** the assignment page
  `/ru/courses/<courseId>/assignments/<assignmentId>` → **«Исключения для учеников»** → **«Добавить исключение»** → set
  «Доступно до», extra minutes or **extra attempts** → save. API:
  `PUT /api/v1/courses/{course_id}/assignments/{assignment_id}/overrides/{enrollment_id}`. For the whole course:
  `/ru/courses/<courseId>/people` → **«Особые условия»** (API `PUT .../enrollments/{enrollment_id}/accommodations`).
  **Extra time is not applied to ORT exams** yet (owner question Q1, `accommodations/effective.py`); extra attempts and
  dates are.
- **Let a student take it again (reopen):** either give **+1 extra attempt** with an exception (above; the old attempt
  stays), or **void** the finished attempt: `/ru/courses/<courseId>/assessments/<assessmentId>/attempts/<attemptId>` →
  **«Аннулировать»** (API `POST /api/v1/courses/{course_id}/attempts/{attempt_id}/void` with a reason). A voided
  attempt does not count, so the student can start again. An attempt still in progress cannot be voided (409); wait
  until the sweep finalizes it after its deadline.
- Who: a teacher of the course with grade rights, decided by the owner for platform-owned ORT courses.

**Status message** (paste in the course announcement and the channels students use):

> **KY:** Урматтуу окуучулар! Учурда платформа жай иштеп жатат. Жоопторуңуз сакталат. Баракты жаппаңыз,
> бир аз күтүңүз. Эгер бет ачылбай калса, 1–2 мүнөттөн кийин жаңыртыңыз. Убакыт жоголсо, бизге жазыңыз: биз
> маселени чечебиз.
>
> **RU:** Уважаемые ученики! Сейчас платформа работает медленнее обычного. Ваши ответы сохраняются. Не закрывайте
> страницу и немного подождите. Если страница не открывается, обновите её через 1–2 минуты. Если вы потеряли время,
> напишите нам: мы решим вопрос.
>
> **EN:** Dear students, the platform is slower than usual right now. Your answers are being saved. Do not close the
> page; please wait a little. If the page does not open, reload it in 1–2 minutes. If you lost time, write to us and we
> will sort it out.

## After the exam

1. **Scale down the same day** (owner): Render → service → Settings → Instance Type → back to **Starter** → Save
   (UNVERIFIED path). Delete `WEB_CONCURRENCY` (or set it to 1). Neon (Launch): compute back to
   **0.25–2 CU**, scale to zero as before. Keep the bigger size **at most 3 hours after the window closes** (late
   submits and the sweep need only minutes).
2. **Cost example**: Pro Plus (4 CPU, $175 month rate) for 3 hours ≈ **$0.70** (strategy §5.2). Forgetting to scale
   down for a whole month costs the full $175.
3. **Check results (agent)**: the number of attempts started = finalized (none stuck in progress after the deadline +
   sweep); results visible to students; no 5xx spike in Render logs; Sentry issues read.
4. **Report** (5 lines, in `docs/state/HANDOFF_NEXT_AGENT.md` or a private note): students, peak CPU and p95 if known,
   errors, what went wrong, what to change next time.
5. The change freeze ends. Delete the exam backup branch only with the owner's OK.
