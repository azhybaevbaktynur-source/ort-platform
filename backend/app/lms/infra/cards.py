"""Turn a stored snapshot payload into a card: metrics with limits, levels and reset dates, flags, details
(INFRA_PANEL_DESIGN 1, 5; USAGE_MONITORING_DESIGN 1, 2, 4). Read-time only: no provider call, no write. The R2 card also
reads our own counters (`storage_usage`).

Levels: `ok` < 70 %, `warning` >= 70 %, `critical` >= 90 % for every plan metric. Exception: the Neon storage metric uses
the database levels of `capacity.db_level` (50 / 70 / 85 % and the exams-that-fit rule; DB_STORAGE_REVIEW 7).

Each metric carries `reset_at` (when the included amount resets; None when it is not periodic), `period`
("month" | "day" | "none"), `measured` (False: the provider's API does not report it; the card shows the limit only) and
`estimated` (derived, not read)."""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.lms.core import clock
from app.lms.infra import capacity
from app.lms.infra.providers import (
    backup, billing_period, cloudflare, midnight, neon, render, sentry, vercel, workers,
)

WARNING_PERCENT = 70.0
CRITICAL_PERCENT = 90.0
DRIFT_RATIO = 0.2  # Cloudflare vs our counter
DRIFT_MIN_BYTES = 1_000_000  # below 1 MB a 20 % gap is noise (one smoke object)

# Vercel Hobby allowances (https://vercel.com/docs/plans/hobby, 2026-12-05): no usage API on Hobby, so they are shown as
# not measured. Hobby has no billing cycle (a 30-day pause when exceeded): period "none".
VERCEL_HOBBY_ALLOWANCES = (
    ("fast_data_transfer", 100_000_000_000, "bytes"),
    ("cdn_requests", 1_000_000, "requests"),
    ("function_invocations", 1_000_000, "requests"),
    ("active_cpu", 4, "hours"),
)
VERCEL_ROLLBACK_UNTIL = datetime(2026, 12, 18, tzinfo=timezone.utc)  # Vercel stays the rollback until then


def level(percent: Optional[float]) -> str:
    if percent is None:
        return "ok"
    if percent >= CRITICAL_PERCENT:
        return "critical"
    if percent >= WARNING_PERCENT:
        return "warning"
    return "ok"


def metric(key: str, value, limit, unit: str, source: Optional[str] = None, *, reset_at: Optional[datetime] = None,
           period: str = "none", measured: bool = True, estimated: bool = False) -> dict:
    if not measured:
        value = None
    percent = round(100.0 * value / limit, 1) if value is not None and limit else None
    return {"key": key, "value": value, "limit": limit, "unit": unit, "percent": percent, "level": level(percent),
            "source": source, "reset_at": reset_at, "period": period, "measured": measured, "estimated": estimated}


def flag(key: str, lvl: str, at: Optional[datetime] = None) -> dict:
    return {"key": key, "level": lvl, "at": at}


def parse_dt(value) -> Optional[datetime]:
    if not isinstance(value, str) or not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _parse_date(value) -> Optional[date]:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def month_reset(billing_day: int = 1) -> datetime:
    """The next reset of a monthly period renewing on `billing_day` (1 = the calendar month)."""
    return midnight(billing_period(clock.now().date(), billing_day)[1])


def _payload_reset(p: dict, billing_day: int) -> datetime:
    """The reset day stored with the payload (the period its figures belong to), else the current period's."""
    end = _parse_date(p.get("period_end"))
    return midnight(end) if end else month_reset(billing_day)


def day_reset(day: Optional[str] = None) -> datetime:
    d = _parse_date(day) or clock.now().date()
    return midnight(d + timedelta(days=1))


def _neon(p: dict, db_fits: Optional[int] = None) -> tuple[Optional[str], list, list, dict]:
    compute = round(p["compute_seconds"] / 3600, 2) if p.get("compute_seconds") is not None else None
    free = neon.is_free(p.get("plan"))
    reset = parse_dt(p.get("period_end"))
    storage = metric("storage", p.get("storage_bytes"), p.get("storage_limit_bytes"), "bytes")
    if storage["percent"] is not None:
        storage["level"] = capacity.db_level(storage["percent"], db_fits)
    metrics = [
        storage,
        metric("compute", compute, neon.FREE_COMPUTE_CU_HOURS if free else None, "cu_hours",
               reset_at=reset, period="month"),
        metric("branches", p.get("branches"), p.get("branches_limit"), "count"),
        metric("data_transfer", p.get("data_transfer_bytes"), neon.FREE_DATA_TRANSFER_BYTES if free else None, "bytes",
               reset_at=reset, period="month"),
    ]
    details = {k: p.get(k) for k in ("history_seconds", "max_cu", "period_start", "period_end", "active_seconds")}
    return p.get("plan"), metrics, [], details


