"""The exam space rollout flag (docs/phases/EXAM_SPACE_DESIGN.md C.5; owner answer Q8 of 2026-12-07; E5 switches:
docs/phases/E5_ROLLOUT.md).

Effective mode (`access.rollout`, feature `EXAM_SPACE`): `settings.LMS_EXAM_SPACE` `off` is the hard kill switch;
otherwise the platform admin's stored mode (`platform_settings` `features.exam_space.mode`) when set, else the env
value. With `allowlist` only the user ids of the row `features.exam_space.allowlist` (`{"user_ids": [...]}`) see it.
The admin edits both (`GET/PUT /admin/features/exam-space`, audit `features.exam_space_update`). The flag gates `GET
/courses/{exam}/space` (404 when off for the caller) and `GET /me/bootstrap`'s `features.exam_space`; the implicit
membership of `enrollments.exam_membership` runs regardless (its rows must exist when the flag turns on)."""
from __future__ import annotations

from typing import Optional

from fastapi import Request
from sqlalchemy.orm import Session

from app.lms.access import rollout
from app.lms.access.rollout import FlagIn as ExamSpaceFlagIn, FlagOut as ExamSpaceFlagOut
from app.lms.core.errors import NotFound, ValidationFailed
from app.models.user import User

FEATURE = rollout.EXAM_SPACE
MODES = rollout.MODES
ALLOWLIST_KEY = FEATURE.allowlist_key
MODE_KEY = FEATURE.mode_key
ALLOWLIST_MAX = rollout.ALLOWLIST_MAX
AUDIT_UPDATE = "features.exam_space_update"


def env_mode() -> str:
    return rollout.env_mode(FEATURE)


def mode(db: Session) -> str:
    return rollout.mode(db, FEATURE)


def enabled(db: Session, user: Optional[User]) -> bool:
    """For the caller: no statement when the env says `off`, else one primary-key read (mode + allow-list rows)."""
    return rollout.enabled(db, FEATURE, user.id if user is not None else None)


def exam_row_hidden(enrollment, user_id: str):
    """SQL: `enrollment` (an Enrollment entity or alias of the caller's own rows) is an implicit exam row
    (`source = 'exam'`) while the exam space is off for `user_id`. Student-facing lists and joined states treat such a
    row as absent, so today's screens stay as they were until the flag turns on (access checks do not use it).
    Env `off`: `source = 'exam'`; otherwise `source = 'exam'` unless the effective mode is on for the caller
    (`rollout.visible_sql`: correlated primary-key subqueries, no statement of its own)."""
    is_exam = enrollment.source == "exam"
    if env_mode() == "off":
        return is_exam
    return is_exam & ~rollout.visible_sql(FEATURE, user_id)


def require_enabled(db: Session, user: User) -> None:
    if not enabled(db, user):
        raise NotFound("Not found", code="not_found")


def read(db: Session) -> ExamSpaceFlagOut:
    return rollout.flag_out(db, FEATURE)


def write(db: Session, admin: User, data: ExamSpaceFlagIn, *, request: Optional[Request] = None) -> ExamSpaceFlagOut:
    """The stored mode and/or the allow-list (existing accounts only); audited with modes and counts only."""
    if data.force:
        raise ValidationFailed("force applies to the diagnostic only", code="validation_failed")
    return rollout.write(db, admin, FEATURE, data, audit_action=AUDIT_UPDATE, request=request)
