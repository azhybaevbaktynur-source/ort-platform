# E5: rollout switches (exam space, diagnostic)

**Status:** built 2026-12-08 (deployed); exam space «Для всех» since 2026-12-09 (owner asked, `PRODUCT_DECISIONS.md` «Owner 2026-12-09»); the exam space flag code removed 2026-12-10 (`one-course-per-exam.md` slice 3); diagnostic still allow-list.

Status: built on branch `exam-e5` (2026-12-08). Before E5 both features were switched only by Render env vars
(`LMS_EXAM_SPACE`, `LMS_DIAGNOSTIC`), which neither the agent nor the admin can change from the app.

## What E5 adds

- **A stored mode per feature** in `platform_settings`: `features.exam_space.mode`, `features.diagnostic.mode`
  (`{"mode": "off" | "allowlist" | "on"}`), next to the existing allow-lists `features.<name>.allowlist`.
- **Effective mode** (`backend/app/lms/access/rollout.py`, the one definition for both features):
  1. env `off` = hard kill switch: always off, the stored mode is ignored (and kept);
  2. otherwise the stored mode when its row exists;
  3. otherwise the env value (today's default `allowlist`).
- **Cost per request**: env `off` reads nothing. Any other env value reads both rows (mode + allow-list) in one
  primary-key statement (`key IN (...)`) per check. Env `on` now also costs that one read (a stored mode may override
  it); the production default `allowlist` costs the same one read as before. The list filters that hide implicit exam
  rows (`space_flag.exam_row_hidden`) fold the same rule into correlated subqueries (no statement of their own). Tests
  `test_plan_d4.py::test_statement_counts` and `::test_no_plan_row_statement_count` now expect env `on` = env `off` + 2
  (flag read + plan header read) instead of + 1; the extra read is inherent.
- **API** (platform admin, audited, in the route inventory):
  - `GET/PUT /admin/features/exam-space` and `GET/PUT /admin/features/diagnostic`, body `{mode?, user_ids?, force?}`
    (omitted fields stay as they are). Answer: `mode` (effective), `env_mode`, `stored_mode`, `kill_switch`,
    `user_ids`, `users` (id, email, name for the chips). Audit `features.exam_space_update` /
    `features.diagnostic_update` with modes and counts only (no user ids).
  - Diagnostic `PUT {mode: "on"}` answers **409 `diagnostic_gate_not_green`** (details: the failing courses with their
    failing check keys) unless every exam course with a published diagnostic block passes the go-live gate
    (`plans/gate.py`; no such course at all counts as failing, `no_diagnostic`), or the body has `force: true` (then the
    audit row carries `force` and the failing checks).
  - The UI finds an account by email through the existing `GET /platform/users?q=` (exact email match on the client).
- **Admin → Services → «Включение функций»**: two rows (Пространство экзамена, Диагностика), each with Выкл. · Только
  список · Для всех, the kill-switch notice when the env forces off, the test list as removable chips with «Добавить по
  email», a confirmation for «Для всех»; the diagnostic row shows the gate status, and a 409 opens a second confirmation
  with the failing checks and «Включить всё равно».

## The owner's steps

1. Admin → Services → «Включение функций»: in both rows choose «Только список» and add your own account and the test
   accounts by email.
2. Phone journey at 375 px (your own account, ru first, then ky), each step must work:
   - [ ] hub (`/home`) → the exam card
   - [ ] exam → onboarding
   - [ ] the diagnostic block (start, answer, finish)
   - [ ] the plan
   - [ ] «Путь» (marks and folds)
   - [ ] a lesson → its check
   - [ ] a mock: start, answer, save, leave, resume
   - [ ] «Прогресс»
   Then tick «Проверка владельцем на телефоне» in the «Диагностика: готовность» card for that language.
3. Exam space «Для всех» (row Пространство экзамена).
4. Diagnostic «Для всех» **only** when the readiness check is green for every language **and**, in the same step, the
   studio unpublishes the ru m00 l04/l05 lesson quizzes (they would otherwise leak diagnostic items; the `no_leak` check
   turns green only then). Do not use «Включить всё равно» for a real rollout; it exists for an emergency override and
   is audited.
5. Emergency off: «Выкл.» in the row (takes effect on the next request), or set the Render env var to `off` (kill
   switch, needs a redeploy).

## Follow-up

- **Remove the flag code one release after «Для всех»** for both features: `exam_prep/space_flag.py`,
  `exam_row_hidden` and the `exam_space` branches of home, catalog and course lists, the `plans.gate.enabled` checks,
  `access/rollout.py`, the two admin routes and the card, the env vars and the `platform_settings` rows (a cleanup
  migration). Keep the go-live gate card if it is still useful.
