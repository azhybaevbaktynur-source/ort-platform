"""Implicit exam membership (docs/phases/EXAM_SPACE_DESIGN.md B.1; owner answer Q1 of 2026-12-07, slice E1).

An active student of an exam course gets `source = 'exam'` rows in the exam's ELIGIBLE lesson courses (linked,
published, live, open-joinable: the student list's rule) from every write path: open join, join code, invitation
accept, platform admin add, enrollment form, role change; and from the course side (link, publish, visibility, relist)
for all active students at once. Never for test students, private or non-eligible courses. Leaving (or being removed
from) the exam removes only the `source = 'exam'` rows; joining again revives them."""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import event, select

from app.db import session as db_session
from app.lms.core.models import utcnow
from app.lms.courses.lesson_courses import eligible_course_ids
from app.lms.courses.models import Course
from app.lms.enrollment_forms import applications
from app.lms.enrollments import exam_membership as em
from app.lms.enrollments import service as enr_svc
from app.lms.enrollments.models import Enrollment
from app.lms.organizations.defaults import ensure_platform_org
from app.lms.organizations.ids import platform_org_id
from app.lms.organizations.models import Organization
from app.models.user import User
from tests.lms.factories import enroll, make_course, make_user
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401


class W:
    pass


def lesson_course(db, owner, title, exam=None, **kw):
    fields = dict(title={"ru": title}, languages=["ru"], default_language="ru", status="published",
                  visibility="catalog", enrollment_mode="open", organization_id=platform_org_id(),
                  published_at=utcnow(), listing="listed", exam_course_id=exam.id if exam is not None else None)
    fields.update(kw)
    return make_course(db, owner, **fields)


def world(db, **exam_kw):
    ensure_platform_org(db.connection())
    db.commit()
    w = W()
    w.admin = make_user(db, platform_admin=True, teacher_status="approved", display_name="Admin")
    w.s = make_user(db, display_name="Student")
    fields = dict(title={"ru": "ОРТ (рус)"}, languages=["ru"], default_language="ru", status="published",
                  visibility="catalog", enrollment_mode="open", organization_id=platform_org_id(),
                  template_key="ort", template_version=1, template_locked=True, published_at=utcnow(),
                  listing="listed")
    fields.update(exam_kw)
    w.exam = make_course(db, w.admin, **fields)
    w.lc = lesson_course(db, w.admin, "Подготовка", w.exam)  # eligible
    w.private = lesson_course(db, w.admin, "Private", w.exam, visibility="private", listing="off")
    w.draft = lesson_course(db, w.admin, "Draft", w.exam, status="draft", published_at=None)
    w.code_only = lesson_course(db, w.admin, "Code only", w.exam, enrollment_mode="invite_code")
    w.blocked = lesson_course(db, w.admin, "Blocked", w.exam, listing="blocked")
    w.other = lesson_course(db, w.admin, "Not linked")
    return w


def rows(db, user, *, source=None, state=None):
    db.expire_all()
    stmt = select(Enrollment.course_id, Enrollment.source, Enrollment.state).where(Enrollment.user_id == user.id)
    if source:
        stmt = stmt.where(Enrollment.source == source)
    if state:
        stmt = stmt.where(Enrollment.state == state)
    return {r.course_id: (r.source, r.state) for r in db.execute(stmt).all()}


def implicit(db, user):
    return {cid for cid, (src, st) in rows(db, user).items() if src == "exam" and st == "active"}


# ------------------------------------------------------------------ the rule

def test_eligible_is_the_student_list_rule(db):
    w = world(db)
    got = set(db.execute(eligible_course_ids(w.exam.id)).scalars())
    assert got == {w.lc.id}


