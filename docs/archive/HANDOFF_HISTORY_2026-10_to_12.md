> **Archived 2026-12-08.** This is the old `docs/state/HANDOFF_NEXT_AGENT.md` with every resume note up to session 4 (2026-12-08). Current state: `docs/state/HANDOFF_NEXT_AGENT.md`.

# Handoff for the next agent

**Rewritten 2026-10-26, updated 2026-11-06 (new direction)** (end of a long session; the owner starts a fresh chat to save tokens). This file + `AGENTS.md` + the memory notes are enough to continue. Treat this file as the source of truth for "where we are".

## 0. NEXT SESSION PLAN (owner 2026-12-04, items 9 and 10; read this first)

**>>> RESUME HERE (2026-12-08, session 4 END: owner disconnected; content protection CP-1 waiting to deploy, landing building) <<<**
Production = `main` a667fc3 (D4/D5, E4, E5 switches, legal; Neon head `0043_separate_consent`). Since then on `lms`:
- **CP-1 content protection** (`docs/designs/content-protection.md` + «CP-1 status» table; decisions in
  PRODUCT_DECISIONS «Agent 2026-12-08: content protection CP-1»): practice `/check` 30/min + 600/day, student attempt
  starts 150/day (+20/10 min), content reads 300/min in-process, register 300/IP/day; migration
  **`0044_email_canonical`** (canonical e-mail, non-unique index; a 4th live verified account on one mailbox is refused
  with `email_mailbox_limit`; exact duplicates still «email taken»); locked Pro steps carry no link/URL; video URL TTL
  300 s; /org shared-bank routes: content only for bank-course staff + org teachers (org admins keep editing via
  course routes: Phase 9); platform-course pages/files outside a published module item → 404 for students;
  authenticated API responses `no-store`. Production read-only check before deploy: **1 mailbox with 3 accounts**
  (allowed by the cap of 3).
- CI fixes after the merge: `test_anonymize` fixture fills `users.email_canonical` (PG-only failure);
  two CP-1 retry-after assertions were day-boundary dependent (fixed in ae79cee).
- **State at stop:** CI on ae79cee: everything green (incl. ort-e2e: P2 passed) EXCEPT the date-dependent
  `test_platform_announcements` tests, fixed in the last commit on `lms`; re-check CI on the `lms` tip. NOT deployed.
  **Next agent:** (1) check CI on the `lms` tip (`scratchpad ci_wait.sh <sha>` pattern: GitHub check-runs API; failure
  text is readable via `/check-runs/{id}/annotations`, no token needed); (2) if `ort-e2e` fails ONLY on
  `student-home.spec.ts:200` «P2 … one API round» (`/auth/me` chained), it is the known CI flake — but it failed on
  2 of 3 recent runs, so if it fails again on the tip, investigate whether CP-1's `no-store` (backend
  `core/security_headers.py`) or the read limiter changed the hub's cold load before deploying; (3) when green: Neon
  backup branch `backup-2026-12-08-before-email-0044` (Neon is at 9/10 branches: creating it makes 10/10; the
  NEXT migration needs the owner's OK to delete an old backup), then `git push origin <sha>:main`, check
  `https://api.bilimspace.org/health` commit + `https://bilimspace.org/service-worker.js` `SW_VERSION`, then
  `select version_num from alembic_version` = `0044_email_canonical` and
  `SELECT email_canonical, count(*) FROM users WHERE deleted_at IS NULL GROUP BY 1 HAVING count(*) > 1;` (expect the
  one mailbox with 3).
- **Landing 3c FINISHED on branch `landing-3c`** (head dadcd024, pushed, NOT merged): S1 copy (ru first screen
  «Подготовка к ОРТ онлайн. Первый пробный тест — бесплатно.», one button «Начать бесплатный тест» → /register), S2
  real screens (Сегодня, Путь, player, result; WebP 30–40 kB, en/ky/ru), S3 metadata/OG/sitemap/robots, D5 counter
  (migration `0045_landing_counts`, `POST /public/visit` 120/IP/h, sign-ups counted at registration, admin overview
  30-day card), «Pro — от N сом» only when a price is set. Post-sign-up path unchanged (catalog?welcome=1 → course →
  Записаться → Сегодня → mock), recorded in PRODUCT_DECISIONS. Agent gates: backend SQLite 5495 passed, 3 failed in
  `test_platform_announcements.py` (date-dependent; FIXED on lms after the agent ran: default banner start = now − 1 h); PG
  `test_database_line_remeasures_when_older_than_an_hour` fails locally (known local-only). Lighthouse not run
  (Playwright estimate LCP ~0.57 s, CLS 0, first view 412 kB > 250 kB budget, mostly shared JS). Screens:
  scratchpad `landing_shots/` (session b7faffd8) — do the orchestrator UX check (ru+ky 375/1440/1920) before merge.
  Owner inputs still missing: public contact address (`landing.contacts.body`), Pro prices + season end, ORT exam
  date, quotes later. Deploy needs a Neon backup slot (owner OK to delete an old backup: Neon will be 10/10 after the
  CP-1 backup).
- (old note) **Landing 3c** (`docs/archive/2026-11-13_LANDING_DESIGN.md` Direction A + owner answers D2/D5; platform name BilimSpace) was
  being built by an implementer on branch **`landing-3c`** (worktree `.claude/worktrees/agent-a2da9ec6960f6dfdc`) when
  the owner disconnected: S1 copy/structure, S2 real exam-space screenshots via `e2e/landing-screens.spec.ts`, S3
  metadata/OG/sitemap/robots, D5 first-party visit counter (migration `0045_landing_counts`, `POST /public/visit`,
  admin overview). Check `git log origin/landing-3c` and the worktree for uncommitted work; finish or restart the
  slice from that brief; UX check at 375/1440/1920 ru+ky (screens in scratchpad `landing_shots/` of session
  b7faffd8 if they exist); needs its own Neon backup (owner OK to free a branch slot first).
- **Owner to-do (unchanged):** E5 switch-on per `docs/designs/e5-rollout.md` (Admin → Services «Включение функций»:
  add own + test accounts, phone journey, then «Для всех»; diagnostic «Для всех» only with the gate green per language
  AND the studio unpublishing ru m00 l04/l05 lesson quizzes in the same step); fill
  `backend/app/lms/privacy/policies/operator.json` (legal name+form, ИНН, address, data e-mail, support e-mail, phone;
  no new policy version needed); check Render does not set `DATA_REQUEST_DUE_DAYS`; ~$3 Gemini credit for the
  studio's video render; Finik needs entity + contract + API keys; optional B2 backups → EU Central; OK to delete an
  old Neon backup before the next migration.
- **Studio (`ort-content-studio-22`):** ru diagnostic form 1 IMPORTED on production (owner OK in its window): blocks
  math_1 8cbe649c-56b6-4ff3-8103-435413af7e74, math_2 00fb676d-c15e-49bd-95a7-087d6e5ec577, analogies
  a83a61d2-475b-40e5-81bb-c8b5ff701793, reading 8596808f-0e18-4d46-b9ab-ccb8b951c02f, grammar
  42d3be47-9c6f-41d1-9a64-484b93eec01c (verified: published, free, 16/10/6/8/10 items; plan-coverage form 1 complete);
  `leaked_items` = 13 (ru m00 l04 quiz 7, l05 quiz 6) until the E5 switch-over. ky form 1 PREVIEW clean (0/0,
  16/10/6/8/10, language final); the real ky import waits for the owner's OK in the studio window. The studio has
  the owner's student test guide (second account azhybaev.baktynur@kaist.ac.kr: register as student, add to both
  allowlists in Admin → Services, join exams, invite to the private ru prep course; ky prep course is a draft).
  Leak switch-over agreed (see above). Coverage `*_draft` counts + `no_leak` gate live.
