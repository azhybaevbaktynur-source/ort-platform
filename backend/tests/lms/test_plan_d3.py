"""Diagnostic slice D3 with the database (DIAGNOSTIC_ONBOARDING_DESIGN C.5, C.6, C.9; Part D row D3): the refresh
(estimates, marks, primary links only), the final-attempt hook (every source, practice included), module done, the
debounce, idempotency, `diagnostic_state`, retake rules, measured minutes, `GET/PUT /courses/{exam}/plan`, the staff
read, isolation between students, privacy and the rebuild script. Every topic and question is synthetic (C.8)."""
from __future__ import annotations

import importlib.util
import itertools
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.core.config import settings
from app.core.route_inventory import ROUTE_POLICIES
from app.lms.access.models import PlatformSetting
from app.lms.attempts import hooks
from app.lms.attempts.models import AttemptItem
from app.lms.content.models import QuestionVersion
from app.lms.core import clock
from app.lms.core.models import utcnow
from app.lms.modules.models import ModuleProgress
from app.lms.plans import gate, ids
from app.lms.plans import service as plan_svc
from app.lms.plans.models import StudyPlan, StudyPlanModule, TopicEstimate
from app.lms.statistics.models import AssessmentVersionStats
from app.lms.taxonomy.models import ModuleItemTopic, ModuleTopic
from app.lms.taxonomy.profiles.ort import ORT_PROFILE
from tests.lms.diag_fixtures import make_diagnostic_set, make_topics
from tests.lms.factories import (
    enroll, make_assessment, make_assessment_version, make_attempt, make_bank, make_course, make_question, make_user,
)
from tests.lms.gradebook_support import no_scored_hooks  # noqa: F401
from tests.lms.modules_support import add_prerequisite, make_item, make_module, make_page
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401

pytestmark = pytest.mark.usefixtures("no_scored_hooks", "clean_rate_limits")

PLAN = "/courses/{}/plan"
STAFF = "/courses/{}/people/{}/plan"
_NO = itertools.count(1)


@pytest.fixture
def diag_on(monkeypatch):
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "on")


class W:
    pass


def world(db, *, parts=None):
    w = W()
    w.owner = make_user(db, teacher_status="approved")
    w.exam = make_course(db, w.owner, status="published", template_key="ort", template_version=1,
                         template_locked=True, template_settings={"language": "ru"}, default_language="ru",
                         languages=["ru"], published_at=utcnow())
    w.lesson = w.exam  # one course per exam (slice 3): the lessons and the checks live in the exam course itself
    topics = make_topics(db, ORT_PROFILE, parts or {"math_1": 2, "math_2": 1, "analogies": 1, "reading": 1,
                                                    "grammar": 1})
    w.t = {x.key: x for x in topics}
    w.topics = topics
    bank = make_bank(db, w.lesson, w.owner)
    w.q = {k: make_question(db, bank, w.owner, language="ru", section=t.part_key, topic=k, topic_id=t.id,
                            stem=f"Placeholder {k}") for k, t in w.t.items()}
    w.untagged = make_question(db, bank, w.owner, language="ru", section="math_1", stem="Placeholder untagged")
    w.check = make_assessment(db, w.lesson, w.owner, placement="lesson", languages=["ru"])
    w.cv = make_assessment_version(db, w.check, w.owner)
    w.practice = make_assessment(db, w.lesson, w.owner, is_practice=True, languages=["ru"])
    w.pv = make_assessment_version(db, w.practice, w.owner)
    # m1 teaches math_1.t1 (primary) and mentions math_1.t2 (secondary); its first lesson on t1 is p2
    w.m1 = make_module(db, w.lesson, w.owner, subject="math")
    w.m2 = make_module(db, w.lesson, w.owner, subject="math")          # math_1.t2 primary
    w.msec = make_module(db, w.lesson, w.owner, subject="general")     # strategy: secondary links only
    db.add_all([ModuleTopic(module_id=w.m1.id, topic_id=w.t["math_1.t1"].id, role="primary"),
                ModuleTopic(module_id=w.m1.id, topic_id=w.t["math_1.t2"].id, role="secondary"),
                ModuleTopic(module_id=w.m2.id, topic_id=w.t["math_1.t2"].id, role="primary"),
                ModuleTopic(module_id=w.msec.id, topic_id=w.t["math_1.t1"].id, role="secondary")])
    w.p1 = make_item(db, w.m1, make_page(db, w.lesson, w.owner, language="ru"))
    w.p2 = make_item(db, w.m1, make_page(db, w.lesson, w.owner, language="ru"))
    w.ps = make_item(db, w.msec, make_page(db, w.lesson, w.owner, language="ru"))
    db.add_all([ModuleItemTopic(item_id=w.p1.id, topic_id=w.t["math_1.t1"].id, role="secondary"),
                ModuleItemTopic(item_id=w.p2.id, topic_id=w.t["math_1.t1"].id, role="primary"),
                ModuleItemTopic(item_id=w.ps.id, topic_id=w.t["math_1.t1"].id, role="primary")])
    db.commit()
    return w


