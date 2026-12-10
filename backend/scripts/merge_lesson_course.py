#!/usr/bin/env python3
"""Move a linked lesson course INTO its exam course, keeping every row id (docs/designs/one-course-per-exam.md, slice 2).

    DATABASE_URL=... venv/bin/python scripts/merge_lesson_course.py --lesson <uuid> --exam <uuid> [--commit]
                                                                   [--actor <user id>]

One transaction per run. Without `--commit` (the default) it does the whole move, prints the plan, the per-table
counts and the after-check, then ROLLS BACK. With `--commit` it commits. Idempotent: once a lesson course is merged
(unlinked, soft-deleted, no rows left) a second run finds nothing to move and exits 0. It prints counts and ids only,
never the database URL or any personal data. Exit codes: 0 done / dry run / nothing to do, 2 refused (a precondition
failed; nothing written), 1 the after-check failed (rolled back).

Preconditions (refused otherwise): `lesson.exam_course_id = exam`; the exam is a live course with a template; the lesson
course is live, has no template, is not a sandbox and is in the exam's organization; no other course links to the
lesson course; the lesson course has no enrollment forms, applications, study plans, topic estimates or exam goals; no
live lesson video / bank / diagnostic block collides with the exam's unique keys (`course_id, sha256`; `course_id,
source_id`; `course_id, diagnostic_form, diagnostic_part`); every live lesson assessment's languages are languages of
the exam course. A schema guard refuses when a table has a course or enrollment reference this script does not know.

Every course reference (column `course_id` or a foreign key to `courses.id`), decided explicitly:
  MOVED (UPDATE course_id = exam): course_stages, course_modules, grade_categories, assessments, assignments (each
    renumbered first: the exam's rows keep their positions, the lesson's live rows follow in their order, so dense
    exam rows stay dense 1..n; deleted lesson rows after them), pages, translation_groups, course_files,
    course_videos, assets, question_banks (banks + assessments + assignments move together, the snapshot rule),
    assessment_version_stats, assignment_overrides, attempts, submissions, grade_events (append-only: PostgreSQL
    `SET LOCAL lms.allow_grade_purge = 'on'` for this transaction; Core statements skip the ORM guard),
    course_grades, enrollment_accommodations, enrollment_events, announcements, invitations (pending ones now invite
    into the exam course; counted).
  MERGED: enrollments (below).
  UPDATED: study_plan_modules.lesson_course_id -> exam (its course_id is already the exam: FK to study_plans).
  REFUSED IF THE LESSON COURSE HAS ROWS: enrollment_forms, enrollment_applications, study_plans, topic_estimates,
    exam_goals (none expected; keyed on the exam course).
  LEFT ALONE: organization_roster_imports.course_id (import history of the soft-deleted lesson course);
    courses.copied_from_id (copy history); courses.exam_course_id (the lesson's own link is cleared; any other course
    linking to the lesson course is refused).

Enrollments (uq (course_id, user_id)): each lesson enrolment L of user u
  - u has an exam enrolment E: every enrollment-keyed row moves from L to E (attempts, submissions, assignment
    submissions, item_progress, module_progress, item_requirement_status, course_goals, enrollment_accommodations,
    assignment_overrides, course_grades, enrollment_events, enrollment_applications). A key collision keeps E's row
    and drops L's (course_goals: the newer row wins; course_grades: recomputed); a submissions collision refuses.
    An active L with an inactive E reactivates E (L's role, state and activated_at). Then L is deleted. Staff
    duplicates (a teacher of both courses) take this path.
  - no exam enrolment: L itself moves (course_id = exam); source 'exam' becomes 'open', 'owner' becomes 'staff_add'
    (the exam has its own owner). A lesson test student (Student view) moves retired (state 'removed').

Then: module reviews (live module items of kind assignment whose assessment has placement 'tests', not practice, not
the exam profile's mock preset) become placement 'lesson' with the builder's side effects (omit_from_total, the quiz
assignment mirror, draft_rev; a published-in-sync assessment stays in sync); course_grades are recomputed for every
student enrolment of the exam with the gradebook's own functions; the lesson course is unlinked and soft-deleted
(deleted_at, deleted_by_id = --actor or the exam owner) and one `course.merge_lesson` audit row (counts only) is
written. The after-check (inside the transaction): no row left with course_id = lesson in any moved table, no lesson
enrolment, no study_plan_modules row pointing at the lesson, the exam's module count = before (exam + lesson)."""
from __future__ import annotations

