# Docs index

Where every document lives, what to read first, and the docs rule (AGENTS.md rule 12). Layout since 2026-12-08
(owner decision D5, `state/CONSISTENCY_AUDIT_2026-12.md` §11); the old → new path table is
[archive/2026-12-08_DOCS_MOVE_MAP.md](archive/2026-12-08_DOCS_MOVE_MAP.md).

## Read first

1. [AGENTS.md](../AGENTS.md): stack, map, hard rules.
2. [state/HANDOFF_NEXT_AGENT.md](state/HANDOFF_NEXT_AGENT.md): current state and next steps.
3. [rules/UI_CONTRACT.md](rules/UI_CONTRACT.md): rules for every student-facing screen.
4. [rules/PRODUCT_DECISIONS.md](rules/PRODUCT_DECISIONS.md): owner decisions; the latest sections are at the end.
5. The design you work on, in [designs/](designs/).

## Folders

| Folder | What is in it |
|---|---|
| [rules/](rules/) | Always true; few files. Change only with an owner decision. |
| [state/](state/) | Where we are now: handoff, roadmap, launch checklist, current audit. |
| [designs/](designs/) | One file per feature, kebab-case name, a status line on top. |
| [runbooks/](runbooks/) | How to deploy, roll back, restore, handle incidents and exam day. |
| [legal/](legal/) | Draft policies for the lawyer. The app serves its own copies from `backend/app/lms/privacy/policies/`. |
| [research/](research/) | Background research (Canvas, diagnostic UX). |
| [screens/](screens/) | Mockups and review screenshots of current docs. |
| [archive/](archive/) | History: phase reports, old designs, fix rounds, owner briefs, handoff history. Named `YYYY-MM-DD_<old name>`; screenshot folders sit next to their doc. |
| [phases/](phases/) | Only screenshot folders that e2e specs or CI read or write (`ORT_BASELINE/`, `LESSON_COURSE_screens/`, `LESSON_VIDEOS_screens/`, `PHASE_8A/8B/8C_screens/`, `CATALOG_screens/`, `STAFF_FEEDBACK_screens/`). Do not move them without changing the specs. |
| [mascot/](mascot/) | Mascot source sheet, read by `scripts/mascot_crop.py`. |

Kept at the root because tests read them: [COSTS.md](COSTS.md) (`backend/tests/lms/test_infra.py`) and
[PERSONAL_DATA.md](PERSONAL_DATA.md) (generated; `backend/tests/lms/test_pd_registry.py`).

## Key files

- Rules: [UI_CONTRACT](rules/UI_CONTRACT.md), [PRODUCT_DECISIONS](rules/PRODUCT_DECISIONS.md),
  [BUNDLE_FORMAT](rules/BUNDLE_FORMAT.md) (ORT import format), [CONTENT_STUDIO_GUIDE](rules/CONTENT_STUDIO_GUIDE.md)
  (contract with `~/ort-content-studio`), [UX_GUIDELINES](rules/UX_GUIDELINES.md),
  [SECURITY_AUDIT](rules/SECURITY_AUDIT.md) (findings register), [LMS_ARCHITECTURE](rules/LMS_ARCHITECTURE.md)
  (architecture reference), [MOBILE_REVIEW_2026-12](rules/MOBILE_REVIEW_2026-12.md) (§3 type-scale tokens cited by code).
- State: [HANDOFF_NEXT_AGENT](state/HANDOFF_NEXT_AGENT.md), [ROADMAP](state/ROADMAP.md) (exam-prep direction),
  [LAUNCH_CHECKLIST](state/LAUNCH_CHECKLIST.md), [CONSISTENCY_AUDIT_2026-12](state/CONSISTENCY_AUDIT_2026-12.md).
- Designs (old name → file):

  | Feature | File | Old name |
  |---|---|---|
  | Exam space | [exam-space.md](designs/exam-space.md) | EXAM_SPACE_DESIGN |
  | Diagnostic onboarding and study plan | [diagnostic.md](designs/diagnostic.md) | DIAGNOSTIC_ONBOARDING_DESIGN |
  | Student lessons (step 1) | [student-lessons.md](designs/student-lessons.md) | STUDENT_STEP1_DESIGN |
  | One student interface | [student-ia.md](designs/student-ia.md) | STUDENT_IA_DESIGN |
  | Course generality (ORT vs general) | [course-generality.md](designs/course-generality.md) | COURSE_GENERALITY_AUDIT |
  | Subscription (Free vs Pro) | [subscription.md](designs/subscription.md) | SUBSCRIPTION_DESIGN |
  | Finik QR payments for Pro | [finik-payments.md](designs/finik-payments.md) | (new) |
  | Content protection | [content-protection.md](designs/content-protection.md) | CONTENT_PROTECTION_AUDIT |
  | Rollout switches | [e5-rollout.md](designs/e5-rollout.md) | E5_ROLLOUT |
  | Lesson course requests (R1–R7) | [lesson-course-requests.md](designs/lesson-course-requests.md) | LESSON_COURSE_REQUESTS |
  | Lesson videos (R8) | [lesson-videos.md](designs/lesson-videos.md) | LESSON_VIDEOS |
  | ORT mock upload | [ort-mock-upload.md](designs/ort-mock-upload.md) | ORT_MOCK_UPLOAD |
  | Platform decisions 2026-12 | [platform-decisions-2026-12.md](designs/platform-decisions-2026-12.md) | PLATFORM_DECISIONS_2026-12 |
  | Frankfurt load test | [frankfurt-loadtest-plan.md](designs/frankfurt-loadtest-plan.md) | FRANKFURT_LOADTEST_PLAN |
  | Attempt storage and clean-up | [attempt-retention.md](designs/attempt-retention.md) | — |
  | Student ranking, profile, school statistics | [rankings.md](designs/rankings.md) | — |
  | Discussions on lessons and mock questions | [discussions.md](designs/discussions.md) | — |
  | Invite campaign to olympiad students | [student-outreach.md](designs/student-outreach.md) | — |
  | Class journal (Журнал) | [class-journal.md](designs/class-journal.md) | — |
  | Onboarding questionnaire | [onboarding.md](designs/onboarding.md) | — |
  | Rescore submitted attempts after a key fix | [test-rescore.md](designs/test-rescore.md) | — |

  Code comments cite older docs by name (for example `PHASE_9_DESIGN 4.2`): the archive file keeps that name after
  its date prefix, so `ls docs/archive/*PHASE_9_DESIGN*` finds it.

## The docs rule

1. The handoff holds current state and next steps only, at most about 80 lines. When a session ends, replace it; do
   not append. Old notes go to `archive/`.
2. Every owner decision goes to `rules/PRODUCT_DECISIONS.md` the moment it is made.
3. A design is one file per feature in `designs/`, kebab-case name without a date, with a status line on top
   (proposed / approved / built / replaced by X). When it is built or replaced, update the status line. Do not start
   a second file for the same feature: add a dated section, or replace the file and archive the old one.
4. Results of a slice go into its design file under "Results", not into a new file.
5. Never delete a doc. Move it to `archive/` with `git mv` as `YYYY-MM-DD_<old name>` (date of its last change), and
   fix every link in the same commit.
6. Names: rules and state files UPPER_SNAKE without a date; designs kebab-case; archive `YYYY-MM-DD_<old name>`.
7. `python scripts/check_doc_links.py` (CI job `i18n`) must pass: every relative link in `docs/**/*.md` and
   AGENTS.md, and every `docs/...` path in code, scripts, workflows and `.claude/agents`, resolves.
