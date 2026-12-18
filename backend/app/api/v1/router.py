from fastapi import APIRouter
from app.api.v1.endpoints import auth

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["Authentication & Profile"])
# Social sign-in (docs/archive/2026-12-04_AUTH_SOCIAL_DESIGN.md): Google, Apple (off), the login ticket
from app.lms.oauth.router import router as _oauth_router  # noqa: E402

api_router.include_router(_oauth_router, prefix="/auth", tags=["Authentication & Profile"])



# Phase 1 (LMS): stub routers filled by later slices
from app.lms.teachers.router import router as _me_router  # noqa: E402
from app.lms.courses.router import router as _courses_router  # noqa: E402
from app.lms.platform_admin.router import router as _platform_router  # noqa: E402
from app.lms.platform_admin.courses_router import router as _platform_courses_router  # noqa: E402

api_router.include_router(_me_router, prefix="/me", tags=["Me"])
api_router.include_router(_courses_router, prefix="/courses", tags=["Courses"])
api_router.include_router(_platform_router, prefix="/platform", tags=["Platform Admin"])
api_router.include_router(_platform_courses_router, prefix="/platform", tags=["Platform Admin"])

# Phase 2 (content library): stub routers filled by later slices
from app.lms.content.router import router as _content_router  # noqa: E402
from app.lms.content.import_router import router as _import_router  # noqa: E402
from app.lms.files.router import router as _files_router  # noqa: E402
from app.lms.files.media import router as _media_router  # noqa: E402

api_router.include_router(_content_router, prefix="/courses", tags=["Question Bank (LMS)"])
api_router.include_router(_import_router, prefix="/courses", tags=["Content Import"])
api_router.include_router(_files_router, tags=["Files"])
api_router.include_router(_media_router, prefix="/media", tags=["Media"])

# Phase 3 (assessments and attempts): stub routers filled by later slices
from app.lms.assessments.router import router as _assessments_router  # noqa: E402
from app.lms.attempts.router import router as _attempts_router  # noqa: E402
from app.lms.attempts.inline import router as _inline_router  # noqa: E402
from app.lms.attempts.staff_router import router as _attempts_staff_router  # noqa: E402
from app.lms.attempts.internal_router import router as _internal_router  # noqa: E402

api_router.include_router(_assessments_router, prefix="/courses", tags=["Assessments"])
api_router.include_router(_attempts_router, tags=["Attempts"])
api_router.include_router(_inline_router, tags=["Attempts"])  # STUDENT_STEP1 S2: inline lesson checks
api_router.include_router(_attempts_staff_router, tags=["Attempts (staff)"])
api_router.include_router(_internal_router, prefix="/internal", tags=["Internal"])

# Phase 4 (grading): grade mutation routes (slice G2)
from app.lms.grading.router import router as _grading_router  # noqa: E402

api_router.include_router(_grading_router, tags=["Grading"])
# Phase 4 (grading): gradebook and student grade reads (slice G3)
from app.lms.grading.gradebook_router import router as _gradebook_router  # noqa: E402

api_router.include_router(_gradebook_router, tags=["Gradebook"])
# Phase 4 (grading): scheme library
from app.lms.grading.schemes_router import router as _schemes_router  # noqa: E402

api_router.include_router(_schemes_router, prefix="/grading-schemes", tags=["Grading Schemes"])

# --- Phase 5 S3 begin ---
from app.lms.courses.catalog_router import router as _catalog_router  # noqa: E402

api_router.include_router(_catalog_router, prefix="/catalog", tags=["Catalog"])
# --- Phase 5 S3 end ---
# --- Phase 5 S4 begin --- (R2 free-tier guard: storage summary + smoke check)
from app.lms.platform_admin.storage_router import router as _storage_router  # noqa: E402

api_router.include_router(_storage_router, prefix="/platform", tags=["Platform Admin"])
# --- Phase 5 S4 end ---
# --- Phase 6 S1 begin --- (organizations)
from app.lms.organizations.router import me_router as _me_orgs_router, router as _org_router  # noqa: E402
from app.lms.platform_admin.organizations_router import router as _platform_orgs_router  # noqa: E402

