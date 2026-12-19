"""Teacher Course page "To do" panel (PHASE_8C_DESIGN 3.5, 7): `GET _C/todo`.

Bounded reads, independent of the number of students or submissions (invariant 8):

1. to grade: one grouped query over `submissions.state = 'pending_review'` of the course's live published assignments
   (`LIMIT 10` after `ORDER BY min(computed_at)`: oldest waiting first), one `COUNT(DISTINCT assignment_id)` and
   one title read for those <= 10 assignments;
2. drafts: one query for <= 10 unpublished live assignments (quizzes included; most recently changed first) and one
   `COUNT`;
3. modules: one `COUNT` of unpublished live modules and one read of the first of them (by position);
4. `active_students` as on the course page.

`needs_grading` per assignment equals `assignments.service.counts(...).needs_grading` (same predicate)."""
from __future__ import annotations

import uuid
from typing import Optional

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.core.authz import A, AuthzContext
from app.lms.assignments import schemas as sch
from app.lms.assignments.models import Assignment
from app.lms.core.errors import Forbidden
from app.lms.courses import service as course_svc
from app.lms.courses.models import Course
from app.lms.enrollments.models import not_test_enrollment
from app.lms.grading.models import Submission

STAFF_ROLES = ("teacher", "assistant")


def _utc(dt):
    from app.lms.modules.evaluator import utc

    return utc(dt)


def require_staff_reader(ctx: AuthzContext, course: Course) -> str:
    """Teacher or assistant of the course (any status: concluded courses read too); students and org admins 403,
    outsiders 404. Returns the caller's role."""
    course_svc.require_course(ctx, A.CONTENT_READ, course)
    role = ctx.role_for(course.id)
    if role not in STAFF_ROLES:
        raise Forbidden("Action not permitted")
    return role


def todo(db: Session, ctx: AuthzContext, course: Course) -> sch.TodoOut:
    from app.lms.modules.models import CourseModule

    role = require_staff_reader(ctx, course)
    n = sch.TODO_GROUP_MAX

    pending = and_(Submission.course_id == course.id, Submission.state == "pending_review",
                   Assignment.course_id == course.id, Assignment.deleted_at.is_(None),
                   Assignment.published.is_(True), not_test_enrollment(Submission.enrollment_id))
    joined = select(Submission.assignment_id).join(Assignment, Assignment.id == Submission.assignment_id)
    grouped = db.execute(
        select(Submission.assignment_id, func.count(), func.min(Submission.computed_at))
        .join(Assignment, Assignment.id == Submission.assignment_id).where(pending)
        .group_by(Submission.assignment_id)
        .order_by(func.min(Submission.computed_at), Submission.assignment_id).limit(n)
    ).all()
    to_grade_total = len(grouped) if len(grouped) < n else int(db.execute(
        select(func.count(func.distinct(Submission.assignment_id))).select_from(joined.where(pending).subquery())
    ).scalar_one())
    meta = {}
    if grouped:
        meta = {aid: (title, kind) for aid, title, kind in db.execute(
            select(Assignment.id, Assignment.title, Assignment.kind)
            .where(Assignment.id.in_([g[0] for g in grouped])))}
    to_grade = [sch.TodoGradeOut(assignment_id=aid, title=dict(meta.get(aid, ({}, "none"))[0] or {}),
                                 kind=meta.get(aid, ({}, "none"))[1], needs_grading=int(cnt),
                                 oldest_submitted_at=_utc(oldest)) for aid, cnt, oldest in grouped]

    draft_where = and_(Assignment.course_id == course.id, Assignment.deleted_at.is_(None),
                       Assignment.published.is_(False))
    drafts = [sch.TodoDraftOut(assignment_id=a.id, title=dict(a.title or {}), kind=a.kind,
                               assessment_id=a.assessment_id, updated_at=_utc(a.updated_at))
              for a in db.execute(select(Assignment).where(draft_where)
                                  .order_by(Assignment.updated_at.desc(), Assignment.id).limit(n)).scalars()]
    drafts_total = len(drafts) if len(drafts) < n else int(db.execute(
        select(func.count()).select_from(Assignment).where(draft_where)).scalar_one())

    mod_where = and_(CourseModule.course_id == course.id, CourseModule.deleted_at.is_(None),
                     CourseModule.published.is_(False))
    first: Optional[uuid.UUID] = db.execute(
        select(CourseModule.id).where(mod_where).order_by(CourseModule.position, CourseModule.id).limit(1)
    ).scalar()
    unpublished = int(db.execute(select(func.count()).select_from(CourseModule).where(mod_where)).scalar_one()
                      ) if first is not None else 0

    teacher = role == "teacher"
    return sch.TodoOut(
        to_grade=to_grade, to_grade_total=to_grade_total, drafts=drafts, drafts_total=drafts_total,
        unpublished_modules=unpublished, first_unpublished_module_id=first,
        active_students=course_svc.active_student_count(db, course.id),
        join_code=course.join_code if teacher else None,
        join_code_active=course.status == "published" and course.enrollment_mode == "invite_code",
    )


