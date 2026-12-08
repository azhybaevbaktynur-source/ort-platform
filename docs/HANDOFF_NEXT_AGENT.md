# Handoff for the next agent

**Current state only** (AGENTS.md rule 12: replace this file at the end of each session; do not append). History up to
2026-12-08 is in `docs/archive/HANDOFF_HISTORY_2026-10_to_12.md`. Updated 2026-12-08 (session 5).

## 1. Where we are

- **Production = `main` = `lms` 315df23** (deployed 2026-12-08: CP-1 content protection; Render `/health` and Worker
  `SW_VERSION` both 315df23). Neon head **`0044_email_canonical`**; the one mailbox with 3 accounts is allowed by the cap.
  Product: BilimSpace, https://bilimspace.org (Worker `ort-web`) + https://api.bilimspace.org (Render) + Neon + R2.
- **Owner 2026-12-08: STOP new features.** This session wrote the consistency audit; **nothing is built until the owner
  answers it**:
  - `docs/CONSISTENCY_AUDIT_2026-12.md`: owner summary, points 1–11, decisions D1–D6, build plan A/B/C.
  - Mockups: `docs/CONSISTENCY_AUDIT_2026-12_screens/`.
  - Rules: `docs/UI_CONTRACT.md` (proposed; referenced from AGENTS.md rules 11–12).
- **Do NOT merge `landing-3c`** (owner): its screenshots show screens that will change. Branch head dadcd024, worktree
  `.claude/worktrees/agent-a2da9ec6960f6dfdc`. It is rebuilt in session C on the new screens.
- **Feature flags:** exam space and diagnostic are allowlist-only (Admin → Services «Включение функций»). Switching
  them on for everyone is the owner's step (`docs/phases/E5_ROLLOUT.md`).

## 2. Next (after the owner's OK on the audit)

1. **Studio data fix** (no code; studio `ort-content-studio-22` via SendMessage; its production writes need the owner's
   OK typed in its window). Audit §1:
   - link the 316 lesson checks and 24 ky videos (`lesson_item_id`);
   - set 45 reviews and finals to `placement: tests`;
   - delete m00 l04/l05 in ru and ky (this also closes the 13-question leak into ru diagnostic form 1);
   - strip «NN.» from 47 module titles.
2. **Session A:** one test-taking experience.
   - Quick fixes: URL language wins, footer switcher removed, deleted-mock mistakes hidden, Bishkek dates, the
     unlinked-check warning, «NN.» strip.
   - `QuestionView` with 0 pixel difference on the ORT baselines.
   - Player settings from the server; the diagnostic moves into the player.
   - `assessments.code` + display title.
3. **Session B:** course page.
   - Tabs Сегодня · Уроки · Тесты · Повторение · Прогресс.
   - Plan: no reorder, one «Начните здесь».
   - Сегодня and Уроки per the mockups.
   - Helper texts per audit Appendix B.
4. **Session C:** Finik preparation behind a flag with a fake provider, then the landing redesign (the mascot at most
   once; migration 0045 needs a Neon slot).
5. **Docs move** (audit §11): only after the owner's OK (D5). One `git mv` commit with link fixes only.

## 3. Waiting on the owner

- The audit decisions D1–D6.
- E5 switch-on (own and test accounts first, then «Для всех»; diagnostic «Для всех» only with the gate green per
  language and m00 l04/l05 removed in the same step).
