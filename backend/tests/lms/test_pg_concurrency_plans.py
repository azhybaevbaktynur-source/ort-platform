"""Diagnostic slice D3 on real Postgres (DIAGNOSTIC_ONBOARDING_DESIGN C.9): two finalizes of one student at the same
time. Each transaction marks its own attempt final and runs the final-attempt hooks (as `grading.finalize` does);
the plan row is created once (`ON CONFLICT DO NOTHING`), locked `FOR UPDATE`, and neither transaction fails. The
second one waits for the first and is debounced (it marks the plan stale); the next read rebuilds it with both
attempts' answers."""
from __future__ import annotations

import threading

import pytest
from sqlalchemy import func, select, update

from app.core.config import settings
from app.db import session as db_session
from app.db.session import SessionLocal
from app.lms.attempts import hooks
from app.lms.attempts.models import Attempt
from app.lms.plans import service as plan_svc
from app.lms.plans.models import StudyPlan, TopicEstimate
from tests.lms.gradebook_support import no_scored_hooks  # noqa: F401
from tests.lms.s3_support import db  # noqa: F401
from tests.lms.test_plan_d3 import answers, student, world

pytestmark = [
    pytest.mark.usefixtures("no_scored_hooks"),
    pytest.mark.skipif(db_session.engine.dialect.name != "postgresql", reason="needs PostgreSQL"),
]


def test_two_concurrent_finalizes_of_one_student(db, monkeypatch):
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "on")
    w = world(db)
    s = student(db, w)
    q = w.q["math_1.t1"]
    ids_ = [answers(db, w.check, w.cv, s, [(q, "incorrect")] * 2, status="in_progress").id,
            answers(db, w.practice, w.pv, s, [(q, "incorrect")] * 2, status="in_progress").id]
    exam_id, uid = w.exam.id, s.id
    barrier = threading.Barrier(2)
    errors: list = []

    def worker(attempt_id):
        sess = SessionLocal()
        try:
            barrier.wait()
            sess.execute(update(Attempt).where(Attempt.id == attempt_id).values(status="graded"))
            att = sess.get(Attempt, attempt_id, populate_existing=True)
            hooks.run_scored_hooks(sess, att)
            sess.commit()
        except Exception:  # pragma: no cover
            sess.rollback()
            import traceback
            errors.append(traceback.format_exc())
        finally:
            sess.close()

    threads = [threading.Thread(target=worker, args=(a,)) for a in ids_]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors, errors
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(StudyPlan).where(StudyPlan.user_id == uid)) == 1
    exam = db.get(type(w.exam), exam_id)
    plan_svc.ensure_fresh(db, uid, exam)  # a stale plan (the debounced second finalize) is rebuilt on read
    db.commit()
    db.expire_all()
    e = db.execute(select(TopicEstimate).where(TopicEstimate.user_id == uid)).scalar_one()
    assert e.n_answers == 4 and e.n_ext == 2  # both attempts: the lesson check and the practice set
