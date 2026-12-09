# Handoff for the next agent

**Current state only** (AGENTS.md rule 12: replace this file at the end of each session; do not append). History up to
2026-12-08 is in `docs/archive/HANDOFF_HISTORY_2026-10_to_12.md`. Updated 2026-12-08 (session 5).

## 1. Where we are

- **Production = `main` 53dfe3a** (deployed 2026-12-08: **session A** = A1 quick fixes, A2 one question card + passage
  numbers, A3 player settings + diagnostic in the player, A4 `assessments.code`; Render `/health` and Worker `SW_VERSION`
  53dfe3a). Neon head **`0045_assessment_code`** (368 codes, 0 duplicates); backup `backup-2026-12-08-before-code-0045`
  (br-summer-unit-b2wam0kt). Results: `docs/rules/PRODUCT_DECISIONS.md` «Agent 2026-12-08: session A».
  Product: BilimSpace, https://bilimspace.org (Worker `ort-web`) + https://api.bilimspace.org (Render) + Neon + R2.
- **Owner answered the audit 2026-12-08 (D1–D6, `docs/rules/PRODUCT_DECISIONS.md`); build plan running.**
  `docs/state/CONSISTENCY_AUDIT_2026-12.md`, mockups `docs/screens/consistency-audit-2026-12/`, rules
  `docs/rules/UI_CONTRACT.md` (approved). Session A slice plan: scratchpad `sessionA/PLAN.md` of session 0098037f.
- **Done this session:** docs reorganised (`docs/README.md`, map `docs/archive/2026-12-08_DOCS_MOVE_MAP.md`, link check
  `scripts/check_doc_links.py` in CI); D2 test junk **permanently deleted on production** (3 old mocks with 10 attempts,
  bank ort_coomo_101, course «цоомо», the teacher-deleted course «орт секом подготовка», 2 code-named files in
  «основной орт тест цоомо», video l02_pace; backup `backup-2026-12-08-before-junk-delete` br-dark-star-b2aff68l;
  verified 0 left; mock №1 bank 30e7f3ff kept). **8 orphaned R2 objects (~19.8 MB)** remain: keys in D2 plan §4
  (scratchpad `d2/D2_PLAN.md`): 2 `img/` (public bucket) + 6 `priv/` (private); delete by exact key from the Cloudflare
  dashboard or a one-off `R2StorageService.delete_object_unsafe` run (the agent cannot read `backend/.env`).
- **Neon branches** (owner OK: delete the oldest as needed, keep the 4 newest): deleted `before-org-rename` and
  `before-announcements-0038`; now production + 9 backups. Next to delete: `backup-2026-12-06-before-cleanup-and-step1`.
- **Do NOT merge `landing-3c`** (owner): rebuilt in session C. Worktrees kept (uncommitted work, owner to decide):
  `agent-a659d828a9fe2f6f9` (phase-10-s6, differing Histogram.tsx), `agent-aa2cdb431a67a3e62` (old diag-d5b, 21 files).
- **Feature flags:** exam space and diagnostic are allowlist-only (Admin → Services «Включение функций»). Switching
  them on for everyone is the owner's step (`docs/designs/e5-rollout.md`).

## 2. Next

1. **Studio data fix: DONE** (owner OK in the studio window): production now 316/316 lesson checks linked, 22/22 videos,
   45 reviews in «Тесты», 0 numbered module titles, m00 diagnostics gone from modules. **Open:** the 2 ru diagnostic
   quizzes 6d7fd073 / 092f43f0 cannot be deleted while the owner's test account (usr_12395e6e1460) has an open attempt
   on each; until then plan-coverage shows leaked_items 13 (blocks diagnostic «Для всех»). Owner: finish them or say
   «удали эти 2 попытки» (Neon backup first), then the studio retries the DELETEs.
2. **Session A: DONE and deployed** (above). Not done: production journey with the test account (needs the owner or
   re-enabled QA accounts: owner decision); comparison labels in the test language (ky wording); code on
   QuizStatsOut/import summary.
3. **Session B:** course page (tabs, no reorder, one «Начните здесь», Сегодня/Уроки mockups, helper texts).
4. **Session C:** Finik behind a flag with a fake provider, then the landing (mascot at most once; renumber landing's
   migration after 0045).
5. **Mocks:** ru «Пробный ОРТ №1» **live** 2026-12-09 (assessment eecf5ab3, code ort_coomo_15_ru_mf_y, free, 5×30,
   bank 30e7f3ff; one unsubmitted teacher preview attempt 00d25cee); №2 (paid,
   coomo_16, AI-solved key, re-solve all 150 first) ≈ Dec 10–11; ky picks (5×30 only; 20/40 sets never as mocks): №1 free ort_sebat_17_18_4_kg_mf_n, №2 paid
   ort_sebat_14_15_2_kg_mf_n (re-solve fixed items, swap 2–3 items shared with ky lessons, native check of the ky title).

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

Code map: AGENTS.md §3. Decisions: `docs/rules/PRODUCT_DECISIONS.md` (latest sections at the end). Current designs:
- `docs/designs/exam-space.md`
- `docs/designs/diagnostic.md` (its order rule is to be replaced per audit §3)
- `docs/designs/student-lessons.md`
- `docs/designs/course-generality.md`
- `docs/designs/subscription.md`
- `docs/designs/content-protection.md`

Studio contract: `docs/rules/CONTENT_STUDIO_GUIDE.md`, `docs/rules/BUNDLE_FORMAT.md`. Runbooks: `docs/runbooks/`. Legal drafts: `docs/legal/`.

If something is unclear: the latest owner statement wins over any document, and code wins over documents.
