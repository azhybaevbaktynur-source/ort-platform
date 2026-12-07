"""Route inventory gate: every route must be listed with a policy."""
from __future__ import annotations

from fastapi.routing import APIRoute

AUTH_POLICIES: dict[tuple[str, str], str] = {
    ("GET", "/api/v1/auth/me"): "authenticated",
    ("GET", "/api/v1/auth/ping"): "public",
    ("GET", "/health"): "public",
    ("POST", "/api/v1/auth/forgot-password"): "public",
    ("POST", "/api/v1/auth/login"): "public",
    ("POST", "/api/v1/auth/register"): "public",
    ("POST", "/api/v1/auth/resend-code"): "public",
    ("POST", "/api/v1/auth/reset-password"): "public",
    ("POST", "/api/v1/auth/verify-email"): "public",
}


from app.lms.assessments.policies import ASSESSMENT_POLICIES  # noqa: E402
from app.lms.attempts.policies import ATTEMPT_POLICIES  # noqa: E402
from app.lms.attempts.staff_policies import ATTEMPT_STAFF_POLICIES, INTERNAL_POLICIES  # noqa: E402
from app.lms.content.import_policies import IMPORT_POLICIES  # noqa: E402
from app.lms.content.policies import CONTENT_POLICIES  # noqa: E402
from app.lms.courses.policies import COURSE_POLICIES  # noqa: E402
from app.lms.enrollments.policies import ENROLLMENT_POLICIES  # noqa: E402
from app.lms.grading.schemes_policies import SCHEME_POLICIES  # noqa: E402
from app.lms.files.policies import ASSET_POLICIES, MEDIA_POLICIES  # noqa: E402
from app.lms.grading.policies import GRADING_POLICIES  # noqa: E402
from app.lms.grading.gradebook_policies import GRADEBOOK_POLICIES  # noqa: E402
from app.lms.platform_admin.courses_policies import PLATFORM_COURSE_POLICIES  # noqa: E402
from app.lms.platform_admin.policies import PLATFORM_POLICIES  # noqa: E402
from app.lms.teachers.policies import ME_POLICIES  # noqa: E402

# Policy names allowed as values (design section 5). 'course:<action>' variants are validated by prefix.
POLICY_NAMES = frozenset({
    "authenticated", "authenticated+ratelimit", "course:owner_restore",
    "teacher_approved+ratelimit",  # grading scheme writes (still teacher_status based; not a Phase 6 S1 file)
    "platform_admin", "public", "attempt_owner", "internal_token",
    # Phase 6 S1 (PHASE_6_DESIGN 2.3): 'teacher_approved' is replaced by 'course_creator' on POST /courses
    "org_admin", "course_creator", "public+ratelimit",
})

ROUTE_POLICIES: dict[tuple[str, str], str] = {
    **AUTH_POLICIES, **ME_POLICIES, **COURSE_POLICIES, **ENROLLMENT_POLICIES, **PLATFORM_POLICIES, **PLATFORM_COURSE_POLICIES,
    **CONTENT_POLICIES, **IMPORT_POLICIES, **ASSET_POLICIES, **MEDIA_POLICIES,
    **ASSESSMENT_POLICIES, **ATTEMPT_POLICIES, **ATTEMPT_STAFF_POLICIES, **INTERNAL_POLICIES,
    **GRADING_POLICIES,
    **GRADEBOOK_POLICIES,
    **SCHEME_POLICIES,
}

# --- Phase 5 S4 begin --- (R2 free-tier guard: PDF files, storage summary and smoke check)
ROUTE_POLICIES.update({
    ("POST", "/api/v1/courses/{course_id}/files"): "course:content.manage+ratelimit",
    ("GET", "/api/v1/platform/storage"): "platform_admin",
    ("POST", "/api/v1/platform/storage/smoke"): "platform_admin",  # + rate limit 5/h, audited
})
# --- Phase 5 S4 end ---

# --- Phase 6 S1 begin --- (organizations: platform admin, org admin and /me/organizations routes)
from app.lms.organizations.policies import ORG_POLICIES  # noqa: E402
from app.lms.platform_admin.organizations_policies import PLATFORM_ORG_POLICIES  # noqa: E402

ROUTE_POLICIES.update(ORG_POLICIES)
ROUTE_POLICIES.update(PLATFORM_ORG_POLICIES)
# --- Phase 6 S1 end ---
# --- Phase 6 S2b begin --- (course templates, PHASE_6_DESIGN 2.3 / 5.4)
ROUTE_POLICIES.update({
    ("GET", "/api/v1/courses/templates"): "authenticated",  # + member of the organization or platform admin
    ("PATCH", "/api/v1/platform/courses/{course_id}"): "platform_admin",  # template_locked, audited
})
# --- Phase 6 S2b end ---
# --- Phase 6 S3 begin --- (invitations, PHASE_6_DESIGN 2.3)
from app.lms.invitations.policies import INVITATION_POLICIES  # noqa: E402

