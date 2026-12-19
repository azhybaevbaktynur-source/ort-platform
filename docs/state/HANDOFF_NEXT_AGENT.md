# Handoff for the next agent

**Current state only** (AGENTS.md rule 12: replace this file at the end of each session; do not append). History up to
2026-12-08 is in `docs/archive/HANDOFF_HISTORY_2026-10_to_12.md`. Updated 2026-12-17 (session 8: ORT subject tests).

## 0. RESUME HERE (2026-12-18: brand rework and Finik payments deployed)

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
- **Landing (in design, not built):** `docs/designs/landing.md`; preview v4 https://claude.ai/artifact/8WeCkXWBVLzDuptVAMNVrT
  (v2, v3 kept); sources and rebuild script in `docs/screens/landing-2026-12/`. Owner still to give: the vision wording,
  the contact number, v4 approval; then build it and the same covers in the in-app catalog.
- **Next:** Phase 2b (the remaining lucide icons in student pages → Phosphor; no arrows after link text), Phase 3
  landing (parked by the owner; new headline needed; the current landing hero puts the mascot on #edf4fe), student
  video tours (`docs/designs/student-tour-videos.md`: 9:16, the studio's male TTS voice), the real Free/Pro split.

### Before (session 8, 2026-12-17: ORT subject tests)

- **Production = `main` 12931b9** (deployed 2026-12-17; Render `/health` + Worker `SW_VERSION` 12931b9; no migration,
  Neon head still `0045`; backup `backup-2026-12-17-before-subject-courses` br-snowy-sound-b2861mw4, oldest backup
  `before-step1-0039` deleted with the owner's OK). Before it: e55e7b1 = session 7 (speed fixes, teacher outline, the
  whole student redesign `docs/designs/student-khan-layout.md`; details archived in
  `docs/archive/HANDOFF_HISTORY_2026-10_to_12.md`).
- **ORT subject tests built** (`docs/designs/ort-subject-tests.md`, approved; audit `docs/state/SUBJECT_TESTS_AUDIT.md`;
  owner answers `PRODUCT_DECISIONS.md` «Owner 2026-12-14/17»): locked template `ort_subject`, 7 subject profiles, timers
  80 min math/physics/chemistry and 60 the rest, passages in english/native_language, **13 draft subject courses seeded**
  (ids in `docs/rules/CONTENT_STUDIO_GUIDE.md` §8.4; verified on production: 13 rows, `exam_family=ort`, B subject,
  owner + admin enrolled), ORT-family helpers replace hard-coded `"ort"` checks (backend test + `check_ort_constants.py`
  refuse new ones), main ORT template no longer takes subject tests, hub + catalog fold subject courses into one
  «Предметные тесты» card, subject course tabs Сегодня · Тесты · Прогресс while there are no lessons.
- **Next:** the studio (session ort-content-studio-89) runs its acceptance (brief §5: import preview `exam_type=subject`
  in «ОРТ: Математика», create + preview an 80-min test) and uploads; first test per subject free. The platform admin
  publishes a subject course when its first test is published. Then UI_CONTRACT §7.3 production journey on a subject
  course. Not built: a subject picker in the create-course UI for `ort_subject` (courses are seeded).
- **CI e2e is flaky** (different test each run: student-home P2, teacher-to-student «Сохранить», diagnostic e-mail
  code, student-shell phone bar); `gh run rerun <id> --failed` until green; `main` needs all 7 checks on the exact sha.
- Open from session 7: production journey with a test student (no QA account), owner questions (in-app name/password
  change, lessons Noto Sans → Inter, Q2/Q5/Q7 of the redesign doc). CI Linux has a 15 px scrollbar: phone rows ≤ 360 px.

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
