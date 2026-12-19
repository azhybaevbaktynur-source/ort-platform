"""R6a rescore races on real Postgres (set LMS_PG_TEST_DATABASE_URL to an empty database); test-rescore.md 6, 8.

Real threads, one session each, services called like request handlers. Every scenario asserts: no errors (a
deadlock would surface as an exception), no hung worker, exactly one submission per enrollment, the stored submission
equal to a serial recompute from the committed attempts, and at most one rescore event per attempt."""
import copy
import hashlib
import os
import threading
from decimal import Decimal
from types import SimpleNamespace

import pytest

PG_URL = os.getenv("LMS_PG_TEST_DATABASE_URL")
if not PG_URL:
    pytest.skip("LMS_PG_TEST_DATABASE_URL not set", allow_module_level=True)

from sqlalchemy import create_engine, func, select  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

import app.models  # noqa: E402,F401
from app.core.authz import AuthzContext, enrollment_role_resolver  # noqa: E402
from app.db import session as db_session  # noqa: E402
from app.db.session import Base  # noqa: E402
from app.lms.assessments.models import Assessment  # noqa: E402
from app.lms.assignments.ids import assignment_id_for  # noqa: E402
from app.lms.attempts import grading, rescore  # noqa: E402
from app.lms.attempts.models import Attempt, AttemptItem  # noqa: E402
from app.lms.content.models import QuestionVersion  # noqa: E402
from app.lms.core import clock  # noqa: E402
from app.lms.courses.models import Course  # noqa: E402
from app.lms.grading import actions, regrade as regrade_mod, submissions as subs  # noqa: E402
from app.lms.grading.models import GradeEvent, Submission  # noqa: E402
from app.lms.grading.seeds import ORT_SUBJECT_V1_ID, PERCENT_V1_ID, ensure_system_schemes  # noqa: E402
from app.models.user import User  # noqa: E402
from tests.lms.factories import enroll, make_assessment_version, make_user  # noqa: E402
from tests.lms.grading_support import CORRECT, grading_plan, make_world, new_attempt, slot_of  # noqa: E402,F401

pytestmark = pytest.mark.usefixtures("grading_plan")

SC, ES = slot_of("sc"), slot_of("es")


@pytest.fixture(scope="module")
def pg_engine():
    e = create_engine(PG_URL, pool_size=40, max_overflow=0)
    Base.metadata.drop_all(bind=e)
    Base.metadata.create_all(bind=e)
    yield e
    Base.metadata.drop_all(bind=e)
    e.dispose()


@pytest.fixture
def pg(pg_engine, monkeypatch):
    monkeypatch.setattr(db_session, "engine", pg_engine)
    return pg_engine


@pytest.fixture
def Session(pg):
    return sessionmaker(bind=pg, autoflush=False)


@pytest.fixture
def setup_db(pg):
    s = sessionmaker(bind=pg, autoflush=False)()
    ensure_system_schemes(s)
    yield s
    s.close()


def run_parallel(fns):
    barrier = threading.Barrier(len(fns))
    out, errors = [None] * len(fns), []

    def worker(i):
        try:
            barrier.wait()
            out[i] = fns[i]()
        except Exception as e:  # noqa: BLE001
            import traceback

            errors.append((i, repr(e), traceback.format_exc()))

    ts = [threading.Thread(target=worker, args=(i,)) for i in range(len(fns))]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=120)
    assert not any(t.is_alive() for t in ts), "a worker hung (lock wait without deadlock detection?)"
    return out, errors


def _ctx(s, user_id):
    user = s.get(User, user_id)
    return AuthzContext(user, s, enrollment_role_resolver(s, user.id))


# ------------------------------------------------------------------ thread bodies (own session each)

def do_rescore(Session, w, to_id):
    def run():
        with Session() as s:
            return rescore.run(s, assessment_id=w.ids.assessment, course_id=w.ids.course, to_version_id=to_id,
                               actor_id=w.ids.teacher)
    return run


def do_finalize(Session, attempt_id):
    def run():
        with Session() as s:
            out = grading.finalize(s, attempt_id, reason="manual", now=clock.now())
            s.commit()
            return out.won
    return run


