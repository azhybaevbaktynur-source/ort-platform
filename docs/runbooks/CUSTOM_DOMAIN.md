# Custom domain: bilimspace.org

The owner bought **`bilimspace.org`** on 2026-12-03 through Cloudflare Registrar, in the same Cloudflare account that will
run the frontend on Workers (zone Active, Free plan, nameservers `dan`/`penny.ns.cloudflare.com`, registry expiry
2027-12-03). Decision record: `PRODUCT_DECISIONS.md` "Owner 2026-12-03: domain bilimspace.org".
Frontend move to Workers: `CLOUDFLARE_WORKERS.md` (branch `cf-workers` until the switch). Email: `EMAIL_DOMAIN.md`.

**Switched 2026-12-04** (owner's OK the same day): site `https://bilimspace.org` on the Worker `ort-web` (Custom Domain),
`www` 301 by a Redirect Rule, API `https://api.bilimspace.org` (Render custom domain, CNAME DNS only, certificate
issued). Render env set by the owner in one save: `ALLOWED_ORIGINS` (bilimspace.org, www, and the Vercel origin for
rollback), `FRONTEND_URL=https://bilimspace.org`, `OAUTH_PUBLIC_BASE_URL=https://api.bilimspace.org`. GitHub
variables `API_ORIGIN`/`WEB_ORIGIN` set. Zone: SSL Full (strict), Always Use HTTPS, TLS 1.2 minimum, Bot Fight Mode
off. Email Routing on (`support@` → owner, `no-reply@` dropped). Owner checks 2026-12-05: login, sign-up email (link to
bilimspace.org), lesson video; Web Analytics off, auto-renew on, UptimeRobot on the new addresses. **Switch done.**

**Owner 2026-12-05: Cloudflare Workers is the only frontend.** Vercel is no longer a rollback: its project is
disconnected from GitHub and its last build redirects `ort-platform-nu.vercel.app` to `https://bilimspace.org` (2.6);
the project is deleted on 2026-12-11 if bilimspace.org runs cleanly until then (Phase 3). The safety net is a rollback
to an earlier Worker version (**"Rollback"** below). Workers Builds deploys `main` (`CLOUDFLARE_WORKERS.md` §8).

Original plan text (phases 0–2 are history now; kept as the record of how the switch was made): production does not switch until the owner says OK to the Workers switch. Until then no web record (`@`, `www`,
`api`) exists in the zone, and nothing on the domain points to production. Only the email records (phase 0) go in now.

| What | Address | Served by | Cloudflare proxy |
|---|---|---|---|
| Site | `https://bilimspace.org` (canonical) | Worker `ort-web`, Custom Domain | Proxied (Cloudflare creates the record) |
| `www` | `https://www.bilimspace.org` → 301 to `https://bilimspace.org` | Cloudflare Redirect Rule | Proxied |
| Backend | `https://api.bilimspace.org` | Render custom domain; `ort-platform-w77q.onrender.com` stays enabled | **DNS only** (grey cloud) |
| Images (optional) | `https://img.bilimspace.org` | R2 public bucket, Custom Domain | Proxied (Cloudflare creates it) |
| Email out | `no-reply@bilimspace.org` | Brevo | DNS only (records) |
| Email in (optional) | `support@bilimspace.org` → owner's inbox | Cloudflare Email Routing | n/a |

Why `api` is DNS only: Render issues and renews its own certificate and must see the requests; a Cloudflare proxy would
also add a hop to `X-Forwarded-For`, so the rate limiter's `RATE_LIMIT_PROXY_HOPS` (`IP_CHAIN.md`) would have to be
measured again. Render's Cloudflare guide allows proxying later; we do not need it.

Who does what: **[owner]** = a dashboard the agent has no access to, or paying. **[agent]** = code, docs, Render env
(Render MCP), Neon (MCP), GitHub (gh).

---

## Phase 0. Now, before any switch (safe: moves no user)

### 0.1 Zone settings [owner, Cloudflare → bilimspace.org]
1. **SSL/TLS → Overview → Configure → Custom SSL/TLS → Full (strict)** → Save. (New zones start on "Automatic"; set it
   explicitly so a later proxied record can never fall back to plain HTTP to an origin.)
2. **SSL/TLS → Edge Certificates**: Always Use HTTPS **On**; Minimum TLS Version **TLS 1.2**; Automatic HTTPS Rewrites
   **On**. Leave **HSTS off** for now (turn it on, without preload, a month after the switch).
3. **Security → Bots**: Bot Fight Mode **Off** (it can challenge students behind one school or mobile-carrier IP and
   it cannot be skipped per path on the Free plan).
4. **Domain Registration → Manage → bilimspace.org**: Auto-renew **On**; check the registrant email is one the owner
   reads. Account → two-factor login on (passkey or key), PLATFORM_STRATEGY §4.1.

### 0.2 Email [owner, then agent]
All of `EMAIL_DOMAIN.md` (filled in for `bilimspace.org`): Brevo domain, DKIM, one SPF, DMARC, optional Email Routing
for `support@`. Then [agent] switches the sender on Render (`EMAIL_FROM=no-reply@bilimspace.org`) and checks the headers.
This changes only the From address; links in emails keep pointing to the current site until switch day.

---

## Phase 1. The day before the switch (after the owner's OK; adds addresses, moves nobody)

### 1.1 Backend address [owner: Render and Cloudflare dashboards]
1. Render → service `ort-platform` → Settings → **Custom Domains → + Add Custom Domain** → `api.bilimspace.org` → Save.
   Render shows the target `ort-platform-w77q.onrender.com`.
2. Cloudflare → bilimspace.org → DNS → Records → **Add record**: Type `CNAME`, Name `api`, Target
   `ort-platform-w77q.onrender.com`, Proxy status **DNS only** (click the orange cloud until it is grey), TTL Auto → Save.
   No `AAAA`, no `A` for `api`.
3. Render → Custom Domains → **Verify**; wait for "Certificate issued" (usually minutes).
4. Keep "Render Subdomain" **enabled** (default): the old address stays the fallback.

Verify [agent]: `curl -s https://api.bilimspace.org/health` shows the same `commit` as the onrender address;
`curl -sI https://api.bilimspace.org/health | grep -i server` shows Render, not cloudflare.

### 1.2 Google sign-in, additive [owner: Google Cloud Console]
Credentials → OAuth client "ORT backend" → **Authorized redirect URIs → + Add URI**
`https://api.bilimspace.org/api/v1/auth/google/callback` → Save. Keep the onrender URI (rollback).
OAuth consent screen → **Branding**: Authorized domains **+ Add** `bilimspace.org`; App home page
`https://bilimspace.org/ru`; Privacy policy `https://bilimspace.org/ru/policies/privacy`; Terms `https://bilimspace.org/ru/policies/terms`
(if Google asks for domain ownership: Google Search Console → Add property → Domain `bilimspace.org` → copy the TXT value
→ Cloudflare DNS `TXT @ google-site-verification=…`; it coexists with the SPF TXT). "Authorized JavaScript origins" are
not used by our server-side flow.

### 1.3 Images, optional [owner: Cloudflare → R2]
R2 → the **public** bucket (`R2_BUCKET`) → Settings → Custom Domains → **Add** `img.bilimspace.org` → Connect → wait for
**Active**. Free; Standard class, no lifecycle rules (AGENTS.md rule 5). Keep `r2.dev` public access **enabled**.
The env and the one-time SQL rewrite of stored page/announcement image URLs are in phase 2 (2.5).

---

## Phase 2. Switch day (only after the owner's OK; quiet hour)

Everyone signed in is signed out once (the token lives in the old origin's browser storage); an installed app must be
reinstalled from `bilimspace.org` (`SERVICE_WORKER.md`). [agent] Write down the current values of every variable below
privately (not in the repo) for the rollback.

### 2.1 Worker build with the new addresses [agent]
Production build variables (baked in at build time):

| Variable | Value |
|---|---|
| `NEXT_PUBLIC_API_URL` | `https://api.bilimspace.org` (also feeds the CSP `connect-src`) |
| `NEXT_PUBLIC_R2_PUBLIC_BASE_URL` | `https://img.bilimspace.org` if 1.3 is done, else the current value |

`npm run cf:deploy` from the `main` commit (`CLOUDFLARE_WORKERS.md` §3–4). Same values on **Vercel** (Production env) and
a Vercel redeploy, so the rollback copy talks to the same API.

### 2.2 Site and www on the Worker [owner: Cloudflare dashboard]
1. Workers & Pages → `ort-web` → Settings → **Domains & Routes → + Add → Custom domain** → `bilimspace.org` → Add.
   Cloudflare creates the DNS record and the certificate itself (do not add an `A`/`AAAA`/`CNAME` for `@` by hand).
2. `www`: DNS → Add record: Type `AAAA`, Name `www`, IPv6 `100::`, **Proxied** (orange) → Save. (A placeholder address:
   the request never leaves Cloudflare, the rule below answers it.)
3. Rules → **Redirect Rules → Create rule → template "Redirect from WWW to Root"** (or custom): When incoming requests
   match `Hostname equals www.bilimspace.org` → Dynamic redirect, expression
   `concat("https://bilimspace.org", http.request.uri.path)`, status **301**, **Preserve query string** on → Deploy.

Verify: `curl -sI https://bilimspace.org/ru/login` 200 with `server: cloudflare`;
`curl -sI 'https://www.bilimspace.org/ru/login?x=1'` 301 → `https://bilimspace.org/ru/login?x=1`.

### 2.3 Backend environment [agent via Render MCP; all in one save = one redeploy]

| Variable | New value | Note |
|---|---|---|
| `ALLOWED_ORIGINS` | `https://bilimspace.org,https://www.bilimspace.org,https://ort-platform-nu.vercel.app` | CORS; wins over `BACKEND_CORS_ORIGINS`. Vercel stays for the two-week rollback |
| `FRONTEND_URL` | `https://bilimspace.org` | Every link in every email (codes, reset, email change, invitations, enrollment forms, teacher and catalog mail) and the landing page after Google sign-in |
| `OAUTH_PUBLIC_BASE_URL` | `https://api.bilimspace.org` | Google `redirect_uri` = this + `/api/v1/auth/google/callback` (must already be listed: 1.2) |
| `R2_PUBLIC_BASE_URL` | `https://img.bilimspace.org` | Only if 1.3 is Active and `NEXT_PUBLIC_R2_PUBLIC_BASE_URL` is already deployed (2.1) |
| `EMAIL_FROM` | `no-reply@bilimspace.org` | Already done in phase 0 |

No cookie needs a domain: sign-in is a bearer token; the only cookie (Google sign-in flow) is host-only on the API,
`SameSite=Lax`, and `api.bilimspace.org` is same-site with `bilimspace.org`. Wait for `/health` to show the commit.

### 2.4 Monitoring [owner: UptimeRobot; agent: GitHub]
- [owner] UptimeRobot → the `/health` monitor → Edit → URL `https://api.bilimspace.org/health` (keyword `healthy`
  unchanged); the login monitor → `https://bilimspace.org/ru/login`. Keep the two old monitors **paused**, not deleted,
  for the two weeks (resume them on rollback). Free plan allows 50 monitors.
- [agent] GitHub → Actions **variables** `API_ORIGIN=https://api.bilimspace.org`, `WEB_ORIGIN=https://bilimspace.org`
  (`gh variable set`); `uptime.yml` and `maintenance.yml` read them. Then run Uptime once.
- Sentry: **no change needed.** We only send backend events (server SDK, no Origin header); "Allowed Domains" (Project →
  Settings → Security & Privacy) filters browser events only. If you ever narrow it from `*`, list `bilimspace.org` and
  `*.bilimspace.org`. Optional: Sentry → Settings → Organization → keep the same environment name `production`.

### 2.5 Images, if 1.3 was done [agent]
Neon backup branch `backup-YYYY-MM-DD-before-img-domain` first. Pages and announcements store the image URL of upload
time in `body_md`/`body_html`; the page sanitizer accepts only the current `R2_PUBLIC_BASE_URL`, so re-saving an old page
would drop its `r2.dev` images. Rewrite once (`<old>` = the previous `R2_PUBLIC_BASE_URL` without trailing slash):
```sql
SELECT count(*) FROM pages WHERE body_md LIKE '%<old>/%' OR body_html LIKE '%<old>/%';
SELECT count(*) FROM announcements WHERE body_md LIKE '%<old>/%' OR body_html LIKE '%<old>/%';
UPDATE pages SET body_md = replace(body_md, '<old>/', 'https://img.bilimspace.org/'),
                 body_html = replace(body_html, '<old>/', 'https://img.bilimspace.org/')
 WHERE body_md LIKE '%<old>/%' OR body_html LIKE '%<old>/%';
UPDATE announcements SET body_md = replace(body_md, '<old>/', 'https://img.bilimspace.org/'),
                         body_html = replace(body_html, '<old>/', 'https://img.bilimspace.org/')
 WHERE body_md LIKE '%<old>/%' OR body_html LIKE '%<old>/%';
```
Question, cover and asset image URLs are computed at read time and follow the env at once.

### 2.6 Old address (done 2026-12-05, owner's decision that day)
Skipped on switch day (Vercel was the rollback). On 2026-12-05 the last Vercel build carried a permanent redirect of
every path (path and query kept) so bookmarks and links in emails sent before the switch still work, then the project
was disconnected from GitHub, which freezes that build:
```json
"redirects": [{ "source": "/:path*", "destination": "https://bilimspace.org/:path*", "permanent": true }]
```
`vercel.json` is then removed from the repo (nothing builds it any more). The redirect lives until the project is
deleted (Phase 3, 2026-12-11); after that `ort-platform-nu.vercel.app` answers 404.

### 2.7 Checks [agent; role link check as in `CLOUDFLARE_WORKERS.md` §4.6]
`/ru/login` loads; password sign-in; Google sign-in (lands on `bilimspace.org`); student opens a course, starts and
finishes a test; teacher and admin pages; role link check against `https://bilimspace.org`; an email (password reset)
arrives From `no-reply@bilimspace.org` with a link to `bilimspace.org`; PWA install; browser console has no CSP errors on
a course page with images; `https://ort-platform-w77q.onrender.com/health` and `https://api.bilimspace.org/health` same
commit.

### Rollback: back to an earlier Worker version (the safety net since 2026-12-05)
The rollback to Vercel is gone (owner 2026-12-05). A bad frontend deploy is undone on Cloudflare: every deploy is a
Worker **version** (code, static assets, settings; the `NEXT_PUBLIC_*` values are baked into it), and the 100 most
recent versions can be made active again in seconds. The backend has its own rollback (`ROLLBACK.md`).

When: after a frontend deploy the site is broken (`/ru/login` fails, white page, console errors, role link check red).

1. **Find the last good version.** Cloudflare → Workers & Pages → `ort-web` → **Deployments**. The active version is on
   top; Workers Builds versions name their commit. The commit being served now:
   `curl -s https://bilimspace.org/service-worker.js` (`SW_VERSION` = first 12 characters of the commit).
2. **Roll back.**
   - [owner, dashboard] on the good version, the three dots **⋯** on the right → **Rollback** → message (e.g.
     `rollback to <sha>: <reason>`) → confirm. It becomes a new deployment with 100 % of traffic on `bilimspace.org` at once.
   - [agent, CLI] needs a Cloudflare token with Workers Scripts Edit (the owner's `~/.config/ort/cf-token` expires
     2026-12-18; after that the dashboard path, or the owner creates a new token):
     `npx wrangler versions list --name ort-web`, then
     `npx wrangler rollback <version-id> --name ort-web --message "rollback to <sha>: <reason>"` (without an id:
     the version before the latest; `--message` skips the prompts).
3. **Keep the next build from undoing it.** Workers Builds deploys every push to `main` that touches `frontend/`, and that
   new version replaces the rollback. Revert or fix the bad commit on `lms` → CI green → fast-forward `main` (handoff
   "Deploy"); that build becomes the next active version. Until then push no frontend change to `main`. To pause
   deploys entirely: `ort-web` → Settings → Build → Deploy command `npx opennextjs-cloudflare upload` (builds and uploads
   a version without activating it); set it back to `npx opennextjs-cloudflare deploy` afterwards.
4. **Check:** `service-worker.js` shows the good commit; `/ru/login`, a sign-in, the role link check
   (`CLOUDFLARE_WORKERS.md` §4.6). Someone with a page open during the switch may see a failed chunk load once (version
   skew); a reload fixes it. Installed apps pick up the restored service worker on their next visit.

Limits: only the 100 most recent versions (older than 30 days and outside those 100 are deleted). A rollback changes no
backend, database or R2 data: if the bad deploy came with a backend change the old frontend cannot talk to, roll the
backend back as well (`ROLLBACK.md`) or fix forward. Every version since 2026-12-04 is built for `https://api.bilimspace.org`.

If Cloudflare Workers as a whole is down (not a bad deploy): there is no second frontend any more. Follow `INCIDENT.md`
and watch https://www.cloudflarestatus.com; the API at `https://api.bilimspace.org` keeps running.

---

## Phase 3. After the switch

- **+1 week** [owner]: remove the onrender redirect URI at Google. [agent] remove nothing else yet.
- **2026-12-11** (owner 2026-12-05, moved from 2026-12-18), if bilimspace.org ran cleanly until then: [owner] delete the
  Vercel project (Vercel → project → Settings → General → **Delete Project**); Render `ALLOWED_ORIGINS` =
  `https://bilimspace.org,https://www.bilimspace.org` (no `vercel.app`). The agent gives the exact clicks that day.
- **+1 month**: HSTS on (max-age 6 months, include subdomains, **no** preload); DMARC to `p=quarantine` (`EMAIL_DOMAIN.md` §3).
- Platform name: if it becomes "BilimSpace" (owner's call; not decided), one commit: `common.appName` in `en.json`,
  `ky.json`, `ru.json` (also the installed app name), `APP_NAME` in `backend/app/services/email_service.py`, `MFA_ISSUER`
  and `PROJECT_NAME` in `config.py`, the Google consent screen app name, Brevo sender name.
- Docs that name the live hosts [agent]: `AGENTS.md` §6 rule 7 (health URL), `HANDOFF_NEXT_AGENT.md`, runbooks
  `DEPLOY.md`, `ROLLBACK.md`, `INCIDENT.md`, `GOOGLE_SIGN_IN.md`, `IP_CHAIN.md`, `MAINTENANCE.md`, `EXAM_DAY.md`. Leave
  historical phase docs as they are. The Render subdomain stays enabled for good (fallback and deploy check).

## Order on the day (summary)
0 (now): zone settings, email. 1 (day before): `api` CNAME + Render domain, Google URI, optional `img`.
2 (switch): Worker build → Worker custom domain + www redirect → Render env (one save) → monitors and GitHub vars →
optional SQL rewrite → `vercel.app` redirect → checks. On failure: Rollback.

## Sources (checked 2026-12-03)
- Workers Custom Domains: https://developers.cloudflare.com/workers/configuration/routing/custom-domains/
- Redirect www to apex: https://developers.cloudflare.com/rules/url-forwarding/examples/redirect-www-to-root/
- SSL/TLS encryption modes: https://developers.cloudflare.com/ssl/origin-configuration/ssl-modes/
- Render custom domains: https://render.com/docs/custom-domains ; Cloudflare DNS for Render:
  https://render.com/docs/configure-cloudflare-dns
- R2 custom domains: https://developers.cloudflare.com/r2/buckets/public-buckets/
- Vercel redirects: https://vercel.com/docs/routing/redirects
- Workers rollbacks (checked 2026-12-05): https://developers.cloudflare.com/workers/configuration/versions-and-deployments/rollbacks/ ;
  version skew: https://developers.cloudflare.com/workers/versions-and-deployments/version-skew/