def student(db, w, **kw):
    u = make_user(db, **kw)
    enroll(db, w.exam, u)
    return u


def enr(db, course, user):
    from app.lms.enrollments.models import Enrollment

    return db.execute(select(Enrollment).where(Enrollment.course_id == course.id,
                                               Enrollment.user_id == user.id)).scalar_one()


def answers(db, assessment, version, user, pairs, *, days_ago=0, status="graded", is_preview=False):
    """A final attempt of `user` with one item per (question, correctness)."""
    qv0 = db.get(QuestionVersion, pairs[0][0].current_version_id)
    from app.lms.courses.models import Course

    course = db.get(Course, assessment.course_id)
    at = clock.now() - timedelta(days=days_ago)
    att = make_attempt(db, assessment, version, user, enrollment=enr(db, course, user), items=len(pairs),
                       question_version=qv0, status=status, submitted_at=at, raw_score=Decimal(0),
                       attempt_no=None if is_preview else next(_NO), is_preview=is_preview,
                       is_practice=bool(assessment.is_practice))
    for pos, (q, c) in enumerate(pairs, start=1):
        it = db.get(AttemptItem, (att.id, pos))
        it.question_version_id = q.current_version_id
        it.correctness, it.answered_at = c, (at if c is not None else None)
    db.commit()
    return att


def est_rows(db, user, exam):
    db.expire_all()
    return {r.topic_id: r for r in db.execute(select(TopicEstimate).where(
        TopicEstimate.user_id == user.id, TopicEstimate.course_id == exam.id)).scalars()}


def marks(db, user, exam):
    db.expire_all()
    return {r.module_id: r for r in db.execute(select(StudyPlanModule).where(
        StudyPlanModule.user_id == user.id, StudyPlanModule.course_id == exam.id)).scalars()}


def plan_row(db, user, exam):
    db.expire_all()
    return db.get(StudyPlan, (user.id, exam.id))


def refresh(db, user, exam, **kw):
    out = plan_svc.refresh(db, user.id, exam, **kw)
    db.commit()
    return out


# ------------------------------------------------------------------ routes

def test_routes_are_declared():
    assert ROUTE_POLICIES[("GET", "/api/v1/courses/{course_id}/plan")] == "course:course.read"
    assert ROUTE_POLICIES[("PUT", "/api/v1/courses/{course_id}/plan")] == "course:course.read"
    assert ROUTE_POLICIES[("GET", "/api/v1/courses/{course_id}/people/{user_id}/plan")] == "course:attempt.read_all"


def test_the_final_hook_is_registered():
    assert plan_svc.on_attempt_final in hooks.ATTEMPT_FINAL_HOOKS


# ------------------------------------------------------------------ refresh: estimates and marks