def _render(p: dict) -> tuple[Optional[str], list, list, dict]:
    free = (p.get("plan") or "").lower() == "free"
    flags = []
    if free:
        flags.append(flag("sleeps", "warning"))
    if p.get("suspended"):
        flags.append(flag("suspended", "critical"))
    if p.get("deploy_status") in render.FAILED_DEPLOYS:
        flags.append(flag("deploy_failed", "warning"))
    running = os.getenv("RENDER_GIT_COMMIT", "")[:7] or None  # what /health shows
    if running and p.get("deploy_commit") and p.get("deploy_status") == "live" and running != p["deploy_commit"]:
        flags.append(flag("commit_mismatch", "warning"))
    month = month_reset()  # calendar month (instance hours: "reset at the start of each month"; the rest assumed)
    metrics = [
        metric("bandwidth", p.get("bandwidth_bytes"), render.HOBBY_BANDWIDTH_BYTES, "bytes", reset_at=month,
               period="month"),
        metric("instance_hours", None, render.FREE_INSTANCE_HOURS if free else None, "hours", reset_at=month,
               period="month", measured=False),
        metric("build_minutes", None, render.BUILD_MINUTES, "minutes", reset_at=month, period="month",
               measured=False),
    ]
    details = {k: p.get(k) for k in ("region", "auto_deploy", "deploy_status", "deploy_commit", "deploy_message",
                                     "deploy_finished_at", "bandwidth_error")}
    details["running_commit"] = running
    return p.get("plan"), metrics, flags, details


def _vercel(p: dict) -> tuple[Optional[str], list, list, dict]:
    flags = [flag("deploy_failed", "warning")] if p.get("deploy_state") in vercel.FAILED_STATES else []
    flags.append(flag("rollback_until", "ok", VERCEL_ROLLBACK_UNTIL))
    metrics = []
    if (p.get("plan") or "").lower() == "hobby":
        metrics = [metric(k, None, limit, unit, measured=False) for k, limit, unit in VERCEL_HOBBY_ALLOWANCES]
    details = {k: p.get(k) for k in ("project_name", "deploy_state", "deploy_commit", "deploy_created_ms")}
    return p.get("plan"), metrics, flags, details


def _counter(db: Session) -> dict:
    from app.lms.files import usage
    from app.lms.platform_admin.storage_service import estimate_class_b, month_start

    stored, objects = usage.stored_totals(db)
    m = usage.month_row(db)
    return {"stored_bytes": stored, "object_count": objects, "class_a": m["class_a"],
            "class_b": m["class_b"] + estimate_class_b(db, month_start())}


def _r2(p: dict, db: Session) -> tuple[Optional[str], list, list, dict]:
    c = _counter(db)
    month = month_reset()  # R2: "included usage is on a monthly basis"; stored bytes are a level, not a count
    metrics = []
    if p:
        metrics += [
            metric("storage", p.get("stored_bytes"), cloudflare.FREE_STORAGE_BYTES, "bytes", "cloudflare"),
            metric("class_a", p.get("class_a"), cloudflare.FREE_CLASS_A, "requests", "cloudflare", reset_at=month,
                   period="month"),
            metric("class_b", p.get("class_b"), cloudflare.FREE_CLASS_B, "requests", "cloudflare", reset_at=month,
                   period="month"),
        ]
    metrics += [
        metric("storage", c["stored_bytes"], cloudflare.FREE_STORAGE_BYTES, "bytes", "counter"),
        metric("class_a", c["class_a"], cloudflare.FREE_CLASS_A, "requests", "counter", reset_at=month,
               period="month"),
        metric("class_b", c["class_b"], cloudflare.FREE_CLASS_B, "requests", "counter", reset_at=month,
               period="month"),
    ]
    flags = []
    cf = p.get("stored_bytes") if p else None
    if cf is not None:
        big = max(cf, c["stored_bytes"])
        if big >= DRIFT_MIN_BYTES and abs(cf - c["stored_bytes"]) > DRIFT_RATIO * big:
            flags.append(flag("counter_drift", "warning"))
    details = {"object_count": p.get("object_count") if p else None, "object_count_counter": c["object_count"],
               "month_start": p.get("month_start") if p else None, "storage_page": "/admin/storage"}
    return ("free" if p else None), metrics, flags, details