api_router.include_router(_org_router, prefix="/org", tags=["Organizations"])
api_router.include_router(_me_orgs_router, prefix="/me", tags=["Me"])
api_router.include_router(_platform_orgs_router, prefix="/platform", tags=["Platform Admin"])
# --- Phase 6 S1 end ---
# --- Phase 7b S2 begin --- (exam templates, PHASE_7B_DESIGN 3 / 9.1)
from app.lms.exam_templates.router import router as _exam_templates_router  # noqa: E402

api_router.include_router(_exam_templates_router, prefix="/exam-templates", tags=["Exam Templates"])
# --- Phase 7b S2 end ---
# --- Phase 7c S2 begin --- (quiz editor, PHASE_7C_DESIGN 6.1)
from app.lms.quiz_editor.router import router as _quiz_editor_router  # noqa: E402

api_router.include_router(_quiz_editor_router, prefix="/courses", tags=["Quiz Editor"])
# --- Phase 7c S2 end ---
# --- Phase 8a S2 begin --- (modules and gating, PHASE_8A_DESIGN 7.1)
from app.lms.modules.router import router as _modules_router  # noqa: E402

api_router.include_router(_modules_router, prefix="/courses", tags=["Modules"])
# --- Phase 8a S2 end ---
# --- Phase 8a S3 begin --- (pages, course files, announcements, PHASE_8A_DESIGN 7.2)
from app.lms.announcements.router import router as _announcements_router  # noqa: E402
from app.lms.course_files.router import router as _course_files_router  # noqa: E402
from app.lms.pages.router import router as _pages_router  # noqa: E402

api_router.include_router(_pages_router, prefix="/courses", tags=["Pages"])
api_router.include_router(_course_files_router, prefix="/courses", tags=["Course Files"])
api_router.include_router(_announcements_router, prefix="/courses", tags=["Announcements"])
# --- Phase 8a S3 end ---
# --- Lesson videos begin --- (docs/designs/lesson-videos.md V2, V3)
from app.lms.course_videos.router import router as _course_videos_router  # noqa: E402

api_router.include_router(_course_videos_router, prefix="/courses", tags=["Course Videos"])
# --- Lesson videos end ---
# --- Phase 10 S0 begin --- (empty routers; the slices add routes)
from app.lms.analytics.router import router as _analytics_router  # noqa: E402
from app.lms.practice.router import router as _practice_router  # noqa: E402
from app.lms.progress.router import router as _progress_router  # noqa: E402
from app.lms.statistics.router import router as _statistics_router  # noqa: E402

for _r in (_practice_router, _progress_router, _statistics_router, _analytics_router):
    api_router.include_router(_r)
# --- Phase 10 S0 end ---
from app.lms.exam_prep.router import router as _exam_prep_router  # noqa: E402  (Exam prep S2)

api_router.include_router(_exam_prep_router, tags=["Exam prep"])
from app.lms.exam_prep.space_router import router as _exam_space_router  # noqa: E402  (Exam space E1)

api_router.include_router(_exam_space_router, tags=["Exam prep"])
# --- Phase 9 S4 begin --- (enrollment forms, applications, /me/applications; PHASE_9_DESIGN 5)
from app.lms.enrollment_forms.router import router as _enrollment_forms_router  # noqa: E402

api_router.include_router(_enrollment_forms_router, tags=["Enrollment forms"])
# --- Phase 9 S4 end ---
# --- UX rework S1 begin --- (Student view, UX_REWORK_DESIGN F)
from app.lms.student_view.router import router as _student_view_router  # noqa: E402

api_router.include_router(_student_view_router, prefix="/courses", tags=["Student view"])
# --- UX rework S1 end ---
# --- Phase 9 S2 begin --- (organization-shared banks, PHASE_9_DESIGN 4.2)
from app.lms.content.shared_banks_router import (  # noqa: E402
    course_router as _shared_banks_course_router, org_router as _shared_banks_org_router,
)

api_router.include_router(_shared_banks_org_router, prefix="/org", tags=["Organizations"])
api_router.include_router(_shared_banks_course_router, prefix="/courses", tags=["Question Bank (LMS)"])
# --- Phase 9 S2 end ---
# --- S1 admin security begin --- (the admin's own two-step login setup)
from app.lms.mfa.router import router as _mfa_router  # noqa: E402

api_router.include_router(_mfa_router, prefix="/platform", tags=["Platform Admin"])
# --- S1 admin security end ---
# --- S3 access begin --- (free and paid exams: the caller's own pass, and the platform admin's codes and passes)
from app.lms.access.router import admin_router as _access_admin_router, me_router as _access_me_router  # noqa: E402

