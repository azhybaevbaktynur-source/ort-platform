"""LMS test isolation: every LMS test starts with empty LMS tables, only the seeded test accounts, the system
grading schemes and empty process caches.

Called by the autouse `clean_lms_tables` fixture in tests/conftest.py (not a tests/lms/conftest.py fixture: when
command-line paths interleave directories, e.g. `tests/lms/a.py tests/b.py tests/lms/c.py`, pytest builds a second
`tests/lms` package node and the already-imported conftest's fixtures are not visible to it, so `c.py` silently
ran without isolation, without the system-scheme seed and with a stale version cache)."""
from sqlalchemy import delete, update

from app.db import session as db_session

SEED_USER_IDS = ("usr_admin_01", "usr_student_01")


def reset_lms_state() -> None:
    from app.lms.audit.models import AdminAuditLog
    from app.lms.core.ratelimit import RateLimitBucket
    from app.lms.courses.models import Course
    from app.lms.enrollments.models import Enrollment, EnrollmentEvent
    from app.lms.teachers.models import TeacherRequest
    from app.models.user import User
    from app.lms.ort.models import LegacyOrtExport

    from app.lms.content.models import (
        BankQuestion, Passage, PassageVersion, QuestionBank, QuestionVersion, TranslationGroup,
    )
    from app.lms.files.models import Asset, AssetBlob

    from app.lms.assessments.models import Assessment, AssessmentItem, AssessmentSection, AssessmentVersion
    from app.lms.attempts.models import Attempt, AttemptItem, AttemptSection
    from app.lms.grading.models import (
        AttemptGrade, CourseGrade, GradeCategory, GradeEvent, GradingScheme, GradingSchemeVersion, Submission,
    )

    # FK-safe order: children first, users last. Seed accounts stay.
    phase2 = [QuestionVersion, BankQuestion, PassageVersion, Passage, TranslationGroup, QuestionBank, Asset, AssetBlob]
    tables = phase2 + [EnrollmentEvent, Enrollment, TeacherRequest, AdminAuditLog, RateLimitBucket, Course, LegacyOrtExport]
    with db_session.engine.begin() as conn:
        if conn.dialect.name == "postgresql":  # teardown may purge the append-only grade_events (S7 guard)
            from sqlalchemy import text

            from app.lms.grading.models import ALLOW_PURGE_SQL

            conn.execute(text(ALLOW_PURGE_SQL))
        # --- Phase 11 S1 begin --- privacy rows reference users and policy versions (RESTRICT); seed users are put back
        from app.lms.guardian.models import GuardianLink, GuardianPairingCode
        from app.lms.privacy.models import ConsentRecord, DataRequest, PolicyVersion

        for model in (ConsentRecord, DataRequest, GuardianLink, GuardianPairingCode, PolicyVersion):
            conn.execute(delete(model.__table__))
        conn.execute(update(User.__table__).where(User.id.in_(SEED_USER_IDS)).values(
            consent_state="legacy", consent_due_at=None, age_band=None, deleted_at=None, token_version=0,
            mfa_secret_enc=None, mfa_pending_secret_enc=None, mfa_enabled_at=None, mfa_last_step=None,
            last_login_at=None))
        # --- Finik payments --- payments reference users and passes (RESTRICT): before both
        from app.lms.payments.models import Payment

        conn.execute(delete(Payment.__table__))
        # --- S1 admin security --- recovery codes reference users (CASCADE, but SQLite may not enforce it)
        from app.lms.mfa.models import MfaRecoveryCode

        conn.execute(delete(MfaRecoveryCode.__table__))
        # --- S3 access --- passes reference codes and users; codes reference batches and users (RESTRICT)
        from app.lms.access.models import AccessPass, ActivationCode, ActivationCodeBatch, PlatformSetting

        for model in (AccessPass, ActivationCode, ActivationCodeBatch, PlatformSetting):
            conn.execute(delete(model.__table__))
        # --- S4 email change --- pending changes reference users
        from app.lms.email_change.models import EmailChangeRequest

        conn.execute(delete(EmailChangeRequest.__table__))
        # --- social sign-in --- linked provider accounts reference users
        from app.lms.oauth.models import UserIdentity

        conn.execute(delete(UserIdentity.__table__))

        # --- I5a infrastructure panel --- cached provider snapshots (no references)
        from app.lms.infra.models import InfraAlert, InfraSnapshot

        conn.execute(delete(InfraSnapshot.__table__))
        conn.execute(delete(InfraAlert.__table__))  # usage alerts dedup rows (no references)
        # --- admin review #14 --- platform announcements reference users (SET NULL); their banner cache is per process
        from app.lms.platform_announcements.models import PlatformAnnouncement
        from app.lms.platform_announcements.service import cache_clear as _announcements_cache_clear

        conn.execute(delete(PlatformAnnouncement.__table__))
        _announcements_cache_clear()
        # --- Phase 11 S1 end ---
        # --- Phase 7a S1 begin --- hand-ins, rubric scores, overrides, accommodations before the submissions
        from app.lms.accommodations.models import EnrollmentAccommodation
        from app.lms.assignments.models import (
            Assignment, AssignmentOverride, AssignmentRubricCriterion, AssignmentSubmission, SubmissionRubricScore,
        )

        conn.execute(delete(SubmissionRubricScore.__table__))
        conn.execute(update(Submission.__table__).values(graded_item_id=None))
        for model in (AssignmentSubmission, AssignmentRubricCriterion, AssignmentOverride, EnrollmentAccommodation):
            conn.execute(delete(model.__table__))
        # --- Phase 7a S1 end ---
        # --- Phase 8a S1 begin --- course structure (children first; before assignments, assets, enrollments,
        # courses and users, which its rows reference with RESTRICT)
        from app.lms.announcements.models import Announcement
        from app.lms.course_files.models import CourseFile
        from app.lms.modules.models import (
            CourseModule, ItemCompletionRequirement, ItemProgress, ItemRequirementStatus, ModuleItem,
            ModulePrerequisite, ModuleProgress,
        )
        from app.lms.pages.models import Page

        from app.lms.course_videos.models import CourseVideo  # lesson videos (0036): after items, before assets
        from app.lms.modules.models import CourseStage  # STUDENT_STEP1 (0039): after modules, before courses
        from app.lms.taxonomy.models import ModuleTopic, TaxonomyTopic  # G2 (0041): links before modules
        from app.lms.taxonomy.models import ModuleItemTopic  # D1 (0042): lesson links before items
        from app.lms.plans.models import StudyPlan, StudyPlanModule, TopicEstimate  # D1 (0042): before modules,
        # courses, topics and users (RESTRICT)

        for model in (StudyPlanModule, StudyPlan, TopicEstimate, ModuleItemTopic):
            conn.execute(delete(model.__table__))
        conn.execute(delete(ModuleTopic.__table__))
        for model in (ItemRequirementStatus, ModuleProgress, ItemProgress, ItemCompletionRequirement,
                      ModulePrerequisite, ModuleItem, CourseVideo, CourseModule, CourseStage, CourseFile,
                      Announcement):
            conn.execute(delete(model.__table__))
        conn.execute(update(Course.__table__).values(home_page_id=None))
        conn.execute(delete(Page.__table__))
        # --- Phase 8a S1 end ---
        # Phase 4 first (design 2.8): grade rows, then the FKs into categories and scheme versions.
        for model in (GradeEvent, CourseGrade, AttemptGrade, Submission):
            conn.execute(delete(model.__table__))
        conn.execute(delete(Assignment.__table__))  # --- Phase 7a S1 --- (after submissions, before assessments)
        # --- Phase 7b S1 begin --- exam templates: versions reference scheme versions, templates orgs and users
        from app.lms.exam_templates.models import ExamTemplate, ExamTemplateVersion

        conn.execute(update(Assessment.__table__).values(exam_template_version_id=None))
        conn.execute(update(ExamTemplate.__table__).values(current_version_id=None))
        # --- Phase 8b S1 begin --- sandbox courses reference their template (SET NULL; explicit for clarity)
        conn.execute(update(Course.__table__).where(Course.sandbox_for_template_id.isnot(None))
                     .values(sandbox_for_template_id=None))
        # --- Phase 8b S1 end ---
        for model in (ExamTemplateVersion, ExamTemplate):
            conn.execute(delete(model.__table__))
        # --- Phase 7b S1 end ---
        conn.execute(update(Assessment.__table__).values(grading_scheme_version_id=None, grade_category_id=None))
        conn.execute(update(Course.__table__).values(grading_scheme_version_id=None))
        conn.execute(delete(GradeCategory.__table__))
        conn.execute(update(GradingScheme.__table__).values(current_version_id=None))
        for model in (GradingSchemeVersion, GradingScheme):
            conn.execute(delete(model.__table__))
        # Phase 3 (attempts, then assessment rows; child items before parents).
        for model in (AttemptItem, AttemptSection, Attempt):
            conn.execute(delete(model.__table__))
        # --- Phase 7c S1 begin --- drafts reference items and sections; quiz banks reference their assessment
        from app.lms.quiz_editor.models import QuestionDraft

        conn.execute(delete(QuestionDraft.__table__))
        conn.execute(update(QuestionBank.__table__).values(assessment_id=None))
        # --- Phase 7c S1 end ---
        # --- Phase 10: statistics cache and goals reference versions, questions, courses and enrollments ---
        from app.lms.progress.models import CourseGoal
        from app.lms.statistics.models import AssessmentItemStat, AssessmentVersionStats

        from app.lms.exam_prep.models import ExamGoal  # Exam prep S2

        for model in (AssessmentItemStat, AssessmentVersionStats, CourseGoal, ExamGoal):
            conn.execute(delete(model.__table__))
        conn.execute(update(Assessment.__table__).values(published_version_id=None))
        conn.execute(delete(AssessmentItem.__table__).where(AssessmentItem.parent_item_id.isnot(None)))
        for model in (AssessmentItem, AssessmentVersion, AssessmentSection, Assessment):
            conn.execute(delete(model.__table__))
        # Break the circular version FKs first.
        conn.execute(update(BankQuestion.__table__).values(current_version_id=None, imported_version_id=None))
        conn.execute(update(Passage.__table__).values(current_version_id=None, imported_version_id=None))
        # --- Phase 6 S1 begin --- organization rows (members, invitations, grants before courses and users)
        from app.lms.organizations.models import (
            Invitation, Organization, OrganizationMember, OrganizationTemplateGrant,
        )

        for model in (OrganizationMember, Invitation, OrganizationTemplateGrant):
            conn.execute(delete(model.__table__))
        # --- Phase 6 S1 end ---
        # --- Phase 9 S1 begin --- applications (enrollments, forms, courses, users: RESTRICT), form fields and forms,
        # roster imports (organizations, courses: RESTRICT; invitations already gone) before courses and organizations
        from app.lms.enrollment_forms.models import EnrollmentApplication, EnrollmentForm, EnrollmentFormField
        from app.lms.organizations.roster_models import RosterImport

        for model in (EnrollmentApplication, EnrollmentFormField, EnrollmentForm, RosterImport):
            conn.execute(delete(model.__table__))
        conn.execute(update(QuestionBank.__table__).values(copied_from_bank_id=None))
        conn.execute(update(BankQuestion.__table__).values(copied_from_question_id=None))
        # --- Phase 9 S1 end ---
        for model in tables:
            conn.execute(delete(model.__table__))
        conn.execute(delete(TaxonomyTopic.__table__))  # G2: after bank_questions (topic_id RESTRICT)
        # --- Phase 6 S1 begin --- organizations themselves after courses and banks
        # Phase 9 S1: departments first, deepest first (a department keeps its parent: CHECK department_has_parent)
        for depth in (2, 1, 0):
            conn.execute(delete(Organization.__table__).where(Organization.depth >= depth))
        # --- Phase 6 S1 end ---
        conn.execute(delete(User.__table__).where(User.id.notin_(SEED_USER_IDS)))
    _reset_storage_caches()
    _reset_phase3_caches()
    _phase4_setup()
    _privacy_setup()


