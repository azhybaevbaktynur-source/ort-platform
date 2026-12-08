# Full-history secret scan, 2026-12-03

Tool: gitleaks 8.30.1, default rules, `--redact`, all refs (`--log-opts=--all`: 965 commits, 626 non-merge, 620 with
content, ~21.7 MB). No secret value is written here; findings are identified by gitleaks fingerprint
(`commit:file:rule:line`).

**ROTATE (1 key, low risk): the old Firebase web API key** (Google Cloud, rule `gcp-api-key`), committed 2026-09-29
in `f8c40a1f` (`frontend/.env.local.example` line 2 and `frontend/src/lib/firebase.ts` line 6), still present in
`frontend/.env.local.example` until this slice removed the unused `NEXT_PUBLIC_FIREBASE_*` lines. Firebase web keys
are meant to ship to browsers, so this is not a server credential, but the Firebase system was removed in Phase 5
and an unrestricted key can still be used against that project's Google APIs (sign-ups, quota). Owner: Google Cloud
console → the old Firebase project → APIs & Services → Credentials → delete the browser key (or delete the whole
unused Firebase project). The value stays in git history; deleting the key makes it worthless.

## Findings

| # | Rule | File (line) | Commit | Date | Verdict |
|---|---|---|---|---|---|
| 1 | gcp-api-key | `frontend/.env.local.example` (2) | `f8c40a1f` | 2026-09-29 | **real, rotate** (Firebase web key, see above) |
| 2 | gcp-api-key | `frontend/src/lib/firebase.ts` (6) | `f8c40a1f` | 2026-09-29 | **real, rotate** (same key as #1; file deleted in Phase 5) |
| 3–8 | generic-api-key | `backend/tests/lms/test_infra.py` (31–36) | `01922efb` | 2026-11-08 | test fixture: fake `NEON/RENDER/VERCEL/CLOUDFLARE/BREVO/RESEND` keys built with the word `SECRET`, used to assert that the Services panel never echoes keys |
| 9 | generic-api-key | `backend/tests/lms/test_ort_cutover_flow.py` (116) | `53bc72a9` | 2026-10-23 | test fixture: password of a throwaway student registered on the scratch test DB |
| 10 | generic-api-key | `backend/tests/lms/test_ort_seed.py` (313) | `828fbdb5` | 2026-10-23 | test fixture: password set by a reset token in a test, then used to assert the disabled demo teacher still cannot log in |

Counts: 2 real (one key, rotate), 8 test fixtures, 0 false positives of other kinds.

## Other checks
- Git-excluded working dirs are not in history: `git log --all -- docs/strategy .handoff docs/oneprep_design` is empty.
- No `.env` file with values in history: only `backend/.env.example`, `frontend/.env.example` and
  `frontend/.env.local.example` were ever added; no `*.pem`, `*.key` or `id_rsa` files.
- Repeat after any suspected leak: `gitleaks detect --source . --redact --log-opts="--all"` (keep `--redact`).
  GitHub secret scanning with push protection (`runbooks/GITHUB_SECURITY.md`) covers new pushes.
