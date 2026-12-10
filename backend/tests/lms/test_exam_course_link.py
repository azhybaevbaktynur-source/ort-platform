"""Lesson courses linked to an exam course (docs/archive/2026-11-13_TEACHER_TO_STUDENT_MAP.md 2.2-2.3, slice S1).

`courses.exam_course_id`: one course per exam (owner 2026-12-10): no new link (`exam_link_retired`); platform admins
clear an existing one (the course output no longer carries the link). `GET /courses/{exam}/lesson-courses` was removed
in slice 3 (docs/designs/one-course-per-exam.md). ORT courses get no link."""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.route_inventory import ROUTE_POLICIES
from app.lms.core.models import utcnow
from app.lms.courses.models import Course
from app.lms.organizations.defaults import ensure_platform_org
from app.lms.organizations.ids import platform_org_id
from app.lms.student_view.allowlist import TEST_STUDENT_ROUTES
from tests.lms.factories import enroll, make_course, make_user
from tests.lms.org_support import make_org
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401


class W:
    pass


def world(db):
    ensure_platform_org(db.connection())
    db.commit()
    w = W()
    w.admin = make_user(db, platform_admin=True, teacher_status="approved", display_name="Admin")
    w.teacher = make_user(db, teacher_status="approved", display_name="Teacher")
    w.s = make_user(db, display_name="Student")
    w.exam = make_course(
        db, w.admin, title={"ru": "ОРТ (рус)"}, languages=["ru"], default_language="ru", status="published",
        visibility="catalog", enrollment_mode="open", organization_id=platform_org_id(), template_key="ort",
        template_version=1, template_locked=True, published_at=utcnow())
    w.enr_exam = enroll(db, w.exam, w.s)
    w.lc = lesson_course(db, w.admin, "Masterclass")
    return w


def lesson_course(db, owner, title, **kw):
    fields = dict(title={"ru": title}, languages=["ru"], default_language="ru", status="published",
                  visibility="catalog", enrollment_mode="open", organization_id=platform_org_id(),
                  published_at=utcnow())
    fields.update(kw)
    return make_course(db, owner, **fields)


async def patch(api, user, course, value):
    return await api.call(user, "PATCH", f"/courses/{course.id}",
                          json={"exam_course_id": str(value) if value is not None else None})


def link(db, lc, exam):
    lc.exam_course_id = exam.id
    db.commit()


# ------------------------------------------------------------------ the link (PATCH /courses/{id})

async def test_new_link_is_retired_existing_link_reads_and_clears(db, api):
    """One course per exam (owner 2026-12-10): no new link (`exam_link_retired`); an existing link (state A, set
    before) stays readable and can be cleared."""
    w = world(db)
    r = await patch(api, w.admin, w.lc, w.exam.id)
    assert r.status_code == 422 and r.json()["error"]["code"] == "exam_link_retired", r.text
    db.refresh(w.lc)
    assert w.lc.exam_course_id is None
    link(db, w.lc, w.exam)
    assert "exam_course_id" not in (await api.call(w.admin, "GET", f"/courses/{w.lc.id}")).json()  # slice 3
    r = await patch(api, w.admin, w.lc, w.exam.id)  # the current value: a no-op
    assert r.status_code == 200, r.text
    db.refresh(w.lc)
    assert w.lc.exam_course_id == w.exam.id
    r = await patch(api, w.admin, w.lc, None)
    assert r.status_code == 200, r.text
    db.refresh(w.lc)
    assert w.lc.exam_course_id is None


async def test_teacher_cannot_link(db, api):
    w = world(db)
    mine = lesson_course(db, w.teacher, "Teacher masterclass")
    r = await patch(api, w.teacher, mine, w.exam.id)
    assert r.status_code == 422 and r.json()["error"]["code"] == "exam_link_forbidden", r.text
    # resending the current value is a no-op for anyone with course.update
    r = await patch(api, w.teacher, mine, None)
    assert r.status_code == 200, r.text
    link(db, mine, w.exam)
    r = await patch(api, w.teacher, mine, None)
    assert r.status_code == 422 and r.json()["error"]["code"] == "exam_link_forbidden"


async def test_every_new_target_is_retired(db, api):
    w = world(db)
    school = make_org(db)
    elsewhere = lesson_course(db, w.admin, "School course", organization_id=school.id)
    plain = lesson_course(db, w.admin, "Plain")
    gone = make_course(db, w.admin, title={"ru": "Удалён"}, languages=["ru"], default_language="ru",
                       organization_id=platform_org_id(), template_key="ort", template_version=1,
                       deleted_at=utcnow())
    for course, target in ((elsewhere, w.exam.id), (w.lc, w.exam.id), (w.lc, plain.id), (w.lc, gone.id),
                           (w.lc, uuid.uuid4())):
        r = await patch(api, w.admin, course, target)
        assert r.status_code == 422 and r.json()["error"]["code"] == "exam_link_retired", (target, r.text)
    db.refresh(w.lc)
    assert w.lc.exam_course_id is None


def test_database_refuses_a_self_link(db):
    w = world(db)
    w.lc.exam_course_id = w.lc.id
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


# ------------------------------------------------------------------ the removed list, ORT

def test_lesson_courses_route_is_gone():
    path = "/api/v1/courses/{course_id}/lesson-courses"
    assert ("GET", path) not in ROUTE_POLICIES and ("GET", path) not in TEST_STUDENT_ROUTES


def test_ort_seed_writes_no_link(db):
    from app.lms.ort.seed import ensure_ort_courses

    ensure_platform_org(db.connection())
    db.commit()
    ensure_ort_courses(db, samples=False)
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(Course).where(Course.template_key == "ort")) >= 1
    assert db.scalar(select(func.count()).select_from(Course).where(Course.exam_course_id.isnot(None))) == 0


# ------------------------------------------------------------------ the exam-link choices (S3, GET /platform/courses)

async def test_admin_exam_prep_choices(db, api):
    """`?exam_prep=true`: the live platform exam-prep courses only (the course-settings select reads them in one
    request; the rule of `_check_exam_link`'s target), platform admins only."""
    w = world(db)
    school_exam = make_course(db, w.admin, title={"ru": "Школа ОРТ"}, languages=["ru"], default_language="ru",
                              organization_id=make_org(db).id, template_key="ort", template_version=1)
    gone = make_course(db, w.admin, title={"ru": "Удалён"}, languages=["ru"], default_language="ru",
                       organization_id=platform_org_id(), template_key="ort", template_version=1,
                       deleted_at=utcnow())
    draft_exam = make_course(db, w.admin, title={"ru": "ОРТ (кыр)"}, languages=["ru"], default_language="ru",
                             status="draft", organization_id=platform_org_id(), template_key="ort",
                             template_version=1)
    r = await api.call(w.admin, "GET", "/platform/courses", params={"exam_prep": "true", "limit": 100})
    assert r.status_code == 200, r.text
    ids = {x["id"] for x in r.json()["items"]}
    assert ids == {str(w.exam.id), str(draft_exam.id)}, r.text
    assert not ids & {str(w.lc.id), str(school_exam.id), str(gone.id)}
    # without the flag the list is unchanged (the lesson course is there)
    r = await api.call(w.admin, "GET", "/platform/courses", params={"limit": 100})
    assert str(w.lc.id) in {x["id"] for x in r.json()["items"]}
    for user in (w.teacher, w.s):
        r = await api.call(user, "GET", "/platform/courses", params={"exam_prep": "true"})
        assert r.status_code == 403, r.text
