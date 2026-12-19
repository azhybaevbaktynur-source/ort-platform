**Status:** proposed 2026-12-21 (architect; implementation spec for slice R7, migration 0047_journal). See `class-journal.md`.

# Class journal: data model and API (architect design for `docs/designs/class-journal.md` §4)

Serves preview v2 screens «Журнал · Работы / Уроки / Прогресс» (`tpl_v2.html` 528–616), owner answers j1–j5 and the
agent defaults Q2–Q4. New package `backend/app/lms/journal/` (`models.py`, `service.py`, `periods.py`, `marks.py`,
`views.py`, `export.py`, `schemas.py`, `router.py`, `policies.py`, `presets.py`), migration `0047_journal`.

## 1. Tables (migration `0047_journal`, revises `0046_payments`; additive, downgrade drops them)

**`journal_settings`** (one row per course, created on first write; defaults apply when absent)
- `course_id` uuid PK FK courses RESTRICT · `lessons_view` bool NOT NULL default false (j2: off for online ORT courses)
- `works_weight` smallint NOT NULL default 50, CHECK 0..100 (lesson marks weigh `100 - works_weight`)
- `created_at`, `updated_at` tz · `updated_by_id` String(64) FK users SET NULL

**`journal_periods`** (quarters; dates are Asia/Bishkek calendar dates, `DATE` columns, no tz math in SQL)
- `id` uuid PK · `course_id` FK courses RESTRICT · `position` smallint 1..8 · `name` String(40) NULL (NULL → UI
  shows the localized «N-я четверть») · `starts_on` DATE · `ends_on` DATE · `created_at`
- CHECK `ends_on >= starts_on`; UNIQUE (`course_id`,`position`). No-overlap is checked in the service (sorted list,
  ≤ 8 periods, replaced as a whole). Preset «Четверти 2026–27» in `presets.py` (data, editable; dates approximate the
  MoES calendar: 01.09–01.11, 09.11–30.12, 12.01–22.03, 01.04–25.05; the agent sets them, not the owner).
- A **work belongs to the period** containing `anchor_on = bishkek_date(coalesce(due_at, published_at, created_at))`
  of its assignment; a **mark belongs to the period** containing its `marked_on`. No period → «вне четверти», shown
  only with filter `period_id=none`.

**`journal_class_lessons`** (optional dated column «Урок в классе», Q4)
- `id` uuid PK · `course_id` FK RESTRICT · `held_on` DATE · `title` String(120) NULL · `created_by_id` FK users
  SET NULL · `created_at` · `deleted_at` tz NULL, `deleted_by_id` (soft delete; marks stay in the event log)
- INDEX (`course_id`,`held_on`)

**`journal_mark_events`** — append-only, the only authoritative store of marks (AGENTS §4)
- `id` uuid PK · `course_id` FK RESTRICT · `enrollment_id` FK enrollments RESTRICT
- `kind` String(12) CHECK IN ('lesson','class_lesson','period') · `target_id` uuid NOT NULL (module_items.id |
  journal_class_lessons.id | journal_periods.id; no FK, the service validates the target belongs to the course)
- `value` smallint NULL CHECK (`value IS NULL OR value BETWEEN 2 AND 5`); NULL = cleared (a correction that removes)
- `proposed_value` smallint NULL (period only: the automatic proposal at confirmation time; Q3 evidence)
- `marked_on` DATE NOT NULL (Bishkek date the mark counts for; default today, teacher may backdate within the course)
- `comment` Text NULL · `actor_id` String(64) FK users SET NULL · `created_at` tz NOT NULL
- INDEX (`enrollment_id`,`kind`,`target_id`,`created_at`); INDEX (`course_id`,`created_at`)
- Guard: ORM `before_update`/`before_delete` listeners raise `AppendOnlyJournalEventError`; PostgreSQL trigger
  `trg_journal_mark_events_append_only BEFORE UPDATE OR DELETE ... lms_grading_immutable('actor_id')` (reuses the
  function from `grading/models.py` GUARD_FN_SQL; created by 0047 and by an `after_create` listener for `create_all`).

