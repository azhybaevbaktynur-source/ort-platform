"""Template registry (PHASE_6_DESIGN 5.1). Templates are code: there is no course_templates table."""
from __future__ import annotations

from typing import Optional

from app.lms.core.errors import ValidationFailed
from app.lms.templates.base import CourseTemplate
from app.lms.templates.general import GENERAL
from app.lms.templates.ort import ORT
from app.lms.templates.ort_subject import ORT_SUBJECT

TEMPLATES: dict[str, CourseTemplate] = {ORT.key: ORT, ORT_SUBJECT.key: ORT_SUBJECT}

# ORT subject tests S2 (docs/designs/ort-subject-tests.md 3.7): the one place that knows which templates are ORT;
# everywhere else asks `is_ort_template` / `is_ort_course` (tests/lms/test_templates.py refuses new hard-coded
# `== "ort"` comparisons in app/)
ORT_FAMILY = "ort"

__all__ = ["GENERAL", "ORT_FAMILY", "TEMPLATES", "all", "for_course", "get", "is_ort_course", "is_ort_template",
           "ort_template_keys"]


def get(key: str) -> CourseTemplate:
    try:
        return TEMPLATES[key]
    except KeyError:
        raise ValidationFailed("Unknown course template", code="unknown_template") from None


def all() -> list[CourseTemplate]:  # noqa: A001 (design name)
    return list(TEMPLATES.values())


def for_course(course) -> Optional[CourseTemplate]:
    """The course's template, None for a general course (`template_key IS NULL`). An unknown stored key is
    treated as general: the registry is code, rows are data."""
    key = getattr(course, "template_key", None)
    return TEMPLATES.get(key) if key else None


def is_ort_template(key: Optional[str]) -> bool:
    """The template belongs to the ORT exam family (the main ORT courses and the ORT subject courses)."""
    template = TEMPLATES.get(key) if key else None
    return template is not None and template.exam_family == ORT_FAMILY


def is_ort_course(course) -> bool:
    """The course uses an ORT-family template (a locked, platform-owned exam course)."""
    return is_ort_template(getattr(course, "template_key", None))


def ort_template_keys() -> tuple[str, ...]:
    """The ORT-family template keys, in registry order (for SQL `template_key IN (...)`)."""
    return tuple(k for k in TEMPLATES if is_ort_template(k))
