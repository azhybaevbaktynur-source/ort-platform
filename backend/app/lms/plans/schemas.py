"""Response shapes of the plan coverage (staff) and the diagnostic go-live gate (platform admin)
(DIAGNOSTIC_ONBOARDING_DESIGN C.3, C.10, C.11). Counts and content ids only: no per-student row, no user id, no
question text."""
from __future__ import annotations

import uuid
from typing import Optional

from pydantic import BaseModel, ConfigDict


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
    diagnostic_items: dict[int, int] = {}  # {form: items of this topic in the form's published blocks}


class CoverageModuleOut(BaseModel):
    module_id: uuid.UUID
    course_id: uuid.UUID
    title: dict
    published: bool
    subject: Optional[str] = None    # the resolved subject (stored, else the title fallback)
    primary: int = 0                 # primary topic links
    secondary: int = 0


class LessonRefOut(BaseModel):
    item_id: uuid.UUID
    module_id: uuid.UUID
    course_id: uuid.UUID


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


class GateCheckOut(BaseModel):
    key: str                         # coverage | videos | mock | owner_phone
    ok: bool
    counts: dict = {}


class GateFlagOut(BaseModel):
    mode: str                        # off | allowlist | on (LMS_DIAGNOSTIC)
    allowlist: int = 0               # user ids on the allow-list


class GateCourseOut(BaseModel):
    course_id: uuid.UUID
    title: dict
    language: str
    ready: bool                      # all four checks ok
    checks: list[GateCheckOut] = []
    owner_phone_ok_on: Optional[str] = None  # ISO date of the owner's journey on a phone
    form: Optional[int] = None       # the form the funnel describes (the lowest one)
    funnel: FunnelOut = FunnelOut()
    blocks: list[DiagnosticBlockOut] = []


class DiagnosticGateOut(BaseModel):
    flag: GateFlagOut
    courses: list[GateCourseOut] = []


class DiagnosticGateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    owner_phone_ok: bool


__all__ = [
    "CoverageTopicOut", "CoverageModuleOut", "LessonRefOut", "DiagnosticBlockOut", "DiagnosticFormOut", "FunnelOut",
    "PlanCoverageOut", "GateCheckOut", "GateFlagOut", "GateCourseOut", "DiagnosticGateOut", "DiagnosticGateIn",
]