import argparse
import os
import sys
import uuid
from pathlib import Path
from typing import Callable, Optional

if __name__ == "__main__":  # run as a script from backend/
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import and_, case, delete, exists, func, select, text, update  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

AUDIT_ACTION = "course.merge_lesson"

MOVE_TABLES = (
    "course_stages", "course_modules", "pages", "translation_groups", "course_files", "course_videos", "assets",
    "question_banks", "grade_categories", "assessments", "assessment_version_stats", "assignments",
    "assignment_overrides", "attempts", "submissions", "grade_events", "course_grades", "enrollment_accommodations",
    "enrollment_events", "announcements", "invitations",
)
REFUSE_IF_LESSON_ROWS = ("enrollment_forms", "enrollment_applications", "study_plans", "topic_estimates",
                         "exam_goals")
LEFT_ALONE = {("organization_roster_imports", "course_id"), ("courses", "copied_from_id"),
              ("courses", "exam_course_id")}
SPECIAL = {("enrollments", "course_id"), ("study_plan_modules", "lesson_course_id"),
           ("study_plan_modules", "course_id")}
# position columns renumbered (table, has deleted_at)
RENUMBER = (("course_stages", False), ("course_modules", True), ("grade_categories", True), ("assessments", True),
            ("assignments", True))

# enrollment-keyed tables: None = no per-enrollment key (plain move); a tuple = the other key columns of a unique key
# (a collision drops the lesson row); "refuse" = a collision refuses; "newer" = PK enrollment_id, the newer row wins
ENROLLMENT_REFS = {
    "attempts": None, "assignment_submissions": None, "enrollment_events": None, "enrollment_applications": None,
    "submissions": "refuse", "item_progress": ("item_id",), "module_progress": ("module_id",),
    "item_requirement_status": ("item_id",), "assignment_overrides": ("assignment_id",),
    "enrollment_accommodations": (), "course_grades": (), "course_goals": "newer",
}
SOURCE_MAP = {"exam": "open", "owner": "staff_add"}


class Refused(Exception):
    """A precondition failed; nothing is written."""


class CheckFailed(Exception):
    """The after-check failed; the transaction is rolled back."""


def _t(name: str):
    from app.db.session import Base

    return Base.metadata.tables[name]


def _pg(db: Session) -> bool:
    return db.get_bind().dialect.name == "postgresql"


def _count(db: Session, stmt) -> int:
    return int(db.execute(stmt).scalar_one() or 0)


# ------------------------------------------------------------------ schema guard

def schema_guard() -> list[str]:
    """Course and enrollment references this script does not handle (empty = all known)."""
    from app.db.session import Base

    known_course = {(t, "course_id") for t in MOVE_TABLES + REFUSE_IF_LESSON_ROWS} | LEFT_ALONE | SPECIAL
    unknown = []
    for t in Base.metadata.tables.values():
        for c in t.columns:
            to_courses = any(fk.column.table.name == "courses" and fk.column.name == "id" for fk in c.foreign_keys)
            to_enrollments = any(fk.column.table.name == "enrollments" and fk.column.name == "id"
                                 for fk in c.foreign_keys)
            if (to_courses or c.name.endswith("course_id")) and (t.name, c.name) not in known_course:
                unknown.append(f"{t.name}.{c.name}")
            if to_enrollments and (c.name != "enrollment_id" or t.name not in ENROLLMENT_REFS):
                unknown.append(f"{t.name}.{c.name}")
    return sorted(unknown)


# ------------------------------------------------------------------ counts

