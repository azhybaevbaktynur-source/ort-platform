"""Redesign S4 (docs/designs/student-khan-layout.md §2.3, §7 Q4, Q5): what the course grid reads per lesson.

Derived, no migration: `started` (viewed, or a part of the lesson touched, not done), `lesson.check.best_percent` (the
best released percent: the «Проверка на 85%+» band), `review` (the module review star, `plans.review.is_review`) and
the path's `next` (the lesson «Далее» highlights: Сегодня's rule, never a locked row)."""
from __future__ import annotations

import uuid
from decimal import Decimal

from app.lms.assessments.models import Assessment
from app.lms.core.models import utcnow
from app.lms.exam_prep.path import lessons_next
from app.lms.modules.schemas import ItemStudentOut, ModuleStudentOut
from tests.lms.factories import make_submission
from tests.lms.modules_support import (
    add_prerequisite, lesson_quiz, make_item, make_module, make_page, record_fact,
)
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401
from tests.lms.test_exam_space import enr_of, join, world
from tests.lms.test_modules_lesson_plan import _link, _outline, _rows, lesson_world


def _unit(db):
    x = lesson_world(db)
    _link(db, x.vid, x.p1)
    _link(db, x.chk, x.p1)
    return x


# ------------------------------------------------------------------ the square states

async def test_not_started_lesson(db, api):
    x = _unit(db)
    rows = _rows(await _outline(api, x.w))
    owner = rows[str(x.p1.id)]
    assert owner["done"] is False and owner["started"] is False and owner["lesson"]["check"]["best_percent"] is None
    assert rows[str(x.p2.id)]["started"] is False


async def test_started_by_the_video_or_the_check_until_done(db, api):
    x = _unit(db)
    record_fact(db, x.w.enr, x.vid)  # the video watched, the text not opened
    rows = _rows(await _outline(api, x.w))
    assert rows[str(x.p1.id)]["done"] is False and rows[str(x.p1.id)]["started"] is True
    assert rows[str(x.p1.id)]["lesson"]["video_done"] is True
    # the check answered from the lesson page before the text was read: lesson 1 started, lesson 2 untouched
    y = _unit(db)
    make_submission(db, db.get(Assessment, y.quiz.assessment_id), y.w.enr, assignment_id=y.quiz.id,
                    state="pending_review")
    rows = _rows(await _outline(api, y.w))
    assert rows[str(y.p1.id)]["started"] is True and rows[str(y.p2.id)]["started"] is False
    # opened: done, no longer started
    record_fact(db, x.w.enr, x.p1)
    rows = _rows(await _outline(api, x.w))
    assert rows[str(x.p1.id)]["done"] is True and rows[str(x.p1.id)]["started"] is False


async def test_viewed_but_requirement_not_met_is_started(db, api):
    from tests.lms.modules_support import set_requirement

    x = _unit(db)
    set_requirement(db, x.p2, "mark_done")
    record_fact(db, x.w.enr, x.p2)
    p2 = _rows(await _outline(api, x.w))[str(x.p2.id)]
    assert p2["done"] is False and p2["started"] is True


async def test_check_best_percent_released_only(db, api):
    x = _unit(db)
    record_fact(db, x.w.enr, x.p1)
    quiz = db.get(Assessment, x.quiz.assessment_id)
    make_submission(db, quiz, x.w.enr, assignment_id=x.quiz.id, state="pending_review")
    check = _rows(await _outline(api, x.w))[str(x.p1.id)]["lesson"]["check"]
    assert check["state"] == "done" and check["best_percent"] is None  # not released: no number
    y = _unit(db)
    record_fact(db, y.w.enr, y.p1)
    make_submission(db, db.get(Assessment, y.quiz.assessment_id), y.w.enr, assignment_id=y.quiz.id, state="graded",
                    effective_points=Decimal("4.5"), points_possible=Decimal("5"), released_at=utcnow())
    owner = _rows(await _outline(api, y.w))[str(y.p1.id)]
    assert owner["done"] is True and owner["lesson"]["check"]["best_percent"] == 90.0  # the 85 %+ band


