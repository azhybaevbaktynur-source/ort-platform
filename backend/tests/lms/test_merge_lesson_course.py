"""One course per exam, slice 2 (docs/designs/one-course-per-exam.md): `scripts/merge_lesson_course.py` moves a linked
lesson course into its exam course in one transaction, keeping every row id. Dry run changes nothing; a commit moves
content, merges enrolments (progress, attempts, grades re-pointed), turns module reviews into lesson quizzes, recomputes
course grades, unlinks and soft-deletes the lesson course; a second run is a no-op; the ORT mock is untouched.
The PostgreSQL variant (the grade_events trigger) runs when LMS_PG_TEST_DATABASE_URL is set."""
from __future__ import annotations

import hashlib
import importlib.util
import os
import uuid
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.lms.assessments.models import Assessment
from app.lms.assignments.ids import assignment_id_for
from app.lms.assignments.models import Assignment
from app.lms.assignments.sync import mirror_from_assessment
from app.lms.attempts.models import Attempt
from app.lms.audit.models import AdminAuditLog
from app.lms.core.models import utcnow
from app.lms.courses.models import Course
from app.lms.enrollments.models import Enrollment, EnrollmentEvent
from app.lms.grading.models import AttemptGrade, CourseGrade, GradeCategory, GradeEvent, Submission
from app.lms.modules.models import CourseModule, CourseStage, ItemProgress, ItemRequirementStatus, ModuleProgress
from app.lms.organizations.defaults import ensure_platform_org
from app.lms.organizations.ids import platform_org_id
from app.lms.organizations.models import Invitation
from app.lms.plans.models import StudyPlan, StudyPlanModule
from app.lms.progress.models import CourseGoal
from tests.lms.factories import enroll, make_asset, make_bank, make_course, make_user
from tests.lms.gradebook_support import add_event, grade_row, graded_assessment
from tests.lms.modules_support import (
    make_announcement, make_course_file, make_item, make_module, make_page, make_stage, make_video, record_fact,
)
from tests.lms.s3_support import db  # noqa: F401

_SPEC = importlib.util.spec_from_file_location(
    "merge_lesson_course", Path(__file__).resolve().parents[2] / "scripts" / "merge_lesson_course.py")
mlc = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(mlc)


def _quiz(s, course, actor, placement):
    a, v = graded_assessment(s, course, actor, placement=placement, languages=["ru"], title={"ru": placement})
    mirror_from_assessment(s, a)
    s.commit()
    return a, v, s.get(Assignment, assignment_id_for(a.id))


