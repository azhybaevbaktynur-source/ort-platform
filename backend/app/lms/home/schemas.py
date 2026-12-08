"""`GET /me/home` response (PHASE_6_DESIGN 8.4). Allow-lists: nothing here carries answer keys, points of
unreleased grades, join codes or other students' data. Localized titles stay `{lang: text}` dicts."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Literal, Optional

from pydantic import BaseModel, Field, model_serializer

IN_PROGRESS_MAX = 3
NEXT_UP_MAX = 3
LATEST_RESULTS_MAX = 3
COURSES_MAX = 10
TODO_MAX = 20


class HomeInProgressOut(BaseModel):
    attempt_id: uuid.UUID
    assessment_id: uuid.UUID
    assessment_title: dict
    course_id: uuid.UUID
    course_title: dict
    started_at: datetime


class HomeNextUpOut(BaseModel):
    """Phase 7a (PHASE_7A_DESIGN 3.9): one assignment; quiz rows link to the lobby (`assessment_id`), text/file rows
    to the submit page (`assignment_id`). Dates are the caller's effective ones (override-aware)."""
    assignment_id: uuid.UUID
    kind: str
    assessment_id: Optional[uuid.UUID] = None  # quiz only
    course_id: uuid.UUID
    course_title: dict
    title: dict
    due_at: Optional[datetime] = None
    available_until: Optional[datetime] = None
    attempts_left: Optional[int] = None  # None = unlimited attempts (or a hand-in assignment)


class HomeTodoOut(BaseModel):
    """UX rework (UX_REWORK_DESIGN C): one dashboard "to do" row. `attempt_id` set: an attempt in progress (opens the
    player). Otherwise a quiz opens its lobby (`assessment_id`), text/file the submit page (`assignment_id`). Dates
    are the caller's effective ones (override-aware); `overdue`: the effective due date has passed."""
    kind: str
    assignment_id: Optional[uuid.UUID] = None
    assessment_id: Optional[uuid.UUID] = None  # quiz only
    attempt_id: Optional[uuid.UUID] = None
    course_id: uuid.UUID
    course_title: dict
    title: dict
    due_at: Optional[datetime] = None
    available_until: Optional[datetime] = None
    overdue: bool = False


class HomeResultOut(BaseModel):
    assignment_id: uuid.UUID  # Phase 7a: released quiz results and released manual grades
    kind: str
    assessment_id: Optional[uuid.UUID] = None  # quiz only
    course_id: uuid.UUID
    course_title: dict
    title: dict
    display_value: Optional[Decimal] = None
    label: Optional[str] = None
    labels: dict = {}  # `{label: text}` when the scheme version defines a text for `label`
    scheme_type: Optional[str] = None
    max_value: Optional[Decimal] = None  # what `display_value` reads against ("7 / 10", "132 / 245")
    released_at: datetime
    kept_attempt_id: Optional[uuid.UUID] = None
    is_personal_best: bool = False


class HomeProgressOut(BaseModel):
    """Requirements of visible module items, as the student's Modules page counts them; from the stored caches."""
    done: int
    total: int


class HomeCourseOut(BaseModel):
    id: uuid.UUID
    title: dict
    description: Optional[dict] = None
    languages: list[str]
    default_language: str
    owner_display_name: str
    organization_display_name: Optional[str] = None  # root organization; null for a personal one
    is_platform_course: bool
    next_due_at: Optional[datetime] = None
    in_progress: bool
    progress: Optional[HomeProgressOut] = None  # null: no module item with a requirement, so no bar
    # Student UI U2 (STUDENT_UI_DESIGN §4.1): `exam_prep` courses are listed in the student shell's exam switcher
    student_layout: Literal["exam_prep", "general"] = "general"
    # Student UI U9; STUDENT_IA_DESIGN 6.2.1: the six tab flags of `GET /courses/{id}`, for every course, read with the
    # list (never null since step 3a S1)
    features: Optional["CourseFeaturesOut"] = None
    # F7a (STUDENT_UI_FIX_PLAN 7.2): the one course card's cover and meta line
    cover_url: Optional[str] = None
    tests_count: int = 0
    lessons_count: int = 0
    # TEACHER_TO_STUDENT_MAP 2.3: the exam a lesson course belongs to (the shell keeps that exam's switcher chip)
    exam_course_id: Optional[uuid.UUID] = None
    # --- STUDENT_IA_DESIGN 6.2.2 begin --- (the hub's grouped cards: group, countdown, next step, last result)
    exam_family: Optional[str] = None  # null = «Другие курсы»
    subject: Optional[str] = None  # null = the family's main course
    exam_date: Optional[date] = None  # exam-prep courses only (`settings.exam_date` of the loaded row)
    next_step: Optional["HomeNextStepOut"] = None  # never null in an answer: `open` when nothing else applies
    last_result: Optional["HomeLastResultOut"] = None  # the newest released result of the course
    # --- STUDENT_IA_DESIGN 6.2.2 end ---


