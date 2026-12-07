"""The diagnostic's scored hook (DIAGNOSTIC_ONBOARDING_DESIGN C.10; slice D2).

The plan side of a finished block is D3's: `attempts.hooks.ATTEMPT_FINAL_HOOKS` -> `plans.service.on_attempt_final`
rebuilds the estimates, the plan and `diagnostic_state` for every final attempt, diagnostic blocks included. This hook
only logs one `diag_block` line (`outcome: finished`) for the drop-off funnel (the counts themselves come from
`attempts`). It never issues a statement: the block is recognised from the session's identity map (the submit route
loaded the attempt's assessment), so an ordinary finalize costs nothing. The gradebook hook returns early for a block
(`grading.submissions.on_attempt_scored`: no grade event)."""
from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.lms.assessments.models import Assessment
from app.lms.attempts.hooks import ATTEMPT_SCORED_HOOKS
from app.lms.attempts.models import Attempt

log = logging.getLogger("app.diagnostic")


def loaded_block(db: Session, attempt: Attempt):
    """The attempt's Assessment when it is already in the session and is a diagnostic block, else None (no SQL)."""
    a = db.identity_map.get(db.identity_key(Assessment, attempt.assessment_id))
    # read the loaded value only: an expired instance would refresh itself (a statement) on attribute access
    return a if a is not None and a.__dict__.get("placement") == "diagnostic" else None


def on_attempt_scored(db: Session, attempt: Attempt) -> None:
    if attempt.is_preview or attempt.is_practice:
        return
    block = loaded_block(db, attempt)
    if block is not None:
        log.info("diag_block", extra={"event": "diag_block", "part": block.diagnostic_part,
                                      "form": block.diagnostic_form, "outcome": "finished"})


def register_hooks() -> None:
    if on_attempt_scored not in ATTEMPT_SCORED_HOOKS:
        ATTEMPT_SCORED_HOOKS.append(on_attempt_scored)


__all__ = ["on_attempt_scored", "register_hooks", "loaded_block"]
