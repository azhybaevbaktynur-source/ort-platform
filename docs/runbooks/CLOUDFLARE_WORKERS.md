# Frontend on Cloudflare Workers (OpenNext): build, preview, deploy, rollback

**Since 2026-12-05 (owner): Cloudflare Workers is the only frontend.** Vercel is no longer a rollback: disconnected
from GitHub, its last build redirects `ort-platform-nu.vercel.app` to `https://bilimspace.org`, and the project is
deleted on 2026-12-11. Deploys: Workers Builds from `main` (§8). Previews and tests: §9. Rollback: an earlier Worker
version (`CUSTOM_DOMAIN.md` "Rollback"). Sections 3–5 below are the record of the switch.

Owner decision 2026-12-03 (decision 1 on `docs/archive/2026-12-03_PLATFORM_STRATEGY.md`, end state B): keep Render, Neon and R2; move the
frontend from Vercel to Cloudflare Workers with the OpenNext adapter **before launch**. Built on branch `cf-workers`;
Vercel stays production and the rollback for two weeks after the switch. **Production does not switch until the owner
says OK.** Nothing in this runbook has been deployed yet.

**Status 2026-12-04: production.** `cf-workers` is merged into `lms`/`main`. Worker `ort-web` (account
`a95ce0176ee9bcb5c859d47a626743e6`, workers.dev subdomain `azhybaev-baktynur`) serves `https://bilimspace.org` as a
Custom Domain; first deploy from `main` 2583cd7 (upload 20,075 KiB, gzip 3,113 KiB, startup 15 ms). Workers Paid is on
(owner). Before the switch the e2e (role links for every role on desktop and phone, ORT exam rules, login, student links,
lesson video: 18/18) ran on the same bundle deployed to Cloudflare as a temporary worker `ort-web-e2e` (deleted after)
with `E2E_REMOTE_WEB_ORIGIN` (§2) and the seeded local backend.

## 1. What the branch contains

| File | What |
|---|---|
| `frontend/package.json` | devDependencies `@opennextjs/cloudflare` 1.20.15 (supports Next `>=15.5.28 <16`, our 15.5.28) and `wrangler` 4.163.0 (exact, both older than two weeks on 2026-12-03); scripts `cf:build`, `cf:preview`, `cf:deploy` |
| `frontend/wrangler.jsonc` | worker `ort-web`, `main: .open-next/worker.js`, `compatibility_date` 2026-11-15, flags `nodejs_compat` + `global_fetch_strictly_public`, static assets binding `ASSETS`. No `account_id`, no secrets (public repo) |
| `frontend/open-next.config.ts` | read-only incremental cache from the static assets (`static-assets-incremental-cache`): we have no ISR, no revalidation, no Server Actions, so no R2/KV cache bucket is needed |
| `frontend/scripts/cf_headers.mjs` | runs after the OpenNext build; writes `.open-next/assets/_headers` from `.next/routes-manifest.json` (see 1.1) |
| `frontend/next.config.ts` | the service worker build id reads `WORKERS_CI_COMMIT_SHA` (Workers Builds; `VERCEL_GIT_COMMIT_SHA` until 2026-12-05) |
| `frontend/playwright.config.ts` | `E2E_WEB_RUNTIME=workers` serves `E2E_WEB_DIR` with `opennextjs-cloudflare preview` (workerd) instead of `next start`; default unchanged |
| `frontend/.gitignore` | `.open-next/`, `.wrangler/`, `.dev.vars*` |
| `.github/workflows/ci.yml` | job `frontend-workers`: `npm run cf:build` on every push, no deploy, no Cloudflare credentials |

### 1.1 What Vercel did, and how Workers does the same

