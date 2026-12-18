"""Finik QR payments (docs/designs/finik-payments.md): the signing scheme, checkout, the webhook, status, the switch.

Two throwaway RSA key pairs per run: ours (signs the create-payment call; the fake Finik checks it) and Finik's (signs
webhooks; the server checks them with `FINIK_WEBHOOK_PUBLIC_KEY`). No network: Finik is an `httpx.MockTransport`."""
from __future__ import annotations

import functools
import json
import time
import uuid
from datetime import timedelta

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.db.session import SessionLocal
from app.lms.access.models import AccessPass
from app.lms.attempts.timing import as_utc
from app.lms.audit.models import AdminAuditLog
from app.lms.payments import finik
from app.lms.payments.models import Payment
from app.main import app
from tests.lms.attempt_support import T0, frozen_clock  # noqa: F401
from tests.lms.factories import auth, make_user

V = "/api/v1"
HOOK = "https://api.bilimspace.org/api/v1/webhooks/finik"
QR = "https://qr.finik.kg/p/abc"
ACCOUNT = "acc-1"


def _pem_private(k: rsa.RSAPrivateKey) -> str:
    return k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                           serialization.NoEncryption()).decode()


def _pem_public(k: rsa.RSAPrivateKey) -> str:
    return k.public_key().public_bytes(serialization.Encoding.PEM,
                                       serialization.PublicFormat.SubjectPublicKeyInfo).decode()


_REAL_CREATE = finik.create_payment
OURS = rsa.generate_private_key(public_exponent=65537, key_size=2048)
FINIKS = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(autouse=True)
def no_background_sweep(monkeypatch):
    monkeypatch.setattr(settings, "ATTEMPT_SWEEP_INTERVAL_S", 10**9)


@pytest.fixture
def finik_env(monkeypatch):
    # the private key as Render holds it: one line with literal "\n"
    monkeypatch.setattr(settings, "FINIK_BASE_URL", "https://beta.api.acquiring.averspay.kg")
    monkeypatch.setattr(settings, "FINIK_API_KEY", "test-api-key")
    monkeypatch.setattr(settings, "FINIK_ACCOUNT_ID", ACCOUNT)
    monkeypatch.setattr(settings, "FINIK_PRIVATE_KEY", _pem_private(OURS).replace("\n", "\\n"))
    monkeypatch.setattr(settings, "FINIK_WEBHOOK_PUBLIC_KEY", _pem_public(FINIKS))
    monkeypatch.setattr(settings, "FINIK_WEBHOOK_URL", HOOK)
    monkeypatch.setattr(settings, "FRONTEND_URL", "https://bilimspace.org")


class FakeFinik:
    """Answers `POST /v1/payment` like Finik (302 to the QR page) after checking our signature."""

    def __init__(self, location: str = QR, status: int = 302):
        self.location, self.status, self.requests = location, status, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        body = json.loads(request.content)
        data = finik.canonical(method="POST", path=request.url.path, host=request.url.host, headers=request.headers,
                               query=None, body=body)
        assert finik.signature_ok(OURS.public_key(), data, request.headers["signature"]), "our signature"
        if self.status == 302:
            return httpx.Response(302, headers={"location": self.location})
        return httpx.Response(self.status, json={"StatusCode": self.status, "ErrorMessage": "nope"})


@pytest.fixture
def fake(monkeypatch, finik_env):
    f = FakeFinik()
    monkeypatch.setattr(finik, "create_payment", functools.partial(_REAL_CREATE, transport=httpx.MockTransport(f)))
    return f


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


def setup_shop(client, db, *, allow=True, prices=None):
    admin = make_user(db, platform_admin=True, display_name="Admin")
    student = make_user(db, display_name="Student")
    r = client.put(f"{V}/platform/access/settings", headers=auth(admin),
                   json={"prices": prices if prices is not None else {"month_1": 990, "month_3": 2490, "season": None}})
    assert r.status_code == 200, r.text
    if allow:
        r = client.put(f"{V}/admin/features/payments", headers=auth(admin),
                       json={"mode": "allowlist", "user_ids": [student.id]})
        assert r.status_code == 200, r.text
    return admin, student


