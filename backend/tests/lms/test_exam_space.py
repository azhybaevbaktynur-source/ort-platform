"""«Сегодня»: `GET /courses/{exam}/space` (docs/phases/EXAM_SPACE_DESIGN.md B.2, B.4, B.5, C.2; owner answers of
2026-12-07: Q3 free_next, Q4 forecast, Q5 parts, Q8 the per-user flag). Slice E1.

The flag (off / allowlist / on) with the admin's allow-list and `GET /me/bootstrap`'s `features.exam_space`; course.read
from the DB; the shape; «Далее» (lesson, pro + free_next, mock, resume, open_path); the mock card; the parts (math split
by question type, `general` ignored, unrated accuracy, Pro lessons in the total); the usable-mock rules of the
forecast; isolation between students; the logged membership fallback (no write in the normal case)."""
from __future__ import annotations

import logging
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import event, select

from app.core.config import settings
from app.core.route_inventory import ROUTE_POLICIES
from app.db import session as db_session
from app.lms.assignments.sync import mirror_from_assessment
from app.lms.attempts.models import AttemptItem
from app.lms.audit.models import AdminAuditLog
from app.lms.content.models import QuestionVersion
from app.lms.core import clock
from app.lms.core.models import utcnow
from app.lms.courses.models import Course
from app.lms.enrollments.models import Enrollment
from app.lms.exam_prep.space_schemas import EXAM_SPACE_KEYS
from app.lms.grading.schemes import get_version_data
from app.lms.grading.seeds import ORT_MAIN_V1_ID
from app.lms.organizations.defaults import ensure_platform_org
from app.lms.organizations.ids import platform_org_id
from app.lms.student_view.allowlist import TEST_STUDENT_ROUTES
from app.lms.taxonomy.profiles.ort import ORT_PROFILE
from tests.lms.access_support import give_pass
from tests.lms.factories import (
    enroll, make_assessment, make_assessment_version, make_attempt, make_attempt_section, make_bank, make_course,
    make_item, make_question, make_section, make_user,
)
from tests.lms.gradebook_support import grade_row, graded_assessment, no_scored_hooks, publish  # noqa: F401
from tests.lms.modules_support import make_item as module_item, make_module, make_page, record_fact
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401

PART_KEYS = ORT_PROFILE.part_keys  # G1: the ORT profile's parts (== ORT_MAIN_SECTIONS keys)
part_of = ORT_PROFILE.part_of_answer

pytestmark = pytest.mark.usefixtures("no_scored_hooks")

P = "/courses/{}/space"


@pytest.fixture
def flag_on(monkeypatch):
    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "on")


class W:
    pass


def world(db, *, lesson=True):
    ensure_platform_org(db.connection())
    db.commit()
    w = W()
    w.admin = make_user(db, platform_admin=True, teacher_status="approved", display_name="Admin")
    w.exam = make_course(
        db, w.admin, title={"ru": "ОРТ (рус)"}, languages=["ru"], default_language="ru", status="published",
        visibility="catalog", enrollment_mode="open", organization_id=platform_org_id(), template_key="ort",
        template_version=1, template_locked=True, published_at=utcnow(), listing="listed")
    w.lc = None
    if lesson:
        w.lc = make_course(db, w.admin, title={"ru": "Подготовка"}, languages=["ru"], default_language="ru",
                           status="published", visibility="catalog", enrollment_mode="open",
                           organization_id=platform_org_id(), published_at=utcnow(), listing="listed",
                           exam_course_id=w.exam.id)
    return w


async def join(api, db, w, user=None):
    user = user or make_user(db, display_name="Student")
    r = await api.call(user, "POST", f"/courses/{w.exam.id}/join")
    assert r.status_code == 200, r.text
    return user


def enr_of(db, course, user):
    return db.execute(select(Enrollment).where(Enrollment.course_id == course.id,
                                               Enrollment.user_id == user.id)).scalar_one()


async def space(api, user, w, ok=200):
    r = await api.call(user, "GET", P.format(w.exam.id))
    assert r.status_code == ok, r.text
    return r.json()


def mock(db, w, title="Пробный ОРТ", **kw):
    limit_s = kw.pop("limit_s", None)
    if limit_s is None:
        return graded_assessment(db, w.exam, w.admin, points=10, scheme_version_id=ORT_MAIN_V1_ID,
                                 preset="ort_main", title={"ru": title}, **kw)
    a = make_assessment(db, w.exam, w.admin, grading_scheme_version_id=ORT_MAIN_V1_ID, preset="ort_main",
                        title={"ru": title}, **kw)
    v = make_assessment_version(db, a, w.admin, snapshot={"schema": 1, "languages": ["ru"], "slots": {},
                                                          "sections": [{"time_limit_s": limit_s}]})
    return a, v