- Open follow-ups: server-side re-consent gate; guardian re-consent for v2; inactive-account deletion (Art. 118(2));
  flag-code removal one release after «Для всех»; Finik + #11 sales view; S4 live numbers on the landing later.
- Worktrees to clean (locked, harmless): `agent-a644f9246c3597d16` (mobile-a, needs `git worktree remove -f -f`,
  owner permission), `agent-aa2cdb431a67a3e62` (old diag-d5b, has uncommitted merge leftovers: discard),
  `agent-a6ee7eb0006616d8f` (diag-d5b, merged), `agent-a659d828a9fe2f6f9` (phase-10-s6).

**Previous resume note (session 4, middle):** **>>> RESUME HERE (2026-12-08, session 4: D4, D5, E4, E5, legal) <<<**
- **Deployed** (`main` a667fc3, Neon head `0043_separate_consent`, backup `backup-2026-12-08-before-consent-0043`
  br-orange-mountain-b2ppgge3, Neon 9/10): D4 (plan drives «Далее»/`free_next`, `space.plan` nudge, `path.modules[].plan`,
  reason line), D5 (onboarding `/start`, continuous runner `/start/run`, `/plan`, Путь marks/folds, Прогресс «Темы»,
  teacher plan summary; ru «вы» / ky «сиз»), E4 (hub exam cards `HomeOut.exams`, catalog folds linked lesson courses for
  flag-on viewers, bootstrap `student.exams`), E5 (Admin → Services «Включение функций»: stored mode per feature +
  allowlist by email, env `off` = kill switch, diagnostic «Для всех» 409 unless gate green or force;
  `docs/designs/e5-rollout.md`), legal (`docs/legal/REVIEW_2026-12.md`; privacy v3, terms v2 with paid access/refunds,
  separate `consent` v1, guardian v2; two sign-up checkboxes; one-time re-consent screen (client-side); 14+ withdrawal
  in settings → restricted + deletion request in 7 days; `DATA_REQUEST_DUE_DAYS` 7; operator details in
  `backend/app/lms/privacy/policies/operator.json`, empty → «[будет указано]»). Also: generic start/lobby 404 for
  diagnostic blocks; subject title guessing removed; coverage `*_draft` counts; gate check `no_leak`; plans answer day
  bucketed in Bishkek time. UX research: `docs/research/DIAGNOSTIC_UX_RESEARCH.md`.
- **Owner to do:** E5 switch-on (add own + test accounts, phone journey, then «Для всех»; diagnostic «Для всех» only
  with the gate green per language AND the studio unpublishing ru m00 l04/l05 lesson quizzes in the same step); fill
  `operator.json`; check Render does not set `DATA_REQUEST_DUE_DAYS`; Finik needs entity + contract + API keys; consider
  moving B2 backups to EU Central. Open legal follow-ups: server-side re-consent gate, guardian re-consent for v2,
  inactive-account deletion (Art. 118(2)).
- **Next:** content protection audit, then landing; Finik when the owner has the contract. Flag code removal one
  release after «Для всех» (e5-rollout.md).

**Previous resume note (session 3, done):** **>>> RESUME HERE (2026-12-08, session 3: diagnostic onboarding + course generality) <<<**
Owner brief 2026-12-07: (a) orchestrate ~/ort-content-studio (session `ort-content-studio-22` leads the studio; message it
with SendMessage; production writes it makes need the owner's OK typed in ITS window); (b) smart diagnostic onboarding →
automatic study plan; (c) ORT-specific vs general features systematized. Designs (approved, owner answers recorded):
`docs/designs/diagnostic.md` (v2), `docs/designs/course-generality.md`; decisions
`docs/rules/PRODUCT_DECISIONS.md` «Owner 2026-12-07: diagnostic onboarding and course generality» (+ «Diagnostic follow-up»,
«Topic list»). Legal drafts for the owner's lawyer: `docs/legal/` (README has 21 lawyer questions + live-text gaps).
- **Deployed** (production `main`): E2+E3 exam space (frame, Сегодня, Путь, Прогресс; flag `LMS_EXAM_SPACE` allowlist,
  EMPTY = off), G0 (no ORT subjects/sections leak into ordinary courses; leak guards `scripts/check_ort_constants.py`,
  `tests/test_no_ort_constants.py`), G1 (`app/lms/taxonomy/` ExamProfile + `profile_for()`), G2 (topics, migration
  0041), D1 (migration 0042: topic weight {ru,ky} + diag_items, topic roles primary|secondary, plan tables, gate card on
  Admin → Services, admin backfill `POST /admin/taxonomy/ort/backfill`). Neon backups `backup-2026-12-08-before-topics-0041`
  (br-aged-morning-b2t5k9oq), `backup-2026-12-07-before-diagnostic-0042` (br-winter-lake-b29bawo4); Neon 8/10.
- **On lms, deploying when CI is green:** D3 (`app/lms/plans/`: estimates, plan builder, `refresh` via
  `attempts.hooks.ATTEMPT_FINAL_HOOKS`, `GET/PUT /courses/{exam}/plan`, staff plan read, `scripts/rebuild_plans.py`) and
  D2 (`app/lms/diagnostic/`: bundle `kind: diagnostic` → 5 per-part blocks, `GET .../plan/diagnostic`, `POST .../start`
  (continuous next block), `.../skip`; excluded from every list/forecast; BUNDLE_FORMAT §9, studio guide §6.1). Flag
  `LMS_DIAGNOSTIC` (allowlist, empty). No migration in D2/D3.
- **Production data done by the studio (owner OK):** 24 ORT topics imported (ids in the studio's
  work/diagnostic/topic_ids_platform.json). **Waiting on the owner's OK in the studio window:** module + lesson topics with
  roles, then `GET /courses/{exam}/plan-coverage`. After that: admin topic backfill of 3,057 questions (dry run first;
  owner OK) and the diagnostic form A upload (ru + ky, 50 items each, files ready in ~/ort-content-studio/work/diagnostic/).
- **Next (new chat): D4** (Сегодня «Далее»/`free_next` walk the plan, skip `known`, `path.modules[].plan`, nudge; Part D
  row D4), **D5** (frontend: onboarding with exam date + weekly hours, CONTINUOUS block runner (owner: one «Начать
  диагностику», block after block, stop/resume between), «Твой план» result page, Путь marks/folds, Прогресс topics,
  teacher person page; e2e `diagnostic-onboarding.spec.ts` at 375/1440; UX check 375/1440/1920 ru), then **E4** (hub,
  catalog, duplicates) and **E5** (flags on for owner + test accounts via admin allowlists, owner journey on phone, then
  everyone after the gate card is green). Then Finik, content protection audit, landing (owner order).
- **Owner answered 2026-12-08:** module subjects = studio stores every subject (no platform guess writes); when the
  studio reports all modules have stored subjects, remove the title guessing (`modules/plan.py`) in a small slice. Ky
  form A v2 phrases answered (studio applies, replaces q44 with a book question). Owner OK'd the studio's topic tags.
- **Legal (owner 2026-12-08): the agent reviews `docs/legal/` itself** (no lawyer wait): review pass, then fix the live
  texts per README mismatches a–f (separate consent incl. cross-border, processors list, data list, 14+ withdrawal,
  paid access/refunds, backup period); do it after D4/D5 or in parallel as a separate slice.
- Studio timeline: ru lesson course 8.1 ≈ Dec 10 (then the platform agent checks 375/1440, then 8.2 open), ky ≈ Dec 13;
  ru mocks №1 free + №2 paid; render safety gates + TTS budget agreed; new video palette applied.
- Known: PG test `test_platform_overview::test_database_line_remeasures_when_older_than_an_hour` fails on local PG only
  (CI green); CI flake student-home P2. Worktree cleanup: remove a subagent worktree after merge.

**Previous resume note (2026-12-07, session 2, done):** **>>> RESUME HERE (2026-12-07, session 2: owner jobs 1 + 2) <<<** Owner brief 2026-12-07 (in the chat): job 1 mobile,
job 2 exam space step 2 with answers to `exam-space.md` Part D (recorded in its **Part E**).
- **Job 1 mobile: DONE and DEPLOYED** (`main` def11d6, Worker `SW_VERSION` def11d6; frontend only). Doc
  `docs/rules/MOBILE_REVIEW_2026-12.md` (audit, rules §3, fixes §4, speed), before/after composites
  `docs/screens/mobile-review-2026-12/<screen>_{360,390}.png`. Tokens `text-display/title/heading/body/ui/meta`,
  `p-card`, `px-page`, `gap-section` (tailwind.config.ts + globals.css; `cn()` knows them). Gates: full e2e 275 passed,
  13 + 8 ORT phone baselines re-approved, journey 13/13 at 360/390/1440. The owner's bug screenshot is dropped (owner 2026-12-07: lost, skip it).
  Studio tasks (finish + open both lesson courses via API, upload ≥ 2 mocks per language): `docs/rules/CONTENT_STUDIO_GUIDE.md` §8. Speed follow-up proposed (cached bootstrap; LCP 3–5 s on Slow 4G is
  data-bound), not built.
- **Job 2 step 2: E1 DEPLOYED** (`main` 33abdf1, Render /health 33abdf1, Neon head `0040_exam_space`, backup
  `backup-2026-12-07-before-exam-space-0040` br-rough-resonance-b27twu0i, Neon 6/10; fill inserted 0 rows because both
  linked lesson courses are private/draft). Backend only: implicit `source='exam'` enrolments (write hooks + fill +
  logged GET fallback `exam_membership_missing`), invisible on student screens while the flag is off for the student,
  `GET /courses/{exam}/space` (`next`, `free_next`, `mock`, `parts` {accuracy, lessons}, `forecast` ±15/±10),
  flag `LMS_EXAM_SPACE` default `allowlist` with an EMPTY list (= off for everyone) + `GET/PUT
  /admin/features/exam-space`. Fable review findings fixed (announcements, course page 404, seat limit, FOR SHARE).
- **Next: E2** (ExamFrame, sidebar «Мои экзамены», Сегодня + Путь pages, `GET /path`, redirects for `/lessons`,
  journey e2e) **mobile-first with the §3 rules**; then E3 (Прогресс, Q5 display proposed in Part E, forecast label
  «Оценка по пробным тестам BilimSpace … не прогноз официального результата ОРТ»), E4 (hub/catalog/duplicates), E5.
  Rollout (owner Q8): after E2+E3, put the owner's and test accounts' user ids in the allowlist (admin endpoint),
  owner checks, then `LMS_EXAM_SPACE=on`. Mocks: production has none: `docs/designs/ort-mock-upload.md` (≥ 2 per
  language, 1 free) tells the owner what to upload. Load test: scenario 4 «Сегодня» burst in
  `docs/designs/frankfurt-loadtest-plan.md` (space read measured 18 statements on SQLite, design said ≤ 12: measure on PG).
- Local review stack: prod-copy DB `sux` (local PG 55432, now at 0039: run `alembic upgrade head` before E2 checks),
  backend script + journey/audit/player/perf scripts in this session's scratchpad `mob/` (backend.sh allows ports
  3140, 3141, 3150–3153); worktree `agent-a644f9246c3597d16` (mobile-a, merged) is locked by a dead agent pid: remove
  with `git worktree remove -f -f`.

