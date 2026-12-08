# Content protection audit (2026-12-08)

**Status:** built 2026-12-08 (CP-1 deployed; open items in the «CP-1 status» table).

Read-only audit of production (`origin/main` a667fc3; code read on `origin/lms` 1ee2da56). Question: can paid or
owned learning content (question banks and keys, assessment snapshots incl. `ort_main` and diagnostic blocks, lesson
pages, videos, course PDFs, images, Pro modules) reach people who should not have it, or be bulk-scraped cheaply?
Paths are relative to `backend/app/lms/` unless they start with `frontend/`, `core/` or `backend/`. A fix slice follows
this document; nothing was changed here.

## Summary

No critical finding. The authorization model holds: every content read is server-side, from DB state, course-scoped
and enrollment-state aware; answer keys never leave the server before a result is allowed; no export, admin tool or
frontend bundle carries keys; media URLs are short-lived and unguessable. The weak side is **cost**: one account (Pro,
or free where practice is free) can drain a whole practice bank *with keys* in about two hours, and verified accounts
are cheap. Two concrete leaks: the exam-space "next step" returns the URL of a locked Pro video lesson, and diagnostic
keys are shown after submit by design (one account per form).

| Sev | # | Finding | Effort |
|---|---|---|---|
| high | H1 | Practice sets: unlimited attempts + per-item key/explanation + no limit on `/check` → bank with keys in ~2 h | S |
| high | H2 | Verified accounts are cheap (no e-mail alias normalisation, register 120/IP/h) → per-user limits multiply | S |
| medium | M1 | Exam-space `pro` step leaks the locked Pro lesson's URL (YouTube/Vimeo) | S |
| medium | M2 | No daily cap on attempt starts (20/10 min = 2,880/day); content reads have no limiter at all | S |
| medium | M3 | Presigned/token media URLs are bearer links: a video MP4 is downloadable by anyone for 20 min | S |
| medium | M4 | Org-shared banks: any active org member (incl. org admins) reads stems **and keys** across the org tree | S |
| medium | M5 | Pro gating is module-membership only: pages/files outside a *published* module are ungated | M |
| low | L1 | Diagnostic blocks show keys after submit (`show_correct_answers=True`); one account per form harvests them | S |
| low | L2 | Pro inventory enumerable: page titles, file titles+sizes of Pro modules listed to every active student | S |
| low | L3 | Org admin can self-join any org course as teacher → full keys (design A13, audited) | S |
| low | L4 | Exam payload cached on disk (`private, no-cache`); shared-device residue after logout | S |
| low | L5 | `no-store` middleware only for JSON + Authorization; non-JSON routes rely on their own headers | S |
| low | L6 | Workers observability logs URL paths (invite tokens), no content | S |

## 1. Authorization on content reads (verified fine, with exceptions below)

- Every course-scoped read goes `get_authz` → `require_course(ctx, A.CONTENT_READ, course)` (`courses/service.py:85`,
  `core/authz.py:334-348`). `role_for` counts only `Enrollment.state == "active"` (`core/authz.py:156, 302`):
  `requested`/`invited`/`removed`/left students get role `None` → 404. Students read only `published` courses
  (`core/authz.py:86-95`).
- Attempt reads: `load_attempt_bundle` selects `Attempt.user_id == user.id` in one statement (`attempts/engine.py:134-
  147`); `can_access` refuses deleted courses and non-active enrollments (`engine.py:189-192`). Staff attempt reads are
  scoped `Attempt.course_id == course.id` (`attempts/staff_router.py:42-50, 66-68`). Assessments load with
  `Assessment.course_id == course.id` (`engine.py:625-627`, `assessments/router.py:67,73`). Banks/questions/passages
  join `QuestionBank.course_id == course_id` (`content/repository.py:45-53`). Pages, files, announcements, videos,
  module items all filter `course_id == course.id` (`pages/service.py:153`, `course_files/service.py:88`,
  `announcements/service.py:40`, `course_videos/service.py:80`, `modules/service.py:65,75`). No IDOR found.
