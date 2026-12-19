# Handoff for the next agent

**Current state only** (AGENTS.md rule 12: replace this file at the end of each session; do not append). History up to
2026-12-08 is in `docs/archive/HANDOFF_HISTORY_2026-10_to_12.md`. Updated 2026-12-19 (staff UI audit + redesign preview, landing v6).

## 0. RESUME HERE: night run 2026-12-20/21: morning report (stopped early: usage limit)

**Live on `main`:** only 37b5e114 (home «Все тесты» per course + docs; Worker SW 96d4eeef). Nothing from the night is on
`main` yet.

**On `lms` only (fd177cbb, pushed), not on `main` because the gates are not all green yet:**
- fc4e386d **R8** org admin + platform admin (org overview with courses, shared bank page, roster import history,
  Сервисы in URL tabs, chips only on exceptions, explainers removed). Shots `docs/screens/staff-audit-2026-12/after/r8/`.
- fa36e165 **R6a rescore backend** (no migration; `docs/designs/test-rescore.md`; SQLite 5592 / PG 5705 passed in
  the agent's run). UI comes with R6b.
- fd177cbb **R5** frame + navigation (white canvas, Phosphor frame, teacher side menu + «На проверке» page
  `GET /me/to-grade`, bottom sheet in all areas, one course menu incl. `/attempts/**`, module breadcrumbs,
  `patchMe` locale, hydration fix via `DictionaryGate`, dead wrappers + legacy `POST /courses/{c}/files` removed).
  Shots `after/r5/`.
- My e2e on a build copy of fd177cbb: 116 passed, 2 skipped, **1 failed: `role-links.spec.ts:174` «platform_admin»
  (desktop)**: fix this first. Backend SQLite suite on fd177cbb: 5597 passed, 69 skipped. CI was still running when the run stopped: check it,
  then `git push origin fd177cbb:main` (no migration), `/health` + live check.

**Stopped mid-work (worktrees under `.claude/worktrees/agent-*`, uncommitted or partly committed; inspect before reuse):**
R7 journal (design `docs/designs/class-journal-data.md`, migration 0047, openpyxl), R6b one test screen, R6c course
pages + outline. Re-brief from the same scope if the worktree is unusable.

**Not started:** onboarding + schools (school CSV of 1,868 schools / 9 regions / 59 districts was extracted to the
session scratchpad only; regenerate with a stdlib xlsx reader, columns school/region/district/okrug only), discussions
(spec `docs/designs/discussions-spec.md`), ranking, R9 landing.

**Agent defaults taken** (PRODUCT_DECISIONS «Agent default 2026-12-21»): staff v2 Q2–Q6, onboarding §4 all eight,
ranking school-year window. Plus: rescore re-points attempts to the new version (old one kept in the grade event),
practice not rescored, late submitters via the «Пересчитать» button; journal PDF deferred, `five_point` 85/70/50,
works weight 50 %; discussions: 24 h rule only for lesson writes, practice attempts count, authors as «Имя Ф.».

**Needs the owner:**
- **Neon is at 10/10 branches.** Migration slices (journal 0047, onboarding, discussions, ranking) cannot reach `main`
  without deleting one backup (oldest `backup-2026-12-07-before-diagnostic-0042`): owner OK needed.
- Shared bank page: org admins who teach nowhere see title/counts only (CP-1) but get «Изменить в курсе»: keep or allow
  read?
- `openpyxl` as a new backend dependency (journal XLSX export).

## 0a. The night-run plan (still the plan)

**First:** if `lms` 96d4eeef (home «Все тесты» grouped per course) is not on `main`, push it once its CI is green
(`git push origin <sha>:main`, fast-forward only). Then check `/ru/home` on bilimspace.org.
Also check why backend `/health` still reported commit `bd7b523` on 2026-12-20 after main moved to 559aa065.
`bd7b523` is not in main's history; maybe Render skips frontend-only commits. Confirm with the next backend change.

**What the owner confirmed on 2026-12-20** (all in `docs/rules/PRODUCT_DECISIONS.md`, the three 2026-12-20 blocks):
- the staff redesign answers;
- the journal without attendance;
- the ranking by the average of all mocks;
- the onboarding questionnaire after registration;
- discussions in «Повторение» with expert badges (all seven points);
- the invite campaign.

The owner also wants the agent to check its own work: no backend function without a screen, no screen calling a
missing route, no errors.

**Open owner questions (do not wait):** use the recommendation and record it in PRODUCT_DECISIONS as «agent default
2026-12-21, owner may override».
- staff preview v2 (https://claude.ai/artifact/FvSP4NteVjHRUYMxKpCE2H): its five questions;
- `onboarding.md` §4: eight questions;
- `rankings.md` §7: the school-year window.

**Work queue, in this order.** One slice at a time. Each slice: design source → build → verify → main → docs.

| # | Slice | Read first | Notes |
|---|---|---|---|
| 1 | **R5 frame + navigation** (all three staff areas) | `designs/staff-ui-redesign.md` §4 S1–S6, §5, §6, §7 (R1 «R5» items, hydration bug); preview v1+v2 | See R5 scope below. |
| 2 | **R6 course, outline, one test screen** | §7 R2 fix plan; preview v2 | See R6 scope below. |
| 3 | **R7 class journal** + assignment headers | `designs/class-journal.md` §3, §4, §6; preview v2 | Architect first for `journal_*` tables (append-only marks); migration. |
| 4 | **R8 organization + platform admin** | §4 O1–O4, A1–A4; §7 R1 «R8» items | Organization: shared bank detail page, roster import history, overview with courses. Admin: Сервисы in tabs, chips only on exceptions. |
| 5 | **Onboarding + profile + schools** | `designs/onboarding.md`, `rankings.md` §3, §5, §7 | Migration. School directory: a CSV of the olympiad sheet's school, region and district columns **only** (the sheet is in the owner's Downloads; read it with `python -I` in scratch; never commit it or any personal data). |
| 6 | **Discussions** S1–S6 | `designs/discussions.md` §7–8 | Migration; the no-leak tests come first. |
| 7 | **Ranking** (ORT board, then the weekly league) | `rankings.md` | Needs #5 live. |
| 8 | **R9 landing**: real screenshots | `designs/landing.md`, staff §6 | Replace `st_*.webp` with real app screens; landing v7. |

**R5 scope**
- White canvas (`app/layout.tsx:48`, `LmsShell.tsx:267/330`); sentence-case group labels (`AreaShell.tsx:78`,
  `SidebarNav.tsx:98`).
- Phosphor in the staff frame; a teacher side menu (Курсы · На проверке · Схемы оценивания · Шаблоны тестов).
- On phones, one section button and a bottom sheet in every area.
- One course menu on every teacher course page, `/attempts/**` included; breadcrumbs by course structure.
- No arrows on buttons («Войти →»).
- `patchMe` locale on language switch.
- Remove the dead wrappers and `TestLibrary.tsx`.
- Fix the auth hydration mismatch.

**R6 scope**
- `/assessments/{id}` with tabs in the URL; redirects from `/edit`, `/attempts` and the quiz assignment page.
- One settings form; «Дать ещё попытку».
- **Rescore**: grading, so an architect design comes first; grade events stay append-only.
- ORT card editor with the structure locked (rule 9; the ORT baselines are re-approved).
- Inline create opens the editor.
- Videos: list, rename, delete, captions.
- The structure unlock button; the wording fixes.

**How each slice is done** (AGENTS.md §5–6, `docs/rules/UI_CONTRACT.md` for anything a student sees):
1. **Architect** (agent `architect`) for authorization, grading, attempts and data models.
   - Short brief: the files, the decisions, the questions.
2. **Implementer** (agent `implementer`, `isolation: worktree`) with a precise brief.
   - Brief: the files to change, the strings to add in en/ky/ru, the tests to add or update, «list every backend
     route you touch and the screen that calls it».
   - Run independent slices in parallel only when they touch different files.
3. **Orchestrator review.** Read the diff, then run all of the checks:
   - the backend SQLite suite (AGENTS.md §5 command, scratch DB) and `alembic check` on local PG when there is a
     migration;
   - `npx tsc --noEmit`, `scripts/check_i18n_parity.py`, `scripts/check_doc_links.py`;
   - the e2e of the touched areas on an rsync build copy;
   - the **UX check at 375 / 1440 / 1920 ru** with screenshots (look at them and fix what is wrong);
   - «after» screenshots into `docs/screens/staff-audit-2026-12/after/`.
4. **Ship it:**
   - commit on `lms`, push, and wait until CI is green (7+ checks);
   - **before a main push with a migration, a Neon backup branch.** Neon may be at its branch limit; deleting a
     branch needs the owner's OK. If there is no room, keep migration slices on `lms`, continue with slices that need
     no migration, and list it for the owner;
   - `git push origin <green sha>:main`;
   - check `https://ort-platform-w77q.onrender.com/health` (backend changes) and the live page;
   - remove the worktree.
5. **Docs:** the design status line, results in the design file, decisions in PRODUCT_DECISIONS, and this §0 updated
   (replace, do not append).

**Stop only for:** money, deleting Neon data, secrets or passwords (rule 7).
- Otherwise decide, record and continue. If a slice is blocked, write why here and take the next one.
- Other sessions push to `main`: always `git fetch` and fast-forward only; never force-push.

**Morning report** for the owner, at the top of this §0:
- what is live (with commits);
- what is on `lms` only, and why;
- the decisions taken as «agent default»;
- the screenshots to look at;
- what still needs the owner.

**Not in this run:**
- the invite campaign (its own chat: `designs/student-outreach.md`; the owner buys the paid plan);
- `backend/.env`;
- the olympiad sheet's personal columns.

**Links:**
- review page: https://claude.ai/artifact/Njr8o26dRPGKNfC5PfBcJQ
- staff v1: https://claude.ai/artifact/5gapfVU3xzPYejQRjdLMKY
- staff v2: https://claude.ai/artifact/FvSP4NteVjHRUYMxKpCE2H
- landing v6: https://claude.ai/artifact/BmhcGZZnaHYsjoFnDwBoWo (the owner still owes the vision wording, the
  contact and the OK)
- the worktree `~/ort-wt-audit` holds the screenshot spec for «after» shots.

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
- Finik: done in the owner's separate session (ort-platform-a5, a9db8394, 2026-12-20).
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
