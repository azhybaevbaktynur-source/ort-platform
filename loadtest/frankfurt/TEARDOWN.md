# Frankfurt load test: teardown checklist

Do this the same day the last run ends (`docs/designs/frankfurt-loadtest-plan.md` §8). Every line is one click or one
command; tick it in the PR or the decision log. Nothing here touches production.

1. **Results are safe first** (agent, laptop, from a worktree without `backend/.env`):
   `API_ORIGIN=<temp API URL> LT_DATABASE_URL=<load-test direct URL> loadtest/frankfurt/run_frankfurt.sh fetch`
   then `... summary`. Commit `loadtest/results/frankfurt_*.json` and the table in `docs/archive/2026-12-03_PHASE_11_LOADTEST.md`.
2. **Render: delete the web service `ort-loadtest-api`** (owner, dashboard: service > Settings > Delete). Deleting
   stops billing; suspending a paid service may still bill (UNVERIFIED), so delete.
3. **Render: delete the cron job `ort-loadtest-generator`** (owner). Check no run is in progress first (Events tab).
4. **Render: delete the Blueprint** `render-loadtest` (owner, Blueprints page) so a later sync cannot recreate them.
5. **Render: check the list** shows only the production service `ort-platform-w77q` (agent with the Render MCP
   `list_services`, read only) and that the production service's instance type and env vars are unchanged.
6. **Neon: delete the load-test project** (owner; the agent may not delete Neon data without the owner's explicit
   OK). It holds synthetic data only (`lt_*@loadtest.example`). Production project `noisy-sound-20763725` is not
   touched by this test: no branch was created there.
7. **Local**: remove any file outside the repo that held a connection string or token (`/tmp/lt_frankfurt/`,
   shell history entries if a URL was pasted inline), and the agent's worktree.
8. **Billing check after 24 h** (owner): Render > Billing shows the instance hours of both services stopping on the
   test day; Neon > Billing shows the load-test project gone.

If any step is skipped, the worst case is in `frankfurt-loadtest-plan.md` §7 (a forgotten Pro Plus API costs
about $5.75 per day).