def checkout(client, user, plan="month_1", lang="ru"):
    return client.post(f"{V}/me/pro/checkout", json={"plan": plan, "lang": lang}, headers=auth(user))


def hook_body(payment_id, *, amount=990, status="succeeded", account=ACCOUNT, tx=None):
    body = {"id": f"op-{payment_id}_DEBIT", "transactionId": tx or str(payment_id), "status": status, "amount": amount,
            "fields": {"amount": amount, "paymentId": str(payment_id)}, "transactionDate": 1781697937466}
    if account is not None:
        body["data"] = {"accountId": account, "name_en": "BilimSpace Pro"}
    return body


def send_hook(client, body, *, key=FINIKS, host="api.bilimspace.org", path="/api/v1/webhooks/finik", stamp=None,
              raw=None, extra_headers=None):
    stamp = str(int(time.time() * 1000)) if stamp is None else stamp
    headers = {"x-api-timestamp": stamp, **(extra_headers or {})}
    data = finik.canonical(method="POST", path=path, host=host, headers=headers, query=None, body=body)
    sig = finik.sign(key, data)
    content = raw if raw is not None else json.dumps(body, ensure_ascii=False).encode()
    return client.post(f"{V}/webhooks/finik", content=content,
                       headers={"content-type": "application/json", "signature": sig, **headers})


def passes_of(db, user):
    db.expire_all()
    return db.execute(select(AccessPass).where(AccessPass.user_id == user.id)).scalars().all()


def payment_row(db, pid):
    db.expire_all()
    return db.get(Payment, uuid.UUID(str(pid)))


# ------------------------------------------------------------------ the signing scheme

def test_canonical_string_is_finiks_scheme():
    """Pinned vector (cross-checked byte for byte against Finik's reference `python-authorizer` Signer): lowercase
    method, the path, host + sorted x-api-* headers, sorted query only when present, top-level-sorted JSON."""
    got = finik.canonical(method="POST", path="/a%20b", host="h.kg",
                          headers={"X-Api-Timestamp": "1", "x-api-key": "K", "Content-Type": "application/json"},
                          query={"z": "1 2", "a": "ä"}, body={"b": [1, {"y": 2, "x": 1}], "a": None, "c": "Кыргыз"})
    assert got == ('post\n/a b\nhost:h.kg&x-api-key:K&x-api-timestamp:1\na=%C3%A4&z=1%202\n'
                   '{"a":null,"b":[1,{"y":2,"x":1}],"c":"Кыргыз"}')
    assert finik.canonical(method="GET", path="/", host="h", headers={}, query=None, body=None) == "get\n/\nhost:h\n"
    sig = finik.sign(OURS, got)
    assert finik.signature_ok(OURS.public_key(), got, sig)
    assert not finik.signature_ok(OURS.public_key(), got + " ", sig)
    assert not finik.signature_ok(FINIKS.public_key(), got, sig)
    assert not finik.signature_ok(OURS.public_key(), got, "not base64!")


def test_config_is_off_unless_complete_and_on_finiks_hosts(monkeypatch, finik_env):
    assert finik.config() is not None
    monkeypatch.setattr(settings, "FINIK_BASE_URL", "https://evil.example")
    assert finik.config() is None
    monkeypatch.setattr(settings, "FINIK_BASE_URL", "https://api.acquiring.averspay.kg")
    monkeypatch.setattr(settings, "FINIK_WEBHOOK_URL", "http://api.bilimspace.org/api/v1/webhooks/finik")
    assert finik.config() is None
    monkeypatch.setattr(settings, "FINIK_WEBHOOK_URL", HOOK)
    monkeypatch.setattr(settings, "FINIK_WEBHOOK_PUBLIC_KEY", "not a pem")
    assert finik.config() is None
    monkeypatch.setattr(settings, "FINIK_WEBHOOK_PUBLIC_KEY", "")
    assert finik.config() is None