- IDs are UUID v4 everywhere (`UUIDPKMixin`); no bare question/version read without a course scope
  (`content/policies.py:4-32` all `content.read_admin`).
- Pro gate on READS (not only starts): page body `pages/service.py:243-245`, file download `course_files/service.py:264`,
  video play `course_videos/service.py:276-280`, view/done facts `modules/facts.py:58-64`, outline rows
  `modules/service.py:1121`; all through `modules/gate.py:144-171` → `access.course_gate` (`access/service.py:194-212`),
  recomputed per request (`ends_at > now`, `:125`) so an expired pass locks on the next read. Locked outline rows
  carry no `link`, `video`, `video_file` and no URL fallback title (`modules/service.py:1079-1096`).
- Attempt start: `access.require_start` (`engine.py:719-721`), resume of an untimed paid/practice attempt:
  `access.check_resume` on every read/write (`engine.py:160-164`, `access/service.py:256-278`). A timed paid attempt
  started during a pass finishes after the pass ends (design 7.1); finished attempts' results stay readable.
- Diagnostic blocks never start through the generic route (`engine.py:665-668`) and have no lobby
  (`assessments/router.py:70-73`); their bank never feeds practice (`practice/service.py:251-253`) nor mistakes/saved
  (`progress/service.py:74-84`).
- Flag-off users: the exam-space flag only 404s `/space`, `/path`, `/progress` (`exam_prep/space_flag.py:55-58`); it never
  widens access. Diagnostic flag: 404 when off (`diagnostic/router.py:49`).
- Test students: real staff enrollment required (`student_view/service.py:35-42`), deny-by-default route allow-list
  (`student_view/allowlist.py:64-131`), role `student`; exempt from the paid tier by design (`access/service.py:149-150`),
  which is fine because only course staff can create one.
- Platform admin: no course content via course routes (`core/authz.py:76, 276-277, 310`); `/platform/users/{id}/attempts`
  is metadata only (`platform_admin/schemas.py:121-133`). Org admins: `ORG_ADMIN_ACTIONS` = course/roster/content.read/
  analytics (`core/authz.py:81-82`); statistics items 403 (`statistics/policies.py:6`); but see M4, L3 and the note
  that org admins bypass the module and paid gates on published pages/files (`modules/gate.py:123-124`, staff-like).
- Guardians: courses, released grades, due list, announcements only (`guardian/router.py:76-98`,
  `guardian/service.py:386-392, 414-440`); never attempts, answers, pages or files.

## 2. Answer keys and explanations (verified fine, with L1)

- The student payload is built only from `content_repo.student_question` (`content/repository.py:226-237`), whose
  per-type `_student_view` is allowlist-checked (`content/types/base.py:197-203` raises on an extra key); structured
  ids are `sha256(prefix:text)[:8]` sorted by hash (`types/structured.py:22-23, 53-54`), so ordering/matching views
  leak no order. The cache stores keys server-side only (`assessments/cache.py:8, 63, 253`).
- State/autosave/submit carry no correctness (`attempts/schemas.py:50-58, 62-93`). Review builds the keyed subclass
  only when `results_visible` (final status + policy, `attempts/results.py:48-56`) and `show_correct_answers`
  (`results.py:63-64`, `router.py:165-172`); blank items of lesson checks/diagnostic keep keys hidden
  (`attempts/inline.py:83-87`). Mistakes/saved follow the same rule (`progress/service.py:206-208, 410-412`).
- Forward-only attempts receive one section at a time, later sections 409 (`attempts/router.py:64-80`).
- Practice and inline checks reveal the key only for an item with a stored response (`attempts/practice.py:103-137`);
  lesson checks honour `show_correct_answers` + `after_submit` (`practice.py:33-37`); practice sets always show keys
  (`practice.py:52`, forced by `assessments/builder.py:154`). This is design, but it is the cost problem of H1.
