"""Admin fix round session 2 (docs/archive/2026-12-06_ADMIN_REVIEW_2026-12.md #9, #10).

#9 Admin → person → «Курсы»: the person's enrollments (every state, paginated, never test students or template
sandboxes); add to a course as a student with every enrollment rule (published course, student limit, one enrollment,
teachers are never students); remove from a course (never the owner). Each write is audited on the person.
#10 Audit log filters: a person (the actor, or the user the entry is about), the action, a date range of whole UTC
days with both ends included, and the list of actions for the filter."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.session import SessionLocal
from app.lms.audit.actions import AUDIT_ACTIONS
from app.lms.audit.models import AdminAuditLog
from app.lms.enrollments.models import Enrollment, EnrollmentEvent
from app.main import app
from tests.lms.factories import auth, enroll, make_course, make_user

P = "/api/v1/platform"


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture
def client():
    return TestClient(app)


def _code(r) -> str:
    return r.json()["error"]["code"]


def _audit(db, user_id: str, action: str) -> list[AdminAuditLog]:
    db.expire_all()
    return list(db.execute(select(AdminAuditLog).where(AdminAuditLog.target_type == "user",
                                                       AdminAuditLog.target_id == user_id,
                                                       AdminAuditLog.action == action)).scalars())


@pytest.fixture
def world(db):
    admin = make_user(db, platform_admin=True)
    owner = make_user(db, teacher_status="approved")
    student = make_user(db, display_name="Айгерим")
    course = make_course(db, owner, status="published", title={"ru": "Алгебра"}, languages=["ru"], default_language="ru")
    return admin, owner, student, course


# ------------------------------------------------------------------ #9 list

def test_list_every_state_newest_first_paginated(client, db, world):
    admin, owner, student, course = world
    other = make_course(db, owner, status="published")
    old = enroll(db, course, student, state="removed")
    new = enroll(db, other, student)
    test_course = make_course(db, owner, status="published")
    t = enroll(db, test_course, student)
    t.is_test_student = True  # a Student view row is never listed
    db.commit()

    r = client.get(f"{P}/users/{student.id}/enrollments?limit=1", headers=auth(admin))
    assert r.status_code == 200, r.text
    body = r.json()
    assert [i["enrollment_id"] for i in body["items"]] == [str(new.id)] and body["next_cursor"]
    first = body["items"][0]
    assert first["state"] == "active" and first["role"] == "student" and first["is_owner"] is False
    assert first["course_id"] == str(other.id) and first["since"]
    r2 = client.get(f"{P}/users/{student.id}/enrollments?limit=1&cursor={body['next_cursor']}", headers=auth(admin))
    body2 = r2.json()
    assert [i["enrollment_id"] for i in body2["items"]] == [str(old.id)] and body2["next_cursor"] is None
    assert body2["items"][0]["state"] == "removed" and body2["items"][0]["course_title"] == {"ru": "Алгебра"}

    owner_rows = client.get(f"{P}/users/{owner.id}/enrollments", headers=auth(admin)).json()["items"]
    assert owner_rows and all(i["is_owner"] and i["role"] == "teacher" for i in owner_rows)
    assert _code(client.get(f"{P}/users/usr_missing/enrollments", headers=auth(admin))) == "user_not_found"


# ------------------------------------------------------------------ #9 add

def test_add_enrolls_a_student_and_audits(client, db, world):
    admin, owner, student, course = world
    r = client.post(f"{P}/users/{student.id}/enrollments", json={"course_id": str(course.id), "reason": "support"},
                    headers=auth(admin))
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["state"] == "active" and out["role"] == "student" and out["source"] == "admin"
    db.expire_all()
    enr = db.get(Enrollment, uuid.UUID(out["enrollment_id"]))
    assert enr.user_id == student.id and enr.course_id == course.id
    ev = db.execute(select(EnrollmentEvent).where(EnrollmentEvent.enrollment_id == enr.id)).scalar_one()
    assert ev.event == "joined" and ev.actor_id == admin.id
    rows = _audit(db, student.id, "user.enrollment.add")
    assert len(rows) == 1 and rows[0].actor_id == admin.id and rows[0].reason == "support"
    assert rows[0].details == {"course_id": str(course.id), "enrollment_id": str(enr.id), "role": "student"}

    again = client.post(f"{P}/users/{student.id}/enrollments", json={"course_id": str(course.id)}, headers=auth(admin))
    assert again.status_code == 409 and _code(again) == "already_enrolled"
    assert len(_audit(db, student.id, "user.enrollment.add")) == 1


def test_add_brings_back_a_removed_student(client, db, world):
    admin, owner, student, course = world
    old = enroll(db, course, student, state="removed")
    r = client.post(f"{P}/users/{student.id}/enrollments", json={"course_id": str(course.id)}, headers=auth(admin))
    assert r.status_code == 201, r.text
    assert r.json()["enrollment_id"] == str(old.id) and r.json()["state"] == "active"


@pytest.mark.parametrize("kind", ["approved_teacher", "course_owner", "platform_admin"])
def test_teacher_accounts_never_become_students(client, db, world, kind):
    admin, owner, student, course = world
    target = {"approved_teacher": lambda: make_user(db, teacher_status="approved"), "course_owner": lambda: owner,
              "platform_admin": lambda: make_user(db, platform_admin=True)}[kind]()
    r = client.post(f"{P}/users/{target.id}/enrollments", json={"course_id": str(course.id)}, headers=auth(admin))
    assert r.status_code == 403, r.text
    assert _code(r) == "teacher_cannot_enroll"
    assert _audit(db, target.id, "user.enrollment.add") == []


def test_add_refusals(client, db, world):
    admin, owner, student, course = world
    draft = make_course(db, owner)  # draft
    concluded = make_course(db, owner, status="concluded")
    deleted = make_course(db, owner, status="published", deleted_at=datetime.now(timezone.utc))
    for c in (draft, concluded, deleted):
        r = client.post(f"{P}/users/{student.id}/enrollments", json={"course_id": str(c.id)}, headers=auth(admin))
        assert r.status_code == 409 and _code(r) == "course_not_open", r.text

    full = make_course(db, owner, status="published", enrollment_limit=1)
    enroll(db, full, make_user(db))
    r = client.post(f"{P}/users/{student.id}/enrollments", json={"course_id": str(full.id)}, headers=auth(admin))
    assert r.status_code == 409 and _code(r) == "course_full"

    r = client.post(f"{P}/users/{student.id}/enrollments", json={"course_id": str(uuid.uuid4())}, headers=auth(admin))
    assert r.status_code == 404 and _code(r) == "course_not_found"
    r = client.post(f"{P}/users/usr_missing/enrollments", json={"course_id": str(course.id)}, headers=auth(admin))
    assert r.status_code == 404 and _code(r) == "user_not_found"
    assert _audit(db, student.id, "user.enrollment.add") == []
    db.expire_all()
    assert db.execute(select(Enrollment).where(Enrollment.user_id == student.id)).first() is None


def test_add_refuses_a_suspended_organization(client, db, world):
    from app.lms.organizations.models import Organization

    admin, owner, student, course = world
    org = db.get(Organization, course.organization_id)
    org.status = "suspended"
    db.commit()
    r = client.post(f"{P}/users/{student.id}/enrollments", json={"course_id": str(course.id)}, headers=auth(admin))
    assert r.status_code == 409 and _code(r) == "course_not_open"


# ------------------------------------------------------------------ #9 remove

def test_remove_and_audit(client, db, world):
    admin, owner, student, course = world
    enr = enroll(db, course, student)
    r = client.post(f"{P}/users/{student.id}/enrollments/{enr.id}/remove", json={"reason": "asked"},
                    headers=auth(admin))
    assert r.status_code == 200, r.text
    assert r.json()["state"] == "removed" and r.json()["removed_at"]
    db.expire_all()
    row = db.get(Enrollment, enr.id)
    assert row.state == "removed" and row.removed_by_id == admin.id
    rows = _audit(db, student.id, "user.enrollment.remove")
    assert len(rows) == 1 and rows[0].reason == "asked" and rows[0].details["course_id"] == str(course.id)

    again = client.post(f"{P}/users/{student.id}/enrollments/{enr.id}/remove", json={}, headers=auth(admin))
    assert again.status_code == 409 and _code(again) == "not_active"
    assert len(_audit(db, student.id, "user.enrollment.remove")) == 1


def test_remove_refusals(client, db, world):
    admin, owner, student, course = world
    own = db.execute(select(Enrollment).where(Enrollment.course_id == course.id,
                                              Enrollment.user_id == owner.id)).scalar_one()
    r = client.post(f"{P}/users/{owner.id}/enrollments/{own.id}/remove", json={}, headers=auth(admin))
    assert r.status_code == 409 and _code(r) == "owner_immutable"
    enr = enroll(db, course, student)
    other = make_user(db)
    r = client.post(f"{P}/users/{other.id}/enrollments/{enr.id}/remove", json={}, headers=auth(admin))
    assert r.status_code == 404 and _code(r) == "enrollment_not_found"
    assert _audit(db, owner.id, "user.enrollment.remove") == [] and _audit(db, other.id, "user.enrollment.remove") == []


def test_remove_a_teacher_who_is_not_the_owner(client, db, world):
    admin, owner, student, course = world
    co = make_user(db, teacher_status="approved")
    enr = enroll(db, course, co, role="teacher")
    r = client.post(f"{P}/users/{co.id}/enrollments/{enr.id}/remove", json={}, headers=auth(admin))
    assert r.status_code == 200 and r.json()["role"] == "teacher"


# ------------------------------------------------------------------ #10 audit filters

def _entry(db, actor, action, *, target_type="user", target_id="x", at=None):
    row = AdminAuditLog(actor_id=actor.id, action=action, target_type=target_type, target_id=target_id)
    if at is not None:
        row.created_at = at
    db.add(row)
    db.commit()
    return row


def _ids(client, admin, qs: str) -> set[str]:
    r = client.get(f"{P}/audit-log?limit=100&{qs}", headers=auth(admin))
    assert r.status_code == 200, r.text
    return {i["id"] for i in r.json()["items"]}


def test_audit_filter_person_matches_actor_or_target(client, db):
    admin = make_user(db, platform_admin=True)
    person, other = make_user(db), make_user(db)
    tag = f"t.{uuid.uuid4().hex[:6]}"
    acted = _entry(db, person, tag, target_id=other.id)
    about = _entry(db, admin, tag, target_id=person.id)
    _entry(db, admin, tag, target_id=other.id)
    _entry(db, admin, tag, target_type="course", target_id=person.id)  # not a user target
    assert _ids(client, admin, f"person_id={person.id}&action={tag}") == {str(acted.id), str(about.id)}
    assert _ids(client, admin, f"person_id={person.id}") >= {str(acted.id), str(about.id)}


def test_audit_filter_action(client, db):
    admin = make_user(db, platform_admin=True)
    a, b = f"a.{uuid.uuid4().hex[:6]}", f"b.{uuid.uuid4().hex[:6]}"
    one = _entry(db, admin, a)
    _entry(db, admin, b)
    assert _ids(client, admin, f"action={a}") == {str(one.id)}


def test_audit_filter_dates_whole_utc_days_inclusive(client, db):
    admin = make_user(db, platform_admin=True)
    tag = f"d.{uuid.uuid4().hex[:6]}"
    at = lambda d, h, m=0: datetime(2026, 3, d, h, m, tzinfo=timezone.utc)  # noqa: E731
    before = _entry(db, admin, tag, at=at(9, 23, 59))
    first = _entry(db, admin, tag, at=at(10, 0, 0))
    last = _entry(db, admin, tag, at=at(12, 23, 59))
    after = _entry(db, admin, tag, at=at(13, 0, 0))
    assert _ids(client, admin, f"action={tag}&date_from=2026-03-10&date_to=2026-03-12") == {str(first.id), str(last.id)}
    assert _ids(client, admin, f"action={tag}&date_from=2026-03-12") == {str(last.id), str(after.id)}
    assert _ids(client, admin, f"action={tag}&date_to=2026-03-09") == {str(before.id)}
    assert _ids(client, admin, f"action={tag}&date_from=2026-03-10&date_to=2026-03-10") == {str(first.id)}
    r = client.get(f"{P}/audit-log?date_from=2026-03-12&date_to=2026-03-10", headers=auth(admin))
    assert r.status_code == 422 and _code(r) == "invalid_date_range"
    assert client.get(f"{P}/audit-log?date_from=12.03.2026", headers=auth(admin)).status_code == 422


def test_audit_filters_combine_and_paginate(client, db):
    admin = make_user(db, platform_admin=True)
    person = make_user(db)
    tag = f"c.{uuid.uuid4().hex[:6]}"
    base = datetime(2026, 4, 1, 12, tzinfo=timezone.utc)
    rows = [_entry(db, admin, tag, target_id=person.id, at=base + timedelta(minutes=i)) for i in range(5)]
    _entry(db, admin, tag, target_id=person.id, at=base + timedelta(days=3))
    seen, cursor = [], None
    while True:
        qs = f"person_id={person.id}&action={tag}&date_from=2026-04-01&date_to=2026-04-01&limit=2"
        body = client.get(f"{P}/audit-log?{qs}" + (f"&cursor={cursor}" if cursor else ""), headers=auth(admin)).json()
        seen += [i["id"] for i in body["items"]]
        cursor = body["next_cursor"]
        if not cursor:
            break
    assert seen == [str(r.id) for r in reversed(rows)]


def test_audit_actions_list(client, db):
    admin = make_user(db, platform_admin=True)
    body = client.get(f"{P}/audit-log/actions", headers=auth(admin)).json()
    assert body["actions"] == sorted(AUDIT_ACTIONS)
    assert {"user.enrollment.add", "user.enrollment.remove"} <= set(body["actions"])
