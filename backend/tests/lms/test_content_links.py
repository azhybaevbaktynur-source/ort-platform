"""Content-link warnings of lesson courses (consistency audit 2026-12 §1, `modules.content_links`): lesson checks not
attached, module reviews still in the tests placement (one course per exam: reviews belong in Уроки), videos not
attached; in plan-coverage, the gate card and the
teacher's `GET /courses/{c}/content-links`."""
from __future__ import annotations

import pytest
from sqlalchemy import event

from app.db import session as db_session
from app.lms.assessments.models import Assessment, AssessmentItem
from app.lms.modules import content_links
from app.lms.modules.ids import INLINE_MAX_QUESTIONS
from app.lms.modules.models import ModuleItem
from tests.lms.factories import make_assessment, make_bank, make_question, make_user
from tests.lms.modules_support import (
    C, lesson_quiz, link_to_ort_exam, make_item, make_module, make_page, make_video, published_quiz, structure_world,
)
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401


def _link(db, item, owner):
    db.expire_all()
    db.get(ModuleItem, item.id).lesson_item_id = owner.id
    db.commit()


def _lesson_course(db):
    """An ORT exam course holding its own lessons (one course per exam) with: an attached check, two loose checks (5 and 10 questions), two
    reviews in the lesson placement (11 and 20: correct, no warning), a tests-placement review (warned), an attached and
    a loose video, and deleted rows that never count."""
    w = structure_world(db)
    from app.lms.courses.models import Course

    exam = db.get(Course, w.course.id)  # one course per exam: the lessons live in the ORT exam course itself
    exam.template_key, exam.template_version, exam.template_locked = "ort", 1, True
    exam.template_settings, exam.status = {"language": "en"}, "published"
    db.commit()
    m = make_module(db, w.course, w.O, title={"en": "01. Fractions"}, subject="math")
    page = make_item(db, m, make_page(db, w.course, w.O, title="Lesson 1"))
    attached = make_item(db, m, lesson_quiz(db, w.course, w.O, questions=5))
    _link(db, attached, page)
    make_item(db, m, lesson_quiz(db, w.course, w.O, questions=5))
    make_item(db, m, lesson_quiz(db, w.course, w.O, questions=INLINE_MAX_QUESTIONS))
    make_item(db, m, lesson_quiz(db, w.course, w.O, questions=INLINE_MAX_QUESTIONS + 1))
    make_item(db, m, lesson_quiz(db, w.course, w.O, questions=20))
    make_item(db, m, published_quiz(db, w.course, w.O))  # placement tests: a review not moved to Уроки yet
    vid = make_item(db, m, kind="video", video_id=make_video(db, w.course, w.O).id)
    _link(db, vid, page)
    make_item(db, m, kind="video", video_id=make_video(db, w.course, w.O).id)
    gone = make_item(db, m, lesson_quiz(db, w.course, w.O, questions=3))  # a deleted item
    gone_q = lesson_quiz(db, w.course, w.O, questions=3)  # a deleted assessment
    make_item(db, m, gone_q)
    db.expire_all()
    from app.lms.core.models import utcnow

    db.get(ModuleItem, gone.id).deleted_at = utcnow()
    db.get(Assessment, gone_q.assessment_id).deleted_at = utcnow()
    db.commit()
    return w, exam


def test_counts_of_a_lesson_course(db):
    w, _exam = _lesson_course(db)
    assert content_links.course_counts(db, w.course.id) == content_links.ContentLinksOut(
        checks_unattached=2, reviews_in_tests=1, videos_unattached=1)


def test_draft_quiz_counts_its_draft_items(db):
    """The studio's unpublished course: no published version, the draft's questions (a pick counts its pick_count)."""
    w = structure_world(db)
    m = make_module(db, w.course, w.O)
    bank = make_bank(db, w.course, w.O)
    small = make_assessment(db, w.course, w.O, placement="lesson", items=[make_question(db, bank, w.O) for _ in range(3)])
    big = make_assessment(db, w.course, w.O, placement="lesson", items=[make_question(db, bank, w.O)])
    sec = db.query(AssessmentItem).filter(AssessmentItem.assessment_id == big.id).first().section_id
    db.add(AssessmentItem(assessment_id=big.id, section_id=sec, position=2, kind="pick", pick_bank_id=bank.id,
                          pick_count=15))
    db.commit()
    from app.lms.assignments.sync import mirror_from_assessment

    for a in (small, big):
        make_item(db, m, mirror_from_assessment(db, a))
    db.commit()
    assert content_links.course_counts(db, w.course.id) == content_links.ContentLinksOut(
        checks_unattached=1, reviews_in_tests=0, videos_unattached=0)


