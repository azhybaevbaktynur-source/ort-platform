"""Exam space E4 (docs/designs/exam-space.md B.1 «Sidebar and hub», «Catalog»; owner answer Q6) after one course per
exam slice 3 (docs/designs/one-course-per-exam.md): no flag, no linked lesson course.

The bootstrap and `/me/home` carry the caller's exams in enrolment order (no `lesson_courses`, no `features`); one hub
card per exam (progress over the exam's own modules, «Далее» as the space's, the newest released mock), a statement
count that does not grow with the number of exams; a course still linked by `exam_course_id` (old data) is an ordinary
course and catalog entry, joining the exam adds no row in it; the catalog lists the exam with its own lessons and tests.
Authorization is unchanged: nobody reads another student's cards."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import event, func, select

from app.core.config import settings
from app.db import session as db_session
from app.lms.core.models import utcnow
from app.lms.enrollments.models import Enrollment
from app.lms.home.schemas import HOME_EXAM_KEYS, HOME_KEYS
from app.lms.organizations.ids import platform_org_id
from tests.lms.factories import make_attempt, make_course, make_user
from tests.lms.gradebook_support import no_scored_hooks  # noqa: F401
from tests.lms.modules_support import make_item as module_item, make_module, make_page, record_fact
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401
from tests.lms.test_exam_space import enr_of, full_result, join, mock, world

pytestmark = pytest.mark.usefixtures("no_scored_hooks")


def lessons(db, w, course=None, n=2, *, requirement=True):
    course = course or w.exam
    m = make_module(db, course, w.admin, title={"ru": "Чтение"}, subject="reading")
    return [module_item(db, m, make_page(db, course, w.admin, language="ru", title=f"Урок {i}"),
                        **({"requirement": ("view",)} if requirement else {})) for i in range(n)]


def other_exam(db, w, title="ОРТ (кырг)"):
    """A second exam (its lessons, when any, live in it)."""
    return make_course(db, w.admin, title={"ru": title}, languages=["ru"], default_language="ru", status="published",
                       visibility="catalog", enrollment_mode="open", organization_id=platform_org_id(),
                       template_key="ort", template_version=1, template_locked=True, published_at=utcnow(),
                       listing="listed")


def linked_course(db, w, title="Подготовка", **kw):
    """A lesson course still linked to the exam (data from before the one-course move)."""
    return make_course(db, w.admin, title={"ru": title}, languages=["ru"], default_language="ru", status="published",
                       visibility="catalog", enrollment_mode=kw.pop("enrollment_mode", "open"),
                       organization_id=platform_org_id(), published_at=utcnow(), listing="listed",
                       exam_course_id=w.exam.id, **kw)


async def join_exam(api, db, exam, user):
    return await join(api, db, type("X", (), {"exam": exam})(), user)


async def get(api, user, path, **params):
    r = await api.call(user, "GET", path, params=params or None)
    assert r.status_code == 200, r.text
    return r.json()


def ids(rows):
    return [x["id"] for x in rows]


def ort_family(db, *courses):
    """The catalog's ОРТ family (`GET /catalog/exams`, `?exam=ort`)."""
    for c in courses:
        c.exam_family = "ort"
    db.commit()


def students_in(db, course):
    return db.execute(select(func.count()).select_from(Enrollment).where(
        Enrollment.course_id == course.id, Enrollment.role == "student")).scalar_one()


# ------------------------------------------------------------------ bootstrap and hub

async def test_bootstrap_and_home_carry_the_exams(db, api):
    w = world(db)
    lessons(db, w)
    s = await join(api, db, w)
    boot = await get(api, s, "/me/bootstrap", include="home")
    assert set(boot["student"]) == {"courses", "access", "exams"} and "features" not in boot
    assert [e["id"] for e in boot["student"]["exams"]] == [str(w.exam.id)]
    assert "lesson_course_ids" not in boot["student"]["exams"][0]
    assert str(w.exam.id) in ids(boot["student"]["courses"])
    assert set(boot["home"]) == HOME_KEYS and [e["exam_course_id"] for e in boot["home"]["exams"]] == [str(w.exam.id)]
    assert set(await get(api, s, "/me/home")) == HOME_KEYS


