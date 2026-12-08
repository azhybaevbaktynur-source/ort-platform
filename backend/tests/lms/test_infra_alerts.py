"""Usage alerts (docs/archive/2026-12-05_USAGE_MONITORING_DESIGN.md 5, 11 "Alerts"): `alerts.evaluate`, the dedup insert, one email
per admin per run in the admin's language, dry run, the token route, the admin's refresh, the 90-day purge."""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from app.core.config import settings
from app.core.route_inventory import ROUTE_POLICIES
from app.lms.infra import alerts, service
from app.lms.infra.models import InfraAlert
from app.lms.maintenance import service as maintenance
from app.lms.maintenance import tasks
from app.main import app
from app.services import email_queue, email_service
from tests.lms.factories import auth
from tests.lms.org_support import add_member, make_org
from tests.lms.s3_support import clean_rate_limits, db, make_user, teacher  # noqa: F401

URL = "/api/v1/internal/infra/alerts"
TOKEN = "infra-alerts-test-token"
T0 = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
GB = 1_000_000_000


def m(key, value, limit, unit="bytes", level="ok", percent=None, **kw):
    if percent is None and value is not None and limit:
        percent = round(100.0 * value / limit, 1)
    return {"key": key, "value": value, "limit": limit, "unit": unit, "percent": percent, "level": level, **kw}


def panel(*cards):
    return {"cards": [{"provider": p, "metrics": ms, "flags": fs} for p, ms, fs in cards]}


HOT = panel(
    ("r2", [m("storage", 7.5 * GB, 10 * GB, level="warning", source="cloudflare",
              reset_at=datetime(2027, 1, 1, tzinfo=timezone.utc), period="month"),
            m("storage", 9.2 * GB, 10 * GB, level="critical", source="counter",
              reset_at=datetime(2027, 1, 1, tzinfo=timezone.utc), period="month"),
            m("class_a", 100, 1_000_000, unit="requests", source="cloudflare")], []),
    ("render", [m("instance_hours", None, 750, unit="hours", measured=False),
                m("bandwidth", 3.6 * GB, 5 * GB, level="warning", period="month")],
     [{"key": "sleeps", "level": "warning"}, {"key": "suspended", "level": "critical"}]),
    ("neon", [m("storage", 600_000_000, 1 << 30, level="notice")], []),
    ("backup", [], [{"key": "backup_stale", "level": "critical", "at": datetime(2026, 11, 25, tzinfo=timezone.utc)},
                    {"key": "runs_unavailable", "level": "ok"}]),
    ("email", [m("sent_today", 220, 300, unit="emails", level="warning", period="day",
                 reset_at=datetime(2026, 12, 6, tzinfo=timezone.utc))], []),
)
HOT_KEYS = {"r2.storage", "render.bandwidth", "render.suspended", "backup.backup_stale", "email.sent_today"}


@pytest.fixture(autouse=True)
def clean(db):
    db.execute(delete(InfraAlert))
    db.commit()
    yield
    db.execute(delete(InfraAlert))
    db.commit()


@pytest.fixture
def mails(monkeypatch):
    """Every send: (to, lang, lines). Only the admins a test made are looked at (the DB is shared)."""
    sent = []

    def fake(to_email, lang, lines):
        sent.append((to_email, lang, lines))
        return True

    monkeypatch.setattr(email_service, "send_usage_alert_email", fake)
    monkeypatch.setattr(email_queue, "RETRY_DELAY_SECONDS", 0)
    return sent


def admin(db, locale=None, **kw):
    u = make_user(db, platform_admin=True, **kw)
    u.locale = locale
    db.commit()
    return u


def to(sent, user):
    return [s for s in sent if s[0] == user.email]


def n_rows(db):
    db.expire_all()
    return db.execute(select(func.count()).select_from(InfraAlert)).scalar_one()


# ------------------------------------------------------------------------------------------------- evaluate


def test_evaluate_picks_measured_hot_metrics_and_flags():
    got = {c.metric_key: c for c in alerts.evaluate(HOT)}
    assert set(got) == HOT_KEYS  # not: ok, notice, measured=False, render.sleeps, ok flags
    r2 = got["r2.storage"]
    assert (r2.level, r2.percent, r2.value) == ("critical", 92.0, 9.2 * GB)  # the larger source wins
    assert got["backup.backup_stale"].kind == "flag" and got["backup.backup_stale"].at.day == 25
    assert alerts.evaluate(panel(("neon", [m("storage", 1, 2, measured=False, level="critical")], []))) == []
    order = [c.level for c in alerts.evaluate(HOT)]
    assert order == sorted(order, key=lambda lv: lv != "critical")  # critical first


