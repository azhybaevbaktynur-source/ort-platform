"""`GET /courses/{exam}/space` (docs/designs/exam-space.md B.2 with the owner's answers of 2026-12-07).
Allow-list: the caller's own data only; no answer keys, no other student, no unreleased score."""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.lms.exam_prep.schemas import GoalOut, ScorePoint
from app.lms.modules.schemas import ItemLinkOut, ItemRefOut, ModuleStudentOut, ModulesStudentOut


def _absent(value) -> bool:
    """D4: the plan fields are left out of the JSON (not `null`) when the study plan is off or not built, so the
    output without a plan stays byte-identical to the one before D4."""
    return value is None


class SpaceStepPlanOut(BaseModel):
    """D5 polish: why «Далее» names this step when it comes from a plan module: the module's `mark`, its title and
    the weak topics behind the mark (`reason.weak` of the plan row, at most `STEP_WEAK_TOPICS_MAX`, LocalizedText
    titles the reader's language is picked from; empty when the plan row names none)."""
    mark: Literal["start_here", "normal", "review_first", "known", "optional"]
    module_title: Optional[dict] = None
    weak_topics: list[dict] = []


STEP_WEAK_TOPICS_MAX = 3


class SpaceStepOut(BaseModel):
    """One step of «Далее». `next.kind`: resume (an open attempt), lesson (the first not-done lesson of the path),
    pro (that lesson is in a Pro module the caller has no pass for; `locked`), mock (no lesson left: the Пробный ОРТ
    not taken or taken longest ago; `locked` when it needs a pass), open_path (nothing to do yet). `free_next.kind`:
    mock (free, not taken or taken longest ago), practice (a free section practice set; `subject` = the section),
    mistakes (open mistakes in the exam's courses), lesson (a free lesson not done). The frontend builds the link from
    the ids: lesson / pro -> `course_id` + `module_id` + `item_id` (+ `link`), resume -> `attempt_id`, mock / practice
    -> `assessment_id` in `course_id`, mistakes -> the exam's Повторение."""
    kind: Literal["resume", "lesson", "pro", "mock", "open_path", "practice", "mistakes"]
    course_id: Optional[uuid.UUID] = None
    module_id: Optional[uuid.UUID] = None
    item_id: Optional[uuid.UUID] = None
    link: Optional[ItemLinkOut] = None
    is_video: bool = False
    attempt_id: Optional[uuid.UUID] = None
    assessment_id: Optional[uuid.UUID] = None
    title: Optional[dict] = None
    subject: Optional[str] = None  # lesson / pro: the module subject (math, analogies, ...); practice: the section
    minutes: Optional[int] = None  # lesson: its length; mock: the sum of the section limits
    locked: bool = False
    last_at: Optional[datetime] = None  # mock taken before: the newest attempt
    # D5 polish: `next` from a plan module (flag on, a built plan); absent from the JSON otherwise
    plan: Optional[SpaceStepPlanOut] = Field(default=None, exclude_if=_absent)


class MockLastOut(BaseModel):
    value: Optional[Decimal] = None  # the released scaled score (60..245)
    at: Optional[datetime] = None


class MockCardOut(BaseModel):
    """«Пробный ОРТ»: the exam's `ort_main` test that applies (open attempt, else the first not taken, free first,
    else the one taken longest ago). `status = none`: no mock published (`available` false, no ids)."""
    status: Literal["none", "not_started", "in_progress", "done"]
    assessment_id: Optional[uuid.UUID] = None
    title: Optional[dict] = None
    minutes: Optional[int] = None
    items: Optional[int] = None
    attempt_id: Optional[uuid.UUID] = None  # in_progress
    last: Optional[MockLastOut] = None  # done: the newest released result of this test
    locked: bool = False
    available: bool = False  # can be started (or retaken) now: window open and attempts left


class AccuracyOut(BaseModel):
    """Checks and tests of the last 90 days (B.5): `correct` = correct + 0.5 × partial over `graded` answers; `value`
    = correct / graded (0..1), null without a graded answer; `rated` = at least `SECTION_MIN_GRADED` answers."""
    graded: int = 0
    correct: float = 0.0
    value: Optional[float] = None
    rated: bool = False


class LessonsDoneOut(BaseModel):
    done: int = 0
    total: int = 0


class PartOut(BaseModel):
    key: str
    accuracy: AccuracyOut
    lessons: LessonsDoneOut


class ForecastOut(BaseModel):
    """B.4 / Q4: an estimate from the platform's mock tests, never a prediction of the official ORT."""
    low: int
    high: int
    based_on: int
    newest_at: datetime


class SpacePlanOut(BaseModel):
    """D4 (DIAGNOSTIC_ONBOARDING_DESIGN C.6): the study plan on «Сегодня». `state` = the diagnostic state (none,
    skipped, partial, done; computed as `GET /plan` does). `nudge`: blocks of the current form remain and the
    diagnostic is not done; a skipped diagnostic keeps the nudge (owner Q2: skippable, with a nudge on «Сегодня»).
    `next_part`: the first part (profile order) whose block is not final; `remaining_blocks` / `remaining_minutes`:
    the blocks not final and their minutes (measured median when known, else the profile's estimate). D5 polish: a
    student with no `study_plans` row yet on an exam with published diagnostic blocks gets the same summary (state
    `none` with the nudge until a block is taken), so «Сегодня» needs no `GET /plan` to send them to the onboarding."""
    state: Literal["none", "skipped", "partial", "done"]
    nudge: bool = False
    next_part: Optional[str] = None
    remaining_blocks: int = 0
    remaining_minutes: Optional[int] = None


