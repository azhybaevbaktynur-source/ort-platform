"""Implicit exam membership (docs/phases/EXAM_SPACE_DESIGN.md B.1; owner answer Q1 of 2026-12-07).

An active student of an exam-prep course gets a real `enrollments` row (`role = student`, `state = active`,
`source = 'exam'`, `content_language` copied from the exam enrolment) in every ELIGIBLE lesson course of that exam.
ELIGIBLE is exactly the rule of the student's lesson course list (`courses.lesson_courses.eligible_course_ids`: linked
to the exam, published, not deleted and open-joinable, `enrollments.service.open_joinable_sql`). A private lesson
course (e.g. «Подготовка к ОРТ (рус.)» until the owner opens it) never gets implicit rows.

Rows are created by WRITE paths, so reads stay read-only:
(a) user side, `ensure_exam_enrolments(db, user, exam)`, in the caller's transaction before its commit, from every path
    that makes an exam-course student enrolment active: `enrollments.service._join` (catalog / open join, join code),
    `_enroll_student` (student invitation accept, platform admin add; a roster import of students only creates
    invitations, so it lands here), `enrollment_forms.applications._enroll_locked` (form auto-approve and staff
    approve), `enrollments.service.change_role` (a staff enrolment turned student). Reactivation goes through the
    same functions (their "rejoined" branch).
(b) course side, `ensure_course_exam_enrolments(db, lesson_course)`, when a lesson course may have become visible in
    its exam: `courses.service.update_course` (exam link, visibility, enrollment mode), `courses.service.set_status`
    (publish, reopen) and `courses.listing.relist`. One INSERT … SELECT … ON CONFLICT DO NOTHING for all active
    students of the exam, no per-student loop.
(c) migration `0040_exam_space` fills existing students once.
(d) `GET /courses/{exam}/space` keeps a logged fallback only (`heal`): when an eligible row is missing it logs the
    warning `exam_membership_missing` (course ids and a hash of the user id, no personal data) and creates it with
    (a). This is the one GET that may write; the normal case writes nothing.

Leaving the exam (`leave`, the roster's `remove`, the platform admin's remove) calls `remove_exam_enrolments`: the
student's `source = 'exam'` rows in the exam's lesson courses become `removed` in the same transaction; hand-joined
rows stay. Unlinking or unpublishing a lesson course leaves rows alone (harmless; progress is kept). Joining the exam
again reactivates removed `source = 'exam'` rows of eligible courses.

Test students (Student view) never get rows: the partial unique index "one active test student per course" would
collide with the lesson course's own test student. Implicit rows write no `enrollment_events` rows: `source = 'exam'`
marks them. Concurrency: `uq_enrollments_course_id_user_id` + ON CONFLICT DO NOTHING (PostgreSQL and SQLite)."""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, String, and_, exists, false, func, literal, select, update
from sqlalchemy.orm import Session, aliased

from app.lms.core.models import utcnow
from app.lms.courses.models import Course
from app.lms.enrollments.models import Enrollment
from app.models.user import User

log = logging.getLogger(__name__)

SOURCE = "exam"
_E = Enrollment.__table__
_COLUMNS = ("id", "created_at", "updated_at", "course_id", "user_id", "role", "state", "source", "content_language",
            "activated_at", "is_test_student")


def _is_exam(course: Optional[Course]) -> bool:
    from app.lms.exam_prep.layout import is_exam_prep

    return course is not None and course.deleted_at is None and is_exam_prep(course)


def _new_id(db: Session):
    """A new primary key in SQL: `gen_random_uuid()` (PostgreSQL 13+); 32 random hex digits on SQLite (the `Uuid`
    type stores CHAR(32) hex there)."""
    if db.get_bind().dialect.name == "postgresql":
        return func.gen_random_uuid()
    return func.lower(func.hex(func.randomblob(16)))


def _insert(db: Session, rows_select) -> int:
    """INSERT INTO enrollments (…) <select> ON CONFLICT DO NOTHING; the number of rows inserted."""
    if db.get_bind().dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    stmt = insert(_E).from_select(list(_COLUMNS), rows_select).on_conflict_do_nothing()
    return int(db.execute(stmt).rowcount or 0)


def _row(db: Session, now: datetime, course_id_col, user_id_col, language_col):
    ts = literal(now, DateTime(timezone=True))
    return (_new_id(db), ts, ts, course_id_col, user_id_col, literal("student", String), literal("active", String),
            literal(SOURCE, String), language_col, ts, false())


def _eligible(exam_id):
    from app.lms.courses.lesson_courses import eligible_course_ids

    return eligible_course_ids(exam_id)


def ensure_exam_enrolments(db: Session, user: User, exam: Course, *, now: Optional[datetime] = None) -> int:
    """(a) The caller's rows in every eligible lesson course of `exam`; no commit. Needs the caller's active, non-test
    student enrolment in `exam` (flushed; the statements read it). Returns the rows inserted or reactivated."""
    if getattr(user, "is_test_student", False) or not _is_exam(exam):
        return 0
    now = now or utcnow()
    db.flush()
    mine = aliased(Enrollment)
    exam_row = and_(mine.course_id == exam.id, mine.user_id == user.id, mine.role == "student",
                    mine.state == "active", mine.is_test_student.is_(False))
    eligible = _eligible(exam.id)
    rows = (select(*_row(db, now, Course.id, literal(user.id, String), mine.content_language))
            .select_from(Course).join(mine, exam_row)
            .where(Course.id.in_(eligible),
                   ~exists().where(Enrollment.course_id == Course.id, Enrollment.user_id == user.id)))
    n = _insert(db, rows)
    # joining the exam again: the rows its departure removed come back (hand-joined rows are never touched)
    revived = db.execute(
        update(Enrollment)
        .where(Enrollment.user_id == user.id, Enrollment.source == SOURCE, Enrollment.state == "removed",
               Enrollment.role == "student", Enrollment.is_test_student.is_(False),
               Enrollment.course_id.in_(eligible), exists().where(exam_row))
        .values(state="active", activated_at=now, removed_at=None, removed_by_id=None, updated_at=now)
        .execution_options(synchronize_session=False)
    ).rowcount
    return n + int(revived or 0)


