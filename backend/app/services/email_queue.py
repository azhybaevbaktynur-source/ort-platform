"""Email off the request path (docs/archive/2026-12-03_PLATFORM_STRATEGY.md 5.3 item 2, slice Z2).

A handler commits first, then `queue` hands the send to FastAPI `BackgroundTasks`: it runs after the response is sent,
with the request's database session already closed (FastAPI closes `get_db` only after the background tasks, so the
queue closes it first). The sender gets plain values only and never opens a session.

`deliver` never raises: a provider failure is logged with the kind of email only (no address, no code, no link) and
is tried once more after a short pause. No outbox table yet (Stage 2 follow-up): a send that fails twice is lost and
the person asks again (resend code after the cooldown, forgot password again).

`background=None` (a script or a service called directly) sends at once, still never raising."""
from __future__ import annotations

import logging
import time
from typing import Any, Callable, Optional

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

logger = logging.getLogger("app.services.email_queue")

ATTEMPTS = 2
RETRY_DELAY_SECONDS = 1.0


def deliver(kind: str, send: Callable[..., Any], *args: Any, **kwargs: Any) -> bool:
    """Calls `send` (a function returning True when the provider accepted the message) at most ATTEMPTS times."""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            if send(*args, **kwargs):
                return True
            logger.warning("email not accepted", extra={"kind": kind, "attempt": attempt})
        except Exception as exc:  # the change is committed; the email is best effort
            logger.error("email send raised", extra={"kind": kind, "attempt": attempt, "error": type(exc).__name__})
        if attempt < ATTEMPTS and RETRY_DELAY_SECONDS > 0:
            time.sleep(RETRY_DELAY_SECONDS)
    logger.error("email not delivered", extra={"kind": kind, "attempts": ATTEMPTS})
    return False


def _release(db: Session) -> None:
    """Ends the request's session before the send: its connection goes back to the pool (closing twice is harmless)."""
    db.close()


def queue(background: Optional[BackgroundTasks], db: Optional[Session], kind: str, send: Callable[..., Any],
          *args: Any, **kwargs: Any) -> None:
    """Call after the commit. `args` must be plain values (strings), not ORM objects: the session is closed by then."""
    if background is None:
        deliver(kind, send, *args, **kwargs)
        return
    if db is not None:
        background.add_task(_release, db)
    background.add_task(deliver, kind, send, *args, **kwargs)
