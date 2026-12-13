# ORT screenshot baselines

The approved "after" images of the ORT screens (PHASE_6_DESIGN section 6, decision A3). The browser suite in
`frontend/e2e/` walks the real ORT exam and compares every screen with the PNG here, **after** its DOM
assertions (section order and count, timer, palette count and states, comparison columns A/B and answers A-D,
numbered passage lines, result card with the scaled score and five section rows).

## Files

`<screen>-<viewport>-<lang>.png`, viewport `phone` = 375x812, `desktop` = 1440x900, device scale factor 1.

| Screen | What is shown | Viewports / languages |
|---|---|---|
| `lobby` | assessment lobby, full page (rules, five sections with counts) | phone + desktop, ru + ky |
| `comparison` | math_1 question 1: Column A / Column B card, answer A chosen | same |
| `flagged-palette` | question 2 shown; palette: #1 answered + flagged, #2 current, #3 empty (phone: the palette sheet opened from the header button, S7b) | same |
| `section-end` | "finish section" dialog (no-return warning, counts) | same |
| `passage` | reading question 1 with the line-numbered passage | same |
| `submit` | "finish test" dialog in grammar (last section) | same |
| `result` | the result card only (raw score, scaled grade, section table) | same |
| `review` | the answer review, scrolled to its title | same |
| `teacher-bank` | ORT bank `tsoomo19` question list | phone + desktop, ru |
| `teacher-question-comparison` | comparison question editor, full page | same |
| `teacher-passage` | passage editor (viewport: the textarea grows to ~10,000 px) | same |
| `teacher-import` | CSV / zip import page, full page | same |
| `teacher-builder` | `ort_main` builder (publish panel, settings, five sections) | same |
| `teacher-publish` | publish panel after "Validate" (element only) | same |
| `teacher-attempts` | staff attempts list with the one seeded submitted attempt | same |

46 images, about 3.4 MB.

**Platforms and where the pixel comparison runs** (orchestrator decision, Phase 6b S10). Fonts are system fonts,
so images are per rendering platform: the files in this folder are the reviewed macOS set (system Google Chrome,
`channel: "chrome"`).

- **CI (every push, job `ort-e2e`, `ubuntu-latest`, Playwright chromium)** runs both specs with every DOM
  assertion (section order and counts, timer, palette states, comparison columns, passage line numbers, result
  card, review) and the no-horizontal-scroll check. It does **not** compare pixels: Linux renders the fonts
  differently from the macOS baselines. With `ORT_BASELINE_RECORD_MISSING=1` and no committed `linux/` folder,
  every screenshot is recorded instead of compared and uploaded as the artifact `ort-e2e-recorded` (kept for a
  later Linux baseline set). A missing Linux baseline never fails the job.
- **Phase gate (local, macOS, system Chrome)** runs the pixel comparison against this folder (see "Run"), at
  every phase gate and for every change that touches an ORT screen. That run is the ORT screenshot parity proof.
- **Later, optional**: committing a reviewed set of the recorded PNGs into `linux/` (a subfolder named after
  `process.platform`) switches the comparison on in CI with no other change.

On failure the job prints the github-reporter annotations (failure message and spec line) and, via
`scripts/ci_log_annotations.py`, the last 40 lines of the Playwright output, `seed.log` and `backend.log` as
`::error` annotations on the public check run (lines mentioning a secret, password or token are dropped), and
uploads the artifact `ort-e2e-diffs` (diffs, html report, traces, logs).

**Phones (S7b).** Below 1024 px the palette and the "finish" action live in a sheet opened from the header button
("Questions n/total"); `OrtExam.withPalette()` opens it for the palette checks and closes it again, and
`openSectionEnd` / `openSubmit` open it to reach the finish button. On desktop nothing changes.

## Data

`scripts/e2e_backend.sh` starts a scratch backend: `env -i` from an empty directory under `/tmp` (so
`backend/.env` is never read), fresh SQLite, `LMS_STORAGE_DRIVER=db`, `EMAIL_PROVIDER=console`, a random
`SECRET_KEY`, `ORT_SEED_SAMPLES=false`. `frontend/e2e/seed_backend.py` seeds through the API: admin
(register + emailed code from the log + `make_admin.py` + `python -m app.lms.ort.seed` for the ORT co-teacher
enrollment), seven students ("Student 01".."Student 07", random passwords per run), the `tsoomo19.zip` bundle
imported as `full_main` into ORT (Russian), and two published `ort_main` exams with the same 19 items
(math_1 3 comparison, math_2 2, analogies 2, reading the 10 questions of the first passage, grammar 2): "ОРТ E2E"
for the student walks (one student per walk) and "ОРТ E2E staff" for the teacher screens with one seeded
submitted attempt, so no screen depends on test order.

