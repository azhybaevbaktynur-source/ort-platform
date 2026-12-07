"""«Прогресс»: `GET /courses/{exam}/progress` and the exam scope of the mistakes / saved lists (docs/phases/
EXAM_SPACE_DESIGN.md B.4, B.5, C.2, C.4; owner answers Q4, Q5, Q9 of 2026-12-07). Slice E3.

The flag and course.read; the shape (parts in the profile's order, no mastery); accuracy per part over the exam and its
lesson courses (math split by question type, the rated threshold, the 90-day window); cross-course numbers equal the
sum of the per-course ones; the part's mock values, topics and practice set; history, goal, forecast; the mistakes and
saved lists with `scope=exam` and any `section`; isolation between students; a statement count flat in data size; the
forecast label and help text take their numbers as parameters (en/ky/ru)."""
from __future__ import annotations

import json
import re
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import event

from app.core.config import settings
from app.core.route_inventory import ROUTE_POLICIES
from app.db import session as db_session
from app.lms.assignments.sync import mirror_from_assessment
from app.lms.attempts.models import AttemptItem
from app.lms.content.models import QuestionVersion
from app.lms.core import clock
from app.lms.exam_prep import space as space_svc
from app.lms.exam_prep.space_schemas import EXAM_PROGRESS_KEYS, PROGRESS_PART_KEYS
from app.lms.grading.schemes import get_version_data
from app.lms.grading.seeds import ORT_MAIN_V1_ID
from app.lms.progress import service as progress_svc
from app.lms.student_view.allowlist import TEST_STUDENT_ROUTES
from app.lms.taxonomy.profiles.ort import ORT_PROFILE
from tests.lms.factories import (
    make_assessment, make_assessment_version, make_attempt, make_attempt_section, make_bank,
    make_item, make_question, make_section,
)
from tests.lms.grading_support import grading_plan  # noqa: F401
from tests.lms.gradebook_support import grade_row, graded_assessment, no_scored_hooks, publish  # noqa: F401
from tests.lms.modules_support import make_item as module_item, make_module, make_page, record_fact
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401
from tests.lms.test_exam_space import PART_KEYS, enr_of, join, world

pytestmark = pytest.mark.usefixtures("no_scored_hooks", "grading_plan")

P = "/courses/{}/progress"
I18N = Path(__file__).resolve().parents[3] / "frontend" / "src" / "lib" / "i18n"


@pytest.fixture
def flag_on(monkeypatch):
    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "on")


async def progress(api, user, w, ok=200):
    r = await api.call(user, "GET", P.format(w.exam.id))
    assert r.status_code == ok, r.text
    return r.json()


def parts_of(body):
    return {p["key"]: p for p in body["parts"]}


def answers(db, assessment, version, user, course, question, n, correctness, *, attempt_no, days_ago=1,
            flagged=False):
    """A graded attempt of `user` in `course` with `n` answers of `question` (all `correctness`)."""
    qv = db.get(QuestionVersion, question.current_version_id)
    att = make_attempt(db, assessment, version, user, enrollment=enr_of(db, course, user), items=n,
                       question_version=qv, status="graded", submitted_at=clock.now() - timedelta(days=days_ago),
                       raw_score=Decimal(0), attempt_no=attempt_no)
    for pos in range(1, n + 1):
        it = db.get(AttemptItem, (att.id, pos))
        it.correctness, it.answered_at, it.flagged = correctness, clock.now() - timedelta(days=days_ago), flagged
    db.commit()
    return att


def listable(db, course, actor, question, *, n=1):
    """A published test of `course` whose version plan has `n` slots of `question` (the mistakes and saved lists
    render the review item from the plan)."""
    qv = str(question.current_version_id)
    a = make_assessment(db, course, actor, title={"ru": "Тест"})
    lang = a.languages[0]
    slots = [{"slot": k, "section_pos": 1, "item_id": f"it{k}", "kind": "question", "qv": qv, "pv": None,
              "points": "1", "block": k} for k in range(1, n + 1)]
    v = make_assessment_version(db, a, actor, snapshot={
        "schema": 1, "languages": [lang], "navigation": "free", "time_limit_s": None, "shuffle_items": False,
        "shuffle_choices": False, "item_count": n, "points_possible": str(n),
        "sections": [{"pos": 1, "key": None, "title": None, "instructions": None, "time_limit_s": None,
                      "rules": {}}], "slots": {lang: slots}})
    return a, v


