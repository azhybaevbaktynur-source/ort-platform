# Frontend on Cloudflare Workers (OpenNext): build, preview, first deploy, switch, rollback

Owner decision 2026-12-03 (decision 1 on `docs/PLATFORM_STRATEGY.md`, end state B): keep Render, Neon and R2; move the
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
| `frontend/next.config.ts` | one additive line: the service worker build id also reads `WORKERS_CI_COMMIT_SHA` (Workers Builds) after `VERCEL_GIT_COMMIT_SHA` |
| `frontend/playwright.config.ts` | `E2E_WEB_RUNTIME=workers` serves `E2E_WEB_DIR` with `opennextjs-cloudflare preview` (workerd) instead of `next start`; default unchanged |
| `frontend/.gitignore` | `.open-next/`, `.wrangler/`, `.dev.vars*` |
| `.github/workflows/ci.yml` | job `frontend-workers`: `npm run cf:build` on every push, no deploy, no Cloudflare credentials |

Vercel ignores `wrangler.jsonc`, `open-next.config.ts` and the `cf:*` scripts; `npm run build` is unchanged.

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
Workers Builds the id falls back to the build time, as before). `src/lib/lms/infra.ts` and the Admin → Services card read
the Vercel API with `VERCEL_TOKEN` etc. from the **backend**: after the switch that card shows Vercel (the rollback copy),
not Cloudflare; a Cloudflare card is future work.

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

## 3. First deploy to a `*.workers.dev` preview (owner, once)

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

## 4. Production switch (only after the owner's OK)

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

## 5. Rollback to Vercel (within two weeks)

Vercel stays deployed from `main` the whole time (every merge to `main` still deploys there, so it never falls behind).
Rollback = point people back:
1. Render: `FRONTEND_URL` back to `https://ort-platform-nu.vercel.app` (Vercel stays in `ALLOWED_ORIGINS` all along).
2. With a custom domain: Cloudflare → `ort-web` → remove the custom domain, then point `<domain>` at Vercel
   (`CUSTOM_DOMAIN.md` §2, CNAME DNS only); without one: tell people the old address.
3. GitHub `WEB_ORIGIN` back. People who signed in on the worker origin sign in once more on Vercel.

Keep in sync during the two weeks: the `NEXT_PUBLIC_*` values on Vercel and in the Workers build; every deploy goes to
both (Vercel automatically from `main`, the worker with `npm run cf:deploy` from the same commit or Workers Builds from
`main`). After two weeks without a rollback: owner decides to delete the Vercel project (record in
`docs/PRODUCT_DECISIONS.md`) and remove its origin from `ALLOWED_ORIGINS`.

## 6. CI

Job `frontend-workers` in `.github/workflows/ci.yml`: Node 22, `npm ci`, `npm run cf:build` with a dummy
`NEXT_PUBLIC_API_URL`, then `wrangler deploy --dry-run` to print the bundle size. Build only: it has no Cloudflare
credentials and never deploys. A deploy job (Workers Builds or `wrangler deploy` with a `CLOUDFLARE_API_TOKEN` secret) is
added only at the switch.

## 7. Upgrades

The adapter follows Next.js releases: before a Next.js upgrade, check `npm view @opennextjs/cloudflare@<v> peerDependencies`
(1.20.16+ need Next ≥ 15.5.29), then run `cf:build` and the Workers e2e (role links, ORT exam rules, PWA) before merging.

## 8. How a frontend change reaches production (since 2026-12-04)

Until the owner connects **Workers Builds** (below), the worker does NOT follow `main` by itself; Vercel still does.
After `main` moves with frontend changes, the agent deploys from a clean worktree of that exact commit:
```bash
git worktree add --detach <scratch>/cfbuild <main sha> && cd <scratch>/cfbuild/frontend && npm ci
NEXT_PUBLIC_API_URL=https://api.bilimspace.org npm run cf:build
CLOUDFLARE_ACCOUNT_ID=a95ce0176ee9bcb5c859d47a626743e6 CLOUDFLARE_API_TOKEN="$(tr -d '[:space:]' < ~/.config/ort/cf-token)" \
  npx opennextjs-cloudflare deploy
```
The token file is the owner's (`~/.config/ort/cf-token`, expires 2026-12-18); never print it. Then check
`https://bilimspace.org/ru/login` and the role links. Rollback of one deploy: `npx wrangler rollback` (previous version)
or Cloudflare → `ort-web` → Deployments → Rollback.

**Workers Builds (owner, once; recommended):** Cloudflare → Workers & Pages → `ort-web` → Settings → Build → Connect →
GitHub → `azhybaevbaktynur-source/ort-platform`, production branch `main`; Root directory `frontend`; Build command
`npm run cf:build`; Deploy command `npx opennextjs-cloudflare deploy`; Build watch paths: include `frontend/*`;
non-production branch builds **off**; Build variables `NEXT_PUBLIC_API_URL=https://api.bilimspace.org` and
`NODE_VERSION=22.12.0`. `main` only receives commits whose CI passed (ruleset), so every build is of a green commit.
The `NEXT_PUBLIC_*` values must stay the same on Vercel (rollback copy) except the API origin (Vercel keeps the onrender one).

**E2E on a deployed worker:** build with `NEXT_PUBLIC_API_URL=http://127.0.0.1:<port>`, deploy with
`npx wrangler deploy --name ort-web-e2e`, run
`E2E_REMOTE_WEB_ORIGIN=https://ort-web-e2e.azhybaev-baktynur.workers.dev E2E_API_PORT=<port> npx playwright test …`,
then delete the worker (API `DELETE /accounts/<id>/workers/scripts/ort-web-e2e`).
