"""Finik payments on real Postgres (docs/designs/finik-payments.md §3): the same signed webhook delivered many times at
once grants exactly one pass (user row lock, then payment row lock). Set LMS_PG_TEST_DATABASE_URL (an empty database)."""
import json
import os
import threading
import time
import uuid

import pytest

PG_URL = os.getenv("LMS_PG_TEST_DATABASE_URL")
if not PG_URL:
    pytest.skip("LMS_PG_TEST_DATABASE_URL not set", allow_module_level=True)

from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from sqlalchemy import create_engine, func, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

import app.models  # noqa: E402,F401
from app.core.config import settings  # noqa: E402
from app.db import session as db_session  # noqa: E402
from app.db.session import Base  # noqa: E402
from app.lms.access.models import AccessPass  # noqa: E402
from app.lms.payments import finik, service  # noqa: E402
from app.lms.payments.models import Payment  # noqa: E402
from app.models.user import User  # noqa: E402

FINIKS = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OURS = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="module")
def pg_engine():
    eng = create_engine(PG_URL, pool_size=20, max_overflow=0)
    Base.metadata.drop_all(bind=eng)
    Base.metadata.create_all(bind=eng)
    yield eng
    Base.metadata.drop_all(bind=eng)
    eng.dispose()


@pytest.fixture
def pg(pg_engine, monkeypatch):
    monkeypatch.setattr(db_session, "engine", pg_engine)
    pem = OURS.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption()).decode()
    pub = FINIKS.public_key().public_bytes(serialization.Encoding.PEM,
                                           serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    for k, v in (("FINIK_BASE_URL", finik.BASE_URLS[1]), ("FINIK_API_KEY", "k"), ("FINIK_ACCOUNT_ID", "acc"),
                 ("FINIK_PRIVATE_KEY", pem), ("FINIK_WEBHOOK_PUBLIC_KEY", pub),
                 ("FINIK_WEBHOOK_URL", "https://api.bilimspace.org/api/v1/webhooks/finik")):
        monkeypatch.setattr(settings, k, v)
    return pg_engine


def test_parallel_duplicate_webhooks_grant_one_pass(pg):
    uid, pid = f"usr_{uuid.uuid4().hex[:12]}", uuid.uuid4()
    with Session(pg) as s:
        s.add(User(id=uid, email=f"{uid}@test.example", password_hash="x", display_name="P"))
        s.flush()
        s.add(Payment(id=pid, user_id=uid, plan="month_1", amount_kgs=990, status="pending"))
        s.commit()
    body = {"id": "op_DEBIT", "transactionId": str(pid), "status": "succeeded", "amount": 990,
            "fields": {"amount": 990, "paymentId": str(pid)}, "data": {"accountId": "acc"}}
    stamp = str(int(time.time() * 1000))
    data = finik.canonical(method="POST", path="/api/v1/webhooks/finik", host="api.bilimspace.org",
                           headers={"x-api-timestamp": stamp}, query=None, body=body)
    headers = {"x-api-timestamp": stamp, "signature": finik.sign(FINIKS, data)}
    raw = json.dumps(body).encode()
    n = 8
    barrier = threading.Barrier(n)
    results, errors = [], []

    def worker():
        try:
            with Session(pg) as s:
                barrier.wait()
                results.append(service.webhook(s, headers=headers, query={}, raw_body=raw, ip_hash=None)["result"])
        except Exception as e:  # pragma: no cover
            errors.append(e)

    threads = [threading.Thread(target=worker) for _ in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors, errors
    assert sorted(results) == ["duplicate"] * (n - 1) + ["paid"]
    with Session(pg) as s:
        assert s.scalar(select(func.count()).select_from(AccessPass).where(AccessPass.user_id == uid)) == 1
        assert s.get(Payment, pid).status == "paid"
