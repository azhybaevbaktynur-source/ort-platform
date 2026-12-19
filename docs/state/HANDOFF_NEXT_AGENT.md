# Handoff for the next agent

**Current state only** (AGENTS.md rule 12: replace this file at the end of each session; do not append). History up to
2026-12-08 is in `docs/archive/HANDOFF_HISTORY_2026-10_to_12.md`. Updated 2026-12-19 (staff UI audit + redesign preview, landing v6).

## 0. RESUME HERE (2026-12-20: staff redesign answered, audits R1–R3 done, new designs waiting for the owner)

- **Staff UI redesign** (`docs/designs/staff-ui-redesign.md`):
  - The owner accepted all six preview v1 answers (§6). Before any code they want more audit and a detailed plan.
  - Subtask table R1–R9 / N1–N3 in §6.
  - Audits done (§7):
    - R1 linkage: no broken frontend call. Gaps: structure unlock button, org shared bank detail, video
      list/rename/delete/captions, `patchMe` locale, roster import history, dead wrappers.
    - R2 teacher tests: one test screen, retake button, rescore after a key fix (architect), ORT card editor, words.
    - R3: `class-journal.md` (no e-Kundoluk integration; mirror the format and export).
  - **Next: R4 preview v2** (`tpl_v2.html`):
    - one course menu everywhere, breadcrumbs by course structure;
    - «Журнал» with Работы · Уроки · Прогресс;
    - the one test screen; results with «Дать ещё попытку».
  - Then build R5–R8. The R1 gaps and R2 fixes are folded into those slices.
- **New designs waiting for the owner's answers:**
  - `rankings.md` (ORT ranking, «О себе» profile, school directory from the olympiad sheet's school, region and
    district columns, geo statistics);
  - `discussions.md` (lessons, and mock questions in the review only);
  - `class-journal.md` §5;
  - `student-outreach.md`. The invite campaign runs in a **separate chat** with the brief in §6. The olympiad sheet
    (minors' personal data) never enters the repo or the DB. The Brevo free quota of 300 a day is shared with sign-in
    codes, so a separate account and subdomain is needed. The owner must say which school year the sheet is from.
- **Landing v6** https://claude.ai/artifact/BmhcGZZnaHYsjoFnDwBoWo (`landing.md`): the owner still has to give the
  vision wording, the contact number and v6 approval. The header is 2 px too wide at 390. Staff images get replaced
  after the build.
- Staff preview v1: https://claude.ai/artifact/5gapfVU3xzPYejQRjdLMKY.
- Worktree `~/ort-wt-audit` (branch `staff-audit`, an uncommitted screenshot spec) is kept for the «after» shots.
- The owner asked about the sign-in picture of before 2026-12-18 (teal mountains, mascot over them). It was changed by
  2306d805 (brand rework: mascot on white). Restoring it is one file (`components/auth/AuthIllustration.tsx`).

## 0b. State from 2026-12-18 (still current)

- **Finik QR payments live but OFF** (`main` bd7b5231, API + Worker on it; Neon head `0046_payments`, backup
  `backup-2026-12-18-before-payments-0046` br-broad-river-b2nw5rbp; `-0040` deleted with the owner's OK; Neon 10/10).
  Design + security review: `docs/designs/finik-payments.md`. Owner to do: set Pro prices (production has none:
  proposal `docs/research/pro-pricing-2026-12.md`), Admin → Services «Онлайн-оплата» «Только список» + own account,
  one real payment; then the agent checks the `payments` row, the pass, audit `access.payment` and Finik's cabinet,
  and confirms the three open points (webhook carries `data.accountId`, the signature form, QR host `*.finik.kg`).
  Kept for later: player labels follow the interface language, not the test's (owner: maybe later).
  Open owner question: the ИП/bank details they pasted (5 prod accounts + 1 org carry the name; nothing in the repo).
- **Production frontend = `main` 63d89683** (2026-12-18; Worker `SW_VERSION` 63d896830906). The API stays on
  31f3d12 (optional-description fix): Render's `rootDir` is `backend`, so frontend-only pushes do not redeploy it.
- **Brand rework Phase 1 + 2 built and live** (`docs/designs/brand-rework.md`; owner decisions in
  `PRODUCT_DECISIONS.md` «Owner 2026-12-17/18» and the two «Owner 2026-12-18» rounds): Onest everywhere, Лазурит
  #0369da, `slate` classes carry zinc, white student page, crest logo and app icons, `@phosphor-icons/react`
  (option B; icon rule), mascot cut-outs (only on white), lesson reading CSS, «Уроки» and «Обзор» per preview v4.
  Same deploy: lesson video bar auto-hide (162f3ce9) and module names inside their subject (fc8b16b3).
- **Landing (in design, not built):** `docs/designs/landing.md`; preview v5 https://claude.ai/artifact/RLH1rjobChyXbYPL7ERXwD
  (v2–v4 kept); sources and rebuild script in `docs/screens/landing-2026-12/`. Owner still to give: the vision wording,
  the contact number, v5 approval; then build it and the same covers in the in-app catalog.
- **Next:** Phase 2b (the remaining lucide icons in student pages → Phosphor; no arrows after link text), Phase 3
  landing (parked by the owner; new headline needed; the current landing hero puts the mascot on #edf4fe), student
  video tours (`docs/designs/student-tour-videos.md`: 9:16, the studio's male TTS voice), the real Free/Pro split.


## 2. Next

1. **Studio data fix: DONE** (owner OK in the studio window): production now 316/316 lesson checks linked, 22/22 videos,
   57 module reviews in Уроки (since 2026-12-10), 0 numbered module titles, m00 diagnostics gone from modules. The 2 ru diagnostic quizzes 6d7fd073 / 092f43f0 were
   **deleted 2026-12-10** (owner: «delete them»; the owner's 2 open test attempts removed first, backup
   `backup-2026-12-10-before-one-course-merge`); plan-coverage f2a2186b: leaked_items 0. m00 l04/l05 clean-up complete.
2. **Session A: DONE and deployed** (above). Not done: production journey with the test account (needs the owner or
   re-enabled QA accounts: owner decision); comparison labels in the test language (ky wording); code on
   QuizStatsOut/import summary.
3. **Session B: DONE** inside the student redesign (2026-12-14: five tabs, no reorder on Уроки, one «Начните здесь»
   mark, Уроки grid). Left from B: the helper-text audit (CONSISTENCY_AUDIT Appendix B) on the other screens.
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
- **Neon is at 10/10 branches** (production + 9 backups). The next backup needs the owner's OK to delete the oldest:
  `backup-2026-12-07-before-exam-space-0040` (br-rough-resonance-b27twu0i). Newest:
  `backup-2026-12-17-before-subject-courses` (br-snowy-sound-b2861mw4).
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
- **Worktrees:** none left (all removed 2026-12-14 with the owner's OK, incl. the uncommitted phase-10-s6 and diag-d5b
  leftovers). Delete `/tmp/agy_fe_*`, `/tmp/agy_pg_*`, `/tmp/agy_t_*` after each slice: the disk is nearly full.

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