def test_evaluate_accepts_response_models():
    from app.lms.infra.schemas import CardOut

    card = CardOut(provider="email", status="warning", metrics=[m("sent_today", 280, 300, unit="emails",
                                                                   level="critical")])
    assert [c.metric_key for c in alerts.evaluate({"cards": [card]})] == ["email.sent_today"]


# --------------------------------------------------------------------------------------------- dedup and mail


def test_dedup_once_per_metric_level_and_day(db, mails):
    a = admin(db, "ru")
    first = alerts.check(db, HOT, now=T0)
    assert {s["metric_key"] for s in first["sent"]} == HOT_KEYS and first["deduplicated"] == 0
    assert len(to(mails, a)) == 1 and n_rows(db) == len(HOT_KEYS)
    row = db.execute(select(InfraAlert).where(InfraAlert.metric_key == "r2.storage")).scalar_one()
    assert (row.level, row.sent_on, row.percent, row.recipients) == ("critical", date(2026, 12, 5), 92.0,
                                                                      first["recipients"])

    again = alerts.check(db, HOT, now=T0 + timedelta(hours=2))
    assert again["sent"] == [] and again["deduplicated"] == len(HOT_KEYS) and len(to(mails, a)) == 1

    worse = panel(("render", [m("bandwidth", 4.6 * GB, 5 * GB, level="critical")], []))
    up = alerts.check(db, worse, now=T0 + timedelta(hours=4))
    assert up["sent"] == [{"metric_key": "render.bandwidth", "level": "critical"}] and len(to(mails, a)) == 2

    nxt = alerts.check(db, HOT, now=T0 + timedelta(days=1))
    assert len(nxt["sent"]) == len(HOT_KEYS) and len(to(mails, a)) == 3


def test_one_email_per_admin_in_their_language_disabled_and_unverified_skipped(db, mails):
    ru, en, ky, none = admin(db, "ru"), admin(db, "en"), admin(db, "ky"), admin(db, None)
    off = admin(db, "ru", disabled=True)
    unverified = admin(db, "en")
    unverified.email_verified = False
    db.commit()
    student = make_user(db)
    out = alerts.check(db, HOT, now=T0)
    for u, lang in ((ru, "ru"), (en, "en"), (ky, "ky"), (none, "ky")):
        got = to(mails, u)
        assert len(got) == 1 and got[0][1] == lang
        assert {line["metric_key"] for line in got[0][2]} == HOT_KEYS  # all new alerts in one email
    for u in (off, unverified, student):
        assert to(mails, u) == []
    assert out["recipients"] == len(mails) >= 4
    blob = json.dumps(out, default=str)
    for u in (ru, en, ky, none):
        assert u.email not in blob and u.id not in blob  # no personal data in the answer


def test_no_admin_no_row(db, mails, monkeypatch):
    monkeypatch.setattr(alerts, "recipients", lambda db_: [])
    out = alerts.check(db, HOT, now=T0)
    assert out["sent"] == [] and out["recipients"] == 0 and n_rows(db) == 0 and mails == []


def test_dry_run_inserts_and_sends_nothing(db, mails):
    a = admin(db, "ru")
    before = alerts.last_check(db)
    out = alerts.check(db, HOT, dry_run=True, now=T0)
    assert out["dry_run"] is True and {s["metric_key"] for s in out["sent"]} == HOT_KEYS
    assert mails == [] and n_rows(db) == 0 and alerts.last_check(db) == before
    alerts.check(db, HOT, now=T0)
    dry = alerts.check(db, HOT, dry_run=True, now=T0)
    assert dry["sent"] == [] and dry["deduplicated"] == len(HOT_KEYS) and len(to(mails, a)) == 1