**Previous resume note (2026-12-07, session 1):** (was RESUME HERE) **Student step 1 DEPLOYED** (`main` = `lms` 1a89cd8 + docs; Neon head
`0039_lesson_plan`; backup `backup-2026-12-07-before-step1-0039` br-patient-sound-b2p5anfb; Neon 5/10 after the owner's
cleanup). Results: `docs/archive/2026-12-07_STUDENT_UX_REVIEW_2026-12.md` "Step 1 results"; decisions `PRODUCT_DECISIONS.md` "Agent
2026-12-07". **Next: wait for the owner's review of step 2 (`docs/designs/exam-space.md`, 10 questions in Part
D); build step 2 only after the OK.** Still open: tell the owner when the ru lesson videos are uploaded (step 1 is now
live) so they open «Подготовка к ОРТ (рус.)» / publish «ЖРТга даярдоо (кырг.)»; studio re-upload with the contract
(stages, subjects, lesson links) and the module 4 «Обзор модуля 02/03» numbering; 2026-12-11 Vercel delete clicks +
`ALLOWED_ORIGINS`; item-9 tokens on Render; #11 sales view with Finik; landing 3c; load test day.

**Previous resume note (2026-12-06 evening, now done):**

Owner brief (verbatim in the chat of 2026-12-06): Part 1 accepted; choices 3B now (3C with 4), 4C, 5C with A's player,
7B; item 9 yes in 3 steps. Build **step 1 now** (no extra design review; `mock_lesson*`/`mock_lessons*` approved), show
before/after at 1440 + 375 in ru, ky, en. Requirements: (1) inline checks never send keys/explanations before the
answer; server returns verdict+explanation; keep attempts; rate-limit retries; tests/mocks stay in the full player with
ORT rules; (2) subject + stage = real module data (migration, Neon backup first), stored stage names, title fallback only
for existing content; strategy lessons never «Математика»; (3) lesson = one unit (page+video+check) + studio upload
contract in `docs/rules/CONTENT_STUDIO_GUIDE.md`; (4) Pro «first module free» kept; locked lessons look locked, one Pro button;
(5) **step 2 design first, shown to the owner before building**; «Прогноз» only after ≥1 full mock, labelled an
estimate, a range; explain the calculation. Data: delete «1st quarter/watch» + «l02_pace» (DONE); keep «Подготовка к
ОРТ (рус.)» private and «ЖРТга даярдоо (кырг.)» draft until their videos are uploaded AND step 1 is live — **tell the
owner when both hold** (ru videos: studio rendered 112, none uploaded yet). End of the job: per-role link check, journey
check (sign-up → first lesson → check → third lesson → mock) at 375 and 1440, full tests, deploy, then say
"done, safe to /clear".