# --- Phase 8a S3 begin --- (PHASE_8A_DESIGN 5.4, 6.7, 8.1: "continue in course" strip and announcements)
from app.lms.announcements.schemas import AnnouncementHomeOut  # noqa: E402
from app.lms.modules.schemas import ItemLinkOut  # noqa: E402

MODULES_NEXT_MAX = 3


class HomeModuleNextOut(BaseModel):
    """"Continue in *course*: *item*": per course, the first visible item that is not done (F5a: unmet requirement,
    unviewed lesson, unsubmitted test) in the first open (`unlocked`/`started`/`completed`) published module that has
    one, Pro modules only with a pass. Read from the stored caches and facts only (`module_progress`,
    `item_requirement_status`, `item_progress`, `submissions`; never evaluates, design 6.7). Titles are `{lang: text}`."""
    course_id: uuid.UUID
    course_title: dict
    module_id: uuid.UUID
    module_title: dict
    state: str
    item_id: uuid.UUID
    kind: str
    title: dict
    link: Optional[ItemLinkOut] = None
    is_video: bool = False  # a url item that is an allowlisted YouTube / Vimeo video (the syllabus's `parse_video` rule)
# --- Phase 8a S3 end ---


# --- STUDENT_IA_DESIGN 6.2.2 begin ---
class HomeNextStepOut(BaseModel):
    """The course card's one button, first that applies: `resume_test` (the caller's newest open attempt of the course:
    `attempt_id`, `assessment_id`, the test's title), `continue_lesson` (the course's `modules_next` row: module, item,
    link), `start` (the course's first `next_up` assignment: `assignment_id`, `assignment_kind`, the quiz's
    `assessment_id`), else `open` (the course page). Titles are `{lang: text}`."""
    kind: Literal["resume_test", "continue_lesson", "start", "open"]
    title: Optional[dict] = None
    attempt_id: Optional[uuid.UUID] = None
    assessment_id: Optional[uuid.UUID] = None
    assignment_id: Optional[uuid.UUID] = None
    assignment_kind: Optional[str] = None
    module_id: Optional[uuid.UUID] = None
    item_id: Optional[uuid.UUID] = None
    item_kind: Optional[str] = None
    link: Optional[ItemLinkOut] = None
    is_video: bool = False


class HomeLastResultOut(BaseModel):
    """The newest released result of the course, by the same student gate as `latest_results` ("132 / 245")."""
    value: Optional[Decimal] = None
    max_value: Optional[Decimal] = None
    label: Optional[str] = None
    labels: dict = {}
    scheme_type: Optional[str] = None
    at: datetime


from app.lms.courses.schemas import CourseFeaturesOut  # noqa: E402

HomeCourseOut.model_rebuild()
NEXT_STEP_KEYS = frozenset(HomeNextStepOut.model_fields)
LAST_RESULT_KEYS = frozenset(HomeLastResultOut.model_fields)
# --- STUDENT_IA_DESIGN 6.2.2 end ---


# --- Phase 9 S4 begin --- (PHASE_9_DESIGN 8.1: "Pending applications" line; ids, titles and dates only)
PENDING_APPLICATIONS_MAX = 3


class HomeApplicationOut(BaseModel):
    application_id: uuid.UUID
    course_id: uuid.UUID
    course_title: dict
    submitted_at: datetime
# --- Phase 9 S4 end ---


# --- Accounts begin --- (docs/archive/2026-11-03_ACCOUNTS.md B)
TEACHER_DECISION_SHOWN_DAYS = 14


class HomeTeacherApplicationOut(BaseModel):
    status: str  # pending, approved, rejected, revoked
    decided_at: Optional[datetime] = None
    reason: Optional[str] = None
    reapply_available_at: Optional[datetime] = None
# --- Accounts end ---


# --- Exam prep S2 begin --- (docs/state/ROADMAP.md S2: "From the platform", one-tap join)
PLATFORM_COURSES_MAX = 6


