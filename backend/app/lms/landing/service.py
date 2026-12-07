"""D5 counters (docs/phases/LANDING_DESIGN.md §6): `bump` adds one to the day's row (an upsert, so concurrent visits
never lose a count), `visit` is the beacon (rate-limited per client address; the address is only hashed into the
limiter's bucket key, never stored here), `count_signup` is called after an account is created and never fails the
registration, and `last_days` is the admin overview's 30-day read."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.lms.core import clock, ratelimit
from app.lms.core.errors import RateLimited
from app.lms.core.ratelimit import Limit
from app.lms.landing.models import KINDS, LANGS, LandingCount

logger = logging.getLogger(__name__)

# A school or a mobile carrier (CGNAT) shares one address, so the rule is generous; it only stops a script inflating
# the count. Over the limit the beacon answers 429 and nothing is counted.
VISIT_IP_1H = Limit("landing_visit_ip_1h", 120, 3600, is_ip_rule=True)
DAYS = 30


def _utc_date(now: datetime) -> date:
    return (now.astimezone(timezone.utc) if now.tzinfo else now).date()


def _lang(lang: Optional[str]) -> str:
    return lang if lang in LANGS else "ky"


def bump(db: Session, kind: str, lang: Optional[str]) -> None:
    """One more for today's (kind, lang) row; the caller commits."""
    if kind not in KINDS:
        raise ValueError(kind)
    t = LandingCount.__table__
    dialect = db.get_bind().dialect.name
    ins = (pg_insert if dialect == "postgresql" else sqlite_insert)(t).values(
        day=_utc_date(clock.now()), kind=kind, lang=_lang(lang), count=1)
    db.execute(ins.on_conflict_do_update(index_elements=[t.c.day, t.c.kind, t.c.lang], set_={"count": t.c.count + 1}))


def visit(db: Session, lang: str, ip_hash: Optional[str]) -> None:
    if ip_hash:
        allowed, retry = ratelimit.hit(f"landing_visit:ip:{ip_hash}", VISIT_IP_1H)
        if not allowed:
            raise RateLimited("Too many requests", details={"retry_after_seconds": retry})
    bump(db, "landing_view", lang)
    db.commit()


def count_signup(db: Session, lang: Optional[str]) -> None:
    """After the account's own commit; a failure is logged and never reaches the person signing up."""
    try:
        bump(db, "signup", lang)
        db.commit()
    except Exception as e:  # noqa: BLE001 - the counter must never break a registration
        db.rollback()
        logger.warning("landing: sign-up count failed (%s)", type(e).__name__)


def pro_from_kgs(db: Session) -> Optional[int]:
    """The lowest Pro price the owner has set (KGS); None while no price is set (the landing then says the prices come
    with the season)."""
    from app.lms.access import settings as pro_settings

    prices = [p for p in pro_settings.get_pro(db).prices.values() if isinstance(p, int) and p > 0]
    return min(prices) if prices else None


def last_days(db: Session, now: Optional[datetime] = None) -> dict:
    """30 UTC days ending today, oldest first, zero-filled, plus the totals per language. One grouped statement."""
    today = _utc_date(now or clock.now())
    first = today - timedelta(days=DAYS - 1)
    rows = db.execute(select(LandingCount.day, LandingCount.kind, LandingCount.lang, func.sum(LandingCount.count))
                      .where(LandingCount.day >= first, LandingCount.day <= today)
                      .group_by(LandingCount.day, LandingCount.kind, LandingCount.lang)).all()
    per_day: dict[date, dict[str, int]] = {}
    by_lang = {lang: {"views": 0, "signups": 0} for lang in LANGS}
    for d, kind, lang, n in rows:
        d = d if isinstance(d, date) else date.fromisoformat(str(d)[:10])
        field = "views" if kind == "landing_view" else "signups"
        slot = per_day.setdefault(d, {"views": 0, "signups": 0})
        slot[field] += int(n or 0)
        if lang in by_lang:
            by_lang[lang][field] += int(n or 0)
    days = [{"day": first + timedelta(days=i), **per_day.get(first + timedelta(days=i), {"views": 0, "signups": 0})}
            for i in range(DAYS)]
    return {"views": sum(x["views"] for x in days), "signups": sum(x["signups"] for x in days),
            "by_lang": by_lang, "days": days}
