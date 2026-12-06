"""The exam space rollout flag (docs/phases/EXAM_SPACE_DESIGN.md C.5; owner answer Q8 of 2026-12-07).

`settings.LMS_EXAM_SPACE`: `off` | `allowlist` (default; empty list = off) | `on`. With `allowlist` only the user ids stored in the
`platform_settings` row `features.exam_space.allowlist` (`{"user_ids": [...]}`) see it; the platform admin edits the
list (`GET/PUT /admin/features/exam-space`, audit `features.exam_space_update`). The flag gates `GET
/courses/{exam}/space` (404 when off for the caller) and `GET /me/bootstrap`'s `features.exam_space`; the implicit
membership of `enrollments.exam_membership` runs regardless (its rows must exist when the flag turns on)."""
from __future__ import annotations

from typing import Optional

from fastapi import Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.lms.access.models import PlatformSetting
from app.lms.audit import service as audit
from app.lms.core import clock
from app.lms.core.errors import NotFound, ValidationFailed
from app.models.user import User

MODES = ("off", "allowlist", "on")
ALLOWLIST_KEY = "features.exam_space.allowlist"
ALLOWLIST_MAX = 500
AUDIT_UPDATE = "features.exam_space_update"


class ExamSpaceFlagOut(BaseModel):
    mode: str  # the server setting (read-only here; changed by the deploy's environment)
    user_ids: list[str] = []


class ExamSpaceFlagIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_ids: list[str] = Field(default_factory=list, max_length=ALLOWLIST_MAX)


def mode() -> str:
    value = (settings.LMS_EXAM_SPACE or "off").strip().lower()
    return value if value in MODES else "off"


def _allowlist(db: Session) -> list[str]:
    value = db.execute(select(PlatformSetting.value).where(PlatformSetting.key == ALLOWLIST_KEY)).scalar()
    ids = (value or {}).get("user_ids") if isinstance(value, dict) else None
    return [str(i) for i in ids] if isinstance(ids, list) else []


def enabled(db: Session, user: Optional[User]) -> bool:
    """For the caller: no statement unless the mode is `allowlist` (then one primary-key read)."""
    m = mode()
    if m == "on":
        return True
    if m == "off" or user is None:
        return False
    return str(user.id) in set(_allowlist(db))


def exam_row_hidden(enrollment, user_id: str):
    """SQL: `enrollment` (an Enrollment entity or alias of the caller's own rows) is an implicit exam row
    (`source = 'exam'`) while the exam space is off for `user_id`. Student-facing lists and joined states treat such a
    row as absent, so today's screens stay as they were until the flag turns on (access checks do not use it).
    `off`: `source = 'exam'`; `on`: false; `allowlist`: `source = 'exam'` unless the caller's id is in the stored
    list (one primary-key subquery, no statement of its own)."""
    from sqlalchemy import Text, cast, false

    m = mode()
    is_exam = enrollment.source == "exam"
    if m == "on":
        return false()
    if m == "off":
        return is_exam
    needle = '%"' + str(user_id).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + '"%'
    listed = (select(PlatformSetting.key)
              .where(PlatformSetting.key == ALLOWLIST_KEY, cast(PlatformSetting.value, Text).like(needle, escape="\\"))
              .correlate(None).exists())
    return is_exam & ~listed


def require_enabled(db: Session, user: User) -> None:
    if not enabled(db, user):
        raise NotFound("Not found", code="not_found")


def read(db: Session) -> ExamSpaceFlagOut:
    return ExamSpaceFlagOut(mode=mode(), user_ids=_allowlist(db))


def write(db: Session, admin: User, data: ExamSpaceFlagIn, *, request: Optional[Request] = None) -> ExamSpaceFlagOut:
    """Replace the allow-list (existing accounts only, duplicates dropped, order kept); audited with counts only."""
    wanted = list(dict.fromkeys(i.strip() for i in data.user_ids if i and i.strip()))
    if any(len(i) > 64 for i in wanted):
        raise ValidationFailed("Unknown user id", code="user_not_found")
    found = set(db.execute(select(User.id).where(User.id.in_(wanted))).scalars()) if wanted else set()
    unknown = [i for i in wanted if i not in found]
    if unknown:
        raise ValidationFailed("Unknown user id", code="user_not_found", details={"count": len(unknown)})
    before = _allowlist(db)
    row = db.get(PlatformSetting, ALLOWLIST_KEY)
    now = clock.now()
    if row is None:
        db.add(PlatformSetting(key=ALLOWLIST_KEY, value={"user_ids": wanted}, updated_at=now, updated_by_id=admin.id))
    else:
        row.value, row.updated_at, row.updated_by_id = {"user_ids": wanted}, now, admin.id
    audit.record(db, actor=admin, action=AUDIT_UPDATE, target_type="user", target_id=admin.id,
                 details={"before": len(before), "after": len(wanted),
                          "added": len(set(wanted) - set(before)), "removed": len(set(before) - set(wanted))},
                 request=request)
    db.commit()
    return ExamSpaceFlagOut(mode=mode(), user_ids=wanted)
