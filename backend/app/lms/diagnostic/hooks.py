"""The diagnostic's scored hook (DIAGNOSTIC_ONBOARDING_DESIGN C.0 (b), C.10; slice D2) and the hook point of D3.

`on_attempt_scored` is registered in `attempts.hooks.ATTEMPT_SCORED_HOOKS` (import of `app.lms.diagnostic`, and
`register_hooks()` from the test isolation). It runs inside the finalize transaction of every non-preview,
non-practice attempt and returns at once unless the attempt is a diagnostic block. For a block it:
1. updates the student's `study_plans` row (`diagnostic_form`, `diagnostic_state` derived from the form's block
   attempts; 3 statements);
2. logs one `diag_block` line (`outcome: finished`) for the drop-off funnel (C.10; counts come from `attempts`);
3. calls every function in `BLOCK_SCORED_HOOKS` with `(db, attempt, block)` (the Assessment row): **the hook point of
   D3** (estimates and the plan refresh). Register with `register_block_scored(fn)`; `fn` runs in the same
   transaction after step 1, must not commit and must not raise `LMSError` (an exception aborts the finalize).

The gradebook hook (`grading.submissions.on_attempt_scored`) returns early for a diagnostic block: no grade event."""
from __future__ import annotations

import logging
from typing import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.lms.assessments.models import Assessment
from app.lms.attempts.hooks import ATTEMPT_SCORED_HOOKS
from app.lms.attempts.models import Attempt

log = logging.getLogger("app.diagnostic")

BLOCK_SCORED_HOOKS: list[Callable[[Session, Attempt, Assessment], None]] = []


def register_block_scored(fn: Callable[[Session, Attempt, Assessment], None]) -> None:
    if fn not in BLOCK_SCORED_HOOKS:
        BLOCK_SCORED_HOOKS.append(fn)


def is_block(db: Session, attempt: Attempt):
    """The attempt's Assessment when it is a diagnostic block, else None (usually from the session's identity map)."""
    a = db.get(Assessment, attempt.assessment_id)
    return a if a is not None and (a.placement or "tests") == "diagnostic" else None


def on_attempt_scored(db: Session, attempt: Attempt) -> None:
    if attempt.is_preview or attempt.is_practice:
        return
    block = is_block(db, attempt)
    if block is None:
        return
    from app.lms.core import clock
    from app.lms.diagnostic import service as svc
    from app.lms.plans.models import StudyPlan

    ids = list(db.execute(select(Assessment.id).where(
        Assessment.course_id == block.course_id, Assessment.placement == "diagnostic",
        Assessment.diagnostic_form == block.diagnostic_form, Assessment.deleted_at.is_(None),
        Assessment.status == "published")).scalars())
    if block.id not in ids:
        ids.append(block.id)
    rows = svc._attempts(db, attempt.user_id, ids)
    status: dict = {}
    for r in rows:
        if r.status in svc.FINISHED:
            status[r.assessment_id] = "done"
        elif r.status == "in_progress" and status.get(r.assessment_id) != "done":
            status[r.assessment_id] = "in_progress"
    statuses = [status.get(i, "not_started") for i in ids]
    plan = db.get(StudyPlan, (attempt.user_id, block.course_id))
    skipped = plan is not None and plan.diagnostic_skipped_at is not None
    svc.upsert_plan(db, attempt.user_id, block.course_id, clock.now(), diagnostic_form=block.diagnostic_form,
                    diagnostic_state=svc.derive_state(statuses, skipped))
    log.info("diag_block", extra={"event": "diag_block", "part": block.diagnostic_part, "form": block.diagnostic_form,
                                  "outcome": "finished"})
    for fn in list(BLOCK_SCORED_HOOKS):
        fn(db, attempt, block)


def register_hooks() -> None:
    if on_attempt_scored not in ATTEMPT_SCORED_HOOKS:
        ATTEMPT_SCORED_HOOKS.append(on_attempt_scored)


__all__ = ["BLOCK_SCORED_HOOKS", "register_block_scored", "on_attempt_scored", "register_hooks", "is_block"]
