"""`GET /courses/{exam}/space` (docs/phases/EXAM_SPACE_DESIGN.md B.2 with the owner's answers of 2026-12-07).
Allow-list: the caller's own data only; no answer keys, no other student, no unreleased score."""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel

from app.lms.modules.schemas import ItemLinkOut, ModulesStudentOut

PART_KEYS = ("math_1", "math_2", "analogies", "reading", "grammar")  # ORT order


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


class ExamSpaceOut(BaseModel):
    exam_course_id: uuid.UUID
    next: SpaceStepOut
    free_next: Optional[SpaceStepOut] = None  # set when `next` is locked or open_path; null only when none exists
    mock: MockCardOut
    parts: list[PartOut]  # ORT order, always five
    forecast: Optional[ForecastOut] = None
    forecast_stale: bool = False  # a usable mock exists, but none in the last 60 days


EXAM_SPACE_KEYS = frozenset(ExamSpaceOut.model_fields)


# --- Exam space E2 begin --- (EXAM_SPACE_DESIGN B.3: «Путь»)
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


class PathOut(BaseModel):
    courses: list[PathCourseOut] = []


PATH_KEYS = frozenset(PathOut.model_fields)
PATH_COURSE_KEYS = frozenset(PathCourseOut.model_fields)
# --- Exam space E2 end ---