def ensure_course_exam_enrolments(db: Session, lesson_course: Course, *, now: Optional[datetime] = None) -> int:
    """(b) Rows for ALL active (non-test) students of the lesson course's exam when the course is eligible; one
    INSERT … SELECT … ON CONFLICT DO NOTHING; no commit. A course without an exam link does nothing."""
    exam_id = getattr(lesson_course, "exam_course_id", None)
    if exam_id is None or lesson_course.deleted_at is not None:
        return 0
    now = now or utcnow()
    db.flush()
    rows = (select(*_row(db, now, literal(lesson_course.id, Course.id.type), Enrollment.user_id,
                         Enrollment.content_language))
            .select_from(Enrollment).join(User, User.id == Enrollment.user_id)
            .where(Enrollment.course_id == exam_id, Enrollment.role == "student", Enrollment.state == "active",
                   Enrollment.is_test_student.is_(False), User.is_test_student.is_(False),
                   exists().where(Course.id == lesson_course.id, Course.id.in_(_eligible(exam_id))))
            # E1 review: the exam rows FOR SHARE (PostgreSQL), so a concurrent leave (its UPDATE of the exam row)
            # either commits first (the row is re-checked and dropped) or waits and then removes the new row
            .with_for_update(read=True, of=Enrollment))
    return _insert(db, rows)


def remove_exam_enrolments(db: Session, exam: Course, user_id: str, actor_id: Optional[str], *,
                           now: Optional[datetime] = None) -> int:
    """The student left (or was removed from) `exam`: their `source = 'exam'` rows in its lesson courses become
    `removed`; no commit. Hand-joined rows stay."""
    if not _is_exam(exam):
        return 0
    now = now or utcnow()
    return int(db.execute(
        update(Enrollment)
        .where(Enrollment.user_id == user_id, Enrollment.source == SOURCE, Enrollment.state == "active",
               Enrollment.role == "student",
               Enrollment.course_id.in_(select(Course.id).where(Course.exam_course_id == exam.id)))
        .values(state="removed", removed_at=now, removed_by_id=actor_id, updated_at=now)
        .execution_options(synchronize_session=False)
    ).rowcount or 0)


def on_enrollment_removed(db: Session, enr: Enrollment, course: Course, actor_id: Optional[str]) -> None:
    """The hook of every removal path of a student enrolment: an exam student loses the implicit rows."""
    if enr.role == "student" and not enr.is_test_student:
        remove_exam_enrolments(db, course, enr.user_id, actor_id)


def on_student_active(db: Session, enr: Enrollment, course: Course) -> None:
    """The hook of every write path that leaves `enr` an active student enrolment of `course`."""
    if enr.role != "student" or enr.state != "active" or enr.is_test_student or not _is_exam(course):
        return
    user = db.get(User, enr.user_id)
    if user is not None:
        ensure_exam_enrolments(db, user, course)


def adopt(db: Session, enr: Enrollment, source: str, actor_id: Optional[str]) -> bool:
    """A join by hand (open join, code, invitation, admin add, form) of a course where the student holds an active
    implicit row: the row becomes a normal enrolment of that `source` (visible with the flag off, never removed by
    leaving the exam). No commit. False when `enr` is not an active implicit student row."""
    from app.lms.courses.service import add_event

    if enr.source != SOURCE or enr.state != "active" or enr.role != "student":
        return False
    enr.source = source
    add_event(db, enr, "joined", actor_id, from_role="student", to_role="student", from_state="active",
              to_state="active", details={"from_source": SOURCE})
    return True


def missing_course_ids(db: Session, user: User, exam: Course) -> list:
    """(d) Eligible lesson courses where the caller (an active, non-test student of `exam`) has no enrolment row at
    all. One bounded statement."""
    from app.lms.courses.lesson_courses import LESSON_COURSES_MAX

    if getattr(user, "is_test_student", False):
        return []
    exam_row = exists().where(Enrollment.course_id == exam.id, Enrollment.user_id == user.id,
                              Enrollment.role == "student", Enrollment.state == "active",
                              Enrollment.is_test_student.is_(False))
    return list(db.execute(
        select(Course.id).where(Course.id.in_(_eligible(exam.id)), exam_row,
                                ~exists().where(Enrollment.course_id == Course.id, Enrollment.user_id == user.id))
        .order_by(Course.id).limit(LESSON_COURSES_MAX)
    ).scalars())


def heal(db: Session, user: User, exam: Course) -> int:
    """(d) The logged fallback of `GET /courses/{exam}/space`: nothing to do in the normal case (one SELECT); else
    log `exam_membership_missing` and create the rows (bounded, idempotent), then commit."""
    missing = missing_course_ids(db, user, exam)
    if not missing:
        return 0
    user_hash = hashlib.sha256(str(user.id).encode()).hexdigest()[:16]
    log.warning("exam_membership_missing exam=%s courses=%s user_hash=%s", exam.id,
                ",".join(str(c) for c in missing), user_hash)
    n = ensure_exam_enrolments(db, user, exam)
    db.commit()
    return n


__all__ = ["SOURCE", "adopt", "ensure_exam_enrolments", "ensure_course_exam_enrolments", "remove_exam_enrolments",
           "on_enrollment_removed", "on_student_active", "missing_course_ids", "heal"]