def lesson_check(db, w):
    """A math module of the lesson course with a lesson check (the module subject gives the part)."""
    math = make_module(db, w.lc, w.admin, title={"ru": "Математика"}, subject="math")
    check = make_assessment(db, w.lc, w.admin, placement="lesson", title={"ru": "Проверка"})
    cv = make_assessment_version(db, check, w.admin)
    module_item(db, math, mirror_from_assessment(db, check))
    db.commit()
    return math, check, cv


def ort_mock(db, w):
    return graded_assessment(db, w.exam, w.admin, points=10, scheme_version_id=ORT_MAIN_V1_ID, preset="ort_main",
                             title={"ru": "Пробный"}, allowed_attempts=-1)


SUBS: dict = {}


def scored_mock(db, w, a, v, user, value, *, sections, attempt_no, days_ago=1):
    """A usable full mock with per-section scaled values (`sections`: one value per part, profile order)."""
    enr = enr_of(db, w.exam, user)
    att, sub = grade_row(db, a, v, enr, user, 5, display_value=Decimal(str(value)), scheme_version_id=ORT_MAIN_V1_ID,
                         attempt_no=attempt_no, sub=SUBS.get((a.id, user.id)),
                         submitted_at=clock.now() - timedelta(days=days_ago),
                         sections=[{"pos": i + 1, "display_value": str(x)} for i, x in enumerate(sections)])
    SUBS[(a.id, user.id)] = sub
    att.result = {"sections": [{"pos": i + 1, "key": k, "raw": "1", "possible": "2", "answered": 10, "correct": 1}
                               for i, k in enumerate(PART_KEYS)], "pending_review": 0}
    db.commit()
    for pos in range(1, len(PART_KEYS) + 1):
        make_attempt_section(db, att, pos, closed_at=clock.now(), close_reason="submit")
    return att


# ------------------------------------------------------------------ routes, flag, access

def test_route_is_declared():
    assert ROUTE_POLICIES[("GET", "/api/v1/courses/{course_id}/progress")] == "course:course.read"
    assert ("GET", "/api/v1/courses/{course_id}/progress") in TEST_STUDENT_ROUTES


async def test_flag_off_is_404_and_the_course_lists_stay(db, api):
    w = world(db)
    s = await join(api, db, w)
    await progress(api, s, w, ok=404)  # default: off
    for path in ("mistakes", "saved"):
        r = await api.call(s, "GET", f"/courses/{w.exam.id}/my/{path}", params={"scope": "exam"})
        assert r.status_code == 404, r.text
        r = await api.call(s, "GET", f"/courses/{w.exam.id}/my/{path}")
        assert r.status_code == 200 and r.json()["items"] == []