ROUTE_POLICIES.update(INVITATION_POLICIES)
# --- Phase 6 S3 end ---
# --- Phase 6 S6a begin --- (student home, PHASE_6_DESIGN 2.3 / 8.4)
ROUTE_POLICIES.update({
    ("GET", "/api/v1/me/home"): "authenticated",  # the caller's own enrollments, attempts, grades, invitations
    ("GET", "/api/v1/me/home/courses"): "authenticated",  # the caller's own student courses: pages of the same cards
    ("GET", "/api/v1/me/bootstrap"): "authenticated",  # PERFORMANCE_AUDIT S2: the shell's parts of the caller's own data
})
# --- Phase 6 S6a end ---
# --- Phase 7a S1 begin --- (assignments, hand-ins, grades: S2/S3 fill ASSIGNMENT_POLICIES; accommodations: S4)
from app.lms.assignments.policies import ASSIGNMENT_POLICIES  # noqa: E402
from app.lms.accommodations.policies import ACCOMMODATION_POLICIES  # noqa: E402

ROUTE_POLICIES.update(ASSIGNMENT_POLICIES)
ROUTE_POLICIES.update(ACCOMMODATION_POLICIES)
# --- Phase 7a S1 end ---
# --- Phase 7b S1 begin --- (exam templates, PHASE_7B_DESIGN 9.1: S2 fills EXAM_TEMPLATE_POLICIES)
from app.lms.exam_templates.ids import POLICY_NAMES as _EXAM_TEMPLATE_POLICY_NAMES  # noqa: E402
from app.lms.exam_templates.policies import EXAM_TEMPLATE_POLICIES  # noqa: E402

POLICY_NAMES = POLICY_NAMES | frozenset(_EXAM_TEMPLATE_POLICY_NAMES)
ROUTE_POLICIES.update(EXAM_TEMPLATE_POLICIES)
# --- Phase 7b S1 end ---
# --- Phase 7c S1 begin --- (quiz editor, PHASE_7C_DESIGN 6.1: S2 fills QUIZ_EDITOR_POLICIES when it mounts the router)
from app.lms.quiz_editor.policies import QUIZ_EDITOR_POLICIES  # noqa: E402

ROUTE_POLICIES.update(QUIZ_EDITOR_POLICIES)
# --- Phase 7c S1 end ---
# --- Phase 8a S1 begin --- (course structure, PHASE_8A_DESIGN 7: S2 fills MODULE_POLICIES, S3 the other three)
from app.lms.announcements.policies import ANNOUNCEMENT_POLICIES  # noqa: E402
from app.lms.course_files.policies import COURSE_FILE_POLICIES  # noqa: E402
from app.lms.modules.policies import MODULE_POLICIES  # noqa: E402
from app.lms.pages.policies import PAGE_POLICIES  # noqa: E402

ROUTE_POLICIES.update(MODULE_POLICIES)
ROUTE_POLICIES.update(PAGE_POLICIES)
ROUTE_POLICIES.update(COURSE_FILE_POLICIES)
ROUTE_POLICIES.update(ANNOUNCEMENT_POLICIES)
# --- Phase 8a S1 end ---
# --- Lesson videos begin --- (docs/phases/LESSON_VIDEOS.md V2, V3; the dev stream is `public`: HMAC token)
from app.lms.course_videos.policies import COURSE_VIDEO_POLICIES  # noqa: E402

ROUTE_POLICIES.update(COURSE_VIDEO_POLICIES)
# --- Lesson videos end ---
# --- Phase 10 S0 begin --- (empty dicts; S1..S6 fill them)
from app.lms.analytics.policies import ANALYTICS_POLICIES  # noqa: E402
from app.lms.practice.policies import PRACTICE_POLICIES  # noqa: E402
from app.lms.progress.policies import PROGRESS_POLICIES  # noqa: E402
from app.lms.statistics.policies import STATISTICS_POLICIES  # noqa: E402

for _d in (PRACTICE_POLICIES, PROGRESS_POLICIES, STATISTICS_POLICIES, ANALYTICS_POLICIES):
    ROUTE_POLICIES.update(_d)
# --- Phase 10 S0 end ---
from app.lms.exam_prep.policies import EXAM_PREP_POLICIES  # noqa: E402  (Exam prep S2)

