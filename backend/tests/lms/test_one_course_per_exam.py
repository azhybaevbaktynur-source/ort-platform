"""One course per exam language, slice 1 (docs/designs/one-course-per-exam.md): the code is correct in both states.

State A (today): the ORT exam course holds no module; lessons, lesson quizzes, reviews and videos live in a linked lesson
course (`exam_course_id`). State B (after the data move): they live in the exam course itself, nothing is linked, module
reviews have `placement = lesson`. "The lesson scope of an exam" = the exam itself + any still-linked course.

Covered: «Далее» of the space, Путь, the hub card's progress and step, the study plan (`review_first` with a review in
the lesson placement), plan coverage and the go-live gate's lesson count, Тесты = full mocks only (reviews, lesson
checks, diagnostic blocks and practice never listed, in both states), the review rule, lesson content on a locked ORT
course through the API, and the retired exam link."""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.lms.assessments.models import Assessment
from app.lms.courses.cover import card_extras
from app.lms.courses.service import course_features
from app.lms.modules.models import ModuleItem
from app.lms.plans import coverage
from app.lms.plans import gate as plan_gate
from app.lms.plans.review import is_review
from app.lms.taxonomy.models import ModuleTopic
from app.lms.taxonomy.profiles.ort import ORT_PROFILE
from tests.lms.diag_fixtures import make_diagnostic_set, make_topics
from tests.lms.factories import make_assessment, make_assessment_version
from tests.lms.gradebook_support import no_scored_hooks  # noqa: F401
from tests.lms.modules_support import (
    lesson_quiz, make_item as module_item, make_module, make_page, make_video, record_fact,
)
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401
from tests.lms.test_exam_space import enr_of, join, mock, space, world
from tests.lms.test_plan_d4 import flags, plan_rows  # noqa: F401

pytestmark = pytest.mark.usefixtures("no_scored_hooks", "clean_rate_limits")

PARTS = ORT_PROFILE.part_keys


@pytest.fixture
def flag_on(monkeypatch):
    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "on")


def lessons_in(db, w, course):
    """A module of `course` with two lesson pages (view requirement), an attached lesson check (5 questions), and a
    module review (15 questions, its own row); the review in `review_placement`."""
    m = make_module(db, course, w.admin, title={"ru": "Проценты"}, subject="math")
    p1 = module_item(db, m, make_page(db, course, w.admin, language="ru", title="Урок 1"), duration_s=120,
                     requirement=("view",))
    p2 = module_item(db, m, make_page(db, course, w.admin, language="ru", title="Урок 2"), duration_s=120,
                     requirement=("view",))
    check = lesson_quiz(db, course, w.admin, questions=5, title={"ru": "Проверка"})
    check_item = module_item(db, m, check, lesson_item_id=p1.id)
    return m, p1, p2, check, check_item


def review_in(db, w, course, m, placement):
    review = lesson_quiz(db, course, w.admin, questions=15, placement=placement, title={"ru": "Обзор модуля"})
    return review, module_item(db, m, review)


def state_b(db):
    """Lessons inside the exam course, nothing linked; the review in the lesson placement (after the data move)."""
    w = world(db, lesson=False)
    w.home = w.exam
    w.m, w.p1, w.p2, w.check, w.check_item = lessons_in(db, w, w.exam)
    w.review, w.review_item = review_in(db, w, w.exam, w.m, "lesson")
    return w


def state_a(db):
    """Lessons in a linked lesson course; the review in the tests placement (today)."""
    w = world(db)
    w.home = w.lc
    w.m, w.p1, w.p2, w.check, w.check_item = lessons_in(db, w, w.lc)
    w.review, w.review_item = review_in(db, w, w.lc, w.m, "tests")
    return w


STATES = {"a": state_a, "b": state_b}


# ------------------------------------------------------------------ «Сегодня» «Далее», Путь, the hub

@pytest.mark.parametrize("state", ["a", "b"])
async def test_space_next_offers_the_first_lesson(db, api, flag_on, state):
    w = STATES[state](db)
    s = await join(api, db, w)
    nxt = (await space(api, s, w))["next"]
    assert nxt == {**nxt, "kind": "lesson", "course_id": str(w.home.id), "module_id": str(w.m.id),
                   "item_id": str(w.p1.id)}
    # parts count the lessons of the scope (math counts for М1 and М2)
    parts = {p["key"]: p for p in (await space(api, s, w))["parts"]}
    assert parts["math_1"]["lessons"]["total"] == 2


async def test_state_b_path_lists_the_exam_modules(db, api, flag_on):
    w = state_b(db)
    s = await join(api, db, w)
    r = await api.call(s, "GET", f"/courses/{w.exam.id}/path")
    assert r.status_code == 200, r.text
    [block] = r.json()["courses"]
    assert block["id"] == str(w.exam.id) and not block.get("listing")
    [mod] = block["modules"]
    assert mod["id"] == str(w.m.id)
    ids = [i["id"] for i in mod["items"]]
    assert str(w.p1.id) in ids and str(w.review_item.id) in ids