def _privacy_setup() -> None:
    """Phase 11 S1: re-seed the policy versions from the manifest."""
    from app.lms.privacy.seed import ensure_policies

    db = db_session.SessionLocal()
    try:
        ensure_policies(db)
    finally:
        db.close()


def _phase4_setup() -> None:
    """Re-seed the system grading schemes, reset the version cache and re-register the Phase 4 hook
    (some Phase 3 tests clear ATTEMPT_SCORED_HOOKS)."""
    from app.lms.diagnostic.hooks import register_hooks as register_diagnostic_hooks
    from app.lms.diagnostic.router import reset_refresh_state
    from app.lms.grading import register_hooks
    from app.lms.grading.schemes import reset_version_cache
    from app.lms.grading.seeds import ensure_system_schemes

    register_hooks()
    register_diagnostic_hooks()  # D2: the diagnostic's scored hook (some tests clear ATTEMPT_SCORED_HOOKS)
    reset_refresh_state()
    from app.lms.plans.service import register_hooks as register_plan_hooks

    register_plan_hooks()  # D3: the study plan's final-attempt hook
    reset_version_cache()
    db = db_session.SessionLocal()
    try:
        ensure_system_schemes(db)
    finally:
        db.close()


def _reset_phase3_caches() -> None:
    """Reset the payload/grading caches and the autosave bucket once later slices provide them."""
    for module, names in (
        ("app.lms.assessments.cache", ("reset_cache", "reset_caches")),
        ("app.lms.attempts.grading", ("reset_grading_caches",)),
        ("app.lms.attempts.autosave", ("reset_bucket", "reset_autosave_bucket")),
        ("app.lms.attempts.sweep", ("reset_sweep_state",)),
        ("app.lms.core.read_limit", ("reset",)),  # CP-1 M2
    ):
        try:
            mod = __import__(module, fromlist=["_"])
        except ImportError:
            continue
        for name in names:
            fn = getattr(mod, name, None)
            if callable(fn):
                fn()


def _reset_storage_caches() -> None:
    """Reset the blob-storage singleton and media LRU once slice C3 provides them."""
    try:
        from app.lms.files import storage
    except ImportError:
        return
    for name in ("reset_blob_storage", "reset_storage_singleton"):
        fn = getattr(storage, name, None)
        if callable(fn):
            fn()
    try:
        from app.lms.files import media
    except ImportError:
        return
    fn = getattr(media, "reset_media_cache", None)
    if callable(fn):
        fn()
