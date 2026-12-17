"""Template API shapes (PHASE_6_DESIGN 5.3). Pure pydantic, safe to import from courses.schemas."""
from __future__ import annotations

import uuid
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class CourseTemplateOut(BaseModel):
    """`CourseOut.template`; null for a general course."""
    key: str
    version: int
    locked: bool
    result_view: str
    passage_display: str
    section_keys: list[str]
    assessment_presets: list[str]
    importer_profiles: list[str]
    title_key: str
    student_layout: str = "standard"  # Exam prep S2: `exam_prep` opens the students' course page on the exam-prep page
    # ORT subject tests S2 (design 3.7): the template's exam family (ORT and ort_subject: "ort"); the frontend checks
    # the family instead of the template key. `subject_key`: an `ort_subject` course's subject (read-only)
    family: Optional[str] = None
    subject_key: Optional[str] = None


class TemplateBriefOut(BaseModel):
    key: str
    title_key: str
    family: Optional[str] = None  # ORT subject tests S2: the template's exam family


class PlatformCoursePatchIn(BaseModel):
    """PATCH /platform/courses/{id}: only `template_locked` for now (platform admin, audited)."""
    model_config = ConfigDict(extra="forbid")
    template_locked: bool
    reason: Optional[str] = Field(default=None, max_length=500)


class PlatformCourseTemplateOut(BaseModel):
    id: uuid.UUID
    template_key: Optional[str] = None
    template_version: Optional[int] = None
    template_locked: bool
    template: Optional[CourseTemplateOut] = None
