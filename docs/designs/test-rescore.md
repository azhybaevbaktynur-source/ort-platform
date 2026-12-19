# Rescore submitted attempts after a key / points fix

**Status:** built 2026-12-21 (backend, slice R6a); UI in R6

Designed by the architect 2026-12-20. No migration. Owner default Q5 (PRODUCT_DECISIONS «Agent default 2026-12-21»):
rescore on by default, old grades stay in history. Orchestrator 2026-12-21: D1 re-pointing accepted; Q-a practice
attempts are not rescored; Q-b late submitters of an old version are rescored by the button / endpoint, not at submit.

## 1. Facts the design rests on (read from code)
- A "key fix" is a new `question_versions` row; the published snapshot pins it per slot (`slots[lang][i].qv`,
  `.points`, `.item_id`, `.slot`, `.section_pos`, `.kind` question|pick, pick `.pool[].qv`) — `assessments/snapshot.py:190-262`.
- Scoring reads only the plan of `attempts.assessment_version_id` (`assessments/cache.py:get_plan` → `plan.slots`,
  `plan.qmeta[qv] = (type, data incl. key, default_points)`) and `attempt_items.question_version_id` / `.slot`
  (`attempts/grading.py:grade_items`, `recompute_attempt` = coalesce(manual_score, score)).
- Scaled score / percentile / sections / label (ORT golden certificate is scheme data in `grading/seeds.py`) are
  derived from `attempts.raw_score`, `.points_possible`, `.result.sections` by `submissions.upsert_attempt_grades`
  + `recompute_submission` — the same path a fresh submit takes (`attempts/hooks.py` → `submissions.on_attempt_scored`).
- `grade_events` CHECK `event_valid` is fixed in the DB; `reason` is free Text, `old`/`new` JSON, `attempt_id` nullable.
- `regrade.py` recomputes scheme/late values only; it never re-reads keys. `statistics` rows are per
  `assessment_version_id` with `computed_at`/`fingerprint`.

## 2. Decisions
D1 **Re-point** (answers (a)). A rescored attempt is moved to the new version: `attempts.assessment_version_id = to`,
`attempt_items.question_version_id = new qv`. Reason: review, keys, item statistics and the plan cache all key off the
attempt's version; keeping the old pointer would need an overlay in every reader. The version it was taken on stays in
the grade event (`old.assessment_version_id`) and in the audit row. Snapshots remain immutable; AGENTS §4 holds.
D2 **Only compatible versions** are rescored. `compatible(from_snap, to_snap)` = for every language the ordered list of
`(slot, section_pos, item_id, kind, count, block)` is identical; only `qv`, `pv`, `points` may differ. Anything else
(item added/removed/reordered, section change) → the attempt is `structure_changed`, left untouched, shown in the dialog.
D3 **Idempotent target predicate, no new column**: `assessment_id = :aid AND status IN ('graded','needs_review')
AND NOT is_preview AND NOT is_practice AND assessment_version_id <> :to`. A run can be repeated; late submitters of an
old version become targets later (banner on Результаты). Diagnostic-placement attempts are rescored but write no grade.
D4 **History** = one `grade_events` row per rescored attempt: `event='regraded'`, `reason='rescore'`
(constant `RESCORE_REASON`), `attempt_id` set, `old/new` carry `assessment_version_id`, `attempt_raw_score`,
`attempt_points_possible` plus the submission diff. Reuses the CHECK list; UI labels `regraded`+`reason=='rescore'`
as «Пересчёт после исправления ключа». Attempts without a submission (diagnostic) get audit only.
D5 **Manual work is preserved**: items with `manual_score IS NOT NULL` keep `manual_score`; only `correctness` is
re-derived with `correctness_for_points(manual, new_max)`; a manual score above the new max is kept and listed in the
event (`new.manual_over_max: [positions]`). `submissions.override_points`, excused state, feedback stay (compute_values).