- `backend/app/lms/privacy/policies/operator.json` details (legal name, ИНН, address, e-mails, phone).
- Check that Render does not set `DATA_REQUEST_DUE_DAYS`.
- Finik: legal entity, contract and API keys.
- The usage-monitoring tokens on Render (issue #27; `usage-alerts.yml` 404s until then).
- The ky diagnostic form 1 real import (OK in the studio window).
- **Neon is at 10/10 branches.** The next migration needs the owner's OK to delete an old backup. Oldest:
  `backup-2026-12-05-before-org-rename` (br-billowing-firefly-b2oow9af). Newest:
  `backup-2026-12-08-before-email-0044` (br-floral-math-b29zz63h).
- **2026-12-11:** give the owner the Vercel delete-project clicks and `ALLOWED_ORIGINS=https://bilimspace.org,https://www.bilimspace.org`
  (`runbooks/CUSTOM_DOMAIN.md` Phase 3).
- **2026-12-18:** the owner's Cloudflare token (`~/.config/ort/cf-token`, manual CLI deploys only) expires.
- Open follow-ups:
  - server-side re-consent gate;
  - guardian re-consent for v2;
  - inactive-account deletion;
  - flag-code removal one release after «Для всех»;
  - Finik + #11 sales view.

## 4. How work is done

- **Deploy:**
  1. CI green on `lms`.
  2. Neon backup branch before any `main` push that touches models, migrations or DB files.
  3. `git push origin <lms sha>:main` (fast-forward only; never a merge commit or a force-push on `main`).
  4. Check `https://api.bilimspace.org/health` `commit` and `https://bilimspace.org/service-worker.js` `SW_VERSION`.
  5. Read-only SQL check of the migration.

  Rollback: `runbooks/ROLLBACK.md`, `runbooks/CUSTOM_DOMAIN.md`.
- **CI polling:** the GitHub check-runs API without a token (60 requests/h; poll at most every 2–5 min). Failure text
  is at `/check-runs/{id}/annotations`. Every wait loop has an upper bound.
- **Gates for a slice:**
  - full SQLite + PG suites (AGENTS.md §5);
  - ORT parity and golden tests, and the ORT baselines;
  - affected e2e specs, `tsc`, i18n parity;
  - the UX check at 375/1440/1920 ru;
  - **plus** (UI_CONTRACT §7) a production read-only count of the data the feature depends on, and the student journey
    on production with the test account.
- **Agents:**
  - Opus orchestrator; implementers on Opus (Sonnet for simple, well-specified work); Fable only for hard design and
    security reviews; no Haiku.
  - Every agent that creates branches gets `isolation: "worktree"`.
  - Parallel agents use their own `/tmp/agy_t_<slice>` and e2e ports.
  - Never `git add -A` in a worktree with symlinked `venv`/`node_modules`.
  - Remove a subagent's worktree after its branch is merged.
  - Write findings to files; keep chat short.
- **Known flakes:** `student-home.spec.ts` P2 (CI), the PG test
  `test_platform_overview::test_database_line_remeasures_when_older_than_an_hour` (local PG only),
  `test_ip_failure_limit_counts_failures_only`.
- **Worktrees to clean** (with care; check merged + clean first):
  - `agent-a644f9246c3597d16` (mobile-a, locked: `git worktree remove -f -f`);
  - `agent-a6ee7eb0006616d8f` and `agent-aa2cdb431a67a3e62` (diag-d5b, merged; the second has leftovers to discard);
  - `agent-a659d828a9fe2f6f9` (phase-10-s6).
  
  `.claude/worktrees/` also holds about 749 stale doc copies.

## 5. Where things are

Code map: AGENTS.md §3. Decisions: `docs/PRODUCT_DECISIONS.md` (latest sections at the end). Current designs:
- `docs/phases/EXAM_SPACE_DESIGN.md`
- `docs/phases/DIAGNOSTIC_ONBOARDING_DESIGN.md` (its order rule is to be replaced per audit §3)
- `docs/phases/STUDENT_STEP1_DESIGN.md`
- `docs/phases/COURSE_GENERALITY_AUDIT.md`
- `docs/phases/SUBSCRIPTION_DESIGN.md`
- `docs/CONTENT_PROTECTION_AUDIT.md`

Studio contract: `docs/CONTENT_STUDIO_GUIDE.md`, `docs/BUNDLE_FORMAT.md`. Runbooks: `docs/runbooks/`. Legal drafts: `docs/legal/`.

If something is unclear: the latest owner statement wins over any document, and code wins over documents.
