"""An optional description sent as `{}` (or with only blank translations) means «no description»: the settings form of
a test without a description must save (owner bug 2026-12-18: 422 on «Разрешено попыток» for every live mock)."""
from app.lms.assessments.models import Assessment
from app.lms.courses.schemas import CourseUpdateIn
from app.lms.exam_templates.schemas import ExamTemplatePatchIn
from tests.lms.attempt_support import frozen_clock, make_quiz  # noqa: F401
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401


def a_url(q):
    return f"/courses/{q.course.id}/assessments/{q.assessment.id}"


async def test_settings_save_with_empty_description(db, api):
    q = make_quiz(db)
    assert q.assessment.description is None
    db.refresh(q.assessment)
    r = await api.call(q.teacher, "PATCH", a_url(q), json={
        "draft_rev": q.assessment.draft_rev, "description": {}, "allowed_attempts": 3})
    assert r.status_code == 200, r.text
    db.expire_all()
    a = db.get(Assessment, q.assessment.id)
    assert a.allowed_attempts == 3 and a.description is None


async def test_blank_description_clears_and_text_is_kept(db, api):
    q = make_quiz(db)
    db.refresh(q.assessment)
    r = await api.call(q.teacher, "PATCH", a_url(q), json={
        "draft_rev": q.assessment.draft_rev, "description": {"ru": "  Описание  "}})
    assert r.status_code == 200, r.text
    db.expire_all()
    assert db.get(Assessment, q.assessment.id).description == {"ru": "Описание"}
    db.refresh(q.assessment)
    r = await api.call(q.teacher, "PATCH", a_url(q), json={
        "draft_rev": q.assessment.draft_rev, "description": {"ru": "   ", "ky": ""}})
    assert r.status_code == 200, r.text
    db.expire_all()
    assert db.get(Assessment, q.assessment.id).description is None


def test_other_descriptions_accept_empty_and_still_validate():
    assert CourseUpdateIn(description={}).description is None
    assert ExamTemplatePatchIn(draft_rev=1, description={}).description is None
    for bad in ({"de": "x"}, {"ru": "x" * 5001}, {"ru": 5}):
        try:
            CourseUpdateIn(description=bad)
        except ValueError:
            continue
        raise AssertionError(bad)