def build(s):
    """State A: an ORT exam course (one module, the ORT mock with a graded attempt) and its linked lesson course."""
    ensure_platform_org(s.connection())
    s.commit()
    w = SimpleNamespace()
    w.admin = make_user(s, platform_admin=True, teacher_status="approved")
    w.studio = make_user(s, teacher_status="approved")
    common = dict(languages=["ru"], default_language="ru", status="published", visibility="catalog",
                  enrollment_mode="open", organization_id=platform_org_id(), published_at=utcnow())
    w.exam = make_course(s, w.admin, title={"ru": "ОРТ"}, template_key="ort", template_version=1,
                         template_locked=True, **common)
    w.lesson = make_course(s, w.admin, title={"ru": "Уроки"}, exam_course_id=w.exam.id, **common)
    w.exam_module = make_module(s, w.exam, w.admin, title={"ru": "Exam module"})
    # students: A in both (implicit lesson row), B hand-joined the lesson only, C left the exam but kept the lesson
    w.A, w.B, w.C, w.T = (make_user(s) for _ in range(4))
    w.E_A = enroll(s, w.exam, w.A)
    w.L_A = enroll(s, w.lesson, w.A, source="exam")
    w.L_B = enroll(s, w.lesson, w.B, source="open")
    w.E_C = enroll(s, w.exam, w.C, state="removed")
    w.L_C = enroll(s, w.lesson, w.C, source="open")
    w.L_T = enroll(s, w.lesson, w.T)
    w.L_T.is_test_student = True
    w.L_studio = enroll(s, w.lesson, w.studio, role="teacher", source="staff_add")
    s.commit()
    # the ORT mock with a graded attempt of A
    w.mock, w.mock_v = graded_assessment(s, w.exam, w.admin, preset="ort_main", languages=["ru"],
                                         title={"ru": "Mock"})
    mirror_from_assessment(s, w.mock)
    s.commit()
    w.mock_att, w.mock_sub = grade_row(s, w.mock, w.mock_v, w.E_A, w.A, 7)
    # lesson content
    w.stage = make_stage(s, w.lesson)
    w.m1 = make_module(s, w.lesson, w.admin, title={"ru": "M1"}, stage_id=w.stage.id)
    w.m2 = make_module(s, w.lesson, w.admin, title={"ru": "M2"})
    w.m_deleted = make_module(s, w.lesson, w.admin, title={"ru": "Gone"}, deleted_at=utcnow())
    w.asset = make_asset(s, w.admin, w.lesson)
    w.page = make_page(s, w.lesson, w.admin, language="ru", body_md="Text")
    w.page_item = make_item(s, w.m1, w.page)
    w.video = make_video(s, w.lesson, w.admin)
    w.bank = make_bank(s, w.lesson, w.admin, source_id="src-1")
    w.category = GradeCategory(course_id=w.lesson.id, title={"ru": "Cat"}, position=1)
    s.add(w.category)
    w.q, w.q_v, w.q_asg = _quiz(s, w.lesson, w.admin, "lesson")
    w.q_item = make_item(s, w.m2, w.q_asg)
    w.review, w.review_v, w.review_asg = _quiz(s, w.lesson, w.admin, "tests")
    w.review_item = make_item(s, w.m2, w.review_asg)
    w.announcement = make_announcement(s, w.lesson, w.admin)
    w.file = make_course_file(s, w.lesson, w.admin)
    w.invitation = Invitation(token_hash=hashlib.sha256(uuid.uuid4().bytes).hexdigest(), email="inv@test.example",
                              organization_id=platform_org_id(), role="student", course_id=w.lesson.id,
                              language="ru", invited_by_id=w.admin.id, expires_at=utcnow() + timedelta(days=7))
    s.add(w.invitation)
    s.commit()
    # A's lesson progress, attempt, submission, grade event, goal, grade cache
    w.fact = record_fact(s, w.L_A, w.page_item)
    w.fact_b = record_fact(s, w.L_B, w.page_item)
    s.add(ModuleProgress(enrollment_id=w.L_A.id, module_id=w.m1.id, state="completed", completed_at=utcnow(),
                         evaluated_rules_version=1, evaluated_at=utcnow()))
    s.add(ItemRequirementStatus(enrollment_id=w.L_A.id, item_id=w.q_item.id, met=True, met_at=utcnow()))
    s.add(CourseGoal(enrollment_id=w.E_A.id, target_percent=60))
    s.commit()
    s.add(CourseGoal(enrollment_id=w.L_A.id, target_percent=85))  # newer: wins
    s.add(CourseGrade(enrollment_id=w.L_A.id, course_id=w.lesson.id, computed_at=utcnow()))
    s.add(EnrollmentEvent(enrollment_id=w.L_B.id, course_id=w.lesson.id, event="joined"))
    s.commit()
    w.att, w.sub = grade_row(s, w.q, w.q_v, w.L_A, w.A, 4)
    w.event = add_event(s, w.sub, w.admin)
    s.add(StudyPlan(user_id=w.A.id, course_id=w.exam.id))
    s.flush()
    s.add(StudyPlanModule(user_id=w.A.id, course_id=w.exam.id, module_id=w.m1.id, lesson_course_id=w.lesson.id,
                          position=1))
    s.commit()
    return w


def _row(s, model, pk) -> dict:
    t = model.__table__
    r = s.execute(select(t).where(*[c == v for c, v in zip(t.primary_key.columns, pk)])).first()
    return dict(r._mapping)


def _ort_state(s, w) -> dict:
    return {"mock": _row(s, Assessment, [w.mock.id]), "attempt": _row(s, Attempt, [w.mock_att.id]),
            "submission": _row(s, Submission, [w.mock_sub.id]), "grade": _row(s, AttemptGrade, [w.mock_att.id])}


def _quiet(_line):
    pass


def _merge(s, w, commit):
    return mlc.merge(s, w.lesson.id, w.exam.id, commit=commit, out=_quiet)


def test_schema_guard_knows_every_course_and_enrollment_reference():
    assert mlc.schema_guard() == []