- ORT: `show_correct_answers` defaults false (`assessments/models.py:54`) and `ort/seed.py` never sets it → no ORT
  keys via review. If it is ever switched on, one attempt per account yields a whole snapshot's keys (keep off).
- Staff serializers are explicitly named (`attempts/serializers.py:97-110`) and only reached through
  `attempt.read_all` / `content.read_admin`; assistants hold `content.read_admin` (`core/authz.py:52,69`), intended.
- Statistics `is_correct` + `stem_excerpt` are `content.read_admin` only (`statistics/schemas.py:34-58`,
  `statistics/policies.py:5-6`).
- **L1** Diagnostic: importer sets `show_correct_answers=True, results_policy=after_submit` (`diagnostic/importer.py:
  211-213`), and the design's «Разбор» is the existing `/review` with keys for answered items
  (`diagnostic.md` C.4). Exploit: answer every item «A», submit, read the whole form's keys; the
  retake only opens another form, so the cost is one verified account per form (small bank, see H2). Fix if unwanted:
  `show_correct_answers=False` for `placement = diagnostic` and show per-topic verdicts only. Effort S.

## 3. Media (M3, L4, L5; the rest verified fine)

- Private PDFs: `R2_PRIVATE_BUCKET`, refused when unset (`files/storage.py:274-279`, `files/service.py:304`); presign
  120 s for course files (`course_files/ids.py:12`, `service.py:275`), 300 s for hand-ins/own assets
  (`assignments/files.py:203`, `files/router.py:275`); forced `Content-Disposition`/`Type` (`storage.py:333-338`);
  download CSP `default-src 'none'; sandbox` (`core/security_headers.py:8,30-31`); hand-ins own/staff only, feedback
  only after release (`assignments/files.py:168-190`).
- Videos: private key `priv/{sha}.mp4` (`storage.py:24,31`); `/play` checks active enrollment, visible item, module lock,
  Pro gate (`course_videos/service.py:259-283`), rate-limited (`:260`); the R2 driver never streams through the API
  (`:335-336`). **M3**: the presigned URL lives `LMS_VIDEO_URL_TTL_S` = 1200 s (`core/config.py:219`,
  `course_videos/service.py:297-302`) and the dev stream token binds only `(video_id, exp)` (`course_videos/stream.py:
  37-44`; route policy `public`, `course_videos/policies.py:17`). A paying student relays the URL and anyone downloads
  the full MP4 for 20 min; "no download button" (`lesson-videos.md:4-5`) is UI only. Fix: TTL ~300 s with a refresh on
  `expires_at` from the player; optional visible user-id watermark. Effort S (TTL) / M (refresh).
- Images: public bucket, key `img/{sha256}.webp` (`storage.py:28-31`, `files/images.py:108`), `public, max-age=31536000,
  immutable` (`storage.py:23,305`), `/api/v1/media/{name}` serves `img/` only (`files/media.py:111`); no listing path
  (`files/usage.py:9`). URLs are 256-bit content hashes, not guessable; images of paid stems are low value alone.
  Accepted trade-off (moving paid images to `priv/` + presign would be L and costs R2 class-B ops).
- Cache: API fetches are `cache: "no-store"` with a bearer header (`frontend/src/lib/api.ts:48-52,170`); the service
  worker caches only `/_next/static/*`, shell and `/offline`, never `/api/`, navigations or RSC
  (`frontend/public/sw.js:11-13, 95-121`); OpenNext uses the static-assets cache only, no ISR/KV
  (`frontend/open-next.config.ts:2-11`, `frontend/wrangler.jsonc:10-16`); no `revalidate`/`unstable_cache`/
  `cookies()` in `src/app`; SWR session cache cleared on logout (`frontend/src/lib/auth-context.tsx:7`).
  **L4**: the exam payload is `private, no-cache` + ETag (`attempts/router.py:81`) so it stays in the browser disk
  cache after logout on a shared device (not re-servable through the app without the token). **L5**:
  `SecurityHeadersMiddleware` adds `no-store` only to JSON answers with `Authorization` (`core/security_headers.py:
  19,26-27`); all current non-JSON routes set their own headers (`files/router.py:278,285`, `course_files/service.py:
  280,289-290`, `course_videos/service.py:289,318,326`), a future one could forget.