def _email(p: dict, selected: str) -> tuple[Optional[str], list, list, dict]:
    if not p or p.get("provider") != selected:
        return None, [], [], {"provider": selected}
    metrics = [metric("sent_today", p.get("sent_today"), p.get("daily_limit"), "emails",
                      reset_at=day_reset(p.get("day")), period="day")]
    if p.get("provider") == "resend":
        metrics.append(metric("sent_month", p.get("sent_month"), p.get("monthly_limit"), "emails",
                              reset_at=month_reset(), period="month"))
    if p.get("credits") is not None:
        metrics.append(metric("credits", p.get("credits"), None, "emails"))
    details = {k: p.get(k) for k in ("provider", "delivered_today", "bounced_today", "blocked_today")}
    return p.get("plan"), metrics, [], details


def _workers(p: dict) -> tuple[Optional[str], list, list, dict]:
    reset = _payload_reset(p, settings.WORKERS_BILLING_DAY)
    metrics = [
        metric("requests", p.get("requests"), workers.INCLUDED_REQUESTS, "requests", reset_at=reset, period="month"),
        metric("cpu_ms", p.get("cpu_ms"), workers.INCLUDED_CPU_MS, "ms", reset_at=reset, period="month",
               estimated=bool(p.get("cpu_estimated"))),
        metric("errors", p.get("errors"), None, "count", reset_at=reset, period="month"),
    ]
    details = {k: p.get(k) for k in ("script", "period_start", "period_end")}
    return "paid", metrics, [], details


def _sentry(p: dict) -> tuple[Optional[str], list, list, dict]:
    reset = _payload_reset(p, settings.SENTRY_BILLING_DAY)
    metrics = [metric("errors_month", p.get("errors_month"), sentry.INCLUDED_ERRORS, "count", reset_at=reset,
                      period="month")]
    details = {k: p.get(k) for k in ("period_start", "period_end")}
    return sentry.PLAN, metrics, [], details


def _backup(p: dict) -> tuple[Optional[str], list, list, dict]:
    now = clock.now()
    last = parse_dt(p.get("last_backup_at"))
    stale_after = timedelta(days=settings.BACKUP_STALE_DAYS)
    fresh = last is not None and now - last <= stale_after
    flags = []
    if not p.get("copies"):
        flags.append(flag("no_backup_yet", "warning"))
    elif not fresh:  # B2 is the truth: a green run that uploaded nothing counts as missing
        flags.append(flag("backup_stale", "critical", last))
    conclusion = p.get("last_run_conclusion")
    if fresh and conclusion and conclusion != "success":
        flags.append(flag("backup_failed", "warning", parse_dt(p.get("last_run_at"))))
    if p.get("runs_unavailable"):
        flags.append(flag("runs_unavailable", "ok"))
    metrics = [
        metric("storage", p.get("storage_bytes"), backup.FREE_STORAGE_BYTES, "bytes"),
        metric("copies", p.get("copies"), None, "count"),
    ]
    details = {k: p.get(k) for k in ("last_backup_at", "last_backup_bytes", "last_backup_key", "last_run_conclusion",
                                     "last_run_at", "last_run_url", "truncated")}
    details["days_since"] = (now - last).days if last else None
    return "free", metrics, flags, details


def build(provider: str, payload: dict, db: Session, *, email_provider: str = "",
          db_fits: Optional[int] = None) -> tuple:
    """(plan, metrics, flags, details) for one provider's stored payload ({} when never fetched). `db_fits`: the
    capacity block's exams-that-fit, which raises the Neon storage level."""
    if provider == "neon":
        return _neon(payload, db_fits) if payload else (None, [], [], {})
    if provider == "render":
        return _render(payload) if payload else (None, [], [], {})
    if provider == "vercel":
        return _vercel(payload) if payload else (None, [], [], {})
    if provider == "r2":
        return _r2(payload, db)
    if provider == "email":
        return _email(payload, email_provider)
    if provider == "workers":
        return _workers(payload) if payload else (None, [], [], {})
    if provider == "backup":
        return _backup(payload) if payload else (None, [], [], {})
    if provider == "sentry":
        return _sentry(payload) if payload else (None, [], [], {})
    raise ValueError(provider)
