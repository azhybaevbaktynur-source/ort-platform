**Status:** proposed 2026-12-21 (architect; implementation spec for `discussions.md` S1–S6, migration after journal/onboarding).

# Discussions: implementation spec (from `docs/designs/discussions.md` §7–§8)

Status: proposed 2026-12-20 (architect). Module `backend/app/lms/discussions/` (models, access, service, router, policies,
moderation, schemas), frontend `components/lms/discussions/`. Migration `0049_discussions` with
`down_revision = "0048_onboarding"`; if journal/onboarding land in another order the implementer sets `down_revision`
to the real head at merge time (`alembic check` + `tests/test_migrations.py` catch a fork). Off switch
`settings.DISCUSSIONS_ENABLED: bool = True` (`app/core/config.py`): when False every route below returns 404
`discussions_disabled`, `/me/home` omits `discussion_replies`, course `features.discussions=false`.

## 1. Access predicates (one function each, `discussions/access.py`)

Facts used: `attempts(user_id, course_id, status, is_preview, assessment_id)`, final = `status IN ('graded','needs_review')
AND NOT is_preview` (`_FINAL_PG`); `attempt_items(attempt_id, position) PK, question_version_id`; `question_versions.question_id`;
`assessments.results_policy IN ('never','after_submit','after_close')`, `available_until`; `settings.ATTEMPT_GRACE_S`.
`StudentQuestionOut.id` is the question **version** id, so the client addresses a thread by `qv_id`; the server resolves `qv -> question_id` once.

`decide_question(db, ctx, course, question_id, now) -> Decision(allowed, staff, attempt_id|None)`:
1. **Staff pass**: `authz.can(ctx, A.ATTEMPT_READ_ALL, course)` (teacher/assistant of *this* course, org admin where
   authz grants it, platform admin). Staff in another course/org fail here and fall to step 2, which fails too.
2. **Student**, one statement (LIMIT 1, every piece indexed):
```sql
WITH qv AS (SELECT id FROM question_versions WHERE question_id = :q)            -- uq_question_versions_question_version
SELECT a.id FROM attempts a
WHERE a.user_id = :u AND a.course_id = :c AND a.status IN ('graded','needs_review') AND NOT a.is_preview   -- ix_attempts_user_course_final
  AND EXISTS (SELECT 1 FROM attempt_items ai WHERE ai.attempt_id = a.id AND ai.question_version_id IN (SELECT id FROM qv))  -- NEW ix_attempt_items_attempt_qv
  AND EXISTS (SELECT 1 FROM assessments s WHERE s.id = a.assessment_id AND (
        s.results_policy = 'after_submit'
     OR (s.results_policy = 'after_close' AND s.available_until IS NOT NULL AND s.available_until + :grace <= :now
         AND NOT EXISTS (SELECT 1 FROM attempts o WHERE o.assessment_id = s.id AND o.status = 'in_progress' AND NOT o.is_preview
                         AND <not_test_enrollment(o.enrollment_id)>))))                       -- ix_attempts_assessment_id_is_preview_status_submitted_at
  AND NOT EXISTS (SELECT 1 FROM attempts o2 JOIN attempt_items ai2 ON ai2.attempt_id = o2.id
                  WHERE o2.user_id = :u AND o2.status = 'in_progress' AND NOT o2.is_preview
                    AND ai2.question_version_id IN (SELECT id FROM qv))                           -- NEW ix_attempts_user_open (partial)
LIMIT 1
```
   Semantics = `results.results_visible` + `after_close_open` in SQL (a test keeps them in sync). The open-attempt
   exclusion is by `question_id` across *all* courses. `is_practice` attempts count like any other. The decision is
   **never cached** (an attempt start must block at once); read and write share the function. Denied -> 404
   `not_found` (same body as a missing course, so existence leaks nothing).
3. Staff creating a topic with no topic yet: also require one attempt item of this course to contain the question (`ix_attempts_course_final` + the new item index, LIMIT 1).

`decide_item(db, ctx, course, item, now, write)`: item of this course (join `course_modules`), `kind IN
('page','video')`, not deleted. Staff: `can(ctx, A.CONTENT_MANAGE, course)`. Student: active student enrollment
(`ctx.role_for`) for read; **write** also needs `COALESCE(activated_at, created_at) <= now - 24h` (one PK read; 403
`enrollment_too_new`). Gating is not checked (a lesson thread is not a key).

