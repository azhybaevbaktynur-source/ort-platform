"""Which exam profile a course uses (docs/designs/course-generality.md 4.2, slice G1; replaces G0's
`modules.plan.subject_profile`). Read time only, never stored:

1. a course with a template: that template's profile for the course (`profile_of`; ORT: the ORT profile; ort_subject:
   the profile of its subject; a template without one: None);
2. a course without a template linked to an exam (`exam_course_id`, a lesson course): the exam course's profile;
3. else None (a teacher course: no parts, no lesson subjects).

At most one `db.get` (identity map). Bulk readers (the exam space) resolve once and pass the profile down."""
from __future__ import annotations

from typing import Optional

from app.lms.taxonomy.base import ExamProfile


def template_profile(course) -> Optional[ExamProfile]:
    """The profile of the course's own template (None for a general course or a template without one)."""
    from app.lms.templates import registry

    template = registry.for_course(course)
    return template.profile_of(course) if template is not None else None


def profile_for(db, course) -> Optional[ExamProfile]:
    if course is None:
        return None
    if getattr(course, "template_key", None) is not None:
        return template_profile(course)
    exam_id = getattr(course, "exam_course_id", None)
    if exam_id is None or db is None:
        return None
    from app.lms.courses.models import Course

    exam = db.get(Course, exam_id)
    return template_profile(exam) if exam is not None else None


__all__ = ["profile_for", "template_profile"]