def table_counts(db: Session, lesson_id, exam_id) -> dict:
    """{table: (lesson rows, exam rows)} for every moved table, enrollments and study_plan_modules.lesson_course_id."""
    out = {}
    for name in MOVE_TABLES + ("enrollments",):
        t = _t(name)
        rows = dict(db.execute(select(t.c.course_id, func.count()).where(t.c.course_id.in_([lesson_id, exam_id]))
                               .group_by(t.c.course_id)).all())
        out[name] = (int(rows.get(lesson_id, 0)), int(rows.get(exam_id, 0)))
    spm = _t("study_plan_modules")
    rows = dict(db.execute(select(spm.c.lesson_course_id, func.count())
                           .where(spm.c.lesson_course_id.in_([lesson_id, exam_id]))
                           .group_by(spm.c.lesson_course_id)).all())
    out["study_plan_modules.lesson_course_id"] = (int(rows.get(lesson_id, 0)), int(rows.get(exam_id, 0)))
    return out


def live_modules(db: Session, course_id) -> int:
    m = _t("course_modules")
    return _count(db, select(func.count()).select_from(m).where(m.c.course_id == course_id, m.c.deleted_at.is_(None)))


def _residual(counts: dict) -> int:
    return sum(lesson for lesson, _exam in counts.values())


# ------------------------------------------------------------------ preconditions

def _preconditions(db: Session, lesson, exam) -> None:
    from app.lms.assessments.models import Assessment

    if lesson.id == exam.id:
        raise Refused("lesson and exam are the same course")
    if exam.deleted_at is not None or exam.template_key is None:
        raise Refused("the exam course is deleted or has no template")
    if lesson.exam_course_id != exam.id:
        raise Refused("the lesson course is not linked to this exam course")
    if lesson.deleted_at is not None:
        raise Refused("the lesson course is deleted")
    if lesson.template_key is not None or lesson.sandbox_for_template_id is not None:
        raise Refused("the lesson course has a template or is a sandbox")
    if lesson.organization_id != exam.organization_id:
        raise Refused("the courses are in different organizations")
    c = _t("courses")
    if _count(db, select(func.count()).select_from(c).where(c.c.exam_course_id == lesson.id)):
        raise Refused("another course links to the lesson course")
    for name in REFUSE_IF_LESSON_ROWS:
        t = _t(name)
        n = _count(db, select(func.count()).select_from(t).where(t.c.course_id == lesson.id))
        if n:
            raise Refused(f"the lesson course has {n} {name} rows")
    v = _t("course_videos")
    ev = v.alias("ev")
    n = _count(db, select(func.count()).select_from(v).where(
        v.c.course_id == lesson.id, v.c.deleted_at.is_(None),
        exists().where(ev.c.course_id == exam.id, ev.c.deleted_at.is_(None), ev.c.sha256 == v.c.sha256)))
    if n:
        raise Refused(f"{n} lesson videos have the same file as an exam video (uq course_id, sha256)")
    b = _t("question_banks")
    eb = b.alias("eb")
    n = _count(db, select(func.count()).select_from(b).where(
        b.c.course_id == lesson.id, b.c.deleted_at.is_(None), b.c.source_id.isnot(None),
        exists().where(eb.c.course_id == exam.id, eb.c.deleted_at.is_(None), eb.c.source_id == b.c.source_id)))
    if n:
        raise Refused(f"{n} lesson banks share a source_id with an exam bank (uq course_id, source_id)")
    a = _t("assessments")
    ea = a.alias("ea")
    n = _count(db, select(func.count()).select_from(a).where(
        a.c.course_id == lesson.id, a.c.deleted_at.is_(None), a.c.placement == "diagnostic",
        exists().where(ea.c.course_id == exam.id, ea.c.deleted_at.is_(None), ea.c.placement == "diagnostic",
                       ea.c.diagnostic_form == a.c.diagnostic_form, ea.c.diagnostic_part == a.c.diagnostic_part)))
    if n:
        raise Refused(f"{n} lesson diagnostic blocks collide with the exam's")
    exam_langs = set(exam.languages or [])
    bad = sum(1 for (langs,) in db.execute(select(Assessment.languages).where(
        Assessment.course_id == lesson.id, Assessment.deleted_at.is_(None))).all()
        if set(langs or []) - exam_langs)
    if bad:
        raise Refused(f"{bad} lesson assessments use a language the exam course does not have "
                      f"(exam languages: {sorted(exam_langs)})")