def test_refresh_builds_estimates_and_marks_from_primary_links_only(db):
    w = world(db)
    s = student(db, w)
    t1, t2 = w.t["math_1.t1"], w.t["math_1.t2"]
    answers(db, w.check, w.cv, s, [(w.q["math_1.t1"], "incorrect")] * 4 + [(w.untagged, "correct")])
    answers(db, w.practice, w.pv, s, [(w.q["math_1.t2"], "correct")] * 3 + [(w.q["math_1.t2"], "partial")])
    assert refresh(db, s, w.exam) is True
    e = est_rows(db, s, w.exam)
    assert set(e) == {t1.id, t2.id}  # the untagged answer feeds no topic
    assert e[t1.id].n_answers == 4 and e[t1.id].n_ext == 0 and float(e[t1.id].w_total) == pytest.approx(2.0)
    assert e[t1.id].band == "weak"
    assert e[t2.id].n_ext == 4 and float(e[t2.id].w_correct) == pytest.approx(0.8 * 3.5)
    m = marks(db, s, w.exam)
    assert m[w.m1.id].mark == "start_here" and m[w.m1.id].reason["first_item_id"] == str(w.p2.id)  # primary lesson
    assert m[w.m1.id].reason["weak"] == [str(t1.id)]
    # the strategy module only mentions the weak topic: never start_here, never pointing at a lesson
    assert m[w.msec.id].mark == "normal" and "first_item_id" not in m[w.msec.id].reason
    assert m[w.m1.id].position < m[w.msec.id].position
    p = plan_row(db, s, w.exam)
    assert p.built_at is not None and p.diagnostic_state == "none" and p.needed_minutes > 0


def test_preview_pending_blank_and_hidden_results_never_count(db):
    w = world(db)
    s = student(db, w)
    answers(db, w.check, w.cv, s, [(w.q["math_1.t1"], "incorrect")] * 3, is_preview=True)
    answers(db, w.check, w.cv, s, [(w.q["math_1.t1"], "pending"), (w.q["math_1.t1"], "unanswered")])
    hidden = make_assessment(db, w.lesson, w.owner, results_policy="never", languages=["ru"])
    hv = make_assessment_version(db, hidden, w.owner)
    answers(db, hidden, hv, s, [(w.q["math_1.t1"], "incorrect")] * 3)
    refresh(db, s, w.exam)
    assert est_rows(db, s, w.exam) == {}


def test_answers_older_than_270_days_are_dropped_and_their_row_removed(db):
    w = world(db)
    s = student(db, w)
    answers(db, w.check, w.cv, s, [(w.q["math_1.t1"], "correct")] * 2, days_ago=100)
    refresh(db, s, w.exam)
    assert len(est_rows(db, s, w.exam)) == 1
    refresh(db, s, w.exam, now=clock.now() + timedelta(days=200), force=True)
    assert est_rows(db, s, w.exam) == {}


def test_refresh_is_idempotent(db):
    w = world(db)
    s = student(db, w)
    answers(db, w.check, w.cv, s, [(w.q["math_1.t1"], "incorrect")] * 2)
    refresh(db, s, w.exam, force=True)
    first = ({k: (v.band, v.w_total, v.n_answers, v.p) for k, v in est_rows(db, s, w.exam).items()},
             {k: (v.mark, v.position, v.reason) for k, v in marks(db, s, w.exam).items()})
    refresh(db, s, w.exam, force=True)
    again = ({k: (v.band, v.w_total, v.n_answers, v.p) for k, v in est_rows(db, s, w.exam).items()},
             {k: (v.mark, v.position, v.reason) for k, v in marks(db, s, w.exam).items()})
    assert first == again and len(first[1]) == 3


def test_debounce_marks_stale_and_the_next_read_or_late_event_rebuilds(db):
    w = world(db)
    s = student(db, w)
    now = clock.now()
    assert refresh(db, s, w.exam, now=now) is True
    answers(db, w.check, w.cv, s, [(w.q["math_1.t1"], "incorrect")] * 2)
    assert refresh(db, s, w.exam, now=now + timedelta(seconds=10)) is False   # debounced
    assert plan_row(db, s, w.exam).built_at is None and est_rows(db, s, w.exam) == {}
    assert refresh(db, s, w.exam, now=now + timedelta(seconds=20)) is False   # still inside the window
    assert plan_svc.ensure_fresh(db, s.id, w.exam) is True                    # the read rebuilds once
    db.commit()
    assert len(est_rows(db, s, w.exam)) == 1 and plan_row(db, s, w.exam).built_at is not None
    assert plan_svc.ensure_fresh(db, s.id, w.exam) is False
    assert refresh(db, s, w.exam, now=clock.now() + timedelta(seconds=ids.DEBOUNCE_S + 1)) is True