def test_failed_delivery_is_reported_and_the_row_stays(db, monkeypatch):
    a = admin(db, "en")
    calls = []

    def broken(to_email, lang, lines):
        calls.append(to_email)
        raise RuntimeError("provider down")

    monkeypatch.setattr(email_service, "send_usage_alert_email", broken)
    monkeypatch.setattr(email_queue, "RETRY_DELAY_SECONDS", 0)
    out = alerts.check(db, HOT, now=T0)
    assert out["errors"] and out["errors"][0].startswith("deliver_failed:") and a.email in calls
    assert n_rows(db) == len(HOT_KEYS)
    calls.clear()
    retry = alerts.check(db, HOT, now=T0 + timedelta(minutes=5))
    assert retry["sent"] == [] and calls == []  # documented trade-off: no double mail on a retry
    stored = alerts.last_check(db)
    assert stored["checked_at"] == (T0 + timedelta(minutes=5)).isoformat() and stored["errors"] == []


def test_last_check_is_stored(db, mails):
    admin(db)
    alerts.check(db, HOT, now=T0)
    stored = alerts.last_check(db)
    assert stored["checked_at"] == T0.isoformat() and stored["candidates"] == len(HOT_KEYS)
    assert {s["metric_key"] for s in stored["sent"]} == HOT_KEYS and stored["errors"] == []