## 3. Code
`backend/app/lms/attempts/rescore.py` (new):
- `preview(db, assessment, to_snapshot) -> RescorePreview{eligible, structure_changed, key_changes, points_changes,
  changed_items:[{item_id, section_pos, slot, key_changed, points_changed}], from_versions:[{version_id, version_no, attempts}]}`.
  Counts via `attempts` grouped by `assessment_version_id` (status/preview/practice filter, `not_test_enrollment` for
  the numbers staff read); compatibility per from-version against `to_snapshot`; key change = `qv` differs AND
  `QuestionVersion.data` key fields differ (compare `get_type(t).key_of(data)` if present, else whole `data`).
- `run(db, *, assessment_id, to_version_id, actor_id, cap, chunk) -> RescoreOut{rescored, changed, structure_changed,
  pending, to_version_id}`; loop like `regrade.regrade`: `rescore_chunk` until `[]` or `cap`; `pending` = targets left
  minus `structure_changed`. Settings `ATTEMPT_RESCORE_MAX=500`, `ATTEMPT_RESCORE_CHUNK=25` (`core/config.py`).
- `rescore_chunk(db, aid, to_version_id, *, actor_id, limit, after)`: ONE transaction, commits:
  1. `SELECT attempts.* WHERE <D3> AND id > :after ORDER BY id LIMIT :limit FOR NO KEY UPDATE OF attempts`
     (PG re-evaluates the predicate after the lock, so a row voided/moved meanwhile drops out; SQLite: single writer).
  2. `plan_to = get_plan(to)`; per distinct `from` version `get_plan(from)` + `compatible()` memoised for the run.
     Incompatible → skip (no write).
  3. `SELECT attempt_items ... WHERE attempt_id=:id ORDER BY position FOR UPDATE`. New qv per item: question slot →
     `slot_to["qv"]`; pick slot → the pool entry whose `question_id` equals the old qv's (`VersionPlan.qid_of: IdMap`
     added in `cache._build_plan` from `QuestionVersion.question_id`; memory only). Missing → skip as structure_changed.
  4. `grade_items(plan_to, lang, rows_with_new_qv)`; apply D5; new helper `write_rescored_items(db, attempt_id, rows)`:
     one `UPDATE attempt_items SET question_version_id, correctness, score FROM (VALUES …)` per 500 (executemany on SQLite).
  5. `UPDATE attempts SET assessment_version_id=:to, raw_score, points_possible, result, status` (via `aggregate`,
     status graded/needs_review); `submitted_at`, `graded_at`, `attempt_no` untouched. `changed += raw or
     points_possible differ`.
  6. Grades (skip if `is_practice` or `load_context(...).placement == 'diagnostic'`): `lock_or_create_submission` →
     `counted_attempts` → `upsert_attempt_grades(own)` (or `clear_attempt_grades` when no scheme) →
     `recompute_submission(db, sub, ctx, ctx, attempts, now=now, actor_id=actor_id, reason=RESCORE_REASON,
     event='regraded', event_attempt_id=attempt.id, event_fields={'assessment_version_id': (from, to),
     'attempt_raw_score': (old, new), 'attempt_points_possible': (old, new)})`. `ATTEMPT_FINAL_HOOKS` (study-plan
     evidence) are NOT re-run (evidence already recorded; answers did not change).
  7. `UPDATE assessment_version_stats SET computed_at=NULL, fingerprint=NULL WHERE assessment_version_id IN (from…, to)`;
     `_expire_attempt`; `db.commit()`.
  Lock order = `manual_score` (`attempts/grading.py:331`): attempts (NO KEY UPDATE) → attempt_items → submissions →
  attempt_grades → submissions UPDATE → grade_events. Never locks assessments or courses.
`backend/app/lms/assessments/publish.py`:
- `publish(..., confirm, rescore_submitted=True) -> PublishResult(+ rescore: RescoreOut|None, rescore_preview)`.
  The 409 `confirm_required` `details` gain `rescore_preview` (computed from `cur.snapshot` vs `snap` before raising).
  After the version commit, if `rescore_submitted and preview.eligible and (key_changes or points_changes)`: call
  `rescore.run(...)` in the same request (separate transactions; a crash leaves committed chunks done and the rest
  targeted). `unchanged` publish (same hash) never rescores.
