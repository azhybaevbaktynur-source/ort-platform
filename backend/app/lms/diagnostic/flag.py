"""The diagnostic rollout flag for the caller (DIAGNOSTIC_ONBOARDING_DESIGN C.11): `settings.LMS_DIAGNOSTIC` `off` |
`allowlist` (the `platform_settings` row `features.diagnostic.allowlist`) | `on`, read by `plans.gate.enabled` (the
one definition, shared with the plan). It gates the student diagnostic routes (404 when off for the caller); the import
(staff) and the admin gate card are never gated."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.lms.core.errors import NotFound
from app.lms.plans import gate


def enabled(db: Session, user) -> bool:
    return user is not None and gate.enabled(db, user.id)


def require_enabled(db: Session, user) -> None:
    if not enabled(db, user):
        raise NotFound("Not found", code="not_found")


__all__ = ["enabled", "require_enabled"]
