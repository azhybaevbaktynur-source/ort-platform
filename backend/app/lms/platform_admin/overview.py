"""FB8-5 S4: the admin overview's numbers (`GET /platform/overview`, decision D-FB8-5-4).

`/platform/summary` stays light because the admin shell calls it on every page; this answer is only for the overview
page. It is cached for 60 s per process (by `clock.now()`, so tests can move time), so repeated reloads do not re-scan
the attempts table. Four statements on a miss: one with the user and attempt counts as scalar subqueries, the Pro
summary, the storage row and the code reveals of the last hour; plus the database line (DB_STORAGE_REVIEW 7.4): the
stored measurement of the Services panel (`platform_settings`), re-measured here when older than 60 minutes (SQL only,
no provider call). The database line fails alone: any error gives `database: None` and the rest of the answer stays.

Admin review #8 («Требует внимания»): `usage` (one row per Services card with a measured metric at warning or critical,
its worst metric; read from the stored `infra_snapshots` only, no provider call; the R2 card from its stored Cloudflare
figures only, so the counter's class B estimate is not re-run here; Neon and R2 storage are left out because the
database and storage rows already show them), `backup` (the Services backup card's flags: stale > BACKUP_STALE_DAYS,
none yet, last run failed) and `deletion_requests` (pending deletion requests past or within 3 days of their deadline).
These three fail alone like the database line.

Admin review #12: `trend`, 30 UTC days ending today, zero-filled: sign-ups, active students (distinct people with an
attempt started or submitted that day) and submitted tests, with the same exclusions as the 7-day numbers above. One
grouped statement per series.

3c D5: `landing`, the first-party counters of `landing_counts` (landing visits from the beacon, sign-ups counted at
account creation) for the same 30 days, with totals per language; fails alone."""
from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta, timezone
from threading import Lock
from typing import Optional

from sqlalchemy import Date, case, cast, func, literal_column, select, union
from sqlalchemy.orm import Session

from app.lms.access import admin as access_admin
from app.lms.attempts.models import Attempt
from app.lms.core import clock
from app.lms.files import usage
from app.lms.infra import capacity, cards
from app.lms.teachers.models import TeacherRequest
from app.models.user import User

logger = logging.getLogger(__name__)

CACHE_SECONDS = 60
WINDOW = timedelta(days=7)
_FINISHED = ("submitted", "needs_review", "graded")
HOT_LEVELS = ("warning", "critical")
_COVERED = frozenset({("neon", "storage"), ("r2", "storage")})  # the database and storage rows already show these
DELETION_SOON = timedelta(days=3)
TREND_DAYS = 30

_lock = Lock()
_cache: Optional[tuple[datetime, dict]] = None  # (computed_at, answer)


def clear_cache() -> None:
    global _cache
    with _lock:
        _cache = None


def _database(db: Session, now: datetime) -> Optional[dict]:
    """The stored measurement, refreshed when older than an hour; None when there is none and measuring fails."""
    value = None
    try:
        value = capacity.stored_measurement(db)
        when = capacity.measured_at(value) if value else None
        if when is None or now - when >= capacity.MEASUREMENT_MAX_AGE:
            value = capacity.measure_storage(db)
            db.commit()
    except Exception as e:  # the overview's other numbers must not depend on this line
        db.rollback()
        logger.warning("overview: database measurement failed (%s)", type(e).__name__)
    if not value:
        return None
    percent, fits = value.get("percent"), value.get("fits")
    number_ok = percent is None or (isinstance(percent, (int, float)) and not isinstance(percent, bool))
    fits_ok = fits is None or (isinstance(fits, int) and not isinstance(fits, bool))
    if not (number_ok and fits_ok):
        return None
    return {
        "level": capacity.db_level(percent, fits),  # today's thresholds, not the stored level
        "percent": percent, "fits": fits, "used_bytes": value.get("used_bytes"),
        "limit_bytes": value.get("limit_bytes"), "measured_at": capacity.measured_at(value),
    }


def _r2_snapshot(p: dict) -> tuple[Optional[str], list, list, dict]:
    """The R2 card's Cloudflare figures from the stored snapshot (the counter's metrics need the class B estimate)."""
    from app.lms.infra.providers import cloudflare

    if not p:
        return None, [], [], {}
    reset = cards.month_reset()
    return "free", [
        cards.metric("class_a", p.get("class_a"), cloudflare.FREE_CLASS_A, "requests", "cloudflare", reset_at=reset,
                     period="month"),
        cards.metric("class_b", p.get("class_b"), cloudflare.FREE_CLASS_B, "requests", "cloudflare", reset_at=reset,
                     period="month"),
    ], [], {}