def test_sql_predicate_matches_the_join_rule(db):
    """`open_joinable_sql` == `_joinable(course, "open")` and an active organization, on the same rows."""
    from sqlalchemy.orm import aliased

    w = world(db)
    extra = [lesson_course(db, w.admin, "Sandbox-ish", w.exam, deleted_at=utcnow()),
             lesson_course(db, w.admin, "Form", w.exam, enrollment_mode="form_auto"),
             lesson_course(db, w.admin, "Limited", w.exam, enrollment_limit=100)]
    courses = [w.exam, w.lc, w.private, w.draft, w.code_only, w.blocked, w.other] + extra
    lc, org = aliased(Course), aliased(Organization)
    sql = dict(db.execute(select(lc.id, enr_svc.open_joinable_sql(lc, org.status))
                          .join(org, org.id == lc.organization_id)
                          .where(lc.id.in_([c.id for c in courses]))).all())
    for c in courses:
        db.refresh(c)
        status = db.get(Organization, c.organization_id).status
        assert bool(sql[c.id]) == (status == "active" and enr_svc._joinable(c, "open")
                                   and c.enrollment_limit is None), c.title


# ------------------------------------------------------------------ user-side write paths

async def test_open_join_creates_rows_only_in_eligible_courses(db, api):
    w = world(db)
    r = await api.call(w.s, "POST", f"/courses/{w.exam.id}/join")
    assert r.status_code == 200, r.text
    assert implicit(db, w.s) == {w.lc.id}
    for c in (w.private, w.draft, w.code_only, w.blocked, w.other):
        assert c.id not in rows(db, w.s)


async def test_content_language_is_copied(db, api):
    w = world(db)
    await api.call(w.s, "POST", f"/courses/{w.exam.id}/join")
    db.expire_all()
    exam_enr = db.execute(select(Enrollment).where(Enrollment.course_id == w.exam.id,
                                                   Enrollment.user_id == w.s.id)).scalar_one()
    exam_enr.content_language = "ky"
    db.commit()
    db.execute(Enrollment.__table__.delete().where(Enrollment.course_id == w.lc.id, Enrollment.user_id == w.s.id))
    db.commit()
    em.ensure_exam_enrolments(db, db.get(User, w.s.id), db.get(Course, w.exam.id))
    db.commit()
    lang = db.execute(select(Enrollment.content_language).where(Enrollment.course_id == w.lc.id,
                                                                Enrollment.user_id == w.s.id)).scalar_one()
    assert lang == "ky"


async def test_join_code_creates_rows(db, api):
    w = world(db, enrollment_mode="invite_code")
    r = await api.call(w.s, "POST", "/courses/join", json={"code": w.exam.join_code})
    assert r.status_code == 200, r.text
    assert implicit(db, w.s) == {w.lc.id}


def test_invitation_accept_admin_add_and_form_create_rows(db):
    w = world(db)
    students = [make_user(db) for _ in range(3)]
    exam = db.get(Course, w.exam.id)
    enr_svc.accept_student_invitation(db, students[0], exam, invitation_id=uuid.uuid4())
    db.commit()
    enr_svc.admin_add_student(db, db.get(User, w.admin.id), students[1], db.get(Course, w.exam.id))
    db.commit()
    applications._enroll_locked(db, db.get(Course, w.exam.id), students[2].id, w.admin.id)
    db.commit()
    for s in students:
        assert implicit(db, s) == {w.lc.id}, s.id


async def test_role_change_to_student_creates_rows_and_back_removes_them(db, api):
    w = world(db)
    ta = make_user(db)
    enr = enroll(db, w.exam, ta, role="assistant", source="staff_add")
    r = await api.call(w.admin, "PATCH", f"/courses/{w.exam.id}/enrollments/{enr.id}", json={"role": "student"})
    assert r.status_code == 200, r.text
    assert implicit(db, ta) == {w.lc.id}
    r = await api.call(w.admin, "PATCH", f"/courses/{w.exam.id}/enrollments/{enr.id}", json={"role": "assistant"})
    assert r.status_code == 200, r.text
    assert implicit(db, ta) == set()


