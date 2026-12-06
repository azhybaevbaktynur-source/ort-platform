"""Implicit exam membership on real Postgres (EXAM_SPACE_DESIGN B.1, C.4; slice E1): parallel first visits, joins and
course-side hooks end with exactly one row per (lesson course, student) and no error; the migration 0040 fill is
idempotent, skips private courses and test students. Set LMS_PG_TEST_DATABASE_URL (an empty database)."""
import importlib.util
import os
import threading
from pathlib import Path

import pytest

PG_URL = os.getenv("LMS_PG_TEST_DATABASE_URL")
if not PG_URL:
    pytest.skip("LMS_PG_TEST_DATABASE_URL not set", allow_module_level=True)

from sqlalchemy import create_engine, func, select, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.db import session as db_session  # noqa: E402
from app.db.session import Base  # noqa: E402
import app.models  # noqa: E402,F401
from app.lms.core.models import utcnow  # noqa: E402
from app.lms.courses.models import Course  # noqa: E402
from app.lms.enrollments import exam_membership as em  # noqa: E402
from app.lms.enrollments.models import Enrollment  # noqa: E402
from app.lms.organizations.defaults import ensure_platform_org  # noqa: E402
from app.lms.organizations.ids import platform_org_id  # noqa: E402
from app.models.user import User  # noqa: E402
from tests.lms.factories import enroll, make_course, make_user  # noqa: E402


@pytest.fixture(scope="module")
def pg_engine():
    eng = create_engine(PG_URL, pool_size=30, max_overflow=0)
    Base.metadata.drop_all(bind=eng)
    Base.metadata.create_all(bind=eng)
    with eng.begin() as conn:
        ensure_platform_org(conn)
    yield eng
    Base.metadata.drop_all(bind=eng)
    eng.dispose()


@pytest.fixture
def pg(pg_engine, monkeypatch):
    monkeypatch.setattr(db_session, "engine", pg_engine)
    with pg_engine.begin() as conn:  # the suite's isolation reset may have removed it (a shared database)
        ensure_platform_org(conn)
    return pg_engine


def _world(s):
    admin = make_user(s, platform_admin=True, teacher_status="approved")
    common = dict(languages=["ru"], default_language="ru", status="published", visibility="catalog",
                  enrollment_mode="open", organization_id=platform_org_id(), published_at=utcnow(), listing="listed")
    exam = make_course(s, admin, title={"ru": "ОРТ"}, template_key="ort", template_version=1, template_locked=True,
                       **common)
    lcs = [make_course(s, admin, title={"ru": f"LC {i}"}, exam_course_id=exam.id, **common) for i in range(3)]
    private = make_course(s, admin, title={"ru": "Private"}, exam_course_id=exam.id,
                          **{**common, "visibility": "private", "listing": "off"})
    return admin, exam, lcs, private


def _run(n, fn):
    barrier = threading.Barrier(n)
    errors = []

    def work(i):
        try:
            barrier.wait()
            fn(i)
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=work, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors, errors


def test_parallel_first_visits_make_one_row_per_course(pg):
    Session = sessionmaker(bind=pg, autoflush=False)
    with Session() as s:
        _admin, exam, lcs, private = _world(s)
        student = make_user(s)
        enroll(s, exam, student)
        exam_id, uid, lc_ids, private_id = exam.id, student.id, [c.id for c in lcs], private.id

    def visit(_i):
        with Session() as s:
            em.heal(s, s.get(User, uid), s.get(Course, exam_id))

    _run(8, visit)
    with Session() as s:
        got = s.execute(select(Enrollment.course_id, func.count()).where(Enrollment.user_id == uid,
                                                                         Enrollment.source == "exam")
                        .group_by(Enrollment.course_id)).all()
        assert dict(got) == {c: 1 for c in lc_ids}
        assert private_id not in dict(got)


def test_parallel_joins_and_links_never_collide(pg):
    Session = sessionmaker(bind=pg, autoflush=False)
    with Session() as s:
        admin, exam, lcs, _private = _world(s)
        new = make_course(s, admin, title={"ru": "New"}, languages=["ru"], default_language="ru",
                          status="published", visibility="catalog", enrollment_mode="open",
                          organization_id=platform_org_id(), published_at=utcnow(), listing="listed",
                          exam_course_id=exam.id)
        students = []
        for _ in range(6):
            u = make_user(s)
            enroll(s, exam, u)
            students.append(u.id)
        exam_id, new_id = exam.id, new.id

    def work(i):
        with Session() as s:
            if i % 2:
                em.ensure_course_exam_enrolments(s, s.get(Course, new_id))
            else:
                em.ensure_exam_enrolments(s, s.get(User, students[i]), s.get(Course, exam_id))
            s.commit()

    _run(6, work)
    with Session() as s:
        n = s.execute(select(func.count()).where(Enrollment.course_id == new_id, Enrollment.source == "exam",
                                                 Enrollment.state == "active")).scalar()
        assert n == len(students)