def _rank(m: dict) -> tuple:
    return (HOT_LEVELS.index(m["level"]), m["percent"])


def _infra(db: Session) -> tuple[list[dict], Optional[dict]]:
    """(usage rows, backup issue) from the stored snapshots; no provider call."""
    from app.lms.infra import service as infra_service
    from app.lms.infra.models import InfraSnapshot
    from app.lms.infra.providers import email

    rows = {r.provider: r for r in db.scalars(select(InfraSnapshot)
                                              .where(InfraSnapshot.provider.in_(list(infra_service.PROVIDERS))))}
    selected = email.selected()
    usage_rows: list[dict] = []
    backup_issue: Optional[dict] = None
    for provider in infra_service.PROVIDERS:  # card order
        row = rows.get(provider)
        if row is None or row.status in ("not_connected", "unavailable") or not row.payload:
            continue
        payload = row.payload
        if provider == "r2":
            _plan, metrics, flags, details = _r2_snapshot(payload)
        else:
            _plan, metrics, flags, details = cards.build(provider, payload, db, email_provider=selected)
        hot = [m for m in metrics if m["level"] in HOT_LEVELS and m["measured"] and m["percent"] is not None
               and (provider, m["key"]) not in _COVERED]
        if hot:
            worst = max(hot, key=_rank)
            usage_rows.append({"provider": provider, "metric": worst["key"], "level": worst["level"],
                               "percent": worst["percent"]})
        if provider == "backup":
            by_key = {f["key"]: f for f in flags}
            for key, issue in (("backup_stale", "stale"), ("no_backup_yet", "none"), ("backup_failed", "failed")):
                if key in by_key:
                    backup_issue = {"issue": issue, "level": by_key[key]["level"],
                                    "last_backup_at": cards.parse_dt(payload.get("last_backup_at")),
                                    "days_since": details.get("days_since")}
                    break
    return usage_rows, backup_issue


def _deletion_requests(db: Session, now: datetime) -> dict:
    from app.lms.privacy.models import DataRequest

    soon = now + DELETION_SOON
    overdue, due_soon = db.execute(
        select(func.coalesce(func.sum(case((DataRequest.due_at < now, 1), else_=0)), 0),
               func.coalesce(func.sum(case((DataRequest.due_at >= now, 1), else_=0)), 0))
        .where(DataRequest.kind == "delete", DataRequest.status == "pending", DataRequest.due_at <= soon)).one()
    return {"overdue": int(overdue or 0), "due_soon": int(due_soon or 0)}


def _attention(db: Session, now: datetime) -> dict:
    """The three #8 parts; each fails alone (None) without failing the overview."""
    out: dict = {"usage": None, "backup": None, "deletion_requests": None}
    try:
        out["usage"], out["backup"] = _infra(db)
    except Exception as e:
        db.rollback()
        logger.warning("overview: usage cards failed (%s)", type(e).__name__)
    try:
        out["deletion_requests"] = _deletion_requests(db, now)
    except Exception as e:
        db.rollback()
        logger.warning("overview: deletion requests failed (%s)", type(e).__name__)
    return out


def _utc_day(db: Session, col, aware: bool):
    """The UTC date of a timestamp column. PostgreSQL: a `timestamptz` is shifted to UTC first (the session time zone
    must not matter); a naive column (users.created_at) already holds UTC. SQLite stores UTC text."""
    if db.get_bind().dialect.name == "postgresql":
        return cast(func.timezone(literal_column("'UTC'"), col), Date) if aware else cast(col, Date)
    return func.date(col)


def _as_date(v) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v)[:10])