## 4. Bulk scraping cost (H1, H2, M2)

Cost model (one verified account):
- `ort_main` (fixed items, no `pick`): one attempt = every stem and option of the snapshot, ~7 requests (one per
  section), ~1 min; no keys (§2). `allowed_attempts` 1 by default (`ort/seed.py:494`).
- Practice set over a bank of N with `pick` k (uniform sample without replacement, `attempts/engine.py:591`): forced
  `allowed_attempts=-1, show_correct_answers=True` (`assessments/builder.py:154`); `POST /attempts/{id}/items/{pos}/
  check` returns key + explanation at once and has **no rate limit** (`attempts/policies.py:17-18` = `attempt_owner`,
  `practice.py:103-137`). Coupon collector ≈ N/k·ln N: N=1,000, k=30 → ~230 attempts for 100 % (~100 for 95 %). The
  only limit hit is attempt start 20/10 min (`core/config.py:106`, `core/ratelimit.py:66-68`) → full bank **with keys
  in ~2 h, ~7,600 requests**. Needs Pro in a platform course unless the admin set `practice_free`
  (`access/service.py:85-93`, `access/admin.py:468-483`; default off); Pro has the same limits as free.
- Lessons: `GET /pages/{id}`, `/modules`, `/course-files/{id}/download` have no limiter (`pages/policies.py:9,12`,
  `modules/policies.py:14`, `course_files/policies.py:10,14,21`): N pages = N requests. Pro modules 423/403.
- Inline lesson checks: 5 starts/day per user+quiz, 30 answers/min (`core/config.py:108-109`).
- Accounts: register 120/IP/h (`core/ratelimit.py:154`); e-mail verification mandatory (`backend/app/api/v1/endpoints/
  auth.py:198,361`) but uniqueness is `strip().lower()` only (`auth.py:201`) → Gmail dot/plus aliases give ~100
  verified accounts from one inbox in under an hour; Google OAuth 60 starts/10 min/IP (`ratelimit.py:173`). Each
  account multiplies every per-user limit (**H2**).
- **M2**: starts have no daily cap (2,880/day); content READS (`/content`, `/review`, `/practice-feedback`, pages,
  modules, downloads, assets) have no limiter at all.
- Verified fine: the limiter is DB-backed, shared across workers, survives deploys (`core/ratelimit.py:1-5, 28-36,
  247-302`; IP rules on, `core/config.py:53`); pagination clamps at 100 (`core/pagination.py:55`); `pick_count` ≤ 200
  (`assessments/models.py:200`); forward-only ORT serves one section at a time; autosave bucket is in-process but
  irrelevant to scraping (`attempts/autosave.py:44-66`). No device/session limits, no view accounting (none expected).

Fixes (all $0): **H1** `practice_check_1h` (e.g. 300) via `ratelimit.enforce` in `practice.check_item`; a per-user daily
practice-start cap (e.g. 40) in `engine.start_attempt` when `assessment.is_practice`; consider hiding `explanation`
until submit. **H2** normalise gmail/googlemail (drop dots, strip `+tag`) for the uniqueness check; `register_ip_1h`
→ ~20; add `register_domain_24h`. **M2** second rule `attempt_start_24h` (e.g. 100) at `engine.py:683-692`; one generic
per-user read limit (e.g. 1,200/10 min) in `get_lms_user`, or a Cloudflare rate-limiting rule on `api.bilimspace.org`
(one rule is in the free plan).

## 5. Exports and staff tools (M4, L3; the rest verified fine)