async def test_a_still_linked_course_is_an_ordinary_course(db, api):
    w = world(db)
    lc = linked_course(db, w)
    s = await join(api, db, w)
    assert students_in(db, lc) == 0  # joining the exam adds no row in a linked course (no implicit membership)
    r = await api.call(s, "POST", f"/courses/{lc.id}/join")  # by hand
    assert r.status_code == 200, r.text
    boot = await get(api, s, "/me/bootstrap")
    courses = ids(boot["student"]["courses"])
    assert str(w.exam.id) in courses and str(lc.id) in courses
    assert [e["id"] for e in boot["student"]["exams"]] == [str(w.exam.id)]
    assert ids((await get(api, s, "/me/home/courses", limit=50))["items"]) == courses
    hub = await get(api, s, "/me/home")
    assert str(lc.id) in ids(hub["courses"]) and hub["courses_total"] == len(courses)
    assert (await api.call(s, "GET", f"/courses/{w.exam.id}/lesson-courses")).status_code == 404  # route removed


async def test_exams_in_enrolment_order(db, api):
    w = world(db)
    exam2 = other_exam(db, w)
    s = make_user(db)
    await join_exam(api, db, exam2, s)
    await join(api, db, w, s)
    first, second = enr_of(db, exam2, s), enr_of(db, w.exam, s)
    first.activated_at, second.activated_at = utcnow() - timedelta(days=3), utcnow() - timedelta(days=1)
    db.commit()
    boot = await get(api, s, "/me/bootstrap")
    assert [e["id"] for e in boot["student"]["exams"]] == [str(exam2.id), str(w.exam.id)]
    assert [e["exam_course_id"] for e in (await get(api, s, "/me/home"))["exams"]] == [str(exam2.id), str(w.exam.id)]
    first.activated_at = utcnow()
    db.commit()
    assert [e["id"] for e in (await get(api, s, "/me/bootstrap"))["student"]["exams"]] == [str(w.exam.id), str(exam2.id)]


async def test_hub_card_progress_next_and_last_mock(db, api):
    w = world(db)
    items = lessons(db, w, n=3)
    s = await join(api, db, w)
    card = (await get(api, s, "/me/home"))["exams"][0]
    assert set(card) == HOME_EXAM_KEYS and "lesson_course_ids" not in card
    assert card["exam_course_id"] == str(w.exam.id)
    space = await get(api, s, f"/courses/{w.exam.id}/space")
    # «Далее» is the space's
    assert card["next"]["kind"] == space["next"]["kind"] == "lesson"
    assert card["next"]["item_id"] == space["next"]["item_id"] == str(items[0].id)
    assert card["last_mock"] is None
    # after the modules page stored the caches: progress over the exam's modules, the next lesson moves on
    assert (await api.call(s, "GET", f"/courses/{w.exam.id}/modules")).status_code == 200
    record_fact(db, enr_of(db, w.exam, s), items[0])
    assert (await api.call(s, "GET", f"/courses/{w.exam.id}/modules")).status_code == 200
    card = (await get(api, s, "/me/home"))["exams"][0]
    space = await get(api, s, f"/courses/{w.exam.id}/space")
    assert card["progress"] == {"done": 1, "total": 3}
    assert card["next"]["item_id"] == space["next"]["item_id"] == str(items[1].id)
    # an open mock attempt comes first; a released mock is the last result
    a, v = mock(db, w, allowed_attempts=-1)
    att = make_attempt(db, a, v, s, enrollment=enr_of(db, w.exam, s))
    card = (await get(api, s, "/me/home"))["exams"][0]
    assert card["next"] == {**card["next"], "kind": "resume", "attempt_id": str(att.id), "subject": "mock"}
    att.status = "void"
    db.commit()
    full_result(db, w, a, v, s, 151, attempt_no=2)
    card = (await get(api, s, "/me/home"))["exams"][0]
    assert Decimal(card["last_mock"]["value"]) == Decimal("151") and Decimal(card["last_mock"]["max_value"]) == 245
    for it in items[1:]:
        record_fact(db, enr_of(db, w.exam, s), it)
    assert (await api.call(s, "GET", f"/courses/{w.exam.id}/modules")).status_code == 200
    card = (await get(api, s, "/me/home"))["exams"][0]
    space = await get(api, s, f"/courses/{w.exam.id}/space")
    assert card["next"]["kind"] == space["next"]["kind"] == "mock"  # no lesson left: the mock again
    assert card["next"]["assessment_id"] == str(a.id)