class ExamSpaceOut(BaseModel):
    exam_course_id: uuid.UUID
    next: SpaceStepOut
    free_next: Optional[SpaceStepOut] = None  # set when `next` is locked or open_path; null only when none exists
    mock: MockCardOut
    parts: list[PartOut]  # ORT order, always five
    forecast: Optional[ForecastOut] = None
    forecast_stale: bool = False  # a usable mock exists, but none in the last 60 days
    # D4: only with the diagnostic flag on for the caller and a built plan (or no plan row yet and diagnostic blocks
    # to take: D5 polish); absent from the JSON otherwise
    plan: Optional[SpacePlanOut] = Field(default=None, exclude_if=_absent)


EXAM_SPACE_KEYS = frozenset(ExamSpaceOut.model_fields) - {"plan"}  # the keys without a plan (D4: `plan` is absent)


# --- Exam space E2 begin --- (EXAM_SPACE_DESIGN B.3: «Путь»)
class PathModulePlanOut(BaseModel):
    """D4: the module's mark in the caller's study plan and the reason behind it (`plans.build`: weak / strong /
    unknown topic ids, `paid`, `first_item_id` of a start_here module)."""
    mark: Literal["start_here", "normal", "review_first", "known", "optional"]
    reason: dict = {}


class PathModuleOut(ModuleStudentOut):
    """A module of «Путь»: the student outline's module plus D4's `plan` (absent without a plan)."""
    plan: Optional[PathModulePlanOut] = Field(default=None, exclude_if=_absent)


class PathCourseOut(ModulesStudentOut):
    """One lesson course of the exam in path order: step 1's student plan (`modules`, `stages`, `up_next`,
    `progress`, exactly what `GET /courses/{lc}/modules` answers for the caller's own enrolment) plus the block header.
    `pro`: a Pro module is locked for the caller here (the tab draws the Pro callout once). `listing`: Student view
    (Q7): the test student has no implicit rows, so the course is listed by title only (no plan, no progress)."""
    id: uuid.UUID
    title: dict
    default_language: str
    pro: bool = False
    listing: bool = False
    modules: list[PathModuleOut] = []  # D4: inside a stage in plan order when the caller has a plan
    # redesign S4 (docs/designs/student-khan-layout.md §2.3, §7 Q5): the lesson «Далее» highlights on Уроки, by
    # Сегодня's rule (`path.lessons_next`), never a locked row; an attached part names its lesson. Null: none left
    next: Optional[ItemRefOut] = None


class PathOut(BaseModel):
    courses: list[PathCourseOut] = []


PATH_KEYS = frozenset(PathOut.model_fields)
PATH_COURSE_KEYS = frozenset(PathCourseOut.model_fields)
# --- Exam space E2 end ---


# --- Exam space E3 begin --- (EXAM_SPACE_DESIGN B.5 with the owner's answers Q4, Q5, Q9: «Прогресс»)
class MockSectionOut(BaseModel):
    """The part's value in one usable full mock (the scheme's per-section scaled value; null when the scheme has
    none)."""
    attempt_id: uuid.UUID
    at: Optional[datetime] = None
    value: Optional[Decimal] = None


class PartTopicOut(BaseModel):
    """A topic of the part (B.5 weak topics; `progress.service.TopicStat` over the 90-day window): `rated` from
    `TOPIC_MIN_GRADED` graded answers. G2: `topic_id` set for questions linked to a profile topic (`topic` is then its
    title in the reader's language); else `topic` is the questions' free text."""
    topic: str
    topic_id: Optional[uuid.UUID] = None
    correct: float = 0.0
    graded: int = 0
    accuracy: Optional[float] = None
    rated: bool = False


class ProgressPartOut(PartOut):
    """One part of «Прогресс»: `accuracy` and `lessons` as on «Сегодня» (Q5: no blended mastery), the part's value in
    the last usable mocks (oldest first, at most `MOCK_SECTIONS_MAX`), its topics (rated first, weakest first; at
    most `PART_TOPICS_MAX`), its open mistakes (questions of the part's section: the list «Повторить ошибки» opens)
    and the practice set «Тренировать» opens (null without one)."""
    mocks: list[MockSectionOut] = []
    topics: list[PartTopicOut] = []
    practice_assessment_id: Optional[uuid.UUID] = None
    open_mistakes: int = 0


class ForecastRulesOut(BaseModel):
    """The forecast's parameters (`exam_prep.forecast`), so the help text names them without copies (Q4)."""
    window_days: int
    max_mocks: int
    single_half_width: int
    min_half_width: int


class ExamProgressOut(BaseModel):
    """`GET /courses/{exam}/progress`. `history`: the released mock results (oldest first, at most HISTORY_MAX), the
    score scale and the target in `goal`; `open_mistakes`: over all the exam's courses."""
    exam_course_id: uuid.UUID
    parts: list[ProgressPartOut]
    forecast: Optional[ForecastOut] = None
    forecast_stale: bool = False
    forecast_rules: ForecastRulesOut
    history: list[ScorePoint] = []
    goal: GoalOut
    open_mistakes: int = 0


EXAM_PROGRESS_KEYS = frozenset(ExamProgressOut.model_fields)
PROGRESS_PART_KEYS = frozenset(ProgressPartOut.model_fields)
# --- Exam space E3 end ---