- Personal-data export streams own `attempt_items.response` + position/time only (`privacy/export.py:143-165`,
  `privacy/registry.py:97-98`): no stems, options, keys, snapshots. No bundle/zip/CSV/gradebook/statistics export routes
  exist; `legacy_ort_export` is a one-time conversion table never served (`ort/models.py:1-16`, `backend/app/main.py:93`).
  Analytics org routes are aggregates only (`analytics/org_service.py:1`).
- Exam templates carry structure only (`exam_templates/spec.py`); the import-format sample is placeholder text
  (`exam_templates/import_format.py:120-124`); sandbox/preview manager-only (`exam_templates/policies.py:33-41`).
- Quiz editor copy/move: source and target in the same course (`quiz_editor/bank_ops.py:23-24`); shared-bank copy-from
  needs target `content.manage`, source visible and in the same tree (`organizations/shared_banks.py:154-164`).
- **M4** Organization-shared banks: `GET /org/{org}/shared-banks/{bank}/questions` returns `QuestionStaffOut` with keys
  (`content/shared_banks_router.py:66-81`) to any active member of the tree, teacher or org admin
  (`organizations/shared_banks.py:114-124`; `content/permissions.py:41-56`; `content/router.py:95-106`). A teacher of an
  unrelated course or an org admin ("no answer keys" per A13) reads every shared bank's keys. Cross-org is blocked
  (`shared_banks.py:159-164`). Fix: readers = home-course staff + approved teachers; others copy-only. Effort S.
- **L3** `POST /org/{org}/courses/{course}/join-as-teacher` (`organizations/router.py:92-97`) lets an org admin become
  staff of any course in the org (keys, attempts, statistics). Intended (A13) and audited; owner to re-confirm.

## 6. Frontend (verified fine, L6)

- No `productionBrowserSourceMaps`, no Sentry, no `upload_source_maps` (`frontend/next.config.ts`,
  `frontend/wrangler.jsonc`, `frontend/package.json`). App Router only; the 12 server components under `src/app` call no
  API, so no content enters HTML/RSC payloads; the token is in `localStorage["ort_token"]` (`frontend/src/lib/api.ts:
  48-51`), unreachable server-side.
- Keys reach the client only through `/review` and `/check` responses (`frontend/src/lib/lms/attemptTypes.ts:212-242`,
  `inlineTypes.ts:14-25`); no component renders a key hidden by CSS/JS. `OptionStat.is_correct` feeds only the staff
  `ItemStatsTable`. `frontend/public` holds icons, mascot, landing WebPs (synthetic demo item) and `sw.js`; no question
  data in `src` or `e2e`.
- Backend logs: route template, status, ms, user id only; no bodies or query strings; uvicorn access log off; scrubber
  (`core/request_log.py:66-76`, `core/logging.py:18-22, 51-64`). Sentry off by default, `send_default_pii=False`,
  `before_send` drops request data (`core/sentry.py:11-35`). **L6**: Workers observability on (`frontend/wrangler.jsonc:
  19`) logs URL paths incl. `/invite/[token]`; lower `head_sampling_rate` or accept. `console.warn` of a session error
  object (`frontend/src/lib/auth-context.tsx:221,268`): log `e.message`.

## 7. Other findings

- **M1** `exam_prep/space.py:116-122` (`_step`) builds the locked `pro` step with `link` unchanged; `link.url` is the raw
  `url` item (`space.py:176-178`, `home/service.py:683-687`, fallback title = the URL). Exploit: a free enrolled student
  calls `GET /courses/{exam}/space` (hub too via `_path_steps`, `space.py:210, 468`) and reads the Pro video lesson's
  YouTube/Vimeo URL. The outline strips it (`modules/service.py:1079-1084`); this is an inconsistency. Fix: when
  `locked`, `link=None` and no URL fallback title; test. Effort S.
- **M5** `modules/gate.py:135-141`: a published page/file referenced by no live *published* module item is "ungated"
  (Pro check skipped); `course_files/service.py:256-264`, `pages/service.py:234-245` check `published` + gate only.
  Unpublishing a Pro module, or uploading a paid PDF without placing it, leaves it readable by every active student.
  Fix: in platform courses with a paid module, treat unreferenced pages/files as staff-only, or unpublish targets with
  the module. Effort M.
