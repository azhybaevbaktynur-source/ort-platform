"""«Путь»: `GET /courses/{exam}/path` (docs/phases/EXAM_SPACE_DESIGN.md B.3, C.2, C.4; owner answers Q2, Q7). Slice E2.

The flag (404 while off for the caller), course.read from the DB, exam-prep courses only; the implicit-enrolment
student sees every eligible lesson course in path order with step 1's plan (stages, modules, progress); Pro locks; a
hand-joined row reads the same; students never see each other's progress; Student view is a listing; the statement
count does not grow with the number of modules."""
from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import event, select

from app.core.authz import AuthzContext, enrollment_role_resolver
from app.core.config import settings
from app.core.route_inventory import ROUTE_POLICIES
from app.db import session as db_session
from app.lms.core.models import utcnow
from app.lms.courses.models import Course
from app.lms.exam_prep.space_schemas import PATH_COURSE_KEYS, PATH_KEYS
from app.lms.organizations.ids import platform_org_id
from app.lms.student_view.allowlist import TEST_STUDENT_ROUTES
from app.models.user import User
from tests.lms.access_support import give_pass
from tests.lms.test_exam_space import enr_of, join, world
from tests.lms.factories import make_course, make_user
from tests.lms.modules_support import make_item as module_item, make_module, make_page, make_stage, record_fact
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401

P = "/courses/{}/path"


@pytest.fixture
def flag_on(monkeypatch):
    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "on")


async def path(api, user, w, ok=200):
    r = await api.call(user, "GET", P.format(w.exam.id))
    assert r.status_code == ok, r.text
    return r.json()


def second_course(db, w, *, title="Подготовка 2", days_later=1):
    return make_course(db, w.admin, title={"ru": title}, languages=["ru"], default_language="ru", status="published",
                       visibility="catalog", enrollment_mode="open", organization_id=platform_org_id(),
                       published_at=utcnow() + timedelta(days=days_later), listing="listed", exam_course_id=w.exam.id)


def test_route_is_declared():
    assert ROUTE_POLICIES[("GET", "/api/v1/courses/{course_id}/path")] == "course:course.read"
    assert ("GET", "/api/v1/courses/{course_id}/path") in TEST_STUDENT_ROUTES


async def test_flag_off_is_404_and_allowlist_per_user(db, api, monkeypatch):
    w = world(db)
    a, b = await join(api, db, w), await join(api, db, w)
    await path(api, a, w, ok=404)  # default: allowlist with an empty list = off
    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "allowlist")
    r = await api.call(w.admin, "PUT", "/admin/features/exam-space", json={"user_ids": [a.id]})
    assert r.status_code == 200, r.text
    await path(api, a, w)
    await path(api, b, w, ok=404)
    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "off")
    await path(api, a, w, ok=404)


async def test_course_read_from_the_db_and_exam_courses_only(db, api, flag_on):
    w = world(db)
    s = await join(api, db, w)
    assert (await api.call(None, "GET", P.format(w.exam.id))).status_code == 401
    r = await api.call(make_user(db), "GET", P.format(w.exam.id))
    assert r.status_code == 403 and r.json()["error"]["code"] == "not_enrolled"
    r = await api.call(s, "GET", P.format(w.lc.id))  # a lesson course is not an exam
    assert r.status_code == 404 and r.json()["error"]["code"] == "exam_prep_not_available"
    enr = enr_of(db, w.exam, s)
    enr.state = "removed"
    db.commit()
    assert (await api.call(s, "GET", P.format(w.exam.id))).status_code == 403


async def test_implicit_student_sees_both_courses_in_path_order(db, api, flag_on):
    w = world(db)
    lc2 = second_course(db, w)
    stage = make_stage(db, w.lc, title={"ru": "Основа"})
    m1 = make_module(db, w.lc, w.admin, title={"ru": "Чтение"}, subject="reading", stage_id=stage.id)
    i1 = module_item(db, m1, make_page(db, w.lc, w.admin, language="ru", title="Главная мысль"), duration_s=300)
    m2 = make_module(db, lc2, w.admin, title={"ru": "Грамматика"}, subject="grammar")
    module_item(db, m2, make_page(db, lc2, w.admin, language="ru", title="Падежи"))
    unlinked = second_course(db, w, title="Чужой")
    unlinked.exam_course_id = None
    db.commit()
    s = await join(api, db, w)
    assert enr_of(db, w.lc, s).source == "exam" and enr_of(db, lc2, s).source == "exam"
    body = await path(api, s, w)
    assert set(body) == PATH_KEYS
    assert [c["id"] for c in body["courses"]] == [str(w.lc.id), str(lc2.id)]
    first, second = body["courses"]
    assert set(first) == PATH_COURSE_KEYS
    assert first["title"] == {"ru": "Подготовка"} and first["default_language"] == "ru" and first["listing"] is False
    assert [st["title"] for st in first["stages"]] == [{"ru": "Основа"}]
    assert [m["id"] for m in first["modules"]] == [str(m1.id)] and first["modules"][0]["subject"] == "reading"
    assert first["up_next"]["item_id"] == str(i1.id) and first["progress"]["total"] == 1
    assert second["stages"] == [] and [m["id"] for m in second["modules"]] == [str(m2.id)]
    # the plan is the lesson course's own modules read for that enrolment
    own = (await api.call(s, "GET", f"/courses/{w.lc.id}/modules")).json()
    assert own["modules"] == first["modules"] and own["stages"] == first["stages"]
    # a fact moves it
    record_fact(db, enr_of(db, w.lc, s), i1)
    again = (await path(api, s, w))["courses"][0]
    assert again["progress"]["done"] == 1 and again["up_next"] is None