| Vercel / `next start` today | On Workers |
|---|---|
| `headers()` of `next.config.ts` (CSP, `nosniff`, Referrer-Policy, Permissions-Policy on everything but `/api/*`; `no-cache` on `/service-worker.js` and `/sw.js`) | Pages and route handlers: applied by the OpenNext router inside the worker (same `next.config.ts`). Static files (`/_next/static`, `public/`) are served by Workers static assets **without** running the worker, so `cf_headers.mjs` copies the compiled rules into `_headers`. A new header rule with an unknown `source` fails `cf:build` until it is mapped there |
| `/_next/static/*` `public, max-age=31536000, immutable` | the same, from `_headers` |
| Rewrite `/api/v1/:path*` → `BACKEND_URL` (used when `NEXT_PUBLIC_API_URL` is unset; production calls the API origin directly, `useBackendWarmup` included) | OpenNext proxies external rewrites with `fetch`; checked locally (both runtimes reach the backend) |
| `/manifest.webmanifest`, `/service-worker.js` (force-static route handlers) | prerendered at build time, served by the worker from the read-only cache; same `Content-Type` and `Cache-Control` as `next start` |
| `public/sw.js`, `public/icons/*` | static assets; `sw.js` keeps `Cache-Control: no-cache`; icons `public, max-age=0, must-revalidate` (Vercel: `public, max-age=0, must-revalidate`) |
| HTML `Cache-Control: s-maxage=31536000` (Vercel's edge cache, purged per deploy) | same header; Cloudflare does not cache Worker responses unless the Cache API is used, so a deploy shows at once |
| `vercel.json` `regions: ["fra1"]` | no equivalent needed: the worker runs at the Cloudflare location nearest the student; it calls nothing but static assets (the browser calls Render directly) |

Vercel-specific items found (grep `VERCEL`, `@vercel`): no `@vercel/*` package, no Vercel Analytics or Speed Insights, no
middleware, no `next/image`, no ISR. Only `VERCEL_GIT_COMMIT_SHA` in `next.config.ts` (handled above; outside Vercel and
Workers Builds the id falls back to the build time, as before). The Admin → Services Vercel card was removed on
2026-12-05; the Workers card (usage monitoring) covers the frontend.

## 2. Local build and preview

```bash
cd frontend
npm ci
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000 npm run cf:build    # prebuild (split dictionaries) + next build + OpenNext bundle + _headers
npm run cf:preview -- --ip 127.0.0.1 --port 8787               # workerd on http://127.0.0.1:8787
npx wrangler deploy --dry-run --outdir /tmp/cf_dry             # size only: "Total Upload: … / gzip: …"; no login needed
npx wrangler check startup --outfile /tmp/worker-startup.cpuprofile   # local startup CPU profile
```

`NEXT_PUBLIC_*` values are baked in at **build** time (as on Vercel). Never run the build inside the main checkout's
`frontend/` while a dev server runs there (AGENTS.md §5): use a git worktree with its own `npm ci` (the tested way; an
rsync copy with a symlinked `node_modules` was not tried for the OpenNext bundle).

Measured on 2026-12-03 (macOS, wrangler 4.163.0): total upload 19,320 KiB, gzip 2,990 KiB; local startup profile 25 ms
active CPU. Cloudflare's limits page (2026-11-25) says: worker size 64 MiB uncompressed on Free and Paid, "There is no
compressed size limit"; startup must finish within 1 s; CPU per request 10 ms on Free (too tight for server rendering),
30 s default on Paid. Hence the Workers Paid plan (5 USD/month minimum: 10 M requests and 30 M CPU ms included; static
asset requests free).

E2E on Workers (same specs as on Node):
```bash
cd frontend
NEXT_PUBLIC_API_URL=http://127.0.0.1:8710 npm run cf:build
E2E_WEB_RUNTIME=workers E2E_API_PORT=8710 E2E_WEB_PORT=3710 E2E_DIR=/tmp/ort_e2e_cf \
  npx playwright test e2e/role-links.spec.ts e2e/ort.spec.ts --project=default
```

Results 2026-12-03 (local, same backend seed, Chrome): role-links 12/12 twice on Workers (12/12 on `next start`);
login 1/1, ort (exam rules) 3/3, student-links 1/1, oauth-google (stub) 11/11, lesson-video 1/1 on both; pwa 5/5 on
`next start`, on Workers 4/5 then 5/5 (the iPhone install test opens «Ещё» on `/ru/courses` while the client-side
redirect to `/ru/home` is still running; a timing race of the test, not reproduced). Screens login, student home and
course page at 375 and 1440 px (ru): 0 differing pixels Workers vs Node. `wrangler dev` is slower per request than
`next start` locally (lesson-video 22 s vs 10 s), which says nothing about production speed.

## 3. First deploy to a `*.workers.dev` preview (done 2026-12-03/04; record)

1. [owner] Cloudflare dashboard (the account that already holds R2) → Workers & Pages → subscribe to **Workers Paid**
   (5 USD/month; required before production traffic, recommended already for the preview: Free gives 10 ms CPU per
   request). Paying is the owner's action.
2. [owner] Give the agent a way to deploy, one of:
   - run `npx wrangler login` once on this machine (browser OAuth; nothing is stored in the repo), or
   - create an API token: My Profile → API Tokens → Create Token → **Custom token**, name `ort-web deploy`,
     permission **Account → Workers Scripts → Edit** for this account only (add **Account → Account Settings → Read**
     if wrangler asks for it), no zone permissions until the custom domain step. Give the agent
     `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` as environment variables of the shell, never in a file of the
     repo. The template "Edit Cloudflare Workers" also works but grants more (KV, R2, routes).
3. [agent] Build with the production values and deploy:
   ```bash
   cd frontend
   NEXT_PUBLIC_API_URL=https://ort-platform-w77q.onrender.com \
   NEXT_PUBLIC_R2_PUBLIC_BASE_URL=<same as Vercel's value, if set> \
   npm run cf:deploy          # cf:build + opennextjs-cloudflare deploy → https://ort-web.<account-subdomain>.workers.dev
   ```
   Build-time variables are the same `NEXT_PUBLIC_*` as Vercel's project settings (`NEXT_PUBLIC_API_URL`,
   `NEXT_PUBLIC_R2_PUBLIC_BASE_URL`; `NEXT_PUBLIC_SW_VERSION` and `NEXT_PUBLIC_MASCOT_SVG` are computed). The worker needs
   **no runtime secrets** (no bindings besides `ASSETS`). If Workers Builds (Git integration) is used instead of a local
   deploy: build command `npm run cf:build`, deploy command `npx opennextjs-cloudflare deploy`, root `frontend`, the
   `NEXT_PUBLIC_*` under Settings → Build → Build variables; Node ≥ 22.12 (wrangler's engine).
4. [owner or agent with Render access] Render → backend → Environment: add the workers.dev origin to `ALLOWED_ORIGINS`
   (comma-separated; this one wins over `BACKEND_CORS_ORIGINS`), keep the Vercel origin. Render redeploys.
5. Check: `/ru/login` loads, sign-in works (the token is in `localStorage` of the new origin, no cookies cross origins),
   the role link check passes against the preview, `/manifest.webmanifest` and `/service-worker.js` answer 200.

Known limit of the preview: Google sign-in returns the person to `FRONTEND_URL` (one value on Render, today Vercel), so
on the workers.dev preview "Продолжить через Google" ends signed in on **Vercel**. Password sign-in, emails' links and
everything else are origin-independent except emails, which also use `FRONTEND_URL`. That is expected until the switch.
Google's redirect URIs are on the backend origin and do not change; "Authorized JavaScript origins" are not used.

## 4. Production switch (done 2026-12-04; record, and the checks in 4.6 are still the post-deploy checks)

The site address changes, so **everyone signed in is signed out once** (the token lives in the old origin's storage) and an
installed app (PWA) must be **reinstalled** from the new address (`CUSTOM_DOMAIN.md` step 0, `SERVICE_WORKER.md`). Do it in
a quiet hour, ideally together with the custom domain so students change address only once.

1. Workers Paid active (step 3.1). Latest `main` deployed to the worker with production `NEXT_PUBLIC_*`.
2. Address:
   - with the domain (preferred): zone on Cloudflare (`CUSTOM_DOMAIN.md` §1), then Workers & Pages → `ort-web` →
     Settings → Domains & Routes → **Add Custom Domain** `<domain>` (and `www.<domain>` redirect). The token then also
     needs **Zone → Workers Routes → Edit** if the agent adds it; the dashboard route is simpler for the owner;
   - without a domain: `https://ort-web.<subdomain>.workers.dev` becomes the site; the move to the domain later signs
     everyone out a second time.
3. Render → Environment: `FRONTEND_URL` = the new origin (emails, Google sign-in landing); `ALLOWED_ORIGINS` = new origin
   **plus** `https://ort-platform-nu.vercel.app` (rollback). Redeploy; check `/health` shows the commit.
4. GitHub → Actions variables `WEB_ORIGIN` (uptime and maintenance workflows, `CUSTOM_DOMAIN.md` §7) = the new origin.
5. Vercel: keep the project deployed from `main`; optionally show a "we moved" notice there later (not before the
   two weeks end).
6. Checks: `/ru/login`, sign-in with password and Google, a student opens a course and starts and finishes a test, the
   role link check against the new origin, PWA install, `https://ort-platform-w77q.onrender.com/health`.

## 5. Rollback

Vercel is not a rollback any more (owner 2026-12-05). A bad deploy is rolled back to an earlier Worker version:
`CUSTOM_DOMAIN.md` "Rollback" (dashboard **Deployments → ⋯ → Rollback**, or `npx wrangler rollback <version-id>`), then
the bad commit is reverted on `main` so the next Workers Build does not deploy it again.

## 6. CI

Job `frontend-workers` in `.github/workflows/ci.yml`: Node 22, `npm ci`, `npm run cf:build` with a dummy
`NEXT_PUBLIC_API_URL`, then `wrangler deploy --dry-run` to print the bundle size. Build only: it has no Cloudflare
credentials and never deploys. Deploys are Workers Builds (§8): Cloudflare builds `main` itself, so CI needs no
Cloudflare secret.

## 7. Upgrades

The adapter follows Next.js releases: before a Next.js upgrade, check `npm view @opennextjs/cloudflare@<v> peerDependencies`
(1.20.16+ need Next ≥ 15.5.29), then run `cf:build` and the Workers e2e (role links, ORT exam rules, PWA) before merging.

## 8. How a frontend change reaches production: Workers Builds

Workers Builds (Cloudflare's Git integration) builds and deploys `ort-web` on every push to `main` that touches
`frontend/`. `main` only receives commits whose CI passed (ruleset), so every build is of a green commit. The build uses
Cloudflare's own build token (created when the repository was connected), not the owner's personal token.

Settings (Cloudflare → Workers & Pages → `ort-web` → Settings → Build): repository
`azhybaevbaktynur-source/ort-platform`; production branch `main`; root directory (Path) `frontend`; build command
`npm run cf:build`; deploy command `npx opennextjs-cloudflare deploy`; builds for non-production branches **off** (§9);
build watch paths include `frontend/*`; build variables `NEXT_PUBLIC_API_URL=https://api.bilimspace.org`,
`NODE_VERSION=22.12.0`. A new `NEXT_PUBLIC_*` value goes there (it is baked in at build time) and needs a new build.

After a push to `main` with frontend changes [agent]: Cloudflare → `ort-web` → Deployments shows a Workers Builds
version of the commit (build log under Settings → Build → or the commit's check on GitHub);
`curl -s https://bilimspace.org/service-worker.js` shows `SW_VERSION` = the first 12 characters of the commit; then
`https://bilimspace.org/ru/login` and the role link check (§4.6). A failed build leaves the previous version active.
Bad deploy: `CUSTOM_DOMAIN.md` "Rollback".

Manual deploy (only if Workers Builds is broken; needs a token with Workers Scripts Edit; the owner's
`~/.config/ort/cf-token` expires 2026-12-18, never print it), from a clean worktree of the exact `main` commit:
```bash
git worktree add --detach <scratch>/cfbuild <main sha> && cd <scratch>/cfbuild/frontend && npm ci
NEXT_PUBLIC_SW_VERSION=<first 12 chars of sha> NEXT_PUBLIC_API_URL=https://api.bilimspace.org npm run cf:build
CLOUDFLARE_ACCOUNT_ID=a95ce0176ee9bcb5c859d47a626743e6 CLOUDFLARE_API_TOKEN="$(tr -d '[:space:]' < ~/.config/ort/cf-token)" \
  npx opennextjs-cloudflare deploy
```

## 9. Previews and tests (Workers only)

- **Local preview**: `npm run cf:build` + `npm run cf:preview` (§2), workerd on `127.0.0.1:8787` against a local backend.
- **Deployed test worker**: below. It is the way to test a branch on Cloudflare itself.
- **No branch preview builds**: a preview version runs on its own `*.workers.dev` address, which the API's CORS
  (`ALLOWED_ORIGINS`) does not accept, so nobody could sign in there; and it would spend build minutes. Left off on purpose.
- E2E on the Node runtime (`next start`) stays the default of `playwright.config.ts`; `E2E_WEB_RUNTIME=workers` runs the
  same specs on workerd (§2).

**E2E on a deployed worker:** build with `NEXT_PUBLIC_API_URL=http://127.0.0.1:<port>`, deploy with
`npx wrangler deploy --name ort-web-e2e`, run
`E2E_REMOTE_WEB_ORIGIN=https://ort-web-e2e.azhybaev-baktynur.workers.dev E2E_API_PORT=<port> npx playwright test …`,
then delete the worker (API `DELETE /accounts/<id>/workers/scripts/ort-web-e2e`).