State at stop:
- **Production unchanged since Part 1** (`main` 6d53a93). Data cleanup done on production 2026-12-06 with backup
  `backup-2026-12-06-before-cleanup-and-step1` (br-small-hall-b2x47oao; this backup also covers migration 0039 if
  deployed soon; Neon 9/10 branches; review copy `review-2026-12-06-student-ux` br-patient-bread-b22yvabc can go with
  the owner's OK).
- **`lms` (pushed) holds step 1**: designs `docs/designs/student-lessons.md`, `docs/designs/exam-space.md`
  (step 2, NOT yet shown to the owner: show it with the step 1 result; 10 owner questions in its Part D);
  slices S1 (migration `0039_lesson_plan`: `course_stages`, `course_modules.subject/stage_id`,
  `module_items.lesson_item_id`; staff API; read model), S2 (inline checks `attempts/inline.py` + security fixes 64e3f23:
  shared daily start limit in engine, shared 30/min answer limit, inline plan checks, keys only when
  show_correct_answers+after_submit, item_locked race, gate order), S3 (plan view), S4 (lesson page, VideoControls,
  InlineCheck), S5 (staff UI), plus 06914cc (verdict-only UI), 08f1df5 (display titles in gate/exam-prep), e270aec
  (clock-proof announcements test). Backend gates on 08f1df5 PASS: SQLite 5191, PG 5296, alembic check, migrations 19.
- **Open fix branch `sux-fix1` (WIP f369ea5, pushed, worktree `.claude/worktrees/agent-a1d3f6311ceed9897`)**, written
  but NOT tested as a whole. It addresses the journey/e2e findings: (1) **lesson checks follow their module's tier**
  (all 222 lesson checks on production are `access_tier='paid'`, so non-Pro students cannot take free-module checks even
  today), locked check shown up front; (2) one Pro label «Открыть всё с Pro»; (3) 375 plan: module title broke mid-word,
  «0 из 7» vs 8 rows; (4) 375 locked-lesson pager squeezed; (5) inline check card wider than the text column at 1440;
  (6) in-text callout «Проверь себя» renamed «Подумай сам»/«Өзүң ойлонуп көр»/«Think first» (name clash with the inline
  check); e2e fixes for `lesson-inline-check.spec.ts:71` (quiz must set show_correct_answers + after_submit),
  `modules.spec.ts:145` (back link «← Уроки» instead of «Программа»), `pro-courses.spec.ts:34` (Pro bar region name).
  **Next:** review its diff, run its gates (affected backend tests, full SQLite + PG, tsc, parity, e2e: lesson-plan,
  lesson-inline-check, lessons, lesson-course, teacher-to-student, pro-courses, access, modules), merge into lms, rerun the
  FULL e2e suite (last full run on 08f1df5: 257 passed, 3 failed = the three above), redo the journey at 375/1440
  (scripts in scratchpad `sux/journey/`; the old run found everything else passing incl. mock save-and-exit/resume and
  timers), refresh `docs/archive/2026-12-07_STUDENT_UX_REVIEW_2026-12_screens/step1/` after-shots if the fixes changed those screens (72
  before/after files exist, uncommitted), then CI green → `git push origin <lms sha>:main` → `/health` + Worker
  `SW_VERSION` → write "Step 1 results" in `docs/archive/2026-12-07_STUDENT_UX_REVIEW_2026-12.md` → report to the owner with the step 2
  design for review.
- Content findings to pass to the owner/studio: module 4's review quizzes are numbered «Обзор модуля 02/03» (off by
  one); production lesson course has no stored subjects/stages/links until the studio re-uploads with the contract
  (until then students see the fallback: no stages, subject from title, checks as own rows). The studio can link
  existing items with `PATCH .../items/{i} {lesson_item_id}` without re-uploading videos.
- Opening a lesson marks it done even if its check is not done (design decision 4, deliberate).
- Local review stack (all stopped): prod copy DB `sux` on local PG 55432 (migrated to 0039, local-only admin
  sux.admin@example.com and student sux.student@example.com / SuxLocal-2026!, prep course opened locally, local mock exam
  «Пробный ОРТ (локально)», stages/subjects/links applied to modules 1–9 via the staff API by `sux/contract.py`); backend
  script `sux/backend.sh` (port 8140, fixed throwaway key, CORS 3140+3141), new frontend build `/tmp/sux_fe` (3140),
  old (prod) build `/tmp/sux_old/frontend` (3141). Build with `npm run build` (prebuild splits dictionaries; `npx next
  build` shows raw keys). Scratchpad = `/private/tmp/claude-501/-Users-baktynurazhybaev-ort-platform/ac4284c6-.../scratchpad/`.

**Student UX review (owner 2026-12-06): Part 1 DEPLOYED, Part 2 WAITS for the owner.** Doc
`docs/archive/2026-12-07_STUDENT_UX_REVIEW_2026-12.md` (items 1–9, options + recommendations: 3B→3C, 4C, 5C, 7B, direction 9 «один
экзамен — одно пространство»; mockups in `docs/archive/2026-12-07_STUDENT_UX_REVIEW_2026-12_screens/`). Part 1 (decisions SUX-1..5):
stable sidebar order, joinable lesson courses only + join message, no «0 тестов», no breadcrumb position, full outline
titles, required video name, «Сохранить и выйти» in the player, Kyrgyz month names. Studio rules:
`docs/rules/CONTENT_STUDIO_GUIDE.md` (owner passes it to ~/ort-content-studio). Data questions for the owner (doc "Data
findings"): delete «1st quarter / watch» in ОРТ (на русском), open «Подготовка к ОРТ (рус.)» (private), publish the
Kyrgyz lesson course, rename `l02_pace`. Neon review branch `review-2026-12-06-student-ux` (br-patient-bread-b22yvabc,
8/10 branches) is a read copy for the review; delete only with the owner's OK. **Next: build what the owner picks,
design for step (1) first.**

**Latest (2026-12-05, end of session): `main` = `lms` = e0edb66** (Render `/health` and the Worker's `SW_VERSION`
both e0edb66). Vercel removal done: disconnected, frozen build 308-redirects to bilimspace.org, removed from code, CI,
docs and Admin → Services; privacy policy v2 live (host Cloudflare, no re-consent). **Next: the owner's admin fixes
message** (builds on `docs/archive/2026-12-06_ADMIN_REVIEW_2026-12.md`). **2026-12-11:** give the owner the Vercel deletion clicks
and the new `ALLOWED_ORIGINS` (`runbooks/CUSTOM_DOMAIN.md` Phase 3). Open: `usage-alerts.yml` fails with 404 until the
owner sets the item-9 tokens on Render (issue #27); a Postgres flake `test_capacity_fallbacks_below_1000_rows` seen once.

**Admin fix round session 2 DEPLOYED 2026-12-06** (`main` 0c90f90, Neon head `0038_platform_announcements`, backup
branch `backup-2026-12-06-before-announcements-0038` br-shy-surf-b2j4a4u7, Neon 7/10): #8 attention rows, #9 user
«Курсы» card, #10 audit filters + «История», #12 30-day chart, #13 course org/filters/«Открыть курс», #14 platform
announcements (Admin → Объявления; emails 200/day from `usage-alerts.yml`). Results and checks: review doc "Session 2
results"; decisions `PRODUCT_DECISIONS.md` "Agent 2026-12-06". **Next: wait for the owner** (#11 sales view belongs to the
Finik work; then landing 3c, load test day). Lesson: never `git add -A` in a worktree with symlinked `backend/venv` /
`frontend/node_modules` (a tracked symlink replaced the main checkout's venv once; `.gitignore` now covers symlinks).

**Admin fix round (owner 2026-12-05, accepts `docs/archive/2026-12-06_ADMIN_REVIEW_2026-12.md`; two sessions).**
Session 1 (2026-12-05): rows #1–#7 and #15–#26 (all broken + small) **DEPLOYED** (`main` 49de81c; Render `/health` and Worker `SW_VERSION` both 49de81c; before/after in the review doc "Session 1 results"). **Session 2 starts only on the owner's command.** Neon: 5 old branches deleted (owner: "delete not
required branches"; kept the 4 newest backups), backup `backup-2026-12-05-before-org-rename`
(br-billowing-firefly-b2oow9af), platform organization renamed «Platform» → «BilimSpace» in production.
**Session 2 (next): #8, #9, #10, #12, #13, #14**, then the usual rules (full tests, `role-links.spec.ts`, Neon backup
before data changes, deploy, before/after report):
- #8 «Требует внимания»: rows for usage cards in yellow/red (item 9 levels), a failed or missing backup (> 8 days),
  and data requests near or past their deadline; each links to Services or Data requests.
- #9 user page: «Курсы» card (course, since, status, link) with add and remove.
- #10 audit filters: person by name/email, action from a list (labels from #1), date range; «История» link on the
  user page filtered to that person.
- #12 overview: one 30-day chart (sign-ups, active students, submitted tests) from existing tables.
- #13 course page «Открыть курс» + organization row; course list: organization column, status and catalog filters.
- #14 platform announcements: banner on the student home + optional email through `email_queue`; respect Brevo's
  300/day (queue the rest over the following days, show progress «отправлено N из M»); en/ky/ru.
- #11 (sales view) is NOT in session 2: it moves to the Finik payments work and must count real Finik payments first,
  then gift codes and manual grants. Manual Pro and gift codes stay (support, refunds, school invoices, promotions).

State at hand-off: **BilimSpace is live on https://bilimspace.org** (Cloudflare Worker `ort-web`, API
`https://api.bilimspace.org`). **Owner 2026-12-05: Cloudflare Workers is the only
frontend**: Workers Builds deploys `main`; Vercel disconnected from GitHub, its last build redirects to bilimspace.org,
project deleted 2026-12-11 if the site runs cleanly until then (give the owner the clicks and the new
`ALLOWED_ORIGINS` = `https://bilimspace.org,https://www.bilimspace.org` that day). Rollback = earlier Worker version
(`runbooks/CUSTOM_DOMAIN.md` "Rollback").
Done today: backup + drill, Sentry, `main` ruleset, email `no-reply@`/`support@bilimspace.org`, zone settings, the
switch, the name BilimSpace, Google client steps (`runbooks/GOOGLE_SIGN_IN.md`, owner creates it). Tracker:
`docs/designs/platform-decisions-2026-12.md`. Frontend deploys: Workers Builds (`runbooks/CLOUDFLARE_WORKERS.md` §8);
the owner's Cloudflare token `~/.config/ort/cf-token` (manual deploy/rollback by CLI only) expires 2026-12-18.