api_router.include_router(_access_me_router, prefix="/me", tags=["Me"])
api_router.include_router(_access_admin_router, prefix="/platform", tags=["Platform Admin"])
# --- S3 access end ---
# --- S4 person page begin --- (the caller's own email change and the public confirmation link)
from app.lms.email_change.router import router as _email_change_router  # noqa: E402

api_router.include_router(_email_change_router, tags=["Email change"])
# --- S4 person page end ---
# --- I5a infrastructure panel begin --- (INFRA_PANEL_DESIGN 5: provider snapshots, exams that fit, costs)
from app.lms.infra.router import router as _infra_router  # noqa: E402

api_router.include_router(_infra_router, prefix="/platform", tags=["Platform Admin"])
# --- I5a infrastructure panel end ---
# --- Fix round 2026-11-12 D2 begin --- (DB_STORAGE_REVIEW 5: daily maintenance, token route and the admin's button)
from app.lms.maintenance.router import admin_router as _maintenance_admin_router  # noqa: E402
from app.lms.maintenance.router import internal_router as _maintenance_internal_router  # noqa: E402

api_router.include_router(_maintenance_internal_router, prefix="/internal", tags=["Internal"])
from app.lms.infra.alerts_router import router as _infra_alerts_router  # noqa: E402  (USAGE_MONITORING 5)

api_router.include_router(_infra_alerts_router, prefix="/internal", tags=["Internal"])
api_router.include_router(_maintenance_admin_router, prefix="/platform", tags=["Platform Admin"])
# --- Fix round 2026-11-12 D2 end ---
# --- Admin review #14 begin --- (platform announcements: admin routes, the student's banners, the email batch run)
from app.lms.platform_announcements.router import admin_router as _pa_admin_router  # noqa: E402
from app.lms.platform_announcements.router import internal_router as _pa_internal_router  # noqa: E402
from app.lms.platform_announcements.router import me_router as _pa_me_router  # noqa: E402

api_router.include_router(_pa_admin_router, prefix="/platform", tags=["Platform Admin"])
api_router.include_router(_pa_me_router, tags=["Me"])
api_router.include_router(_pa_internal_router, prefix="/internal", tags=["Internal"])
# --- Admin review #14 end ---
# --- G2 topics begin --- (COURSE_GENERALITY_AUDIT 4.4: staff read, platform admin writes)
from app.lms.taxonomy.router import admin_router as _taxonomy_admin_router  # noqa: E402
from app.lms.taxonomy.router import router as _taxonomy_router  # noqa: E402

api_router.include_router(_taxonomy_router, tags=["Taxonomy"])
api_router.include_router(_taxonomy_admin_router, prefix="/admin", tags=["Platform Admin"])
# --- G2 topics end ---
# --- D1 diagnostic plan begin --- (DIAGNOSTIC_ONBOARDING_DESIGN C.3, C.11: plan coverage, the go-live gate)
from app.lms.plans.router import admin_router as _plans_admin_router  # noqa: E402
from app.lms.plans.router import router as _plans_router  # noqa: E402

api_router.include_router(_plans_router, tags=["Study plan"])
api_router.include_router(_plans_admin_router, prefix="/admin", tags=["Platform Admin"])
# --- D1 diagnostic plan end ---
# --- D2 diagnostic begin --- (DIAGNOSTIC_ONBOARDING_DESIGN C.6: the student's set; importing registers the hook)
from app.lms.diagnostic.router import router as _diagnostic_router  # noqa: E402

api_router.include_router(_diagnostic_router, prefix="/courses", tags=["Study plan"])
# --- D2 diagnostic end ---
# --- Finik QR payments begin --- (docs/designs/finik-payments.md)
from app.lms.payments.router import admin_router as _pay_admin_router  # noqa: E402
from app.lms.payments.router import me_router as _pay_me_router  # noqa: E402
from app.lms.payments.router import webhook_router as _pay_webhook_router  # noqa: E402

api_router.include_router(_pay_me_router, prefix="/me", tags=["Me"])
api_router.include_router(_pay_webhook_router, prefix="/webhooks", tags=["Payments"])
api_router.include_router(_pay_admin_router, prefix="/admin", tags=["Platform Admin"])
# --- Finik QR payments end ---