async def test_locked_rows_and_the_review_star(db, api):
    x = _unit(db)
    big = lesson_quiz(db, x.w.course, x.w.O, questions=12)  # a lesson quiz on its own row, longer than a check
    big_item = make_item(db, x.m, big)
    from tests.lms.modules_support import set_requirement

    set_requirement(db, x.p2, "mark_done")  # the first module stays unfinished, so its prerequisite holds
    later = make_module(db, x.w.course, x.w.O, title={"en": "Later"})
    add_prerequisite(db, later, x.m)
    lp = make_item(db, later, make_page(db, x.w.course, x.w.O, title="Locked lesson"))
    review = make_item(db, later, lesson_quiz(db, x.w.course, x.w.O, questions=20))
    body = await _outline(api, x.w)
    rows = _rows(body)
    assert rows[str(x.review.id)]["review"] is True  # placement tests
    assert rows[str(big_item.id)]["review"] is True
    assert not any(rows[str(i.id)]["review"] for i in (x.p1, x.p2, x.chk, x.loose, x.vid))
    assert {m["id"]: m for m in body["modules"]}[str(later.id)]["state"] == "locked"
    assert rows[str(lp.id)]["locked"] is True and rows[str(lp.id)]["started"] is False
    assert rows[str(review.id)]["locked"] is True and rows[str(review.id)]["review"] is True  # the locked star


# ------------------------------------------------------------------ «Далее» on Уроки = Сегодня's lesson

async def test_path_next_is_todays_lesson_and_never_locked(db, api):
    w = world(db)
    m1 = make_module(db, w.lc, w.admin, title={"ru": "Чтение"}, subject="reading")
    a = make_item(db, m1, make_page(db, w.lc, w.admin, language="ru", title="А"))
    b = make_item(db, m1, make_page(db, w.lc, w.admin, language="ru", title="Б"))
    paid = make_module(db, w.lc, w.admin, title={"ru": "Pro"}, subject="math", access_tier="paid")
    make_item(db, paid, make_page(db, w.lc, w.admin, language="ru", title="Pro"))
    s = await join(api, db, w)

    async def both():
        p = (await api.call(s, "GET", f"/courses/{w.exam.id}/path")).json()["courses"][0]
        today = (await api.call(s, "GET", f"/courses/{w.exam.id}/space")).json()["next"]
        return p["next"], today

    nxt, today = await both()
    assert nxt["item_id"] == str(a.id) == today["item_id"] and nxt["module_id"] == str(m1.id)
    record_fact(db, enr_of(db, w.exam, s), a)
    nxt, today = await both()
    assert nxt["item_id"] == str(b.id) == today["item_id"]
    record_fact(db, enr_of(db, w.exam, s), b)
    nxt, today = await both()
    assert today["kind"] == "pro" and today["locked"] is True  # Сегодня names the Pro lesson with its lock
    assert nxt is None  # Уроки never highlights a locked lesson (UI_CONTRACT §2.3)


def _item(kind="page", *, done=False, locked=False, review=False, lesson_item_id=None):
    return ItemStudentOut(id=uuid.uuid4(), kind=kind, title={"ru": kind}, indent=0, locked=locked, done=done,
                          review=review, lesson_item_id=lesson_item_id)


def _module(number, items, *, state="unlocked", access_locked=False):
    return ModuleStudentOut(id=uuid.uuid4(), title={"ru": f"M{number}"}, state=state, sequential=False,
                            completion_mode="all", items=items, number=number, access_locked=access_locked)


def test_lessons_next_follows_the_plan_rules():
    p1, p2 = _item(), _item()
    rv = _item("assignment", review=True)
    m1 = _module(1, [p1, p2])
    m2 = _module(2, [_item(done=True), rv])
    m3 = _module(3, [_item()])
    known = _module(4, [_item()])
    pro = _module(5, [_item(locked=True)], access_locked=True)
    mods = [m1, m2, m3, known, pro]
    # no plan: course order, the first open row
    assert lessons_next(mods, {}).item_id == p1.id
    # start_here names its first_item_id; plan order wins over course order; known and optional placed by the rule
    plan = {m1.id: (1, "start_here", {"first_item_id": str(p2.id)}), m2.id: (0, "review_first", {}),
            known.id: (2, "known", {}), m3.id: (3, "optional", {})}
    assert lessons_next(mods, plan).item_id == rv.id  # plan position 0: the review of a review_first module
    rv.done = True
    m2.items[0].done = True
    assert lessons_next(mods, plan).item_id == p2.id  # then the start_here module's named lesson
    p2.done = True
    assert lessons_next(mods, plan).item_id == p1.id  # its first not-done row after that
    p1.done = True
    assert lessons_next(mods, plan).item_id == m3.items[0].id  # optional last; known left out
    m3.items[0].done = True
    assert lessons_next(mods, plan) is None  # the Pro module is never named


def test_lessons_next_names_the_lesson_of_an_attached_part():
    owner = _item(done=True)
    video = _item("video", lesson_item_id=owner.id)
    m = _module(1, [owner, video])
    ref = lessons_next([m], {})
    assert ref.item_id == owner.id and ref.module_id == m.id
    locked = _module(0, [_item()], state="locked")
    assert lessons_next([locked, m], {}).item_id == owner.id