## Run

```bash
# once: build the frontend against the scratch backend, in a copy (never inside frontend/ while a dev server runs)
rsync -a --exclude node_modules --exclude .next frontend/ /tmp/ort_e2e_fe/ && ln -s "$PWD/frontend/node_modules" /tmp/ort_e2e_fe/node_modules
(cd /tmp/ort_e2e_fe && NEXT_PUBLIC_API_URL=http://127.0.0.1:8765 npm run build)  # npm run: prebuild regenerates the split dictionaries

cd frontend
E2E_WEB_DIR=/tmp/ort_e2e_fe npx playwright test                    # both specs (about 1.5 min)
E2E_WEB_DIR=/tmp/ort_e2e_fe npx playwright test e2e/ort.spec.ts    # DOM walk only (ru + ky)
```

Variables: `E2E_WEB_DIR` (folder with the `.next` build; default `frontend/`), `E2E_DIR` (scratch, default
`/tmp/ort_e2e`, must be under `/tmp`), `E2E_API_PORT` (8765), `E2E_WEB_PORT` (3765), `E2E_PYTHON` (python with
the backend requirements; default `backend/venv/bin/python`, in a git worktree point it at the main repo's venv).
Both servers are started and stopped by Playwright (`reuseExistingServer: false`), so every run starts from an
empty database. Mismatches leave `<name>-actual.png`, `-expected.png` and `-diff.png` in `$E2E_DIR/diffs/`.

## Comparison

- `pixelmatch`, per-pixel threshold 0.1, anti-aliased pixels not counted (`includeAA: false`); a screen fails
  when more than **0.5 %** of its pixels differ, or when its size differs.
- Masks (painted `#FF00FF` before comparing): the timer (`role="timer"`, digits change every second), the
  "submitted" date on the result, the "submitted" column and any date/time text on the staff attempts list.
  Ids appear only in URLs. Animations are disabled, the caret hidden, the pointer parked at (0, 0), and every
  shot waits for network idle, fonts and two animation frames.
- Locale `ru-RU`, time zone UTC, light colour scheme.

## Updating a baseline

Only for an allowed visual change (`docs/rules/UX_GUIDELINES.md` section 6) or a deliberate ORT change approved by the
owner. Never to make a failing run green without looking.

1. Before changing code, copy the affected PNGs (the "before").
2. Make the change, then `E2E_WEB_DIR=... UPDATE_BASELINES=1 npx playwright test e2e/ort-visual.spec.ts`
   (or `npm run e2e:update`) and rerun without `UPDATE_BASELINES` to prove zero diffs.
3. Commit the new PNGs in the same PR as the change, with the before/after images side by side in the PR
   description (or `docs/phases/PHASE_N_screens/`). The orchestrator reviews every baseline diff; the DOM
   assertions must still pass unchanged.
4. If the change also affects Linux, replace `linux/` from the CI artifact of that PR.

## History

- 2026-10-28: teacher-* re-recorded for Phase 8a staff course tabs (approved; before/after in docs/phases/PHASE_8A_screens/ort-review/)
- 2026-10-31: lobby-* and teacher-* frame screens re-recorded for Phase 8c course sidebar (approved; before/after in docs/phases/PHASE_8C_screens/ort-before-after/)
- 2026-11-07: every student image (37: nine screens × phone/desktop × ru/ky + `player-loading-phone-ru`) re-recorded
  for SF-1 (STUDENT_UI_FIX_PLAN §2): lobby and result/review inside the student shell, the redesigned result card
  (hero + section breakdown), the player chrome-less with the student tokens (sky blue, Inter). Look only: the DOM
  walks (`ort.spec.ts`, `bluebook-player`, `scrolling-player`, `exam-prep`) and the backend ORT parity tests pass
  unchanged; `teacher-*` match unchanged. Before/after pairs in `docs/archive/2026-11-07_STUDENT_UI_FIX_screens/ort-review/`
  (`<name>-before.png` / `<name>-after.png`); awaiting the orchestrator's review. The general-player baselines
  `PHASE_8B_screens/general-player/{scrolling-top,one-per-page}-phone-ru.png` changed for the same reason (Inter is
  narrower, the card header fits one line); pairs in `2026-11-07_STUDENT_UI_FIX_screens/general-player-review/`. Known artifact:
  the phone `result-*` element shots include the fixed student tab bar over the card's last rows.
- 2026-11-13: `lobby-*`, `result-*` and `review-*` (phone/desktop × ru/ky, 12 images) re-recorded for step 3a S2
  (STUDENT_IA_DESIGN §3.5, §3.6): the lobby, the result and the review sit inside the ORT course space under the
  compact course header (title line + tabs Обзор · Тесты · Аналитика · Сохранённые, Тесты current). Only the lobby
  differed beyond the 0.5 % threshold (the header above it); `result-*` and `review-*` were within it and are
  re-recorded with the same frame. Look only: `ort.spec.ts` and every DOM assertion of `ort-visual.spec.ts` pass
  unchanged; the player screens, `review-page`, `section-end`, `submit`, `passage`, `comparison`, `flagged-palette`,
  `player-loading` and every `teacher-*` image match the committed baselines unchanged (not re-recorded). Before/after
  pairs in `docs/screens/student-ia/ort/` (`<name>-before.png` / `<name>-after.png`); awaiting the
  orchestrator's review.
- 2026-11-13: `lobby-*`, `result-*` and `review-*` (phone/desktop × ru/ky, 12 images) re-recorded for step 3a S3
  (STUDENT_IA_DESIGN §2.1): the global frame only. Desktop: the sidebar is Главная · Мои курсы · Каталог plus the
  «Мои курсы» rows (no exam switcher, no per-course Тесты/Аналитика/Сохранённые links); phone: the bottom bar is
  Главная · Курсы · Продолжить · Каталог · Ещё (tighter slot gutters). The diffs are inside the sidebar / bar only;
  the page bodies are unchanged. Look only: `ort.spec.ts` and every DOM assertion of `ort-visual.spec.ts` pass
  unchanged; the player screens, `section-end`, `submit`, `passage`, `comparison`, `flagged-palette`,
  `player-loading` and every `teacher-*` image match the committed baselines (not re-recorded). Before/after pairs in
  `docs/screens/student-ia/ort/s3/`; awaiting the orchestrator's review.
- 2026-11-13: `lobby-*` (4), `review-*` (4) and `result-phone-{ru,ky}` re-recorded for step 3a S7 (STUDENT_IA_DESIGN v3
  V1, V6): the student frame only, the sidebar without the «Мои курсы» link (Главная · Каталог, then the course rows)
  and the phone bar Главная · Продолжить · Каталог · Ещё; page bodies unchanged. Every other image (player, `submit`,
  `section-end`, `flagged-palette`, `teacher-*`, desktop result) matches the committed baselines (not re-recorded).
  Before/after pairs (`*-expected.png` / `*-actual.png`) in `docs/screens/student-ia/s7-ort/`; awaiting the
  orchestrator's review.
- 2026-11-13: `lobby-desktop-{ru,ky}`, `lobby-phone-ru` and `review-desktop-{ru,ky}` (5 images) re-recorded for step 3a
  S9 (STUDENT_IA_DESIGN v3 V11) together with S8's tab rename: the frame only. The ORT row in the sidebar shows the
  `Award` mark instead of the brand cap, and the compact header's last tab reads «Повторение» (was «Сохранённые»). Every
  one was within the 0.5 % threshold (largest 0.066 %); each diff (pixelmatch bounding box) lies in the sidebar row icon
  or the tab line, and the exam area is unchanged. Every other student image matches exactly (zero differing pixels).
  `teacher-*` desktop images differ by 0.08–0.22 % in the AppHeader only (no «Учёба» area for people who teach, and
  «Организация» has a chevron). That drift comes from earlier rounds, is not S9's, and is not re-recorded here. Before/after pairs
  (`<name>-before.png` / `<name>-after.png`) in `docs/screens/student-ia/s9-ort/`; awaiting the orchestrator's
  review.
- 2026-12-04: `lobby-desktop-{ru,ky}`, `review-desktop-{ru,ky}` and `teacher-{attempts,bank,builder,import,passage,question-comparison}-desktop-ru`
  (10 images) re-recorded for the platform name BilimSpace (owner decision, PRODUCT_DECISIONS "Owner 2026-12-04"): the
  brand text in the student sidebar (diff box 65,36-154,51) and in the staff AppHeader. Every one was within the 0.5 %
  threshold (largest 0.243 %). The teacher desktop images also take in the earlier AppHeader drift noted for S9, and
  `teacher-attempts` / `teacher-question-comparison` small body drift. Player screens, phone images (the phone headers
  show no name) and `PHASE_8B_screens/general-player/*` are not re-recorded (their small diffs are not the brand).
  Every DOM assertion of `ort-visual.spec.ts` passes unchanged; the rerun after recording has zero failures.

- 2026-12-06: `comparison-phone-ky` re-recorded for the player's «Сохранить и выйти» (student UX review Part 1, 12a8967); it also had stale answer letters. The other player images were within the 0.5 % threshold and are not re-recorded.
- 2026-12-07 mobile review: phone layouts re-approved; `lobby-phone-{ru,ky}`, `result-phone-ru`, `review-phone-{ru,ky}`, `section-end-phone-ru` (no hyphenation in headings, 48d3bfe) and `teacher-{attempts,bank,builder,import,passage,publish,question-comparison}-phone-ru` (13 images; docs/rules/MOBILE_REVIEW_2026-12.md: course title in the top bar only below 1024 px, lobby start block in the flow, 56 px tab bar, compact staff course header). The `teacher-*-desktop` diffs were a regression (PageHeader's new `sm:mb-6` overrode callers' `mb-*` on desktop), fixed in code, not re-recorded. Rerun after recording: zero failures.
- 2026-12-08 session A2 (one question card, `docs/rules/UI_CONTRACT.md` §1.1): `review-{desktop,phone}-{ru,ky}` (4 images) re-recorded deliberately: the answer review draws its items through the one question card (`QuestionView` mode `review`), so the comparison item shows the А–Г rows with letters, «Ваш ответ · Верный ответ» and ✓ / ✗ instead of the two-line answer list. Before/after pairs in `docs/screens/session-a2/ort-review/`. Every player image (comparison, flagged-palette, passage, section-end, submit, review-page, player-loading) and every `teacher-*` image matches unchanged: an exact pixel compare (threshold 0) of the player screens against a run of the previous build differs only in single-pixel colour jitter and the animated backdrop of the phone dialogs, which also differ between two clean runs of one build. Rerun after recording: zero failures.
- 2026-12-08 session A3: `PHASE_8B_screens/general-player/scrolling-top-desktop-ru` re-recorded deliberately (stale since 2026-11-02, 0.506 % diff). Causes, all earlier deliberate changes: the student palette «Sky and teal» (brand 26,112,216 via `.student-theme`, 2026-11-07), the type-scale tokens (2026-12-07), the player's «Сохранить и выйти» (12a8967, 2026-12-06), Cyrillic option letters, and the A2 seed passage. The other general-player images match. Rerun after recording: zero failures.
- 2026-12-14 redesign S1 (course tabs, `docs/designs/student-khan-layout.md` §5.1, UI_CONTRACT §4): `lobby-phone-{ru,ky}` re-recorded deliberately: the exam frame above the lobby now has five tabs, below 640 px an icon row with 12 px labels (56 px instead of 44 px, «Тесты» current). The other images of the UPDATE run were reverted (within the threshold). Rerun after recording: zero failures.
- 2026-12-14 merge of redesign S2 (brand) into S1 (tabs): `lobby-phone-ru` re-recorded from the combined code (S2's logo «Чистый» and Ледник colours plus S1's five-tab icon row); `lobby-phone-ky` (S1) and `teacher-attempts-desktop-ru` (S2) match unchanged. The other images of the UPDATE run were reverted (within the threshold). Rerun after recording: zero failures.
- 2026-12-14 redesign S3 (top bar, `docs/designs/student-khan-layout.md` §2.1): `lobby-{desktop,phone}-{ru,ky}`, `review-{desktop,phone}-{ru,ky}` and `result-phone-{ru,ky}` (10 images) re-recorded deliberately: the frame only. The 264 px sidebar is gone (one 64 px top bar; content centred at full width), the exam title heads the frame at every width, and below 640 px the five exam tabs are the fixed bottom icon row (it overlaps the lower edge of the phone result / review element shots, as on a real phone). The player screens and every `teacher-*` image match; the other images of the UPDATE run were reverted (within the threshold). Rerun after recording: zero failures.