async def test_idempotent_and_hand_joined_rows_untouched(db, api):
    w = world(db)
    hand = make_user(db)
    enroll(db, w.lc, hand, source="open")  # joined the lesson course by hand before
    await api.call(hand, "POST", f"/courses/{w.exam.id}/join")
    assert rows(db, hand)[w.lc.id] == ("open", "active")
    await api.call(w.s, "POST", f"/courses/{w.exam.id}/join")
    n = em.ensure_exam_enrolments(db, db.get(User, w.s.id), db.get(Course, w.exam.id))
    db.commit()
    assert n == 0
    r = await api.call(w.s, "POST", f"/courses/{w.exam.id}/join")  # already enrolled: nothing new
    assert r.status_code == 200 and r.json()["already_enrolled"] is True
    assert db.execute(select(Enrollment.id).where(Enrollment.course_id == w.lc.id,
                                                  Enrollment.user_id == w.s.id)).all().__len__() == 1


async def test_staff_row_in_the_lesson_course_is_untouched(db, api):
    w = world(db)
    # the lesson course's own teacher is never a student there (teachers never join as students anyway)
    em.ensure_course_exam_enrolments(db, db.get(Course, w.lc.id))
    db.commit()
    assert rows(db, w.admin)[w.lc.id] == ("owner", "active")


def test_test_students_never_get_rows(db):
    w = world(db)
    from app.lms.student_view import service as sv

    from app.core.authz import AuthzContext, enrollment_role_resolver

    ctx = AuthzContext(db.get(User, w.admin.id), db, enrollment_role_resolver(db, w.admin.id))
    sv.enter(ctx, w.exam.id, None)
    test_user = db.execute(select(User).join(Enrollment, Enrollment.user_id == User.id).where(
        Enrollment.course_id == w.exam.id, Enrollment.is_test_student.is_(True))).scalar_one()
    assert em.ensure_exam_enrolments(db, test_user, db.get(Course, w.exam.id)) == 0
    em.ensure_course_exam_enrolments(db, db.get(Course, w.lc.id))
    db.commit()
    assert rows(db, test_user).keys() == {w.exam.id}
    assert em.missing_course_ids(db, test_user, db.get(Course, w.exam.id)) == []


# ------------------------------------------------------------------ course-side write paths

def _students(db, w, n=3):
    out = []
    for _ in range(n):
        s = make_user(db)
        enroll(db, w.exam, s)  # factory: no hook, as students enrolled before the course became eligible
        out.append(s)
    return out


async def test_link_creates_rows_for_all_active_students(db, api):
    w = world(db)
    new = lesson_course(db, w.admin, "New")
    studs = _students(db, w)
    gone = make_user(db)
    enroll(db, w.exam, gone, state="removed")
    r = await api.call(w.admin, "PATCH", f"/courses/{new.id}", json={"exam_course_id": str(w.exam.id)})
    assert r.status_code == 200, r.text
    for s in studs:
        assert new.id in implicit(db, s)
    assert new.id not in rows(db, gone)


async def test_link_of_a_private_course_creates_nothing_until_it_opens(db, api):
    w = world(db)
    new = lesson_course(db, w.admin, "Подготовка (private)", visibility="private", listing="off")
    studs = _students(db, w, 2)
    r = await api.call(w.admin, "PATCH", f"/courses/{new.id}", json={"exam_course_id": str(w.exam.id)})
    assert r.status_code == 200, r.text
    assert all(new.id not in rows(db, s) for s in studs)
    r = await api.call(w.admin, "PATCH", f"/courses/{new.id}", json={"visibility": "catalog"})
    assert r.status_code == 200, r.text
    assert all(new.id in implicit(db, s) for s in studs)


async def test_publish_creates_rows(db, api):
    w = world(db)
    studs = _students(db, w, 2)
    r = await api.call(w.admin, "POST", f"/courses/{w.draft.id}/publish")
    assert r.status_code == 200, r.text
    assert all(w.draft.id in implicit(db, s) for s in studs)


