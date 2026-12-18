"""Imports every LMS model (Phases 1-5) so Base.metadata (create_all, Alembic) sees them."""
from app.lms.audit.models import AdminAuditLog  # noqa: F401
from app.lms.core.ratelimit import RateLimitBucket  # noqa: F401
from app.lms.courses.models import Course  # noqa: F401
from app.lms.enrollments.models import Enrollment, EnrollmentEvent  # noqa: F401
from app.lms.teachers.models import TeacherRequest  # noqa: F401
from app.lms.content.models import (  # noqa: F401,E402
    BankQuestion, Passage, PassageVersion, QuestionBank, QuestionVersion, TranslationGroup,
)
from app.lms.files.models import Asset, AssetBlob  # noqa: F401,E402
from app.lms.assessments.models import (  # noqa: F401,E402
    Assessment, AssessmentItem, AssessmentSection, AssessmentVersion,
)
from app.lms.attempts.models import Attempt, AttemptItem, AttemptSection  # noqa: F401,E402
from app.lms.grading.models import (  # noqa: F401,E402
    AttemptGrade, CourseGrade, GradeCategory, GradeEvent, GradingScheme, GradingSchemeVersion, Submission,
)
from app.lms.ort.models import LegacyOrtExport  # noqa: F401,E402
# --- Phase 6 S1 begin ---
from app.lms.organizations.models import (  # noqa: F401,E402
    Invitation, Organization, OrganizationMember, OrganizationTemplateGrant,
)
# --- Phase 6 S1 end ---
# --- Phase 7a S1 begin ---
from app.lms.assignments.models import (  # noqa: F401,E402
    Assignment, AssignmentOverride, AssignmentRubricCriterion, AssignmentSubmission, SubmissionRubricScore,
)
from app.lms.accommodations.models import EnrollmentAccommodation  # noqa: F401,E402
# --- Phase 7a S1 end ---
# --- Phase 7b S1 begin ---
from app.lms.exam_templates.models import ExamTemplate, ExamTemplateVersion  # noqa: F401,E402
# --- Phase 7b S1 end ---
# --- Phase 7c S1 begin ---
from app.lms.quiz_editor.models import QuestionDraft  # noqa: F401,E402
# --- Phase 7c S1 end ---
# --- Phase 8a S1 begin ---
from app.lms.pages.models import Page  # noqa: F401,E402
from app.lms.course_files.models import CourseFile  # noqa: F401,E402
from app.lms.course_videos.models import CourseVideo  # noqa: F401,E402  (lesson videos, 0036)
from app.lms.announcements.models import Announcement  # noqa: F401,E402
from app.lms.modules.models import (  # noqa: F401,E402
    CourseModule, ItemCompletionRequirement, ItemProgress, ItemRequirementStatus, ModuleItem, ModulePrerequisite,
    ModuleProgress,
)
# --- Phase 8a S1 end ---
# --- Phase 9 S1 begin ---
from app.lms.organizations.roster_models import RosterImport  # noqa: F401,E402
from app.lms.enrollment_forms.models import (  # noqa: F401,E402
    EnrollmentApplication, EnrollmentForm, EnrollmentFormField,
)
# --- Phase 9 S1 end ---
# --- Phase 10 S0 begin ---
from app.lms.progress.models import CourseGoal  # noqa: F401,E402
from app.lms.statistics.models import AssessmentItemStat, AssessmentVersionStats  # noqa: F401,E402
# --- Phase 10 S0 end ---
from app.lms.exam_prep.models import ExamGoal  # noqa: F401,E402  (Exam prep S2)
# --- Phase 11 S1 begin ---
from app.lms.privacy.models import ConsentRecord, DataRequest, PolicyVersion  # noqa: F401,E402
from app.lms.guardian.models import GuardianLink, GuardianPairingCode  # noqa: F401,E402
# --- Phase 11 S1 end ---
from app.lms.mfa.models import MfaRecoveryCode  # noqa: F401,E402  (S1 admin security)
from app.lms.access.models import AccessPass, ActivationCode, ActivationCodeBatch, PlatformSetting  # noqa: F401,E402  (S3 access)
from app.lms.payments.models import Payment  # noqa: F401,E402  (Finik QR payments, 0046)
from app.lms.email_change.models import EmailChangeRequest  # noqa: F401,E402  (S4 email change)
from app.lms.oauth.models import UserIdentity  # noqa: F401,E402  (social sign-in, AUTH_SOCIAL_DESIGN 2.2)
from app.lms.infra.models import InfraSnapshot  # noqa: F401,E402  (I5a infrastructure panel)
from app.lms.platform_announcements.models import PlatformAnnouncement  # noqa: F401,E402  (admin review #14)
from app.lms.taxonomy.models import ModuleItemTopic, ModuleTopic, TaxonomyTopic  # noqa: F401,E402  (G2 0041, D1 0042)
from app.lms.plans.models import StudyPlan, StudyPlanModule, TopicEstimate  # noqa: F401,E402  (D1 0042, the plan)
