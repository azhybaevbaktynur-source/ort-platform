"""Student shapes of the diagnostic set (DIAGNOSTIC_ONBOARDING_DESIGN C.4, C.6; slice D2).

A block is one published `placement = diagnostic` assessment per profile part of one form. Minutes are honest per block
(`minutes_source`: `estimate` = the profile's seconds per item x items, `measured` = the median working time once
`MEASURED_MIN_ATTEMPTS` students finished that block version). No score, no percent: counts only, and only for finished
blocks (the plan page shows them; the runner does not)."""
from __future__ import annotations

import uuid
from typing import Literal, Optional

from pydantic import BaseModel

from app.lms.attempts.schemas import AttemptStateOut

BlockStatus = Literal["not_started", "in_progress", "done"]
MinutesSource = Literal["estimate", "measured"]
SetState = Literal["none", "skipped", "partial", "done"]


class DiagnosticBlockOut(BaseModel):
    part: str
    block_no: int                         # 1-based, in the profile's part order among the form's blocks
    assessment_id: uuid.UUID
    attempt_id: Optional[uuid.UUID] = None  # the open attempt (in_progress) or the finished one (done)
    items: int
    minutes: Optional[int] = None
    minutes_source: MinutesSource = "estimate"
    status: BlockStatus = "not_started"
    answered: Optional[int] = None        # done blocks only (unanswered items are never counted wrong)
    correct: Optional[int] = None


class DiagnosticSetOut(BaseModel):
    """`available`: the caller has a form to take (a complete published form, or the form they already started).
    `state` is derived from the block attempts (and the skip): none | skipped | partial | done."""
    available: bool = False
    state: SetState = "none"
    form: Optional[int] = None
    forms: int = 0                        # complete published forms of the course (a retake needs >= 2, D3)
    blocks: list[DiagnosticBlockOut] = []
    next_part: Optional[str] = None       # the block `start` opens next (the open one first)
    remaining_blocks: int = 0
    remaining_minutes: int = 0


class DiagnosticStartOut(BaseModel):
    """`POST /courses/{exam}/plan/diagnostic/start`: the block's attempt (resumed or new) and where it sits in the set;
    `next` = the block after this one (null for the last), for the block-end sheet («Продолжить: … · ≈ N мин»)."""
    attempt: AttemptStateOut
    created: bool
    form: int
    part: str
    block_no: int
    blocks_total: int
    items: int
    minutes: Optional[int] = None
    minutes_source: MinutesSource = "estimate"
    next: Optional[DiagnosticBlockOut] = None
    remaining_blocks: int = 0             # blocks not finished, this one included
    remaining_minutes: int = 0


__all__ = ["DiagnosticBlockOut", "DiagnosticSetOut", "DiagnosticStartOut"]