def test_dry_run_changes_nothing(db):  # noqa: F811
    w = build(db)
    lid, eid = w.lesson.id, w.exam.id
    before = mlc.table_counts(db, lid, eid)
    res = _merge(db, w, commit=False)
    assert res["status"] == "dry_run" and res["reviews_to_lesson"] == 1
    db.expire_all()
    assert mlc.table_counts(db, lid, eid) == before
    lesson = db.get(Course, lid)
    assert lesson.exam_course_id == eid and lesson.deleted_at is None
    assert db.get(GradeEvent, w.event.id).course_id == lid
    assert db.get(Assessment, w.review.id).placement == "tests"
    assert db.scalar(select(func.count()).select_from(AdminAuditLog)
                     .where(AdminAuditLog.action == mlc.AUDIT_ACTION)) == 0


def test_commit_moves_everything_and_a_second_run_is_a_no_op(db):  # noqa: F811
    w = build(db)
    lid, eid = w.lesson.id, w.exam.id
    la_id, lc_id = w.L_A.id, w.L_C.id
    ort_before = _ort_state(db, w)
    events_before = db.scalar(select(func.count()).select_from(GradeEvent))
    event_before = _row(db, GradeEvent, [w.event.id])
    res = _merge(db, w, commit=True)
    assert res["status"] == "committed"
    db.expire_all()

    # content: same ids, now in the exam course
    for model, oid in ((CourseModule, w.m1.id), (CourseModule, w.m2.id), (CourseModule, w.m_deleted.id),
                       (CourseStage, w.stage.id), (Assessment, w.q.id), (Assessment, w.review.id),
                       (Assignment, w.q_asg.id), (Assignment, w.review_asg.id), (GradeCategory, w.category.id),
                       (Attempt, w.att.id), (Submission, w.sub.id), (GradeEvent, w.event.id),
                       (Invitation, w.invitation.id)):
        assert db.get(model, oid).course_id == eid, model.__tablename__
    for obj in (w.page, w.video, w.asset, w.bank, w.announcement, w.file):
        assert db.get(type(obj), obj.id).course_id == eid, type(obj).__tablename__
    # positions: the exam's module first, then the lesson's in order; the deleted one after them
    assert [db.get(CourseModule, m.id).position for m in (w.exam_module, w.m1, w.m2)] == [1, 2, 3]
    assert db.get(CourseModule, w.m_deleted.id).position > 3
    assert db.get(CourseStage, w.stage.id).position == 1
    assert db.get(Assessment, w.mock.id).position < db.get(Assessment, w.q.id).position

    # enrolments: one per user in the exam course, none left in the lesson course
    assert db.scalar(select(func.count()).select_from(Enrollment).where(Enrollment.course_id == lid)) == 0
    counts = dict(db.execute(select(Enrollment.user_id, func.count()).where(Enrollment.course_id == eid)
                             .group_by(Enrollment.user_id)).all())
    assert all(n == 1 for n in counts.values())
    assert db.get(Enrollment, la_id) is None
    assert db.get(ItemProgress, w.fact.id).enrollment_id == w.E_A.id
    assert db.get(ModuleProgress, (w.E_A.id, w.m1.id)).state == "completed"
    assert db.get(ItemRequirementStatus, (w.E_A.id, w.q_item.id)).met is True
    assert db.get(CourseGoal, w.E_A.id).target_percent == 85
    att = db.get(Attempt, w.att.id)
    assert (att.enrollment_id, att.course_id) == (w.E_A.id, eid)
    assert db.get(Submission, w.sub.id).enrollment_id == w.E_A.id
    assert db.get(CourseGrade, la_id) is None
    assert db.get(CourseGrade, w.E_A.id).course_id == eid
    b = db.get(Enrollment, w.L_B.id)
    assert (b.course_id, b.source, b.state) == (eid, "open", "active")
    assert db.get(ItemProgress, w.fact_b.id).enrollment_id == w.L_B.id
    assert db.scalar(select(EnrollmentEvent.course_id).where(EnrollmentEvent.enrollment_id == w.L_B.id)) == eid
    assert db.get(Enrollment, w.E_C.id).state == "active" and db.get(Enrollment, lc_id) is None
    t = db.get(Enrollment, w.L_T.id)
    assert (t.course_id, t.state) == (eid, "removed")
    st = db.get(Enrollment, w.L_studio.id)
    assert (st.course_id, st.role, st.source) == (eid, "teacher", "staff_add")
    assert db.scalar(select(func.count()).select_from(Enrollment).where(
        Enrollment.course_id == eid, Enrollment.user_id == w.admin.id)) == 1

    # module review -> a lesson quiz (still in sync, no new version); the lesson quiz stays
    r = db.get(Assessment, w.review.id)
    assert (r.placement, r.omit_from_total, r.published_draft_rev == r.draft_rev) == ("lesson", True, True)
    assert db.get(Assignment, w.review_asg.id).omit_from_total is True
    assert db.get(Assessment, w.q.id).placement == "lesson"
    assert db.scalar(select(StudyPlanModule.lesson_course_id).where(StudyPlanModule.user_id == w.A.id)) == eid

    # ORT mock and its scoring untouched; grade events intact
    assert _ort_state(db, w) == ort_before
    assert db.scalar(select(func.count()).select_from(GradeEvent)) == events_before
    event_after = _row(db, GradeEvent, [w.event.id])
    assert {**event_before, "course_id": eid} == event_after

    lesson = db.get(Course, lid)
    assert lesson.exam_course_id is None and lesson.deleted_at is not None
    assert lesson.deleted_by_id == w.exam.owner_id
    log = db.execute(select(AdminAuditLog).where(AdminAuditLog.action == mlc.AUDIT_ACTION)).scalar_one()
    assert log.target_id == str(lid) and "@" not in str(log.details)
    assert sum(v[0] for v in mlc.table_counts(db, lid, eid).values()) == 0

    after = mlc.table_counts(db, lid, eid)
    assert mlc.merge(db, lid, eid, commit=True, out=_quiet)["status"] == "nothing_to_do"
    db.expire_all()
    assert mlc.table_counts(db, lid, eid) == after