ROUTE_POLICIES.update(EXAM_PREP_POLICIES)
# TEACHER_TO_STUDENT_MAP 2.3: lesson courses of an exam-prep course; enrolled (students, test students) or staff of
# the exam course (`course.read`), else 403 (`lesson_courses.require_member`, checked first); then 404 for a course
# without the exam-prep page
ROUTE_POLICIES[("GET", "/api/v1/courses/{course_id}/lesson-courses")] = "course:course.read"
# Exam space E1 (EXAM_SPACE_DESIGN C.2): `GET /courses/{exam}/space` (course.read; 404 while the flag is off for the
# caller; the one GET that may write: the logged implicit-membership fallback, `enrollments.exam_membership.heal`) and
# the flag's allow-list for the platform admin
from app.lms.exam_prep.space_router import SPACE_POLICIES  # noqa: E402

ROUTE_POLICIES.update(SPACE_POLICIES)
# --- Phase 8b S1 begin --- (PHASE_8B_DESIGN 6.1: no new route in S1; the preview policy name is registered here and
# S2 moves `exam_templates.policies.PLANNED_POLICIES` into EXAM_TEMPLATE_POLICIES when it mounts the routes)
from app.lms.exam_templates.ids import POLICY_NAMES as _EXAM_TEMPLATE_POLICY_NAMES_8B  # noqa: E402

POLICY_NAMES = POLICY_NAMES | frozenset(_EXAM_TEMPLATE_POLICY_NAMES_8B)
# --- Phase 8b S1 end ---
# --- Phase 8c S1 begin --- (PHASE_8C_DESIGN 7: no new policy name; the three routes live in their packages' dicts,
# already registered above: MODULE_POLICIES `GET _C/modules/unsorted`, `POST _C/modules/{mid}/duplicate`;
# ASSIGNMENT_POLICIES `GET _C/todo`.)
# Label `course:content.read+staff` (fix 1): content.read plus a staff role in the service (students get 403).
# --- Phase 8c S1 end ---
# --- Phase 9 S1 begin --- (PHASE_9_DESIGN 5: no new route in S1. S4 moves
# `enrollment_forms.policies.PLANNED_POLICIES` into ENROLLMENT_FORM_POLICIES when it mounts its routers. The S2 and S3
# routes live in packages those slices own exclusively: each slice registered its rows in its own package dict
# (organizations / content / invitations / platform admin) in its own delimited block.
# `org_admin` (Phase 9): active org admin of {organization_id} **or of an ancestor** (organizations.tree), or the
# platform admin. Shared-bank reads are `authenticated` + member of the tree in the service (404 otherwise).)
from app.lms.enrollment_forms.policies import ENROLLMENT_FORM_POLICIES  # noqa: E402

ROUTE_POLICIES.update(ENROLLMENT_FORM_POLICIES)

# --- Phase 9 S2 begin --- (S2 and S3 routes are mounted: their rows live in organizations/policies.py ORG_POLICIES,
# platform_admin/organizations_policies.py, content/shared_banks_policies.py and invitations/policies.py; the
# planned S2 / S3 rows that S1 listed here (PHASE_9_PLANNED_POLICIES) are dropped)
from app.lms.content.shared_banks_policies import SHARED_BANK_POLICIES  # noqa: E402

ROUTE_POLICIES.update(SHARED_BANK_POLICIES)
# --- Phase 9 S2 end ---
# `org_admin+ratelimit` is the one policy label Phase 9 adds (roster imports, design 5).
POLICY_NAMES = POLICY_NAMES | frozenset({"org_admin+ratelimit"})
# --- Phase 9 S1 end ---
# --- UX rework S1 begin --- (Student view; a test student's own limits: `student_view/allowlist.py`)
from app.lms.student_view.policies import STUDENT_VIEW_POLICIES  # noqa: E402

ROUTE_POLICIES.update(STUDENT_VIEW_POLICIES)
# --- UX rework S1 end ---
# --- Phase 11 S1 begin --- (privacy; the other dicts are empty until S2, S4 and S5 fill them)
from app.lms.core.security_policies import SECURITY_POLICIES  # noqa: E402
from app.lms.guardian.policies import GUARDIAN_POLICIES  # noqa: E402
from app.lms.practice.retention_router import RETENTION_POLICIES  # noqa: E402
from app.lms.privacy.route_policies import PRIVACY_POLICIES  # noqa: E402
from app.lms.student_view.sweep_router import SWEEP_POLICIES  # noqa: E402

for _d in (PRIVACY_POLICIES, GUARDIAN_POLICIES, RETENTION_POLICIES, SWEEP_POLICIES, SECURITY_POLICIES):
    ROUTE_POLICIES.update(_d)
