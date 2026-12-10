"""The hub's exam cards (docs/designs/exam-space.md B.1 «Sidebar and hub», slice E4): with the exam space on for
the caller, `/home` shows one card per exam the caller is a student of, in enrolment order (`activated_at`): progress =
the lessons done over the exam's lesson scope (`lesson_courses.lesson_scope_ids`: the exam's own modules, then
its linked lesson courses), next step = the space's «Далее», last result = the newest
released mock.

One bounded read for every exam at once (`exam_cards`); the statement count does not grow with the number of exams
(`tests/lms/test_exam_hub.py`): the exams (1), their linked courses (1), the pass (1, not for a test student), the
progress of the linked courses (1), the open attempts (1), the study plans when the diagnostic flag is on (the flag's
read in allowlist mode, the built plans 1, the plan rows 1 per exam profile), the path scan of `space._path_steps`
(module scan, item meta, first items: at most 3), the mocks (1, only when an exam has no lesson left) and the last
mock results (1; the scale of a preset is cached). Never writes (no membership fallback: the space read keeps it).

«Далее» is the space's rule (`space.space`) for the parts that decide it on the hub: an open test attempt of the exam,
then the study plan's step (D4) or the first not-done lesson of the path (Pro lessons kept, `pro` when locked), then the
exam's mock when no lesson is left, else `open_path`. Two simplifications, documented because the card links to
«Сегодня» (which reads the full rule): an open attempt of a Pro test is offered whatever the pass (`space` drops an
untimed locked one), and the mock step carries no minutes and no lock (the card names it only). The plan step carries
no reason line."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import and_, case, func, literal, select
from sqlalchemy.orm import Session

from app.lms.access.service import has_active_pass
from app.lms.assessments.models import Assessment
from app.lms.attempts.models import Attempt
from app.lms.courses.lesson_courses import LESSON_COURSES_MAX, lesson_scope_ids
from app.lms.courses.models import Course
from app.lms.enrollments.models import Enrollment
from app.lms.exam_prep import space
from app.lms.exam_prep import space_schemas as ssch
from app.lms.exam_prep.service import _released, _submission_join, _visible_test, _window_open, preset_scale
from app.lms.grading.models import AttemptGrade, Submission
from app.lms.taxonomy import template_profile
from app.models.user import User

HUB_EXAMS_MAX = 20  # exams read for the hub (a student has one or two; bounded)


def exam_template_keys() -> list[str]:
    """The template keys of exam-prep courses (templates are code)."""
    from app.lms.templates import registry

    return [k for k, t in registry.TEMPLATES.items() if t.student_layout == "exam_prep"]


def my_exams(db: Session, uid: str) -> list[tuple[Course, Optional[datetime]]]:
    """(exam course, activated_at) of the caller's active student enrolments in exam-prep courses, in enrolment order
    (`activated_at` ascending, never-activated rows last, then id): one statement."""
    from app.lms.home.service import _mine

    keys = exam_template_keys()
    if not keys:
        return []
    return [(c, at) for c, at in db.execute(
        select(Course, Enrollment.activated_at).select_from(Enrollment).join(Course, Course.id == Enrollment.course_id)
        .where(_mine(uid), Course.template_key.in_(keys))
        .order_by(Enrollment.activated_at.is_(None), Enrollment.activated_at, Course.id).limit(HUB_EXAMS_MAX)
    ).all()]


def linked_of(db: Session, uid: str, exam_ids: list) -> dict:
    """exam id -> the caller's linked lesson courses of that exam in path order (`space._linked` for several exams:
    live, published, linked, the caller an active student; at most `LESSON_COURSES_MAX` each): one statement."""
    if not exam_ids:
        return {}
    rows = db.execute(
        select(Course.exam_course_id, Course.id)
        .join(Enrollment, and_(Enrollment.course_id == Course.id, Enrollment.user_id == uid,
                               Enrollment.role == "student", Enrollment.state == "active"))
        .where(Course.exam_course_id.in_(exam_ids), Course.status == "published", Course.deleted_at.is_(None))
        .order_by(Course.exam_course_id, Course.published_at.asc(), Course.id)
        .limit(LESSON_COURSES_MAX * len(exam_ids))
    ).all()
    out: dict = {e: [] for e in exam_ids}
    for exam_id, cid in rows:
        if len(out[exam_id]) < LESSON_COURSES_MAX:
            out[exam_id].append(cid)
    return out


def _open_attempts(db: Session, uid: str, exams: dict) -> dict:
    """exam id -> the resume step: the caller's newest open attempt of a live test of the exam (not a preview, not
    practice, tests placement): one statement (row_number per exam)."""
    rank = func.row_number().over(partition_by=Attempt.course_id,
                                  order_by=(Attempt.started_at.desc(), Attempt.id.desc())).label("rn")
    ranked = (
        select(Attempt.course_id, Attempt.id, Attempt.assessment_id, Assessment.title, Assessment.preset, rank)
        .join(Assessment, Assessment.id == Attempt.assessment_id)
        .where(Attempt.user_id == uid, Attempt.course_id.in_(list(exams)), Attempt.status == "in_progress",
               Attempt.is_preview.is_(False), Attempt.is_practice.is_(False), Assessment.deleted_at.is_(None),
               Assessment.placement == "tests")
    ).subquery()
    out = {}
    for r in db.execute(select(ranked).where(ranked.c.rn == 1)).all():
        profile = exams[r.course_id][1]
        mock = profile is not None and r.preset == profile.mock_preset
        out[r.course_id] = ssch.SpaceStepOut(kind="resume", course_id=r.course_id, attempt_id=r.id,
                                             assessment_id=r.assessment_id, title=r.title,
                                             subject="mock" if mock else None)
    return out


def _plan_steps(db: Session, uid: str, exams: dict, linked: dict, *, lock_paid: bool) -> tuple[dict, set]:
    """D4 on the hub: (exam id -> the plan's step, the exams with a built plan). Only with the diagnostic flag on for
    the caller; a built plan = a `study_plans` row with module rows (`space._plan_head`'s `built`). One statement for
    the built plans, one for the plan rows per exam profile (an exam profile is code: one or two)."""
    from app.lms.plans import gate as plan_gate
    from app.lms.plans.models import StudyPlan, StudyPlanModule

    if not plan_gate.enabled(db, uid):
        return {}, set()
    built = set(db.execute(
        select(StudyPlan.course_id).where(
            StudyPlan.user_id == uid, StudyPlan.course_id.in_(list(exams)),
            select(StudyPlanModule.module_id).where(StudyPlanModule.user_id == uid,
                                                    StudyPlanModule.course_id == StudyPlan.course_id)
            .correlate(StudyPlan).exists())
    ).scalars())
    out: dict = {}
    by_profile: dict = {}
    for exam_id in built:
        profile = exams[exam_id][1]
        if profile is not None and linked.get(exam_id):
            by_profile.setdefault(id(profile), (profile, []))[1].append(exam_id)
    for profile, exam_ids in by_profile.values():
        courses = [c for e in exam_ids for c in linked[e]]
        rows = space._plan_items(db, uid, None, courses, profile, max_rows=space.PLAN_ITEM_ROWS_MAX * len(exam_ids))
        for e in exam_ids:
            mine = set(linked[e])
            step = space._plan_step([r for r in rows if r.course_id in mine], linked[e], profile, lock_paid=lock_paid)
            if step is not None:
                out[e] = step
    return out, built


def _mock_steps(db: Session, uid: str, exams: dict, now: datetime) -> dict:
    """exam id -> the mock step (`space`'s rule when no lesson is left: the mock not taken, else the one taken longest
    ago, when it can be started now): the exams' published live tests of their profile's mock preset with the caller's
    counts, one statement."""
    presets = {p.mock_preset for _c, p in exams.values() if p is not None and p.mock_preset}
    if not presets:
        return {}
    mine = and_(Attempt.assessment_id == Assessment.id, Attempt.user_id == uid, Attempt.course_id == Assessment.course_id,
                Attempt.is_preview.is_(False), Attempt.is_practice.is_(False), Attempt.status != "void")
    used = select(func.count()).where(mine).scalar_subquery()
    last = select(func.max(Attempt.submitted_at)).where(mine).scalar_subquery()
    rows = db.execute(
        select(Assessment.course_id, Assessment.id, Assessment.title, Assessment.allowed_attempts, Assessment.preset,
               used.label("used"), last.label("last"), case((_window_open(now), 1), else_=0).label("window"),
               literal(0).label("locked"), literal(None).label("open_id"))
        .where(_visible_test(Assessment.course_id), Assessment.course_id.in_(list(exams)),
               Assessment.preset.in_(presets))
        .order_by(Assessment.course_id, Assessment.position, Assessment.id)
        .limit(space.MOCK_SCAN_MAX * len(exams))
    ).all()
    out = {}
    for exam_id, (_course, profile) in exams.items():
        mine_rows = [r for r in rows if r.course_id == exam_id and profile is not None
                     and r.preset == profile.mock_preset][:space.MOCK_SCAN_MAX]
        row, status = space._pick_mock(mine_rows)
        if row is not None and status in ("not_started", "done") and space._startable(row):
            out[exam_id] = ssch.SpaceStepOut(kind="mock", course_id=exam_id, assessment_id=row.id, title=row.title,
                                             subject="mock", last_at=row.last)
    return out


def _last_mocks(db: Session, uid: str, exams: dict, now: datetime) -> dict:
    """exam id -> (value, at): the caller's newest released attempt of the exam's mock preset (`space._mock_card`'s
    release rule), one statement (row_number per exam)."""
    presets = {p.mock_preset for _c, p in exams.values() if p is not None and p.mock_preset}
    if not presets:
        return {}
    rank = func.row_number().over(partition_by=Attempt.course_id,
                                  order_by=(Attempt.submitted_at.desc(), Attempt.id.desc())).label("rn")
    ranked = (
        select(Attempt.course_id, AttemptGrade.display_value, Attempt.submitted_at, Assessment.preset, rank)
        .select_from(Attempt).join(Assessment, Assessment.id == Attempt.assessment_id)
        .join(Submission, _submission_join())
        .outerjoin(AttemptGrade, AttemptGrade.attempt_id == Attempt.id)
        .where(Attempt.user_id == uid, Attempt.course_id.in_(list(exams)), Attempt.is_preview.is_(False),
               Attempt.is_practice.is_(False), Assessment.deleted_at.is_(None), Assessment.preset.in_(presets),
               _released(now))
    ).subquery()
    return {r.course_id: (r.display_value, r.submitted_at)
            for r in db.execute(select(ranked).where(ranked.c.rn == 1)).all()}


def exam_cards(db: Session, user: User, *, now: datetime) -> list:
    """The hub's exam cards (`HomeExamOut`), in enrolment order; see the module docstring for the statements."""
    from app.lms.home import schemas as hsch
    from app.lms.home.service import _progress

    uid = user.id
    rows = my_exams(db, uid)
    if not rows:
        return []
    exams = {c.id: (c, template_profile(c)) for c, _at in rows}
    linked = linked_of(db, uid, list(exams))
    # one course per exam: the lessons of an exam are its own modules plus its still-linked lesson courses
    scope = {e: lesson_scope_ids(e, linked.get(e, [])) for e in exams}
    test_student = bool(getattr(user, "is_test_student", False))
    lock_paid = not test_student and not has_active_pass(db, uid, now=now)
    every = [cid for lst in scope.values() for cid in lst]
    progress = _progress(db, uid, every) if every else {}
    steps = _open_attempts(db, uid, exams)
    plan_steps, built = _plan_steps(db, uid, exams, scope, lock_paid=lock_paid)
    for exam_id, step in plan_steps.items():
        steps.setdefault(exam_id, step)
    groups = {e: scope[e] for e in exams if e not in steps and e not in built and scope.get(e)}
    profiles = {e: exams[e][1] for e in groups}
    if groups and all(p is not None for p in profiles.values()):
        for exam_id, step in space._path_steps(db, uid, groups, profiles, lock_paid=lock_paid).items():
            steps.setdefault(exam_id, step)
    rest = {e: exams[e] for e in exams if e not in steps}
    if rest:
        for exam_id, step in _mock_steps(db, uid, rest, now).items():
            steps.setdefault(exam_id, step)
    last = _last_mocks(db, uid, exams, now)
    out = []
    for exam_id, (course, profile) in exams.items():
        done = total = 0
        for cid in scope.get(exam_id, []):
            d, t = progress.get(cid, (0, 0))
            done, total = done + d, total + t
        last_mock = None
        if exam_id in last:
            value, at = last[exam_id]
            hi = preset_scale(db, profile.scale_preset)[1] if profile is not None else None
            last_mock = hsch.HomeExamMockOut(value=value, max_value=hi, at=at)
        out.append(hsch.HomeExamOut(
            exam_course_id=exam_id, lesson_course_ids=list(linked.get(exam_id, [])),
            progress=hsch.HomeProgressOut(done=done, total=total) if total else None,
            next=steps.get(exam_id) or ssch.SpaceStepOut(kind="open_path"), last_mock=last_mock))
    return out


__all__ = ["exam_cards", "exam_template_keys", "linked_of", "my_exams"]
