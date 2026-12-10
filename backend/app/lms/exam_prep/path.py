"""«Путь»: `GET /courses/{exam}/path` (docs/designs/exam-space.md B.3, slice E2; owner answer Q7).

The exam's lesson courses the caller is an active student of (the implicit `source = 'exam'` row or a hand join), in
path order (`lesson_courses()`'s: `published_at`, then id; at most `LESSON_COURSES_MAX`), each with step 1's student
plan read exactly as `GET /courses/{lc}/modules` reads it for that enrolment (`modules.service.student_outline`:
evaluate, persist changed caches, the Pro gate). Only the caller's own rows: every statement is scoped by the caller's
id and the exam's linked courses, never by request input.

Statements: the membership fallback (one SELECT in the normal case), one for the courses with the caller's enrolment
ids, then per course the evaluator's bounded load (no statement per module or item). Student view (Q7): the test
student gets no implicit rows, so the linked courses are listed by title only (`listing`); their lessons open in the
lesson course's own Student view. One course per exam (docs/designs/one-course-per-exam.md): the exam course's own
modules come first as a block of their own (the caller's exam enrolment; the test student's too), left out while the
exam holds no module (before the data move).

D4 (DIAGNOSTIC_ONBOARDING_DESIGN C.6): with the diagnostic flag on for the caller and a built study plan, each module
gains `plan {mark, reason}` and the modules of a stage follow the plan's order (`_apply_plan`; modules the stored plan
does not know keep their course order after the planned ones). One more statement (the caller's plan rows); without a
plan the output is unchanged (`plan` absent)."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import and_, case, or_, select
from sqlalchemy.orm import Session

from app.lms.courses.lesson_courses import LESSON_COURSES_MAX, linked_where
from app.lms.courses.models import Course
from app.lms.enrollments import exam_membership
from app.lms.enrollments.models import Enrollment
from app.lms.exam_prep import space_schemas as sch
from app.lms.modules import evaluator as ev_mod
from app.lms.modules.models import CourseModule
from app.lms.modules.service import student_outline, tier_gated
from app.lms.plans import gate as plan_gate
from app.lms.plans import ids as plan_ids
from app.lms.plans.models import StudyPlanModule
from app.models.user import User


def _courses(db: Session, exam: Course, uid: str, *, exam_only: bool = False) -> list:
    """(course, enrolment id) of the caller's active student rows in the exam's lesson scope
    (`lesson_courses.lesson_scope_ids`): the exam course itself first (one course per exam: its own modules), then the
    live, published linked lesson courses in path order (`exam_only`: the exam alone, the Student view). The exam is
    left out while it holds no published live module (before the data move: no evaluation, no empty block)."""
    own = (select(CourseModule.id).where(CourseModule.course_id == exam.id, CourseModule.deleted_at.is_(None),
                                         CourseModule.published.is_(True)).exists())
    mine = and_(Course.id == exam.id, own)
    scope = mine if exam_only else or_(mine, and_(*linked_where(Course, exam.id)))
    return [tuple(r) for r in db.execute(
        select(Course, Enrollment.id)
        .join(Enrollment, and_(Enrollment.course_id == Course.id, Enrollment.user_id == uid,
                               Enrollment.role == "student", Enrollment.state == "active"))
        .where(scope)
        .order_by(case((Course.id == exam.id, 0), else_=1), Course.published_at.asc(), Course.id)
        .limit(LESSON_COURSES_MAX + 1)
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


def _plan_rows(db: Session, exam: Course, uid: str) -> dict:
    """module id -> (plan position, mark, reason) of the caller's stored study plan for `exam` (one statement, at most
    `MODULES_MAX` rows; a stale plan is used as is, never rebuilt here)."""
    return {mid: (pos, mark, reason or {}) for mid, pos, mark, reason in db.execute(
        select(StudyPlanModule.module_id, StudyPlanModule.position, StudyPlanModule.mark, StudyPlanModule.reason)
        .where(StudyPlanModule.user_id == uid, StudyPlanModule.course_id == exam.id)
        .order_by(StudyPlanModule.position, StudyPlanModule.module_id).limit(plan_ids.MODULES_MAX))}


def _apply_plan(modules: list, plan: dict) -> list[sch.PathModuleOut]:
    """The outline's modules as «Путь» modules: `plan` set from the caller's plan rows and, inside each stage (the
    same `stage_id`, ungrouped ones included), the slots of the stage refilled in plan order (planned modules by plan
    position, then the ones the plan does not know in their course order); stages and their place stay as they are."""
    out = [sch.PathModuleOut.model_construct(
        **dict(m), plan=sch.PathModulePlanOut(mark=plan[m.id][1], reason=plan[m.id][2]) if m.id in plan else None)
        for m in modules]
    if not plan:
        return out
    slots: dict = {}
    for k, m in enumerate(out):
        slots.setdefault(m.stage_id, []).append(k)
    ordered = list(out)
    for idx in slots.values():
        picks = sorted(idx, key=lambda k: (0, plan[out[k].id][0]) if out[k].id in plan else (1, k))
        for slot, k in zip(idx, picks):
            ordered[slot] = out[k]
    return ordered


def path(db: Session, exam: Course, user: User, *, now: datetime) -> sch.PathOut:
    test_student = bool(getattr(user, "is_test_student", False))
    if not test_student:
        exam_membership.heal(db, user, exam)  # the space read's logged fallback; writes nothing in the normal case
    out: list[sch.PathCourseOut] = []
    study = _plan_rows(db, exam, user.id) if not test_student and plan_gate.enabled(db, user.id) else {}  # D4
    for course, enrollment_id in _courses(db, exam, user.id, exam_only=test_student):
        st, mem, ev = ev_mod.evaluate(db, course, enrollment_id, now)
        gated = tier_gated(db, course, user.id, st)
        plan = student_outline(st, ev, db=db, enrollment_id=enrollment_id, mem=mem, gated=gated)
        out.append(sch.PathCourseOut(
            modules=_apply_plan(plan.modules, study), up_next=plan.up_next, progress=plan.progress,
            stages=plan.stages,
            id=course.id, title=dict(course.title or {}), default_language=course.default_language,
            pro=any(m.access_locked for m in plan.modules)))
    db.commit()  # the evaluator's changed caches, as `GET /courses/{lc}/modules` does
    if test_student:  # Student view: the linked lesson courses by title only (they open in their own Student view)
        out.extend(_listing(db, exam).courses)
    return sch.PathOut(courses=out)