def test_two_students_two_exam_languages_are_independent(db):
    w = world(db)
    a, b = student(db, w), student(db, w)
    ky = make_course(db, w.owner, status="published", template_key="ort", template_version=1, template_locked=True,
                     template_settings={"language": "ky"}, default_language="ky", languages=["ky"])
    enroll(db, ky, a)
    answers(db, w.check, w.cv, b, [(w.q["math_1.t1"], "incorrect")] * 2)
    refresh(db, a, w.exam)
    refresh(db, b, w.exam)
    refresh(db, a, ky)
    assert est_rows(db, a, w.exam) == {} and est_rows(db, a, ky) == {} and len(est_rows(db, b, w.exam)) == 1
    assert {r.module_id for r in marks(db, a, ky).values()} == set()  # the ky exam has no lesson course here


# ------------------------------------------------------------------ hooks

def test_the_final_hook_refreshes_for_every_source_practice_included(db, diag_on):
    w = world(db)
    s = student(db, w)
    att = answers(db, w.practice, w.pv, s, [(w.q["math_1.t2"], "correct")] * 2)
    hooks.run_scored_hooks(db, att)  # practice: no scored hook, but the final hook runs
    db.commit()
    assert est_rows(db, s, w.exam)[w.t["math_1.t2"].id].n_ext == 2
    blocks = make_diagnostic_set(db, w.exam, w.owner, w.topics)
    diag = blocks["math_1"]
    att = answers(db, diag, db.get(type(w.cv), diag.published_version_id), s,
                  [(w.q["math_1.t1"], "incorrect")] * 2)
    db.get(StudyPlan, (s.id, w.exam.id)).updated_at = clock.now() - timedelta(minutes=5)  # past the debounce
    db.commit()
    hooks.run_scored_hooks(db, att)
    db.commit()
    e = est_rows(db, s, w.exam)[w.t["math_1.t1"].id]
    assert e.n_diag == 2 and e.band == "weak"
    assert plan_row(db, s, w.exam).diagnostic_state == "partial"


def test_the_hook_skips_previews_flag_off_and_other_users(db, monkeypatch):
    w = world(db)
    s, other = student(db, w), student(db, w)
    att = answers(db, w.check, w.cv, s, [(w.q["math_1.t1"], "incorrect")] * 2)
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "off")
    hooks.run_scored_hooks(db, att)
    db.commit()
    assert plan_row(db, s, w.exam) is None
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "allowlist")
    db.add(PlatformSetting(key=gate.ALLOWLIST_KEY, value={"user_ids": [other.id]}))
    db.commit()
    hooks.run_scored_hooks(db, att)
    db.commit()
    assert plan_row(db, s, w.exam) is None
    prev = answers(db, w.check, w.cv, other, [(w.q["math_1.t1"], "incorrect")] * 2, is_preview=True)
    hooks.run_scored_hooks(db, prev)
    db.commit()
    assert plan_row(db, other, w.exam) is None
    real = answers(db, w.check, w.cv, other, [(w.q["math_1.t1"], "incorrect")] * 2)
    hooks.run_scored_hooks(db, real)
    db.commit()
    assert plan_row(db, other, w.exam) is not None


def test_a_teacher_course_without_a_profile_gets_no_plan(db, diag_on):
    owner = make_user(db, teacher_status="approved")
    course = make_course(db, owner, status="published")
    s = make_user(db)
    enroll(db, course, s)
    bank = make_bank(db, course, owner)
    q = make_question(db, bank, owner)
    a = make_assessment(db, course, owner)
    v = make_assessment_version(db, a, owner)
    att = answers(db, a, v, s, [(q, "correct")])
    hooks.run_scored_hooks(db, att)
    db.commit()
    assert db.scalar(select(func.count()).select_from(StudyPlan).where(StudyPlan.user_id == s.id)) == 0