def test_leave_racing_the_course_side_insert_leaves_no_active_row(pg):
    """E1 review: the course-side INSERT reads the exam rows FOR SHARE; a student who leaves at the same moment never
    keeps an active implicit row."""
    from app.core.authz import AuthzContext, enrollment_role_resolver
    from app.lms.enrollments import service as enr_svc

    Session = sessionmaker(bind=pg, autoflush=False)
    with Session() as s:
        admin, exam, _lcs, _private = _world(s)
        new = make_course(s, admin, title={"ru": "Race"}, languages=["ru"], default_language="ru",
                          status="published", visibility="catalog", enrollment_mode="open",
                          organization_id=platform_org_id(), published_at=utcnow(), listing="listed",
                          exam_course_id=exam.id)
        students = []
        for _ in range(6):
            u = make_user(s)
            enroll(s, exam, u)
            students.append(u.id)
        exam_id, new_id = exam.id, new.id

    for _round in range(3):
        def work(i):
            with Session() as s:
                if i == 0:
                    em.ensure_course_exam_enrolments(s, s.get(Course, new_id))
                    s.commit()
                else:
                    uid = students[i]
                    user = s.get(User, uid)
                    ctx = AuthzContext(user, s, enrollment_role_resolver(s, uid))
                    exam_course = s.get(Course, exam_id)
                    if s.execute(select(Enrollment.state).where(Enrollment.course_id == exam_id,
                                                                Enrollment.user_id == uid)).scalar() == "active":
                        enr_svc.leave(s, ctx, exam_course)

        _run(len(students), work)
        with Session() as s:
            left = set(s.execute(select(Enrollment.user_id).where(Enrollment.course_id == exam_id,
                                                                  Enrollment.state == "removed")).scalars())
            stuck = s.execute(select(Enrollment.user_id).where(
                Enrollment.course_id == new_id, Enrollment.source == "exam", Enrollment.state == "active",
                Enrollment.user_id.in_(left))).scalars().all()
            assert stuck == []
            # the next round: everyone back in the exam, the race course emptied
            for e in s.execute(select(Enrollment).where(Enrollment.course_id == exam_id,
                                                        Enrollment.user_id.in_(students))).scalars():
                e.state, e.removed_at, e.removed_by_id = "active", None, None
            for e in s.execute(select(Enrollment).where(Enrollment.course_id == new_id,
                                                        Enrollment.source == "exam")).scalars():
                e.state = "removed"
            s.commit()


def _fill_sql() -> str:
    path = Path(__file__).resolve().parents[2] / "alembic" / "versions" / "0040_exam_space.py"
    spec = importlib.util.spec_from_file_location("m0040", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.FILL_SQL


def test_migration_fill_is_idempotent_and_skips_private_and_test_students(pg):
    Session = sessionmaker(bind=pg, autoflush=False)
    sql = _fill_sql()
    with pg.begin() as conn:  # settle the worlds of the tests above (the fill is global)
        conn.execute(text(sql))
    with Session() as s:
        _admin, exam, lcs, private = _world(s)
        real = make_user(s)
        enroll(s, exam, real, source="open")
        hand = make_user(s)
        enroll(s, exam, hand)
        enroll(s, lcs[0], hand, source="open")  # joined by hand: never touched
        gone = make_user(s)
        enroll(s, exam, gone, state="removed")
        tst = make_user(s)
        tst.is_test_student = True
        e = enroll(s, exam, tst)
        e.is_test_student = True
        s.commit()
        ids = dict(real=real.id, hand=hand.id, gone=gone.id, tst=tst.id)
        lc_ids, private_id, lc0 = [c.id for c in lcs], private.id, lcs[0].id
    with pg.begin() as conn:
        first = conn.execute(text(sql)).rowcount
    with pg.begin() as conn:
        second = conn.execute(text(sql)).rowcount
    assert first == 3 + 2 and second == 0  # real: 3 courses; hand: the 2 it was not in
    with Session() as s:
        rows = s.execute(select(Enrollment.user_id, Enrollment.course_id, Enrollment.source)
                         .where(Enrollment.course_id.in_(lc_ids + [private_id]),
                                Enrollment.role == "student")).all()
        by = {}
        for uid, cid, src in rows:
            by.setdefault(uid, {})[cid] = src
        assert by[ids["real"]] == {c: "exam" for c in lc_ids}
        assert by[ids["hand"]][lc0] == "open"
        assert ids["gone"] not in by and ids["tst"] not in by
        assert all(private_id not in v for v in by.values())
