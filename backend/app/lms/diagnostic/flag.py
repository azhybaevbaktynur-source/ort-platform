"""The diagnostic rollout flag for the caller (DIAGNOSTIC_ONBOARDING_DESIGN C.11).

`settings.LMS_DIAGNOSTIC`: `off` | `allowlist` (default; the user ids of the `platform_settings` row
`features.diagnostic.allowlist`, `{"user_ids": [...]}`; empty = off) | `on`. It gates the student diagnostic routes
(404 when off for the caller). The import (staff) and the admin gate card are never gated."""
from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.lms.access.models import PlatformSetting
from app.lms.core.errors import NotFound

MODES = ("off", "allowlist", "on")
ALLOWLIST_KEY = "features.diagnostic.allowlist"  # == plans.gate.ALLOWLIST_KEY (D1 reports the same row)


def mode() -> str:
    value = (getattr(settings, "LMS_DIAGNOSTIC", "off") or "off").strip().lower()
    return value if value in MODES else "off"


def enabled(db: Session, user) -> bool:
    """No statement unless the mode is `allowlist` (then one primary-key read)."""
    m = mode()
    if m == "on":
        return True
    if m == "off" or user is None:
        return False
    value = db.execute(select(PlatformSetting.value).where(PlatformSetting.key == ALLOWLIST_KEY)).scalar()
    ids: Optional[list] = (value or {}).get("user_ids") if isinstance(value, dict) else None
    return isinstance(ids, list) and str(user.id) in {str(i) for i in ids}


def require_enabled(db: Session, user) -> None:
    if not enabled(db, user):
        raise NotFound("Not found", code="not_found")


__all__ = ["mode", "enabled", "require_enabled", "ALLOWLIST_KEY"]
