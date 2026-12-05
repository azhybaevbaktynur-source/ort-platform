"""FB8-5 S4: `GET /platform/overview` (decision D-FB8-5-4). Counts are global in the shared test database, so every
check compares a fresh answer before and after the rows it adds; the 60 s cache is cleared between the two."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.route_inventory import ROUTE_POLICIES
from app.db.session import SessionLocal
from app.lms.access import admin as access_admin
from app.lms.access.models import PlatformSetting
from app.lms.audit.models import AdminAuditLog
from app.lms.core import clock
from app.lms.infra import capacity
from app.lms.platform_admin import overview as ov
from app.lms.teachers.models import TeacherRequest
from app.main import app
from tests.lms.access_support import give_pass
from tests.lms.factories import auth, make_assessment, make_assessment_version, make_attempt, make_course, make_user

URL = "/api/v1/platform/overview"
KEYS = ("users_total", "active_students_7d", "pro_active", "attempts_submitted_7d", "pending_teacher_requests",
        "reveals_last_hour")


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture(autouse=True)
def _fresh_cache():
    ov.clear_cache()
    yield
    ov.clear_cache()


async def _get(client, admin, *, fresh=True):
    if fresh:
        ov.clear_cache()
    r = await client.get(URL, headers=auth(admin))
    assert r.status_code == 200, r.text
    return r.json()


def _delta(after, before):
    return {k: after[k] - before[k] for k in KEYS}


def _exam(db):
    teacher = make_user(db, teacher_status="approved")
    course = make_course(db, teacher)
    a = make_assessment(db, course, teacher)
    return a, make_assessment_version(db, a, teacher)


def test_route_is_inventoried_as_platform_admin():
    assert ROUTE_POLICIES[("GET", URL)] == "platform_admin"


async def test_non_admins_get_403(client, db):
    assert (await client.get(URL)).status_code == 401
    for u in (make_user(db), make_user(db, teacher_status="approved")):
        assert (await client.get(URL, headers=auth(u))).status_code == 403


async def test_counts_exclude_previews_practice_test_students_and_deleted(client, db):
    admin = make_user(db, platform_admin=True)
    before = await _get(client, admin)
    a, v = _exam(db)  # + 1 teacher
    now = datetime.now(timezone.utc)

    real = make_user(db)
    make_attempt(db, a, v, real, status="graded", submitted_at=now)  # active + submitted
    make_attempt(db, a, v, real, is_preview=True, status="graded", submitted_at=now)  # preview: neither
    practice = make_user(db)
    make_attempt(db, a, v, practice, is_practice=True, status="graded", submitted_at=now)  # active, not submitted
    open_ = make_user(db)
    make_attempt(db, a, v, open_)  # started, not submitted: active only
    tester = make_user(db)
    tester.is_test_student = True
    db.commit()
    make_attempt(db, a, v, tester, status="graded", submitted_at=now)  # test student: not counted anywhere
    gone = make_user(db)
    gone.deleted_at = now
    db.commit()
    make_attempt(db, a, v, gone, status="graded", submitted_at=now)  # deleted: not a user, not active
    old = make_user(db)
    make_attempt(db, a, v, old, status="graded", started_at=now - timedelta(days=8),
                 submitted_at=now - timedelta(days=8))  # outside the window
    void = make_user(db)
    make_attempt(db, a, v, void, status="void", submitted_at=now)  # active (started), void is not "submitted"

    d = _delta(await _get(client, admin), before)
    # teacher, real, practice, open_, old, void (tester and gone excluded)
    assert d["users_total"] == 6
    assert d["active_students_7d"] == 4  # real, practice, open_, void
    # real + deleted user's real attempt (attempts are counted unless preview, practice or a test student's)
    assert d["attempts_submitted_7d"] == 2


async def test_seven_day_window_boundaries(client, db, monkeypatch):
    admin = make_user(db, platform_admin=True)
    a, v = _exam(db)
    t0 = datetime.now(timezone.utc).replace(microsecond=0)
    monkeypatch.setattr(clock, "now", lambda: t0)
    before = await _get(client, admin)
    inside, outside = make_user(db), make_user(db)
    make_attempt(db, a, v, inside, status="graded", started_at=t0 - timedelta(days=7),
                 submitted_at=t0 - timedelta(days=7))  # exactly 7 days: inside (>=)
    make_attempt(db, a, v, outside, status="graded", started_at=t0 - timedelta(days=7, seconds=1),
                 submitted_at=t0 - timedelta(days=7, seconds=1))
    d = _delta(await _get(client, admin), before)
    assert d["active_students_7d"] == 1 and d["attempts_submitted_7d"] == 1


async def test_pro_requests_and_reveals(client, db):
    admin = make_user(db, platform_admin=True)
    before = await _get(client, admin)
    give_pass(db, make_user(db))
    give_pass(db, make_user(db), revoked=True)
    db.add(TeacherRequest(user_id=make_user(db).id, status="pending", message="m"))
    now = clock.now()
    for i in range(access_admin.REVEAL_ALERT_PER_HOUR + 1):
        db.add(AdminAuditLog(actor_id=admin.id, action=access_admin.AUDIT_CODE_REVEAL, target_type="access_code",
                             target_id=str(uuid.uuid4()), created_at=now - timedelta(minutes=1)))
    db.add(AdminAuditLog(actor_id=admin.id, action=access_admin.AUDIT_CODE_REVEAL, target_type="access_code",
                         target_id=str(uuid.uuid4()), created_at=now - timedelta(hours=2)))
    db.commit()
    after = await _get(client, admin)
    d = _delta(after, before)
    assert d["pro_active"] == 1
    assert d["pending_teacher_requests"] == 1
    assert d["reveals_last_hour"] == access_admin.REVEAL_ALERT_PER_HOUR + 1
    assert after["reveal_alert"] is True
    assert after["storage_level"] in ("ok", "warn", "full")


async def test_cache_holds_60s_then_refreshes_by_clock(client, db, monkeypatch):
    admin = make_user(db, platform_admin=True)
    t = [datetime.now(timezone.utc)]
    monkeypatch.setattr(clock, "now", lambda: t[0])
    first = await _get(client, admin)
    make_user(db)
    t[0] += timedelta(seconds=59)
    cached = await _get(client, admin, fresh=False)
    assert cached["users_total"] == first["users_total"] and cached["computed_at"] == first["computed_at"]
    t[0] += timedelta(seconds=2)
    refreshed = await _get(client, admin, fresh=False)
    assert refreshed["users_total"] == first["users_total"] + 1
    assert refreshed["computed_at"] != first["computed_at"]


# ------------------------------------------------------------------ DB_STORAGE_REVIEW 7.4: the database line


def _seed_measurement(db, *, percent, fits, at, used_source="neon"):
    limit = 1_073_741_824
    used = int(limit * percent / 100) if isinstance(percent, (int, float)) else None
    db.merge(PlatformSetting(key=capacity.MEASUREMENT_KEY, updated_at=at, value={
        "measured_at": at.isoformat(), "used_bytes": used, "limit_bytes": limit,
        "used_source": used_source, "percent": percent, "fits": fits, "exam_bytes": 228_600_000,
        "level": "stale-level-ignored"}))
    db.commit()


async def test_database_line_reads_the_stored_measurement(client, db, monkeypatch):
    admin = make_user(db, platform_admin=True)
    t0 = datetime.now(timezone.utc).replace(microsecond=0)
    monkeypatch.setattr(clock, "now", lambda: t0)
    _seed_measurement(db, percent=75.0, fits=1, at=t0 - timedelta(minutes=59))
    called = []
    monkeypatch.setattr(capacity, "measure_storage", lambda _db: called.append(1) or {})
    body = await _get(client, admin)
    assert called == []  # fresh enough: no measuring, no provider call
    d = body["database"]
    assert d["level"] == "warning" and d["percent"] == 75.0 and d["fits"] == 1
    assert d["limit_bytes"] == 1_073_741_824
    assert datetime.fromisoformat(d["measured_at"]) == t0 - timedelta(minutes=59)
    _seed_measurement(db, percent=40.0, fits=0, at=t0 - timedelta(minutes=1))
    assert (await _get(client, admin))["database"]["level"] == "critical"  # no full exam left
    _seed_measurement(db, percent=55.0, fits=3, at=t0 - timedelta(minutes=1))
    assert (await _get(client, admin))["database"]["level"] == "notice"


async def test_database_line_remeasures_when_older_than_an_hour(client, db, monkeypatch):
    admin = make_user(db, platform_admin=True)
    t0 = datetime.now(timezone.utc).replace(microsecond=0)
    monkeypatch.setattr(clock, "now", lambda: t0)
    _seed_measurement(db, percent=75.0, fits=1, at=t0 - timedelta(minutes=60))
    d = (await _get(client, admin))["database"]
    assert datetime.fromisoformat(d["measured_at"]) == t0 and d["level"] == "ok"  # SQLite: a few MB of 1 GiB
    db.expire_all()
    assert capacity.stored_measurement(db)["used_source"] == "database"

    def measured(_db):
        raise AssertionError("measured again")

    # inside the 60 s cache: the same answer, nothing measured again
    monkeypatch.setattr(capacity, "measure_storage", measured)
    assert (await _get(client, admin, fresh=False))["database"] == d


async def test_database_line_fails_alone(client, db, monkeypatch):
    admin = make_user(db, platform_admin=True)

    def boom(_db):
        raise RuntimeError("no measurement")

    monkeypatch.setattr(capacity, "measure_storage", boom)
    body = await _get(client, admin)
    assert body["database"] is None and isinstance(body["users_total"], int)
    assert body["storage_level"] in ("ok", "warn", "full")
    # a stale stored value is still shown when re-measuring fails
    _seed_measurement(db, percent=72.0, fits=1, at=datetime.now(timezone.utc) - timedelta(hours=3))
    body = await _get(client, admin)
    assert body["database"]["level"] == "warning" and body["database"]["percent"] == 72.0
    # a malformed stored value gives no line, never a 500
    _seed_measurement(db, percent="lots", fits=1, at=datetime.now(timezone.utc))
    assert (await _get(client, admin))["database"] is None


# ------------------------------------------------------------------ admin review #8: usage, backup, deletion requests

from sqlalchemy import delete  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.lms.infra.models import InfraSnapshot  # noqa: E402
from app.lms.infra.providers import cloudflare, render, sentry, workers  # noqa: E402
from app.lms.privacy.models import DataRequest  # noqa: E402


@pytest.fixture
def snapshots(db, monkeypatch):
    """Stored snapshots only (the DB is shared: the table is emptied before and after)."""
    monkeypatch.setattr(settings, "BACKUP_STALE_DAYS", 8)
    db.execute(delete(InfraSnapshot))
    db.commit()

    def put(provider, payload, status="ok"):
        db.merge(InfraSnapshot(provider=provider, status=status, payload=payload, fetched_at=clock.now()))
        db.commit()

    yield put
    db.execute(delete(InfraSnapshot))
    db.commit()


async def test_usage_rows_one_per_hot_card_from_stored_snapshots(client, db, snapshots, monkeypatch):
    admin = make_user(db, platform_admin=True)
    from app.lms.infra import service as infra_service

    def no_refresh(*a, **k):
        raise AssertionError("the overview must not refresh providers")

    monkeypatch.setattr(infra_service, "refresh", no_refresh)
    gib = 1_073_741_824
    snapshots("neon", {"plan": "free", "storage_bytes": int(0.95 * gib), "storage_limit_bytes": gib})  # database row
    snapshots("render", {"plan": "starter", "bandwidth_bytes": int(0.75 * render.HOBBY_BANDWIDTH_BYTES)})
    snapshots("r2", {"stored_bytes": int(0.99 * cloudflare.FREE_STORAGE_BYTES),  # the storage row covers R2 storage
                     "class_a": 10, "class_b": int(0.92 * cloudflare.FREE_CLASS_B)})
    snapshots("email", {"provider": "resend", "sent_today": 99, "daily_limit": 100}, status="not_connected")
    snapshots("workers", {"requests": int(0.95 * workers.INCLUDED_REQUESTS),
                          "cpu_ms": int(0.75 * workers.INCLUDED_CPU_MS)})
    snapshots("sentry", {"errors_month": int(0.1 * sentry.INCLUDED_ERRORS)})
    body = await _get(client, admin)
    assert body["usage"] == [
        {"provider": "render", "metric": "bandwidth", "level": "warning", "percent": 75.0},
        {"provider": "r2", "metric": "class_b", "level": "critical", "percent": 92.0},
        {"provider": "workers", "metric": "requests", "level": "critical", "percent": 95.0},  # the card's worst
    ]
    assert body["backup"] is None


async def test_usage_rows_empty_when_all_ok(client, db, snapshots):
    admin = make_user(db, platform_admin=True)
    snapshots("render", {"plan": "free", "bandwidth_bytes": 1})  # Free sleeps: a flag, not a usage row
    body = await _get(client, admin)
    assert body["usage"] == [] and body["backup"] is None


async def test_backup_row_stale_after_8_days_failed_and_none(client, db, snapshots, monkeypatch):
    admin = make_user(db, platform_admin=True)
    t0 = datetime.now(timezone.utc).replace(microsecond=0)
    monkeypatch.setattr(clock, "now", lambda: t0)

    def backup(**p):
        snapshots("backup", {"copies": 3, "storage_bytes": 1000, **p})

    backup(last_backup_at=(t0 - timedelta(days=8)).isoformat(), last_run_conclusion="success")
    assert (await _get(client, admin))["backup"] is None  # exactly 8 days: still fresh
    backup(last_backup_at=(t0 - timedelta(days=8, minutes=1)).isoformat(), last_run_conclusion="success")
    b = (await _get(client, admin))["backup"]
    assert b["issue"] == "stale" and b["level"] == "critical" and b["days_since"] == 8
    assert datetime.fromisoformat(b["last_backup_at"]) == t0 - timedelta(days=8, minutes=1)
    backup(last_backup_at=(t0 - timedelta(days=1)).isoformat(), last_run_conclusion="failure",
           last_run_at=t0.isoformat())
    b = (await _get(client, admin))["backup"]
    assert b["issue"] == "failed" and b["level"] == "warning" and b["days_since"] == 1
    snapshots("backup", {"copies": 0, "storage_bytes": 0})
    assert (await _get(client, admin))["backup"]["issue"] == "none"
    snapshots("backup", {"copies": 0}, status="not_connected")  # an old payload of a removed key: no row
    assert (await _get(client, admin))["backup"] is None


async def test_deletion_requests_due_within_3_days_or_overdue(client, db, monkeypatch):
    admin = make_user(db, platform_admin=True)
    t0 = datetime.now(timezone.utc).replace(microsecond=0)
    monkeypatch.setattr(clock, "now", lambda: t0)
    before = (await _get(client, admin))["deletion_requests"]

    def req(due, kind="delete", status="pending"):
        u = make_user(db)
        db.add(DataRequest(user_id=u.id, requested_by_id=u.id, kind=kind, status=status, requested_at=t0,
                           due_at=due))
        db.commit()

    req(t0 - timedelta(hours=1))  # overdue
    req(t0 + timedelta(days=3))  # due in exactly 3 days: soon
    req(t0 + timedelta(days=1))  # soon
    req(t0 + timedelta(days=3, minutes=1))  # later: no row
    req(t0 - timedelta(days=2), status="completed")  # done
    req(t0 - timedelta(days=2), kind="export")  # not a deletion
    after = (await _get(client, admin))["deletion_requests"]
    assert after["overdue"] - before["overdue"] == 1
    assert after["due_soon"] - before["due_soon"] == 2


# ------------------------------------------------------------------ admin review #12: the 30-day chart


async def test_trend_30_days_series_exclusions_and_zero_days(client, db, monkeypatch):
    admin = make_user(db, platform_admin=True)
    a, v = _exam(db)
    t0 = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)
    monkeypatch.setattr(clock, "now", lambda: t0)
    before = {r["day"]: r for r in (await _get(client, admin))["trend"]}
    d0, d1, d2 = t0, t0 - timedelta(days=1), t0 - timedelta(days=2)

    def person(created, test=False, deleted=False):
        u = make_user(db)
        u.created_at = created
        u.is_test_student = test
        u.deleted_at = created if deleted else None
        db.commit()
        return u

    real = person(d2)  # a sign-up on d2
    person(d2, test=True)  # test student: not a sign-up
    person(d2, deleted=True)  # deleted: not a sign-up
    person(t0 - timedelta(days=31))  # before the window
    # started d1, submitted d0: active on both days, one submitted test on d0
    make_attempt(db, a, v, real, status="graded", started_at=d1, submitted_at=d0)
    # the same person on the same day: active once
    make_attempt(db, a, v, real, attempt_no=2, status="graded", started_at=d0, submitted_at=d0)
    # a preview: nothing
    make_attempt(db, a, v, real, attempt_no=3, is_preview=True, status="graded", started_at=d2, submitted_at=d2)
    prac = person(d1)
    make_attempt(db, a, v, prac, is_practice=True, status="graded", started_at=d1, submitted_at=d1)  # active only
    tester = person(d1, test=True)
    make_attempt(db, a, v, tester, status="graded", started_at=d1, submitted_at=d1)  # test student: nothing

    trend = (await _get(client, admin))["trend"]
    assert len(trend) == 30
    days = [r["day"] for r in trend]
    assert days[0] == (t0.date() - timedelta(days=29)).isoformat() and days[-1] == t0.date().isoformat()
    assert days == sorted(days)
    keys = ("signups", "active_students", "submitted")
    delta = {r["day"]: {k: r[k] - before[r["day"]][k] for k in keys} for r in trend}
    assert delta[d2.date().isoformat()] == {"signups": 1, "active_students": 0, "submitted": 0}
    assert delta[d1.date().isoformat()] == {"signups": 1, "active_students": 2, "submitted": 0}  # prac; real + prac
    assert delta[d0.date().isoformat()] == {"signups": 0, "active_students": 1, "submitted": 2}
    quiet = (t0.date() - timedelta(days=20)).isoformat()
    assert delta[quiet] == {"signups": 0, "active_students": 0, "submitted": 0}
    assert all(isinstance(r[k], int) for r in trend for k in keys)