def test_cli_dry_run_and_refusal(db, capsys, monkeypatch):  # noqa: F811
    w = build(db)
    monkeypatch.setenv("DATABASE_URL", os.environ.get("DATABASE_URL", "sqlite://"))
    assert mlc.main(["--lesson", str(w.lesson.id), "--exam", str(w.exam.id)]) == 0
    out = capsys.readouterr().out
    assert "ROLLED BACK" in out and "course_modules" in out and "after-check: OK" in out
    other = make_course(db, w.admin, template_key="ort", template_version=1, organization_id=platform_org_id())
    assert mlc.main(["--lesson", str(w.lesson.id), "--exam", str(other.id)]) == 2
    assert "not linked" in capsys.readouterr().err
    db.expire_all()
    assert db.get(Course, w.lesson.id).exam_course_id == w.exam.id


def test_refuses_a_video_that_collides_and_writes_nothing(db):  # noqa: F811
    w = build(db)
    dup = make_video(db, w.exam, w.admin)
    dup.sha256 = w.video.sha256
    db.commit()
    before = mlc.table_counts(db, w.lesson.id, w.exam.id)
    with pytest.raises(mlc.Refused, match="videos"):
        _merge(db, w, commit=True)
    db.expire_all()
    assert mlc.table_counts(db, w.lesson.id, w.exam.id) == before


# ------------------------------------------------------------------ PostgreSQL (grade_events trigger, row locks)

PG_URL = os.getenv("LMS_PG_TEST_DATABASE_URL")


@pytest.fixture(scope="module")
def pg_engine():
    if not PG_URL:
        pytest.skip("LMS_PG_TEST_DATABASE_URL not set")
    from sqlalchemy import create_engine

    from app.db.session import Base

    eng = create_engine(PG_URL)
    Base.metadata.drop_all(bind=eng)
    Base.metadata.create_all(bind=eng)
    yield eng
    Base.metadata.drop_all(bind=eng)
    eng.dispose()


def test_postgres_commit_moves_grade_events_through_the_purge_switch(pg_engine, monkeypatch):
    from sqlalchemy.orm import sessionmaker

    from app.db import session as db_session
    from app.lms.grading.seeds import ensure_system_schemes

    monkeypatch.setattr(db_session, "engine", pg_engine)
    s = sessionmaker(bind=pg_engine, autoflush=False)()
    try:
        ensure_system_schemes(s)
        s.commit()
        w = build(s)
        from sqlalchemy import text

        assert s.scalar(text("SELECT count(*) FROM pg_trigger WHERE tgname = 'trg_grade_events_append_only'")) == 1
        ort_before = _ort_state(s, w)
        res = _merge(s, w, commit=True)
        assert res["status"] == "committed"
        s.expire_all()
        assert s.get(GradeEvent, w.event.id).course_id == w.exam.id
        assert s.get(Attempt, w.att.id).enrollment_id == w.E_A.id
        assert s.get(Assessment, w.review.id).placement == "lesson"
        assert _ort_state(s, w) == ort_before
        assert sum(v[0] for v in mlc.table_counts(s, w.lesson.id, w.exam.id).values()) == 0
        assert _merge(s, w, commit=True)["status"] == "nothing_to_do"
    finally:
        s.close()
