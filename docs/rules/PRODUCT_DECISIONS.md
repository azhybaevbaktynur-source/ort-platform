# Product decisions (owner answers, 2026-10-21)

Source: answers to the 15 open questions in `../archive/2026-10-22_PROJECT_UNDERSTANDING.md` §8. The Canvas documents in `docs/` are drafts; nothing in them is binding. Real goals first, flexible design.

**Goal**: a flexible, safe, Canvas-style LMS where teachers have their own students, build and restructure their own courses, and own their own questions. ORT (exam, scoring, ky/ru) must keep working, as just one kind of course.

| Topic | Decision |
|---|---|
| Teachers | **Superseded 2026-10-22**: see "Decisions 2026-10-22 (teachers)" below. Originally: self sign-up, a sign-up is a teacher. Roles stay per enrollment. |
| The 12k questions | Not important. ORT becomes a course a teacher creates (upload ORT questions) and can make visible to everyone. No platform-owned bank required. |
| Sharing questions between teachers | **Superseded 2026-10-24**: shared question banks per organization (Phase 9). Originally: later. |
| Sections / cohorts | None. One course = one group of students. |
| Schools / Accounts (B2B) | **Superseded 2026-10-24**: organizations from Phase 6 (see "Owner decisions 2026-10-24"). Originally: not near term. |
| Grading | Flexible per course/test. Not ORT-only. ORT scaling is one grading scheme among others. |
| Existing users and data | Testers only. May be deleted. Nothing to migrate. |
| Deleting content | Sophisticated: soft delete, history kept. |
| Images | Currently lost on restart (ephemeral disk). Persistent storage must be built. |
| Privacy of minors | Probably add consent later. Design with it in mind. |
| Languages | Three: English, Russian, Kyrgyz. The teacher controls which languages a course uses. |
| Access | Students sign in, browse and enroll in courses, possibly through an enrollment form the teacher creates. Not admin-granted PINs. |
| Hard-coded admin email | Removed (done). |
| Production access | Read access to Render/Neon granted for measuring. (Extended 2026-10-22: see "agent workflow" A below.) |
| Order of work | Security/integrity fixes first (done on `fix/security-integrity`), then architecture design, then storage/DB changes. |
| Scale | Target about 6,000 students active at the same time (added 2026-10-22). Hosting (Vercel/Render/Neon) must be verified against this. |

## Decisions 2026-10-22 (hosting and deploy)

| Topic | Decision |
|---|---|
| Security branch | Merged to `main` and deployed (`ca48b1f`) on 2026-10-22; Neon backup branch `backup-2026-10-22-before-security-deploy` taken first. |
| D1-D18 | Owner has not replied per item; recommended defaults stand until changed (D4 stays open until the capacity review). |
| Budget | Owner is cost-sensitive: target about $30/month at most. A VPS plus Neon was rejected as more expensive than the current three vendors. |
| Hosting | Keep Vercel + Render + Neon for now. Render is on the **Free** plan (sleeps, ~0.1 CPU, 1 worker) and must be upgraded before launch. Scale Render up only for exam windows (billed per second). A VPS for the API is the fallback if the load test shows daily heavy load. |
| Domain | None yet; added after the LMS is finished. |
| Scale | 6,000 concurrent target and "plan for more later" confirmed. |

## Decisions 2026-10-22 (teachers)

| Topic | Decision |
|---|---|
| Who can create courses | **Partly superseded 2026-10-24** (see below): teachers now arrive by invitation from an org admin or platform admin; the request flow stays only for independent teachers; course creation is an organization setting. Original (2026-10-22): only admin-approved teachers; everyone who signs up is a student; a user may request teacher access; a platform admin approves or rejects it. Revocable. |
| Age (D5) | Not a problem for course creation, because an admin verifies every teacher first. Student minimum age and consent wording are deferred. |
| D2 (domain/CDN) and D5 (age/consent) | Postponed until the overall build is finished and a domain exists. |
| Platform admin | Approves teacher requests (and does support/moderation). Role is read from the database on every request. |
| Admin area | A platform admin page: teacher requests, users, course moderation, audit log. |
| First admin | The owner's existing account (already `admin` in production). Set via `make_admin.py`, never hard-coded. |

## Decisions 2026-10-22 (agent workflow)

| Topic | Decision |
|---|---|
| A. Autonomy | The agent may commit, push any branch, merge into `lms` and `main`, and deploy without asking. Guardrails: (1) before any merge to `main` touching models/migrations/DB files, create a Neon backup branch (Neon MCP, project `noisy-sound-20763725`); (2) after each deploy, check `https://ort-platform-w77q.onrender.com/health` shows the new commit, else revert and redeploy; (3) never force-push `main`; (4) only these need the owner's explicit OK: Phase 5 cutover, deleting/wiping Neon data, spending money (plan upgrades, paid services), anything needing a password/secret from the owner. Otherwise the agent does not ask: it takes the documented default or safest reasonable choice and records it here. |
| B. Models (revised 2026-10-22) | Main session on **Fable**, orchestrator only: plans each phase, splits it into slices, writes precise briefs, reviews every diff, runs the full gates, commits/pushes/merges/deploys; keeps its own reading and typing minimal. If Fable is not available in `/model`, the main session runs on **Opus** with the same rules. Subagents: `architect` (**Opus**) for hard design and review (authz, attempt engine, grading, gating, concurrency, security, phase design drafts); `implementer` (**Sonnet**) for bulk implementation from briefs (goal, exact files, schema/API shape, tests that must pass), independent slices in parallel; `helper` (**Haiku**) for mechanical edits. No subagents for single-file lookups. |
| B2. Models (second revision, 2026-10-22; replaces the subagent part of B) | No Haiku; `helper` agent deleted, mechanical edits go to `implementer` on Sonnet. Defaults: `implementer` = **Opus**, `architect` = **Fable**. Per-task model via the Agent tool's `model` parameter: **sonnet** for simple, well-specified work (straightforward CRUD, tests from a clear spec, UI following an existing pattern, i18n keys, renames); **opus** (default for real code: services, endpoints, migrations, attempt engine, grading, gating, concurrency); **fable** only for the hardest problems (architect design/review of authz, attempt engine, grading and concurrency; the final security review of each phase; any task where opus failed or got stuck once). Escalate on failure sonnet → opus → fable; never retry a failed task on the same model. No Haiku. Main-session rule unchanged. |
| C. Render MCP | May return "unauthorized"; not a blocker. Use `/health` and git (Render auto-deploys from `main`). |
| D. Load test | Still must run before Phase 3, on free resources (a Neon branch + local or free-tier backend). If a meaningful test needs a paid service, write down what was tested and ask the owner only for that spending decision. |
| E. `AGENTS.md` | Describes the old platform; its §6 commands and §7 hard rules still apply. Current plan and rules: `../state/HANDOFF_NEXT_AGENT.md`. |
| Production access | Supersedes "read access only" above: write access within rule A. |
## Decisions 2026-10-22 (Phase 0, agent defaults)

| Topic | Decision |
|---|---|
| Migrations on the Free plan | Render Free has no pre-deploy hook, so Alembic runs at app startup (Postgres only), in one transaction under `pg_advisory_xact_lock`. Production Neon is stamped `0001_baseline` on first start. Move to a pre-deploy command when Render is upgraded (D4). |
| Phase 0 to `main` | Phase 0 has no user-visible LMS features but contains hardening and the Alembic stamp, so it is merged to `main` too (after a Neon backup branch). Phases 1–4 stay on `lms` until the Phase 5 cutover, per the plan's strangler strategy. |
| Postgres driver | URLs are pinned to `postgresql+psycopg2://` (SQLAlchemy 2.1 defaults to psycopg 3). |
| English in old pages | Old pages keep their inline ky/ru strings; English shows the non-ky branch until the cutover deletes them. Language buttons show endonyms (Кыргызча, Русский, English). |
| Upload limits | Images only (PNG/JPEG/GIF/WEBP by content), 5 MiB cap, 400 for invalid content, 413 for oversize. |

## Decisions 2026-10-22 (Phase 1, agent defaults)

The full list is P1-1 … P1-23 in `docs/archive/2026-10-22_PHASE_1_DESIGN.md` §1. Highlights:

| Topic | Decision |
|---|---|
| Join code | 8 characters, no look-alikes (31-symbol alphabet), shown as `ABCD-EFGH`; works only while published, mode `invite_code`, not deleted. Every join failure returns the same 404. |
| Enrollment modes | Phase 1 supports `invite_code` and `closed`; `open` and form modes come with the catalog (Phase 7). |
| Class limit | Counts active students only. |
| Roster privacy | Students see only staff names; never other students or emails. |
| Owner powers | Only the owner deletes, restores, transfers ownership, or adds/removes/demotes teachers. Owner restores only courses they deleted themselves; an admin takedown is restored only by an admin (security review). |
| Teacher revoke | Blocks new courses and receiving ownership; existing courses stay manageable (P1-10). Admin can moderate them. |
| Platform admin | Script-only grant (`make_admin.py`); all admin power goes through audited `/api/v1/platform/*`; no bypass inside `/courses`. |
| Rate limits | DB-backed fixed windows, own small connection pool. Per-user join limits enforced; the per-IP rule is **log-only** (`RATE_LIMIT_IP_ENFORCE=False`) until the real Vercel→Render `X-Forwarded-For` chain is verified. |
| Add staff | Every miss returns the same `user_not_found` (no email enumeration). Invite-accept for staff is a Phase 7 candidate. |
| Errors | New endpoints (incl. request validation) use `{"error":{code,message,details}}`; old endpoints keep `detail`. |

## Decisions 2026-10-22 (Phase 2, agent defaults)

Full list: P2-* in `docs/archive/2026-10-22_PHASE_2_DESIGN.md` §1. Highlights and review outcomes:

| Topic | Decision |
|---|---|
| Image storage | Driver setting `LMS_STORAGE_DRIVER=local|db|r2`. Production uses `db` (Postgres `asset_blobs`) until the owner provides Cloudflare R2 keys; `scripts/copy_blobs.py` moves blobs later. Global db cap 300 MiB, 200 MiB per user. |
| Image URLs | Content-hashed `/api/v1/media/{sha}.webp`, immutable cache headers; built at read time, never stored. |
| Image processing | PNG/JPEG/GIF/WEBP by content only, no SVG; ≤ 12 MP (lowered from 40 MP after a memory review: Render Free has 512 MB), downscaled to 1600 px, re-encoded to WebP (lossless for PNG/GIF), EXIF stripped; one encode at a time per process. |
| Private files | Content may reference only public assets. Private files need a separate R2 bucket (`R2_PRIVATE_BUCKET`); never stored in the public bucket. |
| Quota | Deleting an asset does not free quota (blobs are kept for history). |
| Versioning | Every content edit creates an immutable version; stale saves get 409; revert creates a new version; metadata (topic, section, position, tags) is not versioned. |
| Delete | Soft delete; versions used by quizzes/attempts keep working; a passage in use cannot be deleted. |
| Import scope (P2-17) | `source_ref` is unique per bank and one bank per source per course (plan said "per owner"; changed so re-importing into a second course never touches the first). |
| External images (P2-21) | Import rejects `http(s)` and `/uploads` image URLs (no hotlinking/SSRF). |
| Import conflicts | A question edited by a teacher since its last import is skipped with a warning unless "overwrite" is chosen; deleted matches are skipped; questions missing from a new bundle are kept. Re-import never changes tags. |
| Import safety | One import at a time per process (409 `import_busy`); a failed import stores no images; orphan blobs older than 1 h are swept; uploads need `Content-Length`. |

## Decisions 2026-10-22 (Phase 3, agent defaults)

Full list: P3-1 … P3-30 in `docs/archive/2026-10-22_PHASE_3_DESIGN.md` §1. Highlights and review outcomes:

| Topic | Decision |
|---|---|
| Publishing | Publish freezes every item to question/passage version ids per language (immutable snapshot). Republish makes a new version only if the snapshot changed; in-flight attempts keep their version; publishing over existing attempts needs a confirm (D9). |
| Timing | Server-owned deadlines with per-section deadlines and a 45 s grace (D8). Forward-only sections: the next section starts at the old deadline. |
| Exam integrity | Forward-only exams (ORT) deliver content one section at a time; students cannot read later sections early. Content responses are revalidated on every load (`no-cache` + ETag), never replayed from the browser cache. |
| Autosave | One conditional single-row UPDATE per answer, up to 20 answers per request, ordered by client time; nothing is saved after grading. Pending answers in the browser are keyed per user and cleared on logout. |
| Submit | One-shot: exactly one request grades. Submit locks the attempt and then all items in order (prevents a deadlock with autosave found in review). |
| Submit outcome (B2) | `SubmitOut` reports every answer in the submit body: `saved` (positions stored) and `rejected` (`position` + `reason`; reasons are the autosave codes plus `deadline` and `already_submitted`). A submit processed after deadline + 45 s grace rejects all body answers as `deadline` (autosaved answers are still graded). A repeat submit reports body answers identical to the stored value as saved, others as `already_submitted` (`deadline` if the attempt was finalized by timeout/sweep, `attempt_closed` if the course closed). In the last 60 s before a deadline the player sends each change at once and re-sends anything unsaved every 5 s; the result page shows a dismissible notice with the count of unsaved answers per reason. |
| Results policy | `never` / `after_submit` / `after_close`. `after_close` releases answers only after the end time plus grace and when no student is still writing; it requires an end date. |
| Robustness | Malformed answers score 0 instead of failing grading; the expiry sweep skips attempts that failed recently; request bodies are size-capped (256 KiB attempts, 1 MiB elsewhere, uploads/imports their own limits). |
| Capacity | One database connection per request (fixed the load-test pool starvation). Load-test findings and plan sizing: `docs/archive/2026-10-22_LOAD_TEST_PRE_PHASE3.md`, `docs/archive/2026-10-23_PHASE_3_LOADTEST.md`. A national exam needs a paid Render plan for the exam window and more Neon storage (owner decision; nothing bought). |
| Admission cap (B1) | Each API process admits at most N requests at a time (`LMS_ADMISSION_LIMIT`, 0 = auto: min(thread tokens, `DB_POOL_SIZE` + `DB_MAX_OVERFLOW`), minus 1 off Postgres where the sweep shares the app pool). The rest wait in the event loop without a thread or connection; after `LMS_ADMISSION_WAIT_SECONDS` (default 20) they get 503 `server_busy` with `Retry-After: 2` and `details.retry_after_seconds`, which the attempt client retries. `/health`, `/uploads`, CORS preflights are not gated. N is logged at startup. Fixes the pool/threadpool deadlock under overload. |
| Exam-window plan (owner, 2026-10-23) | Deferred: the owner has the Render plan estimates (`2026-10-23_PHASE_3_LOADTEST.md` §7; 6,000 students ≈ 4 CPUs) and will choose the plan before the first large exam. Until then Render stays on Free. |

## Decisions 2026-10-23 (Phase 4, agent defaults)

Full list: P4-1 … in `docs/archive/2026-10-23_PHASE_4_DESIGN.md` §1. Resolved during the build:

| Topic | Decision |
|---|---|
| ORT parity | System ORT schemes reproduce the old scoring exactly (every N 1–200, every raw): scaled score, percentile, golden certificate. Percentile at/below the scale minimum gets the block minimum, at/above the maximum gets the block maximum; clamp before rounding. |
| Scheme rules | Bands, pass/fail and pass thresholds compare the percent rounded like the displayed value. Points never show more than `possible`. Lookup: fractional raw maps to the row with the largest `raw_from` ≤ raw; gaps up to 1 point allowed, overlaps refused. Param numbers within ±100,000; curve exponents in (0, 10]; percentile decimals 0 or 1; preview ≤ 1,001 raws. |
| Scheme library | Deleted schemes are hidden (restore only by the owner); a teacher check and a write rate limit apply to every scheme write. |
| Course grading | `grading_changed_at` moves only when a grading value really changes. Course grading PUT is a full replace. Category delete is soft and refused while a live assessment uses it. GET warns about uncategorized assessments and all-zero weights (weighted mode). |
| Body caps | 64 KiB on course grading settings, categories and submission edits; scheme versions (lookup tables up to 1,000 rows) and grade release (up to 5,000 ids) keep the global 1 MiB cap. |
| Seeding | System schemes are seeded idempotently at startup; a seeding failure is logged, not fatal. |
| Assistants | Assistants can override, excuse, void, release and regrade (they inherit grade management; only roster, publish, delete and transfer stay teacher-only). |
| Removed students | Their submissions and totals are kept but hidden from the gradebook (active roster only); re-adding the student shows them again. |
| Unrelease | Refused (409 `grade_release_auto`) when the assessment releases grades automatically; switch it to manual first. |
| Late policy | Changing the course late policy marks late submissions for regrade; scheme and total-mode edits do not (totals are computed on read). |
| Stale grades | One definition shared by the gradebook "out of date" count and regrade: other scheme version, grading settings changed after computing, late policy changed (late ones only), or an attempt grade missing/old. |
| Everything voided | A submission whose attempts are all voided has state `no_attempts` (shown as pending to the student, ignored in totals). |
| Deleted assessments | Grade detail stays readable for staff; grade changes on a deleted assessment return 404. |
| Integrity | Grade events are append-only and scheme versions immutable, enforced by the ORM and by PostgreSQL triggers. Existing graded attempts get submissions when 0005 runs. |

## Owner decisions 2026-10-23 (after Phase 4)

| Topic | Decision |
|---|---|
| Phase 5 cutover | Approved by the owner. Neon backup branch first. |
| R2 storage | Owner set the R2 vars in Render and `backend/.env` (buckets `ort-uploads` public, `ort-private` private; `LMS_STORAGE_DRIVER=r2`). Verify a real upload/read at cutover. Tests never use R2 (forced `db` driver, blank keys). |
| Test safety | Tests refuse `backend/test.db`, `backend/data/` and non-local databases (`tests/dev_data_guard.py`). Dev `test.db` reseeded from the sample CSVs. |
| Neon branches | `loadtest-2026-10-22` deleted. `backup-2026-10-22-before-phase0-alembic` kept until one week after a stable Phase 5, then deleted. |
| Brevo key | Never committed (checked all refs). Owner rotates it later; `.env.example` holds a placeholder. |
| Render plan | Chosen by the owner before the first real exam. |
| R2 free tier (owner req. 8) | R2 stays in the free tier, enforced by the app: stored-bytes tracking (admin warning at 8 GB, uploads refused at 9.5 GB), images max 2 MB, other files max 10 MB, WebP + SHA-256 dedup, immutable 1-year caching of content-addressed public images served from R2 (not the backend), no list operations in request paths, Standard class only, admin monthly usage estimate, free-tier exam count in `../archive/2026-10-23_CAPACITY_REVIEW.md`. Built in Phase 5. Anything exceeding the free tier needs the owner's OK. |
| R2 public URL | No domain purchase now: public images use the r2.dev address. Before the first large exam, switch to a custom domain the owner buys after launch (r2.dev is rate-limited). |

## Decisions 2026-10-23 (Phase 5, agent defaults; full table in `../archive/2026-10-23_PHASE_5_DESIGN.md`)

| Id | Decision as applied |
|---|---|
| P5-1 | No wipe: `users` rows kept; one revision drops old tables and columns; the `role='admin'` owner becomes platform admin + approved teacher before `role` is dropped. Old attempts and access rows are dropped. |
| P5-2 | Conversion = export inside revision 0006 (`legacy_ort_export`), import at startup by `ensure_ort_courses()` through the existing Phase 2 importer and Phase 3 builder; idempotent. Questions in no exam set are exported too, one `legacy_unassigned_<lang>` practice_bank row per language (bank only). |
| P5-3 | Missing `/uploads` images are dropped; the question is kept, tagged `missing_image`, counted and logged. |
| P5-4 | One platform course per language ("ORT (Kyrgyz)", "ORT (Russian)"), fixed ids, published, catalog, open enrollment. Production ky course starts empty; dev/test seed samples. |
| P5-5 | Minimal catalog and one-click join now (`GET /catalog/courses`, `POST /courses/{id}/join`); Phase 7 extends. |
| P5-6 | Demo teacher with unusable password hash and disabled flag; every platform admin is co-teacher of both ORT courses. As applied: the seed adds the admin enrollment only when the admin has no enrollment row in that course; an existing row is never revived, so an admin who left or was removed stays out. |
| P5-7 | `exam_set` becomes `ort_main`/`ort_subject` assessment (section times from the old sections, attempts kept, highest score, results after submit); PIN dropped; `practice_bank` sets become banks only. |
| P5-8 | Revision 0006 downgrade raises; rollback = Neon backup branch + previous `main` commit. |
| P5-9 | Mock tokens, `MOCK_USERS`, Firebase fallback and header-less dev user removed; tests mint real JWTs. |
| P5-10 | Old user columns `role, target_score, exams_taken, current_score, starting_score` dropped. |
| P5-11 | R2 guard counts bytes ever written; warn/refuse thresholds below; images 2 MiB, PDF-only files 10 MB (private bucket, owner download); Class B reads estimated at read time. |
| P5-12 | R2 smoke check: admin button in `/[lang]/admin/storage` and CLI (put, head, public read, delete of a 1-px WebP). |
| P5-13 | Brief deploy overlap (old instance vs migrated DB) accepted; tester traffic only. |