Batch for counts: allowed qv set = (DISTINCT `ai.question_version_id` over the user's final released attempts in the
course, `IN (:qvs)`) minus qv whose `question_id` has an open attempt of the user; 3 statements for <=50 ids.
New indexes (0049): `ix_attempt_items_attempt_qv (attempt_id, question_version_id)`;
`ix_attempts_user_open (user_id) WHERE status='in_progress' AND NOT is_preview` (both dialects, like `_OPEN_PG/_SQLITE`).

## 2. Tables (all PKs uuid, FKs `ondelete=RESTRICT`, timestamps tz-aware)

- `discussion_topics`: `course_id`, `target_kind CHECK IN ('question','item')`, `question_id -> bank_questions` null,
  `item_id -> module_items` null, CHECK `(kind='question' AND question_id NOT NULL AND item_id IS NULL) OR (kind='item'
  AND item_id NOT NULL AND question_id IS NULL)`, `root_count int` (visible roots), `unanswered_count int`,
  `last_post_at`, `created_at`, `updated_at`. Partial unique `uq_dtopics_question (course_id, question_id) WHERE
  question_id IS NOT NULL`, `uq_dtopics_item (course_id, item_id) WHERE item_id IS NOT NULL`; `ix_dtopics_course_last
  (course_id, last_post_at)`. Created on the first post with `INSERT .. ON CONFLICT DO NOTHING` (`index_where`, PG and
  SQLite dialects) then SELECT.