# --- Staff redesign R5 begin --- (staff-ui-redesign.md §6: «На проверке» across the caller's courses)
MY_TO_GRADE_MAX = 50


def my_to_grade(db: Session, ctx: AuthzContext, *, cursor: Optional[str], limit: Optional[int]) -> sch.MyToGradeOut:
    """Published live assignments with hand-ins waiting (`pending_review`), over the courses where the caller is an
    active teacher or assistant (from `enrollments`, never the token); test-student hand-ins, deleted courses and
    template sandboxes left out. One grouped page (oldest waiting first; an offset cursor over a bounded aggregate),
    one title read per page and one `COUNT` for the total."""
    from app.lms.core.errors import ValidationFailed
    from app.lms.core.pagination import clamp_limit, decode_cursor, encode_cursor
    from app.lms.enrollments.models import Enrollment

    n = clamp_limit(limit, default=25, maximum=MY_TO_GRADE_MAX)
    offset = 0
    if cursor:
        raw = decode_cursor(cursor).get("o")
        if not isinstance(raw, int) or isinstance(raw, bool) or raw < 0:
            raise ValidationFailed("Invalid cursor", code="invalid_cursor")
        offset = raw
    staff_courses = select(Enrollment.course_id).where(
        Enrollment.user_id == ctx.user.id, Enrollment.state == "active", Enrollment.role.in_(STAFF_ROLES))
    pending = and_(Submission.state == "pending_review", Submission.course_id.in_(staff_courses),
                   Assignment.course_id == Submission.course_id, Assignment.deleted_at.is_(None),
                   Assignment.published.is_(True), Course.deleted_at.is_(None),
                   Course.sandbox_for_template_id.is_(None), not_test_enrollment(Submission.enrollment_id))

    def joined(*cols):
        return (select(*cols).select_from(Submission)
                .join(Assignment, Assignment.id == Submission.assignment_id)
                .join(Course, Course.id == Submission.course_id).where(pending))

    oldest = func.min(Submission.computed_at)
    rows = db.execute(
        joined(Submission.assignment_id, Submission.course_id, func.count(), oldest)
        .group_by(Submission.assignment_id, Submission.course_id)
        .order_by(oldest, Submission.assignment_id).offset(offset).limit(n + 1)
    ).all()
    more = len(rows) > n
    rows = rows[:n]
    total = int(db.execute(joined(func.count())).scalar_one())
    if not rows:
        return sch.MyToGradeOut(items=[], next_cursor=None, total=total)
    meta = {aid: (title, kind, assessment_id) for aid, title, kind, assessment_id in db.execute(
        select(Assignment.id, Assignment.title, Assignment.kind, Assignment.assessment_id)
        .where(Assignment.id.in_([r[0] for r in rows])))}
    courses = {cid: (title, lang) for cid, title, lang in db.execute(
        select(Course.id, Course.title, Course.default_language).where(Course.id.in_({r[1] for r in rows})))}
    items = []
    for aid, cid, cnt, first in rows:
        title, kind, assessment_id = meta.get(aid, ({}, "none", None))
        ctitle, clang = courses.get(cid, ({}, "ru"))
        items.append(sch.MyToGradeItemOut(
            course_id=cid, course_title=dict(ctitle or {}), course_default_language=clang, assignment_id=aid,
            title=dict(title or {}), kind=kind, assessment_id=assessment_id, needs_grading=int(cnt),
            oldest_submitted_at=_utc(first)))
    nxt = encode_cursor({"o": offset + n}) if more else None
    return sch.MyToGradeOut(items=items, next_cursor=nxt, total=total)
# --- Staff redesign R5 end ---


__all__ = ["todo", "require_staff_reader", "my_to_grade"]
