"""Hooks run inside the grading / manual-score transaction for non-preview attempts (design P3-25).

Phase 4 appends callables `(db, attempt) -> None` here (submissions, gradebook). Empty in Phase 3.
A hook that raises aborts the whole transaction: grading is retried, never half-applied.

`ATTEMPT_FINAL_HOOKS` (DIAGNOSTIC_ONBOARDING_DESIGN C.5, slice D3): run after the scored hooks for EVERY final
non-preview attempt, practice included (practice writes no grades, but its answers are evidence for the study plan).
The study plan registers `app.lms.plans.service.on_attempt_final` here; it never raises (its own savepoint)."""
from __future__ import annotations

from typing import Callable

from sqlalchemy.orm import Session

from app.lms.attempts.models import Attempt

ATTEMPT_SCORED_HOOKS: list[Callable[[Session, Attempt], None]] = []
ATTEMPT_FINAL_HOOKS: list[Callable[[Session, Attempt], None]] = []


def run_scored_hooks(db: Session, attempt: Attempt) -> None:
    if attempt.is_preview:
        return
    if not attempt.is_practice:  # Phase 10 S2: practice writes no grades
        for hook in list(ATTEMPT_SCORED_HOOKS):
            hook(db, attempt)
    for hook in list(ATTEMPT_FINAL_HOOKS):
        hook(db, attempt)