SUBS: dict = {}


def full_result(db, w, a, v, user, value, *, days_ago=1, answered=10, sections_closed=5, released=True,
                attempt_no=1):
    enr = enr_of(db, w.exam, user)
    att, sub = grade_row(db, a, v, enr, user, 5, display_value=Decimal(str(value)), scheme_version_id=ORT_MAIN_V1_ID,
                         released=released, attempt_no=attempt_no, sub=SUBS.get((a.id, user.id)),
                         submitted_at=clock.now() - timedelta(days=days_ago))
    SUBS[(a.id, user.id)] = sub
    att.result = {"sections": [{"pos": i + 1, "key": k, "raw": "1", "possible": "2",
                                "answered": answered[i] if isinstance(answered, tuple) else answered, "correct": 1}
                               for i, k in enumerate(PART_KEYS)], "pending_review": 0}
    db.commit()
    for pos in range(1, 6):
        make_attempt_section(db, att, pos, closed_at=clock.now() if pos <= sections_closed else None,
                             close_reason="submit" if pos <= sections_closed else None)
    return att


# ------------------------------------------------------------------ routes and the flag

def test_routes_are_declared():
    assert ROUTE_POLICIES[("GET", "/api/v1/courses/{course_id}/space")] == "course:course.read"
    assert ROUTE_POLICIES[("GET", "/api/v1/admin/features/exam-space")] == "platform_admin"
    assert ROUTE_POLICIES[("PUT", "/api/v1/admin/features/exam-space")] == "platform_admin"
    assert ("GET", "/api/v1/courses/{course_id}/space") in TEST_STUDENT_ROUTES