class HomePlatformCourseOut(BaseModel):
    """A published, catalog-listed, open course of the platform organization the caller is not a member of. Card
    fields only: no join code, limit or roster data."""
    id: uuid.UUID
    title: dict
    description: Optional[dict] = None
    languages: list[str]
    default_language: str
    owner_display_name: str
    organization_display_name: Optional[str] = None
    is_platform_course: bool = True
    # F7a (STUDENT_UI_FIX_PLAN 7.2)
    cover_url: Optional[str] = None
    tests_count: int = 0
    lessons_count: int = 0
    has_paid_tests: bool = False  # F7: a published paid test (the card's quiet "Pro" mark)
# --- Exam prep S2 end ---


# --- Exam space E4 begin --- (EXAM_SPACE_DESIGN B.1 «Sidebar and hub»: one hub card per exam, flag on only)
def _absent(value) -> bool:
    """E4: the exam-space fields are left out of the JSON (not `null`) while the flag is off for the caller, so those
    answers stay byte-identical to the ones before E4."""
    return value is None


class HomeExamMockOut(BaseModel):
    """The newest released mock of the exam ("150 / 245")."""
    value: Optional[Decimal] = None
    max_value: Optional[Decimal] = None
    at: Optional[datetime] = None


class HomeExamOut(BaseModel):
    """One exam of the hub (`exam_prep.hub.exam_cards`): `progress` = the requirements done over the exam's linked
    lesson courses the caller is in (null without any), `next` = the space's «Далее» (`SpaceStepOut`: resume, lesson,
    pro, mock or open_path), `last_mock` = the newest released mock (null without one). `lesson_course_ids`: the
    linked lesson courses (their pages belong to the exam's space)."""
    exam_course_id: uuid.UUID
    lesson_course_ids: list[uuid.UUID] = []
    progress: Optional[HomeProgressOut] = None
    next: "SpaceStepOut"
    last_mock: Optional[HomeExamMockOut] = None


class BootstrapExamOut(BaseModel):
    """An exam of the caller for the shell (flag on): the sidebar's «Мои экзамены» order (enrolment `activated_at`)
    and the linked lesson courses whose pages make the exam's row current."""
    id: uuid.UUID
    lesson_course_ids: list[uuid.UUID] = []


from app.lms.exam_prep.space_schemas import SpaceStepOut  # noqa: E402

HomeExamOut.model_rebuild()
# --- Exam space E4 end ---


class HomeOut(BaseModel):
    in_progress: list[HomeInProgressOut]
    next_up: list[HomeNextUpOut]
    latest_results: list[HomeResultOut]
    courses: list[HomeCourseOut]
    courses_total: int  # all active student courses; `courses` holds at most COURSES_MAX of them
    pending_invitations: int
    # --- Phase 8a S3 begin ---
    modules_next: list[HomeModuleNextOut] = []
    announcements: list[AnnouncementHomeOut] = []  # latest three, never a body
    # --- Phase 8a S3 end ---
    pending_applications: list[HomeApplicationOut] = []  # Phase 9 S4: newest three, never answers
    todo: list[HomeTodoOut] = []  # UX rework: at most TODO_MAX rows, in-progress attempts first
    teacher_application: Optional[HomeTeacherApplicationOut] = None  # Accounts: null unless there is something to say
    platform_courses: list[HomePlatformCourseOut] = []  # Exam prep S2: at most PLATFORM_COURSES_MAX
    # Exam space E4: the hub's exam cards in enrolment order; only with the flag on for the caller (absent otherwise)
    exams: Optional[list[HomeExamOut]] = Field(default=None, exclude_if=_absent)


HOME_EXAM_SPACE_KEYS = frozenset({"exams"})  # E4: present only with the exam space on
HOME_KEYS = frozenset(HomeOut.model_fields) - HOME_EXAM_SPACE_KEYS
HOME_EXAM_KEYS = frozenset(HomeExamOut.model_fields)
# --- Phase 8a S3 begin ---
MODULES_NEXT_KEYS = frozenset(HomeModuleNextOut.model_fields)
ANNOUNCEMENT_KEYS = frozenset(AnnouncementHomeOut.model_fields)
# --- Phase 8a S3 end ---
PENDING_APPLICATION_KEYS = frozenset(HomeApplicationOut.model_fields)  # Phase 9 S4
TEACHER_APPLICATION_KEYS = frozenset(HomeTeacherApplicationOut.model_fields)  # Accounts
IN_PROGRESS_KEYS = frozenset(HomeInProgressOut.model_fields)
NEXT_UP_KEYS = frozenset(HomeNextUpOut.model_fields)
TODO_KEYS = frozenset(HomeTodoOut.model_fields)
RESULT_KEYS = frozenset(HomeResultOut.model_fields)
COURSE_KEYS = frozenset(HomeCourseOut.model_fields)
PROGRESS_KEYS = frozenset(HomeProgressOut.model_fields)
PLATFORM_COURSE_KEYS = frozenset(HomePlatformCourseOut.model_fields)  # Exam prep S2