def test_checkout_host_rule():
    assert finik.checkout_host_ok("https://qr.finik.kg/p/1")
    assert finik.checkout_host_ok("https://finik.kg/x")
    for bad in ("http://qr.finik.kg/p", "https://qr.finik.kg.evil.com/p", "https://evilfinik.kg/p", "javascript:alert(1)",
                "https://evil.com/?u=finik.kg", "//qr.finik.kg/p"):
        assert not finik.checkout_host_ok(bad), bad


# ------------------------------------------------------------------ checkout

def test_checkout_creates_a_pending_payment_at_the_owner_price(client, db, fake, frozen_clock):
    _admin, s = setup_shop(client, db)
    assert client.get(f"{V}/me/access/offer", headers=auth(s)).json()["pay_online"] is True
    r = checkout(client, s, "month_3", "ky")
    assert r.status_code == 200, r.text
    assert r.json()["checkout_url"] == QR
    p = payment_row(db, r.json()["payment_id"])
    assert (p.user_id, p.plan, p.amount_kgs, p.status, p.pass_id) == (s.id, "month_3", 2490, "pending", None)
    sent = json.loads(fake.requests[0].content)
    assert sent["Amount"] == 2490 and sent["CardType"] == "FINIK_QR" and sent["PaymentId"] == str(p.id)
    assert sent["Lang"] == "ky" and sent["RedirectUrl"] == f"https://bilimspace.org/ky/pro/payment?id={p.id}"
    assert sent["Data"]["accountId"] == ACCOUNT and sent["Data"]["webhookUrl"] == HOOK
    assert str(fake.requests[0].url) == "https://beta.api.acquiring.averspay.kg/v1/payment"
    assert fake.requests[0].headers["x-api-key"] == "test-api-key"


def test_checkout_is_off_without_the_switch_and_for_others(client, db, fake):
    _admin, s = setup_shop(client, db, allow=False)
    assert client.get(f"{V}/me/access/offer", headers=auth(s)).json()["pay_online"] is False
    assert code_of(checkout(client, s)) == "payment_unavailable"
    assert db.execute(select(Payment)).first() is None


def test_checkout_is_off_without_finik_settings(client, db, monkeypatch, fake):
    _admin, s = setup_shop(client, db)
    monkeypatch.setattr(settings, "FINIK_API_KEY", "")
    assert client.get(f"{V}/me/access/offer", headers=auth(s)).json()["pay_online"] is False
    assert code_of(checkout(client, s)) == "payment_unavailable"


def test_kill_switch_beats_the_allow_list(client, db, monkeypatch, fake):
    _admin, s = setup_shop(client, db)
    monkeypatch.setattr(settings, "LMS_PAYMENTS", "off")
    assert code_of(checkout(client, s)) == "payment_unavailable"


def test_a_plan_without_a_price_cannot_be_bought(client, db, fake):
    _admin, s = setup_shop(client, db, prices={"month_1": None, "month_3": 2490, "season": None})
    r = checkout(client, s, "month_1")
    assert r.status_code == 422 and code_of(r) == "plan_price_not_set"
    assert code_of(checkout(client, s, "season")) == "plan_unavailable"  # no season end set
    assert not fake.requests


def test_checkout_input_is_strict(client, db, fake):
    _admin, s = setup_shop(client, db)
    assert client.post(f"{V}/me/pro/checkout", json={"plan": "month_1", "amount": 1}, headers=auth(s)).status_code == 422
    assert client.post(f"{V}/me/pro/checkout", json={"plan": "week"}, headers=auth(s)).status_code == 422
    assert client.post(f"{V}/me/pro/checkout", json={"plan": "month_1", "lang": "de"}, headers=auth(s)).status_code == 422
    assert client.post(f"{V}/me/pro/checkout", json={"plan": "month_1"}).status_code == 401