**Item 9 DONE and DEPLOYED 2026-12-05** (`main` 14acffa, Neon head `0037_infra_alerts`, backup branch
`backup-2026-12-05-before-infra-alerts-0037`; Neon branches now **10/10**: the next migration needs the owner's OK to
delete an old backup). Design + token list: `docs/archive/2026-12-05_USAGE_MONITORING_DESIGN.md` (§9 tokens, §8 defaults Q1–Q8 in
`PRODUCT_DECISIONS.md`); alerts runbook `docs/runbooks/USAGE_ALERTS.md`; workflow `usage-alerts.yml` every 2 h.
Waiting on the owner: create the §9 tokens on Render. Then the agent checks each card turns `ok` and confirms the
unverified points (Workers `sum.cpuTimeUs` else `workers.CPU_SOURCE = "p50"`; Cloudflare token covers Workers; Render
bandwidth unit; Sentry `de.sentry.io`), runs `usage-alerts.yml` once with dry_run=1, then for real.
Original brief: **Item 9: usage and cost monitoring in Admin → Services** (owner's words: "I never want to pass a free or included
limit by surprise"). Builds on the existing panel: `backend/app/lms/infra/` (`cards.py` levels, `providers/`,
`costs.py`, `capacity.py`, snapshots in `InfraSnapshot`), design `docs/archive/2026-11-09_INFRA_PANEL_DESIGN.md`.
- Every service against its plan limit with % used and the reset date: Cloudflare Workers (requests of 10 M, CPU ms
  of 30 M per month, Workers Paid), Render, Neon (storage, compute hours, data transfer), R2 (storage, class A/B
  operations), Backblaze B2 (storage), Brevo (emails today of 300/day), Sentry (events of the plan quota). (The Vercel card
  was removed 2026-12-05.)
- Colours: green < 70 %, yellow 70–90 %, red > 90 % (the database card keeps its own 50/70/85 rule unless the owner
  says otherwise: ask). Email alert to platform admins at 70 % and 90 %, at most one per metric and level per day
  (scheduled through the existing maintenance workflow/internal endpoint; uses `email_queue`).
- "Last backup: date, size, OK/failed" from the `backup.yml` runs (public repo: GitHub API without a token, or a
  fine-grained read-only token for rate limits); alert when no successful backup for 8 days.
- Read-only API tokens only. First deliver to the owner **the exact list**: per service the token, the minimum
  read-only permissions and the Render env var names (existing names: `NEON_API_KEY`, `RENDER_API_KEY`,
  `RENDER_SERVICE_ID`, `CLOUDFLARE_API_TOKEN` (Account Analytics Read; also covers
  Workers analytics via GraphQL), `CLOUDFLARE_ACCOUNT_ID`; new ones to define for B2, Brevo (a separate read-only key
  is not available in Brevo: check), Sentry (org token with `org:read`), GitHub). The owner creates them and sets them
  on Render; never ask to paste them in chat. A service without a usage API: show the limit and a link to its dashboard
  and say so.
- en/ky/ru like the rest of the admin; tests; UX check at 375/1440/1920 (ru).

**Item 10: admin pages review** (after item 9): walk through every admin page as platform admin and give the owner a
short ranked list of what is missing, confusing or broken, one line of fix each. **Build nothing** until the owner
chooses.

After that: landing page step 3c (unblocked by the name), Frankfurt load test when the owner names the day (option a,
extra free Neon projects; `docs/designs/frankfurt-loadtest-plan.md`).

## 1. Mission (one paragraph)

**Direction changed 2026-11-06 (owner): an exam-prep platform for individual students in Kyrgyzstan.** ORT first, then olympiads and НЦТ tests (Национальный центр тестирования), on one exam-prep course layout. One platform ORT course per language. Some exams free; a payment (activation codes first) unlocks all exams. Tutors and schools come later, once there are enough students. The plan and its slices S1–S6 are in **`docs/state/ROADMAP.md`**; it replaces `2026-11-12_IMPLEMENTATION_PLAN.md` for what comes next. The LMS built in Phases 0–11 (organizations, teacher courses, exam templates, gradebook, parents) stays as the foundation. ORT itself must not change (locked `ort` course template): player, imports, scoring, result page. Strategy research lives outside the public repo in `docs/strategy/` (git-excluded, local only). The owner is a cost-sensitive founder; budget ~$30/month; target ~6,000 concurrent students.

## 2. First 15 minutes checklist