**`journal_marks`** — the cache of the current mark (= latest event per target); rewritten only by the service
- PK (`enrollment_id`,`kind`,`target_id`) · `course_id` · `value` smallint NULL · `proposed_value` · `marked_on`
  · `comment` · `last_event_id` uuid FK journal_mark_events RESTRICT · `updated_at` · `updated_by_id` FK users SET NULL
- INDEX (`course_id`,`kind`,`target_id`) (column reads), INDEX (`course_id`,`enrollment_id`) (student/export reads)
- Invariant (tested): for every row, `last_event_id` is the newest event of that key and `value`/`comment`/`marked_on`
  equal that event's. Rebuild: `python -m app.lms.journal.rebuild <course_id>` (replays events; maintenance only).

**System grading scheme `five_point`** (`grading/seeds.py` SYSTEM_SCHEMES += one `bands` scheme, fixed ids):
bands 5 ≥ 85 %, 4 ≥ 70 %, 3 ≥ 50 %, 2 < 50 % (labels «5» «4» «3» «2», passed = value ≥ 3). Teachers may also pick it
as a course/assignment scheme (§3 design). The journal always maps works with `five_point`, whatever the course scheme.

## 2. Writes (service, one transaction each)

`set_mark(db, ctx, course, *, enrollment_id, kind, target_id, value, comment, marked_on)`:
1. check enrollment is an active student of the course; target exists in the course (lesson: published non-deleted
   `module_items` with `kind IN LESSON_KINDS AND lesson_item_id IS NULL`; class_lesson: non-deleted row; period: row);
2. `SELECT ... FOR UPDATE` the `journal_marks` row (PG; SQLite serializes anyway); if it exists and
   `(value, comment, marked_on)` are unchanged → return it, **no event** (idempotent retries);
3. INSERT event; UPSERT `journal_marks` (ON CONFLICT DO UPDATE SET value, comment, marked_on, last_event_id,
   updated_at, updated_by_id); commit. Rate limit: 120/min per user (fast keyboard entry: one cell per request).
- Period confirmation = `set_mark(kind='period', value=v)` with `proposed_value` = the proposal computed in the same
  transaction (stored in both tables). Clearing = `value=None` (an event, not a delete).
- A deleted class lesson or an unpublished lesson hides the column; its marks stay and are excluded from proposals.

## 3. Proposed quarter mark (computed on read, never stored except as `proposed_value` at confirmation)

For student e and period p: `W` = mean of five_point marks of the student's **graded** submissions
(`state='graded'`, `effective_points`/`points_possible`, non-null) whose assignment is published, not deleted and
anchored in p; `L` = mean of current lesson + class-lesson marks (`value NOT NULL`) with `marked_on` in p.
`proposal = round_half_up(w·W + (1−w)·L)`, `w = works_weight/100`; one side missing → the other alone; both
missing → `null`. Clamp 2..5. Excused/pending/missing works are not counted (shown as «проверить», «не сдано»).
Shown rule (tooltip, i18n): «Среднее оценок за работы (w %) и за уроки (100−w %), округление до целого».
`stale = confirmed.proposed_value != proposal_now` → UI shows the confirmed mark with «предложено X» beside it.

## 4. Endpoints (`/api/v1/courses/{course_id}/journal/...`; JOURNAL_POLICIES in `journal/policies.py`)

Policies: reads `course:attempt.read_all` (as the gradebook), writes `course:grades.manage+ratelimit`, student
`course:grades.read_own`. Students, guardians and other courses' staff get 403/404 from the policy, never a filter.
- `GET settings` → `{lessons_view, works_weight}` · `PUT settings` same body
- `GET periods` → `{periods:[{id, position, name, starts_on, ends_on}]}` · `PUT periods` `{periods:[...]}` (whole
  list, ids kept when given; a period with marks cannot be removed → 409 `period_in_use`) ·
  `POST periods/preset {year}` → the four quarters of `year/year+1`