async def test_state_a_path_has_no_empty_exam_block(db, api, flag_on):
    w = state_a(db)
    s = await join(api, db, w)
    r = await api.call(s, "GET", f"/courses/{w.exam.id}/path")
    assert [c["id"] for c in r.json()["courses"]] == [str(w.lc.id)]


@pytest.mark.parametrize("state", ["a", "b"])
async def test_hub_card_progress_and_next_over_the_scope(db, api, flag_on, state):
    w = STATES[state](db)
    s = await join(api, db, w)
    assert (await api.call(s, "GET", f"/courses/{w.home.id}/modules")).status_code == 200
    record_fact(db, enr_of(db, w.home, s), w.p1)
    assert (await api.call(s, "GET", f"/courses/{w.home.id}/modules")).status_code == 200
    card = (await api.call(s, "GET", "/me/home")).json()["exams"][0]
    assert card["exam_course_id"] == str(w.exam.id)
    assert card["lesson_course_ids"] == ([str(w.lc.id)] if state == "a" else [])
    assert card["progress"]["done"] == 1 and card["progress"]["total"] >= 2
    assert card["next"]["kind"] == "lesson" and card["next"]["item_id"] == str(w.p2.id)


# ------------------------------------------------------------------ the study plan

@pytest.mark.parametrize("state", ["a", "b"])
async def test_review_first_offers_the_module_review_not_the_check(db, api, flags, state):
    w = STATES[state](db)
    s = await join(api, db, w)
    plan_rows(db, w, s, [(w.m, "review_first", None)])
    nxt = (await space(api, s, w))["next"]
    assert nxt == {**nxt, "kind": "lesson", "module_id": str(w.m.id), "item_id": str(w.review_item.id)}
    assert nxt["link"]["assessment_id"] == str(w.review.assessment_id)
    # the hub walks the same plan (its `_plan_items` joins the plan rows of the exam's own modules too)
    card = (await api.call(s, "GET", "/me/home")).json()["exams"][0]
    assert card["next"]["item_id"] == str(w.review_item.id)


def test_review_rule():
    base = dict(kind="assignment", is_practice=False, status="published", preset="none", mock_preset="ort_main")
    assert is_review(placement="tests", lesson_item_id=None, questions=5, **base)
    assert is_review(placement="lesson", lesson_item_id=None, questions=15, **base)
    assert not is_review(placement="lesson", lesson_item_id=None, questions=5, **base)  # an unattached small check
    assert not is_review(placement="lesson", lesson_item_id="p1", questions=15, **base)  # attached to a lesson
    assert not is_review(placement="diagnostic", lesson_item_id=None, questions=15, **base)
    assert not is_review(placement="tests", lesson_item_id=None, questions=60, **{**base, "preset": "ort_main"})
    assert not is_review(placement="tests", lesson_item_id=None, questions=5, **{**base, "is_practice": True})


# ------------------------------------------------------------------ plan coverage and the gate

def _covered_world(db, w, course):
    """One module per part with a primary topic, a page and its attached video, in `course`; a diagnostic set and a
    published mock in the exam."""
    topics = make_topics(db, ORT_PROFILE, {p: 1 for p in PARTS})
    for t in topics:
        m = make_module(db, course, w.admin, subject={"math_1": "math", "math_2": "math"}.get(t.part_key, t.part_key))
        db.add(ModuleTopic(module_id=m.id, topic_id=t.id, role="primary"))
        page = module_item(db, m, make_page(db, course, w.admin, language="ru"))
        module_item(db, m, kind="video", video_id=make_video(db, course, w.admin).id, lesson_item_id=page.id)
    db.commit()
    make_diagnostic_set(db, w.exam, w.admin, topics)
    mk = make_assessment(db, w.exam, w.admin, preset="ort_main", languages=["ru"])
    make_assessment_version(db, mk, w.admin)


@pytest.mark.parametrize("linked", [True, False])
def test_coverage_counts_the_lessons_of_the_scope(db, linked):
    w = world(db, lesson=linked)
    _covered_world(db, w, w.lc if linked else w.exam)
    c = coverage.plan_coverage(db, w.exam)
    assert (c.lessons_total, c.lessons_without_video) == (5, 0)
    assert c.lesson_course_ids == ([w.lc.id] if linked else [])
    assert c.topics_without_primary_module == 0
    checks = {x.key: x for x in plan_gate.course_row(db, w.exam, None).checks}
    assert checks["videos"].ok and checks["coverage"].ok and checks["mock"].ok


# ------------------------------------------------------------------ Тесты = full mocks only

