"""Announcement emails in batches (admin review 2026-12 #14), from `POST /internal/announcements/email` (the 2-hourly
usage-alerts workflow), never in the admin's request.

Budget: at most `ANNOUNCEMENT_EMAIL_DAILY_LIMIT` a UTC day over every announcement (Brevo free = 300 a day for all mail;
sign-up codes and resets keep the rest), at most `ANNOUNCEMENT_EMAIL_BATCH` a run. Today's count is the stored
`email_day_sent` of the rows whose `email_day` is today, never memory.

No double send: a batch is claimed before anything is mailed. The claim transaction locks the due rows (`FOR UPDATE` on
Postgres, so concurrent runs queue behind each other and read the budget after the other's commit), reads the next
recipients after `email_cursor` (ordered by user id) and moves the cursor with an UPDATE that only matches the cursor it
read. Only the run whose UPDATE matched sends that batch, after the commit. A crash between the commit and the sends loses
those emails (at most once, never twice). The next day the budget is free again and the cursor carries on."""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.lms.core import clock
from app.lms.platform_announcements import service
from app.lms.platform_announcements.models import PlatformAnnouncement as PA
from app.models.user import User
from app.services import email_queue, email_service

KIND = "platform_announcement"
MAX_CONFLICTS = 3  # another run moved the cursor first: read again, a few times at most


def _due(now: datetime):
    return select(PA).where(PA.email_state.in_(service.SENDING_STATES), PA.archived_at.is_(None),
                            PA.starts_at <= now).order_by(PA.created_at, PA.id)


def sent_today(db: Session, today: date) -> int:
    return int(db.execute(select(func.coalesce(func.sum(PA.email_day_sent), 0)).where(PA.email_day == today)).scalar()
               or 0)


def _claim(db: Session, now: datetime, today: date, want: int):
    """One batch of one announcement. Returns None (nothing to do), "retry" (another run moved the cursor first), "next"
    (the announcement had nobody left and is now done) or `(texts, id, [(user_id, email, locale), ...])`, already
    committed as claimed."""
    rows = db.execute(_due(now).with_for_update()).scalars().all()
    if not rows:
        db.rollback()
        return None
    left = settings.ANNOUNCEMENT_EMAIL_DAILY_LIMIT - sent_today(db, today)
    if left <= 0:
        db.rollback()
        return None
    a = rows[0]
    n = min(want, left)
    old_cursor = a.email_cursor
    stmt = select(User.id, User.email, User.locale).where(service.recipients_where())
    if old_cursor is not None:
        stmt = stmt.where(User.id > old_cursor)
    recips = db.execute(stmt.order_by(User.id).limit(n)).all()
    done = len(recips) < n
    if not recips and not done:  # n == 0 cannot happen (want, left > 0); kept for safety
        db.rollback()
        return None
    day_sent = (a.email_day_sent if a.email_day == today else 0) + len(recips)
    values = dict(email_state="done" if done else "sending", updated_at=now)
    if recips:
        values.update(email_cursor=recips[-1].id, email_sent=PA.email_sent + len(recips), email_day=today,
                      email_day_sent=day_sent)
    if done:
        values["email_total"] = PA.email_sent + len(recips)
    cursor_is = PA.email_cursor.is_(None) if old_cursor is None else PA.email_cursor == old_cursor
    res = db.execute(update(PA).where(PA.id == a.id, PA.email_state.in_(service.SENDING_STATES), cursor_is)
                     .values(**values).execution_options(synchronize_session=False))
    if res.rowcount != 1:
        db.rollback()
        return "retry"
    texts, aid = service.texts_of(a), a.id
    db.commit()
    if not recips:
        return "next"  # this one is done; the next due announcement may still have recipients
    return texts, aid, [(r.id, r.email, r.locale) for r in recips]


def run(db: Session, now: Optional[datetime] = None) -> dict:
    now = now or clock.now()
    today = now.date()
    batch = max(0, settings.ANNOUNCEMENT_EMAIL_BATCH)
    out = {"ran_at": now, "sent": 0, "failed": 0, "announcements": 0, "budget_left": 0, "errors": []}
    run_left, conflicts, seen = batch, 0, set()
    while run_left > 0:
        claim = _claim(db, now, today, run_left)
        if claim is None:
            break
        if claim == "next":
            continue
        if claim == "retry":
            conflicts += 1
            if conflicts > MAX_CONFLICTS:
                break
            continue
        texts, aid, recips = claim
        seen.add(aid)
        failed = 0
        for _uid, email, locale in recips:
            lang = locale if locale in service.LANGS else "ru"
            ok = email_queue.deliver(KIND, email_service.send_announcement_email, email, lang,
                                     service.pick_text(texts, lang))
            if not ok:
                failed += 1
        if failed:
            db.execute(update(PA).where(PA.id == aid).values(email_failed=PA.email_failed + failed)
                       .execution_options(synchronize_session=False))
            db.commit()
        out["sent"] += len(recips) - failed
        out["failed"] += failed
        run_left -= len(recips)
    out["announcements"] = len(seen)
    out["budget_left"] = max(0, settings.ANNOUNCEMENT_EMAIL_DAILY_LIMIT - sent_today(db, today))
    db.rollback()
    return out