def test_a_plain_course_has_no_warning(db):
    """Not linked to an exam and no lesson-placement quiz: loose videos are normal there."""
    w = structure_world(db)
    m = make_module(db, w.course, w.O)
    make_item(db, m, make_page(db, w.course, w.O))
    make_item(db, m, kind="video", video_id=make_video(db, w.course, w.O).id)
    make_item(db, m, published_quiz(db, w.course, w.O))
    assert content_links.course_counts(db, w.course.id) == content_links.ContentLinksOut()


def test_statement_count_is_constant(db):
    w, _exam = _lesson_course(db)
    other = structure_world(db)
    link_to_ort_exam(db, other.course, other.O)
    counter = {"n": 0}

    def count(conn, cursor, statement, *_a):
        if not statement.strip().upper().startswith(("PRAGMA", "SELECT 1")):
            counter["n"] += 1

    engine = db_session.engine
    event.listen(engine, "before_cursor_execute", count)
    try:
        content_links.counts_by_course(db, [w.course.id])
        one = counter["n"]
        counter["n"] = 0
        content_links.counts_by_course(db, [w.course.id, other.course.id])
        two = counter["n"]
    finally:
        event.remove(engine, "before_cursor_execute", count)
    assert one == two <= 4, (one, two)  # three aggregates, whatever the number of courses


async def test_teacher_route_and_plan_coverage(db, api):
    w, exam = _lesson_course(db)
    r = await api.call(w.O, "GET", f"{C(w)}/content-links")
    assert r.status_code == 200, r.text
    assert r.json() == {"checks_unattached": 2, "reviews_in_tests": 1, "videos_unattached": 1}
    assert (await api.call(w.S, "GET", f"{C(w)}/content-links")).status_code in (403, 404)  # a student
    assert (await api.call(make_user(db), "GET", f"{C(w)}/content-links")).status_code in (403, 404)

    r = await api.call(w.O, "GET", f"/courses/{exam.id}/plan-coverage")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["content_links"] == {"checks_unattached": 2, "reviews_in_tests": 1, "videos_unattached": 1}
    assert body["content_links_courses"] == [
        {"course_id": str(w.course.id), "checks_unattached": 2, "reviews_in_tests": 1, "videos_unattached": 1}]
    assert "lessons_total" in body and "leaked_items" in body  # the existing fields stay


async def test_gate_card_carries_the_warning_row(db, api):
    w, exam = _lesson_course(db)
    admin = make_user(db, platform_admin=True)
    r = await api.call(admin, "GET", "/admin/diagnostic-gate")
    assert r.status_code == 200, r.text
    row = next(c for c in r.json()["courses"] if c["course_id"] == str(exam.id))
    assert row["content_links"] == {"checks_unattached": 2, "reviews_in_tests": 1, "videos_unattached": 1}
    assert "content_links" not in {c["key"] for c in row["checks"]}  # a warning, not a gate check


@pytest.mark.parametrize("questions,expected", [(INLINE_MAX_QUESTIONS, (1, 0)), (INLINE_MAX_QUESTIONS + 1, (0, 0))])
def test_size_boundary(db, questions, expected):
    w = structure_world(db)
    m = make_module(db, w.course, w.O)
    make_item(db, m, lesson_quiz(db, w.course, w.O, questions=questions))
    got = content_links.course_counts(db, w.course.id)
    assert (got.checks_unattached, got.reviews_in_tests) == expected


def test_exam_course_reviews_in_lessons_are_fine_in_tests_warned(db):
    """State B (lessons inside the ORT exam course): a review in the lesson placement is correct; a plain quiz still in
    `tests` inside a module is warned; a full mock (preset) in a module and practice are no review."""
    w = structure_world(db)
    exam = link_to_ort_exam(db, w.course, w.O)
    m = make_module(db, exam, w.O, subject="math")
    page = make_item(db, m, make_page(db, exam, w.O, title="Lesson 1"))
    check = make_item(db, m, lesson_quiz(db, exam, w.O, questions=5))
    _link(db, check, page)
    make_item(db, m, lesson_quiz(db, exam, w.O, questions=15))  # the review, in Уроки
    make_item(db, m, published_quiz(db, exam, w.O))  # still in Тесты
    make_item(db, m, published_quiz(db, exam, w.O, preset="ort_main"))
    make_item(db, m, published_quiz(db, exam, w.O, is_practice=True))
    assert content_links.course_counts(db, exam.id) == content_links.ContentLinksOut(
        checks_unattached=0, reviews_in_tests=1, videos_unattached=0)
