"""Response shapes of the plan coverage (staff) and the diagnostic go-live gate (platform admin)
(DIAGNOSTIC_ONBOARDING_DESIGN C.3, C.10, C.11). Counts and content ids only: no per-student row, no user id, no
question text."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.lms.modules.content_links import ContentLinksOut, CourseContentLinksOut
from app.lms.plans import ids


class CoverageTopicOut(BaseModel):
    topic_id: uuid.UUID
    key: str
    part_key: str
    title: dict
    weight: float                    # expected items per exam in this course's language (missing -> 1)
    diag_items: int                  # diagnostic items planned for this topic
    primary_modules: int = 0         # live, published modules (exam + its lesson courses) that teach it
    secondary_modules: int = 0
    primary_lessons: int = 0         # live, published page items that teach it
    secondary_lessons: int = 0
    primary_modules_draft: int = 0   # live but unpublished (the module, or for lessons the item or its module); the gate ignores
    secondary_modules_draft: int = 0
    primary_lessons_draft: int = 0
    secondary_lessons_draft: int = 0
    diagnostic_items: dict[int, int] = {}  # {form: items of this topic in the form's published blocks}


class CoverageModuleOut(BaseModel):
    module_id: uuid.UUID
    course_id: uuid.UUID
    title: dict
    published: bool
    subject: Optional[str] = None    # the stored subject (null when none)
    primary: int = 0                 # primary topic links
    secondary: int = 0


class LessonRefOut(BaseModel):
    item_id: uuid.UUID
    module_id: uuid.UUID
    course_id: uuid.UUID


class LeakedAssessmentOut(BaseModel):
    """C.8: a published, visible non-diagnostic assessment that shows diagnostic items with their keys (ids and
    titles only, never question text)."""
    assessment_id: uuid.UUID
    title: dict
    count: int                       # its question items whose text equals a diagnostic item's


class DiagnosticBlockOut(BaseModel):
    assessment_id: uuid.UUID
    form: int
    part: str
    published: bool
    items: int = 0                   # question items of the block
    started: int = 0                 # attempts (students; previews and test students excluded)
    finished: int = 0                # submitted / graded
    abandoned: int = 0               # still open after 7 days
    median_minutes: Optional[int] = None  # measured (assessment_version_stats.median_seconds), when computed
    attempts_counted: int = 0


class DiagnosticFormOut(BaseModel):
    form: int
    complete: bool                   # every profile part has a published block
    parts_missing: list[str] = []
    blocks: list[DiagnosticBlockOut] = []
    items: int = 0
    items_without_topic: int = 0     # questions of the published blocks without topic_id
    topics_under_covered: int = 0    # live topics with fewer items than diag_items


class FunnelOut(BaseModel):
    offered: int = 0                 # study plans with diagnostic_offered_at
    skipped: int = 0                 # ... with diagnostic_skipped_at


class PlanCoverageOut(BaseModel):
    course_id: uuid.UUID
    language: str
    profile: str
    has_diagnostic: bool             # the profile defines a diagnostic
    lesson_course_ids: list[uuid.UUID] = []
    topics: list[CoverageTopicOut] = []
    topics_without_primary_module: int = 0
    modules_without_primary_topic: list[CoverageModuleOut] = []  # live, not the neutral subject (drafts included)
    neutral_modules_with_primary: list[CoverageModuleOut] = []   # strategy / intro modules marked primary (content rule)
    modules_without_primary_published: int = 0       # ... of those lists, the published modules (the gate counts these)
    neutral_modules_with_primary_published: int = 0
    forms: list[DiagnosticFormOut] = []
    lessons_total: int = 0           # live, published page items of the lesson courses
    lessons_without_video: int = 0
    lessons_without_video_items: list[LessonRefOut] = []  # the first 200
    mocks_published: int = 0         # published full mocks (profile.mock_preset)
    funnel: FunnelOut = FunnelOut()
    leaked_items: int = 0            # C.8: published diagnostic items whose text a visible other assessment shows
    leaked_assessments: list[LeakedAssessmentOut] = []  # those assessments, the first 20 (most items first)
    # audit 2026-12 §1: lesson checks not attached, module reviews in the lesson placement, videos not attached
    # (`modules.content_links`), summed over the lesson courses and per lesson course
    content_links: ContentLinksOut = ContentLinksOut()
    content_links_courses: list[CourseContentLinksOut] = []


class GateCheckOut(BaseModel):
    key: str                         # coverage | no_leak | videos | mock | owner_phone
    ok: bool
    counts: dict = {}


class GateFlagOut(BaseModel):
    mode: str                        # off | allowlist | on (LMS_DIAGNOSTIC)
    allowlist: int = 0               # user ids on the allow-list


class GateCourseOut(BaseModel):
    course_id: uuid.UUID
    title: dict
    language: str
    ready: bool                      # all five checks ok
    checks: list[GateCheckOut] = []
    owner_phone_ok_on: Optional[str] = None  # ISO date of the owner's journey on a phone
    form: Optional[int] = None       # the form the funnel describes (the lowest one)
    funnel: FunnelOut = FunnelOut()
    blocks: list[DiagnosticBlockOut] = []
    leaked_assessments: list[LeakedAssessmentOut] = []  # the no_leak check's offenders (plan-coverage's list)
    content_links: ContentLinksOut = ContentLinksOut()  # a warning row, not a gate check (plan-coverage's totals)


class DiagnosticGateOut(BaseModel):
    flag: GateFlagOut
    courses: list[GateCourseOut] = []


class DiagnosticGateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    owner_phone_ok: bool


# ------------------------------------------------------------------ the student's plan (D3, C.6)

class PlanBlockOut(BaseModel):
    part: str
    assessment_id: uuid.UUID
    attempt_id: Optional[uuid.UUID] = None   # the student's attempt of this block (latest)
    items: int = 0
    minutes: Optional[int] = None
    minutes_source: Literal["estimate", "measured"] = "estimate"
    status: Literal["not_started", "in_progress", "done"] = "not_started"
    answered: int = 0
    correct: Optional[float] = None          # done blocks only (correct + 0.5 x partial)


class PlanDiagnosticOut(BaseModel):
    state: str = "none"                      # none | skipped | partial | done
    form: Optional[int] = None
    blocks: list[PlanBlockOut] = []
    next_part: Optional[str] = None
    remaining_minutes: int = 0
    retake_allowed: bool = False


class PartDiagOut(BaseModel):
    correct: float = 0.0
    answered: int = 0
    planned: int = 0


class PlanPartOut(BaseModel):
    key: str
    diag: Optional[PartDiagOut] = None       # None: no block of this part in the form («не измерено»)
    band: str = "unknown"
    lean: Optional[str] = None


class PlanTopicOut(BaseModel):
    topic_id: uuid.UUID
    part: str
    title: str
    band: str = "unknown"
    lean: Optional[str] = None               # mixed: yes («скорее знаешь») | no («скорее нет»)
    n_answers: int = 0
    dots: int = 0                            # evidence answers, capped at 4


class PlanModuleOut(BaseModel):
    module_id: uuid.UUID
    course_id: uuid.UUID
    mark: str
    position: int                            # plan order (global; monotone inside each stage)
    reason: dict = {}                        # {weak, strong, unknown: [topic ids], first_item_id?, paid?}
    overridden: bool = False


class PlanOut(BaseModel):
    course_id: uuid.UUID
    diagnostic: PlanDiagnosticOut = PlanDiagnosticOut()
    exam_date: Optional[date] = None
    weekly_minutes: Optional[int] = None
    weekly_minutes_assumed: bool = False     # the time line uses the default (240) because none was set
    weeks_left: Optional[int] = None
    focus_mocks: bool = False                # fewer than 2 weeks left: mocks and mistakes first
    fits: Optional[bool] = None
    needed_minutes: Optional[int] = None
    available_minutes: Optional[int] = None
    built_at: Optional[datetime] = None
    parts: list[PlanPartOut] = []
    topics: list[PlanTopicOut] = []
    modules: list[PlanModuleOut] = []
    pro_locked_in_plan: int = 0              # Pro modules of the plan the student cannot open


class PlanOverrideIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    module_id: uuid.UUID
    mark: Literal["normal", "known"]


class PlanIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    exam_date: Optional[date] = None
    weekly_minutes: Optional[int] = Field(default=None, ge=ids.WEEKLY_MINUTES_MIN, le=ids.WEEKLY_MINUTES_MAX)
    overrides: Optional[list[PlanOverrideIn]] = Field(default=None, max_length=ids.MODULES_MAX)


__all__ = [
    "CoverageTopicOut", "CoverageModuleOut", "LessonRefOut", "DiagnosticBlockOut", "DiagnosticFormOut", "FunnelOut",
    "PlanCoverageOut", "GateCheckOut", "GateFlagOut", "GateCourseOut", "DiagnosticGateOut", "DiagnosticGateIn",
    "PlanBlockOut", "PlanDiagnosticOut", "PartDiagOut", "PlanPartOut", "PlanTopicOut", "PlanModuleOut", "PlanOut",
    "PlanOverrideIn", "PlanIn",
]