async def test_hub_card_strips_part_icons_modules_and_next_lessons(db, api):
    """Redesign slice 5: the card's subject circles (the profile's part icons), one dot per module with lessons in
    studio order, and the lessons of the «Далее» module for the continue card; a Pro «Далее» carries no lessons."""
    from app.lms.taxonomy import template_profile

    w = world(db)
    first = lessons(db, w, n=3)
    second = make_module(db, w.exam, w.admin, title={"ru": "Грамматика"}, subject="grammar")
    module_item(db, second, make_page(db, w.exam, w.admin, language="ru", title="Г1"), requirement=("view",))
    make_module(db, w.exam, w.admin, title={"ru": "Пусто"}, subject="grammar")  # no lesson: no dot
    s = await join(api, db, w)
    card = (await get(api, s, "/me/home"))["exams"][0]
    assert card["part_icons"] == [p.icon for p in template_profile(w.exam).parts] and len(card["part_icons"]) == 5
    assert card["modules"] == [{"done": 0, "total": 3}, {"done": 0, "total": 1}]
    assert card["next"]["item_id"] == str(first[0].id)
    assert card["next_lessons"] == [{"item_id": str(i.id), "done": False} for i in first]
    record_fact(db, enr_of(db, w.exam, s), first[0])
    assert (await api.call(s, "GET", f"/courses/{w.exam.id}/modules")).status_code == 200
    card = (await get(api, s, "/me/home"))["exams"][0]
    assert card["modules"][0] == {"done": 1, "total": 3} and card["progress"] == {"done": 1, "total": 4}
    assert [x["done"] for x in card["next_lessons"]] == [True, False, False]
    # a Pro «Далее» (locked): no lessons named
    w2 = world(db)
    paid = make_module(db, w2.exam, w2.admin, title={"ru": "Математика"}, subject="math", access_tier="paid")
    module_item(db, paid, make_page(db, w2.exam, w2.admin, language="ru", title="Pro"))
    s2 = await join(api, db, w2)
    card = (await get(api, s2, "/me/home"))["exams"][0]
    assert card["next"]["kind"] == "pro" and card["next_lessons"] == [] and card["modules"] == [{"done": 0, "total": 1}]
    # another student's facts never show
    other = await join(api, db, w)
    assert [x["done"] for x in (await get(api, other, "/me/home"))["exams"][0]["next_lessons"]] == [False, False, False]


async def test_hub_card_pro_lesson_and_open_path(db, api):
    w = world(db, lesson=False)
    s = await join(api, db, w)
    card = (await get(api, s, "/me/home"))["exams"][0]
    assert card["next"]["kind"] == "open_path" and card["progress"] is None
    w2 = world(db)
    paid = make_module(db, w2.exam, w2.admin, title={"ru": "Математика"}, subject="math", access_tier="paid")
    item = module_item(db, paid, make_page(db, w2.exam, w2.admin, language="ru", title="Pro"))
    s2 = await join(api, db, w2)
    card = (await get(api, s2, "/me/home"))["exams"][0]
    assert card["next"] == {**card["next"], "kind": "pro", "item_id": str(item.id), "locked": True}
    assert card["next"]["link"] is None and str(item.page_id) not in str(card)  # CP-1 (M1)