# --- PERFORMANCE_AUDIT S2 begin --- (`GET /me/bootstrap`: the shell's one request; composition of existing answers)
if TYPE_CHECKING:  # resolved by `home.bootstrap` (model_rebuild): these modules import this one
    from app.lms.access.schemas import MyAccessOut
    from app.lms.courses.lesson_courses import LessonCourseOut
    from app.lms.exam_prep.schemas import ExamPrepOut  # PERFORMANCE_AUDIT P2
    from app.lms.privacy.schemas import NeedOut
    from app.lms.progress.schemas import ActivityOut  # PERFORMANCE_AUDIT P2
    from app.lms.teachers.schemas import MeOut


class PrivacyBannerOut(BaseModel):
    """What the shell's privacy line needs: `GET /me/privacy` without `requests`."""
    age_band: Optional[str] = None
    consent_state: str
    consent_due_at: Optional[datetime] = None
    needs: list[NeedOut]


class BootstrapStudentOut(BaseModel):
    courses: list[HomeCourseOut]  # `GET /me/home/courses?limit=50`'s first page (every student course)
    access: Optional[MyAccessOut] = None  # `GET /me/access`; null without an exam-prep course or in Student view
    # exam course id -> `GET /courses/{exam}/lesson-courses`, for every exam-prep course of `courses`. Exam space E4:
    # absent with the flag on (the exam's Путь holds its lesson courses; `courses` has no linked lesson course of the
    # caller's exams), replaced by `exams`
    lesson_courses: Optional[dict[str, list[LessonCourseOut]]] = Field(default_factory=dict, exclude_if=_absent)
    exams: Optional[list[BootstrapExamOut]] = Field(default=None, exclude_if=_absent)  # E4: flag on only


class BootstrapFeaturesOut(BaseModel):
    """Rollout flags for the caller (EXAM_SPACE_DESIGN C.5, owner answer Q8): `exam_space` = `LMS_EXAM_SPACE` is `on`,
    or `allowlist` and the caller is on the platform admin's list."""
    exam_space: bool = False


class BootstrapOut(BaseModel):
    me: MeOut  # `GET /me/lms`
    features: BootstrapFeaturesOut = BootstrapFeaturesOut()  # Exam space E1
    pending_invitations: int  # the count of `GET /me/invitations` (0 in Student view)
    privacy: Optional[PrivacyBannerOut] = None  # null in Student view
    student: Optional[BootstrapStudentOut] = None  # null for a person who teaches and learns nowhere
    # --- PERFORMANCE_AUDIT P2 begin --- (`?include=home`: the student home's own reads in the same answer; the three
    # keys are left out of the answer unless asked, so the default answer stays the same)
    home: Optional[HomeOut] = None  # `GET /me/home`; only with `student`
    # exam course id -> `GET /courses/{id}/exam-prep`, for the home's exam course (at most one)
    exam_prep: Optional[dict[str, ExamPrepOut]] = None
    # STUDENT_IA_DESIGN 6.2.3: {"all": the 7-day activity over all the student's courses} (was: the exam course's)
    activity: Optional[dict[str, ActivityOut]] = None

    @model_serializer(mode="wrap")
    def _home_only_when_asked(self, handler):
        out = handler(self)
        if self.home is None:
            for k in BOOTSTRAP_HOME_KEYS:
                out.pop(k, None)
        return out
    # --- PERFORMANCE_AUDIT P2 end ---


BOOTSTRAP_HOME_KEYS = frozenset({"home", "exam_prep", "activity"})  # PERFORMANCE_AUDIT P2
BOOTSTRAP_KEYS = frozenset(BootstrapOut.model_fields) - BOOTSTRAP_HOME_KEYS
BOOTSTRAP_HOME_ACTIVITY_DAYS = 7  # the home's streak strip (`ExamPrepHome`)
BOOTSTRAP_ACTIVITY_ALL = "all"  # STUDENT_IA_DESIGN 6.2.3: the key of the cross-course activity
BOOTSTRAP_COURSES_LIMIT = 50
# --- PERFORMANCE_AUDIT S2 end ---