def test_check_safely_never_raises(db, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")

    monkeypatch.setattr(alerts, "evaluate", boom)
    assert alerts.check_safely(db, HOT) is None


# ------------------------------------------------------------------------------------------------- email text


def test_email_text_per_language(monkeypatch):
    captured = []
    monkeypatch.setattr(email_service, "send_email",
                        lambda to_email, subject, text, html, **kw: captured.append((subject, text, html, kw)) or True)
    monkeypatch.setattr(settings, "FRONTEND_URL", "https://bilimspace.org")
    lines = [alerts._line(c) for c in alerts.evaluate(HOT)]
    assert email_service.send_usage_alert_email("a@example.com", "ru", lines)
    subject, text, html, kw = captured[-1]
    assert "90 %" in subject and str(len(HOT_KEYS)) in subject and kw["private"] is True
    assert "Критично: Cloudflare R2 (файлы) · хранимые данные: 9,2 ГБ из 10,0 ГБ (92,0 %), сброс 01.01.2027" in text
    assert "писем отправлено сегодня: 220 из 300 (73,3 %), сброс 06.12.2026 00:00 UTC" in text
    assert "последняя копия 25.11.2026" in text and "сервис приостановлен" in text
    assert "https://bilimspace.org/ru/admin/services" in text and "https://bilimspace.org/ru/admin/services" in html
    assert "a@example.com" not in text

    email_service.send_usage_alert_email("a@example.com", "en", [alerts._line(c) for c in alerts.evaluate(
        panel(("neon", [m("storage", 800 << 20, 1 << 30, level="warning")], [])))])
    subject, text, _, _ = captured[-1]
    assert "70 %" in subject and "Warning: Neon (database) · database size: 0.8 GB of 1.0 GB (78.1 %)" in text
    assert "/en/admin/services" in text

    email_service.send_usage_alert_email("a@example.com", "xx", lines)  # unknown language -> ky
    assert "/ky/admin/services" in captured[-1][1]
    for lang in ("en", "ru", "ky"):  # every metric name and level text exists in every language
        assert set(email_service._METRIC_NAMES[lang]) == set(email_service._METRIC_NAMES["en"])
        assert set(email_service._USAGE_ALERT_TEXTS[lang]) == set(email_service._USAGE_ALERT_TEXTS["en"])
        assert set(email_service._SERVICE_NAMES[lang]) == set(email_service._SERVICE_NAMES["en"])


# ------------------------------------------------------------------------------------------------------ route


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def fake_panel(monkeypatch):
    calls = []
    monkeypatch.setattr(service, "refresh", lambda db_, **kw: calls.append("refresh") or {})
    monkeypatch.setattr(service, "read", lambda db_: calls.append("read") or HOT)
    return calls


def test_route_is_inventoried():
    assert ROUTE_POLICIES[("POST", URL)] == "internal_token"


def test_route_is_404_for_every_caller_without_the_token(client, db, monkeypatch, mails, fake_panel):
    org = make_org(db)
    org_admin = make_user(db)
    add_member(db, org, org_admin, role="org_admin")
    callers = [{}, auth(make_user(db)), auth(teacher(db)), auth(org_admin), auth(admin(db))]
    for token in ("", TOKEN):
        monkeypatch.setattr(settings, "ATTEMPT_SWEEP_TOKEN", token)
        for h in callers:
            assert client.post(URL, headers=h).status_code == 404
            assert client.post(URL, headers={**h, "X-Sweep-Token": ""}).status_code == 404
            r = client.post(f"{URL}?dry_run=x", headers={**h, "X-Sweep-Token": "wrong"})
            assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    assert fake_panel == [] and mails == [] and n_rows(db) == 0


def test_route_refreshes_reads_and_sends(client, db, monkeypatch, mails, fake_panel):
    monkeypatch.setattr(settings, "ATTEMPT_SWEEP_TOKEN", TOKEN)
    a = admin(db, "ru")
    h = {"X-Sweep-Token": TOKEN}
    assert client.post(f"{URL}?dry_run=x", headers=h).status_code == 422
    dry = client.post(f"{URL}?dry_run=1", headers=h)
    assert dry.status_code == 200 and dry.json()["dry_run"] is True and mails == [] and n_rows(db) == 0
    r = client.post(URL, headers=h)
    body = r.json()
    assert r.status_code == 200 and fake_panel[:2] == ["refresh", "read"]
    assert body["candidates"] == len(HOT_KEYS) and len(body["sent"]) == len(HOT_KEYS) and body["errors"] == []
    assert set(body) == {"checked_at", "dry_run", "candidates", "sent", "deduplicated", "recipients", "errors"}
    assert len(to(mails, a)) == 1 and a.email not in r.text
    again = client.post(f"{URL}?dry_run=0", headers=h).json()
    assert again["sent"] == [] and again["deduplicated"] == len(HOT_KEYS) and len(to(mails, a)) == 1


def test_route_with_the_real_panel_and_nothing_connected(client, db, monkeypatch, mails):
    monkeypatch.setattr(settings, "ATTEMPT_SWEEP_TOKEN", TOKEN)
    r = client.post(URL, headers={"X-Sweep-Token": TOKEN})
    assert r.status_code == 200 and r.json()["errors"] == []


def test_logs_hold_no_personal_data(db, mails, caplog):
    a = admin(db, "ru")
    with caplog.at_level(logging.INFO):
        alerts.check(db, HOT, now=T0)
    blob = "\n".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    assert "infra alerts" in blob and a.email not in blob and a.id not in blob


# ---------------------------------------------------------------------------------------- the admin's refresh


async def test_admin_refresh_also_runs_alerts_and_never_fails(db, monkeypatch, mails):
    from httpx import ASGITransport, AsyncClient

    a = admin(db, "en")
    monkeypatch.setattr(service, "overview", lambda db_, force=False: (_panel_out(), {}))

    async def refresh():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            return await c.post("/api/v1/platform/infra/refresh", headers=auth(a))

    assert (await refresh()).status_code == 200
    assert len(to(mails, a)) == 1 and n_rows(db) == 1

    def boom(*args, **kw):
        raise RuntimeError("x")

    monkeypatch.setattr(alerts, "evaluate", boom)
    assert (await refresh()).status_code == 200


def _panel_out():
    """A valid `InfraOut` with one hot metric, built from the real (empty) panel."""
    from app.lms.infra.service import read
    from app.db.session import SessionLocal

    s = SessionLocal()
    try:
        out = read(s)
    finally:
        s.close()
    out["cards"] = [{"provider": "email", "status": "warning", "metrics": [
        m("sent_today", 290, 300, unit="emails", level="critical", period="day")], "flags": [], "details": {}}]
    return out


# ------------------------------------------------------------------------------------------- maintenance purge


def test_infra_alert_purge_after_90_days(db):
    now = T0
    for days, key in ((91, "old.a"), (120, "old.b"), (90, "edge"), (3, "new")):
        db.add(InfraAlert(metric_key=key, level="warning", sent_on=(now - timedelta(days=days)).date(),
                          sent_at=now - timedelta(days=days), recipients=1))
    db.commit()
    assert "infra_alert_purge" in maintenance.TASK_KEYS and tasks.INFRA_ALERT_DAYS == 90
    assert tasks.infra_alert_purge(db, now=now, apply=False) == {"examined": 2, "changed": 0}
    assert n_rows(db) == 4
    assert tasks.infra_alert_purge(db, now=now, apply=True) == {"examined": 2, "changed": 2}
    db.commit()
    db.expire_all()
    assert set(db.execute(select(InfraAlert.metric_key)).scalars()) == {"edge", "new"}
    assert tasks.infra_alert_purge(db, now=now, apply=True) == {"examined": 0, "changed": 0}