def do_score(Session, w, attempt_id, points):
    def run():
        with Session() as s:
            data = SimpleNamespace(points=Decimal(points), feedback=None, model_fields_set=set())
            grading.manual_score(s, _ctx(s, w.ids.teacher), s.get(Course, w.ids.course), attempt_id, ES, data)
            return "scored"
    return run


def do_regrade(Session, w):
    def run():
        with Session() as s:
            return regrade_mod.regrade(s, _ctx(s, w.ids.teacher), s.get(Course, w.ids.course),
                                       assignment_id_for(w.ids.assessment))
    return run


def do_void(Session, w, attempt_id):
    def run():
        with Session() as s:
            actions.void_attempt(s, _ctx(s, w.ids.teacher), s.get(Course, w.ids.course), attempt_id, "race")
            return "void"
    return run


# ------------------------------------------------------------------ world helpers

def world(db, scheme=PERCENT_V1_ID):
    w = make_world(db)
    a = db.get(Assessment, w.assessment.id)
    a.grading_scheme_version_id = scheme
    a.allowed_attempts = 10
    db.commit()
    w.ids = SimpleNamespace(teacher=w.teacher.id, course=w.course.id, assessment=w.assessment.id)
    return w


def student(db, w):
    u = make_user(db)
    enroll(db, w.course, u)
    return u


def graded(db, w, user, responses=None, no=1):
    att = new_attempt(db, w, user=user, responses=responses if responses is not None else dict(CORRECT),
                      attempt_no=no)
    grading.finalize(db, att.id, reason="manual", now=clock.now())
    db.commit()
    return att.id


def key_fix(db, w):
    """v2: the single-choice key moves from B to C (a right answer loses 2 points)."""
    q = w.questions["sc"]
    cur = db.get(QuestionVersion, q.current_version_id)
    v = QuestionVersion(question_id=q.id, version_no=cur.version_no + 1, language=cur.language, type=cur.type,
                        stem=cur.stem + " v2", data={**cur.data, "correct": "C"}, explanation=cur.explanation,
                        default_points=cur.default_points,
                        content_hash=hashlib.sha256(f"{q.id}:v2".encode()).hexdigest(), origin="edit")
    db.add(v)
    db.flush()
    q.current_version_id = v.id
    db.commit()
    snap = copy.deepcopy(w.snapshot)
    next(s for s in snap["slots"]["en"] if s["slot"] == SC)["qv"] = str(v.id)
    return make_assessment_version(db, db.get(Assessment, w.assessment.id), w.teacher, snapshot=snap).id


def check_invariants(s, w):
    """One submission per enrollment, equal to a serial recompute from the committed attempts."""
    s.expire_all()
    rows = s.execute(select(Submission).where(Submission.assessment_id == w.ids.assessment)).scalars().all()
    assert len({r.enrollment_id for r in rows}) == len(rows)
    ctx = subs.load_context(s, w.ids.assessment)
    for r in rows:
        attempts = subs.counted_attempts(s, w.ids.assessment, r.enrollment_id)
        want = subs.compute_values(s, {"state": r.state, "override_points": r.override_points}, ctx, ctx, attempts,
                                   now=clock.now())
        assert r.raw_points == want["raw_points"], (r.raw_points, want["raw_points"])
        assert r.kept_attempt_id == want["kept_attempt_id"]
        assert r.scheme_version_id == ctx.grading_scheme_version_id
    s.rollback()


def rescore_events(s, attempt_id):
    s.expire_all()
    return s.execute(select(func.count()).select_from(GradeEvent).where(
        GradeEvent.attempt_id == attempt_id, GradeEvent.reason == rescore.RESCORE_REASON)).scalar_one()


# ------------------------------------------------------------------ scenarios