# ------------------------------------------------------------------ enrollments

def _drop_collisions(db: Session, name: str, keys, src, dst) -> int:
    t = _t(name)
    t2 = t.alias("t2")
    cond = [t2.c.enrollment_id == dst] + [t2.c[k] == t.c[k] for k in keys]
    where = [t.c.enrollment_id == src]
    if name == "item_progress":  # the unique key is partial: one `viewed` row per (enrollment, item)
        cond.append(t2.c.event == "viewed")
        where.append(t.c.event == "viewed")
    return db.execute(delete(t).where(*where, exists().where(*cond))).rowcount or 0


def _remap(db: Session, src, dst, stats: dict) -> None:
    for name, rule in ENROLLMENT_REFS.items():
        t = _t(name)
        if rule == "refuse":
            t2 = t.alias("t2")
            n = _count(db, select(func.count()).select_from(t).where(t.c.enrollment_id == src, exists().where(
                t2.c.enrollment_id == dst,
                ((t2.c.assessment_id == t.c.assessment_id) | (t2.c.assignment_id == t.c.assignment_id)))))
            if n:
                raise Refused(f"{n} submissions of a lesson enrolment collide with the exam enrolment's")
        elif rule == "newer":
            rows = {r.enrollment_id: r.updated_at for r in db.execute(
                select(t.c.enrollment_id, t.c.updated_at).where(t.c.enrollment_id.in_([src, dst]))).all()}
            if src in rows and dst in rows:
                loser = dst if rows[src] > rows[dst] else src
                db.execute(delete(t).where(t.c.enrollment_id == loser))
                stats["dropped_collisions"][name] = stats["dropped_collisions"].get(name, 0) + 1
        elif rule is not None:
            n = _drop_collisions(db, name, rule, src, dst)
            if n:
                stats["dropped_collisions"][name] = stats["dropped_collisions"].get(name, 0) + n
        moved = db.execute(update(t).where(t.c.enrollment_id == src).values(enrollment_id=dst)).rowcount or 0
        if moved:
            stats["remapped_rows"][name] = stats["remapped_rows"].get(name, 0) + moved


def merge_enrollments(db: Session, lesson_id, exam_id, now) -> dict:
    e = _t("enrollments")
    stats = {"lesson_enrolments": 0, "merged": 0, "moved": 0, "reactivated": 0, "role_differs": 0,
             "test_students_retired": 0, "remapped_rows": {}, "dropped_collisions": {}}
    rows = db.execute(select(e).where(e.c.course_id == lesson_id).order_by(e.c.created_at, e.c.id)).all()
    for L in rows:
        stats["lesson_enrolments"] += 1
        E = db.execute(select(e).where(e.c.course_id == exam_id, e.c.user_id == L.user_id)).first()
        if E is None:
            values = dict(course_id=exam_id, source=SOURCE_MAP.get(L.source, L.source), updated_at=now)
            if L.is_test_student and L.state == "active":
                values.update(state="removed", removed_at=now)
                stats["test_students_retired"] += 1
            db.execute(update(e).where(e.c.id == L.id).values(**values))
            stats["moved"] += 1
            continue
        _remap(db, L.id, E.id, stats)
        if L.state == "active" and E.state != "active":
            db.execute(update(e).where(e.c.id == E.id).values(
                role=L.role, state="active", activated_at=E.activated_at or L.activated_at or now, removed_at=None,
                removed_by_id=None, updated_at=now))
            stats["reactivated"] += 1
        elif L.state == "active" and L.role != E.role:
            stats["role_differs"] += 1  # E keeps its role
        db.execute(delete(e).where(e.c.id == L.id))
        stats["merged"] += 1
    return stats


# ------------------------------------------------------------------ positions