- `discussion_posts`: `topic_id`, `course_id` (denormalised), `parent_id -> discussion_posts` null (null = root
  question; a reply's parent must be a root: service check + test), `author_id -> users`, `is_staff bool` (at write),
  `question_version_id -> question_versions` null (the version the author saw), `body_md text CHECK
  (length(body_md) <= 1000)`, `body_html text` (pages `render()` output), `status CHECK IN
  ('visible','auto_hidden','hidden','deleted')`, `plus_count int`, `reply_count int` (visible replies; root only),
  `accepted_post_id -> discussion_posts` null (root only), `report_weight int`, `hidden_by_id` null, `hidden_at`,
  `hide_reason varchar(16)` null, `author_seen_at` null (root: author last opened replies), `edited_at`, `created_at`,
  `updated_at`. Indexes: `ix_dposts_topic_top (topic_id, plus_count, id) WHERE parent_id IS NULL AND status='visible'`,
  `ix_dposts_topic_new (topic_id, created_at, id) WHERE parent_id IS NULL AND status='visible'`,
  `ix_dposts_parent (parent_id, created_at, id)`, `ix_dposts_course_open (course_id, created_at) WHERE parent_id IS
  NULL AND accepted_post_id IS NULL AND status='visible'` (teacher list), `ix_dposts_author_root (author_id, created_at)
  WHERE parent_id IS NULL` (home), `ix_dposts_author_hidden (author_id, hidden_at) WHERE status='auto_hidden'`
  (auto-mute), `ix_dposts_course_reported (course_id, hidden_at) WHERE status IN ('auto_hidden','hidden')`.
- `discussion_votes`: PK `(post_id, user_id)`, `created_at`. `discussion_reports`: PK `(post_id, reporter_id)`,
  `weight smallint`, `reason CHECK IN ('spam','abuse','answer_key','other')`, `created_at`, `resolved_at`,
  `resolved_by_id`, `resolution CHECK IN ('kept','hidden')` null.
- `discussion_mutes`: `course_id`, `user_id`, `until`, `source CHECK IN ('auto','staff')`, `created_by_id` null,
  `created_at`; `ix_dmutes_course_user_until (course_id, user_id, until)`.
- `expert_badges`: `user_id`, `kind CHECK IN ('platform','course','top_student')`, `course_id` null (CHECK: null iff
  kind='platform'), `granted_by_id`, `granted_at`, `revoked_at`; partial unique `(user_id, kind, course_id) WHERE
  revoked_at IS NULL`; `ix_badges_user_active (user_id) WHERE revoked_at IS NULL`.
- Counters: `UPDATE .. SET x = x + 1` in the vote/post/hide transaction (never read-modify-write); nightly
  `discussions_recount` in `maintenance/tasks.py` recomputes every count.
- Privacy registry: `discussion_posts.body_md/body_html` "about the person" -> `scrub` (to '' + status `deleted`),
  `author_id` keep_tombstone; `discussion_votes`, `discussion_reports` (reporter), `discussion_mutes`, `expert_badges`
  rows of the account -> `delete_row`; `hidden_by_id/resolved_by_id/created_by_id/granted_by_id` -> none;
  `discussion_reports.reason` (enum) in `NOT_PERSONAL`. Export: the account's posts (`exported=True`).

## 3. Endpoints (`/api/v1/courses/{course_id}/discussions`; policy strings for `route_inventory`)

| Method, path | Policy | Notes |
|---|---|---|
| GET `/counts?qv=a,b,..` (<=50) | `course:attempt.read_own` | `{counts: {qv_id: {topic_id, roots, unanswered}}}` only for allowed qv (others omitted, never 0); ETag = sha of body; `Cache-Control: private, max-age=30` |
| GET `/questions/{qv_id}/topic?sort=top\|new&cursor&limit=20` | `course:attempt.read_own` | predicate §1; roots page via `pagination.paginate` (sort_col `plus_count` or `created_at`, id_col `id`); first page per (topic, sort) cached in-process 20 s, invalidated by writes to the topic in that process; ETag = `W/"{topic.updated_at}:{sort}:{viewer_hash}"`, `If-None-Match` -> 304, `private, max-age=20`; viewer bits (`my_vote`, `can_moderate`, `is_me`) from one `IN` query on votes |
| GET `/items/{item_id}/topic?..` | `course:content.read` | lesson twin, `decide_item(write=False)` |
| GET `/posts/{post_id}/replies?cursor&limit=20` | `course:attempt.read_own` | order: accepted, then author has badge, then `created_at`; the topic's predicate is re-checked |
| POST `/questions/{qv_id}/posts`, `/items/{item_id}/posts` `{body_md}` | `course:attempt.read_own+ratelimit` / `course:content.read+ratelimit` | creates the topic if absent; stores `question_version_id=qv`; 201 with the post |
| POST `/posts/{post_id}/replies` `{body_md}` | `..+ratelimit` | parent must be a visible root |
| PATCH `/posts/{post_id}` `{body_md}` / DELETE | `course:attempt.read_own` | author only, edit within 15 min; delete = status `deleted`, body scrubbed, counters decremented |
| PUT / DELETE `/posts/{post_id}/vote` | `..+ratelimit` | root only; PK makes it idempotent (200 both times) |
| POST `/posts/{post_id}/report` `{reason}` | `..+ratelimit` | §5 |
| POST `/posts/{post_id}/seen` | `course:attempt.read_own` | root author only; sets `author_seen_at = now` |
| POST `/posts/{post_id}/accept`, DELETE | `course:discussion.moderate` | reply only; sets `root.accepted_post_id`, `topic.unanswered_count -1/+1`; audited |
| POST `/posts/{post_id}/hide` `{reason}`, `/restore` | `course:discussion.moderate` | audited; restore resets `report_weight=0`, resolves reports `kept` |
| GET `/questions-list?state=unanswered\|all&cursor` | `course:content.manage` | teacher «Вопросы учеников»: roots with target (`qv_id`+question stem or item title+link) |
| GET `/reports?cursor` | `course:content.manage` | auto_hidden/hidden posts with their reports |
| POST `/mutes` `{user_id, days<=30}`, DELETE `/mutes/{user_id}` | `course:content.manage` | audited |
| GET/POST/DELETE `/courses/{c}/expert-badges` | `course:content.manage` | kinds `course`, `top_student`; audited |
| GET/POST/DELETE `/api/v1/platform/expert-badges` | `platform_admin` | kind `platform`; audited |

`course:discussion.moderate` = `can(ctx, A.CONTENT_MANAGE, course)` OR an active `expert_badges` row of kind `platform`,
or `course` for this course; `top_student` never moderates (§8.3). Rate limits (`core/ratelimit.py`):
`discussion_post_10m` 5/600 s, `discussion_post_24h` 40/86400 s (posts+replies+edits), `discussion_react_1h` 60/3600 s
(votes, reports), `discussion_mod_1h` 120/3600 s. Post object: `{id, parent_id, body_html, status, plus_count,
reply_count, accepted_post_id, created_at, edited_at, author: {display, badge, is_me}, my_vote}`; `author_id` only for
moderators (mute). `display` = «Имя Ф.» via a shared `core/names.py:public_short_name` (also for ranking).
Home: `GET /me/home` adds `discussion_replies: {unread, items: [{post_id, course_id, target_kind, href_parts:
{attempt_id, position} | {item_id, module_id}, title, latest_at}]}` (<=5): one query over the user's roots
(`ix_dposts_author_root`) joined to visible replies by others newer than `COALESCE(author_seen_at, root.created_at)`.
Audit actions: `discussion.hide`, `discussion.restore`, `discussion.auto_hide`, `discussion.accept`,
`discussion.unaccept`, `discussion.report`, `discussion.mute`, `discussion.unmute`, `discussion.auto_mute`,
`badge.grant`, `badge.revoke` (+ three labels each under `platformAdmin.auditActions.*`).

## 4. No-leak tests first (`tests/lms/test_discussions_access.py`; S1 at function level, S2 over HTTP)

1. `test_open_attempt_blocks_read_and_write`: final released attempt with Q v1 + open attempt with Q v2 -> topic GET
   404, POST 404, `/counts` omits the qv; submitting the open attempt (released) re-allows.
2. `test_open_attempt_other_course_blocks`: shared-bank Q open in course B blocks the thread in course A.
3. `test_preview_attempt_does_not_count`: a final `is_preview=True` attempt (row built directly) grants nothing.
4. `test_not_final_statuses_denied`: `in_progress`, `submitted`, `void` -> 404; `needs_review`, `graded` -> allowed.
5. `test_after_close_unreleased_denied`: `after_close` before `available_until + grace` -> 404; after it -> allowed;
   after it but another student's attempt still in progress -> 404; a test student's open attempt does not block.
6. `test_results_policy_never_denied`.
7. `test_other_course_denied`: same Q in course B where the user has no attempt -> 404 under course B's URL; course A's
   topic is not reachable through course B's path.
8. `test_ru_ky_twins_separate`: posts under the ru twin are absent from the ky twin's topic and counts.
9. `test_staff_other_course_denied`: teacher of course Y (other org) -> 404 on course X; course X assistant allowed;
   org admin per authz; platform admin allowed.
10. `test_counts_only_allowed_qvs`: 50 ids mixing own, foreign, unknown and open-attempt qvs -> only the allowed keys;
    hidden/deleted posts not counted; body identical for allowed-empty and foreign (omitted).
11. `test_predicate_matches_results_visible`: for a matrix of policy x status x preview, the SQL decision equals
    `results.results_visible` (keeps the two in sync).
12. `test_lesson_enrolment_rules`: new student reads but cannot post before 24 h (`enrollment_too_new`), posts after;
    removed/requested enrollment 404; item of another course 404; staff may post at once.
13. `test_student_payload_has_no_internal_codes` (contract 3.1); `test_off_switch` (404 everywhere, home omits the block).

## 5. Moderation rules (code-level, `discussions/moderation.py`)

- Body: strip, 1..1000 chars; 422 `links_not_allowed` if the Markdown contains `http://`, `https://`, `www.`, `](`,
  `<a`, or the rendered HTML contains `<a `; 422 `images_not_allowed` on `![` or `<img`; then `pages.render.render()`
  (math `$..$` preserved); store md + html.
- Muted (`discussion_mutes` row for course+user, `until > now`): every write -> 403 `muted` (`until` in details).
- Report weight: reporter has an active badge (`platform`, or `course` in this course) or is staff -> 3, else 1;
  the author cannot report own post (409); duplicate report -> 200 idempotent. In one transaction: INSERT report,
  `UPDATE posts SET report_weight = report_weight + :w WHERE id=:p RETURNING report_weight`; if `>= 3` then
  `UPDATE .. SET status='auto_hidden', hidden_at=now, hide_reason='reports' WHERE id=:p AND status='visible'`
  (rowcount 1 -> decrement topic/root counters, audit `discussion.auto_hide`).
- Auto-mute: after an auto-hide, `COUNT(*) FROM discussion_posts WHERE author_id=:a AND status='auto_hidden' AND
  hidden_at >= now - 30d` `>= 3` and no active mute -> insert mute `until = now + 7d, source='auto'`, audit.
- Staff/expert hide: status `hidden`, counters decremented; restore: `visible`, `report_weight=0`, reports resolved
  `kept`, counters incremented. Accept: only a visible reply of a visible root; one accepted reply per root.
- Hidden/auto-hidden/deleted posts are excluded from every student list and count; the author sees own hidden post
  with status; moderators see them in `/reports`. All of the above call `audit.record` (`discussion_post`|`user`).

## 6. Slices

- **S1 backend core**: migration 0049 (+ the two attempt indexes), models, config flag, `access.py` (§1) with tests
  §4 1–12 at function level, privacy registry entries + registry tests, audit actions + labels, `pg_concurrency`
  test for topic creation race (two first posts -> one topic) and 20 parallel votes -> `plus_count == 20`.
- **S2 question threads API**: routes of §3 for questions (counts, topic, replies, post, reply, edit, delete, vote,
  seen), rate limits, ETag/cache, `maintenance` recount task, `/me/home.discussion_replies`; §4 tests over HTTP,
  pagination, ETag 304, rate-limit 429, home unread/seen tests, off-switch test.
- **S3 lessons and moderation**: `decide_item`, item routes, report/auto-hide/auto-mute/hide/restore/accept/mute,
  teacher `questions-list` and `reports`; tests for §5 (weights, idempotency, author self-report, counters after hide,
  auto-mute at the 3rd hide, mute expiry, accept roles).
- **S4 badges**: `expert_badges` routes (platform + course), `course:discussion.moderate`, badge in `author`, admin
  and course-staff pages (list, grant, revoke); tests: top_student cannot moderate, revoked badge loses power.
- **S5 frontend** (§7): `DiscussionBlock`, `useDiscussionCounts`, lesson block, teacher «Вопросы учеников», home line,
  badge chips, en/ky/ru strings + parity, tsc, UX check 375/1440/1920 ru.
- **S6 operations**: Neon backup branch, deploy, production journey (test account, 375/1440), live counts (contract
  7.1: «тем: N, постов: M, скрытых: K»), design status -> built, `PRODUCT_DECISIONS.md`, handoff.

## 7. Frontend placement

- `ReviewItemCard` gets one optional prop `discussion?: { courseId: string; count?: { roots: number; unanswered: boolean } | null }`
  and renders `<DiscussionBlock courseId qvId={q.id} viewer={viewer} ...>` as the **last footer element** of the
  `<article>` (after `{children}`); no new player, no new tab. Callers pass it: `MistakesList`, `SavedPage` tabs
  (`ExamReview` -> `ReviewTabs`), `StudentResult`, `StaffAttemptDetail` (viewer staff -> moderation controls).
  `useDiscussionCounts(courseId, qvIds)` fires one `GET /counts` per rendered page (<=50 ids, 30 s client cache);
  a qv missing from the answer renders no block at all (access denied); `features.discussions=false` renders nothing.
- Block: collapsed `<details>` with summary «Обсуждение» (count 0) or «Обсуждение · N»; expanding loads
  `GET /topic?sort=top`, shows roots (badge chip «Преподаватель» / «Эксперт BilimSpace» / «Эксперт курса» /
  «Лучший ученик», «+1» toggle, «Ответы · N» expanding replies, «Пожаловаться» in a kebab), and a composer (textarea,
  placeholder «Ваш вопрос…», «Отправить»). Helper-text rule: no explanatory sentence; limits appear only as validation
  errors (`links_not_allowed`, `muted` with the date, 429 with retry). Names «Имя Ф.».
- Lesson page: the same `DiscussionBlock` with `itemId` under the lesson body (`#discussion` anchor). `/home`
  (`StudentHub`, SideSection `home-todo` «К выполнению»): first row «Вам ответили · N» when `unread > 0`,
  linking to `/{lang}/courses/{course_id}/attempts/{attempt_id}/result?discussion=open#item-{position}` (question) or
  the lesson page `#discussion` (item); the block opens itself on `?discussion=open` and calls `/seen`. Hidden when 0
  (contract 5.2). Strings: `discussions.*`, `home.hub.replied`, audit labels, in all three dictionaries.
