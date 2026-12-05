"""Platform announcements: the admin's writes, the student's read and the email recipients.

Recipients (`recipients_where`): active student accounts with a verified address. Excluded: deleted (anonymized) or
disabled accounts, Student view test students and the reserved address domain, platform admins, everyone who teaches
(approved teacher status, an active org membership as teacher or org admin, an active staff enrollment), guardians with an
active link, and minors whose guardian consent is pending. Who teaches never sees the banner either (owner decision
2026-11-12: teacher and student accounts are separate)."""
from __future__ import annotations

import math
import time
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import and_, exists, func, not_, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.lms.core import clock
from app.lms.core.errors import Conflict, NotFound, ValidationFailed
from app.lms.core.pagination import paginate
from app.lms.platform_announcements.models import PlatformAnnouncement as PA
from app.models.user import User

LANGS = ("ru", "ky", "en")
ACTIVE_MAX = 5  # banners shown at once
CACHE_TTL_SECONDS = 30.0
SENDING_STATES = ("queued", "sending")

# The active rows, shared by every student of this process: `(at, [(id, level, starts_at, ends_at, texts), ...])`.
# Any write in this process clears it; another process sees a change within CACHE_TTL_SECONDS.
_cache: dict = {"at": None, "rows": []}


def cache_clear() -> None:
    _cache["at"] = None
    _cache["rows"] = []


def _utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _clean(text: Optional[str]) -> Optional[str]:
    text = (text or "").replace("\r\n", "\n").strip()
    return text or None


def pick_text(texts: dict, lang: Optional[str]) -> str:
    """The text in `lang`, else Russian (the one text an announcement always has)."""
    return texts.get(lang if lang in LANGS else "ru") or texts["ru"]


def texts_of(a: PA) -> dict:
    return {"ru": a.text_ru, "ky": a.text_ky, "en": a.text_en}


def status_of(a: PA, now: datetime) -> str:
    if a.archived_at is not None:
        return "archived"
    if _utc(a.starts_at) > now:
        return "scheduled"
    if a.ends_at is not None and _utc(a.ends_at) <= now:
        return "ended"
    return "active"


# --- recipients ---

def recipients_where():
    from app.lms.enrollments.models import Enrollment
    from app.lms.guardian.models import GuardianLink
    from app.lms.organizations.models import Organization, OrganizationMember as OM
    from app.services.email_service import RESERVED_EMAIL_DOMAIN

    member = exists().where(OM.user_id == User.id, OM.state == "active", OM.role.in_(("teacher", "org_admin")),
                            Organization.id == OM.organization_id, Organization.deleted_at.is_(None))
    staff = exists().where(Enrollment.user_id == User.id, Enrollment.state == "active",
                           Enrollment.role.in_(("teacher", "assistant")))
    guardian = exists().where(GuardianLink.guardian_user_id == User.id, GuardianLink.revoked_at.is_(None))
    return and_(
        User.deleted_at.is_(None), User.disabled_at.is_(None), User.email_verified.is_(True),
        User.is_test_student.is_(False), User.is_platform_admin.is_(False), User.teacher_status != "approved",
        User.consent_state != "pending_guardian", not_(func.lower(User.email).like(f"%@{RESERVED_EMAIL_DOMAIN}")),
        ~member, ~staff, ~guardian,
    )


def count_recipients(db: Session) -> int:
    return int(db.execute(select(func.count()).select_from(User).where(recipients_where())).scalar() or 0)


def estimate(db: Session) -> dict:
    total = count_recipients(db)
    limit = max(1, settings.ANNOUNCEMENT_EMAIL_DAILY_LIMIT)
    return {"recipients": total, "daily_limit": limit, "days": math.ceil(total / limit) if total else 0}


# --- admin ---

def get(db: Session, announcement_id: uuid.UUID) -> PA:
    a = db.get(PA, announcement_id)
    if a is None:
        raise NotFound("Announcement not found", code="announcement_not_found")
    return a


def list_page(db: Session, *, cursor: Optional[str], limit: Optional[int]):
    return paginate(select(PA), db, sort_col=PA.created_at, id_col=PA.id, cursor=cursor, limit=limit)


def _check_window(starts_at: datetime, ends_at: Optional[datetime]) -> None:
    if ends_at is not None and _utc(ends_at) <= _utc(starts_at):
        raise ValidationFailed("The end must be after the start", code="announcement_window_invalid")