async def test_enrollment_mode_and_relist_create_rows(db, api):
    w = world(db)
    studs = _students(db, w, 2)
    r = await api.call(w.admin, "PATCH", f"/courses/{w.code_only.id}", json={"enrollment_mode": "open"})
    assert r.status_code == 200, r.text
    assert all(w.code_only.id in implicit(db, s) for s in studs)
    from app.lms.courses import listing

    listing.relist(db, db.get(User, w.admin.id), db.get(Course, w.blocked.id), None)
    assert all(w.blocked.id in implicit(db, s) for s in studs)


async def test_course_side_is_one_statement(db, api):
    w = world(db)
    _students(db, w, 5)
    seen = []

    def on(conn, cursor, statement, params, context, executemany):
        if statement.lstrip().upper().startswith("INSERT INTO ENROLLMENTS"):
            seen.append(executemany)

    event.listen(db_session.engine, "before_cursor_execute", on)
    try:
        n = em.ensure_course_exam_enrolments(db, db.get(Course, w.draft.id))  # not eligible: inserts nothing
        db.commit()
        db.get(Course, w.draft.id).status = "published"
        n = em.ensure_course_exam_enrolments(db, db.get(Course, w.draft.id))
        db.commit()
    finally:
        event.remove(db_session.engine, "before_cursor_execute", on)
    assert n == 5 and seen == [False, False]  # one INSERT … SELECT per call, never executemany


async def test_unlink_and_unpublish_leave_rows(db, api):
    w = world(db)
    await api.call(w.s, "POST", f"/courses/{w.exam.id}/join")
    r = await api.call(w.admin, "PATCH", f"/courses/{w.lc.id}", json={"exam_course_id": None})
    assert r.status_code == 200, r.text
    assert implicit(db, w.s) == {w.lc.id}


# ------------------------------------------------------------------ leaving

async def test_leave_removes_only_exam_rows_and_rejoin_revives(db, api):
    w = world(db)
    lc2 = lesson_course(db, w.admin, "Second", w.exam)
    enroll(db, lc2, w.s, source="open")  # by hand
    await api.call(w.s, "POST", f"/courses/{w.exam.id}/join")
    assert rows(db, w.s)[w.lc.id] == ("exam", "active") and rows(db, w.s)[lc2.id] == ("open", "active")
    r = await api.call(w.s, "POST", f"/courses/{w.exam.id}/leave")
    assert r.status_code == 204, r.text
    got = rows(db, w.s)
    assert got[w.lc.id] == ("exam", "removed") and got[lc2.id] == ("open", "active")
    r = await api.call(w.s, "POST", f"/courses/{w.exam.id}/join")
    assert r.status_code == 200, r.text
    assert rows(db, w.s)[w.lc.id] == ("exam", "active")


async def test_staff_and_admin_removal_remove_exam_rows(db, api):
    w = world(db)
    a, b = make_user(db), make_user(db)
    for s in (a, b):
        await api.call(s, "POST", f"/courses/{w.exam.id}/join")
    enr_a = db.execute(select(Enrollment.id).where(Enrollment.course_id == w.exam.id,
                                                   Enrollment.user_id == a.id)).scalar_one()
    r = await api.call(w.admin, "DELETE", f"/courses/{w.exam.id}/enrollments/{enr_a}")
    assert r.status_code == 204, r.text
    assert rows(db, a)[w.lc.id] == ("exam", "removed")
    enr_b = db.execute(select(Enrollment.id).where(Enrollment.course_id == w.exam.id,
                                                   Enrollment.user_id == b.id)).scalar_one()
    enr_svc.admin_remove(db, db.get(User, w.admin.id), b.id, enr_b)
    db.commit()
    assert rows(db, b)[w.lc.id] == ("exam", "removed")


