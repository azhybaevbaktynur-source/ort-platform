"""«Путь»: `GET /courses/{exam}/path` (docs/designs/exam-space.md B.3, slice E2; owner answer Q7).

The exam course's own modules (one course per exam, docs/designs/one-course-per-exam.md) with step 1's student plan
read exactly as `GET /courses/{c}/modules` reads it for the caller's enrolment (`modules.service.student_outline`:
evaluate, persist changed caches, the Pro gate); the test student's (Student view) too. Only the caller's own rows:
every statement is scoped by the caller's id and the exam, never by request input. Left out while the exam holds no
published module.

Statements: one for the course with the caller's enrolment id, then the evaluator's bounded load (no statement per
module or item).

D4 (DIAGNOSTIC_ONBOARDING_DESIGN C.6): with the diagnostic flag on for the caller and a built study plan, each module
gains `plan {mark, reason}` and the modules of a stage follow the plan's order (`_apply_plan`; modules the stored plan
does not know keep their course order after the planned ones). One more statement (the caller's plan rows); without a
plan the output is unchanged (`plan` absent)."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.lms.courses.models import Course
from app.lms.enrollments.models import Enrollment
from app.lms.exam_prep import space_schemas as sch
from app.lms.modules import evaluator as ev_mod
from app.lms.modules.models import CourseModule
from app.lms.modules.service import student_outline, tier_gated
from app.lms.plans import gate as plan_gate
from app.lms.plans import ids as plan_ids
from app.lms.plans.models import StudyPlanModule
from app.models.user import User


def _courses(db: Session, exam: Course, uid: str) -> list:
    """(course, enrolment id) of the caller's active student row in the exam course, left out while the exam holds no
    published live module (no evaluation, no empty block)."""
    own = (select(CourseModule.id).where(CourseModule.course_id == exam.id, CourseModule.deleted_at.is_(None),
                                         CourseModule.published.is_(True)).exists())
    return [tuple(r) for r in db.execute(
        select(Course, Enrollment.id)
        .join(Enrollment, and_(Enrollment.course_id == Course.id, Enrollment.user_id == uid,
                               Enrollment.role == "student", Enrollment.state == "active"))
        .where(Course.id == exam.id, own)
    ).all()]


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
    out: list[sch.PathCourseOut] = []
    study = _plan_rows(db, exam, user.id) if not test_student and plan_gate.enabled(db, user.id) else {}  # D4
    for course, enrollment_id in _courses(db, exam, user.id):
        st, mem, ev = ev_mod.evaluate(db, course, enrollment_id, now)
        gated = tier_gated(db, course, user.id, st)
        plan = student_outline(st, ev, db=db, enrollment_id=enrollment_id, mem=mem, gated=gated)
        out.append(sch.PathCourseOut(
            modules=_apply_plan(plan.modules, study), up_next=plan.up_next, progress=plan.progress,
            stages=plan.stages,
            id=course.id, title=dict(course.title or {}), default_language=course.default_language,
            pro=any(m.access_locked for m in plan.modules)))
    db.commit()  # the evaluator's changed caches, as `GET /courses/{c}/modules` does
    return sch.PathOut(courses=out)


# perf 2026-12-13: the item keys the frontend's `ItemStudentOut` type marks optional (`?:`, read with `??` / truthiness,
# never compared with `=== null`) are left out of «Путь» while null; with the null keys of `link` (all optional in
# `ItemLinkOut`) that is about half of a lesson row's bytes (an ORT course has ~600 rows). Required keys (`requirement`,
# `link`, `done`, `indent`) and every module, stage and course key stay as `GET /courses/{c}/modules` sends them.
ITEM_OMIT_NULL = ("due_at", "video", "duration_s", "locked_reason", "video_file", "lesson_item_id", "lesson")


def slim_modules(modules: list[dict]) -> list[dict]:
    """Drops, in place, the null optional item keys (`ITEM_OMIT_NULL`, null `link` fields) of JSON-ready modules."""
    for module in modules:
        for item in module["items"]:
            for key in ITEM_OMIT_NULL:
                if item.get(key, 0) is None:
                    del item[key]
            link = item.get("link")
            if link:
                for key in [k for k, v in link.items() if v is None]:
                    del link[key]
    return modules


def slim(out: sch.PathOut) -> dict:
    """`out` as JSON-ready data, slimmed (`slim_modules`)."""
    data = out.model_dump(mode="json")
    for course in data["courses"]:
        slim_modules(course["modules"])
    return data