`backend/app/lms/assessments/router.py` + `schemas.py`: `PublishIn{confirm, rescore_submitted: bool = True}`,
`PublishOut{…, rescore: RescoreOut|None}`; new `GET /courses/{cid}/assessments/{aid}/rescore/preview` → preview
against the published snapshot (banner source) and `POST /courses/{cid}/assessments/{aid}/rescore` → `RescoreOut`
(continuation, stragglers; 409 `not_published` when no published version). Policies in `assessments/policies.py`:
preview `course:content.manage`, POST `course:grades.manage` + `ratelimit.grades_regrade_limit()` (shared bucket).
Audit (`audit/actions.py`): `"assessment.rescore"`, `record(target_type="assessment", target_id=aid,
details={course_id, to_version_id, from_version_ids, rescored, changed, structure_changed, pending,
trigger: "publish"|"manual"})`, one row per API call that rescored ≥1 attempt or skipped ≥1.
i18n (en/ky/ru): `assessments.publish.rescore.checkbox` «Пересчитать сданные работы (N)», `.keyChanges` «Изменены
ключи: K, баллы: P», `.structureChanged` «S работ нельзя пересчитать: структура теста изменилась», `.toast`
«Пересчитано N работ, результат изменился у M», `.continue` «Продолжить ({pending})», `results.rescoreBanner`
«{n} работ оценены по старой версии», `grades.events.rescore` «Пересчёт после исправления ключа»,
`audit.actions.assessment_rescore` «Test rescored after a key fix».

## 4. Dialog and flow (frontend, one test screen)
Publish → 409 → dialog: «Опубликовать версию N? Студенты уже работали с версией N-1 (open O, submitted S)». When
`rescore_preview.key_changes + points_changes > 0`: list of changed questions (section · slot), checkbox on by
default; `structure_changed > 0` → the grey line; `eligible == 0` → no checkbox. Confirm → POST publish
`{confirm:true, rescore_submitted}` → toast with `rescore.rescored/changed`; while `pending > 0` show «Продолжить»
which POSTs `/rescore` (same toast). Результаты tab: banner from `GET /rescore/preview` when `eligible > 0`.
"M grades change" is reported after the run (an exact preview would score every attempt twice; N is exact up front).

## 5. Not rescored (answers (h))
in_progress attempts (graded with their own version at submit; caught by a later run → banner), `void`, previews,
practice attempts (`is_practice`; Повторение has its own check flow — owner question), structure_changed attempts,
attempts already on `to`. Test-student attempts are rescored with the class and excluded from the counts shown.

## 6. Concurrency cases
- Submit in flight: `finalize` wins its `UPDATE … WHERE status='in_progress'` (row lock) → our locking SELECT waits,
  re-evaluates, sees graded+old version → rescored after finalize commits. Opposite order: finalize waits on our row
  lock; we only lock counted rows, so it never sees a half-moved attempt.
- Manual score / void / a second rescore: same lock order, serialise; voided row drops out of the predicate.
- Scheme regrade (`regrade.py`): locks submissions then attempt_grades, never attempts → no cycle.
- Second publish during a run: `to` is captured at run start; moved attempts become targets of the next run.
- Pooler / tight pool: chunks are short transactions (25 attempts ≈ 3,750 ORT items), no app-side lock.

## 7. Migration
None. Reused: `attempts.assessment_version_id` (pointer), `grade_events` (`regraded` + `reason='rescore'`, JSON
old/new, `attempt_id`), `admin_audit_log.details`, `assessment_version_stats.computed_at`, config settings.
Optional later column `attempts.rescored_from_version_id` is not needed; the event holds it.

