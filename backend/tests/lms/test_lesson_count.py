"""One lesson rule (`modules.service.lesson_where`): a live, published `page|file|url|video` item of a live, published
module with a published live target, NOT attached to another item (`lesson_item_id IS NULL`). Production bug: «ОРТ (на
русском)» showed «381 урок» (193 pages + 188 attached videos) for 193 lessons.

One module: a page with an attached video and an attached check, an unattached video and a module review (a lesson
quiz over `INLINE_MAX_QUESTIONS`, not attached) -> 2 lessons (the page and the unattached video) on the course card,
the catalog (list, entry, exam family), the home course card, the exam space parts, the hub exam card, the student
outline progress and the plan coverage; the «Уроки» entry exists (`lesson_exists`)."""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app.lms.courses.cover import card_extras
from app.lms.modules.ids import INLINE_MAX_QUESTIONS
from app.lms.modules.service import lesson_exists
from tests.lms.factories import make_user
from tests.lms.gradebook_support import no_scored_hooks  # noqa: F401
from tests.lms.modules_support import lesson_quiz, make_item, make_module, make_page, make_video, record_fact
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401
from tests.lms.test_exam_hub import ort_family
from tests.lms.test_exam_space import enr_of, join, world

pytestmark = pytest.mark.usefixtures("no_scored_hooks")


def lesson_world(db):
    w = world(db)
    ort_family(db, w.exam)
    m = make_module(db, w.exam, w.admin, title={"ru": "Чтение"}, subject="reading")
    w.page = make_item(db, m, make_page(db, w.exam, w.admin, language="ru", title="Урок"))
    make_item(db, m, kind="video", video_id=make_video(db, w.exam, w.admin).id, lesson_item_id=w.page.id)
    make_item(db, m, lesson_quiz(db, w.exam, w.admin, questions=3), lesson_item_id=w.page.id)
    w.video = make_item(db, m, kind="video", video_id=make_video(db, w.exam, w.admin).id)
    make_item(db, m, lesson_quiz(db, w.exam, w.admin, questions=INLINE_MAX_QUESTIONS + 5))  # the module review
    return w


async def get(api, user, path, **params):
    r = await api.call(user, "GET", path, params=params or None)
    assert r.status_code == 200, r.text
    return r.json()


async def test_attached_items_are_never_lessons_of_their_own(db, api):
    w = lesson_world(db)
    eid = str(w.exam.id)
    # course card (one statement for any page of cards) and the «Уроки» entry
    assert card_extras(db, [w.exam.id])[w.exam.id].lessons_count == 2
    assert db.scalar(select(lesson_exists(w.exam.id))) is True
    # catalog: list, entry, exam family
    s = make_user(db)
    by = {c["id"]: c for c in (await get(api, s, "/catalog/courses", exam="ort", limit=48))["items"]}
    assert by[eid]["lessons_count"] == 2
    assert (await get(api, s, f"/catalog/courses/{eid}"))["lessons_count"] == 2
    fam = next(c for c in (await get(api, s, "/catalog/exams"))[0]["courses"] if c["id"] == eid)
    assert fam["lessons_count"] == 2
    # the student: home course card, exam space parts, hub exam card, outline progress
    s = await join(api, db, w, s)
    home = await get(api, s, "/me/home")
    assert next(c for c in home["courses"] if c["id"] == eid)["lessons_count"] == 2
    assert home["exams"][0]["progress"] == {"done": 0, "total": 2}
    parts = {p["key"]: p for p in (await get(api, s, f"/courses/{eid}/space"))["parts"]}
    assert parts["reading"]["lessons"] == {"done": 0, "total": 2}
    outline = await get(api, s, f"/courses/{eid}/modules")
    assert (outline["progress"]["done"], outline["progress"]["total"]) == (0, 2)
    # done: the page viewed (its attached video and check never count on their own)
    record_fact(db, enr_of(db, w.exam, s), w.page)
    home = await get(api, s, "/me/home")
    assert home["exams"][0]["progress"] == {"done": 1, "total": 2}
    parts = {p["key"]: p for p in (await get(api, s, f"/courses/{eid}/space"))["parts"]}
    assert parts["reading"]["lessons"] == {"done": 1, "total": 2}
    outline = await get(api, s, f"/courses/{eid}/modules")
    assert (outline["progress"]["done"], outline["progress"]["total"]) == (1, 2)
    # plan coverage: two lessons; the page has its video, the unattached video lesson is one
    cov = await get(api, w.admin, f"/courses/{eid}/plan-coverage")
    assert (cov["lessons_total"], cov["lessons_without_video"]) == (2, 0)
