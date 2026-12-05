"""Admin fix round 2026-12 #5: the admin detail GETs (user, organization, gift-code batch) answer a wrong or malformed
id with 404 and a specific code (never a 422 validation error), and only after the platform-admin check."""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.db.session import SessionLocal
from app.main import app
from tests.lms.factories import auth, make_user

V = "/api/v1"
BAD_IDS = ["not-a-uuid", "123", str(uuid.uuid4())]


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.close()


def code_of(res) -> str:
    return ((res.json() or {}).get("error") or {}).get("code")


@pytest.mark.parametrize("bad", BAD_IDS)
@pytest.mark.parametrize("path,code", [
    ("/platform/users/{id}", "user_not_found"),
    ("/platform/organizations/{id}", "organization_not_found"),
    ("/platform/organizations/{id}/usage", "organization_not_found"),
    ("/platform/access/batches/{id}", "batch_not_found"),
    ("/platform/access/batches/{id}/codes", "batch_not_found"),
])
def test_admin_detail_unknown_or_malformed_id_is_404(client, db, path, code, bad):
    admin = make_user(db, platform_admin=True)
    res = client.get(V + path.format(id=bad), headers=auth(admin))
    assert res.status_code == 404, res.text
    assert code_of(res) == code


@pytest.mark.parametrize("path", [
    "/platform/users/not-a-uuid", "/platform/organizations/not-a-uuid", "/platform/access/batches/not-a-uuid",
])
def test_admin_detail_not_found_needs_platform_admin_first(client, db, path):
    plain = make_user(db)
    assert client.get(V + path, headers=auth(plain)).status_code == 403
    assert client.get(V + path).status_code == 401


def test_admin_detail_existing_ids_still_load(client, db):
    admin = make_user(db, platform_admin=True)
    res = client.post(f"{V}/platform/access/batches", json={"label": "B", "count": 1, "duration_days": 30},
                      headers=auth(admin))
    assert res.status_code == 201, res.text
    bid = res.json()["id"]
    assert client.get(f"{V}/platform/access/batches/{bid}", headers=auth(admin)).status_code == 200
    assert client.get(f"{V}/platform/access/batches/{bid}/codes", headers=auth(admin)).status_code == 200
    assert client.get(f"{V}/platform/users/{admin.id}", headers=auth(admin)).status_code == 200
    with SessionLocal() as s:
        from app.lms.organizations.defaults import ensure_platform_org
        from app.lms.organizations.ids import platform_org_id
        ensure_platform_org(s.connection())
        s.commit()
    assert client.get(f"{V}/platform/organizations/{platform_org_id()}", headers=auth(admin)).status_code == 200
    assert client.get(f"{V}/platform/organizations/{platform_org_id()}/usage", headers=auth(admin)).status_code == 200