def create(db: Session, admin: User, *, texts: dict, level: str, starts_at: Optional[datetime],
           ends_at: Optional[datetime], send_email: bool) -> PA:
    now = clock.now()
    ru = _clean(texts.get("ru"))
    if not ru:
        raise ValidationFailed("The Russian text is required", code="announcement_text_ru_required")
    starts = _utc(starts_at) or now
    ends = _utc(ends_at)
    _check_window(starts, ends)
    a = PA(text_ru=ru, text_ky=_clean(texts.get("ky")), text_en=_clean(texts.get("en")), level=level,
           starts_at=starts, ends_at=ends, created_by_id=admin.id, created_at=now, updated_at=now)
    db.add(a)
    if send_email:
        _queue_email(db, a, now)
    db.flush()
    cache_clear()
    return a


def update(db: Session, a: PA, changes: dict) -> list[str]:
    """`changes`: only the fields the admin sent. Returns the changed field names (for the audit row)."""
    if a.archived_at is not None:
        raise Conflict("The announcement is archived", code="announcement_archived")
    changed: list[str] = []
    for lang in LANGS:
        key = f"text_{lang}"
        if key in changes:
            value = _clean(changes[key])
            if lang == "ru" and not value:
                raise ValidationFailed("The Russian text is required", code="announcement_text_ru_required")
            if value != getattr(a, key):
                setattr(a, key, value)
                changed.append(key)
    if "level" in changes and changes["level"] != a.level:
        a.level = changes["level"]
        changed.append("level")
    starts = _utc(changes["starts_at"]) if changes.get("starts_at") is not None else _utc(a.starts_at)
    ends = _utc(changes["ends_at"]) if "ends_at" in changes else _utc(a.ends_at)
    _check_window(starts, ends)
    if starts != _utc(a.starts_at):
        a.starts_at = starts
        changed.append("starts_at")
    if ends != _utc(a.ends_at):
        a.ends_at = ends
        changed.append("ends_at")
    if changed:
        a.updated_at = clock.now()
    db.flush()
    cache_clear()
    return changed


def archive(db: Session, a: PA) -> bool:
    """Hides the banner for good and stops a running email. False when it was archived already."""
    if a.archived_at is not None:
        return False
    now = clock.now()
    a.archived_at = now
    a.updated_at = now
    if a.email_state in SENDING_STATES:
        a.email_state = "cancelled"
    db.flush()
    cache_clear()
    return True


def _queue_email(db: Session, a: PA, now: datetime) -> None:
    a.send_email = True
    a.email_state = "queued"
    a.email_total = count_recipients(db)
    a.email_sent = 0
    a.email_failed = 0
    a.email_cursor = None


def start_email(db: Session, a: PA) -> None:
    now = clock.now()
    if a.archived_at is not None:
        raise Conflict("The announcement is archived", code="announcement_archived")
    if a.email_state != "none":
        raise Conflict("The email was started already", code="announcement_email_started")
    if a.ends_at is not None and _utc(a.ends_at) <= now:
        raise Conflict("The announcement has ended", code="announcement_ended")
    _queue_email(db, a, now)
    a.updated_at = now
    db.flush()


def cancel_email(db: Session, a: PA) -> None:
    if a.email_state not in SENDING_STATES:
        raise Conflict("No email is being sent", code="announcement_email_not_running")
    a.email_state = "cancelled"
    a.updated_at = clock.now()
    db.flush()


# --- the student's read ---

def _teaches(db: Session, user: User) -> bool:
    from app.lms.teachers.service import is_teacher

    return bool(user.is_platform_admin) or is_teacher(user)


def _active_rows(db: Session, now: datetime) -> list[tuple]:
    at = _cache["at"]
    mono = time.monotonic()
    if at is not None and mono - at < CACHE_TTL_SECONDS:
        return _cache["rows"]
    rows = db.execute(
        select(PA.id, PA.level, PA.starts_at, PA.ends_at, PA.text_ru, PA.text_ky, PA.text_en)
        .where(PA.archived_at.is_(None), or_(PA.ends_at.is_(None), PA.ends_at > now))
        .order_by(PA.starts_at.desc(), PA.id.desc()).limit(ACTIVE_MAX * 4)
    ).all()
    out = [(r.id, r.level, _utc(r.starts_at), _utc(r.ends_at), {"ru": r.text_ru, "ky": r.text_ky, "en": r.text_en})
           for r in rows]
    _cache["at"] = mono
    _cache["rows"] = out
    return out


def active_for(db: Session, user: User, lang: Optional[str]) -> list[dict]:
    """Started, not ended, not archived; in `lang` (else the account's language, else Russian). Empty for people who
    teach and for platform admins."""
    if _teaches(db, user):
        return []
    now = clock.now()
    want = lang if lang in LANGS else (user.locale if user.locale in LANGS else "ru")
    out = []
    for aid, level, starts, ends, texts in _active_rows(db, now):
        if starts > now or (ends is not None and ends <= now):
            continue
        out.append({"id": aid, "level": level, "text": pick_text(texts, want), "starts_at": starts})
        if len(out) >= ACTIVE_MAX:
            break
    return out