# --- Phase 11 S1 end ---


def iter_routes(app):
    """Yield (METHOD, path) for every HTTP route, flattening included routers.

    Newer FastAPI wraps include_router() in lazy _IncludedRouter objects; older
    versions flatten into APIRoute. Both are handled.
    """
    def walk(routes):
        for r in routes:
            if hasattr(r, "effective_route_contexts"):
                for c in r.effective_route_contexts():
                    yield c
            elif isinstance(r, APIRoute):
                yield r

    for r in walk(app.routes):
        for m in sorted(getattr(r, "methods", None) or ()):
            if m not in ("HEAD", "OPTIONS"):
                yield (m, r.path)


def _actual(app) -> set[tuple[str, str]]:
    return set(iter_routes(app))


def find_unlisted_routes(app) -> list[tuple[str, str]]:
    return sorted(_actual(app) - set(ROUTE_POLICIES))


def find_stale_policies(app) -> list[tuple[str, str]]:
    return sorted(set(ROUTE_POLICIES) - _actual(app))
# --- S3 access begin --- (free and paid exams, docs/phases/S3_ACCESS_DESIGN.md 4)
from app.lms.access.policies import ACCESS_POLICIES  # noqa: E402

ROUTE_POLICIES.update(ACCESS_POLICIES)
# --- S3 access end ---
# --- S4 person page begin --- (email change; the admin's person-page routes are in platform_admin/policies.py)
from app.lms.email_change.policies import EMAIL_CHANGE_POLICIES  # noqa: E402

ROUTE_POLICIES.update(EMAIL_CHANGE_POLICIES)
# --- S4 person page end ---
# --- Social sign-in begin --- (AUTH_SOCIAL_DESIGN 1.1)
from app.lms.oauth.policies import OAUTH_POLICIES  # noqa: E402

ROUTE_POLICIES.update(OAUTH_POLICIES)
# --- Social sign-in end ---

# --- I5a infrastructure panel begin --- (INFRA_PANEL_DESIGN 5)
from app.lms.infra.policies import INFRA_POLICIES  # noqa: E402

ROUTE_POLICIES.update(INFRA_POLICIES)
# --- I5a infrastructure panel end ---

# --- Fix round 2026-11-12 D2 begin --- (DB_STORAGE_REVIEW 5: maintenance)
from app.lms.maintenance.router import MAINTENANCE_POLICIES  # noqa: E402

ROUTE_POLICIES.update(MAINTENANCE_POLICIES)
from app.lms.infra.alerts_router import INFRA_ALERT_POLICIES  # noqa: E402  (USAGE_MONITORING 5)

ROUTE_POLICIES.update(INFRA_ALERT_POLICIES)
# --- Fix round 2026-11-12 D2 end ---
from app.lms.platform_announcements.router import PLATFORM_ANNOUNCEMENT_POLICIES  # noqa: E402  (admin review #14)

ROUTE_POLICIES.update(PLATFORM_ANNOUNCEMENT_POLICIES)
from app.lms.taxonomy.router import TAXONOMY_POLICIES  # noqa: E402  (G2 topics)

ROUTE_POLICIES.update(TAXONOMY_POLICIES)
from app.lms.plans.router import PLANS_POLICIES  # noqa: E402  (D1: plan coverage, the diagnostic gate)

ROUTE_POLICIES.update(PLANS_POLICIES)
from app.lms.diagnostic.router import DIAGNOSTIC_POLICIES  # noqa: E402  (D2: the student's diagnostic set)

ROUTE_POLICIES.update(DIAGNOSTIC_POLICIES)
from app.lms.landing.router import LANDING_POLICIES  # noqa: E402  (3c D5: the landing's visit beacon)

ROUTE_POLICIES.update(LANDING_POLICIES)

# --- STUDENT_IA_DESIGN 6.3 begin --- (step 3a S1: the choose step; `GET /catalog/courses?exam=` keeps its row above)
ROUTE_POLICIES.update({
    ("GET", "/api/v1/catalog/exams"): "authenticated",  # listed open platform courses by exam family; teachers read it
    # people who teach 403 `teacher_cannot_enroll`; test students 403; 5 a minute per user; joins through `_join`
})
# --- STUDENT_IA_DESIGN 6.3 end ---

# --- STUDENT_STEP1 S2 begin --- (inline lesson checks: the three routes live in attempts/policies.py ATTEMPT_POLICIES)
POLICY_NAMES = POLICY_NAMES | frozenset({"attempt_owner+ratelimit"})
# --- STUDENT_STEP1 S2 end ---
