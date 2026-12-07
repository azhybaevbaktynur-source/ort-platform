"""«Путь»: `GET /courses/{exam}/path` (docs/phases/EXAM_SPACE_DESIGN.md B.3, slice E2; owner answer Q7).

The exam's lesson courses the caller is an active student of (the implicit `source = 'exam'` row or a hand join), in
path order (`lesson_courses()`'s: `published_at`, then id; at most `LESSON_COURSES_MAX`), each with step 1's student
plan read exactly as `GET /courses/{lc}/modules` reads it for that enrolment (`modules.service.student_outline`:
evaluate, persist changed caches, the Pro gate). Only the caller's own rows: every statement is scoped by the caller's
id and the exam's linked courses, never by request input.

Statements: the membership fallback (one SELECT in the normal case), one for the courses with the caller's enrolment
ids, then per course the evaluator's bounded load (no statement per module or item). Student view (Q7): the test
student gets no implicit rows, so the linked courses are listed by title only (`listing`); their lessons open in the
lesson course's own Student view."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.lms.courses.lesson_courses import LESSON_COURSES_MAX, linked_where
from app.lms.courses.models import Course
from app.lms.enrollments import exam_membership
from app.lms.enrollments.models import Enrollment
from app.lms.exam_prep import space_schemas as sch
from app.lms.modules import evaluator as ev_mod
from app.lms.modules.service import student_outline, tier_gated
from app.models.user import User


def _courses(db: Session, exam: Course, uid: str) -> list:
    """(course, enrolment id) of the caller's active student rows in the exam's live, published lesson courses."""
    return [tuple(r) for r in db.execute(
        select(Course, Enrollment.id)
        .join(Enrollment, and_(Enrollment.course_id == Course.id, Enrollment.user_id == uid,
                               Enrollment.role == "student", Enrollment.state == "active"))
        .where(*linked_where(Course, exam.id))
        .order_by(Course.published_at.asc(), Course.id).limit(LESSON_COURSES_MAX)
    ).all()]


def _listing(db: Session, exam: Course) -> sch.PathOut:
    """Student view: the linked courses by title, in path order."""
    rows = db.execute(
        select(Course.id, Course.title, Course.default_language)
        .where(*linked_where(Course, exam.id))
        .order_by(Course.published_at.asc(), Course.id).limit(LESSON_COURSES_MAX)
    ).all()
    return sch.PathOut(courses=[sch.PathCourseOut(id=cid, title=dict(title or {}), default_language=lang,
                                                  listing=True) for cid, title, lang in rows])


def path(db: Session, exam: Course, user: User, *, now: datetime) -> sch.PathOut:
    if getattr(user, "is_test_student", False):
        return _listing(db, exam)
    exam_membership.heal(db, user, exam)  # the space read's logged fallback; writes nothing in the normal case
    out: list[sch.PathCourseOut] = []
    for course, enrollment_id in _courses(db, exam, user.id):
        st, mem, ev = ev_mod.evaluate(db, course, enrollment_id, now)
        gated = tier_gated(db, course, user.id, st)
        plan = student_outline(st, ev, db=db, enrollment_id=enrollment_id, mem=mem, gated=gated)
        out.append(sch.PathCourseOut(
            modules=plan.modules, up_next=plan.up_next, progress=plan.progress, stages=plan.stages,
            id=course.id, title=dict(course.title or {}), default_language=course.default_language,
            pro=any(m.access_locked for m in plan.modules)))
    db.commit()  # the evaluator's changed caches, as `GET /courses/{lc}/modules` does
    return sch.PathOut(courses=out)