@pytest.mark.parametrize("state", ["a", "b"])
async def test_tests_lists_only_full_mocks(db, api, flag_on, state):
    w = STATES[state](db)
    a, _v = mock(db, w, allowed_attempts=-1)
    stray = make_assessment(db, w.exam, w.admin, placement="tests", title={"ru": "Тема"})  # a topic test left over
    make_assessment_version(db, stray, w.admin)
    practice = make_assessment(db, w.exam, w.admin, is_practice=True, title={"ru": "Практика"})
    make_assessment_version(db, practice, w.admin)
    diag = make_assessment(db, w.exam, w.admin, placement="diagnostic", diagnostic_form=1, diagnostic_part="math_1",
                           title={"ru": "Диагностика"})
    make_assessment_version(db, diag, w.admin)
    s = await join(api, db, w)
    r = await api.call(s, "GET", f"/courses/{w.exam.id}/exam-prep/library")
    assert r.status_code == 200, r.text
    assert [c["id"] for c in r.json()["items"]] == [str(a.id)]
    page = (await api.call(s, "GET", f"/courses/{w.exam.id}/exam-prep")).json()
    assert page["library_total"] == 1
    assert card_extras(db, [w.exam.id])[w.exam.id].tests_count == 1
    assert course_features(db, w.exam).tests is True
    # without a mock the exam has no Тесты at all (the review, the lesson check and the topic test are no tests)
    db.get(Assessment, a.id).status = "draft"
    db.commit()
    assert course_features(db, w.exam).tests is False
    assert card_extras(db, [w.exam.id])[w.exam.id].tests_count == 0


# ------------------------------------------------------------------ the template lock

async def test_locked_ort_course_takes_lesson_content_through_the_api(db, api):
    w = world(db, lesson=False)
    assert w.exam.template_locked
    c = f"/courses/{w.exam.id}"
    r = await api.call(w.admin, "POST", f"{c}/modules", json={"title": {"ru": "Проценты"}, "published": True,
                                                              "subject": "math"})
    assert r.status_code == 201, r.text
    mid = r.json()["id"]
    r = await api.call(w.admin, "POST", f"{c}/pages", json={"title": "Урок", "language": "ru", "body_md": "Текст",
                                                            "published": True})
    assert r.status_code == 201, r.text
    page_id = r.json()["id"]
    r = await api.call(w.admin, "POST", f"{c}/modules/{mid}/items",
                       json={"kind": "page", "page_id": page_id, "published": True})
    assert r.status_code == 201, r.text
    page_item = r.json()["id"]
    body = {"title": {"ru": "Проверка"}, "kind": "quiz", "quiz": {"languages": ["ru"], "placement": "lesson"}}
    r = await api.call(w.admin, "POST", f"{c}/modules/{mid}/quiz", json=body)
    assert r.status_code == 201, r.text
    quiz_item = r.json()["item"]["id"]
    assert r.json()["item"]["target"]["placement"] == "lesson"
    r = await api.call(w.admin, "PATCH", f"{c}/modules/{mid}/items/{quiz_item}", json={"lesson_item_id": page_item})
    assert r.status_code == 200, r.text
    video = make_video(db, w.exam, w.admin)  # the upload itself is the course_videos suite's (a real file)
    r = await api.call(w.admin, "POST", f"{c}/modules/{mid}/items",
                       json={"kind": "video", "video_id": str(video.id), "lesson_item_id": page_item,
                             "published": True})
    assert r.status_code == 201, r.text
    kinds = set(db.execute(select(ModuleItem.kind).where(ModuleItem.module_id == uuid.UUID(mid),
                                                         ModuleItem.deleted_at.is_(None))).scalars())
    assert kinds == {"page", "assignment", "video"}


# ------------------------------------------------------------------ topic estimates: a review keeps its evidence

@pytest.mark.parametrize("state", ["a", "b"])
def test_review_answers_keep_the_test_source_in_both_states(db, state):
    """State A: the review in `tests` in the linked lesson course; state B: in `lesson`, in the exam course. Its answers
    are `test` evidence (weight 0.8, external) either way, so the data move leaves the estimates unchanged; a lesson
    check stays `lesson` evidence."""
    from app.lms.assessments.models import AssessmentVersion
    from tests.lms import test_plan_d3 as d3

    w = d3.world(db)
    s = d3.student(db, w)
    home = w.lesson if state == "a" else w.exam
    m = make_module(db, home, w.owner, subject="math")
    asg = lesson_quiz(db, home, w.owner, questions=15, placement="tests" if state == "a" else "lesson",
                      languages=["ru"])
    module_item(db, m, asg)
    review = db.get(Assessment, asg.assessment_id)
    rv = db.get(AssessmentVersion, review.published_version_id)
    d3.answers(db, review, rv, s, [(w.q["math_1.t2"], "correct")] * 4)
    d3.answers(db, w.check, w.cv, s, [(w.q["math_1.t1"], "correct")] * 2)
    assert d3.refresh(db, s, w.exam) is True
    e = d3.est_rows(db, s, w.exam)
    t1, t2 = w.t["math_1.t1"], w.t["math_1.t2"]
    assert e[t2.id].n_ext == 4 and float(e[t2.id].w_correct) == pytest.approx(0.8 * 4)
    assert e[t1.id].n_ext == 0 and float(e[t1.id].w_total) == pytest.approx(0.5 * 2)