## 8. Tests
Unit (SQLite, `tests/lms/test_attempt_rescore.py`, fixtures from `grading_support.py`):
key fix changes score/correctness/raw and writes one `regraded` event with `reason='rescore'` and from/to ids;
points change updates `points_possible` and `result.sections`; manual item score and submission override survive
(manual over new max listed); structure change (add / remove / reorder / section) skips with `structure_changed`;
pick slot maps by `question_id`; second run rescored==0; open/void/preview/practice excluded; diagnostic block → no
submission, no event, attempt moved; unchanged-hash publish never rescores; `rescore_submitted=false` skips; 409
details contain `rescore_preview`; `/rescore` 409 `not_published`; audit row + label; route inventory and i18n parity.
ORT (`tests/lms/test_ort_rescore_parity.py`): same answers submitted on v2 directly vs on v1 then rescored → identical
`attempts.raw_score/result`, `attempt_grades` (display_value, percentile, sections, label) and `submissions`; the
existing `test_ort_parity.py`, `test_ort_gradebook_golden.py`, exam-rule e2e stay untouched and green.
PG (`tests/lms/test_pg_concurrency_rescore.py`, `pg` fixture): rescore racing `finalize` of one attempt → no
deadlock, final row on `to`, scored by the new key, one submission, one rescore event; two parallel runs → one event
per attempt; rescore racing `manual_score` keeps the manual score; racing `regrade` → no deadlock, submission at the
new scheme version and new raw; racing `void_attempt` → voided attempt untouched, no rescore event.

## 9. Owner questions
Q-a Practice attempts (Повторение) after a key fix: rescore too (needs a practice-aware path) or leave (default: leave)?
Q-b Should late submitters of an old version be rescored automatically at submit (adds a version check in `finalize`)
or only by the banner's button (default: button)?

## 10. Built (R6a, backend, 2026-12-21)
- Code: `backend/app/lms/attempts/rescore.py` (`preview`, `run`, `rescore_chunk`, `compatible`, `RESCORE_REASON`),
  `attempts/grading.py:write_rescored_items`, `assessments/cache.py` (`VersionPlan.qid_of`), `assessments/publish.py`
  (`rescore_submitted`, 409 `details.rescore_preview`), routes in `assessments/router.py`, policies in
  `assessments/policies.py`, settings `ATTEMPT_RESCORE_MAX` / `ATTEMPT_RESCORE_CHUNK`, audit action
  `assessment.rescore` (label `platformAdmin.auditActions.assessment_rescore` in en/ky/ru).
- Routes: `GET /courses/{cid}/assessments/{aid}/rescore/preview` (`course:content.manage`; a never-published test
  answers an all-zero preview), `POST /courses/{cid}/assessments/{aid}/rescore` (`course:grades.manage+ratelimit`,
  bucket `grades_regrade_1h`; 409 `not_published`). `POST .../publish` takes `rescore_submitted` (default true) and
  answers `rescore` (RescoreOut or null).
- Frontend wrappers for the UI slice (`frontend/src/lib/lms/assessments.ts`): `publishAssessment(courseId, id, confirm,
  rescoreSubmitted?)`, `getRescorePreview(courseId, id)`, `rescoreAssessment(courseId, id)`; types `RescorePreviewOut`,
  `RescoreOut`, `ConfirmRequiredDetails.rescore_preview` in `assessmentTypes.ts`.
- Small choices beyond the text above: `from_versions[]` items also carry `compatible`; compatibility also requires the
  same sections (position, key), and a language added to the test does not make old attempts incompatible; the
  run restricts its chunks to compatible versions (incompatible ones are counted, never scanned); the grade-side writes
  of a chunk run in submission id order (regrade locks submissions in id order, so no lock cycle); the publish rescores
  only when the caller also has `grades.manage`.
- Tests: `tests/lms/test_attempt_rescore.py`, `tests/lms/test_ort_rescore_parity.py`,
  `tests/lms/test_pg_concurrency_rescore.py`. The void race allows both orders (void first: untouched, no event;
  rescore first: moved once, then voided); the finalize race asserts the end state after one more run (a late submit
  of the old version is caught by the next run, Q-b).