async def test_hub_card_follows_the_study_plan(db, api, monkeypatch):
    """D4: with the diagnostic flag on and a built plan, the card's «Далее» is the plan's step (as on «Сегодня»)."""
    from tests.lms.test_plan_d4 import modules, plan_rows

    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "on")
    w = world(db)
    (a, _ia), (b, ib) = modules(db, w, 2)
    s = await join(api, db, w)
    plan_rows(db, w, s, [(a, "known", None), (b, "normal", None)])
    card = (await get(api, s, "/me/home"))["exams"][0]
    space = await get(api, s, f"/courses/{w.exam.id}/space")
    assert space["next"]["item_id"] == str(ib.id)
    assert card["next"] == {**card["next"], "kind": "lesson", "module_id": str(b.id), "item_id": str(ib.id)}
    assert "plan" not in card["next"]  # no reason line on the hub


async def test_hub_is_the_callers_own(db, api):
    w = world(db)
    lessons(db, w)
    a, b = await join(api, db, w), make_user(db)
    a_mock, v = mock(db, w)
    full_result(db, w, a_mock, v, a, 120)
    assert (await get(api, b, "/me/home"))["exams"] == []
    r = await get(api, a, "/me/home")
    assert len(r["exams"]) == 1 and r["exams"][0]["last_mock"] is not None
    await join(api, db, w, b)
    assert (await get(api, b, "/me/home"))["exams"][0]["last_mock"] is None


async def test_hub_statement_count_does_not_grow_with_exams(db, api):
    w = world(db)
    lessons(db, w)
    s = await join(api, db, w)
    mock(db, w)

    async def count(user):
        seen = []

        def on(conn, cursor, statement, params, context, executemany):
            if "rate_limit_buckets" not in statement and not statement.strip().upper().startswith(("PRAGMA", "SELECT 1")):
                seen.append(statement)

        await get(api, user, "/me/home")
        event.listen(db_session.engine, "before_cursor_execute", on)
        try:
            body = await get(api, user, "/me/home")
        finally:
            event.remove(db_session.engine, "before_cursor_execute", on)
        return len(seen), body

    one, body = await count(s)
    assert len(body["exams"]) == 1
    for i in range(3):
        exam = other_exam(db, w, title=f"Экзамен {i}")
        m = make_module(db, exam, w.admin, title={"ru": "М"}, subject="grammar")
        module_item(db, m, make_page(db, exam, w.admin, language="ru", title="Урок"))
        await join_exam(api, db, exam, s)
    four, body = await count(s)
    assert len(body["exams"]) == 4 and all(e["next"]["kind"] == "lesson" for e in body["exams"])
    assert one == four, (one, four)


# ------------------------------------------------------------------ catalog

async def test_catalog_exam_entry_with_its_own_counts(db, api):
    w = world(db)
    lc = linked_course(db, w)
    ort_family(db, w.exam, lc)
    lessons(db, w, n=3)
    mock(db, w)
    s = make_user(db)
    page = (await get(api, s, "/catalog/courses", exam="ort", limit=48))["items"]
    by = {c["id"]: c for c in page}
    assert by[str(w.exam.id)]["lessons_count"] == 3 and by[str(w.exam.id)]["tests_count"] == 1
    assert str(lc.id) in by and by[str(lc.id)]["lessons_count"] == 0  # a still-linked course: an ordinary entry
    fam = (await get(api, s, "/catalog/exams"))[0]["courses"]
    exam_row = next(c for c in fam if c["id"] == str(w.exam.id))
    assert exam_row["lessons_count"] == 3 and exam_row["tests_count"] == 1
    for cid in (w.exam.id, lc.id):
        assert "exam_course_id" not in await get(api, s, f"/catalog/courses/{cid}")
    assert (await get(api, s, f"/catalog/courses/{w.exam.id}"))["lessons_count"] == 3
    # «Выбрать» joins the exam only
    await join(api, db, w, s)
    assert students_in(db, lc) == 0