def test_leaving_a_lesson_course_exam_never_touches_other_exams(db):
    w = world(db)
    other_exam = make_course(db, w.admin, title={"ru": "ОРТ (кырг)"}, languages=["ru"], default_language="ru",
                             status="published", visibility="catalog", enrollment_mode="open",
                             organization_id=platform_org_id(), template_key="ort", template_version=1,
                             template_locked=True, published_at=utcnow(), listing="listed")
    enroll(db, w.exam, w.s)
    enroll(db, other_exam, w.s)
    em.ensure_exam_enrolments(db, db.get(User, w.s.id), db.get(Course, w.exam.id))
    db.commit()
    assert em.remove_exam_enrolments(db, db.get(Course, other_exam.id), w.s.id, w.s.id) == 0
    db.commit()
    assert implicit(db, w.s) == {w.lc.id}


@pytest.mark.parametrize("kind", ["general"])
def test_a_general_course_has_no_membership(db, kind):
    w = world(db)
    general = make_course(db, w.admin, status="published", visibility="catalog", enrollment_mode="open",
                          organization_id=platform_org_id())
    enroll(db, general, w.s)
    assert em.ensure_exam_enrolments(db, db.get(User, w.s.id), db.get(Course, general.id)) == 0


# ------------------------------------------------------------------ flag off: today's screens unchanged (E1 follow-up)

async def _seen(api, user, w):
    """What the student's screens show of the eligible lesson course `w.lc` (E4: with the flag on it shows inside its
    exam, `exams[].lesson_course_ids` of the bootstrap and `/me/home`, not as a course of its own)."""
    boot = (await api.call(user, "GET", "/me/bootstrap")).json()
    home = (await api.call(user, "GET", "/me/home/courses", params={"limit": 50})).json()["items"]
    hub = (await api.call(user, "GET", "/me/home")).json()

    def in_exam(body):
        return {x for e in body.get("exams") or [] for x in e["lesson_course_ids"]}

    mine = (await api.call(user, "GET", "/courses", params={"as": "learning"})).json()["items"]
    card = (await api.call(user, "GET", f"/catalog/courses/{w.lc.id}")).json()
    lessons = (await api.call(user, "GET", f"/courses/{w.exam.id}/lesson-courses")).json()
    lc = str(w.lc.id)
    return {
        "bootstrap": lc in {c["id"] for c in boot["student"]["courses"]} | in_exam(boot["student"]),
        "home": lc in {c["id"] for c in home} | in_exam(hub),
        "my_courses": lc in {c["id"] for c in mine},
        "catalog": card.get("my_enrollment") is not None,
        "lesson_courses": next(x["enrolled"] for x in lessons if x["id"] == lc),
    }


NONE = {"bootstrap": False, "home": False, "my_courses": False, "catalog": False, "lesson_courses": False}
ALL = {k: True for k in NONE}


async def test_flag_off_implicit_rows_are_invisible(db, api):
    w = world(db)
    await api.call(w.s, "POST", f"/courses/{w.exam.id}/join")
    assert implicit(db, w.s) == {w.lc.id}  # the row exists (the hooks run regardless of the flag)
    assert await _seen(api, w.s, w) == NONE
    home = (await api.call(w.s, "GET", "/me/home")).json()
    assert str(w.lc.id) in {c["id"] for c in home.get("platform_courses", [])}  # still offered to join


async def test_hand_join_turns_the_implicit_row_into_a_normal_one(db, api):
    w = world(db)
    await api.call(w.s, "POST", f"/courses/{w.exam.id}/join")
    r = await api.call(w.s, "POST", f"/courses/{w.lc.id}/join")
    assert r.status_code == 200 and r.json()["already_enrolled"] is False, r.text
    assert rows(db, w.s)[w.lc.id] == ("open", "active")
    assert await _seen(api, w.s, w) == ALL
    r = await api.call(w.s, "POST", f"/courses/{w.exam.id}/leave")
    assert r.status_code == 204
    assert rows(db, w.s)[w.lc.id] == ("open", "active")  # leaving the exam keeps a hand-joined row


