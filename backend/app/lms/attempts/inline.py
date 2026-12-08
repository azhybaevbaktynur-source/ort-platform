"""Inline lesson checks (docs/designs/student-lessons.md 5, slice S2).

A lesson check (`assessments.placement = lesson`, at most `INLINE_MAX_QUESTIONS` questions, untimed, free navigation)
is answered on the lesson page one question at a time. It is a normal attempt of the attempt engine: start/resume,
the module and Pro gates, max attempts and the start limit all apply; each answer is stored through the autosave guard
and scored once by `practice.check_item`; the last answer finalizes the attempt with `engine.submit`, so the attempt
is graded like any other and shows up wherever attempts are read.

What the browser can see: the current question comes from the shared student payload (no key, no explanation); a
verdict, the key and the explanation are only in the answer response for that item and, on a reload, in `feedback` for
items that already have a written result. An answered item is locked (409 `item_locked`)."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.authz import A, AuthzContext, get_authz
from app.core.config import settings
from app.db.session import get_db
from app.lms.assessments.models import Assessment
from app.lms.assessments.snapshot import points_str
from app.lms.attempts import autosave, engine, practice, sweep
from app.lms.attempts.models import Attempt, AttemptItem
from app.lms.attempts.schemas import (
    InlineAnswerIn, InlineAnswerOut, InlineQuestionOut, InlineStateOut, InlineSummaryOut, StartIn, SubmitIn,
)
from app.lms.core import clock, ratelimit
from app.lms.core.deps import client_ip_hash, get_lms_user
from app.lms.core.errors import Conflict, NotFound, ValidationFailed
from app.lms.courses.service import load_course, require_course
from app.lms.modules import ids as _module_ids
from app.models.user import User

router = APIRouter()

# S1 owns the constant in `modules/ids.py` (design 2); the same value until that slice lands
INLINE_MAX_QUESTIONS: int = getattr(_module_ids, "INLINE_MAX_QUESTIONS", 10)

_AI = AttemptItem.__table__
_AT = Attempt.__table__
_UNANSWERED = "unanswered"


# ------------------------------------------------------------------ rules

def _not_inline() -> Conflict:
    return Conflict("This quiz is not an inline lesson check", code="not_inline")


def _require_lesson(assessment: Assessment) -> None:
    """Only a lesson quiz is inline (never ORT or any preset, never a `tests` quiz or a practice set)."""
    if ((assessment.placement or "tests") != "lesson" or (assessment.preset or "none") != "none"
            or assessment.is_practice):
        raise _not_inline()


def _require_inline_plan(plan) -> None:
    """Untimed, free navigation and at most INLINE_MAX_QUESTIONS items, else the lobby/player path."""
    snap = plan.snapshot or {}
    if snap.get("time_limit_s") or (snap.get("navigation") or "free") != "free" or any(
            s.get("time_limit_s") for s in snap.get("sections", [])):
        raise _not_inline()
    if _item_count(plan) > INLINE_MAX_QUESTIONS:
        raise Conflict("Too many questions for an inline check", code="inline_too_long",
                       details={"max": INLINE_MAX_QUESTIONS})


def _item_count(plan) -> int:
    snap = plan.snapshot or {}
    if snap.get("item_count") is not None:
        return int(snap["item_count"])
    slots = next(iter((plan.slots or {}).values()), [])
    return sum(int(s.get("count") or 1) if s.get("kind") == "pick" else 1 for s in slots)


def item_keys_allowed(assessment, correctness: Optional[str]) -> bool:
    """A lesson check shows a key or an explanation only for an item the student answered: a blank item of a submitted
    check keeps them hidden in the review, the mistakes list and the saved list (a later attempt could read them).
    D2: a diagnostic block follows the same rule (DIAGNOSTIC_ONBOARDING_DESIGN C.2)."""
    return (assessment.placement or "tests") not in ("lesson", "diagnostic") or correctness not in (None, _UNANSWERED)


# ------------------------------------------------------------------ state

def _item_rows(db: Session, attempt_id: uuid.UUID) -> list:
    return db.execute(select(
        _AI.c.position, _AI.c.slot, _AI.c.question_version_id, _AI.c.choice_order, _AI.c.response,
        _AI.c.correctness, _AI.c.score,
    ).where(_AI.c.attempt_id == attempt_id).order_by(_AI.c.position)).all()


def _answered(row) -> bool:
    return row.correctness is not None and row.correctness != _UNANSWERED


def _pv_of(plan, lang: str, slot_no: int) -> Optional[str]:
    slots = plan.slots.get(lang) or next(iter(plan.slots.values()), [])
    for s in slots:
        if int(s["slot"]) == slot_no and s.get("kind") != "pick":
            return str(s["pv"]) if s.get("pv") else None
    return None


def _question(db: Session, attempt: Attempt, plan, row) -> InlineQuestionOut:
    """The item's student question from the cached shared payload (the stripped view the player uses); a drawn pick
    question from `question_fragment` (same stripped view)."""
    cache = engine.cache_api()
    qv = str(row.question_version_id)
    payload = json.loads(cache.get_student_payload(db, attempt.assessment_version_id, attempt.language).raw)
    data: Optional[dict[str, Any]] = (payload.get("questions") or {}).get(qv)
    passage = None
    if data is None:
        data = dict(cache.question_fragment(db, plan, row.question_version_id))
        passage = data.pop("passage", None)
    else:
        pv = _pv_of(plan, attempt.language, int(row.slot))
        passage = (payload.get("passages") or {}).get(pv) if pv else None
    data = json.loads(json.dumps(data, default=str))  # plain JSON values (ids as strings)
    if passage is not None:
        passage = json.loads(json.dumps(passage, default=str))
    return InlineQuestionOut(position=row.position, qv=qv, type=str(data.get("type") or ""), data=data,
                             passage=passage, choice_order=row.choice_order)


def _summary(db: Session, attempt_id: uuid.UUID) -> Optional[InlineSummaryOut]:
    a = db.execute(select(_AT.c.status, _AT.c.raw_score, _AT.c.points_possible)
                   .where(_AT.c.id == attempt_id)).first()
    if a is None or a.status == "in_progress":
        return None
    total, correct, score = db.execute(select(
        func.count(), func.count().filter(_AI.c.correctness == "correct"), func.coalesce(func.sum(_AI.c.score), 0),
    ).where(_AI.c.attempt_id == attempt_id)).one()
    points = Decimal(str(a.raw_score if a.raw_score is not None else score))
    possible = Decimal(str(a.points_possible or 0))
    percent = float((points / possible * 100).quantize(Decimal("0.01"))) if possible > 0 else None
    return InlineSummaryOut(correct=int(correct), total=int(total), points=points_str(points),
                            points_possible=points_str(possible), percent=percent)


def inline_state(db: Session, user, attempt_id, *, now: datetime) -> InlineStateOut:
    attempt, env = engine.load_attempt_bundle(db, user, attempt_id)
    engine.hide_void(attempt)
    plan = engine.plan_for(db, attempt)
    engine.apply_lazy(db, attempt, engine.load_sections(db, attempt.id), plan, now=now, env=env)
    if not engine.can_access(attempt, env):
        raise engine.attempt_not_found()
    _require_lesson(env.assessment)
    _require_inline_plan(plan)
    keys = bool(attempt.is_preview) or practice.lesson_keys_shown(env.assessment)
    aid = attempt.id
    rows = _item_rows(db, aid)
    done = [r for r in rows if _answered(r)]
    open_ = attempt.status == "in_progress"
    nxt = next((r for r in rows if r.correctness is None), None) if open_ else None
    out = InlineStateOut(
        attempt_id=str(aid), status="in_progress" if open_ else "submitted", total=len(rows), answered=len(done),
        question=_question(db, attempt, plan, nxt) if nxt is not None else None,
        feedback=practice._feedback(db, attempt, plan, done, with_keys=keys) if done else [],
        summary=None if open_ else _summary(db, aid),
        passage_display=engine.env_display(db, plan, env).passage_display)  # Session A2
    db.rollback()  # read only; ends the read transaction (one pool checkout per request)
    return out


# ------------------------------------------------------------------ routes

@router.post("/courses/{course_id}/assessments/{assessment_id}/inline-attempt", response_model=InlineStateOut)
def start_inline(course_id: uuid.UUID, assessment_id: uuid.UUID, response: Response, background: BackgroundTasks,
                 request: Request, ctx: AuthzContext = Depends(get_authz)):
    """Start or resume (design 5.1). The engine applies the module gate, the Pro gate, max attempts, its own start
    limit and (for any lesson quiz, lobby or inline) the daily `inline_start_limit` per user and quiz; a resume is
    free. The inline rules run after the gates on the version being started (`before_create`), and on a resume in
    `inline_state`."""
    db = ctx.db
    course = load_course(db, course_id)
    require_course(ctx, A.ASSESSMENT_TAKE, course)
    now = clock.now()
    user = ctx.user
    staff = ctx.role_for(course.id) in engine.STAFF_ROLES
    assessment = engine._load_assessment(db, course, assessment_id)
    if assessment is None or (not staff and (assessment.status != "published"
                                              or not assessment.published_version_id)):
        raise NotFound("Assessment not found", code="assessment_not_found")
    _require_lesson(assessment)
    state, created = engine.start_attempt(db, ctx, course, assessment.id, StartIn(), now=now,
                                          ip_hash=client_ip_hash(request), before_create=_require_inline_plan)
    response.status_code = 201 if created else 200
    sweep.maybe_schedule_sweep(background)
    return inline_state(db, user, state.id, now=now)


@router.get("/attempts/{attempt_id}/inline", response_model=InlineStateOut)
def get_inline(attempt_id: str, user: User = Depends(get_lms_user), db: Session = Depends(get_db)):
    return inline_state(db, user, attempt_id, now=clock.now())


@router.post("/attempts/{attempt_id}/inline/answer", response_model=InlineAnswerOut)
def answer_inline(attempt_id: str, data: InlineAnswerIn, background: BackgroundTasks,
                  user: User = Depends(get_lms_user), db: Session = Depends(get_db)):
    """One answer: store it (autosave guard, `correctness IS NULL`), score it once (`practice.check_item`, same
    transaction), and finalize the attempt when no unanswered item remains."""
    ratelimit.enforce(str(user.id), ratelimit.inline_answer_limit())
    now = clock.now()
    attempt, env = engine.load_attempt_bundle(db, user, attempt_id)
    engine.hide_void(attempt)
    plan = engine.plan_for(db, attempt)
    engine.apply_lazy(db, attempt, engine.load_sections(db, attempt.id), plan, now=now, env=env)
    if not engine.can_access(attempt, env):
        raise engine.attempt_not_found()
    _require_lesson(env.assessment)
    _require_inline_plan(plan)
    if attempt.status != "in_progress":
        raise engine.attempt_closed()
    aid = attempt.id
    row = practice._read_row(db, aid, data.position, lock=True)
    if row is None:
        db.rollback()
        raise NotFound("Item not found", code="item_not_found")
    if row.correctness is not None:
        db.rollback()
        raise Conflict("This question is already answered", code="item_locked")
    if not autosave._response_ok(db, row.question_version_id, data.response):
        db.rollback()
        raise ValidationFailed("Invalid response", code="invalid_response", details={"positions": [data.position]})
    cutoff = now - timedelta(seconds=settings.ATTEMPT_GRACE_S)
    client_ts = data.client_ts if data.client_ts is not None else int(now.timestamp() * 1000)
    written = db.execute(
        update(_AI).where(_AI.c.attempt_id == aid, _AI.c.position == data.position, _AI.c.correctness.is_(None),
                          autosave._guard(aid, user.id, cutoff))
        .values(response=data.response, answered_at=now, client_ts=client_ts)
    ).rowcount
    if not written:  # a concurrent answer of the same item, or the attempt closed meanwhile
        again = practice._read_row(db, aid, data.position)
        db.rollback()
        if again is not None and again.correctness is not None and again.correctness != _UNANSWERED:
            raise Conflict("This question is already answered", code="item_locked")
        raise engine.attempt_closed()
    # same transaction; commits. Counted above, so not again (the shared `inline_answer_limit` counter).
    feedback = practice.check_item(db, user, aid, data.position, now=now, count_answer=False)
    nxt = db.execute(select(func.min(_AI.c.position)).where(
        _AI.c.attempt_id == aid, _AI.c.correctness.is_(None))).scalar()
    summary = None
    if nxt is None:  # the last answer finalizes in this request (a normal graded attempt)
        engine.submit(db, user, aid, SubmitIn(), now=now)
        summary = _summary(db, aid)
    db.rollback()  # reads only since the last commit
    sweep.maybe_schedule_sweep(background)
    return InlineAnswerOut(feedback=feedback, next_position=nxt, summary=summary)