def test_rescore_racing_finalize(setup_db, Session):
    db = setup_db
    w = world(db)
    others = [graded(db, w, student(db, w)) for _ in range(3)]
    u = student(db, w)
    open_id = new_attempt(db, w, user=u, responses=dict(CORRECT), attempt_no=1).id
    v2 = key_fix(db, w)
    _, errors = run_parallel([do_finalize(Session, open_id), do_rescore(Session, w, v2)])
    assert errors == []
    with Session() as s:  # a late submitter of v1 is caught by the next run (the Результаты banner)
        rescore.run(s, assessment_id=w.ids.assessment, course_id=w.ids.course, to_version_id=v2,
                    actor_id=w.ids.teacher)
    with Session() as s:
        for aid in [open_id, *others]:
            t = s.get(Attempt, aid)
            assert t.assessment_version_id == v2 and t.status == "needs_review"
            it = s.get(AttemptItem, (aid, SC))
            assert it.correctness == "incorrect"
            assert rescore_events(s, aid) == 1
        assert s.execute(select(func.count()).select_from(Submission).where(
            Submission.user_id == u.id)).scalar_one() == 1
        check_invariants(s, w)


def test_two_parallel_runs(setup_db, Session):
    db = setup_db
    w = world(db)
    ids = [graded(db, w, student(db, w)) for _ in range(8)]
    v2 = key_fix(db, w)
    outs, errors = run_parallel([do_rescore(Session, w, v2), do_rescore(Session, w, v2)])
    assert errors == []
    assert sum(o.rescored for o in outs) == len(ids)
    with Session() as s:
        for aid in ids:
            assert s.get(Attempt, aid).assessment_version_id == v2
            assert rescore_events(s, aid) == 1
        check_invariants(s, w)


def test_rescore_racing_manual_score(setup_db, Session):
    db = setup_db
    w = world(db)
    ids = [graded(db, w, student(db, w)) for _ in range(4)]
    v2 = key_fix(db, w)
    _, errors = run_parallel([do_score(Session, w, ids[0], "7"), do_rescore(Session, w, v2)])
    assert errors == []
    with Session() as s:
        it = s.get(AttemptItem, (ids[0], ES))
        assert it.manual_score == Decimal("7.00")
        t = s.get(Attempt, ids[0])
        assert t.assessment_version_id == v2 and t.status == "graded"
        # 2 + 4 + 1 + 1 + 2 + 2 right answers minus the moved key (2) + the manual essay score 7
        assert t.raw_score == Decimal("17.00")
        check_invariants(s, w)


def test_rescore_racing_regrade(setup_db, Session):
    db = setup_db
    w = world(db)
    ids = [graded(db, w, student(db, w)) for _ in range(6)]
    v2 = key_fix(db, w)
    a = db.get(Assessment, w.assessment.id)
    a.grading_scheme_version_id = ORT_SUBJECT_V1_ID
    a.grading_changed_at = clock.now()
    db.commit()
    _, errors = run_parallel([do_regrade(Session, w), do_rescore(Session, w, v2)])
    assert errors == []
    with Session() as s:  # a submission regraded before its attempt moved is stale again: finish it
        regrade_mod.regrade(s, _ctx(s, w.ids.teacher), s.get(Course, w.ids.course),
                            assignment_id_for(w.ids.assessment))
    with Session() as s:
        for aid in ids:
            t = s.get(Attempt, aid)
            assert t.assessment_version_id == v2
            sub = s.execute(select(Submission).where(Submission.kept_attempt_id == aid)).scalar_one()
            assert sub.scheme_version_id == ORT_SUBJECT_V1_ID and sub.raw_points == t.raw_score
        check_invariants(s, w)


def test_rescore_racing_void(setup_db, Session):
    db = setup_db
    w = world(db)
    ids = [graded(db, w, student(db, w)) for _ in range(4)]
    v2 = key_fix(db, w)
    _, errors = run_parallel([do_void(Session, w, ids[0]), do_rescore(Session, w, v2)])
    assert errors == []
    with Session() as s:
        t = s.get(Attempt, ids[0])
        assert t.status == "void"
        # void first: untouched and no rescore event; rescore first: moved once, then voided
        assert rescore_events(s, ids[0]) == (1 if t.assessment_version_id == v2 else 0)
        for aid in ids[1:]:
            assert s.get(Attempt, aid).assessment_version_id == v2 and rescore_events(s, aid) == 1
        check_invariants(s, w)