def test_checkout_is_rate_limited(client, db, fake):
    _admin, s = setup_shop(client, db)
    for _ in range(10):
        assert checkout(client, s).status_code == 200
    assert checkout(client, s).status_code == 429


def test_finik_refusal_or_a_foreign_redirect_fails_the_payment(client, db, fake):
    _admin, s = setup_shop(client, db)
    fake.status = 400
    r = checkout(client, s)
    assert r.status_code == 502 and code_of(r) == "payment_provider_error"
    fake.status, fake.location = 302, "https://evil.example/qr"
    assert checkout(client, s).status_code == 502
    db.expire_all()
    assert {p.status for p in db.execute(select(Payment)).scalars()} == {"failed"}


# ------------------------------------------------------------------ the webhook

def _paid_setup(client, db, plan="month_1"):
    _admin, s = setup_shop(client, db)
    r = checkout(client, s, plan)
    assert r.status_code == 200, r.text
    return s, r.json()["payment_id"]


def test_signed_webhook_grants_one_pass_and_replays_change_nothing(client, db, fake, frozen_clock):
    s, pid = _paid_setup(client, db)
    r = send_hook(client, hook_body(pid))
    assert r.status_code == 200 and r.json()["result"] == "paid", r.text
    p = payment_row(db, pid)
    (ps,) = passes_of(db, s)
    assert (p.status, p.pass_id, ps.source, ps.plan) == ("paid", ps.id, "payment", "month_1")
    assert (as_utc(ps.ends_at) - as_utc(ps.starts_at)).days == 30 and as_utc(ps.starts_at) == T0
    assert client.get(f"{V}/me/access", headers=auth(s)).json()["active"] is True
    st = client.get(f"{V}/me/pro/payments/{pid}", headers=auth(s)).json()
    assert st["status"] == "paid" and st["access"]["active"] is True
    for _ in range(2):  # Finik delivers at least once
        assert send_hook(client, hook_body(pid)).json()["result"] == "duplicate"
    assert len(passes_of(db, s)) == 1
    db.expire_all()
    rows = db.execute(select(AdminAuditLog).where(AdminAuditLog.action == "access.payment")).scalars().all()
    assert len(rows) == 1 and rows[0].actor_id == s.id and rows[0].details["amount_kgs"] == 990


def test_a_paid_pass_extends_an_active_chain(client, db, fake, frozen_clock):
    s, pid = _paid_setup(client, db, "month_3")
    pid2 = checkout(client, s, "month_1").json()["payment_id"]
    send_hook(client, hook_body(pid, amount=2490))
    send_hook(client, hook_body(pid2))
    first, second = sorted(passes_of(db, s), key=lambda p: p.starts_at)
    assert as_utc(second.starts_at) == as_utc(first.ends_at)
    assert (as_utc(second.ends_at) - T0).days == 120


@pytest.mark.parametrize("case", ["bad_key", "stale", "future", "tampered", "other_host", "other_path", "no_sig",
                                  "big", "x_api_header_added"])
def test_unsigned_or_altered_webhooks_are_refused(client, db, fake, case):
    s, pid = _paid_setup(client, db)
    body = hook_body(pid)
    if case == "bad_key":
        r = send_hook(client, body, key=OURS)
    elif case == "stale":
        r = send_hook(client, body, stamp=str(int(time.time() * 1000) - 6 * 60 * 1000))
    elif case == "future":
        r = send_hook(client, body, stamp=str(int(time.time() * 1000) + 6 * 60 * 1000))
    elif case == "tampered":
        r = send_hook(client, body, raw=json.dumps(hook_body(pid, amount=1)).encode())
    elif case == "other_host":
        r = send_hook(client, body, host="evil.example")
    elif case == "other_path":
        r = send_hook(client, body, path="/x")
    elif case == "no_sig":
        r = client.post(f"{V}/webhooks/finik", json=body, headers={"x-api-timestamp": str(int(time.time() * 1000))})
    elif case == "big":
        r = send_hook(client, body, raw=json.dumps({**body, "pad": "x" * 70_000}).encode())
    else:  # a header Finik did not sign, added on the way
        stamp = str(int(time.time() * 1000))
        data = finik.canonical(method="POST", path="/api/v1/webhooks/finik", host="api.bilimspace.org",
                               headers={"x-api-timestamp": stamp}, query=None, body=body)
        r = client.post(f"{V}/webhooks/finik", content=json.dumps(body).encode(),
                        headers={"signature": finik.sign(FINIKS, data), "x-api-timestamp": stamp, "x-api-extra": "1"})
    assert r.status_code == 401, (case, r.text)
    assert payment_row(db, pid).status == "pending" and passes_of(db, s) == []


