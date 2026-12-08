"""Platform announcements (admin review 2026-12 #14): admin routes and permissions, the student's banner (language
fallback, active window, nobody who teaches), the email recipients, the daily budget across runs and days, no double
send under repeated or concurrent runs, cancel and archive."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.core.route_inventory import ROUTE_POLICIES
from app.db.session import SessionLocal
from app.lms.audit.models import AdminAuditLog
from app.lms.platform_announcements import router as pa_router
from app.lms.platform_announcements import sender, service
from app.lms.platform_announcements.models import PlatformAnnouncement
from app.main import app
from app.services import email_queue, email_service
from tests.lms.factories import auth, make_course, make_user
from tests.lms.org_support import add_member, make_org
from tests.lms.s3_support import db, teacher  # noqa: F401

BASE = "/api/v1/platform/announcements"
ME = "/api/v1/me/platform-announcements"
RUN = "/api/v1/internal/announcements/email"
TOKEN = "announcements-test-token"
# Always ahead of the real clock (the API stamps jobs with the real now; a fixed date broke once it passed)
T0 = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=6, minute=0, second=0, microsecond=0)


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def mails(monkeypatch):
    sent = []

    def fake(to_email, lang, text):
        sent.append((to_email, lang, text))
        return True

    monkeypatch.setattr(email_service, "send_announcement_email", fake)
    monkeypatch.setattr(email_queue, "RETRY_DELAY_SECONDS", 0)
    return sent


def admin(db):
    return make_user(db, platform_admin=True)


def student(db, locale=None, **kw):
    u = make_user(db, **kw)
    u.locale = locale
    db.commit()
    return u


def make(db, *, starts=None, ends=None, archived=False, email_state="none", ky=None, en=None, level="info",
         ru="Новый тест ОРТ"):
    a = PlatformAnnouncement(text_ru=ru, text_ky=ky, text_en=en, level=level, starts_at=starts or datetime.now(timezone.utc) - timedelta(hours=1),
                             ends_at=ends, archived_at=T0 if archived else None, email_state=email_state,
                             send_email=email_state != "none")
    db.add(a)
    db.commit()
    service.cache_clear()
    return a


def fresh(db, a):
    db.expire_all()
    return db.get(PlatformAnnouncement, a.id)


# ------------------------------------------------------------------------------------------------ routes, permissions

def test_routes_are_inventoried():
    for key, policy in pa_router.PLATFORM_ANNOUNCEMENT_POLICIES.items():
        assert ROUTE_POLICIES[key] == policy
    assert ROUTE_POLICIES[("POST", RUN)] == "internal_token"


def test_non_admins_get_403(client, db):
    a = make(db)
    org = make_org(db)
    org_admin = make_user(db)
    add_member(db, org, org_admin, role="org_admin")
    for who in (student(db), teacher(db), org_admin):
        h = auth(who)
        assert client.get(BASE, headers=h).status_code == 403
        assert client.get(f"{BASE}/email-estimate", headers=h).status_code == 403
        assert client.post(BASE, headers=h, json={"text_ru": "x"}).status_code == 403
        assert client.patch(f"{BASE}/{a.id}", headers=h, json={"text_ru": "y"}).status_code == 403
        for tail in ("archive", "email", "email/cancel"):
            assert client.post(f"{BASE}/{a.id}/{tail}", headers=h).status_code == 403
    assert client.get(BASE).status_code == 401
    assert fresh(db, a).text_ru == "Новый тест ОРТ" and fresh(db, a).archived_at is None


def test_create_list_edit_archive_are_audited(client, db):
    boss = admin(db)
    h = auth(boss)
    r = client.post(BASE, headers=h, json={"text_ru": "  Работы на сайте  ", "text_ky": "", "level": "warning"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["text_ru"] == "Работы на сайте" and body["text_ky"] is None and body["status"] == "active"
    assert body["email_state"] == "none" and body["send_email"] is False
    aid = body["id"]
    page = client.get(BASE, headers=h, params={"limit": 1}).json()
    assert [i["id"] for i in page["items"]] == [aid]
    r = client.patch(f"{BASE}/{aid}", headers=h, json={"text_en": "Maintenance", "level": "info"})
    assert r.status_code == 200 and r.json()["text_en"] == "Maintenance" and r.json()["level"] == "info"
    assert client.patch(f"{BASE}/{aid}", headers=h, json={"text_ru": " "}).status_code == 422
    r = client.post(f"{BASE}/{aid}/archive", headers=h)
    assert r.status_code == 200 and r.json()["status"] == "archived"
    assert client.post(f"{BASE}/{aid}/archive", headers=h).status_code == 200  # idempotent, not audited twice
    assert client.patch(f"{BASE}/{aid}", headers=h, json={"level": "warning"}).status_code == 409
    actions = db.execute(select(AdminAuditLog.action).where(AdminAuditLog.target_id == aid)
                         .order_by(AdminAuditLog.created_at)).scalars().all()
    assert sorted(actions) == sorted(["platform_announcement.create", "platform_announcement.update",
                                      "platform_announcement.archive"])


def test_validation(client, db):
    h = auth(admin(db))
    assert client.post(BASE, headers=h, json={"text_ru": "   "}).status_code == 422
    assert client.post(BASE, headers=h, json={"text_ky": "Салам"}).status_code == 422
    assert client.post(BASE, headers=h, json={"text_ru": "x", "level": "critical"}).status_code == 422
    assert client.post(BASE, headers=h, json={"text_ru": "x" * 1001}).status_code == 422
    bad = {"text_ru": "x", "starts_at": "2026-12-10T10:00:00Z", "ends_at": "2026-12-09T10:00:00Z"}
    r = client.post(BASE, headers=h, json=bad)
    assert r.status_code == 422 and r.json()["error"]["code"] == "announcement_window_invalid"


# ------------------------------------------------------------------------------------------------ the student's banner

def test_banner_language_fallback(client, db):
    make(db, ru="Текст", ky="Текст ky")
    s = student(db, locale="ky")
    h = auth(s)
    assert [b["text"] for b in client.get(ME, headers=h, params={"lang": "ky"}).json()] == ["Текст ky"]
    assert [b["text"] for b in client.get(ME, headers=h, params={"lang": "en"}).json()] == ["Текст"]  # en -> ru
    assert [b["text"] for b in client.get(ME, headers=h).json()] == ["Текст ky"]  # the account's language
    s2 = student(db, locale="en")
    assert [b["text"] for b in client.get(ME, headers=auth(s2)).json()] == ["Текст"]


def test_banner_active_window(client, db):
    now = datetime.now(timezone.utc)
    active = make(db, ru="active", starts=now - timedelta(hours=1), ends=now + timedelta(hours=1), level="warning")
    make(db, ru="scheduled", starts=now + timedelta(hours=1))
    make(db, ru="ended", starts=now - timedelta(days=2), ends=now - timedelta(days=1))
    make(db, ru="archived", starts=now - timedelta(days=1), archived=True)
    rows = client.get(ME, headers=auth(student(db))).json()
    assert [(b["id"], b["text"], b["level"]) for b in rows] == [(str(active.id), "active", "warning")]


def test_people_who_teach_and_admins_see_no_banner(client, db):
    make(db)
    org = make_org(db)
    org_teacher = make_user(db)
    add_member(db, org, org_teacher, role="teacher")
    for who in (teacher(db), org_teacher, admin(db)):
        assert client.get(ME, headers=auth(who)).json() == []
    assert len(client.get(ME, headers=auth(student(db))).json()) == 1


def test_banner_cache_is_cleared_by_a_write(client, db):
    h_admin, h_student = auth(admin(db)), auth(student(db))
    assert client.get(ME, headers=h_student).json() == []
    aid = client.post(BASE, headers=h_admin, json={"text_ru": "Новое"}).json()["id"]
    assert [b["id"] for b in client.get(ME, headers=h_student).json()] == [aid]
    client.post(f"{BASE}/{aid}/archive", headers=h_admin)
    assert client.get(ME, headers=h_student).json() == []


# ------------------------------------------------------------------------------------------------ email recipients

def _recipient_emails(db):
    from app.models.user import User

    return set(db.execute(select(User.email).where(service.recipients_where())).scalars())


def test_recipients_are_active_verified_students_only(db):
    keep = student(db)
    org = make_org(db)
    org_teacher = make_user(db)
    add_member(db, org, org_teacher, role="teacher")
    staff = make_user(db)
    from tests.lms.factories import enroll

    course = make_course(db, teacher(db))
    enroll(db, course, staff, role="assistant")
    enroll(db, course, keep, role="student")
    unverified = student(db)
    unverified.email_verified = False
    deleted = student(db)
    deleted.deleted_at = T0
    test_student = student(db)
    test_student.is_test_student = True
    reserved = student(db, email="x@student-view.invalid")
    db.commit()
    excluded = {org_teacher, staff, unverified, deleted, test_student, reserved,
                make_user(db, disabled=True), admin(db), teacher(db)}
    got = _recipient_emails(db)
    assert keep.email in got
    assert not ({u.email for u in excluded} & got)


# ------------------------------------------------------------------------------------------------ sending

@pytest.fixture
def budget(monkeypatch):
    monkeypatch.setattr(settings, "ANNOUNCEMENT_EMAIL_DAILY_LIMIT", 5)
    monkeypatch.setattr(settings, "ANNOUNCEMENT_EMAIL_BATCH", 3)


def _students(db, n):
    return [student(db) for _ in range(n)]


def test_daily_budget_across_runs_and_next_day(db, mails, budget):
    _students(db, 9)
    total = len(_recipient_emails(db))
    assert total >= 9
    a = make(db, email_state="queued")
    assert sender.run(db, T0)["sent"] == 3
    assert sender.run(db, T0 + timedelta(hours=2))["sent"] == 2  # 5 a day
    out = sender.run(db, T0 + timedelta(hours=4))
    assert out["sent"] == 0 and out["budget_left"] == 0
    assert fresh(db, a).email_state == "sending" and fresh(db, a).email_sent == 5 and fresh(db, a).email_day_sent == 5
    day = 1
    while fresh(db, a).email_state != "done":
        assert day < 10
        sent_today = sender.run(db, T0 + timedelta(days=day))["sent"]
        sent_today += sender.run(db, T0 + timedelta(days=day, hours=2))["sent"]
        sent_today += sender.run(db, T0 + timedelta(days=day, hours=4))["sent"]
        assert sent_today <= 5
        day += 1
    addresses = [m[0] for m in mails]
    assert len(addresses) == len(set(addresses)) == total
    done = fresh(db, a)
    assert done.email_sent == done.email_total == total and done.email_failed == 0


def test_budget_is_shared_by_every_announcement(db, mails, budget):
    _students(db, 6)
    a = make(db, email_state="queued")
    b = make(db, email_state="queued", ru="второе")
    assert sender.run(db, T0)["sent"] == 3
    assert sender.run(db, T0 + timedelta(hours=1))["sent"] == 2
    assert sender.run(db, T0 + timedelta(hours=2))["sent"] == 0
    assert fresh(db, a).email_day_sent + fresh(db, b).email_day_sent == 5


def test_repeated_runs_never_double_send(db, mails, monkeypatch):
    monkeypatch.setattr(settings, "ANNOUNCEMENT_EMAIL_DAILY_LIMIT", 1000)
    monkeypatch.setattr(settings, "ANNOUNCEMENT_EMAIL_BATCH", 4)
    _students(db, 7)
    total = len(_recipient_emails(db))
    a = make(db, email_state="queued")
    for _ in range(total + 3):
        sender.run(db, T0)
    addresses = [m[0] for m in mails]
    assert len(addresses) == len(set(addresses)) == total
    assert fresh(db, a).email_state == "done"


def test_a_concurrent_run_takes_the_next_batch(db, monkeypatch):
    """A second run starting while the first is still mailing its batch claims the next recipients, never the same."""
    monkeypatch.setattr(settings, "ANNOUNCEMENT_EMAIL_DAILY_LIMIT", 1000)
    monkeypatch.setattr(settings, "ANNOUNCEMENT_EMAIL_BATCH", 3)
    monkeypatch.setattr(email_queue, "RETRY_DELAY_SECONDS", 0)
    _students(db, 6)
    a = make(db, email_state="queued")
    sent, nested = [], []

    def fake(to_email, lang, text):
        sent.append(to_email)
        if not nested:
            nested.append(1)
            other = SessionLocal()
            try:
                sender.run(other, T0)
            finally:
                other.close()
        return True

    monkeypatch.setattr(email_service, "send_announcement_email", fake)
    sender.run(db, T0)
    assert len(sent) == 6 and len(set(sent)) == 6
    assert fresh(db, a).email_sent == 6


def test_two_runs_at_once_on_postgres(db, monkeypatch):
    """Real threads on Postgres (skipped on SQLite): the claim's row lock serializes the budget read and the cursor."""
    import threading
    import time as _time

    if db.bind.dialect.name != "postgresql":
        pytest.skip("Postgres only (row locks)")
    monkeypatch.setattr(settings, "ANNOUNCEMENT_EMAIL_DAILY_LIMIT", 7)
    monkeypatch.setattr(settings, "ANNOUNCEMENT_EMAIL_BATCH", 3)
    monkeypatch.setattr(email_queue, "RETRY_DELAY_SECONDS", 0)
    _students(db, 12)
    make(db, email_state="queued")
    sent, lock = [], threading.Lock()

    def fake(to_email, lang, text):
        _time.sleep(0.02)
        with lock:
            sent.append(to_email)
        return True

    monkeypatch.setattr(email_service, "send_announcement_email", fake)

    def worker():
        s = SessionLocal()
        try:
            for _ in range(3):
                sender.run(s, T0)
        finally:
            s.close()

    threads = [threading.Thread(target=worker) for _ in range(3)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert len(sent) == len(set(sent)) == 7  # the day's budget, nobody twice


def test_failed_sends_are_counted(db, monkeypatch, budget):
    monkeypatch.setattr(email_queue, "RETRY_DELAY_SECONDS", 0)
    _students(db, 6)
    calls = []

    def fake(to_email, lang, text):
        calls.append(to_email)
        return len(calls) != 1

    monkeypatch.setattr(email_service, "send_announcement_email", fake)
    a = make(db, email_state="queued")
    out = sender.run(db, T0)
    assert out["failed"] == 0 and out["sent"] == 3  # the first address worked on its second try
    monkeypatch.setattr(email_service, "send_announcement_email", lambda *a_, **k: False)
    out = sender.run(db, T0 + timedelta(hours=2))
    assert out["failed"] == 2 and fresh(db, a).email_failed == 2


def test_email_language_and_fallback(db, mails, monkeypatch):
    monkeypatch.setattr(settings, "ANNOUNCEMENT_EMAIL_DAILY_LIMIT", 1000)
    ky = student(db, locale="ky")
    en = student(db, locale="en")
    none = student(db)
    make(db, email_state="queued", ru="ру", ky="кы")
    sender.run(db, T0)
    by = {m[0]: (m[1], m[2]) for m in mails}
    assert by[ky.email] == ("ky", "кы") and by[en.email] == ("en", "ру") and by[none.email] == ("ru", "ру")


def test_scheduled_or_archived_announcements_wait(db, mails):
    _students(db, 2)
    make(db, email_state="queued", starts=T0 + timedelta(hours=3))
    make(db, email_state="queued", archived=True)
    assert sender.run(db, T0)["sent"] == 0 and mails == []
    assert sender.run(db, T0 + timedelta(hours=4))["sent"] > 0


def test_start_and_cancel_email(client, db, mails, budget):
    _students(db, 8)
    h = auth(admin(db))
    est = client.get(f"{BASE}/email-estimate", headers=h).json()
    assert est["daily_limit"] == 5 and est["recipients"] == len(_recipient_emails(db))
    assert est["days"] == -(-est["recipients"] // 5)
    aid = client.post(BASE, headers=h, json={"text_ru": "Без письма"}).json()["id"]
    assert client.post(f"{BASE}/{aid}/email/cancel", headers=h).status_code == 409
    r = client.post(f"{BASE}/{aid}/email", headers=h)
    assert r.status_code == 200 and r.json()["email_state"] == "queued" and r.json()["email_total"] == est["recipients"]
    assert client.post(f"{BASE}/{aid}/email", headers=h).status_code == 409
    assert sender.run(db, T0)["sent"] == 3
    r = client.post(f"{BASE}/{aid}/email/cancel", headers=h)
    assert r.status_code == 200 and r.json()["email_state"] == "cancelled" and r.json()["email_sent"] == 3
    assert sender.run(db, T0 + timedelta(days=1))["sent"] == 0 and len(mails) == 3
    actions = set(db.execute(select(AdminAuditLog.action).where(AdminAuditLog.target_id == aid)).scalars())
    assert {"platform_announcement.email_start", "platform_announcement.email_cancel"} <= actions


def test_create_with_email_and_archive_stops_it(client, db, mails, budget):
    _students(db, 4)
    h = auth(admin(db))
    r = client.post(BASE, headers=h, json={"text_ru": "С письмом", "send_email": True})
    body = r.json()
    assert r.status_code == 201 and body["email_state"] == "queued" and body["send_email"] is True
    assert body["email_total"] == len(_recipient_emails(db))
    client.post(f"{BASE}/{body['id']}/archive", headers=h)
    row = db.get(PlatformAnnouncement, __import__("uuid").UUID(body["id"]))
    db.refresh(row)
    assert row.email_state == "cancelled"
    assert sender.run(db, T0 + timedelta(days=1))["sent"] == 0 and mails == []


def test_internal_route_needs_the_token(client, db, mails, monkeypatch):
    _students(db, 1)
    make(db, email_state="queued")
    for token in ("", TOKEN):
        monkeypatch.setattr(settings, "ATTEMPT_SWEEP_TOKEN", token)
        assert client.post(RUN).status_code == 404
        assert client.post(RUN, headers={"X-Sweep-Token": "wrong", **auth(admin(db))}).status_code == 404
    assert mails == []
    r = client.post(RUN, headers={"X-Sweep-Token": TOKEN})
    assert r.status_code == 200 and r.json()["sent"] >= 1 and r.json()["errors"] == []
    assert set(r.json()) == {"ran_at", "sent", "failed", "announcements", "budget_left", "errors"}


def test_email_template(monkeypatch):
    got = {}

    def fake_send(to, subject, text, html, **kw):
        got.update(to=to, subject=subject, text=text, html=html, **kw)
        return True

    monkeypatch.setattr(email_service, "send_email", fake_send)
    monkeypatch.setattr(settings, "FRONTEND_URL", "https://bilimspace.org")
    assert email_service.send_announcement_email("s@test.example", "ky", "Жаңы ОРТ тести\n<b>чыкты</b>")
    assert got["subject"].endswith("Жаңы ОРТ тести") and got["private"] is True
    assert "https://bilimspace.org/ky/home" in got["text"] and "&lt;b&gt;" in got["html"]
    assert email_service.announcement_headline("x" * 200).endswith("…")
    email_service.send_announcement_email("s@test.example", "de", "text")
    assert "/ru/home" in got["text"]


def test_audit_log_names_the_announcement(client, db):
    boss = admin(db)
    h = auth(boss)
    long_text = "Вышел новый пробный тест ОРТ по математике, попробуйте его на этой неделе, пока он бесплатный"
    aid = client.post(BASE, headers=h, json={"text_ru": long_text}).json()["id"]
    items = client.get("/api/v1/platform/audit-log", headers=h, params={"target_type": "platform_announcement"}).json()["items"]
    ref = next(i["target_ref"] for i in items if i["target_id"] == aid)
    assert ref["name"].endswith("…") and len(ref["name"]) <= 60 and long_text.startswith(ref["name"][:-1])
