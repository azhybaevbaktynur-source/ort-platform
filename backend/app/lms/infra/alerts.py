"""Usage alerts by email (USAGE_MONITORING_DESIGN 5).

`evaluate(out)` picks from the panel (`service.read`) every measured metric at `warning` or `critical` and every flag at
those levels. `check(db, out)` turns the new ones into mail: the dedup lock is the primary key of `infra_alerts`
(`metric_key, level, sent_on`), taken with one `INSERT ... ON CONFLICT DO NOTHING` per candidate; rowcount 1 = this
caller sends. So a metric stuck at 72 % mails once per UTC day, warning -> critical the same day mails again, and the
cron, a retried workflow and the admin's refresh never send the same alert twice. Recipients: platform admins that are
verified and not disabled, ONE email per admin per run in the admin's language. A delivery that fails is listed in
`errors` and its dedup row stays (no double mail on a retry; the documented trade-off). `dry_run` inserts and sends
nothing. The result (counts and keys only) is stored in `platform_settings` under `infra.alerts_last_check`.

No personal data in the result, the stored row or the logs: metric keys, levels and numbers only."""
from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.lms.access.models import PlatformSetting
from app.lms.core import clock
from app.lms.infra.models import InfraAlert
from app.models.user import User
from app.services import email_queue, email_service

logger = logging.getLogger(__name__)

LAST_CHECK_KEY = "infra.alerts_last_check"
HOT_LEVELS = ("warning", "critical")
# Flags that describe the plan rather than a change: they would mail every day forever (Render Free always sleeps).
QUIET_FLAGS = frozenset({"render.sleeps"})


@dataclass(frozen=True)
class Candidate:
    metric_key: str  # "{provider}.{metric}" or "{provider}.{flag}"
    level: str
    percent: Optional[float]
    value: Optional[float]
    reset_at: Optional[datetime]
    provider: str
    limit: Optional[float] = None
    unit: Optional[str] = None
    period: Optional[str] = None
    at: Optional[datetime] = None  # a flag's date (the last backup)
    kind: str = "metric"  # metric | flag


def _get(obj, name, default=None):
    """Cards are dicts from `service.read`; models from a response also work."""
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _rank(c: Candidate) -> tuple:
    return (HOT_LEVELS.index(c.level), c.percent if c.percent is not None else -1.0)


def evaluate(out) -> list[Candidate]:
    """The hot measured metrics and flags of the panel, one per key. R2 reports `storage`, `class_a`, `class_b` twice
    (Cloudflare and our counter): the larger one counts, under the key without the source."""
    best: dict[str, Candidate] = {}
    for card in _get(out, "cards") or []:
        provider = _get(card, "provider")
        for m in _get(card, "metrics") or []:
            level = _get(m, "level")
            if level not in HOT_LEVELS or not _get(m, "measured", True):
                continue
            key = f"{provider}.{_get(m, 'key')}"
            c = Candidate(metric_key=key, level=level, percent=_get(m, "percent"), value=_get(m, "value"),
                          reset_at=_get(m, "reset_at"), provider=provider, limit=_get(m, "limit"),
                          unit=_get(m, "unit"), period=_get(m, "period"))
            if key not in best or _rank(c) > _rank(best[key]):
                best[key] = c
        for f in _get(card, "flags") or []:
            level = _get(f, "level")
            key = f"{provider}.{_get(f, 'key')}"
            if level not in HOT_LEVELS or key in QUIET_FLAGS:
                continue
            c = Candidate(metric_key=key, level=level, percent=None, value=None, reset_at=None, provider=provider,
                          at=_get(f, "at"), kind="flag")
            if key not in best or _rank(c) > _rank(best[key]):
                best[key] = c
    return sorted(best.values(), key=lambda c: (-HOT_LEVELS.index(c.level), c.metric_key))


def recipients(db: Session) -> list[tuple[str, str]]:
    """(email, language) of every verified, enabled platform admin; language as the auth emails pick it."""
    rows = db.execute(select(User.email, User.locale).where(
        User.is_platform_admin.is_(True), User.disabled_at.is_(None), User.email_verified.is_(True),
    ).order_by(User.id)).all()
    return [(email, email_service._auth_lang(locale)) for email, locale in rows]