def renumber(db: Session, lesson_id, exam_id) -> dict:
    """Before the move, lesson rows only: the live ones follow the exam's last live position in their order (dense when
    the exam's are), the deleted ones after everything. Exam rows are never touched."""
    out = {}
    for name, soft in RENUMBER:
        t = _t(name)
        live = (t.c.deleted_at.is_(None),) if soft else ()
        base = _count(db, select(func.max(t.c.position)).where(t.c.course_id == exam_id, *live))
        lesson_rows = db.execute(select(t.c.id, t.c.position).where(t.c.course_id == lesson_id, *live)
                                 .order_by(t.c.position, t.c.id)).all()
        new = {r.id: base + i for i, r in enumerate(lesson_rows, start=1) if r.position != base + i}
        if soft:
            top = max(base + len(lesson_rows),
                      _count(db, select(func.max(t.c.position)).where(t.c.course_id == exam_id)))
            for r in db.execute(select(t.c.id, t.c.position).where(t.c.course_id == lesson_id,
                                                                     t.c.deleted_at.isnot(None))).all():
                new[r.id] = top + max(r.position or 0, 1)
        ids = list(new)
        for i in range(0, len(ids), 400):
            chunk = ids[i:i + 400]
            db.execute(update(t).where(t.c.id.in_(chunk)).values(
                position=case(*[(t.c.id == rid, new[rid]) for rid in chunk], else_=t.c.position)))
        out[name] = len(ids)
    return out


# ------------------------------------------------------------------ moves

def move_rows(db: Session, lesson_id, exam_id) -> dict:
    out = {}
    if _pg(db):
        from app.lms.grading.models import ALLOW_PURGE_SQL

        db.execute(text(ALLOW_PURGE_SQL))  # grade_events is append-only; SET LOCAL ends with this transaction
    for name in MOVE_TABLES:
        t = _t(name)
        out[name] = db.execute(update(t).where(t.c.course_id == lesson_id).values(course_id=exam_id)).rowcount or 0
    spm = _t("study_plan_modules")
    out["study_plan_modules.lesson_course_id"] = db.execute(
        update(spm).where(spm.c.lesson_course_id == lesson_id).values(lesson_course_id=exam_id)).rowcount or 0
    return out


def review_ids(db: Session, lesson_id, mock_preset: Optional[str]) -> tuple[list, int]:
    """(lesson-course module reviews that can become `lesson`, reviews that cannot: a preset other than none)."""
    from app.lms.assessments.models import Assessment
    from app.lms.assignments.models import Assignment
    from app.lms.modules.models import CourseModule, ModuleItem

    cond = [Assessment.course_id == lesson_id, Assessment.placement == "tests", Assessment.is_practice.is_(False),
            Assessment.deleted_at.is_(None),
            exists().where(Assignment.assessment_id == Assessment.id, ModuleItem.assignment_id == Assignment.id,
                           ModuleItem.kind == "assignment", ModuleItem.deleted_at.is_(None),
                           CourseModule.id == ModuleItem.module_id, CourseModule.course_id == lesson_id)]
    if mock_preset:
        cond.append(func.coalesce(Assessment.preset, "none") != mock_preset)
    rows = db.execute(select(Assessment.id, Assessment.preset).where(*cond).order_by(Assessment.id)).all()
    ok = [r.id for r in rows if (r.preset or "none") == "none"]
    return ok, len(rows) - len(ok)


def reviews_to_lesson(db: Session, ids: list) -> int:
    """The placement change of `builder.update_assessment` (placement only): `lesson` + omit_from_total, the quiz
    assignment mirror, draft_rev; an assessment published in sync stays in sync (no new version)."""
    from app.lms.assessments.builder import _apply_lesson_placement
    from app.lms.assessments.models import Assessment
    from app.lms.assignments.sync import mirror_from_assessment

    for aid in ids:
        a = db.get(Assessment, aid)
        was_in_sync = a.published_version_id is not None and a.published_draft_rev == a.draft_rev
        a.placement = "lesson"
        _apply_lesson_placement(a)
        mirror_from_assessment(db, a)
        if was_in_sync:
            a.published_draft_rev = a.draft_rev + 1
        a.draft_rev += 1
    db.flush()
    return len(ids)


