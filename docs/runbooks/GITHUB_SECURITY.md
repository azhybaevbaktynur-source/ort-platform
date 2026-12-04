# GitHub security switches (owner only, one time, $0)

The repo now has: `SECURITY.md`, `.github/dependabot.yml`, `codeql.yml` (advanced CodeQL), `dependency-review.yml`,
every action pinned by commit SHA, `permissions: contents: read` by default. These switches live in Settings and only
the repository owner can click them. Path names are GitHub's 2026 UI ("Advanced Security" was "Code security and
analysis" before).

**1. Settings → Advanced Security** (left sidebar, under Security):
- Private vulnerability reporting → **Enable** (this is the contact `SECURITY.md` points to).
- Dependency graph → **Enable** (needed by dependency review).
- Dependabot alerts → **Enable**; Dependabot security updates → **Enable**. Leave "Grouped security updates" on.
- Secret Protection (secret scanning) → **Enable**; Push protection → **Enable**.
- Code scanning → CodeQL analysis: **do NOT click "Set up → Default"**. We ship an advanced workflow
  (`codeql.yml`); turning on default setup as well makes GitHub reject our uploads. After the first run on `main`,
  the page shows "CodeQL: advanced". Copilot Autofix may stay on.

**2. Settings → Rules → Rulesets → New ruleset → New branch ruleset**
- Name `main`, Enforcement status **Active**, Bypass list **empty**.
- Target branches → Add target → Include default branch.
- Tick **Restrict deletions** and **Block force pushes**.
- Tick **Require status checks to pass**; leave "Require branches to be up to date" **unticked**; Add checks
  (source GitHub Actions): `backend-sqlite`, `ort-parity`, `backend-postgres`, `frontend`, `audit`, `i18n`,
  `ort-e2e` (the job names in `ci.yml`). Do not add `dependency-review` or CodeQL (they do not run on pushes).
- Do **not** tick "Require a pull request before merging" or required reviews (one founder plus an agent).
- Create.
- Effect on our workflow: `main` only accepts a commit whose checks already passed, so `main` moves by
  **fast-forward to a green `lms` commit** (`git push origin origin/lms:main` after CI on `lms` is green).
  A merge commit made locally has no checks and is refused; merge `main` into `lms` first, wait for CI, then
  fast-forward. If `audit` goes red for a new advisory, fix or record it in `SECURITY_AUDIT.md` on `lms`.

**Status 2026-12-04:** ruleset `main` is active (id 28716252, checked through the API): default branch, bypass list
empty, deletion and force pushes blocked, required checks `backend-sqlite`, `ort-parity`, `backend-postgres`,
`frontend`, `audit`, `i18n`, `ort-e2e` (not strict). When `cf-workers` is merged, decide whether `frontend-workers`
joins the list.

**3. Settings → Actions → General**
- Actions permissions: **Allow enterprise, and select non-enterprise, actions** → tick "Allow actions created by
  GitHub"; tick **Require actions to be pinned to a full-length commit SHA**.
- Approval for running fork pull request workflows from contributors → **Require approval for first-time
  contributors** (stricter: "for all external contributors").
- Workflow permissions → **Read repository contents and packages permissions**; untick "Allow GitHub Actions to
  create and approve pull requests". (`uptime.yml` and `maintenance.yml` ask for `issues: write` themselves.)
- Save.

**4. Accounts.** Passkey or hardware key plus 2FA on GitHub, Neon, Render, Vercel, Cloudflare, Backblaze
(PLATFORM_STRATEGY §4.1). Check Settings → Security → Code scanning / Secret scanning / Dependabot weekly.