@pytest.mark.parametrize("case,reason", [("amount_low", "amount"), ("amount_high", "amount"), ("amount_text", "amount"),
                                         ("no_amount", "amount"), ("account", "account"), ("no_account", "account"),
                                         ("no_data", "account")])
def test_signed_but_mismatching_webhooks_grant_nothing_and_go_to_review(client, db, fake, case, reason):
    s, pid = _paid_setup(client, db)
    body = hook_body(pid, account={"account": "someone-else", "no_account": None}.get(case, ACCOUNT))
    if case == "no_account":  # `data` without our account id: another merchant's QR echoing our PaymentId
        body["data"] = {"name_en": "Shop"}
    elif case == "no_data":
        del body["data"]
    if case == "amount_low":
        body["amount"] = 1
    elif case == "amount_high":
        body["amount"] = 99999
    elif case == "amount_text":
        body["amount"] = "990"
    elif case == "no_amount":
        del body["amount"]
    r = send_hook(client, body)
    assert r.status_code == 200 and r.json()["result"] == "review", r.text
    p = payment_row(db, pid)
    assert (p.status, p.review_reason, p.pass_id) == ("review", reason, None)
    assert passes_of(db, s) == []
    assert send_hook(client, hook_body(pid)).json()["result"] == "duplicate"  # a later good one changes nothing
    assert passes_of(db, s) == []


def test_a_qr_paid_after_24_hours_goes_to_review(client, db, fake, frozen_clock):
    s, pid = _paid_setup(client, db)
    frozen_clock.advance(25 * 3600)
    assert send_hook(client, hook_body(pid)).json()["result"] == "review"
    assert payment_row(db, pid).review_reason == "stale" and passes_of(db, s) == []


def test_a_season_that_no_longer_adds_anything_goes_to_review(client, db, fake, frozen_clock):
    admin, s = setup_shop(client, db, prices={"month_1": 990, "month_3": 2490, "season": 1500})
    season_end = (T0 + timedelta(days=30)).date().isoformat()
    assert client.put(f"{V}/platform/access/settings", json={"season_end": season_end},
                      headers=auth(admin)).status_code == 200
    pid = checkout(client, s, "season").json()["payment_id"]
    # meanwhile the person got 90 days by hand: the season would add nothing
    r = client.post(f"{V}/platform/users/{s.id}/access/grant", json={"reason": "r", "plan": "month_3"},
                    headers=auth(admin))
    assert r.status_code == 201, r.text
    assert send_hook(client, hook_body(pid, amount=1500)).json()["result"] == "review"
    assert payment_row(db, pid).review_reason == "season_ended" and len(passes_of(db, s)) == 1


def test_a_signature_over_the_raw_body_is_accepted_too(client, db, fake):
    """In case Finik signs the bytes it sends (spacing, key order) instead of the re-serialised form."""
    s, pid = _paid_setup(client, db)
    body = hook_body(pid)
    raw = json.dumps(body, indent=2, ensure_ascii=True)
    stamp = str(int(time.time() * 1000))
    head = finik._head(method="POST", path="/api/v1/webhooks/finik", host="api.bilimspace.org",
                       headers={"x-api-timestamp": stamp}, query=None)
    r = client.post(f"{V}/webhooks/finik", content=raw.encode(),
                    headers={"signature": finik.sign(FINIKS, head + raw), "x-api-timestamp": stamp})
    assert r.status_code == 200 and r.json()["result"] == "paid", r.text