def recompute_course_grades(db: Session, exam_id, now) -> int:
    """The `course_grades` cache of every student enrolment of the exam, as `gradebook_page` computes it."""
    from app.lms.courses.models import Course
    from app.lms.enrollments.models import Enrollment
    from app.lms.grading import gradebook as gb
    from app.lms.grading.models import Submission

    course = db.get(Course, exam_id)
    eids = list(db.execute(select(Enrollment.id).where(Enrollment.course_id == exam_id, Enrollment.role == "student")
                           .order_by(Enrollment.id)).scalars())
    if not eids:
        return 0
    assignments = gb._assignment_rows(db, exam_id, staff=False)
    categories = gb.repo.live_categories(db, exam_id) if course.grading_total_mode == "weighted" else []
    course_v = gb._course_version(db, course)
    visible = gb.visible_column_ids(db, assignments, now)
    for i in range(0, len(eids), 500):
        chunk = eids[i:i + 500]
        by_enr: dict = {eid: [] for eid in chunk}
        for s in db.execute(select(Submission).where(Submission.course_id == exam_id,
                                                     Submission.enrollment_id.in_(chunk))).scalars():
            by_enr[s.enrollment_id].append(s)
        totals = gb.compute_totals(course, categories, assignments, by_enr, released_only=False)
        released = gb.compute_totals(course, categories, assignments,
                                     {k: [s for s in v if s.assignment_id in visible] for k, v in by_enr.items()},
                                     released_only=True)
        gb.write_course_grades(db, [gb._course_grade_row(exam_id, eid, totals[eid], released[eid],
                                                         gb.map_total(course_v, totals[eid].current_percent), now)
                                    for eid in chunk])
    return len(eids)


# ------------------------------------------------------------------ the run