def test_invitation_admin_and_form_adopt_the_implicit_row(db):
    w = world(db)
    students = [make_user(db) for _ in range(3)]
    for s in students:
        enroll(db, w.exam, s)
        em.ensure_exam_enrolments(db, s, db.get(Course, w.exam.id))
        db.commit()
    _, already = enr_svc.accept_student_invitation(db, students[0], db.get(Course, w.lc.id),
                                                   invitation_id=uuid.uuid4())
    db.commit()
    assert already is False and rows(db, students[0])[w.lc.id] == ("invite", "active")
    enr_svc.admin_add_student(db, db.get(User, w.admin.id), students[1], db.get(Course, w.lc.id))
    db.commit()
    assert rows(db, students[1])[w.lc.id] == ("admin", "active")
    applications._enroll_locked(db, db.get(Course, w.lc.id), students[2].id, w.admin.id)
    db.commit()
    assert rows(db, students[2])[w.lc.id] == ("form", "active")


async def test_allowlist_shows_implicit_rows_to_listed_users_only(db, api, monkeypatch):
    from app.core.config import settings

    w = world(db)
    other = make_user(db)
    for s in (w.s, other):
        await api.call(s, "POST", f"/courses/{w.exam.id}/join")
    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "allowlist")
    r = await api.call(w.admin, "PUT", "/admin/features/exam-space", json={"user_ids": [w.s.id]})
    assert r.status_code == 200, r.text
    assert await _seen(api, w.s, w) == ALL
    assert await _seen(api, other, w) == NONE
    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "on")
    assert await _seen(api, other, w) == ALL


# ------------------------------------------------------------------ E1 review fixes

async def test_flag_off_announcements_and_course_page_hide_the_implicit_row(db, api, monkeypatch):
    from app.core.config import settings
    from tests.lms.modules_support import make_announcement

    w = world(db)
    make_announcement(db, w.lc, w.admin, title="Lesson news")
    await api.call(w.s, "POST", f"/courses/{w.exam.id}/join")
    strip = (await api.call(w.s, "GET", "/me/home")).json()["announcements"]
    assert all(a["course_id"] != str(w.lc.id) for a in strip)
    r = await api.call(w.s, "GET", f"/courses/{w.lc.id}")  # as for any non-member: the landing, the join button
    assert r.status_code == 404 and r.json()["error"]["code"] == "course_not_found"
    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "on")
    strip = (await api.call(w.s, "GET", "/me/home")).json()["announcements"]
    assert any(a["course_id"] == str(w.lc.id) for a in strip)
    r = await api.call(w.s, "GET", f"/courses/{w.lc.id}")
    assert r.status_code == 200 and r.json()["my_enrollment"]["role"] == "student"
    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "off")
    assert (await api.call(w.s, "POST", f"/courses/{w.lc.id}/join")).status_code == 200  # by hand: a normal row
    r = await api.call(w.s, "GET", f"/courses/{w.lc.id}")
    assert r.status_code == 200 and r.json()["my_enrollment"] is not None


async def test_a_limited_lesson_course_is_never_filled_implicitly(db, api):
    w = world(db)
    limited = lesson_course(db, w.admin, "Limited", enrollment_limit=2)
    studs = _students(db, w, 3)
    r = await api.call(w.admin, "PATCH", f"/courses/{limited.id}", json={"exam_course_id": str(w.exam.id)})
    assert r.status_code == 200, r.text
    assert all(limited.id not in rows(db, s) for s in studs)
    late = make_user(db)
    await api.call(late, "POST", f"/courses/{w.exam.id}/join")
    assert limited.id not in rows(db, late)
    lessons = (await api.call(late, "GET", f"/courses/{w.exam.id}/lesson-courses")).json()
    assert str(limited.id) not in {x["id"] for x in lessons}  # no join that may fail is offered
