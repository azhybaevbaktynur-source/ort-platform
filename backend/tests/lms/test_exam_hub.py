"""Exam space E4 (docs/phases/EXAM_SPACE_DESIGN.md B.1 «Sidebar and hub», «Catalog», C.5 E4; owner answer Q6): the hub's
exam cards, the bootstrap without `lesson_courses`, the catalog rule and the landing's redirect data.

Flag off for the caller: every answer as before E4 (no `exams` key, `lesson_courses` kept, the lesson course a course
and a catalog entry with its own counts, no `exam_course_id` on its landing). Flag on: `student.courses` and the hub's
courses without the linked lesson courses of the caller's exams (a hand join without the exam stays a course), the exams
in enrolment order, one hub card per exam (progress over the lesson courses, «Далее» as the space's, the newest released
mock), a statement count that does not grow with the number of exams; the catalog without the implicit lesson courses,
the exam's card with their lessons and tests; the landing of such a course names the exam. Authorization is unchanged:
nobody reads another student's cards; the landing is the same catalog scope."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import event

from app.core.config import settings
from app.db import session as db_session
from app.lms.core.models import utcnow
from app.lms.home.schemas import HOME_EXAM_KEYS, HOME_KEYS
from app.lms.organizations.ids import platform_org_id
from tests.lms.factories import make_attempt, make_course, make_user
from tests.lms.gradebook_support import no_scored_hooks  # noqa: F401
from tests.lms.modules_support import make_item as module_item, make_module, make_page, record_fact
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401
from tests.lms.test_exam_space import enr_of, full_result, join, mock, world

pytestmark = pytest.mark.usefixtures("no_scored_hooks")


@pytest.fixture
def flag_on(monkeypatch):
    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "on")


def lessons(db, w, course=None, n=2, *, requirement=True):
    course = course or w.lc
    m = make_module(db, course, w.admin, title={"ru": "Чтение"}, subject="reading")
    return [module_item(db, m, make_page(db, course, w.admin, language="ru", title=f"Урок {i}"),
                        **({"requirement": ("view",)} if requirement else {})) for i in range(n)]


def other_exam(db, w, title="ОРТ (кырг)"):
    """A second exam with its own lesson course."""
    exam = make_course(db, w.admin, title={"ru": title}, languages=["ru"], default_language="ru", status="published",
                       visibility="catalog", enrollment_mode="open", organization_id=platform_org_id(),
                       template_key="ort", template_version=1, template_locked=True, published_at=utcnow(),
                       listing="listed")
    lc = make_course(db, w.admin, title={"ru": f"Подготовка {title}"}, languages=["ru"], default_language="ru",
                     status="published", visibility="catalog", enrollment_mode="open",
                     organization_id=platform_org_id(), published_at=utcnow(), listing="listed", exam_course_id=exam.id)
    return exam, lc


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


# ------------------------------------------------------------------ flag off: as before

async def test_flag_off_answers_are_unchanged(db, api):
    w = world(db)
    ort_family(db, w.exam, w.lc)
    lessons(db, w)
    s = await join(api, db, w)
    boot = await get(api, s, "/me/bootstrap", include="home")
    assert "exams" not in boot["student"] and "exams" not in boot["home"]
    assert set(boot["home"]) == HOME_KEYS
    # the implicit row is invisible with the flag off (E1): no lesson course anywhere, `lesson_courses` kept
    assert str(w.exam.id) in ids(boot["student"]["courses"]) and str(w.lc.id) not in ids(boot["student"]["courses"])
    assert ids(boot["student"]["lesson_courses"][str(w.exam.id)]) == [str(w.lc.id)]
    assert set(await get(api, s, "/me/home")) == HOME_KEYS
    # the catalog: the lesson course is an entry with its own counts, the exam its own; the landing has no exam
    page = (await get(api, s, "/catalog/courses", exam="ort", limit=48))["items"]
    by = {c["id"]: c for c in page}
    assert str(w.lc.id) in by and by[str(w.lc.id)]["lessons_count"] == 2 and by[str(w.exam.id)]["lessons_count"] == 0
    fams = await get(api, s, "/catalog/exams")
    assert str(w.lc.id) in ids(fams[0]["courses"])
    landing = await get(api, s, f"/catalog/courses/{w.lc.id}")
    assert "exam_course_id" not in landing


async def test_flag_off_and_on_differ_only_where_designed(db, api, monkeypatch):
    """Same data, flag off then on: the off answer has exactly the keys it had; on adds `exams`, drops
    `lesson_courses`."""
    w = world(db)
    lessons(db, w)
    s = await join(api, db, w)
    off = await get(api, s, "/me/bootstrap")
    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "on")
    on = await get(api, s, "/me/bootstrap")
    assert set(off["student"]) == {"courses", "access", "lesson_courses"}
    assert set(on["student"]) == {"courses", "access", "exams"}
    assert off["student"]["access"] == on["student"]["access"]
    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "off")
    assert await get(api, s, "/me/bootstrap") == off


# ------------------------------------------------------------------ bootstrap and hub with the flag on

async def test_bootstrap_drops_linked_lesson_courses_keeps_a_hand_join(db, api, flag_on):
    w = world(db)
    s = await join(api, db, w)
    exam2, lc2 = other_exam(db, w)
    r = await api.call(s, "POST", f"/courses/{lc2.id}/join")  # by hand, without its exam
    assert r.status_code == 200, r.text
    boot = await get(api, s, "/me/bootstrap")
    courses = ids(boot["student"]["courses"])
    assert str(w.exam.id) in courses and str(w.lc.id) not in courses and str(lc2.id) in courses
    assert "lesson_courses" not in boot["student"]
    assert boot["student"]["exams"] == [{"id": str(w.exam.id), "lesson_course_ids": [str(w.lc.id)]}]
    # `/me/home/courses` and the hub's cards follow the same rule
    assert ids((await get(api, s, "/me/home/courses", limit=50))["items"]) == courses
    hub = await get(api, s, "/me/home")
    assert str(w.lc.id) not in ids(hub["courses"]) and str(lc2.id) in ids(hub["courses"])
    assert hub["courses_total"] == len(courses)
    # joining the second exam moves its lesson course inside it
    await join(api, db, type("X", (), {"exam": exam2})(), s)
    boot = await get(api, s, "/me/bootstrap")
    assert str(lc2.id) not in ids(boot["student"]["courses"])
    assert [e["id"] for e in boot["student"]["exams"]] == [str(w.exam.id), str(exam2.id)]


async def test_exams_in_enrolment_order(db, api, flag_on):
    w = world(db)
    exam2, _lc2 = other_exam(db, w)
    s = make_user(db)
    await join(api, db, type("X", (), {"exam": exam2})(), s)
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


async def test_hub_card_progress_next_and_last_mock(db, api, flag_on):
    w = world(db)
    items = lessons(db, w, n=3)
    s = await join(api, db, w)
    card = (await get(api, s, "/me/home"))["exams"][0]
    assert set(card) == HOME_EXAM_KEYS
    assert card["exam_course_id"] == str(w.exam.id) and card["lesson_course_ids"] == [str(w.lc.id)]
    space = await get(api, s, f"/courses/{w.exam.id}/space")
    # «Далее» is the space's
    assert card["next"]["kind"] == space["next"]["kind"] == "lesson"
    assert card["next"]["item_id"] == space["next"]["item_id"] == str(items[0].id)
    assert card["last_mock"] is None
    # after the modules page stored the caches: progress over the lesson course, the next lesson moves on
    assert (await api.call(s, "GET", f"/courses/{w.lc.id}/modules")).status_code == 200
    record_fact(db, enr_of(db, w.lc, s), items[0])
    assert (await api.call(s, "GET", f"/courses/{w.lc.id}/modules")).status_code == 200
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
        record_fact(db, enr_of(db, w.lc, s), it)
    assert (await api.call(s, "GET", f"/courses/{w.lc.id}/modules")).status_code == 200
    card = (await get(api, s, "/me/home"))["exams"][0]
    space = await get(api, s, f"/courses/{w.exam.id}/space")
    assert card["next"]["kind"] == space["next"]["kind"] == "mock"  # no lesson left: the mock again
    assert card["next"]["assessment_id"] == str(a.id)


async def test_hub_card_pro_lesson_and_open_path(db, api, flag_on):
    w = world(db, lesson=False)
    s = await join(api, db, w)
    card = (await get(api, s, "/me/home"))["exams"][0]
    assert card["next"]["kind"] == "open_path" and card["progress"] is None and card["lesson_course_ids"] == []
    w2 = world(db)
    paid = make_module(db, w2.lc, w2.admin, title={"ru": "Математика"}, subject="math", access_tier="paid")
    item = module_item(db, paid, make_page(db, w2.lc, w2.admin, language="ru", title="Pro"))
    s2 = await join(api, db, w2)
    card = (await get(api, s2, "/me/home"))["exams"][0]
    assert card["next"] == {**card["next"], "kind": "pro", "item_id": str(item.id), "locked": True}
    assert card["next"]["link"] is None and str(item.page_id) not in str(card)  # CP-1 (M1)


async def test_hub_card_follows_the_study_plan(db, api, flag_on, monkeypatch):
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


async def test_hub_is_the_callers_own(db, api, flag_on):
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


async def test_hub_statement_count_does_not_grow_with_exams(db, api, flag_on):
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
        exam, lc = other_exam(db, w, title=f"Экзамен {i}")
        m = make_module(db, lc, w.admin, title={"ru": "М"}, subject="grammar")
        module_item(db, m, make_page(db, lc, w.admin, language="ru", title="Урок"))
        await join(api, db, type("X", (), {"exam": exam})(), s)
    four, body = await count(s)
    assert len(body["exams"]) == 4 and all(e["next"]["kind"] == "lesson" for e in body["exams"])
    assert one == four, (one, four)


# ------------------------------------------------------------------ catalog

async def test_catalog_one_exam_entry_with_counts_and_landing_redirect(db, api, flag_on):
    w = world(db)
    ort_family(db, w.exam, w.lc)
    lessons(db, w, n=3)
    mock(db, w)
    s = make_user(db)
    page = (await get(api, s, "/catalog/courses", exam="ort", limit=48))["items"]
    by = {c["id"]: c for c in page}
    assert str(w.lc.id) not in by
    assert by[str(w.exam.id)]["lessons_count"] == 3 and by[str(w.exam.id)]["tests_count"] == 1
    assert str(w.lc.id) not in ids((await get(api, s, "/catalog/courses", limit=48))["items"])
    fam = (await get(api, s, "/catalog/exams"))[0]["courses"]
    exam_row = next(c for c in fam if c["id"] == str(w.exam.id))
    assert str(w.lc.id) not in ids(fam) and exam_row["lessons_count"] == 3 and exam_row["tests_count"] == 1
    landing = await get(api, s, f"/catalog/courses/{w.lc.id}")
    assert landing["exam_course_id"] == str(w.exam.id)
    exam_landing = await get(api, s, f"/catalog/courses/{w.exam.id}")
    assert "exam_course_id" not in exam_landing and exam_landing["lessons_count"] == 3
    # «Выбрать» joins the exam only; the lesson course follows (implicit row)
    await join(api, db, w, s)
    assert enr_of(db, w.lc, s).source == "exam"


async def test_catalog_keeps_unlinked_and_not_joinable_lesson_courses(db, api, flag_on):
    w = world(db)
    s = make_user(db)
    plain = make_course(db, w.admin, title={"ru": "Свой курс"}, languages=["ru"], default_language="ru",
                        status="published", visibility="catalog", enrollment_mode="open",
                        organization_id=platform_org_id(), published_at=utcnow(), listing="listed")
    coded = make_course(db, w.admin, title={"ru": "По коду"}, languages=["ru"], default_language="ru",
                        status="published", visibility="catalog", enrollment_mode="invite_code",
                        organization_id=platform_org_id(), published_at=utcnow(), listing="listed",
                        exam_course_id=w.exam.id)
    shown = ids((await get(api, s, "/catalog/courses", limit=48))["items"])
    assert str(plain.id) in shown and str(coded.id) in shown and str(w.lc.id) not in shown
    assert "exam_course_id" not in await get(api, s, f"/catalog/courses/{plain.id}")
    # an exam that is no longer live: its lesson course is an entry again
    w.exam.status = "concluded"
    db.commit()
    assert str(w.lc.id) in ids((await get(api, s, "/catalog/courses", limit=48))["items"])


async def test_catalog_rule_follows_the_viewers_flag(db, api, monkeypatch):
    w = world(db)
    on, off = make_user(db), make_user(db)
    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "allowlist")
    r = await api.call(w.admin, "PUT", "/admin/features/exam-space", json={"user_ids": [on.id]})
    assert r.status_code == 200, r.text
    assert str(w.lc.id) not in ids((await get(api, on, "/catalog/courses", limit=48))["items"])
    assert str(w.lc.id) in ids((await get(api, off, "/catalog/courses", limit=48))["items"])
    assert (await get(api, on, f"/catalog/courses/{w.lc.id}"))["exam_course_id"] == str(w.exam.id)
    assert "exam_course_id" not in await get(api, off, f"/catalog/courses/{w.lc.id}")