async def test_course_read_and_exam_courses_only(db, api, flag_on):
    w = world(db)
    s = await join(api, db, w)
    stranger = await join(api, db, world(db))  # a student of another exam
    r = await api.call(stranger, "GET", P.format(w.exam.id))
    assert r.status_code == 403 and r.json()["error"]["code"] == "not_enrolled"
    r = await api.call(s, "GET", P.format(w.lc.id))
    assert r.status_code == 404 and r.json()["error"]["code"] == "exam_prep_not_available"
    r = await api.call(s, "GET", f"/courses/{w.lc.id}/my/mistakes", params={"scope": "exam"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "exam_prep_not_available"


async def test_shape(db, api, flag_on):
    w = world(db, lesson=False)
    s = await join(api, db, w)
    body = await progress(api, s, w)
    assert set(body) == EXAM_PROGRESS_KEYS
    assert [p["key"] for p in body["parts"]] == list(PART_KEYS)
    for p in body["parts"]:
        assert set(p) == PROGRESS_PART_KEYS and "mastery" not in p
        assert p["accuracy"] == {"graded": 0, "correct": 0.0, "value": None, "rated": False}
        assert p["mocks"] == [] and p["topics"] == [] and p["practice_assessment_id"] is None
    assert body["forecast"] is None and body["history"] == [] and body["open_mistakes"] == 0
    assert body["forecast_rules"] == {"window_days": 60, "max_mocks": 3, "single_half_width": 15,
                                     "min_half_width": 10}  # Q4, from `exam_prep.forecast`
    lo, hi = get_version_data(db, ORT_MAIN_V1_ID).scale_min, get_version_data(db, ORT_MAIN_V1_ID).scale_max
    assert body["goal"] == {"target_score": None, "scale_min": str(lo), "scale_max": str(hi)}


# ------------------------------------------------------------------ accuracy per part

async def test_accuracy_per_part_over_the_exam_and_its_lesson_courses(db, api, flag_on):
    w = world(db)
    math, check, cv = lesson_check(db, w)
    page = module_item(db, math, make_page(db, w.lc, w.admin, language="ru", title="A"))
    s = await join(api, db, w)
    record_fact(db, enr_of(db, w.lc, s), page)
    lbank = make_bank(db, w.lc, w.admin)
    comp = make_question(db, lbank, w.admin, type="comparison", topic="Дроби")
    choice = make_question(db, lbank, w.admin, topic="Уравнения")
    answers(db, check, cv, s, w.lc, comp, 6, "correct", attempt_no=1)
    answers(db, check, cv, s, w.lc, choice, 4, "incorrect", attempt_no=2)
    answers(db, check, cv, s, w.lc, comp, 5, "incorrect", attempt_no=3, days_ago=100)  # outside 90 days
    # a test of the exam course whose questions carry the part key
    ebank = make_bank(db, w.exam, w.admin)
    reading = make_question(db, ebank, w.admin, section="reading", topic="Главная мысль")
    t, tv = graded_assessment(db, w.exam, w.admin, points=1, title={"ru": "Тест"})
    answers(db, t, tv, s, w.exam, reading, 3, "partial", attempt_no=1)
    parts = parts_of(await progress(api, s, w))
    assert parts["math_1"]["accuracy"] == {"graded": 6, "correct": 6.0, "value": 1.0, "rated": False}
    assert parts["math_2"]["accuracy"] == {"graded": 4, "correct": 0.0, "value": 0.0, "rated": False}
    assert parts["reading"]["accuracy"] == {"graded": 3, "correct": 1.5, "value": 0.5, "rated": False}
    assert parts["math_1"]["lessons"] == parts["math_2"]["lessons"] == {"done": 1, "total": 1}  # the check is no lesson
    assert parts["grammar"]["accuracy"]["value"] is None and parts["grammar"]["lessons"] == {"done": 0, "total": 0}
    assert [t["topic"] for t in parts["math_1"]["topics"]] == ["Дроби"]
    assert [t["topic"] for t in parts["math_2"]["topics"]] == ["Уравнения"]
    answers(db, check, cv, s, w.lc, comp, 4, "partial", attempt_no=4)  # math_1 reaches 10 graded answers
    parts = parts_of(await progress(api, s, w))
    assert parts["math_1"]["accuracy"] == {"graded": 10, "correct": 8.0, "value": 0.8, "rated": True}
    # «Сегодня» shows the same numbers (one definition)
    today = {p["key"]: p for p in (await api.call(s, "GET", f"/courses/{w.exam.id}/space")).json()["parts"]}
    assert all(today[k]["accuracy"] == parts[k]["accuracy"] for k in PART_KEYS)


async def test_cross_course_numbers_are_the_sum_of_the_per_course_ones(db, api, flag_on):
    w = world(db)
    _math, check, cv = lesson_check(db, w)
    s = await join(api, db, w)
    lbank, ebank = make_bank(db, w.lc, w.admin), make_bank(db, w.exam, w.admin)
    comp = make_question(db, lbank, w.admin, section="math_1")  # the section key decides the part
    choice = make_question(db, lbank, w.admin)
    em1 = make_question(db, ebank, w.admin, section="math_1")
    t, tv = listable(db, w.exam, w.admin, em1, n=4)
    lt, ltv = listable(db, w.lc, w.admin, comp, n=3)
    answers(db, lt, ltv, s, w.lc, comp, 3, "incorrect", attempt_no=1)
    answers(db, check, cv, s, w.lc, choice, 2, "correct", attempt_no=2)
    answers(db, t, tv, s, w.exam, em1, 4, "correct", attempt_no=1)
    answers(db, t, tv, s, w.exam, em1, 1, "incorrect", attempt_no=2)
    now = clock.now()
    courses = [w.exam.id, w.lc.id]
    visible = progress_svc.visible_assessments_in(db, courses, s.id, now)
    both = space_svc._accuracy_by_part(db, s.id, courses, visible, now, ORT_PROFILE)
    per = [space_svc._accuracy_by_part(db, s.id, [c], progress_svc.visible_assessments_in(db, [c], s.id, now), now,
                                       ORT_PROFILE) for c in courses]
    for k in PART_KEYS:
        assert both[k] == [per[0][k][0] + per[1][k][0], per[0][k][1] + per[1][k][1]], k
    assert both["math_1"] == [4.0, 8]
    body = await progress(api, s, w)
    open_each = [progress_svc.count_open(db, s.id, c, list(progress_svc.visible_assessments_in(db, [c], s.id, now)))
                 for c in courses]
    assert body["open_mistakes"] == sum(open_each) == 2  # the latest answer of each question, per course
    assert parts_of(body)["math_1"]["open_mistakes"] == 2  # both questions carry the math_1 section
    assert parts_of(body)["reading"]["open_mistakes"] == 0
    # the exam-scope mistakes list holds both courses' mistakes, with their course
    r = await api.call(s, "GET", f"/courses/{w.exam.id}/my/mistakes", params={"scope": "exam"})
    assert r.status_code == 200, r.text
    assert sorted(m["course_id"] for m in r.json()["items"]) == sorted([str(w.exam.id), str(w.lc.id)])
    r = await api.call(s, "GET", f"/courses/{w.exam.id}/my/mistakes")
    assert [m["course_id"] for m in r.json()["items"]] == [str(w.exam.id)]


# ------------------------------------------------------------------ mocks, topics, practice, history, goal

async def test_mock_sections_forecast_history_and_goal(db, api, flag_on):
    w = world(db, lesson=False)
    s = await join(api, db, w)
    a, v = ort_mock(db, w)
    for n in range(4):  # four usable mocks: the part shows the newest three, oldest first
        scored_mock(db, w, a, v, s, 140 + 10 * n, sections=[100 + n, 110 + n, 120 + n, 130 + n, 140 + n],
                    attempt_no=n + 1, days_ago=10 - n)
    r = await api.call(s, "PUT", f"/courses/{w.exam.id}/exam-prep/goal", json={"target_score": 180})
    assert r.status_code == 200, r.text
    body = await progress(api, s, w)
    m1 = parts_of(body)["math_1"]["mocks"]
    assert [Decimal(x["value"]) for x in m1] == [Decimal(101), Decimal(102), Decimal(103)]
    assert [Decimal(x["value"]) for x in parts_of(body)["grammar"]["mocks"]] == [Decimal(141), Decimal(142),
                                                                                  Decimal(143)]
    assert body["forecast"]["based_on"] == 3 and body["forecast"]["low"] < body["forecast"]["high"]
    assert [Decimal(p["value"]) for p in body["history"]] == [Decimal(140), Decimal(150), Decimal(160), Decimal(170)]
    assert body["goal"]["target_score"] == 180
    today = (await api.call(s, "GET", f"/courses/{w.exam.id}/space")).json()
    assert today["forecast"] == body["forecast"]


async def test_weak_topics_rated_first_and_practice_target(db, api, flag_on):
    w = world(db, lesson=False)
    s = await join(api, db, w)
    bank = make_bank(db, w.exam, w.admin)
    t, tv = graded_assessment(db, w.exam, w.admin, points=1, title={"ru": "Тест"})
    strong = make_question(db, bank, w.admin, section="analogies", topic="Синонимы")
    weak = make_question(db, bank, w.admin, section="analogies", topic="Антонимы")
    few = make_question(db, bank, w.admin, section="analogies", topic="Части")
    answers(db, t, tv, s, w.exam, strong, 5, "correct", attempt_no=1)
    answers(db, t, tv, s, w.exam, weak, 5, "incorrect", attempt_no=2)
    answers(db, t, tv, s, w.exam, few, 2, "incorrect", attempt_no=3)
    p = make_assessment(db, w.exam, w.admin, is_practice=True, title={"ru": "Практика"})
    make_item(db, p, make_section(db, p), kind="pick", pick_bank_id=bank.id, pick_count=3,
              pick_filter={"section": "analogies"})
    publish(db, p, w.admin, 3)
    parts = parts_of(await progress(api, s, w))
    topics = parts["analogies"]["topics"]
    assert [t["topic"] for t in topics] == ["Антонимы", "Синонимы", "Части"]
    assert [t["rated"] for t in topics] == [True, True, False]
    assert parts["analogies"]["practice_assessment_id"] == str(p.id)
    assert parts["reading"]["practice_assessment_id"] is None and parts["reading"]["topics"] == []


async def test_g2_linked_topics_group_by_id_with_titles_in_the_reader_language(db, api, flag_on):
    from app.lms.taxonomy.models import TaxonomyTopic

    w = world(db, lesson=False)
    s = await join(api, db, w)
    topic = TaxonomyTopic(profile_key="ort", part_key="analogies", key="ort.analogies.e3",
                          title={"ru": "Синонимы", "ky": "Синонимдер", "en": "Synonyms"}, aliases=[], position=1)
    db.add(topic)
    db.commit()
    bank = make_bank(db, w.exam, w.admin)
    t, tv = graded_assessment(db, w.exam, w.admin, points=1, title={"ru": "Тест"})
    ru_text = make_question(db, bank, w.admin, section="analogies", topic="синонимы", topic_id=topic.id)
    ky_text = make_question(db, bank, w.admin, section="analogies", topic="синонимдер", topic_id=topic.id)
    free = make_question(db, bank, w.admin, section="analogies", topic="Без связи")
    answers(db, t, tv, s, w.exam, ru_text, 3, "correct", attempt_no=1)
    answers(db, t, tv, s, w.exam, ky_text, 3, "incorrect", attempt_no=2)
    answers(db, t, tv, s, w.exam, free, 2, "correct", attempt_no=3)
    for lang, title in (("ky", "Синонимдер"), ("en", "Synonyms"), (None, "Синонимы")):
        r = await api.call(s, "GET", P.format(w.exam.id), params={"lang": lang} if lang else None)
        topics = parts_of(r.json())["analogies"]["topics"]
        assert [(x["topic"], x["topic_id"], x["graded"]) for x in topics] == [
            (title, str(topic.id), 6), ("Без связи", None, 2)], lang  # one topic for both texts; rated first


# ------------------------------------------------------------------ mistakes / saved: scope and section

async def test_mistakes_and_saved_scope_exam_and_any_section(db, api, flag_on):
    w = world(db)
    _math, check, cv = lesson_check(db, w)
    s = await join(api, db, w)
    lbank, ebank = make_bank(db, w.lc, w.admin), make_bank(db, w.exam, w.admin)
    organic = make_question(db, lbank, w.admin, section="Органика")
    reading = make_question(db, ebank, w.admin, section="reading")
    t, tv = listable(db, w.exam, w.admin, reading)
    lt, ltv = listable(db, w.lc, w.admin, organic)
    answers(db, lt, ltv, s, w.lc, organic, 1, "incorrect", attempt_no=1, flagged=True)
    answers(db, t, tv, s, w.exam, reading, 1, "incorrect", attempt_no=1, flagged=True)
    base = f"/courses/{w.exam.id}/my"
    for path in ("mistakes", "saved"):
        items = (await api.call(s, "GET", f"{base}/{path}", params={"scope": "exam"})).json()["items"]
        assert sorted(i["section"] for i in items) == sorted(["Органика", "reading"]), path
        items = (await api.call(s, "GET", f"{base}/{path}", params={"scope": "exam", "section": "Органика"})).json()
        assert [(i["section"], i["course_id"]) for i in items["items"]] == [("Органика", str(w.lc.id))], path
        items = (await api.call(s, "GET", f"{base}/{path}", params={"section": "Органика"})).json()["items"]
        assert items == [], path  # the exam course alone has none of that section
        r = await api.call(s, "GET", f"{base}/{path}", params={"section": "x" * 65})
        assert r.status_code == 422, path


# ------------------------------------------------------------------ isolation, statements

async def test_students_see_only_their_own(db, api, flag_on):
    w = world(db)
    a_user, b_user = await join(api, db, w), await join(api, db, w)
    bank = make_bank(db, w.lc, w.admin)
    q = make_question(db, bank, w.admin, section="math_1", topic="Дроби")
    lt, ltv = listable(db, w.lc, w.admin, q, n=3)
    answers(db, lt, ltv, a_user, w.lc, q, 3, "incorrect", attempt_no=1, flagged=True)
    for path in ("mistakes", "saved"):
        r = await api.call(a_user, "GET", f"/courses/{w.exam.id}/my/{path}", params={"scope": "exam"})
        assert r.status_code == 200 and len(r.json()["items"]) >= 1, path
    m, mv = ort_mock(db, w)
    scored_mock(db, w, m, mv, a_user, 200, sections=[1, 2, 3, 4, 5], attempt_no=1)
    a_body = await progress(api, a_user, w)
    assert a_body["open_mistakes"] == 1 and a_body["forecast"] and a_body["history"]
    b_body = await progress(api, b_user, w)
    assert b_body["open_mistakes"] == 0 and b_body["forecast"] is None and b_body["history"] == []
    assert all(p["accuracy"]["graded"] == 0 and p["mocks"] == [] and p["topics"] == [] for p in b_body["parts"])
    for path in ("mistakes", "saved"):
        r = await api.call(b_user, "GET", f"/courses/{w.exam.id}/my/{path}", params={"scope": "exam"})
        assert r.status_code == 200 and r.json()["items"] == [], path


async def test_statement_count_does_not_grow_with_data(db, api, flag_on):
    w = world(db)
    _math, check, cv = lesson_check(db, w)
    s = await join(api, db, w)
    m, mv = ort_mock(db, w)
    bank = make_bank(db, w.lc, w.admin)

    async def count():
        seen = []

        def on(conn, cursor, statement, params, context, executemany):
            if "rate_limit_buckets" not in statement and not statement.strip().upper().startswith("PRAGMA"):
                seen.append(statement)

        event.listen(db_session.engine, "before_cursor_execute", on)
        try:
            await progress(api, s, w)
        finally:
            event.remove(db_session.engine, "before_cursor_execute", on)
        return len(seen)

    q0 = make_question(db, bank, w.admin, type="comparison", topic="T0")
    answers(db, check, cv, s, w.lc, q0, 2, "incorrect", attempt_no=1)
    scored_mock(db, w, m, mv, s, 150, sections=[1, 2, 3, 4, 5], attempt_no=1)
    get_version_data(db, ORT_MAIN_V1_ID)  # the scale's scheme version: an immutable cached read
    first = await count()
    for i in range(3):
        mm = make_module(db, w.lc, w.admin, title={"ru": f"Чтение {i}"}, subject="reading")
        module_item(db, mm, make_page(db, w.lc, w.admin, language="ru", title=f"P{i}"))
        q = make_question(db, bank, w.admin, topic=f"T{i + 1}")
        answers(db, check, cv, s, w.lc, q, 3, "incorrect", attempt_no=2 + i)
        scored_mock(db, w, m, mv, s, 160 + i, sections=[1, 2, 3, 4, 5], attempt_no=2 + i)
    assert await count() == first
    assert first <= 24, first


# ------------------------------------------------------------------ the forecast label (Q4)

@pytest.mark.skipif(not I18N.exists(), reason="frontend dictionaries not in this checkout")
def test_forecast_label_and_help_take_their_numbers_as_parameters():
    for lang in ("en", "ky", "ru"):
        fc = json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))["exam"]["forecast"]
        assert "{low}" in fc["label"] and "{high}" in fc["label"], lang
        assert "BilimSpace" in fc["label"], lang
        assert not re.search(r"\d", re.sub(r"\{[a-zA-Z]+\}", "", fc["help"])), lang  # numbers are parameters
        assert all(p in fc["help"] for p in ("{mocks}", "{days}", "{one}", "{min}")), lang