- `GET works?period_id&cursor&limit≤50&col_offset&col_limit≤60` →
  `{columns:[{assignment_id, title, kind, points_possible, anchor_on, published}], columns_total,
    rows:[{enrollment_id, user_id, student_name, cells:{assignment_id:{mark, raw, possible, state}},
           average, period:{proposed, confirmed, proposed_at_confirm, stale}}], next_cursor}`
  One roster page (`enr_svc.roster_query`, keyset by created_at,id as `gradebook_page`), then exactly three
  statements: submissions for the page's enrollments and the window's assignment ids; period marks for the page;
  all graded submissions of the period for `average`/proposal (bounded: ≤ 50 students × period's works).
- `GET lessons?period_id&cursor&limit&col_offset&col_limit` (404 `lessons_view_off` when disabled) →
  `{columns:[{kind:'lesson'|'class_lesson', target_id, title, item_kind, held_on?}], columns_total,
    rows:[{enrollment_id, user_id, student_name, cells:{target_id:{done, mark, marked_on}}, done, total,
           period:{...}}], next_cursor}`. Columns = published top-level lessons in module/item order (period filter does
  not hide lessons; it scopes marks and the period column) + class lessons `held_on` in the period. Three statements:
  marks for the page, the lesson-done facts for the page (reuse the done rule of `progress.service.progress`, moved to
  `modules/facts.py` as `lessons_done(db, enrollment_ids, item_ids)`), period marks.
- `PUT marks` `{enrollment_id, kind:'lesson'|'class_lesson', target_id, value|null, comment?, marked_on?}` → the cell
  `{value, marked_on, comment, updated_at}`; `PUT period-marks` `{enrollment_id, period_id, value|null}` →
  `{confirmed, proposed_at_confirm, proposed_now}`
- `POST class-lessons {held_on, title?}` → column; `DELETE class-lessons/{id}` (soft) → 204
- `GET progress?cursor&limit` → `{rows:[{enrollment_id, user_id, student_name, lessons_done, lessons_total,
  last_login_at, practice_answers_7d, last_mock:{score, prev, trend}|null, forecast:{lo, hi}|null,
  flags:['inactive_7d','falling']}], has_mocks, next_cursor}`. Keyset on (`users.last_login_at` ASC NULLS FIRST,
  enrollment id): the inactive come first in SQL, so «attention first» survives pagination; `falling` is a chip
  only. Per page: one grouped `item_progress` statement, one `attempt_items` count over the last 7 Bishkek days
  (`progress.service.window`), one window-function query for the last two usable full mocks per user (generalize
  `exam_prep/space._usable_mocks` to a user-id list; `has_mocks=false` and the two columns hidden for courses
  without an exam profile), `exam_prep/forecast.forecast` per row (pure).
- `GET export?period_id&format=csv|xlsx` → `StreamingResponse`. CSV: a generator yielding the header, then one row
  per student while paging the roster with the same keyset (page 50) and the same three statements per page; columns
  = works of the period, «Среднее», lessons (if `lessons_view`), «За четверть». XLSX: `openpyxl` `write_only`
  workbook appended page by page to a `tempfile.SpooledTemporaryFile`, streamed after save (constant memory; add
  `openpyxl` to `requirements.txt` if absent). No PDF in this slice: the Работы view gets a print stylesheet
  (`@media print`: full table, no chrome); a server PDF follows only if teachers ask.
- Student: `GET /courses/{id}/grades/mine` gains `journal: {lesson_marks:[{target_id, title, value, marked_on}],
  class_lesson_marks:[...], period_marks:[{period_id, position, name, value}]}` (own enrollment only, confirmed period
  marks only, ≤ 200 rows); shown on the existing student «Оценки» page (`grades/page.tsx`, student branch). Guardian
  read-only reuses the Phase 11 guardian routes later (not in this slice).
- Route inventory: every path above in `JOURNAL_POLICIES`, merged in `route_inventory.py`.

## 5. Privacy registry (`privacy/registry.py`)
- `journal_mark_events`: `comment` «about the person» keep_immutable, exported; `value` «teacher's mark»
  keep_immutable, exported; `actor_id` ref keep_immutable (the FK SET NULL path the trigger allows).
- `journal_marks`: `comment` null, `value` «teacher's mark» none (rows key on the enrollment tombstone), exported;
  `updated_by_id` ref. `journal_class_lessons`: `title` NOT_PERSONAL (course content), `created_by_id`,
  `deleted_by_id` refs. `journal_settings.updated_by_id` ref. `export.py`: the student's export gets a `journal`
  section (marks, dates, period marks). Policy text (`policies/privacy.*.md`): one line «marks a teacher gives in the
  class journal» (three languages).

## 6. Frontend (for the implementer brief; no code here)
`grades/page.tsx` staff branch becomes «Журнал» with the segmented control Работы · Уроки · Прогресс, period select,
«Обозначения», «Скачать» (CSV / XLSX); data from §4. Lesson cells: click → keyboard 2–5 / Backspace → `PUT marks` on
each change (optimistic, revert on error). «За четверть» cell: proposal with «предложено», click → confirm. Keys in
`en.json`/`ky.json`/`ru.json` under `journal.*`; parity script. The menu item stays «Задания» for the list (Q2).

## 7. Tests (`backend/tests/lms/test_journal_*.py`)
- `test_journal_models.py`: ORM update/delete of an event raises `AppendOnlyJournalEventError`; CHECKs (value 1 and 6
  refused, kind, ends_on ≥ starts_on); unique period position. `test_pg_concurrency_journal.py` (PG only): raw
  `UPDATE`/`DELETE` on `journal_mark_events` refused by the trigger, `actor_id → NULL` allowed; two sessions setting
  the same cell concurrently → two events, cache equals the last committed event.
- `test_journal_marks.py`: set → event + cache; same value again → no new event; correction appends and cache
  follows; clear writes NULL; invalid target (other course's item, deleted class lesson, unpublished lesson,
  assignment item) → 404/422; non-student enrollment → 422; cache invariant checked after each step via a helper.
- `test_journal_periods.py`: preset creates four quarters; overlap → 422; removing a period with marks → 409;
  anchor date mapping at the Bishkek midnight boundary (a `due_at` of 2026-11-01T20:30Z is 2 Nov in Bishkek).
- `test_journal_proposal.py`: W only, L only, both with weights 50 and 70, rounding 4.5 → 5 and 3.49 → 3, excused
  and pending works ignored, lesson marks outside the period ignored; confirm stores `proposed_value`; `stale` after
  a new graded work.
- `test_journal_views.py`: works/lessons/progress pagination (cursor across 3 pages of 2, `col_offset` windows,
  `columns_total`), cell shapes match §4, `lessons_view_off` 404, statement count per page ≤ 6
  (`tests/lms/isolation.py`-style counter), progress order (inactive first) stable across pages, `has_mocks`.
- `test_journal_authz.py`: student, test student, guardian, staff of another course, org admin of another org → 403
  on every staff route; student `grades/mine.journal` holds only own marks and only confirmed period marks;
  `test_route_inventory` passes (all routes listed).
- `test_journal_export.py`: CSV streams header + N rows for a 120-student course with roster page 50 (3 pages, the
  roster query runs 3 times); XLSX opens with openpyxl and has the same cells; period filter applied.
- `test_pd_registry.py` passes with the new columns; `test_privacy_export` includes the journal section;
  `test_migrations.py` (PG) upgrade/downgrade 0047 and `alembic check` clean.

## 8. Decisions and flags
- Not an owner change, but new: a mark event with no FK on `target_id`; the per-course `journal_settings` table
  instead of `courses.settings` JSON; `five_point` thresholds 85/70/50 (agent default; editable later as a scheme).
- PDF export deferred to print CSS (design §3 says PDF + XLSX): flag to the owner as a sequencing choice.
- Lesson marks are dated by `marked_on`, not by the lesson (lessons have no date): the period filter is by mark date.
