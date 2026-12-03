# Platform decisions 2026-12-03: progress

Owner brief: `docs/PLATFORM_STRATEGY.md` Appendix B. Decisions: same file, "Owner decisions 2026-12-03", and
`docs/PRODUCT_DECISIONS.md`.

| Item | Branch | State |
|---|---|---|
| 5.3 #1 sweep lock + #7 statement timeout | `zero-z1-db` | in progress |
| 5.3 #2 email off the request path | `zero-z2-email` | in progress |
| 5.3 #3 Dockerfile + `render.yaml` | `zero-z3-docker` | merged to `lms`; image build not run (no Docker locally) |
| Weekly encrypted backup to B2 + drill; GitHub security; secret scan | `zero-z4-backup-sec` | merged to `lms`; round trip tested locally; waits for the owner's B2/age/Neon role/GitHub secrets |
| 72 h step in INCIDENT.md; plan-upgrade and exam-day runbooks | `zero-z5-runbooks` | merged to `lms` |
| Frankfurt load test: script + cost (not run) | `zero-z6-loadtest` | in progress |
| Frontend on Cloudflare Workers (OpenNext), link check per role | `cf-workers` | built and tested locally (role-links 12/12 twice on workerd, ORT e2e 3/3, pixel-identical screens); Vercel builds with Node 24; **production not switched**, unmerged until the owner's OK |