def test_a_hook_failure_never_fails_the_event(db, diag_on, monkeypatch):
    w = world(db)
    s = student(db, w)
    att = answers(db, w.check, w.cv, s, [(w.q["math_1.t1"], "incorrect")] * 2)

    def boom(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(plan_svc, "_build", boom)
    hooks.run_scored_hooks(db, att)  # no exception
    db.commit()
    assert plan_row(db, s, w.exam) is None  # the savepoint rolled back


def test_a_module_done_refreshes_the_plan(db, diag_on):
    from app.lms.modules import evaluator

    w = world(db)
    s = student(db, w)
    from app.lms.modules.models import ItemCompletionRequirement
    from tests.lms.modules_support import record_fact

    db.add(ItemCompletionRequirement(item_id=w.p1.id, type="view"))
    db.commit()
    record_fact(db, enr(db, w.lesson, s), w.p1, "viewed")
    from app.lms.courses.models import Course

    evaluator.evaluate(db, db.get(Course, w.lesson.id), enr(db, w.lesson, s).id, clock.now())
    db.commit()
    assert db.scalar(select(func.count()).select_from(ModuleProgress).where(
        ModuleProgress.module_id == w.m1.id, ModuleProgress.state == "completed")) == 1
    assert plan_row(db, s, w.exam) is not None and plan_row(db, s, w.exam).built_at is not None


# ------------------------------------------------------------------ diagnostic state, retakes, minutes

def _done_block(db, w, s, block, *, days_ago=0, correct="correct"):
    q = w.q[w.topics[0].key]
    return answers(db, block, db.get(type(w.cv), block.published_version_id), s, [(q, correct)] * 2,
                   days_ago=days_ago)


def test_diagnostic_state_partial_then_done_and_skipped_kept(db):
    w = world(db)
    s = student(db, w)
    blocks = make_diagnostic_set(db, w.exam, w.owner, w.topics)
    refresh(db, s, w.exam)
    assert plan_row(db, s, w.exam).diagnostic_state == "none" and plan_row(db, s, w.exam).diagnostic_form == 1
    row = plan_row(db, s, w.exam)
    row.diagnostic_skipped_at = clock.now()  # D2's skip
    db.commit()
    refresh(db, s, w.exam, force=True)
    assert plan_row(db, s, w.exam).diagnostic_state == "skipped"
    _done_block(db, w, s, blocks["math_1"])
    refresh(db, s, w.exam, force=True)
    assert plan_row(db, s, w.exam).diagnostic_state == "partial"
    out = plan_svc.read_plan(db, w.exam, s.id)
    assert out.diagnostic.next_part == "math_2" and [b.status for b in out.diagnostic.blocks][:2] == [
        "done", "not_started"]
    assert out.parts[0].diag.answered == 2 and out.parts[1].diag.answered == 0
    for part in ("math_2", "analogies", "reading", "grammar"):
        _done_block(db, w, s, blocks[part])
    refresh(db, s, w.exam, force=True)
    assert plan_row(db, s, w.exam).diagnostic_state == "done"
    out = plan_svc.read_plan(db, w.exam, s.id)
    assert out.diagnostic.next_part is None and out.diagnostic.remaining_minutes == 0
    assert out.diagnostic.retake_allowed is False  # one form: never


def test_retake_needs_a_second_form_and_30_days_or_half_the_plan(db):
    w = world(db)
    s = student(db, w)
    f1 = make_diagnostic_set(db, w.exam, w.owner, w.topics, form=1)
    make_diagnostic_set(db, w.exam, w.owner, w.topics, form=2)
    for block in f1.values():
        _done_block(db, w, s, block, days_ago=5)
    refresh(db, s, w.exam)
    assert plan_svc.read_plan(db, w.exam, s.id).diagnostic.retake_allowed is False  # 5 days, plan 0 % done
    e = enr(db, w.lesson, s)
    for m in (w.m1, w.m2, w.msec):  # all three plan modules completed
        db.add(ModuleProgress(enrollment_id=e.id, module_id=m.id, state="completed", evaluated_rules_version=1,
                              evaluated_at=clock.now()))
    db.commit()
    assert plan_svc.read_plan(db, w.exam, s.id).diagnostic.retake_allowed is True
    later = clock.now() + timedelta(days=ids.DIAG_RETAKE_DAYS)
    db.execute(ModuleProgress.__table__.delete())
    db.commit()
    assert plan_svc.read_plan(db, w.exam, s.id, now=later).diagnostic.retake_allowed is True


def test_block_minutes_estimate_then_measured(db):
    w = world(db)
    s = student(db, w)
    blocks = make_diagnostic_set(db, w.exam, w.owner, w.topics)
    import hashlib
    import uuid

    from app.lms.assessments.models import AssessmentVersion

    for b in blocks.values():  # a new published version with 14 items (versions are immutable)
        b.last_version_no += 1
        v = AssessmentVersion(assessment_id=b.id, kind="published", version_no=b.last_version_no,
                              snapshot={"schema": 1, "languages": ["ru"], "sections": [], "slots": {}},
                              content_hash=hashlib.sha256(uuid.uuid4().bytes).hexdigest(), draft_rev=b.draft_rev,
                              item_count=14, points_possible=Decimal(14), created_by_id=w.owner.id)
        db.add(v)
        db.flush()
        b.published_version_id = v.id
    db.commit()
    refresh(db, s, w.exam)
    out = plan_svc.read_plan(db, w.exam, s.id)
    m1 = out.diagnostic.blocks[0]
    assert (m1.part, m1.items, m1.minutes, m1.minutes_source) == ("math_1", 14, 21, "estimate")  # 14 x 90 s
    db.add(AssessmentVersionStats(assessment_version_id=blocks["math_1"].published_version_id,
                                  assessment_id=blocks["math_1"].id, course_id=w.exam.id, attempts_counted=50,
                                  median_seconds=901))
    db.commit()
    m1 = plan_svc.read_plan(db, w.exam, s.id).diagnostic.blocks[0]
    assert (m1.minutes, m1.minutes_source) == (16, "measured")


# ------------------------------------------------------------------ the API

async def test_get_plan_gate_membership_and_lazy_build(db, api, monkeypatch):
    w = world(db)
    s = student(db, w)
    outsider = make_user(db)
    assert (await api.call(s, "GET", PLAN.format(w.exam.id))).status_code == 404  # flag allowlist, empty
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "on")
    assert (await api.call(outsider, "GET", PLAN.format(w.exam.id))).status_code == 403
    plain = make_course(db, w.owner, status="published", default_language="ru", languages=["ru"], published_at=utcnow())
    enroll(db, plain, s)
    r = await api.call(s, "GET", PLAN.format(plain.id))  # a course without the exam-prep template has no plan
    assert r.status_code == 404 and r.json()["error"]["code"] == "plan_not_available"
    answers(db, w.check, w.cv, s, [(w.q["math_1.t1"], "incorrect")] * 4)  # 4 lesson-check answers: n_eff 2
    r = await api.call(s, "GET", PLAN.format(w.exam.id), params={"lang": "en"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["built_at"] is not None and len(body["modules"]) == 3
    assert [p["key"] for p in body["parts"]] == list(ORT_PROFILE.part_keys)
    topic = next(t for t in body["topics"] if t["topic_id"] == str(w.t["math_1.t1"].id))
    assert topic["band"] == "weak" and topic["title"] == "Topic math_1.t1" and topic["dots"] == 4
    assert body["parts"][0]["band"] == "weak"
    assert body["diagnostic"]["state"] == "none" and body["diagnostic"]["blocks"] == []


async def test_put_plan_validates_sets_and_rebuilds(db, api, diag_on):
    w = world(db)
    s = student(db, w)
    url = PLAN.format(w.exam.id)
    r = await api.call(s, "PUT", url, json={"exam_date": str(date.today() - timedelta(days=3))})
    assert r.status_code == 422 and r.json()["error"]["code"] == "exam_date_past"
    assert (await api.call(s, "PUT", url, json={"weekly_minutes": 10})).status_code == 422
    assert (await api.call(s, "PUT", url, json={"weekly_minutes": 3000})).status_code == 422
    assert (await api.call(s, "PUT", url, json={"other": 1})).status_code == 422
    exam_date = str(date.today() + timedelta(days=60))
    r = await api.call(s, "PUT", url, json={"exam_date": exam_date, "weekly_minutes": 300})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["exam_date"] == exam_date and body["weekly_minutes"] == 300 and body["fits"] is not None
    assert body["available_minutes"] > 0 and body["weeks_left"] in (8, 9) and body["weekly_minutes_assumed"] is False
    r = await api.call(s, "PUT", url, json={"overrides": [{"module_id": str(w.m2.id), "mark": "known"}]})
    assert r.status_code == 200
    m = {x["module_id"]: x for x in r.json()["modules"]}
    assert m[str(w.m2.id)]["mark"] == "known" and m[str(w.m2.id)]["overridden"] is True
    # the builder never changes an overridden row, even with new evidence
    answers(db, w.check, w.cv, s, [(w.q["math_1.t2"], "incorrect")] * 4)
    refresh(db, s, w.exam, force=True)
    assert marks(db, s, w.exam)[w.m2.id].mark == "known"
    r = await api.call(s, "PUT", url, json={"overrides": [{"module_id": str(w.m2.id), "mark": "normal"}]})
    assert {x["module_id"]: x["mark"] for x in r.json()["modules"]}[str(w.m2.id)] == "normal"
    other = make_module(db, w.exam, w.owner, published=False)
    r = await api.call(s, "PUT", url, json={"overrides": [{"module_id": str(other.id), "mark": "known"}]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "module_not_in_plan"
    r = await api.call(s, "PUT", url, json={"exam_date": None})
    assert r.json()["exam_date"] is None and r.json()["fits"] is None and r.json()["weekly_minutes"] == 300


async def test_staff_read_and_isolation(db, api, diag_on):
    w = world(db)
    a, b = student(db, w), student(db, w)
    teacher = w.owner  # the course owner's teacher enrolment
    answers(db, w.check, w.cv, b, [(w.q["math_1.t1"], "incorrect")] * 4)
    refresh(db, b, w.exam)
    body_a = (await api.call(a, "GET", PLAN.format(w.exam.id))).json()
    assert all(t["n_answers"] == 0 for t in body_a["topics"])  # A never reads B's answers
    assert all(m["mark"] == "normal" for m in body_a["modules"])
    assert (await api.call(a, "GET", STAFF.format(w.exam.id, b.id))).status_code in (403, 404)
    r = await api.call(teacher, "GET", STAFF.format(w.exam.id, b.id))
    assert r.status_code == 200, r.text
    assert next(t for t in r.json()["topics"] if t["topic_id"] == str(w.t["math_1.t1"].id))["band"] == "weak"
    outsider = make_user(db)
    r = await api.call(teacher, "GET", STAFF.format(w.exam.id, outsider.id))
    assert r.status_code == 404 and r.json()["error"]["code"] == "student_not_found"
    # the staff read never builds a plan
    c = student(db, w)
    r = await api.call(teacher, "GET", STAFF.format(w.exam.id, c.id))
    assert r.status_code == 200 and r.json()["built_at"] is None and plan_row(db, c, w.exam) is None


# ------------------------------------------------------------------ privacy and the rebuild script

def test_a_built_plan_is_exported_and_deleted_with_the_account(db):
    from app.lms.privacy import anonymize, export

    w = world(db)
    s = student(db, w)
    answers(db, w.check, w.cv, s, [(w.q["math_1.t1"], "incorrect")] * 2)
    refresh(db, s, w.exam)
    sections = {x.name: x for x in export.sections()}
    assert len(list(export._rows(sections["topic_estimates"], s.id))) == 1
    assert len(list(export._rows(sections["study_plan_modules"], s.id))) == 3
    assert len(list(export._rows(sections["study_plans"], s.id))) == 1
    anonymize._scrub_enrollments(db, s.id, w.owner.id, clock.now())
    db.commit()
    for model in (StudyPlan, StudyPlanModule, TopicEstimate):
        assert db.scalar(select(func.count()).select_from(model).where(model.user_id == s.id)) == 0


def _script():
    path = Path(__file__).resolve().parents[3] / "scripts" / "rebuild_plans.py"
    spec = importlib.util.spec_from_file_location("rebuild_plans", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_rebuild_script_dry_run_by_default_then_apply(db):
    w = world(db)
    s = student(db, w)
    refresh(db, s, w.exam)
    answers(db, w.check, w.cv, s, [(w.q["math_1.t1"], "incorrect")] * 2)
    rb = _script()
    report = rb.run(db, course_id=None, user_id=None, apply=False, limit=100)
    db.rollback()
    assert report["plans"] == 1 and report["applied"] is False and report["changed"] == 1
    assert est_rows(db, s, w.exam) == {}
    report = rb.run(db, course_id=w.exam.id, user_id=None, apply=True, limit=100)
    assert report["applied"] is True and len(est_rows(db, s, w.exam)) == 1