def _trend(db: Session, now: datetime) -> list[dict]:
    today = now.astimezone(timezone.utc).date() if now.tzinfo else now.date()
    first = today - timedelta(days=TREND_DAYS - 1)
    since = datetime.combine(first, time.min, tzinfo=timezone.utc)
    real_user = (User.is_test_student.is_(False), User.deleted_at.is_(None))

    day = _utc_day(db, User.created_at, aware=False)
    signups = db.execute(select(day, func.count()).where(User.created_at >= since.replace(tzinfo=None), *real_user)
                         .group_by(day)).all()

    started = (select(Attempt.user_id.label("uid"), _utc_day(db, Attempt.started_at, True).label("d"))
               .join(User, User.id == Attempt.user_id)
               .where(Attempt.started_at >= since, Attempt.is_preview.is_(False), *real_user))
    finished = (select(Attempt.user_id.label("uid"), _utc_day(db, Attempt.submitted_at, True).label("d"))
                .join(User, User.id == Attempt.user_id)
                .where(Attempt.submitted_at >= since, Attempt.is_preview.is_(False), *real_user))
    activity = union(started, finished).subquery()  # UNION: one (person, day) pair once
    active = db.execute(select(activity.c.d, func.count()).group_by(activity.c.d)).all()

    sday = _utc_day(db, Attempt.submitted_at, aware=True)
    submitted = db.execute(select(sday, func.count()).select_from(Attempt).join(User, User.id == Attempt.user_id)
                           .where(Attempt.submitted_at >= since, Attempt.is_preview.is_(False),
                                  Attempt.is_practice.is_(False), Attempt.status.in_(_FINISHED),
                                  User.is_test_student.is_(False))
                           .group_by(sday)).all()

    series = {"signups": signups, "active_students": active, "submitted": submitted}
    counts = {name: {_as_date(d): int(n) for d, n in rows if d is not None} for name, rows in series.items()}
    out = []
    for i in range(TREND_DAYS):
        d = first + timedelta(days=i)
        out.append({"day": d, **{name: c.get(d, 0) for name, c in counts.items()}})
    return out


def _landing(db: Session, now: datetime) -> Optional[dict]:
    """3c D5: the landing counters of the last 30 days; fails alone like the database line."""
    from app.lms.landing import service as landing_counts

    try:
        return landing_counts.last_days(db, now)
    except Exception as e:
        db.rollback()
        logger.warning("overview: landing counts failed (%s)", type(e).__name__)
        return None


def _compute(db: Session, now: datetime) -> dict:
    since = now - WINDOW
    real_user = (User.is_test_student.is_(False), User.deleted_at.is_(None))
    users_total = select(func.count()).select_from(User).where(*real_user).scalar_subquery()
    active = (select(func.count(func.distinct(Attempt.user_id))).select_from(Attempt)
              .join(User, User.id == Attempt.user_id)
              .where(Attempt.started_at >= since, Attempt.is_preview.is_(False), *real_user).scalar_subquery())
    submitted = (select(func.count()).select_from(Attempt).join(User, User.id == Attempt.user_id)
                 .where(Attempt.submitted_at >= since, Attempt.is_preview.is_(False), Attempt.is_practice.is_(False),
                        Attempt.status.in_(_FINISHED), User.is_test_student.is_(False)).scalar_subquery())
    pending = (select(func.count()).select_from(TeacherRequest)
               .where(TeacherRequest.status == "pending").scalar_subquery())
    from app.lms.courses import listing  # step 3b S1: pending listings; courses unlisted by a teacher revoke (D10)

    catalog_pending, catalog_revoked = listing.overview_columns(since)
    u, a, s, p, cp, cr = db.execute(select(users_total, active, submitted, pending, catalog_pending,
                                           catalog_revoked)).one()
    reveals = access_admin.reveals_last_hour(db, now)
    return {
        "users_total": int(u or 0),
        "active_students_7d": int(a or 0),
        "pro_active": access_admin.pro_summary(db, now=now)["active"],
        "attempts_submitted_7d": int(s or 0),
        "pending_teacher_requests": int(p or 0),
        "catalog_pending": int(cp or 0),
        "catalog_revoked_7d": int(cr or 0),
        "storage_level": usage.level(usage.stored_totals(db)[0]),
        "reveals_last_hour": reveals,
        "reveal_alert": reveals > access_admin.REVEAL_ALERT_PER_HOUR,
        "database": _database(db, now),
        **_attention(db, now),
        "trend": _trend(db, now),
        "landing": _landing(db, now),
    }


def overview(db: Session) -> dict:
    global _cache
    now = clock.now()
    with _lock:
        hit = _cache
    if hit is not None and timedelta(0) <= now - hit[0] < timedelta(seconds=CACHE_SECONDS):
        return {**hit[1], "computed_at": hit[0]}
    out = _compute(db, now)
    with _lock:
        _cache = (now, out)
    return {**out, "computed_at": now}