async def test_flag_off_allowlist_on(db, api, monkeypatch):
    w = world(db)
    a, b = await join(api, db, w), await join(api, db, w)
    await space(api, a, w, ok=404)  # default: off
    assert (await api.call(a, "GET", "/me/bootstrap")).json()["features"] == {"exam_space": False}
    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "allowlist")
    r = await api.call(a, "PUT", "/admin/features/exam-space", json={"user_ids": [a.id]})
    assert r.status_code == 403  # platform admin only
    r = await api.call(w.admin, "PUT", "/admin/features/exam-space", json={"user_ids": [a.id, a.id]})
    body = r.json()  # E5 added env_mode, stored_mode, kill_switch and the accounts (users) to the answer
    assert r.status_code == 200 and (body["mode"], body["user_ids"]) == ("allowlist", [a.id]), r.text
    assert body["stored_mode"] is None and [u["id"] for u in body["users"]] == [a.id]
    r = await api.call(w.admin, "PUT", "/admin/features/exam-space", json={"user_ids": ["usr_nobody"]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "user_not_found"
    assert (await api.call(w.admin, "GET", "/admin/features/exam-space")).json()["user_ids"] == [a.id]
    audit = db.execute(select(AdminAuditLog).where(AdminAuditLog.action == "features.exam_space_update")).scalars().all()
    assert len(audit) == 1 and a.id not in str(audit[0].details)  # counts only
    await space(api, a, w)
    await space(api, b, w, ok=404)
    assert (await api.call(a, "GET", "/me/bootstrap")).json()["features"] == {"exam_space": True}
    assert (await api.call(b, "GET", "/me/bootstrap")).json()["features"] == {"exam_space": False}
    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "on")
    await space(api, b, w)


async def test_course_read_from_the_db_and_exam_courses_only(db, api, flag_on):
    w = world(db)
    s = await join(api, db, w)
    stranger = make_user(db)
    assert (await api.call(None, "GET", P.format(w.exam.id))).status_code == 401
    r = await api.call(stranger, "GET", P.format(w.exam.id))
    assert r.status_code == 403 and r.json()["error"]["code"] == "not_enrolled"
    r = await api.call(s, "GET", P.format(w.lc.id))  # a lesson course is not an exam
    assert r.status_code == 404 and r.json()["error"]["code"] == "exam_prep_not_available"
    enr = enr_of(db, w.exam, s)
    enr.state = "removed"
    db.commit()
    assert (await api.call(s, "GET", P.format(w.exam.id))).status_code == 403


# ------------------------------------------------------------------ shape, open_path, lessons

async def test_shape_and_open_path(db, api, flag_on):
    w = world(db, lesson=False)
    s = await join(api, db, w)
    body = await space(api, s, w)
    assert set(body) == EXAM_SPACE_KEYS
    assert body["next"]["kind"] == "open_path" and body["free_next"] is None
    assert body["mock"] == {**body["mock"], "status": "none", "available": False, "assessment_id": None}
    assert [p["key"] for p in body["parts"]] == list(PART_KEYS)
    assert all(p["lessons"] == {"done": 0, "total": 0} and p["accuracy"]["value"] is None for p in body["parts"])
    assert body["forecast"] is None and body["forecast_stale"] is False


async def test_next_is_the_first_lesson_of_a_fresh_enrolment(db, api, flag_on):
    w = world(db)
    m = make_module(db, w.lc, w.admin, title={"ru": "Чтение"}, subject="reading")
    page = make_page(db, w.lc, w.admin, language="ru", title="Главная мысль")
    item = module_item(db, m, page, duration_s=300)
    s = await join(api, db, w)
    nxt = (await space(api, s, w))["next"]
    assert nxt == {**nxt, "kind": "lesson", "course_id": str(w.lc.id), "module_id": str(m.id),
                   "item_id": str(item.id), "subject": "reading", "minutes": 5, "locked": False}
    assert nxt["link"]["page_id"] == str(page.id) and nxt["title"] == {"ru": "Главная мысль"}
    # after the modules page evaluated the enrolment, the stored caches drive it (the home's rule)
    r = await api.call(s, "GET", f"/courses/{w.lc.id}/modules")
    assert r.status_code == 200, r.text
    assert (await space(api, s, w))["next"]["item_id"] == str(item.id)
    record_fact(db, enr_of(db, w.lc, s), item)
    assert (await space(api, s, w))["next"]["kind"] == "open_path"


async def test_pro_lesson_is_marked_and_a_free_step_is_offered(db, api, flag_on):
    w = world(db)
    paid = make_module(db, w.lc, w.admin, title={"ru": "Математика"}, subject="math", access_tier="paid")
    paid_item = module_item(db, paid, make_page(db, w.lc, w.admin, language="ru", title="Pro"))
    free = make_module(db, w.lc, w.admin, title={"ru": "Грамматика"}, subject="grammar")
    free_item = module_item(db, free, make_page(db, w.lc, w.admin, language="ru", title="Free"))
    s = await join(api, db, w)
    body = await space(api, s, w)
    assert body["next"] == {**body["next"], "kind": "pro", "item_id": str(paid_item.id), "locked": True,
                            "subject": "math"}
    assert body["free_next"] == {**body["free_next"], "kind": "lesson", "item_id": str(free_item.id)}
    # the same after the modules page stored the states (the `_modules_next` path)
    assert (await api.call(s, "GET", f"/courses/{w.lc.id}/modules")).status_code == 200
    body = await space(api, s, w)
    assert body["next"]["kind"] == "pro" and body["free_next"]["item_id"] == str(free_item.id)
    # a free mock not taken comes first
    mock(db, w)
    assert (await space(api, s, w))["free_next"]["kind"] == "mock"
    # with a pass: the lesson itself, no free step
    give_pass(db, s)
    body = await space(api, s, w)
    assert body["next"]["kind"] == "lesson" and body["next"]["item_id"] == str(paid_item.id)
    assert body["free_next"] is None


async def test_cp1_locked_pro_step_carries_no_destination(db, api, flag_on):
    """CP-1 (M1): a locked Pro step names the lesson but never carries its url, page id or the url fallback title
    (the outline's rule); with a pass the same step has its link."""
    w = world(db)
    paid = make_module(db, w.lc, w.admin, title={"ru": "Видео"}, subject="math", access_tier="paid")
    url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    video = module_item(db, paid, url)
    s = await join(api, db, w)
    for _ in range(2):  # the never-opened path, then the stored states (`_modules_next`)
        nxt = (await space(api, s, w))["next"]
        assert nxt["kind"] == "pro" and nxt["item_id"] == str(video.id) and nxt["locked"] is True
        assert nxt["link"] is None and nxt["title"] == {} and url not in str(nxt)
        assert (await api.call(s, "GET", f"/courses/{w.lc.id}/modules")).status_code == 200
    # a page item: no page id either
    w2 = world(db)
    paid2 = make_module(db, w2.lc, w2.admin, title={"ru": "Математика"}, subject="math", access_tier="paid")
    page = make_page(db, w2.lc, w2.admin, language="ru", title="Pro")
    module_item(db, paid2, page)
    s2 = await join(api, db, w2)
    nxt = (await space(api, s2, w2))["next"]
    assert nxt["kind"] == "pro" and nxt["link"] is None and str(page.id) not in str(nxt)
    assert nxt["title"] == {"ru": "Pro"}
    give_pass(db, s)
    nxt = (await space(api, s, w))["next"]
    assert nxt["kind"] == "lesson" and nxt["link"]["url"] == url


async def test_free_next_practice_then_mistakes_then_none(db, api, flag_on):
    w = world(db)
    paid = make_module(db, w.lc, w.admin, title={"ru": "Математика"}, subject="math", access_tier="paid")
    module_item(db, paid, make_page(db, w.lc, w.admin, language="ru", title="Pro"))
    s = await join(api, db, w)
    assert (await space(api, s, w))["free_next"] is None  # nothing free exists
    exam = db.get(Course, w.exam.id)
    exam.settings = {**(exam.settings or {}), "practice_free": True}
    db.commit()
    bank = make_bank(db, w.exam, w.admin)
    p = make_assessment(db, w.exam, w.admin, is_practice=True, title={"ru": "Практика"})
    make_item(db, p, make_section(db, p), kind="pick", pick_bank_id=bank.id, pick_count=3,
              pick_filter={"section": "analogies"})
    publish(db, p, w.admin, 3)
    free = (await space(api, s, w))["free_next"]
    assert free == {**free, "kind": "practice", "assessment_id": str(p.id), "subject": "analogies"}
    p.status = "draft"
    db.commit()
    # an open mistake in the exam's courses
    q = make_question(db, bank, w.admin, section="reading")
    x, v = graded_assessment(db, w.exam, w.admin, points=1, title={"ru": "Тест"})
    att = make_attempt(db, x, v, s, enrollment=enr_of(db, w.exam, s), items=1,
                       question_version=db.get(QuestionVersion, q.current_version_id), status="graded",
                       submitted_at=clock.now(), raw_score=Decimal(0), attempt_no=1)
    it = db.get(AttemptItem, (att.id, 1))
    it.correctness, it.answered_at = "incorrect", clock.now()
    db.commit()
    assert (await space(api, s, w))["free_next"]["kind"] == "mistakes"


# ------------------------------------------------------------------ the mock card

async def test_mock_card_next_mock_resume_and_done(db, api, flag_on):
    w = world(db, lesson=False)
    s = await join(api, db, w)
    a, v = mock(db, w, limit_s=215 * 60, allowed_attempts=-1)
    body = await space(api, s, w)
    assert body["mock"] == {**body["mock"], "status": "not_started", "assessment_id": str(a.id), "minutes": 215,
                            "available": True, "locked": False}
    assert body["next"] == {**body["next"], "kind": "mock", "assessment_id": str(a.id)}
    att = make_attempt(db, a, v, s, enrollment=enr_of(db, w.exam, s))
    body = await space(api, s, w)
    assert body["mock"]["status"] == "in_progress" and body["mock"]["attempt_id"] == str(att.id)
    assert body["next"] == {**body["next"], "kind": "resume", "attempt_id": str(att.id)}
    att.status = "void"
    db.commit()
    full_result(db, w, a, v, s, 143, attempt_no=2)
    body = await space(api, s, w)
    assert body["mock"]["status"] == "done" and Decimal(body["mock"]["last"]["value"]) == Decimal("143")
    assert body["next"]["kind"] == "mock" and body["next"]["last_at"]


async def test_paid_mock_is_locked_and_a_free_one_comes_first(db, api, flag_on):
    w = world(db, lesson=False)
    s = await join(api, db, w)
    paid, _ = mock(db, w, "Paid", access_tier="paid")
    body = await space(api, s, w)
    assert body["mock"]["locked"] is True and body["next"] == {**body["next"], "kind": "mock", "locked": True}
    assert body["free_next"] is None  # no free step exists
    free, _ = mock(db, w, "Free")
    body = await space(api, s, w)
    assert body["mock"]["assessment_id"] == str(free.id) and body["mock"]["locked"] is False


# ------------------------------------------------------------------ forecast (usable mocks)

async def test_forecast_from_usable_mocks_only(db, api, flag_on):
    w = world(db, lesson=False)
    s = await join(api, db, w)
    a, v = mock(db, w, allowed_attempts=-1)
    full_result(db, w, a, v, s, 150, attempt_no=1)
    body = await space(api, s, w)
    assert body["forecast"] == {**body["forecast"], "low": 135, "high": 165, "based_on": 1}
    # skipped section, open section, unreleased and void attempts never count
    full_result(db, w, a, v, s, 240, attempt_no=2, answered=(10, 10, 3, 10, 10))
    full_result(db, w, a, v, s, 240, attempt_no=3, sections_closed=4)
    void = full_result(db, w, a, v, s, 240, attempt_no=4)
    void.status = "void"
    db.commit()
    assert (await space(api, s, w))["forecast"]["based_on"] == 1


async def test_unreleased_and_stale(db, api, flag_on):
    w = world(db, lesson=False)
    s = await join(api, db, w)
    a, v = mock(db, w, allowed_attempts=-1)
    full_result(db, w, a, v, s, 150, released=False)
    body = await space(api, s, w)
    assert body["forecast"] is None and body["forecast_stale"] is False
    t = make_user(db)
    await join(api, db, w, t)
    full_result(db, w, a, v, t, 150, days_ago=61)
    body = await space(api, t, w)
    assert body["forecast"] is None and body["forecast_stale"] is True


# ------------------------------------------------------------------ parts

def test_part_of_answer():
    assert part_of("reading", None, "single_choice") == "reading"
    assert part_of(None, "math", "comparison") == "math_1"
    assert part_of(None, "math", "single_choice") == "math_2"
    assert part_of("algebra", "grammar", "single_choice") == "grammar"
    assert part_of(None, "general", "single_choice") is None
    assert part_of(None, None, "comparison") is None


async def test_parts_lessons_and_accuracy(db, api, flag_on):
    w = world(db)
    math = make_module(db, w.lc, w.admin, title={"ru": "Математика"}, subject="math")
    m1 = module_item(db, math, make_page(db, w.lc, w.admin, language="ru", title="A"))
    module_item(db, math, make_page(db, w.lc, w.admin, language="ru", title="B"))
    general = make_module(db, w.lc, w.admin, title={"ru": "Введение"}, subject="general")
    module_item(db, general, make_page(db, w.lc, w.admin, language="ru", title="Intro"))
    pro = make_module(db, w.lc, w.admin, title={"ru": "Чтение"}, subject="reading", access_tier="paid")
    module_item(db, pro, make_page(db, w.lc, w.admin, language="ru", title="Pro reading"))
    # a lesson check of the math module: 6 comparison answers right, 4 multiple choice wrong
    check = make_assessment(db, w.lc, w.admin, placement="lesson", title={"ru": "Проверка"})
    cv = make_assessment_version(db, check, w.admin)
    module_item(db, math, mirror_from_assessment(db, check))
    db.commit()
    s = await join(api, db, w)
    record_fact(db, enr_of(db, w.lc, s), m1)
    bank = make_bank(db, w.lc, w.admin)
    comp = make_question(db, bank, w.admin, type="comparison")
    choice = make_question(db, bank, w.admin)

    def answers(question, n, correctness, *, days_ago=1, attempt_no):
        qv = db.get(QuestionVersion, question.current_version_id)
        att = make_attempt(db, check, cv, s, enrollment=enr_of(db, w.lc, s), items=n, question_version=qv,
                           status="graded", submitted_at=clock.now() - timedelta(days=days_ago),
                           raw_score=Decimal(0), attempt_no=attempt_no)
        for pos in range(1, n + 1):
            it = db.get(AttemptItem, (att.id, pos))
            it.correctness, it.answered_at = correctness, clock.now() - timedelta(days=days_ago)
        db.commit()

    answers(comp, 6, "correct", attempt_no=1)
    answers(choice, 4, "incorrect", attempt_no=2)
    answers(comp, 5, "incorrect", days_ago=100, attempt_no=3)  # older than 90 days: ignored
    parts = {p["key"]: p for p in (await space(api, s, w))["parts"]}
    assert parts["math_1"]["lessons"] == parts["math_2"]["lessons"] == {"done": 1, "total": 2}
    assert parts["reading"]["lessons"] == {"done": 0, "total": 1}  # a Pro lesson counts in the total
    assert parts["analogies"]["lessons"] == {"done": 0, "total": 0}  # `general` counts nowhere
    assert parts["math_1"]["accuracy"] == {"graded": 6, "correct": 6.0, "value": 1.0, "rated": False}
    assert parts["math_2"]["accuracy"] == {"graded": 4, "correct": 0.0, "value": 0.0, "rated": False}
    assert parts["grammar"]["accuracy"]["value"] is None
    answers(comp, 4, "partial", attempt_no=4)
    parts = {p["key"]: p for p in (await space(api, s, w))["parts"]}
    assert parts["math_1"]["accuracy"] == {"graded": 10, "correct": 8.0, "value": 0.8, "rated": True}


async def test_module_without_stored_subject_has_no_subject(db, api, flag_on):
    """2026-12-08: no title guessing; a module without a stored subject counts nowhere, like `general`."""
    w = world(db)
    bare = make_module(db, w.lc, w.admin, title={"ru": "Математика"})  # the title says math, nothing is stored
    module_item(db, bare, make_page(db, w.lc, w.admin, language="ru", title="A"))
    s = await join(api, db, w)
    outline = await api.call(s, "GET", f"/courses/{w.lc.id}/modules")
    mod = next(m for m in outline.json()["modules"] if m["id"] == str(bare.id))
    assert mod["subject"] is None and mod["subject_source"] is None
    parts = (await space(api, s, w))["parts"]
    assert all(p["lessons"] == {"done": 0, "total": 0} for p in parts)


# ------------------------------------------------------------------ isolation and the membership fallback

async def test_students_see_only_their_own(db, api, flag_on):
    w = world(db, lesson=False)
    a_user, b_user = await join(api, db, w), await join(api, db, w)
    a, v = mock(db, w, allowed_attempts=-1)
    full_result(db, w, a, v, a_user, 200)
    assert (await space(api, a_user, w))["forecast"]["based_on"] == 1
    body = await space(api, b_user, w)
    assert body["forecast"] is None and body["mock"]["status"] == "not_started" and body["mock"]["last"] is None


async def test_missing_row_is_logged_and_created_normal_case_writes_nothing(db, api, flag_on, caplog):
    w = world(db)
    s = await join(api, db, w)
    db.execute(Enrollment.__table__.delete().where(Enrollment.course_id == w.lc.id, Enrollment.user_id == s.id))
    db.commit()
    with caplog.at_level(logging.WARNING, logger="app.lms.enrollments.exam_membership"):
        await space(api, s, w)
    msgs = [r.getMessage() for r in caplog.records if "exam_membership_missing" in r.getMessage()]
    assert len(msgs) == 1 and str(w.lc.id) in msgs[0] and s.id not in msgs[0] and s.email not in msgs[0]
    db.expire_all()
    assert enr_of(db, w.lc, s).source == "exam"
    writes = []

    def on(conn, cursor, statement, params, context, executemany):
        if statement.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE")) \
                and "rate_limit_buckets" not in statement:
            writes.append(statement)

    event.listen(db_session.engine, "before_cursor_execute", on)
    try:
        await space(api, s, w)
    finally:
        event.remove(db_session.engine, "before_cursor_execute", on)
    assert writes == []


async def test_statement_count_does_not_grow_with_content(db, api, flag_on):
    w = world(db)
    s = await join(api, db, w)
    a, v = mock(db, w, allowed_attempts=-1)

    async def count():
        seen = []

        def on(conn, cursor, statement, params, context, executemany):
            if "rate_limit_buckets" not in statement and not statement.strip().upper().startswith("PRAGMA"):
                seen.append(statement)

        event.listen(db_session.engine, "before_cursor_execute", on)
        try:
            await space(api, s, w)
        finally:
            event.remove(db_session.engine, "before_cursor_execute", on)
        return len(seen)

    m = make_module(db, w.lc, w.admin, title={"ru": "Чтение"}, subject="reading")
    module_item(db, m, make_page(db, w.lc, w.admin, language="ru", title="P0"))
    full_result(db, w, a, v, s, 150, attempt_no=1)
    get_version_data(db, ORT_MAIN_V1_ID)  # G1: the forecast scale's scheme version, an immutable cached read
    first = await count()
    for i in range(3):
        mm = make_module(db, w.lc, w.admin, title={"ru": f"Грамматика {i}"}, subject="grammar")
        for j in range(3):
            module_item(db, mm, make_page(db, w.lc, w.admin, language="ru", title=f"P{i}{j}"))
        full_result(db, w, a, v, s, 160 + i, attempt_no=2 + i)
    assert await count() == first
    assert first <= 22, first  # 18 on SQLite today (auth and course reads included)