def merge(db: Session, lesson_id: uuid.UUID, exam_id: uuid.UUID, *, commit: bool = False,
          actor_id: Optional[str] = None, out: Callable[[str], None] = print) -> dict:
    """One transaction: commits with `commit=True`, else rolls back. Returns a summary dict (`status`: 'committed',
    'dry_run' or 'nothing_to_do'). Raises Refused / CheckFailed after rolling back."""
    from app.lms.audit import service as audit
    from app.lms.core.models import utcnow
    from app.lms.courses.models import Course
    from app.lms.taxonomy import template_profile
    from app.models.user import User

    try:
        unknown = schema_guard()
        if unknown:
            raise Refused("unhandled course/enrollment references: " + ", ".join(unknown))
        c = _t("courses")
        db.execute(select(c.c.id).where(c.c.id.in_([lesson_id, exam_id])).order_by(c.c.id).with_for_update())
        lesson, exam = db.get(Course, lesson_id), db.get(Course, exam_id)
        if lesson is None or exam is None:
            raise Refused("course not found")
        before = table_counts(db, lesson_id, exam_id)
        if lesson.exam_course_id is None and lesson.deleted_at is not None and _residual(before) == 0:
            db.rollback()
            out(f"nothing to do: lesson course {lesson_id} is already merged (unlinked, deleted, no rows left)")
            return {"status": "nothing_to_do"}
        _preconditions(db, lesson, exam)
        actor = db.get(User, actor_id or exam.owner_id)
        if actor is None:
            raise Refused("actor user not found")
        now = utcnow()
        profile = template_profile(exam)
        mock = profile.mock_preset if profile is not None else None
        modules_before = (live_modules(db, exam_id), live_modules(db, lesson_id))
        reviews, reviews_skipped = review_ids(db, lesson_id, mock)
        inv = _t("invitations")
        pending_invitations = _count(db, select(func.count()).select_from(inv).where(
            inv.c.course_id == lesson_id, inv.c.accepted_at.is_(None), inv.c.revoked_at.is_(None),
            inv.c.expires_at > now))

        out(f"merge lesson course {lesson_id} -> exam course {exam_id} ({db.get_bind().dialect.name}, "
            f"{'COMMIT' if commit else 'dry run'})")
        enr = merge_enrollments(db, lesson_id, exam_id, now)
        positions = renumber(db, lesson_id, exam_id)
        moved = move_rows(db, lesson_id, exam_id)
        db.expire_all()
        n_reviews = reviews_to_lesson(db, reviews)
        n_grades = recompute_course_grades(db, exam_id, now)
        lesson = db.get(Course, lesson_id)
        lesson.exam_course_id = None
        lesson.deleted_at = now
        lesson.deleted_by_id = actor.id
        summary = {
            "exam_id": str(exam_id), "soft_deleted": True, "moved": {k: v for k, v in moved.items() if v},
            "enrolments": {k: v for k, v in enr.items() if v}, "renumbered": positions,
            "reviews_to_lesson": n_reviews, "reviews_skipped": reviews_skipped, "course_grades_recomputed": n_grades,
            "pending_invitations_moved": pending_invitations,
        }
        audit.record(db, actor=actor, action=AUDIT_ACTION, target_type="course", target_id=str(lesson_id),
                     reason=f"merged into {exam_id}", details=summary)
        db.flush()

        after = table_counts(db, lesson_id, exam_id)
        problems = [f"{k}: {v[0]} rows left on the lesson course" for k, v in after.items() if v[0]]
        expected = modules_before[0] + modules_before[1]
        if live_modules(db, exam_id) != expected:
            problems.append(f"exam live modules {live_modules(db, exam_id)} != {expected}")

        out("")
        out(f"{'table':<40}{'lesson before':>14}{'exam before':>13}{'lesson after':>14}{'exam after':>12}")
        for k in before:
            out(f"{k:<40}{before[k][0]:>14}{before[k][1]:>13}{after[k][0]:>14}{after[k][1]:>12}")
        out(f"{'course_modules (live)':<40}{modules_before[1]:>14}{modules_before[0]:>13}"
            f"{live_modules(db, lesson_id):>14}{live_modules(db, exam_id):>12}")
        out("")
        out(f"enrolments: {enr['lesson_enrolments']} lesson rows, {enr['merged']} merged into an exam enrolment, "
            f"{enr['moved']} moved, {enr['reactivated']} exam enrolments reactivated, {enr['role_differs']} with "
            f"another role kept, {enr['test_students_retired']} test students retired")
        out(f"remapped rows: {enr['remapped_rows'] or '-'}; dropped on collision: {enr['dropped_collisions'] or '-'}")
        out(f"positions rewritten: {positions}; pending invitations now inviting into the exam: {pending_invitations}")
        out(f"module reviews -> placement lesson: {n_reviews} (skipped, preset not none: {reviews_skipped})")
        out(f"course_grades recomputed: {n_grades}; lesson course unlinked and soft-deleted; audit {AUDIT_ACTION}")
        if problems:
            raise CheckFailed("; ".join(problems))
        out("after-check: OK")
        if commit:
            db.commit()
            out("COMMITTED")
            return {"status": "committed", **summary}
        db.rollback()
        out("dry run: ROLLED BACK (run with --commit to apply)")
        return {"status": "dry_run", **summary}
    except BaseException:
        db.rollback()
        raise


def main(argv: Optional[list] = None) -> int:
    p = argparse.ArgumentParser(description="Move a linked lesson course into its exam course (one transaction).")
    p.add_argument("--lesson", required=True, type=uuid.UUID)
    p.add_argument("--exam", required=True, type=uuid.UUID)
    p.add_argument("--commit", action="store_true", help="commit (default: dry run, rolled back)")
    p.add_argument("--actor", default=None, help="user id recorded as deleted_by / audit actor (default: exam owner)")
    args = p.parse_args(argv)
    if not os.getenv("DATABASE_URL"):
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2
    import app.models  # noqa: F401  (every model on Base.metadata)
    from app.db.session import SessionLocal, no_statement_timeout

    db = no_statement_timeout(SessionLocal())
    try:
        merge(db, args.lesson, args.exam, commit=args.commit, actor_id=args.actor)
        return 0
    except Refused as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    except CheckFailed as exc:
        print(f"AFTER-CHECK FAILED (rolled back): {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
