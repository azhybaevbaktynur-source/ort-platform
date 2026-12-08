"""Z2 (docs/archive/2026-12-03_PLATFORM_STRATEGY.md 5.3 item 2): auth emails go out after the commit and the response, with the request's
database connection back in the pool; a provider failure is logged without the address or the code, never a 5xx."""
import logging
import uuid
from unittest.mock import patch

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from app.api.v1.endpoints import auth as auth_ep
from app.core.config import settings
from app.core.logging import JsonFormatter
from app.db import session as db_session
from app.db.session import SessionLocal
from app.main import app
from app.models.user import User
from app.services import email_queue
from tests.auth_helpers import signup_fields

PASSWORD = "secretPass123"


def new_email() -> str:
    return f"z2_{uuid.uuid4().hex[:8]}@example.com"


def client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def checked_out() -> int:
    pool = db_session.engine.pool
    if not hasattr(pool, "checkedout"):
        pytest.skip("pool without a checkout count")
    return pool.checkedout()


def load(email: str) -> User:
    s = SessionLocal()
    try:
        return s.query(User).filter(User.email == email).first()
    finally:
        s.close()


@pytest.fixture
def failing_provider(monkeypatch):
    """A configured provider whose HTTP call raises (as a timeout or a refused connection would)."""
    monkeypatch.setattr(settings, "EMAIL_PROVIDER", "resend")
    monkeypatch.setattr(settings, "RESEND_API_KEY", "test-key")
    monkeypatch.setattr(settings, "EMAIL_FROM", "noreply@example.kg")
    calls = []

    def boom(url, **kw):
        calls.append(kw["json"])
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr("app.services.email_service.httpx.post", boom)
    return calls


async def test_register_succeeds_when_the_provider_raises(failing_provider, caplog):
    email = new_email()
    caplog.set_level(logging.INFO)
    async with client() as c:
        res = await c.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, **signup_fields()})
    assert res.status_code == 200, res.text
    assert res.json() == {"email": email, "verificationRequired": True,
                          "resendAfterSeconds": settings.EMAIL_RESEND_COOLDOWN_SECONDS,
                          "codeTtlMinutes": settings.EMAIL_CODE_TTL_MINUTES}
    assert len(failing_provider) == email_queue.ATTEMPTS  # one quick retry
    user = load(email)
    assert user.email_code_hash is not None and user.email_code_sent_at is not None
    code = next(ch for ch in failing_provider[0]["text"].split() if ch.isdigit() and len(ch) == 6)
    # The failure is logged by kind only: no address and no code in what the production formatter writes
    assert any(r.name == "app.services.email_queue" and r.levelno == logging.ERROR for r in caplog.records)
    out = "\n".join(JsonFormatter().format(r) for r in caplog.records)
    assert email not in out and code not in out
    queue_lines = [r.getMessage() for r in caplog.records if r.name == "app.services.email_queue"]
    assert queue_lines and not any(email in m or code in m for m in queue_lines)


async def test_forgot_password_answer_does_not_depend_on_the_account_or_the_provider(failing_provider):
    email = new_email()
    async with client() as c:
        with patch("app.api.v1.endpoints.auth.send_verification_code_email", return_value=True):
            await c.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, **signup_fields()})
        known = await c.post("/api/v1/auth/forgot-password", json={"email": email})
        unknown = await c.post("/api/v1/auth/forgot-password", json={"email": new_email()})
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()
    assert len(failing_provider) == email_queue.ATTEMPTS  # only the known account was emailed
    assert load(email).reset_token is not None


async def test_code_is_committed_and_the_connection_released_when_the_sender_runs():
    email = new_email()
    seen = {}

    def sender(to_email, code, lang="ky"):
        seen["checked_out"] = checked_out()  # before this function opens anything itself
        s = SessionLocal()
        try:
            user = s.query(User).filter(User.email == to_email).first()
            seen["committed"] = user.email_code_hash == auth_ep._secret_hash(f"{user.id}:{code}")
        finally:
            s.close()
        return True

    async with client() as c:
        with patch("app.api.v1.endpoints.auth.send_verification_code_email", side_effect=sender):
            res = await c.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD,
                                                              **signup_fields()})
    assert res.status_code == 200
    assert seen == {"checked_out": 0, "committed": True}


async def test_reset_token_is_committed_and_the_connection_released_when_the_sender_runs():
    email = new_email()
    seen = {}

    def sender(to_email, token, lang="ky"):
        seen["checked_out"] = checked_out()
        user = load(to_email)
        seen["committed"] = user.reset_token == auth_ep._secret_hash(token)
        return True

    async with client() as c:
        with patch("app.api.v1.endpoints.auth.send_verification_code_email", return_value=True):
            await c.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, **signup_fields()})
        with patch("app.api.v1.endpoints.auth.send_password_reset_email", side_effect=sender):
            res = await c.post("/api/v1/auth/forgot-password", json={"email": email})
    assert res.status_code == 200
    assert seen == {"checked_out": 0, "committed": True}


async def test_unverified_login_keeps_its_403_and_still_sends_the_code():
    email = new_email()
    sent = []
    async with client() as c:
        with patch("app.api.v1.endpoints.auth.send_verification_code_email", return_value=True):
            await c.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, **signup_fields()})
        s = SessionLocal()
        try:
            s.query(User).filter(User.email == email).update({"email_code_sent_at": None})
            s.commit()
        finally:
            s.close()
        with patch("app.api.v1.endpoints.auth.send_verification_code_email",
                   side_effect=lambda **kw: sent.append(kw) or False):
            res = await c.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert res.status_code == 403
    assert res.json() == {"detail": {"code": "email_not_verified",
                                     "message": "Email is not verified yet. Enter the code we emailed you.",
                                     "email": email, "codeSent": True,
                                     "resendAfterSeconds": settings.EMAIL_RESEND_COOLDOWN_SECONDS}}
    assert len(sent) == email_queue.ATTEMPTS and sent[0]["to_email"] == email


def test_deliver_never_raises():
    def broken():
        raise RuntimeError("provider down")

    assert email_queue.deliver("test", broken) is False
    assert email_queue.deliver("test", lambda: True) is True


async def test_queue_returns_the_request_connection_before_the_send():
    """A handler that reads after its commit holds a connection again; `get_db` would close it only after the
    background tasks (FastAPI), so the queue ends the session before the sender runs."""
    from fastapi import BackgroundTasks
    from sqlalchemy import text

    s = SessionLocal()
    try:
        s.execute(text("SELECT 1"))
        held = checked_out()
        seen = []
        tasks = BackgroundTasks()
        email_queue.queue(tasks, s, "test", lambda: seen.append(checked_out()) or True)
        assert seen == []  # nothing is sent inside the request
        await tasks()
    finally:
        s.close()
    assert held >= 1 and seen == [held - 1]