1. Memory loads automatically; read `task-progress.md` first.
2. `git status`, `git branch --show-current`, `git log --oneline -5` (expected: branch `lms`, head = the "Phase 7b" merge or later docs).
3. Read in this order (only what you need): `AGENTS.md` → this file → `docs/rules/PRODUCT_DECISIONS.md` (owner rounds + implementation decisions I/J/K and the **open owner questions**) → `docs/archive/2026-11-12_IMPLEMENTATION_PLAN.md` (the next phase's section only) → `docs/rules/UX_GUIDELINES.md` → the latest `docs/archive/2026-10-26_PHASE_7B.md` / `2026-10-26_PHASE_7A.md`.
4. Baseline tests (scratch DB only, `AGENTS.md` §5): SQLite ~3046 passed / 31 skipped; PG ~3104 passed.

## 3. Current state (2026-10-26)

**Update 2026-11-13: step 3b S1–S3 deployed.** The student catalog shows platform courses and teacher courses the platform admin approved (`courses.listing`: off, pending, listed, declined, blocked); a course page can be open by link without being listed. Admin → Каталог reviews requests (approve, decline with a comment, remove, return); Admin → Преподаватели lists teachers and their requests. Design: `docs/archive/2026-11-13_CATALOG_AND_TEACHERS_DESIGN.md`; slice S4 is text and polish.

| Phase | State | Docs |
|---|---|---|
| 0–5 | Done, deployed (ORT cutover 2026-10-23) | `docs/phases/PHASE_0..5.md` |
| 6a organizations, course templates (ORT locked), invitations | Deployed 2026-10-25 (`main` 77923cf, migration 0008) | `2026-10-25_PHASE_6A.md` |
| 6b design system, AppHeader with areas, student home, ORT player part 1, ORT browser suite | Deployed 2026-10-25 (`main` 89050a4) + landing fix 4771318 | `2026-10-26_PHASE_6B.md` |
| 7a assignments, hand-ins, manual grading, general gradebook, accommodations, access codes | Deployed 2026-10-26 (`main` 95b040f, migration 0009) | `2026-10-26_PHASE_7A.md`, `2026-10-26_PHASE_7A_DESIGN.md` |
| 7b exam templates I (templates + versions, create from template, save as template, general import format, block catalog) | **Deployed 2026-10-26** (`main` 77c5b32, migration 0010) — verify `/health` + Neon if the previous session could not | `2026-10-26_PHASE_7B.md`, `2026-10-26_PHASE_7B_DESIGN.md`, `2026-10-25_EXAM_TEMPLATES_DESIGN.md` |
| Owner checkpoint after 7b | Closed 2026-10-28 (owner approved 7c and continuing to 8a) | `PRODUCT_DECISIONS.md` 7c-9 |
| 7c quiz editor (owner, 2026-10-28) | **Deployed 2026-10-28** (`main` 0177705, migration 0011) | `2026-10-28_PHASE_7C.md`, `2026-10-28_PHASE_7C_DESIGN.md`, `2026-10-28_PHASE_7C_PROPOSAL.md` |
| 8a modules, pages, files, announcements, gating | **Deployed 2026-10-28** (`main` 027d408, migration 0012) | `2026-10-28_PHASE_8A.md`, `2026-10-28_PHASE_8A_DESIGN.md` |
| 8b exam templates II | **Deployed 2026-10-28** (`main` b716d78, migration 0013) | `2026-10-28_PHASE_8B.md`, `2026-10-28_PHASE_8B_DESIGN.md` |
| Owner checkpoint after 8b | Closed 2026-10-31: owner asked for a navigation redesign first (8c) | `2026-10-28_CHECKPOINT_8B.md`, `2026-10-31_PHASE_8C_NAVIGATION_PROPOSAL.md` |
| 8c teacher navigation | **Deployed 2026-10-31** (`main` ff508a8, no migration) | `2026-10-31_PHASE_8C.md`, `2026-10-31_PHASE_8C_DESIGN.md` |
| 9 organizations completion, enrollment forms, invitations | **Deployed 2026-11-01** (`main` 636d14a, migration 0014) | `2026-10-31_PHASE_9.md`, `2026-10-31_PHASE_9_DESIGN.md` |
| UX rework (UR-1…8) | **Deployed 2026-11-01** (`main` ace2476, migration 0015) | `2026-11-01_UX_REWORK.md`, `2026-11-03_UX_REWORK_DESIGN.md` |
| 10 practice, notebook, progress, statistics, analytics, new question types | **Deployed 2026-11-01** (migration 0016); **waiting for the owner's review** | `2026-11-01_PHASE_10.md`, `2026-11-01_PHASE_10_DESIGN.md` |
| Bluebook player (BB-1) | **Deployed 2026-11-02** (`main` 10c0855, frontend only) | `2026-11-02_BLUEBOOK_PLAYER.md` |
| 11 parents, privacy, hardening, performance, operations | **Deployed 2026-11-02** (migrations 0017, 0018). **Launch waits for the owner** | `2026-11-02_PHASE_11.md`, `LAUNCH_CHECKLIST.md` |
| UX rework part 2 (items 7–12) | **Deployed 2026-11-03** (`main` 06c7d4e, no migration) | `2026-11-03_UX_REWORK_2.md` |
| Accounts and teacher sign-up | **Deployed 2026-11-03** (`main` 061bf6a, migration 0019) | `2026-11-03_ACCOUNTS.md`, `2026-11-03_DISCUSSION_ACCOUNTS.md` |
| Admin control center review | Written 2026-11-03, revised 2026-11-06 for the new direction (A1–A11) | `2026-11-06_DISCUSSION_ADMIN_CENTER.md` |
| **Fix round 2026-11-12, step 3a: one student interface** | S1–S4 deployed 2026-11-13 (migration 0033 `course_exam_family`); S5 cleanup (removals only, no visual change) on `lms`. Students: `/home` is a hub (continue card, courses grouped by exam, to-do); every course is its own space (`CourseFrame`: Обзор · Уроки · Тесты · Аналитика · Сохранённые), no exam switcher, no global per-course links; the sidebar lists the student's courses; choose step `/courses/choose`, catalog by exam and subject | `designs/student-ia.md`, `archive/2026-11-13_FIX_ROUND_2026-11-12.md` |
| **Exam-prep roadmap** (owner 2026-11-06) | S2 deployed (`main` d13fde2, migration 0020), S1 deployed (`main` 3846718, migration 0021); S3 deployed (`main` 7dbe770, migration 0022); S4 deployed (`main` e48715d, migration 0023); S5 deployed (`main` 41a53ac, frontend only). **Stopped: S6 AI chat waits for the owner's D5** | `ROADMAP.md`, `archive/2026-11-06_EXAM_PREP.md`, `archive/2026-11-06_S3_ACCESS_DESIGN.md` |

Production since 2026-12-04: **https://bilimspace.org** (Cloudflare Worker `ort-web`; API https://api.bilimspace.org); since 2026-12-05 the only frontend (Vercel disconnected, redirects to bilimspace.org, deleted 2026-12-11). Before: Vercel https://ort-platform-nu.vercel.app + Render https://ort-platform-w77q.onrender.com (`/health` shows `commit`; Render deploys only when backend files change) + Neon project `noisy-sound-20763725` (production branch `br-cool-firefly-b227gbuy`, Alembic head `0018_phase11_indexes`) + Cloudflare R2. Production data is small: 6 users, 3 courses (2 ORT + the owner's draft), 299 question versions, ~4 attempts, 1 submission; one organization "Platform".

Neon backups (free plan: **max 10 branches, 1 manual snapshot**): before-ux-rework, before-phase10, before-phase11, before-accounts, before-exam-prep-s2, before-admin-mfa-s1, before-access-s3, before-person-s4 (**9/10 branches** incl. production; 6a, 7a, 7b, 7c, 8a, 8b, 9 deleted with the owner's OK, last on 2026-11-06). Before each `main` merge with a migration create `backup-<date>-before-<slice>`; when full, ask the owner which old backup to delete (deleting Neon data always needs the owner's OK).

## 3b. Waiting for the owner

- **Checkpoint review of 6a, 6b, 7a, 7b** (review lists were given in chat; screenshots in `docs/archive/2026-10-25_PHASE_6_screens/{6a,6b}/`, `2026-10-26_PHASE_7_screens/{7a,7b}/`).
- **Open questions with defaults in effect** (`PRODUCT_DECISIONS.md`): Q1 extra time on ORT exams (default: not applied; one switch `APPLY_EXTRA_TIME_TO_PRESET_EXAMS`), Q2 upload storage (5 MB/file, 500 MB/course), Q3 who sets accommodations (teachers), Q4 access codes on ORT (blocked), Q5 homework inside ORT courses (blocked), Q6 ORT gradebook total column (unchanged), 7b-Q1 save-as-template on ORT (refused), P8 Kyrgyz comparison answer labels sentence case (`2026-11-01_ORT_PLAYER_IDEAS.md`).
- Older: one click "Run R2 check" in `/admin/storage`; Kyrgyz ORT content; Render `EMAIL_FROM_NAME` may still be ORT-branded; R2 presigned downloads were only tested with the `db` driver (7a hand-ins now return `{url}` JSON, no CORS needed); before the first real exam: Render plan + custom domain for R2.

## 4. How the work is done (proven in 6a–7b)

1. **Architect first** (Fable, `isolation: "worktree"` or docs-only on its own branch): `docs/phases/PHASE_N_DESIGN.md` with exact names, migration, API, slices with strict file ownership, owner questions under "Alternatives to discuss". Owner questions that block nothing get a **safe default** (ORT unchanged), recorded in `PRODUCT_DECISIONS.md`, and are listed at the checkpoint.
2. **S1 alone** (migration + models + ids), with an **early push** of the models; ORT golden data captured *before* code changes when numbers could move.
3. **S2…S4 in parallel** (backend API, other backend, frontend against the design's shapes), each `isolation: "worktree"`, own branch `phase-N-sX-…` (no slash if a `phase-N` branch exists). Merge each into the phase branch as it lands; send other running slices short `SendMessage` notes about what changed in their area.
4. **Integration slice** (contracts frontend ⇔ backend, gaps, real-browser walkthrough incl. ORT, UX screenshots) ∥ **security review** (architect, read-only) → fix slices → the orchestrator checks the changed screens at 375 / 1440 / 1920 px in ru (UR-6) → UX fix slice.
5. **Gates**: full SQLite + PG suites, `alembic upgrade head && alembic check` on a fresh PG DB, migration tests, ORT tests + golden files + ORT importer byte diff + `frontend/e2e` (both specs twice, zero diffs; pixel comparison is local only), `tsc`, i18n parity, `next build`, CI green. **Rehearsal** of a migration on a production copy (local PG restore of a dump; `scratchpad/reh/run_reh.sh` pattern: `env -i`, cwd outside `backend/`, `ENVIRONMENT=production`).
6. **Deploy**: Neon backup branch → merge phase → `lms` → CI green on `lms` → `git push origin <lms sha>:main` (fast-forward only, owner ruleset 2026-12-03; never a local merge commit on `main`) → `/health` shows the commit → verify production data with read-only SQL → frontend changed: Workers Builds deploys it; check the `ort-web` deployment, `https://bilimspace.org/service-worker.js` shows the commit and `https://bilimspace.org/ru/login` (`runbooks/CLOUDFLARE_WORKERS.md` §8; bad deploy: `runbooks/CUSTOM_DOMAIN.md` "Rollback") → update `PHASE_N.md`, `AGENTS.md` §7, this file, memory.

**Lessons (avoid these mistakes)**
- Give every agent that creates branches `isolation: "worktree"`; an architect without it once switched the main checkout and later commits landed on its branch. Check `git branch --show-current` before every push.
- A network disconnect kills agents' background commands silently: check `ps` and nudge the agent ("rerun what you were waiting on").
- Remove a subagent's worktree as soon as its branch is merged into `main` (owner 2026-11-08): check `git status --porcelain` is empty apart from the `frontend/node_modules` symlink and `git merge-base --is-ancestor HEAD origin/main`, then `git worktree unlock` + `git worktree remove --force`; keep the branch. Skip and report any worktree that fails a check.
- Parallel agents need their own backend scratch dirs (`/tmp/agy_t_<slice>`), not the shared `/tmp/agy_t` from AGENTS.md §5: one agent's `rm -rf` wipes another's running suite (2026-11-09).
- Background wait loops must not use `pgrep -f <pattern>` with a pattern from their own command line (it matches itself and never ends); wait on a PID or an output file instead.
- When two slices edit the same page files, let the later slice merge the phase branch and resolve (it knows its changes).
- GitHub API unauthenticated limit is 60/hour: poll CI every 2 minutes at most.
- Render may be cold: retry `/health` with a 90 s timeout. Render redeploys only for backend changes.
- The Neon MCP refuses destructive tools without the owner's OK; ask once with a concrete recommendation.

## 5. What to do next

1. Follow **`docs/state/ROADMAP.md`**: S1 protect control → S2 exam-prep home and ORT page → S3 free and paid exams (`archive/2026-11-06_S3_ACCESS_DESIGN.md`) → S4 person page and payments control → S5 installable app → S6 AI chat (owner decision D5 first). Defaults D2–D4 apply until the owner changes them.
1b. **Owner feedback round 2026-11-07 (problems 1–7) deployed**: brief `docs/archive/2026-11-07_STUDENT_UI_FEEDBACK_2026-11-07.md`, plan + results `docs/archive/2026-11-07_STUDENT_UI_FIX_PLAN.md` §11, designs `2026-11-12_COURSE_LESSONS_DESIGN.md`, `subscription.md`. Model rule from the owner: Fable for design/reviews, Opus for data/access/shell/ORT/lessons/covers and anything that failed once, Sonnet only simple styling/i18n/deletions; a Sonnet slice that comes back wrong is redone on Opus.
1c. **Owner feedback round 2026-11-08 (items 0–5) deployed**: brief + results `docs/archive/2026-11-08_STAFF_FEEDBACK_2026-11-08.md`; designs `2026-11-12_ADMIN_ORGS_DESIGN.md` (platform admin controls every organization, `acting_as` audit), `2026-11-08_STAFF_UX_AUDIT.md` (staff primitives in `components/ui`, course menu Content/Students/Grades/Analytics/Settings + More, grouped admin menu, `/platform/overview`), `2026-11-13_TEACHER_TO_STUDENT_MAP.md` (lesson courses = separate platform courses linked by `courses.exam_course_id`, migration 0027; e2e `teacher-to-student.spec.ts`). E2E agents in parallel need their own `E2E_API_PORT`/`E2E_WEB_PORT`/`E2E_DIR` (admin-mfa-gate uses port+1).
1a. **Student area redesign (owner 2026-11-06/07)**: `docs/archive/2026-11-13_STUDENT_UI_DESIGN.md` (plan, §1.1 palette, §5.1 coherence), `docs/archive/2026-11-07_STUDENT_UI_REVIEW.md` (review; LATER items open). Student frame = `components/lms/student/StudentShell.tsx` (theme class `.student-theme` overrides the CSS-variable `brand`/`navy`); ORT lobby/attempt routes keep the old frame. The owner's reference screenshots are local only (`docs/oneprep_design/`, git-excluded).
2. Content is the owner's: ORT (Russian) has one published test on production, ORT (Kyrgyz) none.
3. Launch still waits on `docs/state/LAUNCH_CHECKLIST.md` (lawyer, keys, paid plan, 6,000-student test).
4. Local Postgres in `/tmp/agy_pg` can vanish (macOS cleanup): re-run initdb. A suite that fails on everything: check that first.
5. Older open items: flaky PG test `test_ip_failure_limit_counts_failures_only`; sweep retired test students' hand-in files; QA accounts disabled (remove after the owner's final check).

## 6. Models and token usage (Claude Max subscription)

Subscription usage is a shared allowance that resets in rolling windows, and bigger models consume it faster. Check the remaining allowance with `/usage` (or `/status`) at the start of a session and before any big task; do not assume limits. Principles:

Owner decision B (2026-10-22, revised twice the same day; latest: no Haiku, per-task model choice):

| Who | Model | Does |
|---|---|---|
| Main session (orchestrator) | **Fable** (if Fable is not available in `/model`: **Opus**, same rules) | Orchestrator only: plans each phase, splits it into slices, writes precise briefs, reviews every diff, runs the full gates, commits/pushes/merges/deploys. Keeps its own reading and typing minimal (most expensive model). |
| `architect` subagent (`.claude/agents/architect.md`) | **Fable** (default) | Hard design and review: authz, attempt engine, grading, gating, concurrency, security reviews, phase design drafts. |
| `implementer` subagent (`.claude/agents/implementer.md`) | **Opus** (default; **Sonnet** via `model: sonnet` for simple, well-specified work) | Implementation of one designed slice from a precise brief: goal, exact files, schema/API shape, tests that must pass. Also mechanical edits (renames, i18n keys). Independent slices may run in parallel. |

Per-task model via the Agent tool's `model` parameter: **sonnet** for simple, well-specified work (straightforward CRUD, tests from a clear spec, UI following an existing pattern, i18n keys, renames); **opus** (default for real code: services, endpoints, migrations, attempt engine, grading, gating, concurrency); **fable** only for the hardest problems (architect design/review of authz, attempt engine, grading and concurrency; the final security review of each phase; any task where opus failed or got stuck once). Escalate on failure sonnet → opus → fable; never retry a failed task on the same model. No Haiku.

No subagents for single-file lookups. A *new* session only has files, so keep `task-progress.md` and `docs/phases/PHASE_N.md` current.

**Token-saving rules (follow them)**
1. Work in short sessions, one phase slice per session. `/clear` between unrelated tasks; `/compact` when a task runs long. Do not carry a finished phase's context into the next.
2. Never re-explore. Use this file, `codebase-map.md` (memory) and the docs. Read only the file ranges you need (`Read` with offset/limit, `grep -n`), never whole large files (the exam player is 1,778 lines; the old mock-test service is 1,293).
3. Do not open `docs/research/*` or `2026-10-22_PROJECT_UNDERSTANDING.md` in full; they total ~25k tokens. Use the section pointers above.
4. Hard design/review goes to the `architect` (Fable); implementation to the `implementer` (Opus by default, Sonnet for simple well-specified work) with a precise brief (goal, exact files, schema/API shape, tests that must pass), independent slices in parallel; mechanical edits also to the `implementer` on Sonnet. Escalate on failure sonnet → opus → fable. The orchestrator reviews every diff. Never use a subagent for a single-file lookup.
5. Batch independent tool calls in one turn; avoid read-after-edit verification (the tools report errors).
6. Run only the tests you need while developing (`pytest path::test -q`), the full suite once before commit. Keep command output short (`| tail -20`, `-q`).
7. Keep `AGENTS.md`/`CLAUDE.md` short: it is sent every turn. Move detail into docs that are read on demand.
8. The orchestrator writes one short plan per phase (design drafts from `architect`), then delegates. It never does bulk typing itself.
9. Write findings to files, not into chat; the chat is what gets re-sent each turn.
10. Do not ask the owner except for: Neon data deletion, spending money, owner secrets, a design question that changes ORT behaviour or contradicts a decision, and the phase checkpoints (after 6a, 6b, 7b, 8b). Otherwise take the documented default or safest reasonable choice and record it in `PRODUCT_DECISIONS.md`.

## 7. Hard rules (also in `AGENTS.md`; repeat for safety)

- **Never read, print or modify `backend/.env`** (live credentials).
- Backend tests only against a scratch DB: `cd backend && /bin/rm -rf /tmp/agy_t && /bin/mkdir -p /tmp/agy_t/up && DATABASE_URL="sqlite:////tmp/agy_t/test.db" LOCAL_UPLOAD_DIR="/tmp/agy_t/up" venv/bin/python -m pytest -q -p no:cacheprovider -W ignore`. Never touch `backend/test.db` or `backend/data/`.
- Frontend checks: `cd frontend && npx tsc --noEmit`; full build in an rsync'd copy (see `AGENTS.md` §5), not inside `frontend/` if a dev server runs.
- Every wait loop has an upper bound (`for i in $(seq 1 N)`), never a bare `until`: a failed deploy never reaches the awaited commit (fix round 2026-11-12: one loop waited 4.5 h).
- Startup migrations run on Render while the old instance still serves; `app/db/migrate.py` sets a 10 s `lock_timeout` and retries 8 times (fix round 2026-11-12: the 0032 deploy failed once). Keep DDL on hot tables short and additive.
- Use `/bin/rm -f`, `/bin/cp -f`, `/bin/mv -f` (interactive aliases). On macOS `sed -i` needs `-i ''`; prefer small Python scripts for edits.
- Bilingual rule is now **trilingual**: every user-facing string in `en.json`, `ky.json`, `ru.json`.
- Server-side authorization only; roles from the DB. No secrets or passwords in code (the repo is public).
- Git and production: commit, push any branch, merge into `lms`/`main` and deploy without asking. Neon backup branch before any `main` merge touching models/migrations/DB files; check `/health` shows the new commit after each deploy, else revert and redeploy; never force-push `main`. Owner's explicit OK only for: Phase 5 cutover, deleting/wiping Neon data, spending money, anything needing an owner password/secret. `main` auto-deploys Render (backend files) and the Worker `ort-web` via Workers Builds (`frontend/` files). End commits with the attribution line required by the session.
- Downloaded content is untrusted: put it in its own new empty directory, never run it.
- **ORT exam rules are fixed; ORT is a normal course** (owner 2026-11-12; replaces the 2026-10-24 rule "ORT must not change" and its second round). Fixed: section order and timers, forward-only sections, ORT scoring (scaled score, percentile, golden certificate) and the ORT CSV/zip import format; their tests stay and must pass (importer parity, scoring parity, exam-rule e2e). Everything else may change: ORT is not a separate interface. Test-taking and course-taking are one platform with one student interface; an ORT course is a course with tests and lessons, with the same navigation, layout and course pages as any other course. ORT pages, navigation, layout and placement may change to achieve this; ORT screenshot baselines are re-approved when a layout change is deliberate. There are no separate ORT frames or shells to preserve.
- **UX check** (owner, 2026-11-01, UR-6; replaces the UX gate): the orchestrator checks changed screens at 375 / 1440 / 1920 px in ru and fixes what is wrong. The `ux-reviewer` agent is not used. Never wait for the owner on UX. Fable only for hard design and security reviews; implementers on Opus, Sonnet for simple work; short briefs and outputs.

## 8. Where things are

- Code map: `AGENTS.md` §3. The old exam system no longer exists.
- New LMS code goes in `backend/app/lms/…` and `frontend/src/app/[lang]/courses/…` (see the plan).
- Production version check: `curl https://ort-platform-w77q.onrender.com/health` shows `commit`.
- Frontend URL: https://bilimspace.org (API https://api.bilimspace.org). Deleting Neon branches needs the owner's OK (see §3).
- Useful but stale: `.handoff/` (git-excluded).

## 9. If something is unclear

Prefer the latest owner statement over any document; prefer code over documents; prefer `LMS_ARCHITECTURE.md` over older design notes. Record any new owner decision in `docs/rules/PRODUCT_DECISIONS.md` the moment it is made.

## Archived 2026-12-17 from HANDOFF_NEXT_AGENT.md (session 7 and before)

### RESUME HERE (session 7, 2026-12-13/14)

- **Production = `main` e55e7b1** (deployed 2026-12-14; Render `/health` + Worker `SW_VERSION` e55e7b1; no migration,
  Neon head still `0045`). Contains, in order: $0 speed fixes (8637168; `docs/research/PERF_FINDINGS_2026-12-13.md`,
  owner declined paid plans), the teacher outline (a7a287b: one row per lesson, lesson editor, no sub-tab layer, ORT
  «Тесты» list) and the **whole student redesign** (`docs/designs/student-khan-layout.md`, approved; §9 has each
  slice's results; mockup https://claude.ai/artifact/EryMihQpPV6sN1DsKpoLaU v7, copy
  `docs/screens/student-redesign-2026-12/`):
  1. tabs Сегодня · Уроки (`/lessons`, `/path` redirects) · Тесты · Повторение (`/review`) · Прогресс;
  2. brand: logo B1 «Чистый» (`frontend/public/icons/icon.svg`, `components/ui/Logo.tsx`), «Ледник» palette,
     `SubjectBadge` (Macaw / Humpback / Beetle / Bee / Fox) + Khan-style `ContentTypeIcon`;
  3. `StudentTopBar` (Обзор, search, language, Pro, account menu) replaces the sidebar; phone course tabs at the bottom;
  4. course grid on Уроки (`components/lms/exam/grid/`; backend `started`, `review`, `best_percent`, `path.next`) and
     the course menu on lessons;
  5. new home (one «Мои курсы», continue strip, footer without a teacher link).
  Production count 2026-12-14 (ru ORT): 28 modules all with a subject, 193 lessons, 193 attached checks, 27 module
  reviews all last in their module.
- **Not done:** production journey with a test student (UI_CONTRACT §7.3) — no QA account; owner asked to click
  through. Open owner questions: in-app name/password change (does not exist), lessons Noto Sans → Inter, Q2/Q5/Q7 of
  the design doc. Known CI flake: `teacher-to-student.spec` «Сохранить» disabled (passed on rerun).
- CI on Linux Chromium has a 15 px scrollbar: phone rows must fit 360 px of content at 375 px.

### Where we were (before session 7)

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
- **Do NOT merge `landing-3c`** (owner): rebuilt in session C (branch kept locally and on GitHub).
- **Feature flags:** exam space «Для всех» since 2026-12-09; diagnostic allow-list only (Admin → Services «Включение
  функций», `docs/designs/e5-rollout.md`).




## Moved from the handoff 2026-12-19
### (session 8, 2026-12-17: ORT subject tests)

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

