"""Admin review 2026-12 #2 (named targets, no N+1) and #3 (organization journal includes details.organization_id)."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event

from app.db import session as db_session
from app.db.session import SessionLocal
from app.lms.access.models import ActivationCodeBatch
from app.lms.audit import service as audit
from app.main import app
from tests.lms.factories import auth, make_course, make_user
from tests.lms.org_support import make_org

P = "/api/v1/platform"


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


def _batch(db, admin, label="Gift batch") -> ActivationCodeBatch:
    b = ActivationCodeBatch(label=label, duration_days=30, count=1, created_by_id=admin.id)
    db.add(b)
    db.commit()
    return b


async def test_targets_and_detail_ids_are_named_with_admin_links(client, db):
    admin = make_user(db, platform_admin=True)
    person = make_user(db, display_name="Айгуль Тестова")
    teacher = make_user(db, teacher_status="approved")
    course = make_course(db, teacher, title={"ru": "Алгебра 7", "en": "Algebra 7"})
    org = make_org(db, name="Лицей №1")
    batch = _batch(db, admin, label="Весна 2026")
    gone = str(uuid.uuid4())
    tag = uuid.uuid4().hex[:8]
    audit.record(db, actor=admin, action="user.disable", target_type="user", target_id=person.id, reason=tag)
    audit.record(db, actor=admin, action="course.delete", target_type="course", target_id=str(course.id), reason=tag,
                 details={"organization_id": str(org.id), "user_id": person.id})
    audit.record(db, actor=admin, action="organization.update", target_type="organization", target_id=str(org.id),
                 reason=tag)
    audit.record(db, actor=admin, action="access.batch_create", target_type="access_batch", target_id=str(batch.id),
                 reason=tag)
    audit.record(db, actor=admin, action="course.restore", target_type="course", target_id=gone, reason=tag,
                 details={"organization_id": str(uuid.uuid4())})
    db.commit()

    r = await client.get(f"{P}/audit-log?actor_id={admin.id}&limit=50", headers=auth(admin))
    assert r.status_code == 200, r.text
    by = {i["action"]: i for i in r.json()["items"] if i["reason"] == tag}
    u = by["user.disable"]["target_ref"]
    assert (u["name"], u["link_kind"], u["link_id"], u["missing"]) == ("Айгуль Тестова", "user", person.id, False)
    c = by["course.delete"]
    assert c["target_ref"]["title"]["ru"] == "Алгебра 7" and c["target_ref"]["link_kind"] == "course"
    assert c["detail_refs"]["organization_id"]["name"] == "Лицей №1"
    assert c["detail_refs"]["organization_id"]["link_kind"] == "organization"
    assert c["detail_refs"]["user_id"]["name"] == "Айгуль Тестова"
    o = by["organization.update"]["target_ref"]
    assert (o["name"], o["link_kind"], o["link_id"]) == ("Лицей №1", "organization", str(org.id))
    b = by["access.batch_create"]["target_ref"]
    assert (b["name"], b["link_kind"], b["link_id"]) == ("Весна 2026", "access_batch", str(batch.id))
    d = by["course.restore"]
    assert d["target_ref"]["missing"] is True and d["target_ref"]["name"] is None
    assert d["detail_refs"]["organization_id"]["missing"] is True


async def test_named_page_costs_a_fixed_number_of_statements(client, db):
    """No N+1: 40 rows over users, courses and organizations cost the same statements as 8 rows."""
    admin = make_user(db, platform_admin=True)
    teacher = make_user(db, teacher_status="approved")

    def seed(n: int, tag: str):
        for i in range(n):
            u = make_user(db)
            c = make_course(db, teacher)
            o = make_org(db, name=f"Org {i}")
            audit.record(db, actor=admin, action="user.enable", target_type="user", target_id=u.id, reason=tag)
            audit.record(db, actor=admin, action="course.unlist", target_type="course", target_id=str(c.id),
                         reason=tag, details={"organization_id": str(o.id), "user_id": u.id})
            audit.record(db, actor=admin, action="organization.update", target_type="organization",
                         target_id=str(o.id), reason=tag)
        db.commit()

    async def count(tag: str, n: int) -> int:
        statements = []

        def on(conn, cursor, statement, params, context, executemany):
            if "rate_limit_buckets" in statement or statement.strip().upper().startswith(("PRAGMA", "SELECT 1")):
                return
            statements.append(statement)

        event.listen(db_session.engine, "before_cursor_execute", on)
        try:
            r = await client.get(f"{P}/audit-log?actor_id={admin.id}&limit=100", headers=auth(admin))
        finally:
            event.remove(db_session.engine, "before_cursor_execute", on)
        assert r.status_code == 200, r.text
        assert sum(1 for i in r.json()["items"] if i["reason"] == tag) == 3 * n
        return len(statements)

    t1 = uuid.uuid4().hex[:8]
    seed(3, t1)
    small = await count(t1, 3)
    t2 = uuid.uuid4().hex[:8]
    seed(12, t2)
    large = await count(t2, 12)
    assert large == small, (small, large)
    assert large <= 9, large


async def test_audit_log_stays_platform_admin_only(client, db):
    org = make_org(db)
    for who in (make_user(db), make_user(db, teacher_status="approved")):
        r = await client.get(f"{P}/audit-log?organization_id={org.id}", headers=auth(who))
        assert r.status_code == 403, r.text
    r = await client.get(f"{P}/audit-log?organization_id={org.id}")
    assert r.status_code == 401, r.text


async def test_org_journal_lists_member_events_of_that_org_only(client, db):
    admin = make_user(db, platform_admin=True)
    school, other = make_org(db, name="Lyceum"), make_org(db, name="Other school")
    a, b = make_user(db), make_user(db)
    r = await client.post(f"{P}/organizations/{school.id}/members", json={"user_id": a.id, "role": "teacher"},
                          headers=auth(admin))
    assert r.status_code in (200, 201), r.text
    r = await client.post(f"{P}/organizations/{other.id}/members", json={"user_id": b.id, "role": "teacher"},
                          headers=auth(admin))
    assert r.status_code in (200, 201), r.text
    audit.record(db, actor=admin, action="organization.update", target_type="organization", target_id=str(school.id))
    db.commit()

    r = await client.get(f"{P}/audit-log?organization_id={school.id}", headers=auth(admin))
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    actions = sorted(i["action"] for i in items)
    assert actions == ["organization.member.add", "organization.update"], actions
    add = next(i for i in items if i["action"] == "organization.member.add")
    assert add["target_ref"]["link_id"] == a.id
    assert all(i["target_id"] != b.id for i in items)

    # paginated: one entry per page, the cursor reaches the second and stops
    r1 = (await client.get(f"{P}/audit-log?organization_id={school.id}&limit=1", headers=auth(admin))).json()
    assert len(r1["items"]) == 1 and r1["next_cursor"]
    r2 = (await client.get(f"{P}/audit-log?organization_id={school.id}&limit=1&cursor={r1['next_cursor']}",
                           headers=auth(admin))).json()
    assert len(r2["items"]) == 1 and r2["items"][0]["id"] != r1["items"][0]["id"]