async def test_hand_joined_row_reads_the_same_and_unpublished_courses_drop(db, api, flag_on):
    w = world(db)
    s = make_user(db)
    r = await api.call(s, "POST", f"/courses/{w.lc.id}/join")  # by hand first
    assert r.status_code == 200, r.text
    await join(api, db, w, s)
    assert enr_of(db, w.lc, s).source != "exam"
    assert [c["id"] for c in (await path(api, s, w))["courses"]] == [str(w.lc.id)]
    lc = db.get(Course, w.lc.id)
    lc.status = "draft"
    db.commit()
    assert (await path(api, s, w))["courses"] == []


async def test_pro_modules_lock_without_a_pass(db, api, flag_on):
    w = world(db)
    free = make_module(db, w.lc, w.admin, title={"ru": "Введение"}, subject="general")
    module_item(db, free, make_page(db, w.lc, w.admin, language="ru", title="Старт"))
    paid = make_module(db, w.lc, w.admin, title={"ru": "Математика"}, subject="math", access_tier="paid")
    module_item(db, paid, make_page(db, w.lc, w.admin, language="ru", title="Pro"))
    s = await join(api, db, w)
    c = (await path(api, s, w))["courses"][0]
    assert c["pro"] is True
    by_id = {m["id"]: m for m in c["modules"]}
    assert by_id[str(paid.id)]["access_locked"] is True and by_id[str(free.id)]["access_locked"] is False
    locked_row = by_id[str(paid.id)]["items"][0]
    assert locked_row["locked"] is True and locked_row["locked_reason"] == "access_required"
    assert locked_row["link"] is None  # no destination for a Pro row (the modules route's rule)
    give_pass(db, s)
    c = (await path(api, s, w))["courses"][0]
    assert c["pro"] is False and all(not m["access_locked"] for m in c["modules"])


async def test_students_see_only_their_own_progress(db, api, flag_on):
    w = world(db)
    m = make_module(db, w.lc, w.admin, title={"ru": "Чтение"}, subject="reading")
    item = module_item(db, m, make_page(db, w.lc, w.admin, language="ru", title="P"))
    a, b = await join(api, db, w), await join(api, db, w)
    record_fact(db, enr_of(db, w.lc, a), item)
    assert (await path(api, a, w))["courses"][0]["progress"]["done"] == 1
    other = (await path(api, b, w))["courses"][0]
    assert other["progress"]["done"] == 0 and other["modules"][0]["items"][0]["done"] is False
    # a student of another exam reads nothing here
    w2 = world(db)
    c = await join(api, db, w2)
    assert (await api.call(c, "GET", P.format(w.exam.id))).status_code == 403


async def test_student_view_is_a_listing(db, api, flag_on):
    w = world(db)
    module_item(db, make_module(db, w.lc, w.admin, title={"ru": "M"}), make_page(db, w.lc, w.admin, language="ru"))
    from app.lms.enrollments.models import Enrollment
    from app.lms.student_view import service as sv

    ctx = AuthzContext(db.get(User, w.admin.id), db, enrollment_role_resolver(db, w.admin.id))
    sv.enter(ctx, w.exam.id, None)
    test_user = db.execute(select(User).join(Enrollment, Enrollment.user_id == User.id).where(
        Enrollment.course_id == w.exam.id, Enrollment.is_test_student.is_(True))).scalar_one()
    body = await path(api, test_user, w)
    assert [(c["id"], c["listing"], c["modules"]) for c in body["courses"]] == [(str(w.lc.id), True, [])]


async def test_statement_count_is_flat_in_the_number_of_modules(db, api, flag_on):
    w = world(db)
    lc2 = second_course(db, w)
    s = await join(api, db, w)

    async def count():
        seen = []

        def on(conn, cursor, statement, params, context, executemany):
            if "rate_limit_buckets" not in statement and not statement.strip().upper().startswith("PRAGMA"):
                seen.append(statement)

        await path(api, s, w)  # the evaluator's first write of new caches is not the steady state
        event.listen(db_session.engine, "before_cursor_execute", on)
        try:
            await path(api, s, w)
        finally:
            event.remove(db_session.engine, "before_cursor_execute", on)
        return len(seen)

    for course in (w.lc, lc2):
        stage = make_stage(db, course)
        m = make_module(db, course, w.admin, title={"ru": "Чтение"}, subject="reading", stage_id=stage.id)
        module_item(db, m, make_page(db, course, w.admin, language="ru", title="P0"))
        pro = make_module(db, course, w.admin, title={"ru": "Pro"}, subject="math", access_tier="paid")
        module_item(db, pro, make_page(db, course, w.admin, language="ru", title="Pro"))  # the Pro gate's read
    first = await count()
    for course in (w.lc, lc2):
        for i in range(4):
            stage = make_stage(db, course)
            mm = make_module(db, course, w.admin, title={"ru": f"Грамматика {i}"}, subject="grammar",
                             stage_id=stage.id, access_tier="paid" if i == 3 else "free")
            for j in range(3):
                module_item(db, mm, make_page(db, course, w.admin, language="ru", title=f"P{i}{j}"))
    assert await count() == first
    assert first <= 24, first  # 21 on SQLite today: two courses, auth and the exam read included