def _insert(db: Session):
    return pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert


def _claim(db: Session, c: Candidate, now: datetime, n_recipients: int) -> bool:
    t = InfraAlert.__table__
    stmt = _insert(db)(t).values(
        metric_key=c.metric_key, level=c.level, sent_on=now.date(), sent_at=now,
        percent=float(c.percent) if c.percent is not None else None,
        value=float(c.value) if c.value is not None else None, recipients=n_recipients,
    ).on_conflict_do_nothing(index_elements=["metric_key", "level", "sent_on"])
    return db.execute(stmt).rowcount == 1


def _already_sent(db: Session, c: Candidate, now: datetime) -> bool:
    return db.execute(select(InfraAlert.metric_key).where(
        InfraAlert.metric_key == c.metric_key, InfraAlert.level == c.level, InfraAlert.sent_on == now.date(),
    )).first() is not None


def _line(c: Candidate) -> dict:
    """Plain values for the email (the sender runs without a session)."""
    d = asdict(c)
    for k in ("reset_at", "at"):
        d[k] = d[k].isoformat() if isinstance(d[k], datetime) else d[k]
    return d


def _store(db: Session, value: dict, now: datetime) -> None:
    t = PlatformSetting.__table__
    stmt = _insert(db)(t).values(key=LAST_CHECK_KEY, value=value, updated_at=now, updated_by_id=None)
    db.execute(stmt.on_conflict_do_update(index_elements=[t.c.key],
                                          set_={"value": value, "updated_at": now, "updated_by_id": None}))


def last_check(db: Session) -> Optional[dict]:
    value = db.execute(select(PlatformSetting.value).where(PlatformSetting.key == LAST_CHECK_KEY)).scalar()
    return value if isinstance(value, dict) and "checked_at" in value else None


def check(db: Session, out, *, dry_run: bool = False, now: Optional[datetime] = None) -> dict:
    """Evaluate the panel `out`, take the dedup rows and mail the admins. Commits its own writes."""
    now = now or clock.now()
    errors: list[str] = []
    candidates = evaluate(out)
    to = recipients(db)
    new: list[Candidate] = []
    deduplicated = 0
    if candidates and to:
        for c in candidates:
            fresh = not _already_sent(db, c, now) if dry_run else _claim(db, c, now, len(to))
            if fresh:
                new.append(c)
            else:
                deduplicated += 1
        if not dry_run:
            db.commit()  # the lock is visible to a concurrent run before any mail leaves
    if new and not dry_run:
        lines = [_line(c) for c in new]
        failed = 0
        for email, lang in to:
            if not email_queue.deliver("infra_alert", email_service.send_usage_alert_email, email, lang, lines):
                failed += 1
        if failed:
            errors.append(f"deliver_failed:{failed}")
    sent = [{"metric_key": c.metric_key, "level": c.level} for c in new]
    result = {"checked_at": now, "dry_run": dry_run, "candidates": len(candidates), "sent": sent,
              "deduplicated": deduplicated, "recipients": len(to), "errors": errors}
    if not dry_run:
        try:
            _store(db, {"checked_at": now.isoformat(), "candidates": len(candidates), "sent": sent,
                        "errors": errors}, now)
            db.commit()
        except Exception as e:
            db.rollback()
            logger.warning("infra alerts: storing the last check failed", extra={"error": type(e).__name__})
    logger.info("infra alerts", extra={"dry_run": dry_run, "candidates": len(candidates), "sent": len(sent),
                                       "deduplicated": deduplicated, "recipients": len(to), "errors": errors})
    return result


def check_safely(db: Session, out) -> Optional[dict]:
    """The admin's manual refresh: same dedup, never fails the request."""
    try:
        return check(db, out)
    except Exception as e:
        db.rollback()
        logger.warning("infra alerts: the check after a refresh failed", extra={"error": type(e).__name__})
        return None
