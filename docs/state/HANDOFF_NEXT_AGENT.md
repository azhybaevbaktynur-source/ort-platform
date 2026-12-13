# Handoff for the next agent

**Current state only** (AGENTS.md rule 12: replace this file at the end of each session; do not append). History up to
2026-12-08 is in `docs/archive/HANDOFF_HISTORY_2026-10_to_12.md`. Updated 2026-12-13 (session 7: speed, teacher outline, student redesign mockups).

## 0. RESUME HERE (session 7, 2026-12-13, owner disconnected mid-work)

- **Production = `main` 8637168** (deployed 2026-12-13, Render `/health` + Worker `SW_VERSION` 8637168c2711; no
  migration): $0 speed fixes (no course-page waterfall, CORS max-age 7200, fresh-cache exam reads, slimmer `/path`).
  Diagnosis: `docs/research/PERF_FINDINGS_2026-12-13.md` (Render free 0.1 CPU, Neon autosuspend ~1.1 s, waterfall).
  Owner declined paid plans for now.
- **`lms` 41770596 = + teacher outline** (merge of `teacher-outline`: one row per lesson with chips, lesson editor
  Видео/Текст/Проверка, lesson moves with attached items, no Экзамены/Структура/Задания tab layer, ORT «Тесты» list
  with server filters + display titles; no migration). **CI was running when the session stopped: check
  check-runs for 41770596, then `git push origin 41770596:main` (fast-forward; no Neon backup needed: no models or
  migrations), verify /health + SW_VERSION.** The later docs commits on `lms` can go with it.
- **Student redesign (Khan-style), mockups first** — design `docs/designs/student-khan-layout.md` (proposed), owner
  decisions in `PRODUCT_DECISIONS.md` «Owner 2026-12-13» (top bar everywhere, /home stays, phone course tabs at the
  bottom, 4 square states, logo **B1 «Китеп-Тоо»**, palette **Ледник brighter**). Published mockup (owner's private
  artifact): https://claude.ai/artifact/EryMihQpPV6sN1DsKpoLaU (v2 = logo round 2 + colours). **Round 3 was
  interrupted mid-splice**: partial file `docs/screens/student-redesign-2026-12/mockups-round3-wip.html` (may be
  broken; v2 is the safe base), `logo-b1.svg` (final single-file logo), scratch doc copy. Round 3 to finish: B1 only
  (+ favicon), brighter Ледник (show «было»), calm even-lightness icon colours (no carrot orange / pale green,
  colour-blind check), «Шрифты» view (ru + Kyrgyz Ң Ө Ү: Inter / Onest / Golos Text / Manrope / Nunito Sans / IBM
  Plex Sans), denser phone sizes (owner: «too huge»), «Урок» reading view (65–72 ch, 17–18 px desktop / 16 px phone),
  and **«Карта функций»: every current student feature mapped to its place in the new design (owner: very
  important, nothing may be lost)**. Republish the same artifact URL (read it first), then ask the owner to approve
  before any build. Build order after approval: Session B tabs → logo + icons → top bar → course grid → home.

## 1. Where we are (before session 7)

- **Production = `main` 8d2ee01** (deployed 2026-12-10 after 9374cd9 and 144d862; Render `/health` and Worker
  `SW_VERSION` 8d2ee0109f91; no migration, Neon head still `0045`). 144d862: constant-memory video uploads, `rss_mb` /
  `rss_delta_mb` in request logs, `malloc_trim` after big requests (`LMS_MALLOC_TRIM_MB`); Render env
  `MALLOC_ARENA_MAX=2` (OOM on 2026-12-09 was a slow climb, `PRODUCT_DECISIONS.md` «Render out-of-memory»; watch the
  memory chart: start ≈207 MB). 8d2ee01: slice 3 cleanup (lesson-course split and exam space flag code removed).
  Open: lesson counts double-count attached videos («381 урок» vs 193; branch `lesson-count` in progress). Render MCP
  works again (logs, events, metrics). **One course per exam language** (owner 2026-12-09/10,
  `docs/designs/one-course-per-exam.md`, `PRODUCT_DECISIONS.md` «Owner 2026-12-09/10»): the lesson courses were moved
  into «ОРТ (на русском)» `f2a2186b` (28 modules, 193 pages, 228 quizzes, 60 videos) and «ОРТ (на кыргызском)»
  `faf4c969` (31 modules, all unpublished until the native check) with `backend/scripts/merge_lesson_course.py` (ids
  kept, enrolments merged, 57 module reviews → `placement='lesson'`); `4d064ee8` / `06b0955e` are soft-deleted and empty.
  Тесты = full mocks only (`ort_main`); `PATCH exam_course_id` → 422 `exam_link_retired`. Backup
  `backup-2026-12-10-before-one-course-merge` (br-little-resonance-b2kv4c5o). Exam space is **on for everyone**
  (`features.exam_space.mode`, set by SQL 2026-12-09); diagnostic still allow-list. The studio switched its course ids
  and marked its runbook E obsolete. 2 junk modules of `f2a2186b` deleted (backup notes in session scratchpad).
  Left: `study_plan_modules.lesson_course_id` and `courses.exam_course_id` columns (cleanup migration later); review
  detection is a rule (`plans/review.py`: own row + >10 questions).
  Worktrees `agent-af5f40539c275c7e4`, `agent-ad3501cbf78813073` are merged but locked by the session; remove later.

- Before: **`main` 53dfe3a** (deployed 2026-12-08: **session A** = A1 quick fixes, A2 one question card + passage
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
  `before-announcements-0038` and (2026-12-09) `before-cleanup-and-step1`; now production + 9 backups. Next to delete:
  `backup-2026-12-07-before-step1-0039`.
- **Do NOT merge `landing-3c`** (owner): rebuilt in session C. Worktrees kept (uncommitted work, owner to decide):
  `agent-a659d828a9fe2f6f9` (phase-10-s6, differing Histogram.tsx), `agent-aa2cdb431a67a3e62` (old diag-d5b, 21 files).
- **Feature flags:** exam space «Для всех» since 2026-12-09; diagnostic allow-list only (Admin → Services «Включение
  функций», `docs/designs/e5-rollout.md`).

## 2. Next

1. **Studio data fix: DONE** (owner OK in the studio window): production now 316/316 lesson checks linked, 22/22 videos,
   57 module reviews in Уроки (since 2026-12-10), 0 numbered module titles, m00 diagnostics gone from modules. The 2 ru diagnostic quizzes 6d7fd073 / 092f43f0 were
   **deleted 2026-12-10** (owner: «delete them»; the owner's 2 open test attempts removed first, backup
   `backup-2026-12-10-before-one-course-merge`); plan-coverage f2a2186b: leaked_items 0. m00 l04/l05 clean-up complete.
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
