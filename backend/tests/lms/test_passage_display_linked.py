"""Session A2 (docs/rules/UI_CONTRACT.md 1.6, audit 12_passage_numbers 5-6): a lesson course without a template that is
linked to an ORT exam (`exam_course_id`) resolves `passage_display` to the ORT profile's `numbered`; an unlinked one
stays `plain`. Every student payload that draws a passage carries the resolved value: the inline check state, the
attempt state, the review and the mistakes list (per item, mistakes span courses)."""
from __future__ import annotations

from app.lms.courses.models import Course
from tests.lms.attempt_support import attempt_stubs  # noqa: F401
from tests.lms.factories import make_course
from tests.lms.gradebook_support import no_scored_hooks  # noqa: F401
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401
from tests.lms.test_inline_check import answer, lesson_quiz, start


def _link_to_ort(db, q) -> Course:
    exam = make_course(db, q.teacher, template_key="ort", template_version=1)
    q.course.exam_course_id = exam.id
    db.commit()
    return exam


async def _walk(api, q) -> dict:
    """Inline start, one wrong and one right answer (the check finalizes), then the reads that draw a passage."""
    st = await start(api, q)
    assert st.status_code == 201, st.text
    aid = st.json()["attempt_id"]
    out = {"inline_start": st.json()["passage_display"]}
    out["state"] = (await api.call(q.student, "GET", f"/attempts/{aid}")).json()["passage_display"]
    assert (await answer(api, q.student, aid, 1, "A")).status_code == 200
    assert (await answer(api, q.student, aid, 2, "B")).status_code == 200
    out["inline_done"] = (await api.call(q.student, "GET", f"/attempts/{aid}/inline")).json()["passage_display"]
    rv = await api.call(q.student, "GET", f"/attempts/{aid}/review")
    assert rv.status_code == 200, rv.text
    out["review"] = rv.json()["passage_display"]
    ms = (await api.call(q.student, "GET", f"/courses/{q.cid}/my/mistakes")).json()["items"]
    assert [m["item"]["position"] for m in ms] == [1]
    out["mistakes"] = ms[0]["passage_display"]
    return out


async def test_linked_lesson_course_payloads_are_numbered(db, api):
    q = lesson_quiz(db, 2)
    _link_to_ort(db, q)
    assert await _walk(api, q) == dict.fromkeys(("inline_start", "state", "inline_done", "review", "mistakes"), "numbered")


async def test_unlinked_lesson_course_payloads_stay_plain(db, api):
    q = lesson_quiz(db, 2)
    assert await _walk(api, q) == dict.fromkeys(("inline_start", "state", "inline_done", "review", "mistakes"), "plain")