@pytest.mark.parametrize("stamp", ["²", "9" * 5000, "-1", " 12", "1e10"])
def test_odd_timestamps_are_refused_not_crashed(client, db, fake, stamp):
    _s, pid = _paid_setup(client, db)
    r = client.post(f"{V}/webhooks/finik", content=json.dumps(hook_body(pid)).encode(),
                    headers={"signature": b"AAAA", "x-api-timestamp": stamp.encode("utf-8")})
    assert r.status_code == 401


def test_webhook_for_a_deleted_account_goes_to_review(client, db, fake, frozen_clock):
    s, pid = _paid_setup(client, db)
    user = db.get(type(s), s.id)
    user.deleted_at = T0
    db.commit()
    assert send_hook(client, hook_body(pid)).json()["result"] == "review"
    assert payment_row(db, pid).review_reason == "user_deleted" and passes_of(db, s) == []


def test_other_statuses_and_unknown_payments_are_answered_without_effect(client, db, fake):
    s, pid = _paid_setup(client, db)
    assert send_hook(client, hook_body(pid, status="FAILED")).json()["result"] == "ignored"
    assert send_hook(client, hook_body(uuid.uuid4())).json()["result"] == "unknown"
    body = hook_body(pid)
    body["fields"]["paymentId"] = "not-a-uuid"
    body["transactionId"] = "also-not"
    assert send_hook(client, body).json()["result"] == "unknown"
    assert payment_row(db, pid).status == "pending" and passes_of(db, s) == []
    assert send_hook(client, hook_body(pid, status="SUCCEEDED")).json()["result"] == "paid"  # case-insensitive


def test_one_finik_transaction_settles_one_payment(client, db, fake):
    s, pid = _paid_setup(client, db)
    pid2 = checkout(client, s).json()["payment_id"]
    assert send_hook(client, hook_body(pid, tx="tx-1")).json()["result"] == "paid"
    assert send_hook(client, hook_body(pid2, tx="tx-1")).json()["result"] == "duplicate"
    assert payment_row(db, pid2).status == "pending" and len(passes_of(db, s)) == 1


# ------------------------------------------------------------------ status and admin

def test_payment_status_is_owner_only(client, db, fake):
    s, pid = _paid_setup(client, db)
    other = make_user(db)
    assert client.get(f"{V}/me/pro/payments/{pid}", headers=auth(s)).json()["status"] == "pending"
    assert client.get(f"{V}/me/pro/payments/{pid}", headers=auth(other)).status_code == 404
    assert client.get(f"{V}/me/pro/payments/{uuid.uuid4()}", headers=auth(s)).status_code == 404
    assert client.get(f"{V}/me/pro/payments/not-a-uuid", headers=auth(s)).status_code == 422
    assert client.get(f"{V}/me/pro/payments/{pid}").status_code == 401


def test_the_switch_is_platform_admin_only_and_audited(client, db, finik_env):
    admin, s = setup_shop(client, db, allow=False)
    assert client.get(f"{V}/admin/features/payments", headers=auth(s)).status_code == 403
    assert client.put(f"{V}/admin/features/payments", json={"mode": "on"}, headers=auth(s)).status_code == 403
    r = client.put(f"{V}/admin/features/payments", json={"mode": "on"}, headers=auth(admin))
    assert r.status_code == 200 and r.json()["mode"] == "on"
    db.expire_all()
    assert db.execute(select(AdminAuditLog).where(AdminAuditLog.action == "features.payments_update")).first()


def test_a_test_student_never_pays(client, db, fake):
    _admin, s = setup_shop(client, db)
    user = db.get(type(s), s.id)
    user.is_test_student = True
    db.commit()
    from app.lms.payments import service

    assert service.pay_online(db, user) is False
