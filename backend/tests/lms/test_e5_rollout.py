"""E5 rollout switches (docs/designs/e5-rollout.md): the stored mode per feature next to the env value, the platform
admin's `GET/PUT /admin/features/exam-space` and `/admin/features/diagnostic`, the diagnostic gate's 409 and `force`.

Effective mode: env `off` beats a stored `on`; a stored mode overrides env `allowlist`/`on`; no stored row -> the env.
The per-check cost: env `off` -> no statement; otherwise one primary-key read of both rows."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, func, literal, select

from app.core.config import settings
from app.core.route_inventory import ROUTE_POLICIES
from app.db import session as db_session
from app.lms.access import rollout
from app.lms.access.models import PlatformSetting
from app.lms.audit.models import AdminAuditLog
from app.lms.core import clock
from app.lms.enrollments.models import Enrollment
from app.lms.exam_prep import space_flag
from app.lms.plans import gate
from app.main import app
from tests.lms.factories import auth, make_user
from tests.lms.s3_support import clean_rate_limits, db  # noqa: F401
from tests.lms.test_diagnostic_d1 import _green_world

SPACE = "/api/v1/admin/features/exam-space"
DIAG = "/api/v1/admin/features/diagnostic"
FEATURES = [(rollout.EXAM_SPACE, "LMS_EXAM_SPACE"), (rollout.DIAGNOSTIC, "LMS_DIAGNOSTIC")]


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def admin(db):
    return make_user(db, platform_admin=True)


def _store(db, f, mode=None, ids=None):
    if mode is not None:
        db.merge(PlatformSetting(key=f.mode_key, value={"mode": mode}, updated_at=clock.now()))
    if ids is not None:
        db.merge(PlatformSetting(key=f.allowlist_key, value={"user_ids": ids}, updated_at=clock.now()))
    db.commit()


def _audits(db, action):
    db.expire_all()
    return list(db.execute(select(AdminAuditLog).where(AdminAuditLog.action == action)
                           .order_by(AdminAuditLog.created_at)).scalars())


class Count:
    def __init__(self):
        self.n = 0

    def __enter__(self):
        event.listen(db_session.engine, "before_cursor_execute", self._on)
        return self

    def __exit__(self, *exc):
        event.remove(db_session.engine, "before_cursor_execute", self._on)

    def _on(self, conn, cursor, statement, *args):
        if not statement.strip().upper().startswith("PRAGMA"):
            self.n += 1


# ------------------------------------------------------------------ effective mode

@pytest.mark.parametrize("f,env_attr", FEATURES)
@pytest.mark.parametrize("env,stored,listed,expected", [
    ("off", None, True, False), ("off", "on", True, False), ("off", "allowlist", True, False),  # kill switch
    ("allowlist", None, True, True), ("allowlist", None, False, False),                         # no row -> env
    ("on", None, False, True),
    ("allowlist", "on", False, True), ("allowlist", "off", True, False),                         # stored wins
    ("on", "off", True, False), ("on", "allowlist", False, False), ("on", "allowlist", True, True),
    ("bogus", "on", True, False),                                                                # unknown env = off
])
def test_effective_mode_matrix(db, monkeypatch, f, env_attr, env, stored, listed, expected):
    user, other = make_user(db), make_user(db)
    monkeypatch.setattr(settings, env_attr, env)
    _store(db, f, stored, [user.id] if listed else [other.id])
    assert rollout.enabled(db, f, user.id) is expected
    # the SQL form agrees (it hides implicit exam rows in lists)
    assert bool(db.scalar(select(rollout.visible_sql(f, user.id)))) is expected
    want = "off" if env not in ("allowlist", "on") else (stored or env)
    assert rollout.mode(db, f) == want


def test_exam_row_hidden_follows_the_stored_mode(db, monkeypatch):
    user = make_user(db)

    class ExamRow:  # an implicit exam enrolment row, as SQL
        source = literal("exam")

    def hidden() -> bool:
        return bool(db.scalar(select(space_flag.exam_row_hidden(ExamRow, user.id))))

    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "allowlist")
    assert hidden()  # empty list
    _store(db, rollout.EXAM_SPACE, ids=[user.id])
    assert not hidden()
    _store(db, rollout.EXAM_SPACE, "off")
    assert hidden()
    _store(db, rollout.EXAM_SPACE, "on", ids=[])
    assert not hidden()
    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "off")
    assert hidden()  # the kill switch
    # a real list query compiles and runs
    assert db.scalar(select(func.count()).select_from(Enrollment)
                     .where(space_flag.exam_row_hidden(Enrollment, user.id))) == 0


@pytest.mark.parametrize("f,env_attr", FEATURES)
def test_statement_cost(db, monkeypatch, f, env_attr):
    uid = make_user(db).id
    _store(db, f, "on", [uid])
    monkeypatch.setattr(settings, env_attr, "off")
    with Count() as c:
        assert rollout.enabled(db, f, uid) is False
    assert c.n == 0  # the kill switch reads nothing
    for env in ("allowlist", "on"):
        monkeypatch.setattr(settings, env_attr, env)
        with Count() as c:
            assert rollout.enabled(db, f, uid) is True
        assert c.n == 1, env  # one primary-key read of both rows


# ------------------------------------------------------------------ admin API

def test_routes_are_declared():
    for p in (SPACE, DIAG):
        for m in ("GET", "PUT"):
            assert ROUTE_POLICIES[(m, p)] == "platform_admin"


@pytest.mark.parametrize("path", [SPACE, DIAG])
def test_platform_admin_only(db, client, path):
    teacher = make_user(db, teacher_status="approved")
    assert client.get(path, headers=auth(teacher)).status_code == 403
    assert client.put(path, headers=auth(teacher), json={"mode": "on"}).status_code == 403
    assert client.get(path).status_code in (401, 403)


def test_exam_space_mode_and_list_audited(db, client, admin, monkeypatch):
    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "allowlist")
    s1 = make_user(db, email="first@test.example", display_name="Первый")
    s2 = make_user(db)
    r = client.get(SPACE, headers=auth(admin))
    assert r.json() == {"mode": "allowlist", "env_mode": "allowlist", "stored_mode": None, "kill_switch": False,
                        "user_ids": [], "users": []}
    r = client.put(SPACE, headers=auth(admin), json={"user_ids": [s1.id]})
    assert r.status_code == 200 and r.json()["users"] == [{"id": s1.id, "email": "first@test.example",
                                                          "display_name": "Первый"}]
    assert client.get("/api/v1/me/bootstrap", headers=auth(s1)).json()["features"]["exam_space"] is True
    assert client.get("/api/v1/me/bootstrap", headers=auth(s2)).json()["features"]["exam_space"] is False
    # «Для всех»: the stored mode overrides the env allow-list; the list is kept
    r = client.put(SPACE, headers=auth(admin), json={"mode": "on"})
    assert r.status_code == 200 and (r.json()["mode"], r.json()["stored_mode"], r.json()["user_ids"]) == ("on", "on", [s1.id])
    assert client.get("/api/v1/me/bootstrap", headers=auth(s2)).json()["features"]["exam_space"] is True
    # the env kill switch beats the stored `on`
    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "off")
    r = client.get(SPACE, headers=auth(admin)).json()
    assert (r["mode"], r["stored_mode"], r["kill_switch"]) == ("off", "on", True)
    assert client.get("/api/v1/me/bootstrap", headers=auth(s2)).json()["features"]["exam_space"] is False
    rows = _audits(db, "features.exam_space_update")
    assert len(rows) == 2
    assert rows[1].details["mode_before"] == "allowlist" and rows[1].details["mode_after"] == "on"
    assert all(s1.id not in str(a.details) for a in rows)  # modes and counts only
    # validation
    assert client.put(SPACE, headers=auth(admin), json={"mode": "maybe"}).status_code == 422
    assert client.put(SPACE, headers=auth(admin), json={"mode": "on", "force": True}).status_code == 422
    assert client.put(SPACE, headers=auth(admin), json={"user_ids": ["usr_nobody"]}).json()["error"]["code"] == "user_not_found"
    assert client.put(SPACE, headers=auth(admin), json={}).status_code == 200  # nothing changes, nothing audited
    assert len(_audits(db, "features.exam_space_update")) == 2


def test_diagnostic_on_needs_a_green_gate_or_force(db, client, admin, monkeypatch):
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "allowlist")
    # no exam course with a published diagnostic: nothing to go live with
    r = client.put(DIAG, headers=auth(admin), json={"mode": "on"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "diagnostic_gate_not_green"
    assert r.json()["error"]["details"]["failing"][0]["checks"] == ["no_diagnostic"]
    owner, exam = _green_world(db)
    r = client.put(DIAG, headers=auth(admin), json={"mode": "on"})
    assert r.status_code == 409
    assert r.json()["error"]["details"]["failing"] == [{"course_id": str(exam.id), "language": "ru",
                                                        "checks": ["owner_phone"]}]
    assert gate.mode(db) == "allowlist" and _audits(db, "features.diagnostic_update") == []
    # allow-list and `allowlist`/`off` need no gate
    s = make_user(db)
    r = client.put(DIAG, headers=auth(admin), json={"mode": "allowlist", "user_ids": [s.id]})
    assert r.status_code == 200 and r.json()["users"][0]["id"] == s.id
    assert gate.enabled(db, s.id) and not gate.enabled(db, owner.id)
    # force: on, audited with the failing checks
    r = client.put(DIAG, headers=auth(admin), json={"mode": "on", "force": True})
    assert r.status_code == 200 and r.json()["mode"] == "on"
    rows = _audits(db, "features.diagnostic_update")
    assert len(rows) == 2 and rows[1].details["force"] is True
    assert rows[1].details["failing"][0]["checks"] == ["owner_phone"]
    db.expire_all()
    assert gate.enabled(db, owner.id)
    assert client.get("/api/v1/admin/diagnostic-gate", headers=auth(admin)).json()["flag"]["mode"] == "on"
    # back to the list, then on with a green gate: no force needed
    assert client.put(DIAG, headers=auth(admin), json={"mode": "off"}).status_code == 200
    assert client.put(f"/api/v1/admin/diagnostic-gate/{exam.id}", headers=auth(admin),
                      json={"owner_phone_ok": True}).json()["ready"]
    r = client.put(DIAG, headers=auth(admin), json={"mode": "on"})
    assert r.status_code == 200, r.text
    assert "force" not in _audits(db, "features.diagnostic_update")[-1].details
    # the env kill switch
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "off")
    r = client.get(DIAG, headers=auth(admin)).json()
    assert (r["mode"], r["stored_mode"], r["kill_switch"]) == ("off", "on", True)
    assert not gate.enabled(db, owner.id)