- **L2** `GET /courses/{id}/pages` and `/course-files` list every published title (+bytes) incl. Pro modules
  (`pages/service.py:211-216`, `course_files/service.py:137-141`); bodies/downloads are gated. Titles only.

## Proposed fix slice (CP-1, all $0)

1. H1 practice limits (`practice_check_1h`, daily practice-start cap) + M2 (`attempt_start_24h`, generic read limit).
2. H2 e-mail alias normalisation, `register_ip_1h` 20, `register_domain_24h`.
3. M1 strip `link`/URL title on locked space steps (+ test).
4. M3 `LMS_VIDEO_URL_TTL_S` 300 + player refresh on `expires_at`.
5. M4 shared-bank reads: keys for home-course staff and approved teachers only.
6. L1 (owner decision) diagnostic `show_correct_answers=False`; L5 default `no-store` for authenticated non-media.
Later / owner: M5 ungated out-of-module content, L3 join-as-teacher confirmation, L4 `no-store` for the exam payload.

## CP-1 status (branch `content-cp1`, 2026-12-08)

| # | Status | What was done |
|---|---|---|
| H1 | done | `/check` 30/min + 600/day per user (`ratelimit.practice_check_limits`); new student attempts 150/day across assessments (`attempt_start_24h`) |
| H2 | done | `users.email_canonical` (migration `0044_email_canonical`, non-unique index); a mailbox holds at most `MAX_ACCOUNTS_PER_MAILBOX` (3) live accounts: register / verify / social sign-up / e-mail change refuse the 4th with `email_mailbox_limit` (an exact duplicate keeps «email taken»); `register_ip_24h` 300 |
| M1 | done | locked space and hub steps carry no link, URL, page id or URL title (`exam_prep/space._step`) |
| M2 | done | daily start cap (above); in-process 300/min per-user content read limit (`core/read_limit.py`) |
| M3 | done | `LMS_VIDEO_URL_TTL_S` 300; the player already refreshes before expiry and on error |
| M4 | done | `/org/.../shared-banks/{bank}/questions\|passages`: course staff + tree teachers only; org admins keep editing (and reading) their own org's shared banks through the course routes (Phase 9, decided 2026-12-08) |
| M5 | done | platform courses: pages/files outside a published item of a published module → 404 for students (home page excepted) |
| L1 | kept | diagnostic keys after submit stay (owner Q9) |
| L3 | kept | org-admin join-as-teacher stays (A13, audited) |
| L5 | done | `no-store` for every authenticated answer without its own policy |
| L2, L4, L6 | open | not in CP-1 |

Production collision count before the migration (read-only):

```sql
WITH p AS (
  SELECT id, split_part(lower(trim(email)), '@', 2) AS dom, split_part(lower(trim(email)), '@', 1) AS loc
  FROM users WHERE deleted_at IS NULL AND NOT is_test_student AND position('@' IN email) > 0
), c AS (
  SELECT id, CASE WHEN dom IN ('gmail.com', 'googlemail.com')
    THEN coalesce(nullif(replace(coalesce(nullif(split_part(loc, '+', 1), ''), loc), '.', ''), ''), loc) || '@gmail.com'
    ELSE coalesce(nullif(split_part(loc, '+', 1), ''), loc) || '@' || dom END AS canon
  FROM p)
SELECT count(*) AS mailboxes_with_several_accounts, coalesce(sum(n), 0) AS accounts_in_them
FROM (SELECT canon, count(*) AS n FROM c GROUP BY canon HAVING count(*) > 1) g;
```
After the migration: `SELECT email_canonical, count(*) FROM users WHERE deleted_at IS NULL GROUP BY 1 HAVING count(*) > 1;`
Existing collisions are left as they are; the cap only refuses a new account once a mailbox holds 3.
