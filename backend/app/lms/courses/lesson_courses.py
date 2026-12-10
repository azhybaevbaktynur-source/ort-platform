"""Helpers of the exam space's lesson reads (docs/designs/exam-space.md).

One course per exam (docs/designs/one-course-per-exam.md, slice 3): an exam course holds its own lessons, so the
linked lesson courses (`courses.exam_course_id`), their listing `GET /courses/{exam}/lesson-courses` and the implicit
exam membership were removed. What stays: the read check of the exam routes and the SQL rule of a live lesson."""
from __future__ import annotations

from app.core.authz import A, AuthzContext, can
from app.lms.core.errors import Forbidden
from app.lms.courses.models import Course


def require_member(ctx: AuthzContext, course: Course) -> None:
    """Read access to the exam course (`course.read`, so the course status counts: a student of a draft course does
    not read it; fb8 review fix 4): enrolled (students, test students) or staff; platform and organization admins
    read it as any course. Everyone else: 403 `not_enrolled`, before any exam-prep check (fix 3)."""
    if can(ctx, A.COURSE_READ, course):
        return
    raise Forbidden("Not enrolled in this course", code="not_enrolled")


def _lessons_where():
    """The live, published lessons of `Course` (correlated): the one lesson rule (`modules.service.lesson_where`)."""
    from app.lms.modules.models import CourseModule
    from app.lms.modules.service import lesson_where

    return (CourseModule.course_id == Course.id, *lesson_where())