Accepted deviations from the design:
- `legacy_ort_export.exam_set_id` is `String(200)`.
- The ORT seed lock is `pg_try_advisory_xact_lock` on a separate connection that holds its transaction (not a session lock, because of Neon's pooler).
- 0006's users batch has no `naming_convention`; reflection keeps names and tests assert them.
- Demo teacher login answers 401 (unusable hash); disabled accounts get no reset token and reset is refused (forgot/reset check `disabled_at`).
- The catalog requires `published_at IS NOT NULL`; catalog/join route policies live in `app/lms/enrollments/policies.py`.
- Storage limits are decimal: warn 8,000,000,000 bytes, refuse 9,500,000,000 bytes (9.5 GiB would be about 10.2 GB, above the free tier).
- `image_validation.py` moved into `app/lms/files/`; `attempts/bodycap.py` exempts the `files` upload route (it streams its own 10 MiB cap); the smoke audit row uses `target_type='user'`.
- Production has no Kyrgyz questions: "ORT (Kyrgyz)" stays empty until a ky bundle is imported (owner informed).
- Post-cutover fix: `NEXT_PUBLIC_API_URL` on Vercel is the bare Render origin, so every client now normalizes it once (`frontend/src/lib/apiBase.ts`, appends `/api/v1` like `next.config.ts`). A 401 on `/me/lms` (expired or pre-cutover token) signs out and goes to login. The LMS header shows role-aware links (admin, create course, grading schemes, become teacher), the account name and sign out; a missing course shows a friendly "course not found" page.

## Owner decisions 2026-10-24 (answers to `docs/archive/2026-10-24_DISCUSSION.md`, planning rules)

Source: the owner's written answers of 2026-10-24 (verbatim copy kept by the orchestrator). The owner says these ideas are not final: where the agents see a simpler, cheaper or safer option, it goes into "Alternatives to discuss" (`../archive/2026-11-12_IMPLEMENTATION_PLAN.md`, end of file, and the Phase 6 design), never silently applied; the owner decides. Order of work: review the whole plan (done in this update), then UX guidelines and audit, then the Phase 6 design, then stop for the owner's review. No feature code before that review.

### A. ORT must not change (hard rule for every phase), superseded 2026-11-12

> **Superseded** by the owner's rule of 2026-11-12 (section "Owner rule 2026-11-12: ORT exam rules fixed, ORT is a normal course" at the end of this file). Only the exam rules, scoring and import format below stay fixed; the interface parts no longer apply.

| Topic | Decision |
|---|---|
| ORT experience | Kept exactly as it is now: exam player (comparison card, line-numbered passages, LaTeX, section timers, forward-only sections, palette, flags, autosave), ORT question bank and exam management, ORT CSV and zip bundle import (same files, same screens, same results), ORT scoring and result view (scaled scores, percentiles, section breakdown, golden certificate). |
| Course templates | A general "course template" feature; ORT is its first template. A template covers the whole course: structure and default banks, importer profile, question types and passage options, ready-made exams with section structure, timing and navigation rules, grading scheme, result view. The existing ORT code stays as it is and becomes part of the ORT template; the database records only which template a course uses and its settings. ORT logic is **not** rewritten into generic settings or simplified. General courses get general versions; new exam types reuse general pieces and get new code only for truly new formats. No ORT-specific checks spread through the code. |
| Locked templates | A template can be locked; courses using it cannot change the exam structure. A teacher in an ORT course sees the same upload, bank, exam and result screens as today. |
| ORT template permission | Granted only by platform admins to selected organizations or teachers; other teachers do not see it. (Per-teacher grants: Alternatives A1.) |
| Proof every phase | The same CSV/zip files import identically; ORT exams look and behave the same (end-to-end tests plus screenshot comparisons of the exam player); ORT scores match. Written into the plan's definition of done as the ORT parity gate. |

### B. Accounts and organizations: institutional Canvas, not Free for Teacher

| Topic | Decision |
|---|---|
| Q1/Q2 sign-up | Students sign up themselves (join code or open catalog). Teachers do not pick "teacher" at sign-up; they come in by invitation from an org admin or a platform admin. Independent teachers may apply to the platform admin: the current request flow is kept only for that. (Replaces the 2026-10-22 "request teacher access" default and DISCUSSION option B.) |
| Q3 co-teachers | Course owners add co-teachers and assistants to their own course themselves. |
| Q4 organizations | Phase 6 builds only the foundation: `organizations` table, every course and bank belongs to an organization, `org_admin` role, a small org admin area (teachers: invite/remove; courses list). Start with one organization the owner owns holding both ORT courses, plus a default organization for independent teachers. Nullable `parent_id` for later departments; no tree management, roster CSV import or org settings beyond "teachers can create courses" (off by default) in Phase 6. |
| Platform admin area | Manages organizations: create, edit, suspend; assign and remove org admins; see each organization's teachers, courses and usage; grant or remove course templates such as ORT. |
| Four areas | Platform admin (owner), organization admin, teaching, student. (Implemented as navigation; per-course roles stay the authority: Alternatives A8.) |
| Institutional exam features | For the exam-related phases: shared question banks per organization (Phase 9), availability windows (exist), access codes (Phase 7), per-student accommodations with extra time and extra attempts (Phase 7), quiz statistics (Phase 10). |

### C. Other answers

| Topic | Decision |
|---|---|
| Q5 platform name | Not decided. A placeholder in i18n so the final name is a one-line change. |
| Q6 phase order | The new order is accepted, with the organization foundation inside Phase 6: 6 organizations foundation + course templates + sign-up/invite flows + design system + student home; 7 assignments + general gradebook; 8 course structure (modules, pages, files, announcements, gating); 9 organizations completion + enrollment forms/invitations; 10 practice, analytics, quiz statistics, student tools; 11 privacy (observer/parent with consent), hardening, launch. |
| Q7 submission types | None (manual grade), text, file (PDF/image). Media and links later. |
| Q8 announcements/discussions | Announcements yes (Phase 8). Discussions later. |
| Q9 parents | Observer accounts with Phase 11 privacy, tied to under-14 consent. |
| Q10 ORT result view and line numbers | ORT keeps them through the ORT template; they are not the default for every course. |

### D. UI/UX quality (applies from now on)

| Topic | Decision |
|---|---|
| ux-reviewer agent | `.claude/agents/ux-reviewer.md` (model: fable) reviews screens from screenshots and code against `docs/rules/UX_GUIDELINES.md` and reports concrete problems (screen, what is wrong, why it hurts the user, the fix). |
| UX guidelines | `docs/rules/UX_GUIDELINES.md`, short and practical. Students: very simple and motivating; the home screen answers "what should I do next?" (next exam or assignment, due dates, recent results) and little else; one main action per screen, no dense dashboards, plain friendly language, clear progress, small celebrations without noise. Mobile-first: everything works on a phone over a slow connection; test at 375 px and desktop. Teachers and admins: more information is fine but organized: clear navigation, tables with search and filters, no hidden features. Everywhere: one consistent design system (colors, type, spacing, components), helpful empty states and error messages (never a bare "Something went wrong"), loading states, accessibility basics (contrast, keyboard, labels), layouts that fit the longer Russian and Kyrgyz texts. |
| UX audit now | Current pages (student, teacher, admin; desktop and phone screenshots); findings and fixes go into the plan: design system and student home in Phase 6, the rest where it fits. |
| UX gate every phase | Before merging: screenshots of every new or changed screen (phone and desktop, all three languages for student screens), ux-reviewer check, fixes, screenshots saved in `docs/phases/PHASE_N_screens/`. |
| ORT exam player ideas | ux-reviewer proposes improvements in `docs/archive/2026-11-01_ORT_PLAYER_IDEAS.md`. Fidelity-preserving ones are done without asking (readability, phone layout, accessibility, clearer timer/palette/flag states, loading and autosave feedback, error messages) with before/after screenshots. Anything that changes how the exam works (navigation rules, timing, question layout, scoring, anything differing from the real ORT) goes only into the ideas file for the owner's decision. |
| No waiting | UX reviews never wait for the owner: fix the findings and continue; the owner looks at the saved screenshots when they want. |

### E/F. Process

| Topic | Decision |
|---|---|
| E. Plan review | Done 2026-10-24 by the architect on Fable: `../archive/2026-11-12_IMPLEMENTATION_PLAN.md` Phases 6–11, `LMS_ARCHITECTURE.md`, this file and the handoff updated for organizations, course templates, assignments, modules, enrollment, privacy and UX gates. |
| F. Phase 6 design | `docs/archive/2026-10-25_PHASE_6_DESIGN.md`: organization and permission tables, platform admin and org admin pages; migration of existing users and the two ORT courses; the course template design and exactly which ORT code becomes the ORT template, with the tests that prove nothing changed; sign-up and invite flows; UX audit results and the student home plan; "Alternatives to discuss". The agent stops there for the owner's review. |

## Owner decisions 2026-10-24 (second round: answers to `../archive/2026-10-25_PHASE_6_DESIGN.md` §10/§11, ORT reviews, exam template constructor)

Source: the owner's written answers of 2026-10-24 #2 (verbatim copy kept by the orchestrator). Applied to `../archive/2026-10-25_PHASE_6_DESIGN.md` (§10 "Decided"), `../archive/2026-11-12_IMPLEMENTATION_PLAN.md` (§0.4, overview, Phases 6–9, D10, D19, D23, D24) and `LMS_ARCHITECTURE.md` §2b. Only the H1 hotfix is implemented before the owner's next review.

### A. Answers to the Phase 6 alternatives and questions

| # | Topic | Decision |
|---|---|---|
| H1 | Player crash hotfix | Fix today, release it alone, then continue. (Done.) |
| A1 | Independent teachers | A **personal organization** for each independent teacher (auto-created on approval; the teacher is its org admin). **Banks must never be shared between independent teachers.** Template grants go to organizations only. |
| A10 | Importer subject keys | Yes: fix the subject-key alias bug inside the ORT importer; **prove ORT imports come out identical** (golden fixtures). |
| A11 | ORT course owner | Yes: the owner's account owns both ORT courses (demo teacher = system co-teacher). |
| A13 | Org admin inside courses | **Read-only** access inside courses plus roster management and reassigning the teacher. Full teacher powers only by adding themselves as a teacher (visible in the roster, logged). |
| A14 | Course creation for independents | Stays **on**, within the personal organization. (Off by default for new school organizations.) |
| A7 | Locked ORT settings | Greyed out with a short note. |
| Org name | The owner's organization | Placeholder name and short id (`PLATFORM_ORG_NAME` / `PLATFORM_ORG_SLUG`, defaults "Platform" / `platform`), renameable by the owner later. |
| Tester course | The private draft course in production | Moves to that tester's personal organization. |
| Emails | Invitation sender | "{Inviter's name} via {Platform name}" (platform name from the i18n placeholder `common.appName`); address = the configured sender. |
| A4 | Release | 6a and 6b are released separately. |
| A6 | ORT bank screens | Keep today's screens (no split by section). |
| A3 | Screenshot check | Compare against the **approved "after" images**, so allowed polish is not flagged as a regression. |
| A2, A8, A9, A15–A18 | Agent proposals | Accepted as written in the Phase 6 design. |

### B. ORT: one special, fixed template, exactly as today

ORT keeps its current code, CSV/zip import, exam rules and scoring unchanged; it is owned by the owner and granted only by platform admins; it is **not rebuilt on the constructor now**. Later decision (not now): once the constructor works and is proven on other exams, the owner and the agents decide together whether ORT moves onto it. `../archive/2026-10-25_EXAM_TEMPLATES_DESIGN.md` §8 records what the constructor would need to express ORT exactly, and the constructor is designed so that this move stays possible without changing ORT's behaviour or import files (the ORT importer stays a code building block; `preset` and exam templates are mutually exclusive; a dry-run expressibility test is proposed).

### C. ORT review in every phase (refines rule A of the first round)

"Unchanged" means ORT's **functionality and exam behaviour** stay the same. Its **design and layout keep up** with the platform. In each phase:

1. Check ORT's screens (bank, CSV/zip upload, exam builder, exam player, results, the student course pages) for design and arrangement: do they match the new design system, navigation and the rest of the platform, and do they work well on phones? Apply visual and layout updates (colors, spacing, components, menus, page arrangement, phone layout) so ORT does not look like an old, separate app.
2. Check ORT's functionality with the parity tests (same imports, same scores, same exam rules) and a **real walkthrough**: upload a CSV and a zip, build an ORT exam, take it as a student, see the result.
3. ux-reviewer reviews the ORT screens with the rest. Fix design findings without asking. Anything that changes how ORT works (exam rules, timing, navigation, question layout during the exam, scoring, import formats) goes into `docs/archive/2026-11-01_ORT_PLAYER_IDEAS.md` for the owner's decision.
4. Report in `docs/phases/PHASE_N.md` what changed in ORT's look, with before/after screenshots, and confirm its functionality is unchanged.

Written into `../archive/2026-11-12_IMPLEMENTATION_PLAN.md` §0.4 as the **ORT review** (replaces the "ORT parity gate" wording; the parity tests are part of it) and into `../archive/2026-10-25_PHASE_6_DESIGN.md` §6.

### D. Exam template constructor (owner's new feature; architect evaluation for review)

The owner asks for a builder in which an exam template is designed and saved: sections in order (name, question count, time limit), navigation (free or forward-only), display mode (one question per page or scrolling), allowed question types per section, passage options (e.g. line numbers), scoring (points, percent, lookup scale), result view, and an import format generated from the template's sections and question types that validates uploads; new question types and special scoring rules are pluggable building blocks that appear in the constructor; templates are versioned and running exams keep their version; owners are the platform, an organization (shared inside it) and maybe a teacher; templates can be locked; staging: data model first, then the visual builder.

Architect evaluation (`../archive/2026-10-25_EXAM_TEMPLATES_DESIGN.md`): the design **holds up**; most blocks exist (section rules and timers, navigation, question-type registry, grading scheme versions, immutable assessment snapshots); new are the stored, versioned exam structure, assessment creation from a template version, a general import format validated against a template, a block catalog, a scrolling display mode and an explicit result-view key. Cost about M (data model, API, general import format) + M (scrolling mode, result views) + L (visual constructor). Proposed placement: **Phase 7b** (data model, "save assessment as template", general import format; after assignments) and **Phase 8b** (visual constructor, scrolling mode; after the design system). Not Phase 6a. Course template (code, Phase 6) and exam template (data, 7b) are distinct terms; ORT uses the former only. Alternatives B1–B12 and open questions are in that document; **the owner decides before any constructor code**.

### E. Status

H1 released. Superseded by the third round below: the owner approved the Phase 6 design and the constructor evaluation on 2026-10-25.


## Owner decisions 2026-10-25 (third round): exam templates approved, start Phase 6a

Source: the owner's written answers of 2026-10-25 (verbatim copy kept by the orchestrator). The owner agrees with all recommendations of `../archive/2026-10-25_EXAM_TEMPLATES_DESIGN.md` §10–§11. Applied to `../archive/2026-10-25_EXAM_TEMPLATES_DESIGN.md` (§10 decided, §11 answered), `../archive/2026-11-12_IMPLEMENTATION_PLAN.md` (7b, 8b, D24, Alternatives) and `../archive/2026-10-25_PHASE_6_DESIGN.md` (§7 invitation Reply-To, §11).

| # | Topic | Decision |
|---|---|---|
| Q1 / B10 | Phase numbering | Keep the lettered sub-phases **7b** (data model) and **8b** (visual constructor). |
| Q2 / B2 | First authoring path | Ship **"save as template"** in 7b; the visual constructor follows in 8b. |
| Q3 / B3 | Import format | **One general import format validated against the template**. The ORT CSV/zip format stays unchanged as the `ort` profile. |
| Q4 / B4 / B11 | Platform templates | Platform exam templates (structure only, no questions) are **visible to everyone without a grant**. The ORT **course** template stays grant-only. Organization and teacher templates stay private to their organization. |
| Q5 | Who may lock | The template's owner: the platform admin for platform templates, org admins for organization templates, the teacher for their own. |
| Q6 / B9 | ORT expressibility | Run the ORT dry-run test from 7b on, as part of the ORT review (no switch of ORT). |
| Q7 | Invitation emails | **Reply-To = the inviter's email** (the From stays "{inviter} via {appName}" at the configured sender address). |
| B5 | Teacher-owned templates | Yes, in the 7b data model from the start. |
| B1 | Presets vs templates | No: ORT stays on its current `preset` path. |
| B6, B7, B8, B12 | Other alternatives | The agent's recommendations: JSON spec in the immutable version; `min_items`/`max_items`; scrolling mode column in 7b, player in 8b; ORT exactly as today. |

**Working mode from here** (owner): start Phase 6a and continue phase by phase, with the ORT review and the UX gate in every phase and all rules of `../state/HANDOFF_NEXT_AGENT.md` and this file. **Checkpoints**: stop after **6a, 6b, 7b and 8b** are deployed and give the owner a short review list (what changed, URLs to open, what to try, screenshots to look at); continue only after the owner's OK. Between checkpoints (for example 7a, 8a) the agent does not wait. Also stop for the usual stop conditions (Neon data deletion, spending money, secrets) or when a design question would change ORT's behaviour or contradict a decision: then write it under "Alternatives to discuss" and ask.

## Phase 6a implementation decisions (agent, 2026-10-25)

Taken by the agent within the approved design (owner rule: decide, record here). None changes how ORT works for students; the one teacher-visible ORT change is listed first.

| # | Topic | Decision |
|---|---|---|
| I1 | Locked ORT course (A7) | Structure edits of ORT preset exams answer 409 `template_locked`; the UI greys them out with "Fixed by the ORT template". Teacher-visible effect: an empty section can no longer be deleted from an `ort_main` draft (publish still refuses empty sections, so partial ORT exams cannot be published). Free assessments (`preset = none`) in an ORT course are not locked. A form that sends unchanged values gets 200. |
| I2 | ORT seed under the lock | `ensure_ort_courses` acts as the demo teacher (unusable password, no login); that actor alone is exempt from the lock so the seed keeps working unchanged. |
| I3 | Draft course in production | The private draft course belongs to the owner's own account, which is a platform admin; platform admins get no personal organization, so it moves to the platform organization (rehearsal 2026-10-25). |
| I4 | Org admins and staff | Org admins manage students only; adding staff, changing a role to teacher/assistant and staff invitations need a real staff enrollment (403 `org_admin_join_required`), i.e. the audited "Join as teacher" first (security review). |
| I5 | Ownership transfer | The new owner must be an active member of the course's organization (all paths), so courses never leave their organization. |
| I6 | Suspended organization | Starting attempts is blocked; attempts already started may be finished and submitted. Writes answer 403 `organization_suspended`. |
| I7 | Personal organizations | Slug `t-` + 12 hex chars of sha256(user id). A personal org for an owner who is not an approved teacher (or is disabled) is created suspended. |
| I8 | Invitations | Accept also by invitation id from "My invitations" (a lost email is not a dead end; the account email must match). The inviter may revoke only while still allowed to manage the invitation. Invitation emails: at most 50 per hour per sender. |
| I9 | Dates | All API datetimes are sent as UTC with `Z` (naive values are UTC); the frontend reads timezone-less strings as UTC (H2). |
| I10 | ORT subject keys (A10) | `math_subject`, `kyrgyz_lang_lit`, `russian_lang_lit` are accepted as aliases of `advanced_math` / `native_language`; the golden import fixtures prove ORT imports unchanged. |
| I11 | Create organization | No contact email field in 6a (not in the data model); can come with Phase 9 organization settings. |

## Phase 6b implementation decisions (agent, 2026-10-25)

| # | Topic | Decision |
|---|---|---|
| J1 | Glossary | ru "преподаватель", ky "мугалим", en "teacher" everywhere (also emails); the full glossary is in `UX_GUIDELINES.md` §5. |
| J2 | Org/platform admin reading a course | Without an enrollment they see the read-only student views with no Start / Leave actions (the backend refuses them anyway). |
| J3 | ORT phone player (P1) | On phones the question palette and "Finish section" sit in a bottom sheet opened from the header ("Questions n/total"); early finishing takes one extra tap, the last question keeps its finish button. Desktop unchanged. Look/layout only (UX reviewer: not a behaviour change). |
| J4 | ORT result view (R3, R4) | Presentation only: the scaled score card comes first, raw points below; the review is grouped by section with an "only mistakes and unanswered" filter, off by default. Every number and every item is shown as before. |
| J5 | Student grades page | The course total is hidden when the graded rows use a different scale than the total (as in ORT), because the sum would be misleading. |
| J6 | ORT screenshot comparison | Pixel comparison against `docs/phases/ORT_BASELINE/` runs locally at every phase gate (macOS, system Chrome); CI runs the ORT browser walk with all DOM assertions on every push (Linux fonts differ from the committed baselines). |
| J7 | Owner decision pending | P8: Kyrgyz comparison answer labels in sentence case ("А колонкасындагы маани чоңураак" …) instead of capitals — changes the answer wording students read, so it waits for the owner (`../archive/2026-11-01_ORT_PLAYER_IDEAS.md`). |
| J8 | Teaching links in the desktop header | From 1024 px the Teaching section links sit in a second 48 px header row (they do not fit next to four area buttons); phones keep them in the area menu. Departs from the design's single-row sketch. |

## Phase 7a: open owner questions with interim defaults (agent, 2026-10-26)

From `../archive/2026-10-26_PHASE_7A_DESIGN.md` §8. Work continues with the interim default; the owner may change it at any time.

| # | Question | Interim default (in effect) | Architect's recommendation |
|---|---|---|---|
| Q1 | Extra time for accommodated students on ORT exams (changes their section timers) | Stored, but **not applied** to ORT preset exams (`extra_time_s = 0`); extra attempts and date exceptions apply | Proportional per-section extra time, accommodated students only |
| Q2 | Storage budget for student uploads (R2 free tier) | 5 MB per student file, per-course cap as a config default; the free-tier guard refuses uploads before any cost | Same; paying for more R2 storage is the owner's call |
| Q3 | Who sets accommodations | Course teachers only (org admins via "Join as teacher") | Same |
| Q4 | Quiz access codes on ORT exams (would add a code prompt to the ORT start screen) | **Not allowed** on ORT preset exams (security review 7a); general quizzes may use codes (min. 6 characters) | Keep blocked unless the owner wants proctored ORT sessions |
| Q5 | Homework (text / file / oral) assignments inside the two ORT courses | **Not allowed** (UI hides "New assignment", the API refuses non-quiz assignments in ORT-template courses); the ORT exam appears as its quiz assignment | Keep the ORT courses exam-only unless the owner wants homework there |
| Q6 | ORT staff gradebook "total" percent column (meaningless next to the scaled score) | **Unchanged** (as before 7a) | Hide it, or show the scaled score instead |
| 7b-Q1 | "Save as template" on ORT preset exams | **Refused** (`preset_not_templatable`), so the ORT structure spreads only through the granted ORT course template | Keep refused; allowing it is a one-line switch |

## Phase 7b implementation decisions (agent, 2026-10-26)

| # | Topic | Decision |
|---|---|---|
| K1 | Copying locked structures | "Save as template" is refused for an exam built from a locked template (or with a locked structure), so a locked structure cannot be copied into an unlocked template (security review 7b, L5). |
| K2 | CSV column cap | The general importer refuses more than 64 columns; every CSV import (ORT included) refuses more than 256 header columns in the shared import service. ORT importer files are unchanged and the golden ORT imports are identical (no real ORT file comes close). |
| K3 | Org template editing | The creator of an organization template may edit its drafts while the organization allows teachers to publish org templates; locking stays with the org admins. |

## Owner decisions 2026-10-28: Phase 7c quiz editor (answers to `../archive/2026-10-28_PHASE_7C_PROPOSAL.md` §7)

Trigger: the owner's Canvas screenshots (`docs/screens/example-canvas-quiz/`). Writing questions only in the Bank tab and then adding them to a quiz was too cumbersome. Teachers now write questions inside the quiz.

| # | Topic | Decision |
|---|---|---|
| 7c-1 | Data model | **One store, no copies.** A question written in a quiz is a normal `bank_questions` row in the quiz's own **quiz bank** (`question_banks.assessment_id`). No separate quiz-question table. Shared banks are reused by link. |
| 7c-2 | Editing a question used in other quizzes | One dialog: **"Update in all N quizzes"** or **"Change only in this quiz"** (copies the question into this quiz's bank and repoints this item). The dialog says that published quizzes change only after they are republished. If the teacher cannot edit the source bank, only "Change only in this quiz" is offered. Used only here: no question. |
| 7c-3 | Quiz banks in the Bank tab | Visible, grouped under **"Quiz banks"** with the quiz name. |
| 7c-4 | Saving | **Hybrid.** Typing autosaves a **draft per card** (nothing is lost if the browser closes). A **question version** is created only when the card is closed or "Done" is clicked; the scope question (7c-2) is asked at that moment, once. No version per autosave. |
| 7c-5 | Changing a question's type | Allowed in the card. If the question is used in another quiz or in any published version, a type change always creates a **new question in this quiz only** (the old question is untouched). |
| 7c-6 | Sections | A new quiz has one hidden default section. When the teacher adds a second section, the existing questions visibly become **"Section 1"**. |
| 7c-7 | New question types (matching, fill-in-the-blank, ordering) | Not in 7c; **Phase 10**. When added they appear in the 7c type dropdown and in the 7b general import format. |
| 7c-8 | ORT | ORT screens unchanged (bank, import, exam screens, player, scoring). ORT review and UX gate as usual. |
| 7c-9 | Order | **7c before 8a**; then 8a, 8b. Next owner checkpoint: after 8b. The owner's "yes" on 2026-10-28 also closes the checkpoint after 7b. |

## Phase 7c implementation decisions (agent, 2026-10-28)

Design: `../archive/2026-10-28_PHASE_7C_DESIGN.md` (§14 P7C-1…P7C-11, §16 amendment). The ones a reader should know:

| # | Topic | Decision |
|---|---|---|
| P7C-1 | Drafts | Own table `question_drafts` (one per card; a new card is a draft with `item_id NULL` and a position hint). Question, version and item are created together on the first valid "Done". Autosave never bumps the quiz `draft_rev`; "Done" does. |
| P7C-3 | Publishing with unfinished drafts | Allowed with a warning (`unfinished_drafts`); a card with a draft publishes its last finished version. |
| P7C-4 | Hidden default section | Presentation rule (one untitled, unkeyed, rule-less section on a non-preset quiz), created lazily; no schema. The general student player shows the quiz title instead of "Section 1" for it. |
| P7C-5 | "Used in N quizzes" | Counts live assessments with an item (passage children included) using the question; random picks do not count. "Published anywhere" is read from published snapshots (bounded scan) and survives unpublish. |
| P7C-6 | Passage children | A passage question used elsewhere can only be edited with "all" ("only this quiz" would break the passage block). |
| P7C-7 | Type change in a translation group | Always "only this quiz" (keeps groups type-homogeneous). |
| P7C-8 (amended) | Quiz bank privacy | A quiz bank is private to its quiz (Moodle 5 model; `quiz_bank_private`): no other quiz can link its questions, passages or picks, and translation links never cross a quiz-bank boundary. Reuse goes through "Move/copy to a shared bank". "Find questions" lists shared banks only. Reason: otherwise deleting quiz A would silently break quiz B. |
| P7C-10 | `can_edit_bank` | True for every course bank in 7c; the Phase 9 extension point for org-shared banks. |
| P7C-11 | Type change in the Bank tab | The Bank-tab editor keeps its type lock; the quiz card is the place to change a type. |
| P7C-12 | ORT | ORT preset exams refuse quiz-editor writes (409 `template_locked`) and keep `SectionBuilder` (today's builder, moved verbatim). A teacher may still make a non-ORT quiz inside an ORT course with the quiz editor. |
| P7C-13 | Language of an existing card | Locked (422 `language_locked`); other languages are separate questions (translation groups). |
| P7C-14 | Answer key in the editor | Collapsed cards show a staff-only `correct_summary`; never present in student payloads. |

## Phase 8a decisions (agent, 2026-10-28)

Design: `../archive/2026-10-28_PHASE_8A_DESIGN.md` (§14, §15). Owner questions with the defaults in effect (listed at the checkpoint after 8b):

| # | Question | Default in effect |
|---|---|---|
| 8a-Q1 | Gate ORT exams by module rules? | **Never.** An ORT exam inside a module stays startable and is shown as "Available from Assignments" even when the module is locked. |
| 8a-Q2 | Default home of new general courses | **Modules** (falls back to today's layout while no module is published). Existing and ORT courses keep the assignments home. |
| 8a-Q3 | Page format | **Markdown**, sanitized on the server (`Markdown==3.11.1` + `nh3==0.3.7`), KaTeX on the client. |
| 8a-Q4 | Course files budget | **500 MiB per course** of PDFs, inside the R2 free-tier guard. |
| 8a-Q5 | Structure features inside ORT courses | **Allowed**: staff see Modules/Pages/Files/Announcements tabs in ORT courses; students only once something is published; the ORT exam, player, import and scoring are untouched. ORT teacher screenshot baselines re-recorded for the new tabs. |

Implementation decisions:

| # | Decision |
|---|---|
| P8A-1 | Submit/score facts come from `submissions` (released grades only); not duplicated as progress facts. |
| P8A-2 | Pages/announcements are Markdown rendered and sanitized on the server into `body_html`; footnote `#fragment` links allowed; images only from our hosts. |
| P8A-3 | The gate (423 `module_locked`) guards page GET (all language variants of a page's group), file download/content, assignment detail, quiz lobby, hand-in and hand-in uploads, attempt start; content outside modules is ungated; a target in several modules is open if any is. |
| P8A-4 | The evaluator recomputes on every read (≤ 7 queries), writes only on change, states are monotone; `rules_version` is informational. "Re-apply rules" is the only relock. Changing a requirement's type or tightening its threshold clears that item's "met" memory (completed modules stay completed). |
| P8A-5 | Prerequisite/order violations are 422, never silently dropped. |
| P8A-6 | Course files: PDF only (magic bytes), 10 MiB each, private bucket, presigned 120 s downloads; folders are path strings. |
| P8A-7 | Locked items carry no destination (no link, no URL as title). |
| P8A-8 | A requirement on an unpublished target does not count; the outline editor warns the teacher at module level and before publishing such a module. |
| P8A-9 | No announcement emails in 8a; `/me/home` shows the latest three and the "up next" strip reads stored progress only (bounded scan of 100 modules). |

## Phase 8b decisions (agent, 2026-10-28)

Design: `../archive/2026-10-28_PHASE_8B_DESIGN.md` (§15, §16). Owner questions with the defaults in effect (listed at the checkpoint after 8b):

| # | Question | Default in effect |
|---|---|---|
| 8b-Q1 | Where sample questions of a template live | **One hidden sandbox course per template** (`courses.sandbox_for_template_id`, migration 0013); never published, listed or joinable. |
| 8b-Q2 | Who may run a preview | **Managers of the template only** (rechecked on every request); teachers who can only pick a template see its structure. |
| 8b-Q3 | Scrolling mode window | **30 items, one section at a time.** |
| 8b-Q4 | Constructor saving | **Autosave** of valid drafts (1.5 s); invalid drafts stay local with a visible status. |
| 8b-Q5 | ORT-style scaled result page on general quizzes | **Allowed** (shows "no scaled score" when the scheme has none). |
| 8b-Q6 | Move ORT onto the constructor | **No**: ORT stays on its presets (B1). |

Implementation decisions:

| # | Decision |
|---|---|
| P8B-1 | Sandbox staff are the template's managers, enrolled lazily; access is rechecked against `can_manage` on every request (the enrollment is only a cache). |
| P8B-2 | Preview attempts reuse the staff preview path (`is_preview`); never graded, never in gradebooks, module progress or the student home; at most 20 finished previews per author per template. |
| P8B-3 | The sample quiz mirrors the draft by position, keeps items, drops min/max counts. |
| P8B-4 | `passage_display` is governed by the `result_view` lock key. |
| P8B-5 | Scrolling mode: windows of 30, viewport-tracked current item; engine and autosave unchanged. |
| P8B-6 | Renderers come from the attempt/result payloads with a server-side course-template fallback (ORT resolves to one per page, numbered passages, ORT result). |
| P8B-7 | Spec diff is computed on request; sections matched by key, then position (0-based in paths). |
| P8B-8 | Sample questions are never copied into exams created from a template (templates share structure only). |
| P8B-9 | Inside a sandbox course everything except editing the sample quiz and previewing is refused (409 `sandbox_course`): publishing, new assessments, transfer, restore, modules/pages/files/announcements writes, staff changes, joins. |
| P8B-10 | The player's `?return=` accepts only same-site `/<lang>/…` paths. |
| P8B-11 | The `sections` lock key covers adding, removing, reordering and section keys; section **titles** stay editable on a locked template (matches the key's label; found in the 8b walkthrough). |

## Owner decisions 2026-10-31: Phase 8c teacher navigation (`../archive/2026-10-31_PHASE_8C_NAVIGATION_PROPOSAL.md`, v3)

Trigger: the owner reviewed the teacher side after 8b. Navigation was too deep ("go inside each step") and confusing. The checkpoint after 8b is closed with this decision. The open questions listed in `../archive/2026-10-28_CHECKPOINT_8B.md` keep their defaults until the owner answers.

| # | Topic | Decision |
|---|---|---|
| 8c-1 | Course menu | **Short left sidebar, 7–8 links:** Course · Announcements · Assignments · Grades · People · Question banks · Settings (teacher) · Files (optional, decided at the slice 1 review). No "More" menu. No per-course hide/reorder page in 8c. On phones it becomes a "Course menu" drawer. Students do not see links to areas with no published content. |
| 8c-2 | Adding content | **"+ Add" in each module** with one grouped menu (Content: page, file, link, header · Assessment: assignment, quiz). Creating a quiz opens its question builder. |
| 8c-3 | Teacher course home | **Modules outline plus a To do panel** (to grade, linking straight to the submissions; drafts; join code). Items in no module go to an "Unsorted" group. No dashboard cards. |
| 8c-4 | Tests list | **Removed.** Quizzes are in Assignments (with a "Type: quiz" filter) and in Modules. Old URLs redirect. |
| 8c-5 | Edit mode | **None.** Every function is always available with lighter display: a publish icon, one "⋯" menu per row, drag plus a menu alternative. A **Student view** button shows the course as a student sees it. |
| 8c-6 | Order | **8c first, then Phase 9.** Before Phase 9: slices 1–4 deployed, a **teacher test with real teachers run by the owner** after slices 1–2, the UX gate and ORT review passed, old URLs redirect and e2e green. Every Phase 9 screen is built inside the new shell. |
| 8c-7 | ORT | Same shell. ORT content, bank, builder, import, player and results keep their screens and behaviour. The new frame is an approved visual update (before/after screenshots). |
| 8c-8 | Course home per role | Teachers' "Course" always shows the outline (ORT courses: today's exam list). Students keep the course home chosen in Settings (8a `home_kind`). |
| 8c-9 | Teacher test (owner, 2026-10-31 later the same day) | **No pause**: slices 1–4 run straight through to one release. The teacher test is optional, run by the owner any time after deploy; its findings become a follow-up slice. It no longer gates Phase 9. |
| P8C-1 | FastAPI version | **Pinned `fastapi==0.141.1`** (2026-10-31). The Student view check (`core/authz.py::route_template`) reads FastAPI's matched-route scope, whose shape changed across versions; CI and Render previously installed the newest release on every deploy. Upgrades are deliberate and must pass `tests/lms/test_student_view.py` (the course-id spelling test fails if the header stops applying). |

## Phase 9 decisions (agent, 2026-11-01)

Design: `../archive/2026-10-31_PHASE_9_DESIGN.md` (§14, §15). Owner questions with the defaults in effect:

| # | Question | Default in effect |
|---|---|---|
| 9-Q1 | Org admins editing shared-bank questions | **Yes** (content edits through `can_edit_bank`); org admins may **not** delete/restore banks and may **not** share a private bank (course staff do); they can unshare. |
| 9-Q2 | Enrollment forms on ORT courses | **Refused** (ORT keeps `invite_code / open / closed`). |
| 9-Q3 | Student roster rows | **Invitations** the student accepts; never forced enrollment. |
| 9-Q4 | Email volume | Caps 500 rows per import, 1,000 rows per organization per day, 50 emails per bulk invite (inside the free email tier; raising them may cost money). |
| 9-Q5 | Sharing scope | **Whole organization tree** (a department's shared bank is visible to the whole school). |
| 9-Q6 | Retention of form answers | **30 days**, organization setting up to 90. |
| 9-Q7 | Decision note to the student | Visible on the course page; emailed only when the teacher ticks it. |
| 9-Q8 | Catalog search | Plain `LIKE` on a search column (trigram index later if the catalog grows). |

Implementation decisions:

| # | Decision |
|---|---|
| P9-1 | Departments are organization rows (`kind = department`) under a root, depth ≤ 2, ≤ 200 per root, with a materialized `path`; org-admin scope includes descendants; settings live on the root; delete is refused while a department is not empty. |
| P9-2 | Shared banks are read by every teacher of the whole tree and reused across courses **by copy only**, within the same tree; quiz banks and sandbox banks are never shared; personal organizations can never share; moving a course rewrites its banks' organization. |
| P9-3 | Suspension is inherited: a suspended organization or department (any level) makes everything below it read-only, including department management, roster imports and invitation acceptance. |
| P9-4 | Roster import: ≤ 500 rows, ≤ 256 KiB, dry run first, idempotent per file hash, masked report only, no password column; a losing concurrent apply spends no daily budget. |
| P9-5 | Student invitations reuse `invitations` (`role = student`), 14-day TTL, ≤ 50 per request, no account enumeration, Reply-To the inviter. |
| P9-6 | Form modes need an active form and catalog visibility; forms are immutable once answered (new version instead); ≤ 25 fields, 8 types, no files; submit re-validates against the locked form. |
| P9-7 | Answers visible to course staff and the applicant only, never in logs, audit, errors, exports or admin payloads; purged 30–90 days after rejection, withdrawal, unenroll or course deletion. The purge runs **opportunistically** (bounded, once per hour per process) because no scheduler exists in production; `POST /internal/purge-applications` (sweep token) is ready for a future free scheduler. |
| P9-8 | No new sidebar link: invitations and applications are tabs under People; the form builder is under Settings → Enrollment; catalog, landing and apply are app-level pages. Org admins inside a course get the teacher frame with Question banks (read-only elsewhere, no Settings). |
| P9-9 | ORT courses refuse form modes and bank sharing; student invitations are allowed there. |

## Owner decisions 2026-11-01: UX rework before Phase 10 (design: `../archive/2026-11-03_UX_REWORK_DESIGN.md`)

The owner tested production as teacher and student and found it hard to use. Reference: institutional Canvas.

| # | Decision |
|---|---|
| UR-1 | **Width**: no narrow centered column. Layouts use the available width with sensible maximums at phone 375 px, tablet, laptop 1280–1440 px and wide 1920 px. Course pages: left course nav + wide main area, optional right column on wide screens. |
| UR-2 | **Student course home**: the modules view whenever the course has published modules (items in order with locked/unlocked and done states). ORT courses without modules keep today's ORT home. |
| UR-3 | **Student dashboard**: the "what to do next" hero and the "Что дальше" list are removed. Canvas-style instead: course cards in a grid (name, color, teacher) and a simple to-do list of upcoming and due work with dates. |
| UR-4 | **Teacher pages simplified**: inline add/edit in the modules list, rarely used actions inside "…" menus, short labels, no explanatory paragraphs where a tooltip or empty state is enough. Same review for org admin and platform admin pages. |
| UR-5 | **Student view rebuilt the Canvas way**: a test-student enrollment in the course, a banner with "Reset test student" and "Leave student view", test-student attempts excluded from grades and analytics. If it could not work properly it would be removed and noted in the plan. |
| UR-6 | **Token rules (replaces D21 and the ux-reviewer step)**: the `ux-reviewer` agent is no longer used and the per-language and full screenshot sets are gone. The orchestrator checks the changed screens itself at 375 / 1440 / 1920 px in one language (ru) and fixes what is wrong. Fable only for hard design and security reviews; implementers on Opus, Sonnet for simple work; short briefs and outputs. The trilingual rule for strings and the ORT review stay. |
| UR-7 | **Order**: the rework ships first, then the owner reviews. Phase 10 starts only after the owner's OK; stop after Phase 10 and again before launch. |
| UR-7b | **Owner, 2026-11-01 (later the same day; replaces the wait in UR-7)**: Phase 10 starts right after the rework is deployed and verified, with no wait for the owner's OK. The stop after Phase 10 and the stop before launch stay. **Phase 10 only**: implementers on Sonnet when Sonnet can build it (escalate to Opus only after a failure); optimize token usage. |
| UR-8 | **Neon**: `backup-2026-10-23-before-phase5` deleted with the owner's OK (2026-11-01). Ask before deleting anything else. |

Implementation decisions (agent):

| # | Decision |
|---|---|
| PUR-1 | Student view is a real student session: a per-course test user with a student enrollment and a short-lived token held per browser tab. The server treats it as an ordinary student, so no role switching stays in `authz.py`; the 8c `X-View-As` header is removed. |
| PUR-2 | "Reset" retires the test user (disabled, enrollment removed) and creates a new one on the next entry. Nothing is deleted, so append-only grade events and immutable attempts stay intact; retired test users stay excluded everywhere. |
| PUR-3 | Test users are limited by a deny-by-default route allow-list: their own course and the student reads the student screens need. They cannot sign in, join, apply, leave, or reach any staff, org or admin route, and no email is ever sent to them. |
| PUR-4 | A course whose teacher explicitly chose a home page shows that page with the modules below it, so the teacher's choice and UR-2 both hold. |
| PUR-5 | Course card colors come from a fixed palette keyed on the course id: no migration, no new setting. |
| PUR-7 | ORT (Russian) has 3 published modules built by the owner, holding both published exams and a file, so UR-2 gives it the modules home; ORT (Kyrgyz) has none and keeps today's home. The exam itself (lobby, player, scoring) is unchanged. |
| PUR-6 | Player, result and review pages under `/attempts/**` keep today's width, so ORT exam screens are unaffected by UR-1. |

## Phase 10 decisions (agent, 2026-11-01; defaults in effect, for the owner's review)

| # | Question | Default in effect |
|---|---|---|
| 10-Q1 | Ordering partial credit | Exact positions. |
| 10-Q2 | Shuffle matching and ordering per student | Same fixed order for everyone. |
| 10-Q3 | Practice sets inside modules | No: own page; a module link item can point to it. |
| 10-Q4 | Goal unit on ORT | Percent of raw points everywhere. |
| 10-Q5 | Retention of old practice attempts | Keep all; Phase 11 reviews growth, any Neon cost goes to the owner first. |
| 10-Q6 | Students build their own practice; statistics across versions | No: teachers build sets; statistics per version with a selector. |

## Owner decisions 2026-11-01: exam player in Bluebook style (`../archive/2026-11-02_BLUEBOOK_PLAYER.md`)

| # | Decision |
|---|---|
| BB-1 | The exam player, ORT and general, takes a Bluebook-style layout: full width, no always-visible palette, top bar (section + Directions, timer with Hide, Saved + More), bottom bar (Back, "Question n of m" popup, Next), Mark for review, review page per section, split screen for passages with a draggable divider. **This overrides the earlier "no layout change" rule for the ORT player. Exam rules, timing, forward-only sections, scoring, autosave and imports stay exactly the same.** Proof: ORT e2e and scoring parity green, new approved baselines. |
| BB-2 | Done before Phase 11. |
| PBB-1 | Agent: a hidden timer shows itself again in the last 5 minutes (safety; time-up is unchanged). Answer elimination isn't built; listed in `../archive/2026-11-01_ORT_PLAYER_IDEAS.md`. |
| 10-N | Neon: `backup-2026-10-25-before-phase6a` and `backup-2026-10-26-before-phase7a` deleted with the owner's OK (2026-11-01) after a row-ID comparison with production. QA data stays while testing needs it. |

## Phase 11 decisions (agent, 2026-11-02; design `../archive/2026-11-02_PHASE_11_DESIGN.md`)
Parents are a separate `guardian_links` table, not an enrollment role `observer` as the plan worded it: a parent links to a student, has no course access, and stays out of every roster and count. Owner questions 11-Q1…Q10 run on the safe defaults in the design's §9 and appear in `../state/LAUNCH_CHECKLIST.md`. Policy text ships as a draft awaiting legal review.
Sessions stay on Bearer tokens, not HttpOnly cookies: `*.vercel.app` to `*.onrender.com` makes a cookie third-party (Safari blocks it), Student view needs a per-tab token, and a session migration risks lost answers before launch. Compensation: 3-day rolling tokens, revocation, CSP, the server sanitizer. Revisit with a custom domain. Auth calls moved from the Vercel rewrite to the API directly, so login failures count per student address rather than per Vercel address (`runbooks/IP_CHAIN.md`).
Phase 11 owner questions 11-Q1…Q10 run on the safe defaults of the design's §9 until the owner answers (each is a line in `../state/LAUNCH_CHECKLIST.md`): under-14 cutoff 14; new under-14 sign-ups restricted (`PRIVACY_UNDER14_GATE`); no deadline for existing accounts; requests due in 30 days; the tombstone with immutable free text counts as anonymous, flagged for the lawyer; practice retention off (suggest 365 days); no email when a request completes; parents see grades, due dates and announcements, not feedback text; students 14-17 can remove a parent at any time; Neon restore window recorded, not bought. Operations: JSON logs without email, IP, query string or body; error tracking (Sentry) is off until the owner sets `SENTRY_DSN`; uptime check by free GitHub schedule every 30 min on the public `/health`.

## Owner feedback 2026-11-03: UX rework part 2 (items 7–12; `../archive/2026-11-03_UX_REWORK_2.md`)
Owner items: one header menu from the account, new landing page, mascot, platform name stays a placeholder (`common.appName`), one course card, admin overview numbers. Step 2 (accounts discussion, `../archive/2026-11-03_DISCUSSION_ACCOUNTS.md`) waits for the owner's OK on this; step 3 (admin control center) waits for step 2.
Agent decisions, for the owner's review:
- UR2-1 Landing: the header holds the only login and sign-up links; hero has role entries only; "I'm a parent" not shown yet (a one-line add in `components/landing/roles.ts`).
- UR2-2 Landing has a third band, "exam practice", beyond the two role sections the owner listed, to show the ORT-style player.
- UR2-3 Contacts page holds a placeholder: no public contact address exists, none invented. Owner fills `landing.contacts.body` before launch.
- UR2-4 Result page mascot: celebrating from 80 % of the maximum, encouraging under 50 %, nothing between; never on previews, practice, unreleased or void results. Personal best and "attempts left" aren't used: the result page doesn't have that data and scoring code stays untouched.
- UR2-5 Course card: teacher name, plus the organization's name except for personal organizations; ORT shows the platform organization's name instead of "Курс платформы". The teaching list always shows the owner.
- UR2-6 Progress on a card uses the numbers the modules view shows; a course with no module requirements shows no bar.
- UR2-7 Phone dashboard: cards first, then to-do, grades, announcements (replaces PUR-5's "to-do first").
- UR2-8 Grades in lists: "7 / 10", "85%", "132 / 245 · label", or the label alone. The big grade on the result card and on the assignment page stay as they are.

## Owner decisions 2026-11-03: accounts and teacher sign-up (`../archive/2026-11-03_DISCUSSION_ACCOUNTS.md`, built per `../archive/2026-11-03_ACCOUNTS.md`)
The owner accepted the recommendation and every default ("defaults"): Q1 personal organizations stay internal and are hidden by kind, three-step teacher sign-up, no account types; Q2 independent teachers 18+ (checked at applying and at every approval); Q3 phone kept 90 days after a rejection, while they remain a teacher if approved; Q4 name, school, subject and phone required; Q5 an applicant uses the platform as a student while waiting; Q6 two teacher actions ("stop new courses", "freeze") proposed for Step 3, until then revoke stays a freeze and its confirmation states who is affected; Q7 7 days before a rejected person can reapply.
Agent decision: the open invitation from a personal organization on production (expires 2026-11-15) was left alone: it wasn't among Q1–Q7, and if accepted the person only sees Teaching.


## Owner direction 2026-11-06: exam prep for individual students (`../state/ROADMAP.md`)
The owner agreed: the platform admin controls every organization, an organization admin only theirs; one shared database; platform courses on every student's home with one-tap join; groups with a join QR code for schools later; the ORT course gets its own exam-prep page. Direction: individual students first, ORT first, then olympiads and the national test; tutors and schools later. Some exams free, payment unlocks all. Explanations come from the CSV, no AI per student; AI chat later, cheap or free. No teacher tools for ORT now.
Done the same day: «основной орт тест цоомо» (a test course of an independent teacher) unlisted from the catalog at the owner's request, recorded in the audit log; its 3 students keep access.
Agent: slices S1–S6 and defaults D1–D7 in `../state/ROADMAP.md`; the admin review's order revised (section 8 of `../archive/2026-11-06_DISCUSSION_ADMIN_CENTER.md`, new A10 payments control, A11 AI limits).
Owner 2026-11-06: D1 yes: Neon backups before phases 7b, 7c, 8a and 8b deleted (6/10 branches left). D7: «НЦТ» is the Национальный центр тестирования, the state body under the Ministry of Education and Science that runs independent testing of school students; its tests come after ORT.
Owner 2026-11-06: OK to delete `backup-2026-11-01-before-phase9`; deleted (8/10 branches).

## Owner 2026-11-06/07: student area redesign (`../archive/2026-11-13_STUDENT_UI_DESIGN.md`, review `../archive/2026-11-07_STUDENT_UI_REVIEW.md`)
Owner: the student dashboard was dull; take the layout and design language of a reference exam-prep app the owner chose (screenshots kept locally, git-excluded; its name, logo, mascot and illustrations are not used). Not every reference feature: daily questions, study planner, credits, question rush and vocab are not built.
Owner chose the palette "Sky and teal" (teal sidebar, sky page, blue primary, gold unlock). Owner 2026-11-07: colours must be harmonious, so the violet accent was removed: one blue primary, gold the only accent. Owner: it must feel like one natural product, so a coherence review (Fable) followed and its 12 MUST items were done.
Agent: the new frame applies only to the student (learning) area; teacher, organization and platform areas keep `AppHeader`; the ORT lobby, player and result keep their frame and font (pixel baselines unchanged) (superseded 2026-11-12: ORT uses the normal student course interface). Mistakes live only on «Сохранённые» (tab «Ошибки»). Platform courses stay on the home as a compact «От платформы» row (owner decision of 2026-11-06). Defaults until the owner says otherwise: D8 analytics free, D9 video lessons free, D10 videos as unlisted YouTube (or Vimeo) embeds, loaded only after a tap. No database migration.
Owner 2026-11-07: "you can delete not-required Neon branches if you need" — the agent may delete old Neon backup branches (oldest first) to make room for a backup before a migration; record each deletion here.
Owner 2026-11-07 (problems 5/6): prices and the exam-season end are not decided yet (Pro page shows them only when the admin sets them; plans without a price show "уточняйте"); refunds on cancel left for later; the Pro switch on modules only in platform courses; tests count toward course progress. Sidebar label for lessons: «Уроки» (agent default).
Agent 2026-11-07 (problem 2, owner decision replacing STUDENT_UI_DESIGN §2.4): the ORT lobby, result and review render inside the student shell; the player is full-screen with the student tokens and font; ORT behaviour unchanged (player, grading, attempts, ort, importers untouched; behaviour suites green); 37 student ORT baselines re-approved (before/after in `../archive/2026-11-07_STUDENT_UI_FIX_screens/ort-review/`). «Незачёт»/«Идёт в зачёт» hidden for exam-prep students in the presentation layer only (no grading change). Accepted: teacher-course students' result column follows the student frame width (1200 px instead of 1152 px).
Agent 2026-11-07 (problem 4 counting): one definition for every analytics number (answered, not blank, in final non-preview attempts with visible results; partial = 0.5); in-progress answers count after submission (timed attempts are finalised by the sweep; an abandoned untimed attempt does not count).
2026-11-07: deleted Neon backup `backup-2026-11-01-before-ux-rework` (oldest; owner OK of 2026-11-07) to make room for the backup before migration 0024.
Agent 2026-11-07 (problem 6): a "until end of season" Pro pass keeps its season end date even when an earlier pass is refunded and the chain shifts (the promise is the date, not a number of days).
2026-11-07: problem 5 deployed (main 13a2dfc, migration 0024_course_lessons; Neon backup `backup-2026-11-07-before-lessons-0024`). All existing modules are `free`.
Agent 2026-11-07 (problem 7): the course card's "N тестов" counts exams only (same as the Тесты page; practice quizzes are separate); covers below 320×180 px are refused; replaced covers stay in R2 (≈150 kB each, within the free tier).
2026-11-07: problem 6 deployed (main 68dc6cd, migration 0025_pro; Neon backup `backup-2026-11-07-before-pro-0025`). Prices, season end and how-to-pay text are empty until the owner sets them in Админ-панель → Доступ → Настройки; plans then show «уточняйте».
2026-11-07: deleted Neon backup `backup-2026-11-01-before-phase10` (oldest; owner OK of 2026-11-07) to make room for the backup before migration 0026.
2026-11-07: problem 7 deployed (main fe4a1e8, migration 0026_course_cover; Neon backup `backup-2026-11-07-before-covers-0026`). All seven owner problems of 2026-11-07 are deployed.

## Owner feedback round 2026-11-08: staff areas, organizations, teacher → student (`../archive/2026-11-08_STAFF_FEEDBACK_2026-11-08.md`)
Owner 2026-11-08 (item 0): keep the production branch and the 2 newest backups, delete the rest. Deleted the same day: `backup-2026-11-07-before-lessons-0024`, `backup-2026-11-06-before-person-s4`, `backup-2026-11-06-before-access-s3`, `backup-2026-11-06-before-admin-mfa-s1`, `backup-2026-11-06-before-exam-prep-s2`, `backup-2026-11-03-before-accounts`, `backup-2026-11-02-before-phase11`. Kept: `production`, `backup-2026-11-07-before-covers-0026`, `backup-2026-11-07-before-pro-0025` (3/10 branches).
Agent 2026-11-08 (item 3, `../archive/2026-11-13_TEACHER_TO_STUDENT_MAP.md`): lesson courses ("masterclasses") are separate platform courses attached to an exam course by `courses.exam_course_id` (migration `0027_exam_course_link`, platform admin sets it in course settings); the exam course keeps its own "Уроки" row; in the exam shell pages and files reach students only through lessons; Pro on tests stays a platform-admin action, Pro on modules stays on the outline; practice sets stay on Практика; lesson-course tests do not enter the exam Тесты or analytics (D1–D6). ORT courses get no rows.
Agent 2026-11-08 (item 2): Learning only for people who learn. `GET /me/lms` gains `has_student_enrollments` (one EXISTS: an active `student` enrollment, not `is_test_student`, in a course that is not deleted; invited/requested/removed rows and staff roles do not count). Student view is a separate test user, so it never turns Learning on for the teacher and keeps working unchanged. The frontend hides the Learning area, the Teaching / Learning tabs and "Join with code" when the person has Teaching (is_teacher or can_create_courses; the platform admin always can create, so an admin without enrollments sees Teaching + Organization if any + Platform) and the flag is false; people who only learn see everything as before, and while MeOut loads (or an older answer lacks the field) Learning stays. `/courses?view=learning` for such a teacher is replaced by `?view=teaching` (no crash, least surprise); other student URLs (catalog, a course landing, invitations) still open in the student frame as before. Joining (code, open course, invitation, enrollment form) and leaving fire a "MeOut stale" event and the shell reloads `/me/lms`, so Learning appears right after a first join. One area with a sub-menu still draws the area bar, so a Teaching-only teacher keeps Courses / Create / Grading schemes / Exam templates.
Agent 2026-11-08 (item 2, fix): the "application approved" line is not lost. `MeOut.teacher_application` carries the same line as `/me/home` (same rule and expiry, `home.service._teacher_application`) only for an approved teacher without student enrollments, and the Teaching view shows it there; with Learning it stays on the student home, so it is shown once.
Agent 2026-11-08 (item 4): D-ORG-1 — the platform organization cannot be suspended (409 `platform_org_protected`, enforced in `organizations.service.set_suspended`) and its slug is fixed; ORT and every platform exam stay in the catalog (rule 6.9). `docs/archive/2026-11-12_ADMIN_ORGS_DESIGN.md`.
Agent 2026-11-08 (item 4): D-ORG-2 — a platform admin inside `/org/{id}` keeps full org-admin powers, also in a suspended organization; every org-scoped write records `details.acting_as` (`org_admin` from an active org-admin membership on the ancestor path, else `platform_admin`), derived from DB state at write time, never from the client; `/platform/*` writes always record `platform_admin`; shared-bank content stays closed to the admin (A4 pending).
Agent 2026-11-08 (item 4): D-ORG-3 — the header never lists every organization for the platform admin; Admin → Organizations is the entry point; the open foreign organization shows as the active choice.
Agent 2026-11-08 (item 4): D-ORG-4 — `GET /platform/organizations/{id}/students` shows name, email and counts only (courses, first/last enrollment); everything else stays on the person page.
Agent 2026-11-08 (item 4): D-ORG-5 — resuming a personal organization whose owner is revoked or disabled is refused (409 `owner_not_eligible`); use "grant teacher" on the person page.
2026-11-08: items 1–2 deployed (main bc4e090, no migration; /health and Vercel SW_VERSION verified).
Agent 2026-11-08 (item 5, `../archive/2026-11-08_STAFF_UX_AUDIT.md`): D-FB8-5-1 course menu = Содержание, Ученики, Оценки, Аналитика, Настройки + «Ещё» (Объявления, Файлы, Практика, Банки вопросов); Assignments is a tab of Content, URL `/assignments` kept. D-FB8-5-2 "hidden from students" is a text badge on the hidden page, never an icon in the menu. D-FB8-5-3 settings have six sections (the owner's five plus Оценивание). D-FB8-5-4 overview metrics: active students = distinct non-test users with a non-preview attempt started in the last 7 days; tests this week = non-preview, non-practice attempts submitted in the last 7 days (rolling); `GET /platform/overview`, cached 60 s. D-FB8-5-5 admin menu groups Люди / Контент / Pro (adds «Платные экзамены») / Система (adds «Состояние сервиса» page). D-FB8-5-6 create course: one main language + optional translations, template only with a grant, cover picked in the form and uploaded after creation. D-FB8-5-7 ORT teacher course page: exams table is the default Content tab; exam content, builder, bank, import, player and results unchanged.
Agent 2026-11-08 (item 4): a platform admin always gets the organization switcher in the header (own organizations, the open foreign one, «Все организации»), so the header is the same on every page.
Agent 2026-11-08 (item 3, G13): a lesson-course test stays in the exam home's «К выполнению» (it is real due work in a joined course); it stays out of Тесты and analytics (D6).
2026-11-08: Neon backup `backup-2026-11-08-before-exam-link-0027` (br-dry-field-b2wtdzz1) before migration 0027 (4/10 branches).
2026-11-08: items 3 (part), 4 and 5 deployed (main c9ca5f1, migration 0027_exam_course_link verified on Neon; /health and Vercel SW_VERSION verified).
2026-11-08: item 3 completion deployed (main 989054d, no migration). All items 0–5 of the owner round of 2026-11-08 are deployed.

## Owner round 2026-11-09, item 3: sign-up and login redesign, Google and Apple sign-in (`../archive/2026-12-04_AUTH_SOCIAL_DESIGN.md`)
Agent 2026-11-09 (design section 12):
- **D1** Google sign-in uses the server-side authorization-code flow with PKCE S256, state and nonce; the callback URL is on the backend (Render); the session reaches the Vercel frontend through a 10-minute signed ticket in the URL fragment, traded at `POST /auth/oauth/complete` for the same `TokenResponse` as password login.
- **D2** Flow state (state, PKCE verifier, nonce hash, lang, redirect) lives in an encrypted, HttpOnly, 10-minute cookie on the backend origin; no database table for the flow.
- **D3** Linked identities are stored in a new table `user_identities` (migration `0029_user_identities`), one row per (provider, subject), at most one identity per provider per user. Never columns on `users`.
- **D4** An existing account is linked by email only when the provider marks the email verified; an unverified claim is refused with a clear message and nothing is read or written. Linking to an unconfirmed self-registration discards its unconfirmed password and old tokens. `users.email` never changes from a provider claim.
- **D5** New Google users pass exactly the email sign-up age and consent rules, on an "Almost done" step after the Google round trip; the Google name is editable there; Google-only accounts have no password until the person sets one via "Forgot password".
- **D6** Sign-up asks for name, email and password; the phone field is removed from sign-up; the age question moves from a screen before the form to one row inside it; the parent link moves under the form.
- **D7** Platform admins' two-step login is unchanged: every social sign-in ends in `_sign_in`, which issues the MFA challenge instead of a token.
- **D8** Deferred: unlinking a provider, linking a second provider from the person page, Apple's revoke endpoint, calling the Apple account-deletion API.
- **D9** Apple sign-in is built behind `APPLE_SIGN_IN_ENABLED=false`; buying the Apple Developer Program membership is the owner's decision (money).
- **D10** Provider buttons are rendered only when `GET /auth/providers` says the provider is configured; no frontend variable holds a client id.
- **D11** No Microsoft or other providers.

Agent 2026-11-09 (slice A, deviations from the design):
- The personal-data export lists `id`, `provider`, `linked_at` and `last_login_at` of each identity; neither the subject nor the identity's email is exported (the account email is already in the export).
- The login ticket also carries `lang`, so a new account gets the locale of the screen the person started from.
- `oauth_profile_required` (the normal first answer for a new person) does not count toward the `OAUTH_COMPLETE_IP_FAIL_10M` failure limit; bad tickets and bad profiles do.
- One link per provider per user: a different Google account with the same verified email signs into the same user (matched by email) without writing a second link; the first linked Google account stays the linked one.

Agent 2026-11-09 (slice C): the admin person page shows "Sign-in methods" (password when the account has a usable one; Google / Apple with the link date), never the provider's email or subject. Runbook `runbooks/GOOGLE_SIGN_IN.md`; names in `backend/.env.example`. The e2e Google stub listens on `E2E_OAUTH_STUB_PORT` (default `E2E_API_PORT + 2`; `+ 1` is the `--mfa-required` server).

Agent 2026-11-09 (security review fixes, design section 11):
- **Login CSRF through the ticket link**: every flow is bound to the browser tab that pressed the button. `ProviderButtons` makes a random 256-bit `bind` on the click (`crypto.getRandomValues`, base64url), keeps it in this tab's `sessionStorage` and sends it to `/auth/<provider>/start`; `start` refuses a missing or malformed bind (302 to the login page with `oauth_state_mismatch`, no cookie) and stores only sha256(bind) in the encrypted flow cookie; `callback` copies it into the ticket (`bh`); `POST /auth/oauth/complete` requires `bind` and compares sha256(bind) with `bh` in constant time, else 401 `oauth_ticket_invalid`, counted as a failure. The callback page reads the bind once and removes it; with no bind in the tab it shows `oauth_ticket_invalid` without calling the server. Same for Apple's form_post path. A middle or modified click (new tab) is not bound and is refused at `start`.
- **Session replacement**: when the browser is already signed in to another account (the stored session's id differs from the ticket's `uid`, or the ticket is a sign-up), the callback page asks "Switch account?" before sending the ticket; "Keep the current account" goes to the courses page and sends nothing.
- **Linking an unconfirmed self-registration is a sign-up**: the age step is required (`oauth_profile_required`, nothing written before it); the name is replaced (the name from the step, else the provider's name, else the email's local part), the phone is cleared, the locale is the ticket's, and the age band and consent state are set again by the sign-up rules (`apply_age_band`, source `signup`; consent records are append-only, so a version the pre-registration already accepted is not written twice). A verified account keeps its profile when linked.
- `complete` checks again that the ticket's provider is still on (404 `oauth_not_configured`, not a failure); a JWKS whose `keys` is not a list is a provider error (`oauth_provider_error`, the flow cookie is cleared); `complete` never signs in a test student, even through a linked identity.

## Owner round 2026-11-09, items 1, 2, 4, 5 (`../archive/2026-11-09_OWNER_FEEDBACK_2026-11-09.md`)
- Item 1 (`../archive/2026-11-12_PERFORMANCE_AUDIT.md`): the shell is decided once from the session-cached `/me` (`lib/lms/shellKind.ts`, `meCache.ts`); a neutral frame when nothing is cached; the frame is latched per page and re-checked only on the first server answer of a page load. One `GET /me/bootstrap` replaces six start-up requests; an in-house SWR cache (`lib/lms/swr.ts`, no library) keeps rarely changing data between tabs; restored entries are revalidated once per document load. No full reloads between tabs; nav links prefetch on hover/focus/touch. Dictionaries split into core and staff parts at build time (`scripts/split_dictionaries.mjs`, prefix list `staffPrefixes.json`; unknown prefixes go to core). `Server-Timing` header on every API answer (total, DB time, query count). No index migration: every hot predicate is indexed on Neon (EXPLAIN). `/me/bootstrap` passes the admin two-step gate and returns only `me` until two-step login is set up.
- Item 1 hosting (owner decides, nothing changed): Render Starter (~$7/month, verify in the dashboard) removes the ~60 s spin-down; Neon Launch with scale-to-zero off (~$20/month) would save only ~0.65 s per resume. Recommendation: Render Starter only.
- Item 4: bottom sheets use dynamic viewport height and safe-area insets with a pinned footer (sign-out always visible); `viewport-fit=cover`; the PWA update toast sits above the tab bar. CI installs WebKit for the iPhone project.
- Item 2 (`../designs/subscription.md` §12): module-level Pro only; content outside modules stays free; the first module is free by default and staff get a `first_module_pro` warning when it is not; Pro offer lists tests, practice, courses (analytics is free); open attempts survive the end of Pro; staff, previews, test students never locked. Endpoint matrix test `tests/lms/test_pro_matrix.py`.
- Item 5 (`../archive/2026-11-09_INFRA_PANEL_DESIGN.md`): Админ-панель → Система → Сервисы; provider keys backend-only (names in `backend/.env.example`); snapshots cached in `infra_snapshots` (20 min), manual refresh 6/h audited `infra.refresh`; Cloudflare GraphQL is the R2 display source, our counter stays the upload guard; costs are static rows mirroring `COSTS.md` with a drift test.
- 2026-11-09: Neon backup branch `backup-2026-11-09-before-identities-infra-0031` (br-still-dew-b2zb7r1p) before deploying 0029 + 0031; Neon 5/10 branches. Deployed main 09741b3; Render /health 09741b3, Vercel SW 09741b32fcad, Neon head 0031_infra verified.
- Follow-up: `tests/lms/test_submissions.py::test_release_chunks` failed once in CI on Postgres (4 released of 5); 26 local PG runs pass; code unchanged this round; investigate `_release_chunks` ordering later.

## Owner rule 2026-11-12: ORT exam rules fixed, ORT is a normal course

Replaces "ORT must not change" (2026-10-24, section A above, and its second round) everywhere.

- **Fixed:** the ORT exam rules only: section order and timers, forward-only sections, ORT scoring (scaled score, percentile, golden certificate) and the ORT CSV/zip import format. Their tests stay and must pass (importer parity, scoring parity, exam-rule e2e).
- **Must change:** ORT is no longer a separate interface. Test-taking and course-taking are one platform with one student interface: an ORT course is a course that contains tests and lessons, shown with the same navigation, layout and course pages as any other course. ORT pages, navigation, layout and placement may all change to achieve this. ORT screenshot baselines are re-approved when a layout change is deliberate.
- Round plan and triage: `../archive/2026-11-13_FIX_ROUND_2026-11-12.md`.

### Owner 2026-11-12: teachers and students are separate accounts

Owner: "We already decided that student and teacher will be separate. A teacher who is also a student will open a new student account. We do not need that. We have Student view to check how courses look; we need that function in the teacher page."

- A person who teaches never gets the Learning area (no «Учёба», no student home, no Pro in the menu), whatever student enrolments they have. Existing student enrolments of teachers stay in the database untouched; only the interface ignores them (removing them would be a data change for the owner to approve).
- 2026-11-12, owner OK: the old teacher account's 2 student enrolments (ORT Russian, ORT Kyrgyz) were set to `removed` on production (enrollment events + an audit entry; its 3 ORT attempts are kept).
- Teachers check the student experience with Student view, reachable from the Teaching list and the course page.
- Consequences: slice 1e builds this; slice 1b's per-role link check has no "teacher who is also a student" role; step 3b decides what the catalog offers a teacher (Student view instead of «Записаться»).

### Owner 2026-11-12: storage retention answers (2026-11-12_DB_STORAGE_REVIEW.md Q-S1…Q-S6)

- Q-S1: never-verified accounts are deleted after 90 days (yes).
- Q-S2: staff preview attempts are not kept: deleted by the daily maintenance run (owner: "can be deleted right away, it is only for checking the course structure"). Agent rule: every preview attempt that is not in progress, plus in-progress ones older than 24 h (so a preview being taken is never cut off).
- Q-S3: Student view (test-student) attempts are not kept either: same rule as Q-S2, at the daily run; retired test-student users and enrolments go too.
- Q-S4: the owner asked whether the audit log matters. Agent answer: yes, keep it: it is the only record of who approved teachers, changed roles, disabled accounts, ran grade overrides, used admin tools and handled privacy requests; it is what answers "who did this?" after a dispute or a stolen admin account, and it is under 1 MB. Decision pending the owner's reply; default: keep, revisit if it passes 50 MB (then 3 years with export).
- Q-S5 (Neon backups, numbered Q-S6 in the review): keep only the two newest backup branches. 2026-11-12: deleted `backup-2026-11-07-before-pro-0025`, `backup-2026-11-07-before-covers-0026`, `backup-2026-11-08-before-exam-link-0027`; kept `backup-2026-11-09-before-identities-infra-0031`, `backup-2026-11-12-before-notice-0032`. After each new backup the oldest is deleted.

- D2 agent decisions (2026-11-12, `backend/app/lms/maintenance/tasks.py`): a never-verified account's own sign-up
  consent rows go with it (they are the only rows the Q-S1 guard allows; any other consent, enrollment, audit row naming
  the account or any other reference keeps it); a test student retired less than 1 h ago waits for the next run (a
  request of the old session may still be in flight); deleting a test student's attempt also deletes its synthetic
  grade rows and the quiz submission that kept it, and drops that enrollment's course-total cache; the overview fallback
  runs only in production and only the safe tasks 1-3.

## Owner 2026-11-13: final direction for 3a, 3b, 3c

Verbatim brief: `../archive/2026-11-13_FIX_ROUND_2026-11-12.md` "Owner final direction on the step 3 designs (2026-11-13)". Designs:
`../designs/student-ia.md` (v2), `../archive/2026-11-13_CATALOG_AND_TEACHERS_DESIGN.md`, `../archive/2026-11-13_LANDING_DESIGN.md`. Build order
3a → 3b → 3c, deploying after each with the per-role link check green and a review list; the private Neon copy stays
until 3c is checked.

**3a, one student interface (points 1–7).** (1) Главная `/home` is a hub only: a continue card (last course and place,
one button), course cards grouped by exam (ОРТ, НЦТ, other) with progress, a next-step button and a small countdown
for exam courses, a to-do list across courses; no test list or statistics of its own; works with 1 and with 10
courses. (2) Every course is a separate space with tabs Обзор · Уроки · Тесты · Аналитика · Сохранённые, a tab only when
the course has published content for it; tests, analytics, saved questions and mistakes are per course, never mixed;
exam courses add countdown, target score and last result on Обзор. (3) No global Тесты/Аналитика/Сохранённые pages, no
exam switcher, no automatic landing in ORT; global menu Главная, Мои курсы, Каталог, Pro; old links redirect into the
right course tab. (4) The student's courses are listed in the sidebar under «Мои курсы» (recent first); the last
opened course and tab are remembered; phone bar Главная · Курсы · Продолжить · Каталог · Ещё. (5) Catalog grouped by
exam and subject; after sign-up a skippable "choose your courses" step (exam, then subjects) enrols the student in
what they pick. (6) Exam family and subject on platform courses with the smallest change (`courses.exam_family`,
`courses.subject`, migration `0033_course_exam_family`). (7) A student sees only what the teacher published
(publish/unpublish per module, lesson, test, announcement; availability dates and attempts; module locks; result
release); Режим ученика shows exactly what a student sees.
D1 `/home` yes. D2 analytics per course, no global page. D3 no Оценки tab: scores and grades in the course's Аналитика
tab. D4 tab named by content (Тесты / Задания). D5 lesson courses stay separate courses, listed in the related exam's
Уроки tab. D6 practice inside Тесты. D7 lobby and result inside the course layout, player full-screen. D8 replaced by
the phone bar of point 4. D9 countdown on the course card and on Обзор. D10 teacher names on Обзор.
Agent decisions under this direction (N1–N10) and the open questions answered by recommendation (OPEN Q1–Q4:
announcements as to-do rows, cross-course streak as one line in the continue card, no cross-course results list, ORT
subject courses from the ORT template): `../designs/student-ia.md` §8.

**3b, catalog and teachers.** All as recommended (D1–D9, D11), except **D10**: when a teacher is revoked, their courses
leave the catalog automatically (enrolled students keep access) and it appears on the admin attention list. Migration
renumbered `0034_course_listing`.

**3c, landing page.** Direction A with B's road added to the three steps. All as recommended, except **D2**: the main
button goes to sign-up and then the "choose your courses" step, no automatic enrolment; and **D5**: a simple
first-party count of landing visits and sign-ups (own backend, no cookies, no third-party tracker), shown in the admin
overview. **Platform name: not decided**; build 3a and 3b first, ask the owner before 3c.

**Check that nothing is lost.** Every student page, feature, state, role, cross-course need and old link is mapped
in `../designs/student-ia.md` §10; the teacher side in `../archive/2026-11-13_TEACHER_TO_STUDENT_MAP.md` §0.

**3b S1–S3: deviations from the design, as built.** D11 preconditions are those of design §2.3 (published, link access on,
title and description in the main language, cover or one published lesson or test). Blocking an owner's course keeps
its link access closed for new visitors but enrolled students keep theirs. A teacher can withdraw a request from the
listed state too. Approving re-checks the preconditions at decision time. The ORT courses answer `409 listing_not_allowed`
to any listing change. The D10 sweep (revoking a teacher's access) covers courses the teacher owns or that sit in their
personal organization. Platform courses have no request button; they are in the catalog while their page is open by link.
The system account that owns the ORT courses is shown as «Платформа».

## Owner round 2026-11-13, items 6 and 7: domain and email readiness (nothing live changed)

**Sender from env only.** One helper (`email_service.sender_address()` / `sender_name()`) gives every provider and every
email the same From: `EMAIL_FROM`, else the legacy `SMTP_FROM_EMAIL`, else `SMTP_USER`; name `EMAIL_FROM_NAME` (default
= per-language platform name). The made-up default `SMTP_FROM_EMAIL="noreply@ort.kg"` is now empty: with no sender
configured nothing is sent (logged, Services shows email not configured) instead of using a domain nobody verified. The
live sender is set in Render's env, so production is unchanged. SMTP's default From now carries the name like Brevo and
Resend. Runbook: `runbooks/EMAIL_DOMAIN.md`.

**Domain layout when the owner picks one** (`runbooks/CUSTOM_DOMAIN.md`): site on the apex `<domain>` (www redirects),
backend on `api.<domain>` (Render custom domain, DNS only, Render subdomain kept as fallback), images on `img.<domain>`
(R2 custom domain, r2.dev stays enabled; stored page/announcement image URLs rewritten once by SQL), DNS on Cloudflare,
`noreply@`/`support@` as in the email runbook. Uptime and maintenance workflows read the hosts from repository variables
`API_ORIGIN`/`WEB_ORIGIN` (fallback today's hosts). A support address, when it exists, comes from one
`NEXT_PUBLIC_SUPPORT_EMAIL`; the product shows none today.

## Owner 2026-11-13: student area without redundancy (`../designs/student-ia.md` v3, §0)

Verbatim brief: `../archive/2026-11-13_FIX_ROUND_2026-11-12.md` "Owner round 2026-11-13 (after 3a/3b, verbatim)", items 2–4. Decisions
V1–V16 in the design; the ones that change what was built:

- **No learner «Мои курсы» page or menu item.** `/courses` for a person who learns redirects to `/home` (`#ort`/`#nct`/
  `#other` → `/home#courses`); the sidebar is Главная · Каталог, then the «Мои курсы» list (6 recent rows, «Все курсы (N)»
  → `/home#courses`; hidden with 0 courses). Teachers keep `/courses` as their Teaching list; no "both" case (teachers
  never get Learning, owner 2026-11-12).
- **The catalog is the one way to add a course.** `/courses/choose` and «Подобрать курсы» are removed (`/courses/choose`
  redirects to the catalog); «Добавить курс» on the hub opens the catalog; the hub's empty state has one button «Открыть
  каталог». A new account (sign-up or a new Google account) lands on `/courses/catalog?welcome=1` with a one-sentence
  welcome line and a «×»; "new" is the query parameter only, nothing stored, `?redirect=`/under-14/parent keep
  precedence. `POST /catalog/choose` is removed (S10); `GET /catalog/exams` stays for the chips.
- **«Войти по коду» has one button**, the catalog header's; the «Ещё» sheet, hub, `/courses`, choose-step and
  not-found copies go; the by-code course landing keeps its contextual «Ввести код»; `/courses/join` stays for
  teacher-code links.
- **Phone bar** Главная · Продолжить · Каталог · Ещё (four items; «Курсы» went with its page); «Ещё» = course rows,
  getting started, Pro, install, other areas, account; «Продолжить» with 0 courses → the catalog.
- **Hub group caps** stay (4 cards); «Все курсы ОРТ (N)» expands in place instead of linking to `/courses#ort`.
- **«Сохранённые» → «Повторение»** (ky «Кайталоо», en «Review»), inner tabs «Отмеченные» · «Ошибки», new empty-state
  texts; the URL `/courses/{c}/saved`, tab key and `?tab=mistakes` are unchanged (labels only). The Аналитика tile
  «Сохранено» becomes «Отмечено».
- **Course icons from `courses.subject`**, frontend mapping only (no migration, registry unchanged): math `Sigma`, physics
  `Atom`, chemistry `FlaskConical`, biology `Dna`, history `Landmark`, geography `Globe`, kyrgyz/russian/english
  `Languages`, literature `BookText`; main course ОРТ `Award`, НЦТ `ClipboardCheck`, teacher course `BookOpen`; a 24 px
  cover thumbnail in the sidebar rows when the course has a cover; the default cover's mark is the same icon. The
  graduation cap stays the brand mark only; no course uses it.
- Slices S7 navigation (Opus), S8 Повторение strings (Sonnet), S9 icons (Opus), S10 cleanup (Sonnet); no migration.

## 2026-11-22: lesson quizzes and lesson page design (content studio requests R1–R7, owner-approved)
A quiz has a placement: `tests` (default, unchanged) or `lesson`. A lesson quiz lives only inside Уроки: never in Тесты,
the exam library, home to-do or the student's grades; it opens inside the lesson page and its result leads to the next
lesson. This replaces COURSE_LESSONS_DESIGN L7 («a test placed in a module appears in both») for lesson quizzes only.
Option letters show as А Б В Г Д for ru/ky content (data stays A–E). Lesson pages get Noto Sans, 18 px, a 40 rem column
and seven Markdown-driven components. Detail: `docs/designs/lesson-course-requests.md`.

## 2026-11-22: lesson videos on the platform (content studio request R8, owner's question)
Paid-module videos are MP4 files in the private R2 bucket, played through 20-minute signed URLs for users who may see
the module (no shareable link; not DRM). YouTube/Vimeo links stay for free videos. Limits: 50 MB per file, 3 GB of
live videos per course, the R2 free-tier guard for everything. Possible future cost: R2 read operations beyond
10 M/month (~$0.36 per million) at thousands of daily viewers; nothing paid is enabled. Detail: `docs/designs/lesson-videos.md`.

## Owner 2026-12-03: platform strategy decided (`../archive/2026-12-03_PLATFORM_STRATEGY.md`, "Owner decisions 2026-12-03")
- **End state B.** Render (backend), Neon (database) and R2 (files) stay. The frontend moves from Vercel to Cloudflare
  Workers (OpenNext) before launch, built on branch `cf-workers` and checked per role with the link check on the Workers
  runtime. Production switches only after the owner's OK; Vercel stays deployed from `main` as the rollback for two
  weeks after the switch.
- **$0 work first**, in this order: sweep lock (pooler-safe advisory lock), email off the request path, Dockerfile +
  `render.yaml`, pooler-safe statement timeout; weekly encrypted backup to Backblaze B2 with a restore drill; GitHub
  security switches and a full-history secret scan; the 72-hour regulator step in `runbooks/INCIDENT.md`.
- **Paid plans are prepared, never bought by the agent**: Render Starter, Neon Launch, Cloudflare Workers Paid and the
  exam-day scale-up/down steps are runbooks (`runbooks/PLAN_UPGRADES.md`, `runbooks/EXAM_DAY.md`); the owner pays and
  switches.
- **Frankfurt load test** is prepared (script + cost estimate) and runs only after the owner's OK. Until then the
  platform promises 3,000 concurrent students, not 6,000.
- Supersedes the study's recommendation A (Vercel Pro) and the 2026-11-14 "waiting for the owner" note.
- **`main` moves by fast-forward only** (agent decision 2026-12-03, for the `main` ruleset in
  `runbooks/GITHUB_SECURITY.md`): `main` is merged into `lms` once, then every deploy is
  `git push origin <green lms commit>:main` after CI on `lms` passed. No locally made merge commits on `main`, so the
  ruleset can require the CI checks. Replaces "merge `lms` into `main` from a scratch worktree" in the handoff.
- **Secret scan 2026-12** (`../archive/2026-12-03_SECRET_SCAN_2026-12.md`): one real finding, the old Firebase web API key from 2026-09-29
  (Firebase was removed in Phase 5). Firebase web keys are not secret by design, but the owner deletes the key or the
  unused Firebase project in Google Cloud.

## Owner 2026-12-03: domain bilimspace.org
- **Domain `bilimspace.org`**, bought by the owner on 2026-12-03 through Cloudflare Registrar, in the same Cloudflare
  account as the Workers frontend (zone Active, Free plan; registry expiry 2027-12-03, auto-renew on). Replaces the
  "domain not decided" placeholder of 2026-11-13.
- Addresses: site `bilimspace.org` (Worker custom domain; `www` 301 to it), backend `api.bilimspace.org` (Render custom
  domain, Cloudflare **DNS only**), optional images `img.bilimspace.org` (R2 custom domain), mail From
  `no-reply@bilimspace.org` (Brevo; SPF, DKIM, DMARC `p=none` first), optional `support@bilimspace.org` forwarded by
  Cloudflare Email Routing. Plan and clicks: `runbooks/CUSTOM_DOMAIN.md`, `runbooks/EMAIL_DOMAIN.md`.
- **Order** (agent decision): email moves to the domain now (it moves no user; stops sending from the owner's personal
  Gmail). No web record for `@`, `www` or `api` exists until the owner's OK for the Workers switch; the site, `api` and
  the Render env change on the same day, so students change address and sign in again only once.
- **Email live 2026-12-04**: From `BilimSpace <no-reply@bilimspace.org>` (Render `EMAIL_FROM_NAME=BilimSpace`, the
  owner's choice for the sender name), DKIM/SPF/DMARC pass; Brevo key rotated (`render-2026-12`, expires 2027-12-04).
- Platform name unchanged ("ORT Platform" in code) until the owner decides; renaming is one commit
  (`CUSTOM_DOMAIN.md` phase 3).
- Off-vendor backup live (owner set up B2, age key, Neon role `backup_ro`, GitHub secrets/variables on 2026-12-03;
  `backup_ro` checked from the catalog: member of `pg_read_all_data` only, SELECT on all 78 tables, no write, no CREATE).
  **B2 region is US East (`us-east-005`), not EU Central** as planned: the owner chose to keep it (2026-12-03); every
  dump is encrypted with the owner's age key before upload, so Backblaze holds only ciphertext. First run 2026-12-03:
  `db/ort-2026-12-03-08aaa1883a34.dump.age`, 2,552,522 bytes.
  Sentry EU on (`runbooks/SENTRY.md`, one-shot `SENTRY_SELF_TEST` to prove delivery). UptimeRobot watches `/health`
  (keyword `healthy`) and `/ru/login`.

## 2026-12-04 — Kyrgyz lesson labels and comparison option Г (content studio R9)
- Lesson callout labels (`pages/ids.py`) accept the Kyrgyz book forms: key «Маанилүү(!)», recall «Эскертүү», check
  «Тапшырма»; «Эмне үчүн?» already matched (trailing `?!.:` is trimmed). **Agent decision:** the book forms are the
  canonical (shown) ky labels; the provisional «Негизгиси», «Эсиңе түшүр», «Өзүңдү текшер» stay accepted and now
  show the book form, so all ky pages use one wording.
- ky comparison option Г text (player, review, previews): «Бар болгон маалыматтын негизинде аныктоо мүмкүн эмес»
  (book wording) instead of «Маалымат жетишсиз». Stored keys and imported question text are unchanged.

## Owner 2026-12-04: platform name BilimSpace

- The platform name is final: **BilimSpace**, the same spelling in en, ky and ru. Changed: `common.appName` in
  `en/ky/ru.json` (header, student sidebar, footer, auth pages, browser tab titles, root `<title>`, PWA manifest name
  and iOS home-screen title), `email_service.APP_NAME` (auth, invitation, teacher and listing emails; the
  `EMAIL_FROM_NAME="Platform"` default still means "use APP_NAME"), `PROJECT_NAME` (FastAPI title, `/health`
  `service`; UptimeRobot checks only the keyword `healthy`) and the `MFA_ISSUER` default. Generic uses of
  «Платформа» stay (`courses.home.providerPlatform`, `landing.footer.platform`, `platformAdmin.catalog.platform`,
  `organizations.kind.platform`, `examTemplates.scope.platform`, the platform organization's name). Existing MFA
  entries in authenticator apps keep the old label ("ORT Platform") until the person re-enrolls. The Google OAuth
  consent screen app name is BilimSpace (owner sets it in Google Cloud). ORT baselines re-recorded for the brand text
  (`docs/phases/ORT_BASELINE/README.md` history).

## Owner 2026-12-04: frontend on Cloudflare Workers, bilimspace.org live
- Owner OK for the Workers switch (Workers Paid on, spending limit set by the owner). Site `https://bilimspace.org` on
  Worker `ort-web` (OpenNext), `www` redirects; API `https://api.bilimspace.org`. Vercel stays deployed and untouched as
  the rollback for two weeks (until 2026-12-18); the owner then decides about it.
  **Replaced 2026-12-05** by "Owner 2026-12-05: Cloudflare Workers is the only frontend" below.
- Checks before calling it live: the per-role link check, ORT exam rules, login, student links and lesson video e2e (18/18)
  ran on the same build deployed to Cloudflare (temporary worker, seeded test backend; the suite needs its seeded data, so
  it cannot run against production accounts); on production, every public page at 375 and 1440 px without console errors,
  CORS, `www` redirect, uptime workflow; the owner checked login, sign-up email and a lesson video.
- Email Routing: `support@bilimspace.org` forwards to the owner's inbox; `no-reply@` is dropped; one SPF record
  `v=spf1 include:_spf.mx.cloudflare.net include:spf.brevo.com ~all`.
- Agent decision: release of grades locks a chunk's ids before the UPDATE (a CI flake showed the one-statement form could
  stop early on Postgres; `grading/actions.py`).
- Cloudflare Web Analytics (automatic RUM beacon) stays **off**: no third-party tracker on the site (landing D5 counts
  visits first-party).

## Agent 2026-12-05: usage and cost monitoring (owner item 9; `docs/archive/2026-12-05_USAGE_MONITORING_DESIGN.md`)
- Defaults taken for the design's owner questions (the owner may change any): Q1 the database keeps 50/70/85 + exams-
  that-fit, every other plan metric 70/90; Q2 `WORKERS_BILLING_DAY` / `SENTRY_BILLING_DAY` = 1 until the owner sets the
  renewal day; Q3 a metric that stays at or above 70 % mails again once a day; Q4 alert check every 2 hours
  (`usage-alerts.yml`); Q5 GitHub token optional; Q6 Render scoped key with Services/Deploys/Monitoring Read (not the
  "Read only" preset); Q7 Sentry card now; Q8 Vercel card until 2026-12-18.
- Brevo: a separate restricted read-only key `BREVO_PANEL_API_KEY` for the panel; the sending key is not reused (falls
  back to it until the owner creates the new one).

## Owner 2026-12-05: Cloudflare Workers is the only frontend (replaces "Vercel kept as rollback for two weeks")
- Switch recorded as **done**: the owner checked login, the sign-up email (link to bilimspace.org) and a lesson video on
  bilimspace.org; Web Analytics off, domain auto-renew on, UptimeRobot on `api.bilimspace.org/health` and
  `bilimspace.org/ru/login`.
- **Vercel is no longer a live rollback.** Deploys of the frontend come from **Workers Builds** on `main` (Cloudflare's
  own build token, so they keep working after the owner's personal token expires on 2026-12-18); confirmed by one test
  deploy before Vercel was touched. Then the Vercel project is disconnected from GitHub, and its last build redirects
  every path of `ort-platform-nu.vercel.app` permanently (308) to `https://bilimspace.org` (free on Hobby via
  `vercel.json`); that build stays frozen.
- Vercel removed from CI, docs, runbooks, `AGENTS.md`, the handoff, the Admin → Services panel (card, alerts, settings
  `VERCEL_*`) and the privacy policy's list of hosts (website: Cloudflare). Previews and tests run on Workers only
  (local workerd preview, temporary `ort-web-e2e` worker); **agent decision:** Workers Builds branch previews stay off
  (their `*.workers.dev` origin is not in the API's CORS list, and they spend build minutes).
- Safety net: roll back to an earlier Worker version (`runbooks/CUSTOM_DOMAIN.md` "Rollback").
- **Vercel deletion moves from 2026-12-18 to 2026-12-11**: if bilimspace.org runs cleanly until then, the owner deletes
  the Vercel project and Render `ALLOWED_ORIGINS` becomes `https://bilimspace.org,https://www.bilimspace.org`.

## Owner 2026-12-05: admin fix round (accepts `docs/archive/2026-12-06_ADMIN_REVIEW_2026-12.md`)
- Two sessions: session 1 = rows #1–#7, #15–#26 (broken + small); session 2 = #8, #9, #10, #12, #13, #14 (plan in the
  handoff §0). #17: «Сделать преподавателем» and «Добавить в организацию» go into the «…» menu, «Выдать Pro» is the main
  button for students (teacher and student accounts stay separate).
- #11 (sales view) moves to the Finik payments work: it counts real Finik payments first, then gift codes and manual
  grants. Manual Pro and gift codes stay (support, refunds, school invoices, promotions).
- #25: the platform organization is named **BilimSpace** (production row renamed 2026-12-05 after backup branch
  `backup-2026-12-05-before-org-rename`; `PLATFORM_ORG_NAME` default changed in code).
- Neon (owner: "delete not required branches"): deleted `triage-2026-11-12` and the backups before migrations
  0031–0034 (3+ weeks old, production 3–6 migrations past them); kept the 4 newest backups (0035, 0036, zero-cost,
  0037). Neon 6/10 after the new backup.

## Agent 2026-12-06: admin fix round session 2 (#8, #9, #10, #12, #13, #14)
- #8: «Требует внимания» reads the stored Services snapshots only (no provider call); one row per card at yellow or
  red (its worst metric; Neon and R2 storage stay on their own rows), one backup row (> 8 days, none yet, failed), two
  deletion-request rows (overdue; due within 3 days).
- #12: the 30-day chart counts UTC days; "active students" = a non-preview attempt started or submitted that day;
  the legend shows the busiest day. On an overview error the chart is hidden (one retry, in the attention card).
- #9: the platform admin adds a person to a published course as a **student** only (same rules as an invitation:
  limit, one enrollment per course, people who teach cannot be students) and removes any active enrollment except the
  course owner's; both audited on the person (`user.enrollment.add` / `.remove`).
- #10: the audit person filter = the person acted, or the entry is about them; dates are whole UTC days, inclusive.
- #13: «Открыть курс» shows only when the admin can read the course through the normal course routes (org admin or
  enrolled); platform admins get no new course access.
- #14 platform announcements: ru text required, ky/en fall back to ru; banner for students only (not teachers);
  email optional, sent by the 2-hourly `usage-alerts.yml` run, at most `ANNOUNCEMENT_EMAIL_DAILY_LIMIT` = 200 a UTC day
  (Brevo free = 300/day for all mail; 100 stay for codes and resets) and 50 a run. Recipients: active students with a
  verified email, not teachers, guardians, platform admins, test students, or minors waiting for guardian consent.
  Service messages only (new tests, downtime): no unsubscribe link yet; add one before any marketing email.

## Agent 2026-12-06: student UX review Part 1 (`docs/archive/2026-12-07_STUDENT_UX_REVIEW_2026-12.md`)

- **SUX-1** The student sidebar «Мои курсы» keeps the server order and is never reordered by recency (owner: "enrolled
  courses should stay in a stable order"; replaces STUDENT_IA_DESIGN N3 "recent first"). Recency stays in «Продолжить».
- **SUX-2** A student sees a lesson course linked to an exam only when enrolled in it or able to join it by the open
  join rules (`enrollments.service.open_joinable`); staff and admins of the exam course see every linked course.
- **SUX-3** The test player always offers «Сохранить и выйти» (except preview). It never pauses anything: for timed
  tests the dialog says the timer keeps running; ORT sections stay forward-only with absolute server deadlines.
- **SUX-4** A video item needs an explicit name; the file name is never used as a title.
- **SUX-5** Kyrgyz text months are built from CLDR data when the browser has none (`formatDateIntl`, Chrome).
- Part 2 (items 3, 4, 5, 7, 9) waits for the owner's choice; the content rules for the studio are in
  `docs/rules/CONTENT_STUDIO_GUIDE.md`.

## Owner 2026-12-06: student UX review Part 2 choices

- 3B now, 3C with item 4; 4C; 5C with option A's player; 7B; item 9 direction «один экзамен — одно пространство» in three
  steps. `mock_lesson_*` and `mock_lessons_*` are the approved step 1 design; `mock_exam_space_*` the step 2 direction.
- Step 1 builds without another design review (design `docs/designs/student-lessons.md`, decisions §1 there).
  Inline checks never send keys/explanations before the answer; attempts kept; retries rate-limited. Subject and stage
  are stored module data (migration 0039); title fallback only for existing content until the studio re-uploads.
- Step 2 (exam space) is designed first and shown to the owner: `docs/designs/exam-space.md`. «Прогноз» only after
  ≥ 1 full mock, labelled an estimate, shown as a range.
- Data (done 2026-12-06, Neon backup `backup-2026-12-06-before-cleanup-and-step1` br-small-hall-b2x47oao): «1st quarter»
  module + its «watch» link soft-deleted in «ОРТ (на русском)»; the «l02_pace» item and video soft-deleted.
- «Подготовка к ОРТ (рус.)» stays private and «ЖРТга даярдоо (кырг.)» a draft until their videos are uploaded and step 1
  is live; the agent tells the owner when both hold.

## Agent 2026-12-07: student step 1 journey fixes (`sux-fix1`)
- A lesson check (`placement = lesson`) follows the module that holds it: a free module opens it, a Pro module needs
  Pro; its own `access_tier` is ignored then (all 222 production checks are `paid`, the platform default, which closed
  free-module checks to non-Pro students). A lesson check **no module holds** keeps its own tier, so an unplaced paid
  quiz is never open for free. Same rule in the start, the resume of an open attempt, the lobby and the student list.
- One Pro label everywhere: «Открыть всё с Pro» / its ky and en strings (`access.unlockPro`).
- The in-text callout «Проверь себя» is shown as «Подумай сам» / «Өзүң ойлонуп көр» / «Think first» (the inline check
  keeps «Проверь себя»); old Markdown labels stay accepted and stored HTML is relabelled when read.
- The inline check keeps its own state once an attempt is loaded: the last answer's verdict stays above the result.
- Neon (owner 2026-12-07 "delete not important and not required branches"): kept production + the 4 newest backups
  (`backup-2026-12-07-before-step1-0039` br-patient-sound-b2p5anfb, `…-12-06-before-cleanup-and-step1`,
  `…-12-06-before-announcements-0038`, `…-12-05-before-org-rename`); deleted the review copy
  `review-2026-12-06-student-ux` and the backups before 0035, 0036, zero-cost and 0037. Neon 5/10.

## Agent 2026-12-07: mobile review (owner job 1, `docs/rules/MOBILE_REVIEW_2026-12.md`)
- Phone type scale as tokens (`text-display/title/heading/body/ui/meta`, `p-card`, `px-page`, `gap-section`), phone
  values below 640 px, desktop values unchanged; shared components use them so new screens get them automatically.
- Body and lesson text 16 px on phones (lesson text was 17); headings 22/18 px; button labels 15 px on 44/48 px
  targets; inputs never under 16 px. No automatic hyphenation in headings (it split short words like «сколь-ко»).
- One surface level on phones: lesson cards, the exam question, the inline check and the mock lobby start block are
  not boxed inside another box.
- Student tab bar 56 px (was 64). The course title shows once on phones (the top bar), also between 640 and 1024 px
  where the top bar is shown.
- Exam player on phones: exit is an icon with the accessible name «Сохранить и выйти» (it still asks before leaving);
  Column A / B side by side when both are short; ORT exam rules unchanged; 13 + 8 ORT phone baselines re-approved.
- KaTeX loads only when a text has `$…$`. The next speed step (cached bootstrap, render last known content at once)
  is proposed, not built. `interactive-widget=resizes-content` not set: the player's bottom bar would ride above the
  keyboard and cover the answer.

## Agent 2026-12-07: step 2 E1 (owner answers to EXAM_SPACE_DESIGN Part D, see its Part E)
- Implicit lesson-course enrolments are created by write hooks + a migration fill; the GET keeps a logged fallback
  (`exam_membership_missing`) for paths without a hook (organisation resumed). Eligibility = the existing student rule
  (linked, published, open-joinable, no enrolment limit): a private lesson course gets no rows.
- With the flag off for a student, `source = 'exam'` rows are invisible on every student screen (home, catalog, course
  page, lesson list, announcements); a hand join turns such a row into a normal one. Staff counts and rosters include
  implicit rows.
- Flag `LMS_EXAM_SPACE` off / allowlist / on; allowlist in `platform_settings`, edited by a platform admin, audited.

## Owner 2026-12-07: diagnostic onboarding and course generality (both designs approved)
Designs: `docs/designs/diagnostic.md` (Part E), `docs/designs/course-generality.md` (§8).

Diagnostic (Part E):
- Q1 48 questions, 2 per topic, presented as **5 short blocks with minutes per block**, not one 45-minute test; the
  first screen offers «start with block 1 now». A student who stops after any block gets a useful partial plan at once,
  other parts «не измерено». The agent proposes the cleanest way with the existing attempt engine and tells the owner
  before building if a better option exists. Minutes shown must be honest: per-part estimates now (55 s per item is too
  optimistic for Чтение), replaced by real median times once 50 students finished a block. Log block-level
  started/finished to see drop-off (decides later whether a 24-question form is needed).
- Q2 skippable with a nudge on «Сегодня»: yes.
- Q3 retire m00 l04/l05 as lessons, reuse their 40 items. **Diagnostic items are never stored in the public repo**
  (tests use synthetic items).
- Q4 time-budget demotion to «если останется время» (never weak/unmeasured): yes.
- Q5 «Уже знаешь» only on strong evidence: yes, plus: a module never becomes `known` from its own lesson checks alone;
  evidence must include the diagnostic, a review quiz, practice or a mock (unit test).
- Q6 teacher view per student only in v1; Q7 ask exam date + weekly hours; Q8 forecast untouched: yes.
- Q9 **changed**: no retake on the same form (after «Разбор» the answers are known). «Пройти диагностику заново» only
  when a second form exists (forms ≥ 2), then 30 days / 50 % of the plan; until then no retake button.
- Q10 one shared ORT topic list, studio drafts, admin approves: yes. Q11 source weights 1.0/1.0/0.8/0.5 in one file,
  reviewed after the first 200 students.

Generality (§8): Q1 hide subjects in ordinary courses now, teacher-defined parts (G3) later; Q2 one shared ORT topic
list, studio drafts, admin approves; Q3 store subjects then remove title guessing, **dry run first, report to the owner
before writing**; Q4 exam family = profile; Q5 keep ORT section keys already used in ordinary courses, no data change.

Order: (1) G0 now, coordinated with E2 (shared plan components; E2 accepts `subject: null`); (2) G1 before E3 (E3 reads
the profile, no new ORT constants); (3) legal drafts (one session) before G2, listing the new personal data (topic
estimates, study plans; users mostly minors); (4) G2, then D1 → D5 behind `LMS_DIAGNOSTIC` (owner + test accounts
first); (5) then Finik, content protection audit, landing page.

Gate before the diagnostic is on for everyone (in the design; on Admin → Services if cheap), per exam language:
plan-coverage clean (no topic without a module, no module without topics, diagnostic coverage complete); that
course's lesson videos uploaded; ≥ 1 full `ort_main` mock in production; owner completed the journey on a phone at
360–412 px.
- Topic list (owner 2026-12-07): the studio's draft (`~/ort-content-studio/work/diagnostic/topic_list_draft.*`, 24
  topics 1:1 with the official classifier, 9 ky titles as drafted) is approved. `weight` = expected items per test per
  language `{ru, ky}`; diagnostic items in the topic's own part format; form A = 50 items (analogies 4, completion 2,
  others 2). Agent review: topic→lesson links carry `role: primary|secondary`; the plan points only to primary
  lessons; strategy/method modules are never primary; plan-coverage = ≥ 1 primary lesson per topic per course.
- Diagnostic follow-up (owner 2026-12-07, on design v2 C.0): (a) five per-part blocks, but easy and continuous: one
  «Начать диагностику» runs block after block without returning to a list; between blocks the student may stop
  («Закончить сейчас» / «Сохранить и выйти») and resume from the next block; (b) ≈ 73 min total shown per block;
  (c) form A 50 items weighted by exam frequency: solids, systems, Pythagoras 1 item each; expressions/powers,
  equations/inequalities, numbers 3 each; others 2. The diagnostic must resemble the official ORT (official formats,
  part order, item style) while mapping to our course's lessons to build the path.
- Legal (owner 2026-12-08): the platform agent reviews the legal drafts in `docs/legal/` instead of waiting for a
  lawyer for now: a review pass against the Digital Code and the code facts, then fixes to the live texts (README
  mismatches a–f: missing processors/data, one checkbox for policy+terms and no separate cross-border consent, 14+
  withdrawal only by deletion, no paid-access/refund terms, backup period). Drafts stay marked as not legal advice; a
  lawyer can still check later.
- Module subjects (owner 2026-12-08, generality Q3 after the dry run): the platform writes no title guesses; the studio
  stores `subject` on every module of both lesson courses via the §6 contract; once every ORT/ORT-linked module has a
  stored subject, the title guessing is removed from the code.
  Done 2026-12-08: every live module has a stored subject; title guessing removed (`modules/plan.py`), a module without
  one has no subject; `scripts/subject_backfill_report.py` deleted.
- Ky form A v2 (owner 2026-12-08): «өсүп жетилгенден»; q44 replaced by a ready book punctuation question; the «ыкта-»
  sentence rewritten in plainer Kyrgyz; other phrases kept.

## Agent 2026-12-08: diagnostic D4/D5 (session 4)

- **Form of address:** every student screen speaks «вы» (ru) and «сиз» (ky), as the existing student area already did
  (0 informal strings before D5). The D5 plan screens were first written in «ты»/«сен» (an orchestrator brief error) and
  were converted; design-doc labels like «скорее знаешь» read «скорее знаете» / «билесиз окшойт». Owner can overrule
  (then the whole student area changes together, never one screen).
- **UX rules for the diagnostic and plan screens** follow `docs/research/DIAGNOSTIC_UX_RESEARCH.md`, with three
  rulings: the onboarding keeps the owner's single «Начать диагностику» (not «Начать блок 1»); no «Что изменилось»
  list (no band history in the API); the «Сегодня» nudge closes with «×» for 7 days instead of a 14-day decay.
- **Diagnostic blocks are served only by `/plan/diagnostic/start`**: the generic start route and the lobby answer 404
  to students for `placement = 'diagnostic'` (deployed 7c9221c).
- **Leak gate `no_leak`**: the go-live gate fails while any diagnostic item's text (stem + options + image) also sits
  in a published, reachable non-diagnostic assessment of the exam or its lesson courses. Switch-over agreed with the
  studio: ru m00 l04/l05 lesson quizzes are unpublished in the same step that turns `LMS_DIAGNOSTIC` on for everyone
  (owner OK in the studio window). Pick-from-bank items are not compared.

## Agent 2026-12-08: step 2 E4 (hub, catalog, duplicates; `EXAM_SPACE_DESIGN` C.5)

- **The catalog rule follows the viewer's flag until E5.** The catalog is signed-in only, so the server knows the
  viewer: with the exam space on for the viewer, an implicit lesson course of an exam (linked to a live published exam,
  open-joinable: the courses an exam student is enrolled in implicitly) is no entry of its own; the exam's card counts
  its lessons and tests; its landing names the exam and the page redirects there. Flag off: the catalog as before. A
  lesson course that is linked but not open-joinable (code, application, seat limit) stays an entry (joining the exam
  does not enrol in it).
- **Hub card «Далее» is the space's rule from one bounded read** (`exam_prep/hub.py`, same statements for 1 or N exams):
  open test attempt → the study plan's step or the first not-done lesson (Pro marked) → the mock when no lesson is left
  → «Откройте Путь». Two simplifications, because the card only names the step and opens «Сегодня»: an open attempt of
  a Pro test is named whatever the pass, and the mock step has no minutes/lock. Progress = requirements done over the
  exam's lesson courses (the course cards' rule).
- **«Начало работы» sidebar checklist is hidden for flag-on students** (B.1 step 3: its goal link pointed to the old
  Обзор's `#goal`; «Сегодня»'s «Далее» carries the first steps).
- The flag's allow-list read adds one primary-key statement to `/me/home`, `/me/home/courses` and the catalog reads in
  `allowlist` mode (statement-count tests allow it); it goes with the flag code one release after E5.

## Agent 2026-12-08: Legal L1 (review of the drafts, live texts, separate consent; `docs/legal/REVIEW_2026-12.md`)

- **Separate consent:** sign-up, the age-band step and the re-consent screen show two required boxes: (a) the terms and
  the privacy policy, (b) the consent to processing and storage abroad (new policy kind `consent`, migration 0043).
  Each document is its own `consent_records` row with its version (Digital Code Art. 79(3): a bundled consent is void).
- **Live texts:** privacy v3, terms v2, consent v1 (all `requires_reconsent: true`), guardian_consent v2 (no
  re-consent: there is no parent re-consent path; open question). Still `draft_legal_review` («not checked by a
  lawyer»). Paid access and refunds live **inside terms v2** (sections «Бесплатное и платное», «Отказ от доступа и
  возврат»), not a separate `offer` kind: one document fewer to accept; `PUBLIC_OFFER.md` stays the full draft for
  when online payment starts.
- **Re-consent:** a client-side screen in `LmsShell` (`ReconsentGate`) for 14+ accounts with missing documents, both
  boxes, never over `/privacy`, `/policies`, `/parent` or a test; the server keeps serving them meanwhile (their older
  consent stands until they answer).
- **Withdrawal by a 14+ person** (`POST /me/privacy/consents/withdraw`): state `withdrawn`, the account is restricted
  to the privacy screens by the existing gate (an open attempt still finishes), a linked parent's reads answer 403
  `student_consent_withdrawn`, and a deletion request opens (due `DATA_REQUEST_DUE_DAYS`); giving the consent again
  cancels that request; while withdrawn the deletion cannot be cancelled otherwise (Art. 83: delete once consent is
  withdrawn). Policy and terms cannot be withdrawn on their own (leaving them is deleting the account).
- **`DATA_REQUEST_DUE_DAYS` 30 → 7** (Art. 73: 7 working days; Art. 83: «немедленно»). Owner: check that Render has no
  override of this variable.
- **Parent consent for under 14** stays as it is (mechanism unchanged); only its text gained the countries abroad.
- **Operator details live in one public file:** `backend/app/lms/privacy/policies/operator.json`. Its values
  are empty for now and appear as «[будет указано]» in the policy texts; the substitution happens when a text
  is served. The owner fills the file. The first filling needs no new version. A different operator does need
  one, with re-consent. See `docs/legal/README.md`.
- **Accommodation note hint:** «Не записывайте здесь сведения о здоровье» (Art. 80). It is a hint only; the
  server has no rule for it.

## Agent 2026-12-08: content protection CP-1 (`docs/designs/content-protection.md`)

- **Limits (per user unless noted; sized for a real student, they only stop scripts):**
  item checks `POST /attempts/{id}/items/{pos}/check` 30 a minute and 600 a day (every check reveals a key; 30/min =
  one answer per 2 s, 600/day ≈ 10 h of one question a minute; a lesson check through `/check` counts too, while
  `/inline/answer` keeps its own 30/min answer and 5/day start limits);
  new student attempts 150 a day across every assessment, on top of 20 per 10 minutes (a set every 5 min for 12 h;
  staff previews are not counted); content reads (attempt content, review, practice feedback, page, modules outline,
  course file download/content, video play) 300 a minute, in-process (no database write per read on the 2 + 3
  connection rate-limit pool; production runs one worker, so it is effectively global); registrations per address
  120 an hour (unchanged: schools and mobile carriers share an address) and 300 a day (new). Every refusal is 429
  `rate_limited` with `retry_after_seconds`; the UI shows the existing message and now words long waits in minutes or
  hours. A full 1,000-question bank with keys now costs about two account-days instead of two hours.
- **At most 3 accounts per mailbox (orchestrator 2026-12-08):** `users.email_canonical` (migration 0044, backfilled,
  non-unique index): lowercase, `+tag` dropped for every provider, Gmail/Googlemail dots ignored and one domain. The
  stored address is unchanged and is what sign-in and mail use. People keep separate accounts on one mailbox on
  purpose (teacher and student are separate accounts; production already has one mailbox with 3 live accounts), so
  an alias is allowed until the mailbox holds `MAX_ACCOUNTS_PER_MAILBOX` (3, config) live verified accounts; the next
  registration, e-mail verification, social sign-up (or link of an unverified pre-registration) or e-mail change into
  it is refused with its own code `email_mailbox_limit` («С этого адреса уже создано максимальное число аккаунтов…»;
  register/verify 400, social sign-in 409, e-mail change 409). The exact same address keeps today's «email taken».
  Mailboxes already over the cap are left as they are (nothing merged or disabled).
- **Locked Pro steps** of the exam space and the hub carry no link, URL, page/file id or URL fallback title (the
  outline's rule). **Video URLs** live 300 s (was 1200); the player already refreshes 60 s before expiry and on an error.
- **Shared-bank content (M4):** `GET /org/{org}/shared-banks/{bank}/questions|passages` only for the staff of the
  bank's course and the teachers of the tree (an active `teacher` membership); a pure org admin gets the list, the
  counts and the bank row (403 `shared_bank_content_forbidden`). **Decided (orchestrator 2026-12-08):** org admins
  keep editing, and so reading, the shared banks of their own organization through the course routes (Phase 9 P9-2,
  `content/permissions.can_edit_bank`): they are trusted organization staff; only the `/org` reading routes are
  restricted.
- **Unplaced content of platform courses (M5):** in a course of the platform organization a page or course file that
  no published item of a published module references answers 404 to students (an unpublished Pro module or a paid
  PDF not yet placed is not readable). The course home page (`home_kind = page`, any language variant) stays readable.
  Teacher and organization courses are unchanged (their teachers use loose pages and files on purpose).
- **`Cache-Control: no-store`** is now the default for every authenticated API answer of any content type; routes that
  set their own policy keep it (the exam payload's `private, no-cache` + ETag, media).
- **Kept as they are:** diagnostic review keys stay shown after submit (owner Q9: one form per account, a retake only
  on another form; L1); the org admin's join-as-teacher stays (design A13, audited: an org admin answers for the
  organization's courses and must be able to step in as a teacher, and every join is in the audit log; L3).

## Owner 2026-12-08: consistency audit brief (`docs/state/CONSISTENCY_AUDIT_2026-12.md`, `docs/rules/UI_CONTRACT.md`)

Stated by the owner in the audit brief. The build waits for the owner's OK on the audit; open points are D1–D6 there.
- **Stop new features** until the audit is answered. **Do not merge `landing-3c`** (its screenshots show screens
  that will change).
- **Never reorder modules.** Studio order is the teaching order; the plan only adds marks. One «Начните здесь»
  (the earliest weak module in course order); other weak modules get a quieter mark. «Далее» follows the same rule;
  a free student is never shown a wall of locked modules first. This **replaces** DIAGNOSTIC_ONBOARDING_DESIGN A.6/C.5/C.6
  ("weak modules first inside each stage") and EXAM_SPACE Q3 for locked steps.
- **Tabs:** «Путь» is renamed back to «Уроки»; «Повторение» becomes its own tab again (reverses EXAM_SPACE Q9/Q10).
- **Question screens (preference):** one question card everywhere; every test (mocks, module reviews, diagnostic)
  uses the one full-screen player with settings; only short lesson checks stay inline.
- **Internal names:** every test keeps its internal code (staff and admin only, searchable, unchanged) and gets a
  required student display title; student screens and student API responses use the display title only.
- **Helper texts:** if an element needs a sentence to explain it, redesign the element; hide empty cards instead of
  explaining them; help only where a number could mislead (forecast), behind a «?».
- **Language:** one switcher, in the header (the footer switcher goes).
- **Process:** `docs/rules/UI_CONTRACT.md`, referenced from AGENTS.md; the handoff holds current state only (old notes in
  `docs/archive/`). Docs reorganisation only after the owner's OK, `git mv` only, moves and link fixes in one commit,
  nothing deleted, runtime/CI readers checked, AGENTS.md / CLAUDE.md / backend / frontend / served policy files not
  moved, CI green and no broken doc link afterwards.

## Owner 2026-12-08: answers to the consistency audit (D1–D6)

- **D1 «Не знаю — дальше»: removed everywhere, including the diagnostic.** A student can still press «Далее» without
  choosing; an empty diagnostic answer is never counted as wrong (unchanged estimate rule). The diagnostic runs in the
  one player with **no question map and no flag** (audit §2 accepted).
- **D2 test junk: permanently delete** the 3 deleted test mocks («ОРТ: ort_coomo_101_ru_mf_n», «101_coomo», «asa»)
  with their attempts, banks and files, and the other test junk from audit §5 (course «цоомо», code-named course
  files, video `l02_pace`). Only testing data, no real students yet. Conditions: Neon backup first; the owner sees the
  exact list and counts and the confirmation that no real student's data is in it **before** anything is deleted.
  Also add the filter: mistakes and accuracy from any mock deleted in future are hidden automatically.
  Neon branches: OK to delete the oldest backup branches needed to make room, **keeping the 4 newest**; report which.
- **D3 «NN.»: both.** The studio removes «NN.» from the stored titles, and the platform always strips a leading «NN.»
  for students as a safety net (replaces STUDENT_STEP1_DESIGN §1.2 "strip only while the module has no subject").
- **D4 «Далее» for a free student:** the first module they can open, plus one quiet line «Pro открывает N модулей со
  слабыми темами». Never a locked module first.
- **D5 docs:** go on the structure and the move with the safety plan of audit §11 (nothing deleted; old files to
  `docs/archive/`). The stale copies in `.claude/worktrees/` may be cleaned after checking that each worktree is merged
  and has no uncommitted work.
- **D6 build plan:** studio data fix first, then session A, then B, then C; one session at a time, each ending with
  "done, safe to /clear".
- **Addition to session A: reading passages always show line numbers** in the margin (every 5th line: 5, 10, 15…)
  wherever a student sees a passage: mocks, tests and quizzes in lesson courses, module reviews, lesson checks, the
  diagnostic, the result review and the mistakes list; passage images everywhere. Part of the one question card (one
  `PassageView`), with a test. (Owner's hypothesis: numbering follows the course template instead of the exam profile;
  a lesson course linked to an ORT exam must get the ORT passage style. The agent may propose another trigger with
  reasons.)
- **Studio brief now** (`ort-content-studio-22`): audit §1 data fix; afterwards the agent re-runs the production
  counts («привязано проверок: N из 365») for the owner.

## Agent 2026-12-08: session A4 (internal test code and required display title; migration `0045_assessment_code`)

Implements the owner's «Internal names» rule (audit §5.3).
- **`assessments.code`** VARCHAR(120) NULL; Postgres CHECK `^[a-z0-9][a-z0-9_.-]*$` (SQLite: the GLOB equivalent),
  partial unique index on live rows, `lower(code)` index. Set while empty by any editor; once set only a platform
  admin (the DB flag) changes or clears it (403 `code_locked`); 409 `code_taken` on create, patch and restore. A
  code-only change needs no republish. Staff responses carry it (`AssessmentStaffSummaryOut`/`AssessmentStaffOut`,
  quiz-editor usage rows, admin «Платные экзамены» rows); student schemas never do. Staff test list and the admin
  exam list search code and title (`?q=`). `QuizStatsOut` carries no title, so it did not gain the code.
- **Backfill** (in the migration): the single sourced bank's `source_id` (question items' banks plus pick banks),
  then «ОРТ: <code>» titles; one row per code, live rows first. Measured on production 2026-12-08 before writing it:
  368 rows would be filled (222 live published, 143 live drafts, 3 deleted drafts), 0 collisions, 0 rows drawing
  from two sources, 0 «ОРТ: <code>» titles left (the 3 code-titled mocks were deleted today).
- **Publish refusals** (staff publish and the diagnostic import publish; practice sets are untouched): 422
  `title_required` (course default language and every `assessment.languages`), 422 `title_looks_like_code` (title
  equals the code, or fully matches `^[a-z0-9]+(_[a-z0-9]+)+$`). Checked on production first: 0 of 229 live
  published tests would fail at their next republish.
- **Diagnostic** default block titles «Диагностика: <part name>» in the bundle and course language (labels copied from
  the frontend `sections.*`); a re-upload replaces the old «Диагностика · math_1» default; block code
  `<source_id>.<part>`.
- **Bundle/studio contract**: `docs/rules/BUNDLE_FORMAT.md` §3.3, `docs/rules/CONTENT_STUDIO_GUIDE.md` §2.
- **Guards** (`backend/tests/lms/test_assessment_code.py`): the schema walk over every student-policy route plus the
  student models of the mixed staff/student routes (no field `code`, `source_id`, `source_ref`, `external_id`,
  `bank_title`; the guardian `PairingCodeOut.code` is the one allowed `code`); the canary `zz_canary_code_1` /
  «Пробный ОРТ №1» over every student GET route; the publish refusals.

## Agent 2026-12-08: session A (one test-taking experience; audit `docs/state/CONSISTENCY_AUDIT_2026-12.md`)

- **Passage line numbers (owner addition):** a passage with `[N]` markers is always numbered from them and the markers
  are always stripped, on every screen and in every course (every cited production passage has markers: 46/46);
  without markers the server-resolved `passage_display` decides, falling back to the **exam profile** (a lesson course
  linked to ORT gets ORT's numbered style), and un-marked text is numbered only when it looks printed (≥ 10 lines,
  median ≤ 70 chars) so paragraph texts never show a misleading «5». Fixed a live bug: 24 lesson quizzes and the ru
  diagnostic showed raw «[5]».
- **Language (A1):** `/` sends to the saved language through a tiny inline script (pages are static on Workers; the
  preference already lives in localStorage); the installed app starts at `/?go=home` → `/{saved}/home` (it was fixed to
  `/ru/home`).
- **Staff link warnings (A1):** `GET /courses/{c}/content-links` (staff) and the plan-coverage/gate card count
  unattached lesson checks, reviews filed as lesson and unattached videos; the teacher course page shows one warning line.
- **Internal code (A4):** migration `0045_assessment_code` backfilled 368 codes from the single sourced bank; publish
  refuses an empty title (`title_required`) or a code-like one (`title_looks_like_code`); 0 of 229 live published tests
  were affected. ORT part names live in the ORT profile (`Part.titles`).
- **Player settings (A3):** the server sends `player` on every attempt (modes exam / test / practice / diagnostic; ORT
  pinned by a contract test). Practice hides the flag. In the diagnostic block-end sheet the secondary button is
  «Продолжить позже» (it submits the block); the top-bar «Сохранить и выйти» keeps a block open. A resumed block opens
  at its first unanswered question. `DiagnosticRunner` deleted.
- **Baselines:** ORT answer-review baselines (4) re-approved for the А–Г review rows; the general scrolling-player
  baseline re-recorded (stale since 2026-11-02: palette, type tokens, Save-and-exit, Cyrillic letters).
- **Kept for later:** comparison answer labels in the test's language (would change the ky ORT baselines; needs the
  owner's ky wording), code on `QuizStatsOut` and the import summary.

## Owner 2026-12-09: one student view (exam space on for everyone)

- **Problem (owner):** student azhybaevbaktynur3@gmail.com saw the old layout (3 courses in «Мои курсы»; «ОРТ (на
  русском)» → Уроки showed a card that opened the separate course «Подготовка к ОРТ (рус.)», lesson counts 193 / 204 /
  220 on different screens), while the owner's test account saw the exam space. Cause: the exam space was on only for
  the allow-list (one account), not a code bug.
- **Done (agent, owner asked to fix the two views):** `platform_settings` `features.exam_space.mode` = `{"mode": "on"}`
  (written by SQL, so there is no `features.exam_space_update` audit row; Admin → Services shows «Для всех»). Verified on
  production with a non-listed student: hub shows «Мои экзамены» with 2 exams, `/courses/{exam}/lessons` and the prep
  course URL redirect to the exam's «Путь». Undo: «Выкл.» / «Только список» in Admin → Services. The diagnostic flag is
  unchanged (allow-list).
- **Main courses (owner: «two languages, Kyrgyz and Russian ORT»):** «ОРТ (на русском)» `f2a2186b` and «ОРТ (на
  кыргызском)» `faf4c969` are the main courses; mocks and the diagnostic go there. The content studio uploads lessons to
  the linked lesson courses «Подготовка к ОРТ (рус.)» `4d064ee8` and «ЖРТга даярдоо (кырг.)» `06b0955e` (draft), which
  the exam space shows inside the exam. No new lesson course per language; no data was moved.
- **Next:** flag-code removal one release later (`docs/designs/e5-rollout.md` «Follow-up»); the studio's scratch
  course «ZZ scratch» `16a6434f` is deleted only with the owner's quoted OK.

## Owner 2026-12-09/10: one course per exam language (`docs/designs/one-course-per-exam.md`)

- **One course per language** holds the lessons and the full mock tests: «ОРТ (на русском)» `f2a2186b` and «ОРТ (на
  кыргызском)» `faf4c969`. Separate lesson courses linked by `exam_course_id` were not the owner's architecture (students
  would need two registrations). Replaces Agent 2026-11-08 (lesson courses as separate courses) and student-IA D5. The
  lesson courses `4d064ee8` (ru) and `06b0955e` (ky) are moved into the exam courses (ids kept) and then removed.
- **Тесты = full mocks only.** Module reviews («Обзор модуля», 45) live in Уроки at the end of their module (reverses
  2026-12-08 D3 «reviews → tests»). Lesson checks stay in Уроки.
- The 2 junk modules «1st quarter», «sapat» of `f2a2186b` (soft-deleted earlier) were permanently deleted with their
  progress and the unrelated PDF file record (owner, 2026-12-09). Neon backup `backup-2026-12-06-before-cleanup-and-step1`
  deleted for a free branch slot (owner OK).
- The agent pauses the content studio's production writes during the move and gives it the new course ids.
- **Kyrgyz course name (owner 2026-12-10):** «ЖРТ (кыргыз тилинде)» in every interface language (was «ОРТ (на
  кыргызском)» in ru, «ORT (Kyrgyz)» in en). Production row `faf4c969` updated with its `catalog_search`; seed
  `COURSE_TITLES["ky"]` changed. The Russian course keeps per-language names.

## Agent 2026-12-10: Render out-of-memory restart (512 MiB free instance)

- **What happened:** Render `server_failed` (oomKilled, limit 512Mi) at 2026-12-09 22:43:30 UTC; back at 22:44:29. Not
  one big request: the instance started 2026-12-08 06:00 grew steadily 223 → 315 → 398 → 489 → 513 → 523 MB over ~40 h
  and was killed on an ordinary request (`GET /courses/{id}/modules` by the studio at 22:43:00, then a module create).
  Earlier instances were restarted by deploys before reaching the limit. Video and image uploads were ruled out.
- **Done ($0):** Render env `MALLOC_ARENA_MAX=2` (glibc arena fragmentation in a threaded server; deploy
  dep-dcd3afqvcj2c73bcrdkg). Next: request-log fields `rss_mb` / `rss_delta_mb` and an opt-in `malloc_trim` after large
  requests (branch `video-stream`), video uploads streamed through a temp file (same branch). Then watch the memory
  chart for 2–3 days; if it still climbs, look for unbounded caches (assessment snapshot cache, `/media` LRU 64 MiB).
- Render access: the Render MCP is connected again (2026-12-10), so the agent can read logs, events and metrics.

## Agent 2026-12-10: one course per exam slice 3 (cleanup)

- **Exam space flag removed** (planned in `docs/designs/e5-rollout.md` «Follow-up»; on for everyone since 2026-12-09):
  `LMS_EXAM_SPACE`, `GET/PUT /admin/features/exam-space` and the exam row of Admin → Services go; the diagnostic keeps
  its switch. The production `platform_settings` rows `features.exam_space.*` are left (unread).
- **Linked lesson courses removed from the code:** implicit exam membership, `GET /courses/{exam}/lesson-courses`, the
  lesson-course cards and the «К экзамену» picker; `exam_course_id` leaves the course output (no frontend read it).
  The column stays (old links can only be cleared) with its reads in taxonomy, passage display, content links and
  topics; `study_plan_modules.lesson_course_id` stays until a cleanup migration.

## Owner 2026-12-13: speed, teacher lesson rows, Khan-style student area, icons and logo

- **Order:** speed first, then the teacher outline, then the student redesign with icons.
- **Teacher outline, one row per lesson** (owner left the choice to the agent; agent chose): a page with an attached
  video and check (`lesson_item_id`) is one row with chips (video minutes, text minutes, check) and one lesson editor
  with Video / Text / Check sections, like the student row. Unattached items keep their own row. Frontend grouping
  only, no migration. The teacher course page loses its sub-tab layer (Экзамены / Структура / Задания); diagnostics
  and hidden items go behind a filter; display titles, not codes.
- **Student area like Khan Academy, mockups first:** top bar (logo, «Обзор / Explore» = catalog by exam, search,
  profile) replaces the fixed student sidebar of 2026-11-07; course page with a scrolling part/module menu and a
  progress grid per module. Clickable mockups at 375 / 1440 px in ru go to the owner before any code. Owner questions
  in the design: dropping the sidebar shell; the course tab names (UI_CONTRACT §4 says «Сегодня · Уроки · Тесты ·
  Повторение · Прогресс», production shows «Сегодня · Путь · Тесты · Прогресс»).
- **Icons and logo (owner: all of them):** 3–4 logo / app-icon options for the owner to pick (then favicon and PWA
  icons); coloured subject badges (math, comparison, analogies, reading, grammar); content-type icons (video,
  reading, check, mock test) in the Sky / teal + gold palette. Lucide stays for buttons and menus.
- **Paid speed upgrades declined for now (owner 2026-12-13):** no Render Starter ($7/mo, 0.5 CPU) and no Neon Launch
  (~$15–20/mo, no autosuspend). Only $0 fixes (branch `perf-free`: no course-page waterfall, CORS max-age 7200,
  fresh-cache reads, lighter `/path`). Known limits that stay: ~1.1 s on the first request after Neon's 5-minute
  autosuspend, 0.1 CPU queueing; Neon free egress 5 GB/month (1.48 GB used by 2026-12-13).
- **Mockup answers (owner 2026-12-13, `docs/designs/student-khan-layout.md`):** top bar everywhere as in the mockup
  (no student sidebar, no global phone bottom bar; `/home` stays the landing page; inside a course the five tabs are a
  bottom icon row on phones). Logo: the «Китеп-Тоо» family (open book + Ala-Too peaks), made symmetric; round 2 tries
  the snow-leopard mascot silhouette in it. Lesson squares (owner left it to the agent; agent chose 4 states): Не начат ·
  Начат (viewed or video watched) · Пройден · Проверка на 85%+, plus locked and a star for the module review; needs
  a small per-lesson `started` field.
- **Round 3 (owner 2026-12-13):** logo **B1 «Китеп-Тоо»** (symmetric book + two peaks + gold sun; no mascot in the
  mark). Palette **Ледник**, but brighter. Icon colours must not be oversaturated (no carrot orange / pale green):
  one even-lightness set, distinguishable, calm on the page. Fonts reviewed (Russian + Kyrgyz Ң Ө Ү). Phone sizes
  denser (owner: too huge). Lesson reading typography checked in the mockup. **Every current student function keeps a
  place in the new frontend** (feature map in `docs/designs/student-khan-layout.md` «Карта функций»; a gap blocks the
  slice).
- **Teacher outline built (branch `teacher-outline`, 2026-12-13; agent decisions):**
  - *One row per lesson:* a page item that is not attached itself is a lesson row; the videos and checks whose
    `lesson_item_id` points at it are chips on that row («Видео · 3 мин», «Проверка», dashed with «Черновик» when the
    part or its quiz is a draft), plus the text minutes chip. Unattached non-page items keep their own row. Grouping is
    frontend only (`components/lms/modules/lessonRows.ts`), as the student payload groups them.
  - *Publish:* the lesson row's switch sets the page item **and every attached part** to the page's new state (one
    write each, existing `PATCH …/items/{id}`). Students therefore see a whole lesson or none of it (a published part
    of an unpublished page used to read as a row of its own). No server change; `lesson_where` and the module header
    («N уроков · M мин», server counts) are unchanged.
  - *Move:* ↑ ↓, drag and «Переместить в модуль» move whole rows. Server: `move_item` now moves a page with its
    attached items (right after it, within the module and to another module; links stay valid). An attached item
    alone still cannot leave its lesson's module (409 `lesson_linked`). Tested in `test_modules_lesson_plan.py`.
  - *Lesson editor:* the row title opens `/modules/{m}/items/{page item}` for staff (students keep the lesson page):
    Видео (preview + the item dialog, or «Добавить видео» = the upload dialog attached to the lesson; file uploads
    only, a YouTube link cannot be a lesson's video), Текст (the page editor, embedded) and Проверка (link to the quiz
    editor, or «Добавить проверку» = a new `placement: lesson` quiz attached to the lesson, then its editor). An
    attached part's URL opens its lesson; any other item's URL goes to the outline as before.
  - *Course page:* no Экзамены / Структура / Задания tab row. «Содержание» is the outline for every course, ORT
    included. Tests and assignments are a sidebar link right after it: «Тесты» in the locked ORT course (the test list
    with filter chips: Опубликованные by default, then Черновики, Проверки уроков, Диагностика, Все; server
    `GET …/assessments?view=`), «Задания» elsewhere (hand-ins live there; the assignment table is unchanged). Old URLs:
    `?tab=structure` drops the parameter, `?tab=exams` and `?new=1` go to `/assignments` (the create dialog opens).
  - *Display titles:* staff list rows carry `display_title` (the student rule: no leading «NN.»; a diagnostic block
    still titled with the importer's old default «Диагностика · math_1» reads as «Диагностика: <part name>»). The
    stored title and the small code line stay.
  - UI contract: §3.1 applied to the teacher list (display titles); §5.2 kept (the only new text is filter feedback);
    no student screen changed.
- **Round 4 (owner 2026-12-14):** B1 rejected after all — it reads like a copy of the Khan Academy mark; we need a
  unique logo of our own (round 4: 4 new concepts with a «похож на…?» check against other education brands). Icon
  colours from round 3 still not right (3 colour systems shown side by side). **Font: keep Inter** (owner saw no
  difference with Onest / Golos Text); Onest/Golos proposal dropped.
- **Round 5 (owner 2026-12-14):** the logo is a **letter-B monogram** (B = BilimSpace), not a pictogram; B1's
  spirit was liked, only its Khan-like figure was not. Logo colours must be tried in several treatments. Colours:
  research the published palettes of proven platforms (Khan Academy, Duolingo, Brilliant, Quizlet/Coursera) and
  adopt one (colours only; never their logos, mascots or names); Ледник brighter stays as a comparison.
- **Round 6 (owner 2026-12-14):** logo **back to B1 «Китеп-Тоо» without the round sun** (the circle made it
  Khan-like), refined. Brand palette **Ледник brighter**; accents **Duolingo-style hues without green**. Content-type
  icons **like Khan Academy**: neutral outlined squares with a monochrome glyph (page, play, pencil); colour only for
  subject circles and states. Icons must read clearly in dark mode too (owner screenshot: dark-mode badges looked
  alike).
- **Final mockup choices (owner 2026-12-14):** logo **B1 «Чистый»** (book + two peaks, page lines, light snow line,
  no sun; `docs/screens/student-redesign-2026-12/logo-b1.svg`). Palette **«Ледник + акценты»** (agent proposal)
  accepted, except the pink (Аналогии) and red (Грамматика) subject colours, which are replaced by two hues that
  harmonise with Ледник. Font Inter. Khan-style monochrome content-type icons. After this: start building.
  Result: Аналогии = Beetle #CE82FF, Грамматика = Fox #FF9600 (dark glyphs); future Язык indigo #5b5bd6, Наука
  #0b6aa8. Design `docs/designs/student-khan-layout.md` **approved**; build starts.
- **Result, slice 1 of 5 (course tabs; branch `redesign-s1-tabs`, 2026-12-14, agent):** exam-course tabs are
  «Сегодня · Уроки · Тесты · Повторение · Прогресс» (ky Бүгүн · Сабактар · Тесттер · Кайталоо · Прогресс; en Today ·
  Lessons · Tests · Review · Progress), UI_CONTRACT §4 as written. Уроки = `/lessons` (the plan that was «Путь»);
  `/path` redirects there with its query (`?subject=`). Повторение = `/review` (Отмеченные · Ошибки over the exam,
  moved out of Прогресс, which no longer draws the block); `/saved`, `/progress#review` and `/progress?tab=…` land on
  `/review` with the query kept; Сегодня's «Далее» (mistakes, open lessons), the plan result and the part rows'
  «Повторить ошибки» link to the new tabs. Below 640 px the five tabs are an icon row (lucide until slice 2) with 12 px
  labels in five equal cells over the full screen width; an e2e check fails if a label is clipped or the strip or the
  page scrolls sideways at 360 px (ru, ky). «Путь» is gone from all three dictionaries (tab, «Далее», plan result,
  plan reasons, admin check). Agent choice: Прогресс keeps the per-part «Повторить ошибки» buttons (the only way to the
  section filter of Повторение) and no other link to the tab. Visiting an exam's Уроки or Повторение is now remembered
  as the last place («Уроки» / «Повторение» on the hub), as the other tabs already were. No backend change (the
  `GET /courses/{exam}/path` API keeps its name).
- **Student redesign slice 2 built (2026-12-14, branch `redesign-s2-brand`):** logo B1 «Чистый» everywhere (app
  icon, favicon, PWA icons, every header), «Ледник» brand blue for every frame (staff follow the brand blue only),
  solid subject circles and Khan-style content-type squares on existing screens, done = teal #008388; no layout
  change. Agent decisions: ORT part `math_1` is drawn as «Сравнение» (profile icon `compare`); catalog subject
  courses keep their own mark inside the subject-colour circle; the hub's «Продолжить» card is the deep brand
  gradient with a white button. Details: `docs/designs/student-khan-layout.md` §9.
- **Result, slice 3 of 5 (top bar; branch `redesign-s3-topbar`, 2026-12-14, agent):** `StudentTopBar` on every
  student page replaces the 264 px sidebar and the phone bottom bar (owner Q1): logo → /home · «Обзор» (the catalog
  by exam family from `GET /catalog/exams`, «Вы учитесь», «Весь каталог →», «Войти по коду») · course search · the
  one language switcher · Pro pill · account menu; 64 / 56 / 48 px (§8.3). Inside an exam course below 640 px the
  five tabs are the fixed 56 px bottom icon row (owner Q6); no bottom bar outside a course. Agent decisions: «Войти по
  коду» is back in one frame place, the footer of «Обзор» (design §2.1; reverses step 3a S7 V5 «only in the catalog
  header», the role-links check now requires it there); the search covers courses only (own courses, the families'
  courses, then `GET /catalog/courses?q=`), Enter opens the first result; the bar is sticky at every width; «Обзор»
  shows 6 courses per family plus «Ещё N»; the test student has no «Обзор» or search (they are the catalog); general
  courses keep their text tab strip on phones (only the five exam tabs move to the bottom); the course title now
  heads the exam and course frames at every width. Feature map §8.5 checked row by row: nothing lost its place
  (details in the design §9). No backend change.
- **Result, slice 4 of 5 (course menu and lesson-square grid; branch `redesign-s4-grid`, 2026-12-14, agent):** the
  exam's Уроки is the course menu + one row of squares per module (design §2.3, §9). Agent decisions: «Начат» is
  derived (viewed, or a part of the lesson touched, not done; no migration); «Проверка на 85%+» = lesson done and the
  check's best released percent ≥ 85 (the `acc.high` band); a module review is a gold star after a divider, other
  states colour + glyph; «Далее» on Уроки is computed on the server by Сегодня's lesson rule and skips locked lessons
  (so with only Pro lessons left Сегодня shows the Pro step while Уроки highlights nothing); the module numbering
  in a lesson's meta follows the grid (lessons only, the review is not a lesson); modules group by part in
  first-appearance order, studio order inside (stages are no longer drawn on the exam's Уроки); known and optional
  plan modules stay in place, muted (the «Уже знаете» fold is retired, UI_CONTRACT §2.1); other `start_here` modules
  read «Слабая тема» (UI_CONTRACT §2.2, now built); the top Pro callout is replaced by one gold line above the first
  locked module (§2.3); the menu sheet slides in from the left at every width below 1024 px; «Преподаватели» is a
  sheet in the menu (students had no teachers page in the exam space). General courses keep today's Уроки.
  UI contract touched: §2.1, §2.2, §2.3 applied as written; §3.4 «Далее» kept as the one name (Q5); no rule changed.
- **Result, slice 5 of 5 (home; branch `redesign-s5-home`, 2026-12-14, agent):** `/home` as in the mockup (design
  §2.2, §9): greeting + streak line, «Продолжить» with a strip of the «Далее» module's lessons, «К выполнению» beside
  it, one «Мои курсы» section (exam cards with part circles, «Пройдено N% · X из M уроков», one dot per module,
  countdown, «Далее», newest mock; then the other courses in their ОРТ · НЦТ · Другие groups), «Экзамены в каталоге»
  tiles and a student footer (closes the §8.5 gap). Agent decisions: «Мои экзамены» and «Мои курсы» merge into one
  «Мои курсы» section (exams first); the home has its own compact card without a cover (catalog and Teaching keep
  `CourseCard`; reverses «one course card everywhere» of F7c for the home only); the empty hub's button reads «Выбрать
  экзамен»; «Документы» opens `/privacy` (its documents list), for the test student the privacy policy; the tiles read
  `GET /catalog/exams` only when they near the screen (the P2 check of one API round before the first content
  ignores that read); the mascot left the greeting (it stays in the empty state). Backend: three derived fields on
  the hub's exam card, no migration, no extra statement per exam. UI contract touched: §6, §5, §5.2, §3.1 applied as
  written; no rule changed.
- **Agent 2026-12-14 (slice 5 fix):** the student home footer has no «Стать преподавателем». The standing rule «no
  teacher link anywhere for a student» (teacher-signup.spec) wins over the feature-map gap; teaching starts from the
  public site (`/for-teachers`).
- **Owner 2026-12-14/17 (ORT subject tests; `docs/designs/ort-subject-tests.md`, audit `docs/state/SUBJECT_TESTS_AUDIT.md`):**
  keep and fix the existing `ort_subject` code (no rebuild; production had no subject data). Answers to design §6:
  (1) a new locked template `ort_subject`; 13 draft courses seeded by the platform, one per subject per language
  (replaces student-IA OPEN Q4 / the 6a note «subject courses from the ORT template»); (11) 13 separate courses, not two
  combined ones, **grouped under one «Предметные тесты» card on the hub and in the catalog**; (2) the main ORT template
  no longer accepts `ort_subject` or the `subject` import; (3) timers 80 min for math (advanced_math), physics,
  chemistry, 60 min for the rest, template-locked; (4) a subject course hides Уроки and Повторение while it has no
  lessons; (5) a 60–150 «Оценка» from the course's subject tests is shown, labelled as from subject tests (the main ORT
  forecast is untouched); (6) Мамлекеттик тил goes in «ЖРТ: Кыргыз тили…» with key `native_language`, numbered
  separately; (7) English only as a ru course, visible to ky students in the catalog; (8) **the first test of each
  subject course is free, the next ones paid** (set per test with `/platform/access/exams/{id}`, as for mocks);
  (9) `sections.advanced_math` reads «Математика (предметный)» / «Математика (предметтик)» / «Mathematics (subject
  test)»; (10) the studio creates and uploads tests in the seeded courses with the owner's token; creating and
  publishing courses stays with the platform admin.

- **Owner 2026-12-17/18 (brand and student UI rework, Phase 0 preview; replaces the 2026-12-14 logo B1 «Чистый»,
  «Ледник» palette, `SubjectBadge` circles and Khan-style `ContentTypeIcon`):** approved, not built yet: **Onest** is the
  one font everywhere (UI, lessons in place of Noto Sans, landing); **pure white canvas** with zinc neutrals (#fafafa
  subtle/sidebars, #f4f4f5 hover, #e4e4e7 borders, #18181b text, #71717a secondary), **Лазурит #115fc6 only for primary
  buttons, active tabs and links**, never a background; **logo** = the owner's «Ilbirs + Spark Crest», traced to SVG,
  Onest Bold one-colour wordmark; **mascot** = the owner's six new snow-leopard poses (transparent cut-outs);
  **icons** = `@phosphor-icons/react`, duotone subjects in rounded tiles, bare 16 px content-type icons, no hand-drawn
  SVG; the Phase 0 UX fixes on Уроки/Обзор (no course-order module numbers under subject groups, 3 px Лазурит edge on
  the open module, 3-item legend, one row in «К выполнению» + «Все тесты (N)», sentence case, unified callouts and
  heatmap). Still open: icon colour option (A/B/C), lesson reading proposal, landing direction (preview v2,
  https://claude.ai/artifact/GVCcMCSBtbjP68ZEyGZcfG). The landing covers the whole platform (ORT live; olympiads, НЦТ
  and teacher courses next), not ORT alone. Order: Phase 1 brand/icons/tokens → Phase 2 UX → Phase 3 landing.

- **Owner 2026-12-18 (answers to preview v2, same rework):** mascot: **use the cut-outs** of the six approved poses
  (images must not be redrawn; JPEG-only generators cannot give transparency) and **place the mascot only on white**
  (#ffffff/#fafafa), never on blue, grey or dark; with a future dark mode it keeps a white plate. Icons: option **B
  «Редакционный»** preferred (A acceptable); the lightbulb is **natural yellow**, not grey; exams, course kinds and
  states get colour (no grey tiles); content-type icons coloured. Лазурит: brighter options to be chosen (preview v3:
  classic #115fc6, bright #0369da, vivid #026fe5); the Лазурит rule above is relaxed for light tints of the current
  item. Lesson reading: approved, but **no grey highlight boxes**: each callout kind keeps its own light colour.
  Course page: no grey sidebar box repeating the course title and counts; brighter «Обзор модуля». Home: more colour;
  «Все тесты (N)» must not be an underlined blue link. Landing: no «на родном языке» and no small print in the hero;
  remove «Что есть на платформе» (long text) and «Три языка интерфейса»; replace «Один урок изнутри» with the
  question bank; never claim «официальные задания» (say «в формате ОРТ», footer: independent, not affiliated with
  ЦООМО). Start **student video tours** with the mascot as guide (`docs/designs/student-tour-videos.md`).
- **Owner 2026-12-18, second round (preview v3 → v4):** icon option **B «Редакционный»** and **bright Лазурит #0369da**
  are chosen. **Fewer icons:** an icon must do a job the words beside it don't (one identity tile per course card and
  course header, one tile per subject heading in a lesson list, part-type icons only in an opened module's part list,
  data marks, the phone tab bar); no icons in meta lines, no tiles on to-do rows, sidebar subjects get a colour dot, no
  arrows after button text. **Landing parked** until the student screens are done; the headline «Готовься к ОРТ по
  темам, а не наугад» is rejected. **Video tours:** vertical 9:16, the studio's chosen male TTS voice (the mascot is
  male).
- **Owner 2026-12-18 (lesson video, test language):** the lesson video's control bar **hides while the video plays**,
  as on YouTube: on a computer 2.5 s after the last mouse move (at once when the mouse leaves the frame; a move or a
  keyboard focus brings it back; the mouse cursor hides with it); on a phone a tap on the picture shows the bar and a
  second tap hides it, without pausing (a tap on a paused video plays it). Paused, ended or loading: always shown.
  **Kept as is for now (possible later fix):** inside a test the player's own labels (section names when the test has
  none, «Колонка А/Б», the comparison answers, letters, buttons) follow the interface language, not the test's
  language, so a student with a Russian interface sees a Kyrgyz test with Russian labels; the questions and texts are
  in the test's language. Option recorded: the player follows the attempt's language.

### Owner 2026-12-18: module numbers on the student side (via the content studio)
- Teacher side keeps the course-wide module numbering. Students never see the course-wide number: inside the subject
  groups of «Уроки» it jumped (Общее 1, 28; Математика 2, 4, 6…). Agent choice: the «Уроки» rows and the course menu
  show no number (brand rework Phase 2). Wherever a module is still named (the lesson page's menu button, «Мой план ·
  Начните: …»), it is «{Предмет} · модуль k», where k counts inside the subject down the grouped list; without a
  subject it is «Модуль k».
- A closing run of the neutral subject (`general`, e.g. ru «Стратегия и пробные тесты») or of modules without a subject
  is its own last group after all subjects, not second in the opening «Общее». A last module of an exam subject still
  joins its subject. Code: `frontend/src/components/lms/exam/grid/grid.ts` (`partGroups`, `moduleRefs`).
- **Owner 2026-12-18, Finik:** build online payment for Pro with Finik QR now, security first («no silly mistakes, no
  leftover API»); the agent may delete the oldest unneeded Neon backup for the deploy backup. Built per
  `../designs/finik-payments.md`: the earlier uncommitted draft was replaced (no `users.pro_expires_at`: Pro stays the
  `access_passes` chain; no default prices in code; no git-installed signing library; webhook trusted only with Finik's
  signature over our own host and path, exact amount, our account). Online payment stays off until the platform admin
  adds accounts in «Включение функций» → «Онлайн-оплата»; the owner tests one real payment, then «Для всех».
- **Owner 2026-12-18/19 (landing, previews v1–v4, `docs/designs/landing.md`):** the landing covers the whole platform
  (ORT open; olympiads and НЦТ next; students, teachers, tutors, schools and learning centres), not ORT alone. Hero
  headline B «Готовься к экзаменам как к настоящим», no lead paragraph. Show the product itself (real screens: Уроки,
  Урок, Пробный тест, Результат, Повторение, the full Аналитика). A vision line and goals near the top (wording open).
  No ЦООМО disclaimer, no explainer text on the page. Real stock photos: rejected. Avoid filling the page with AI
  pictures of people: «Для кого» uses product mockups; AI illustrations only for the hero leopard and catalog covers.
  Language covers: no alphabet clichés. «Подключить школу» leads to a contact block (number from the owner later).
  Each design round is a new preview file; earlier ones stay unchanged.

### Owner 2026-12-19: test attempts wiped before launch; attempts kept after launch

- No real students yet, so every attempt on production was test data (owner, agent and tester accounts). With the
  owner's OK the 29 attempts were deleted on 2026-12-19 with their items, sections, grades, the 11 quiz submissions
  that kept them, their course-total caches and the quiz statistics caches. Backup branch
  `backup-2026-12-19-before-test-attempts-wipe`; the oldest backup (`backup-2026-12-08-before-topics-0041`) was
  deleted to make room (owner OK). Lesson progress rows and accounts were not touched.
- Full mocks: 3 attempts, `score_policy = latest`. "Latest" only picks the score that counts; the answers of every
  attempt are kept (teacher statistics read the first attempt, the student's review reads each one). "Keep only the
  last attempt's answers" was a proposal and is not adopted.
- Attempt retention (`../designs/attempt-retention.md`): option A, no clean-up rule for real students now; revisit
  when the Services panel reaches 50 % of the database limit. Repeat the test-data wipe right before launch.

### Owner 2026-12-20: staff redesign answers and new work (`../designs/staff-ui-redesign.md` §6)

- The six staff preview recommendations are accepted: «Мои курсы» as rows with the subject mark; a side menu for
  the teacher area; the per-row visibility switch becomes a «Скрыто» chip + «Скрыть от учеников / Показать» in «⋯»;
  assignment tabs «Работы · Инструкция · Настройки» with «Проверить работы» as the primary button; on phones one
  section button + bottom sheet in all three areas; Admin → Сервисы in tabs. This changes 8c-1..8 (the «На проверку»
  column goes into a notice line and the teacher's «На проверке» page) and the 6b area header.
- Before building, more audit: (1) every slice checks that each backend function it touches has a working screen
  and that no screen calls a missing route; (2) a teacher-side audit of tests (open «Тест: дроби» from Содержание,
  edit the sheet, preview, publish), because tests were so far written by agents through the API; (3) «Оценки»
  becomes a class journal (students' progress, marks), checked against e-Kundoluk; (4) one course menu on every
  course page; (5) fewer steps in teacher navigation. A detailed plan comes before any code.
- New features to design (owner 2026-12-20, designs proposed): student ranking (`../designs/rankings.md`), a short
  student profile (region, school, class) for ranking and statistics (same file), discussions on lessons and mock
  tests (`../designs/discussions.md`), and an invite campaign to olympiad students, 11th grade first, run in a
  separate chat (`../designs/student-outreach.md`).

### Owner 2026-12-20 (answers to the review page)

- **Staff preview v2:** go ahead.
- **Sign-in picture:** go back to the earlier mountain colours and proportions (teal, larger mascot); «everything blue»
  was too much. Improve it if possible, keeping the mascot on white snow.
- **Class journal** (`../designs/class-journal.md`):
  - j1–j3 accepted: no e-Kundoluk integration, mirror plus export; «Журнал» = Работы · Уроки · Прогресс; a 2–5
    scheme and quarters.
  - j4: **no attendance**. BilimSpace is online, so take only what fits us, not all of e-Kundoluk.
  - j5: the lawyer check is skipped for now (owner).
- **Ranking** (`../designs/rankings.md`):
  - r1: the ORT ranking uses the **average of all** full mocks (first attempts).
  - r2: the weekly activity league is accepted as a second step.
  - r3: the profile questions come **right after registration**, as an onboarding questionnaire (subject, exam,
    class, region, school…). The answers enrol the student in matching courses automatically. An agent audits sign-up
    and onboarding first.
  - r4: no official name is needed. Lists show the name the student typed. Under-14 users are rare, so there is no
    special ranking rule for them (consent rules stay as they are).
  - r5 accepted.
- **Discussions** (`../designs/discussions.md`):
  - d1: discussion of mock questions lives in the existing **«Повторение»** after the exam. An architect designs the
    storage so the database is not loaded.
  - d2 accepted.
  - d3: asked why there are no images (answered: storage and moderation); still open.
  - d4: no admin moderation team. **Expert badges** instead, so students can tell good answers.
- **Invite campaign** (`../designs/student-outreach.md`):
  - o1: the sheet is from 2025–26, so its class 10 is the 11th grade now (6,949 e-mails).
  - o2: **we send** a general invitation **without personal names**.
  - o3: a **paid plan**, because four weeks of warm-up is too slow. The owner buys it.
  - o4 and o5 accepted.
- **Discussions** (later on 2026-12-20): the seven architect recommendations are accepted (`../designs/discussions.md`
  §8):
  - one thread per bank question in the course;
  - a thread opens only after the results are released;
  - staff and experts accept answers and hide posts (top students get the badge only);
  - the top-student badge is granted manually;
  - no images in version 1;
  - batched counts;
  - «Вам ответили» on the home page only.

### Agent default 2026-12-21, owner may override (night run, `../state/HANDOFF_NEXT_AGENT.md` §0)

The owner asked the agent not to wait on open questions and to take the recommendation. Each line is the
recommendation from the named design.
- **Staff preview v2** (https://claude.ai/artifact/FvSP4NteVjHRUYMxKpCE2H; Q1 «build by v2» was answered by the
  owner):
  - Q2: «Задания» stays a separate menu item (all tests and assignments with due dates in one list); marks live in
    «Журнал».
  - Q3: the quarter mark is proposed automatically (works + lesson marks); the teacher confirms it.
  - Q4: the journal's «Уроки» goes by the course's lessons, not by dates; the «Урок в классе» column only when the
    teacher turns it on.
  - Q5: «Пересчитать сданные работы» is on by default when a key or points are fixed; old grades stay in the history.
  - Q6: ORT questions are edited inside the test with the structure locked; the ORT baselines are re-approved.
- **Onboarding** (`../designs/onboarding.md` §4): all eight recommendations (no preselected ORT language in English;
  invited and code students skip it and get the «О себе» card on `/home`; existing students get the card, never a
  blocking screen; goal score is optional step 5; exam date and hours stay in the study plan; «Пока просто смотрю»
  enrols nothing, never both ORT languages; no wished-for ky subjects yet; the catalog's `?welcome=1` line retires).
- **Ranking window** (`../designs/rankings.md` §7): the ORT board counts the full mocks of the current school year
  (September–June, Asia/Bishkek).
