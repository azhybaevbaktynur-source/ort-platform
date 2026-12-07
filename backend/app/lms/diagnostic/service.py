"""The diagnostic set of an exam course for one student (DIAGNOSTIC_ONBOARDING_DESIGN C.0, C.4, C.6, C.10; slice D2).

A set = the published live `placement = diagnostic` blocks of the exam course, one per profile part and form. A block is
an ordinary untimed attempt (`allowed_attempts = 1`, free navigation): start, autosave, submit and review are the
engine's. Continuous flow (owner 2026-12-07): `start` resumes the open block, else starts the next block in part order,
so the runner calls the same endpoint after every block and the student may stop between blocks and resume later.

The form, the block states and `diagnostic_state` use the study plan's one definition (`plans.service`: `_current_form`
= the newest form the student has an attempt in, else the lowest complete form; `_state` none | skipped | partial |
done), so `GET /plan` (D3) and these routes never disagree. Reads (`read_set`): 4 statements (blocks with their cached
stats, the caller's block attempts, answered counts, the plan row). Writes: `study_plans` only (`diagnostic_form`,
`diagnostic_state`, `diagnostic_offered_at`, `diagnostic_skipped_at`), one upsert per event; estimates and the plan
are rebuilt by D3's final-attempt hook (`attempts.hooks.ATTEMPT_FINAL_HOOKS` -> `plans.service.refresh`).

A form that lost a block stays open to students who started it and is offered to nobody new (C.9). A retake (D3's
`retake_allowed`: forms >= 2 and 30 days or 50 % of the plan) starts the lowest complete form not taken yet."""
from __future__ import annotations

import logging
import math
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.lms.assessments.models import Assessment, AssessmentVersion
from app.lms.core.errors import Conflict, Forbidden
from app.lms.diagnostic import schemas as sch
from app.lms.plans import ids as plan_ids
from app.lms.plans import service as plan_svc
from app.lms.plans.models import StudyPlan
from app.lms.statistics.models import AssessmentVersionStats
from app.lms.taxonomy.base import ExamProfile
from app.lms.taxonomy.resolver import template_profile

log = logging.getLogger("app.diagnostic")

PLACEMENT = "diagnostic"
MEASURED_MIN_MINUTES = 2
STUDENT_ROLES = ("student",)


def profile_of(exam) -> Optional[ExamProfile]:
    """The exam course's profile when it has a diagnostic (None otherwise: no diagnostic, the course is as today)."""
    profile = template_profile(exam) if exam is not None and getattr(exam, "template_key", None) else None
    return profile if profile is not None and profile.diagnostic is not None else None


@dataclass
class Block:
    id: uuid.UUID
    part: str
    form: int
    version_id: uuid.UUID
    items: int
    median_seconds: Optional[int] = None
    counted: int = 0


def published_blocks(db: Session, exam_id: uuid.UUID) -> list[Block]:
    """The course's published live blocks with item counts and cached median times (one statement)."""
    rows = db.execute(
        select(Assessment.id, Assessment.diagnostic_part, Assessment.diagnostic_form, Assessment.published_version_id,
               AssessmentVersion.item_count, AssessmentVersionStats.median_seconds,
               AssessmentVersionStats.attempts_counted)
        .join(AssessmentVersion, AssessmentVersion.id == Assessment.published_version_id)
        .outerjoin(AssessmentVersionStats,
                   AssessmentVersionStats.assessment_version_id == Assessment.published_version_id)
        .where(Assessment.course_id == exam_id, Assessment.placement == PLACEMENT, Assessment.deleted_at.is_(None),
               Assessment.status == "published")
        .order_by(Assessment.diagnostic_form, Assessment.position, Assessment.id)).all()
    return [Block(id=r[0], part=r[1], form=int(r[2]), version_id=r[3], items=int(r[4] or 0), median_seconds=r[5],
                  counted=int(r[6] or 0)) for r in rows]


def minutes_of(profile: ExamProfile, b: Block) -> tuple[Optional[int], str]:
    """Honest minutes of a block (C.4): the measured median working time once `DIAG_MEASURED_MIN_ATTEMPTS` students
    finished it, else the profile's seconds per item x items."""
    if b.median_seconds is not None and b.counted >= plan_ids.DIAG_MEASURED_MIN_ATTEMPTS:
        return max(MEASURED_MIN_MINUTES, math.ceil(b.median_seconds / 60)), "measured"
    return profile.diagnostic.minutes(b.part, b.items), "estimate"


@dataclass
class SetView:
    profile: Optional[ExamProfile]
    out: sch.DiagnosticSetOut
    plan: Optional[StudyPlan] = None
    forms: dict = field(default_factory=dict)       # {form: {part: Block}}
    attempts: dict = field(default_factory=dict)    # plans.service._block_attempts


def _view(db: Session, profile: ExamProfile, blocks: list[Block], attempts: dict, plan: Optional[StudyPlan],
          form: Optional[int]) -> sch.DiagnosticSetOut:
    forms = plan_svc._forms(blocks, profile)
    complete = [f for f, parts in forms.items() if plan_svc._complete(parts, profile)]
    if form is None:
        return sch.DiagnosticSetOut(forms=len(complete))
    parts = forms.get(form) or {}
    counts = plan_svc._block_counts(db, [attempts[b.id][0] for b in parts.values()
                                         if b.id in attempts and attempts[b.id][1] != "in_progress"])
    outs: list[sch.DiagnosticBlockOut] = []
    for key in profile.part_keys:
        b = parts.get(key)
        if b is None:
            continue
        minutes, source = minutes_of(profile, b)
        o = sch.DiagnosticBlockOut(part=key, block_no=len(outs) + 1, assessment_id=b.id, items=b.items,
                                   minutes=minutes, minutes_source=source)
        att = attempts.get(b.id)
        if att is not None:
            o.attempt_id = att[0]
            if att[1] == "in_progress":
                o.status = "in_progress"
            else:
                o.status = "done"
                answered, correct = counts.get(att[0], (0, 0.0))
                o.answered, o.correct = answered, int(correct)
        outs.append(o)
    started = any(o.status != "not_started" for o in outs)
    nxt = next((o for o in outs if o.status == "in_progress"), None) or next(
        (o for o in outs if o.status == "not_started"), None)
    left = [o for o in outs if o.status != "done"]
    skipped = plan is not None and plan.diagnostic_skipped_at is not None
    return sch.DiagnosticSetOut(
        available=form in complete or started, state=plan_svc._state(forms, attempts, form, skipped, profile),
        form=form, forms=len(complete), blocks=outs, next_part=nxt.part if nxt else None, remaining_blocks=len(left),
        remaining_minutes=sum(o.minutes or 0 for o in left))


def read_set(db: Session, user_id: str, exam, *, form: Optional[int] = None) -> SetView:
    """The caller's view of the exam's diagnostic (4 statements; 0 for a course without a diagnostic). `form`
    overrides the current form (the retake)."""
    profile = profile_of(exam)
    if profile is None:
        return SetView(None, sch.DiagnosticSetOut())
    blocks = [b for b in published_blocks(db, exam.id) if b.part in profile.part_keys]
    attempts = plan_svc._block_attempts(db, user_id, [b.id for b in blocks])
    forms = plan_svc._forms(blocks, profile)
    if form is None:
        form = plan_svc._current_form(forms, attempts, profile)
    plan = db.get(StudyPlan, (user_id, exam.id))
    return SetView(profile, _view(db, profile, blocks, attempts, plan, form), plan, forms, attempts)


# ------------------------------------------------------------------ writes (study_plans)

def upsert_plan(db: Session, user_id: str, course_id: uuid.UUID, now: datetime, **values) -> None:
    """INSERT ... ON CONFLICT (user, course) DO UPDATE of the given `study_plans` columns (no commit). An existing
    `diagnostic_offered_at` is kept (the first offer counts)."""
    table = StudyPlan.__table__
    if db.get_bind().dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert as dialect_insert
    else:
        from sqlalchemy.dialects.sqlite import insert as dialect_insert
    row = dict(user_id=user_id, course_id=course_id, created_at=now, updated_at=now, diagnostic_state="none")
    row.update(values)
    ins = dialect_insert(table).values(**row)
    set_ = {k: ins.excluded[k] for k in values}
    if "diagnostic_offered_at" in values:
        set_["diagnostic_offered_at"] = func.coalesce(table.c.diagnostic_offered_at, ins.excluded.diagnostic_offered_at)
    db.execute(ins.on_conflict_do_update(index_elements=[table.c.user_id, table.c.course_id], set_=set_))
    plan = db.identity_map.get(db.identity_key(StudyPlan, (user_id, course_id)))
    if plan is not None:
        db.expire(plan)  # a loaded row re-reads the upserted values


def mark_offered(db: Session, user_id: str, exam, view: SetView, now: datetime) -> None:
    """The first time an available diagnostic is shown to the student (onboarding funnel, C.10). Commits."""
    if not view.out.available or (view.plan is not None and view.plan.diagnostic_offered_at is not None):
        return
    upsert_plan(db, user_id, exam.id, now, diagnostic_offered_at=now, diagnostic_form=view.out.form,
                diagnostic_state=view.out.state)
    db.commit()


def require_student(ctx, exam) -> None:
    if ctx.role_for(exam.id) not in STUDENT_ROLES:
        raise Forbidden("The diagnostic is taken by students", code="forbidden")


def _retake_form(db: Session, user_id: str, exam, view: SetView) -> Optional[int]:
    """The lowest complete form the student has not taken, newer than every taken one, when D3 allows a retake."""
    taken = {f for f, parts in view.forms.items() if any(b.id in view.attempts for b in parts.values())}
    fresh = sorted(f for f, parts in view.forms.items()
                   if plan_svc._complete(parts, view.profile) and f not in taken and (not taken or f > max(taken)))
    if not fresh:
        return None
    if not plan_svc.read_plan(db, exam, user_id).diagnostic.retake_allowed:
        return None
    return fresh[0]


def start(db: Session, ctx, exam, *, now: datetime, ip_hash: Optional[str] = None) -> sch.DiagnosticStartOut:
    """Resume the open block, else start the next block of the form (one call per block: continuous flow).
    409 `diagnostic_missing` (no form to take), 409 `diagnostic_done` (every block finished and no retake: never the
    same form twice). The engine's rules apply as for any attempt (`allowed_attempts = 1`, the start rate limit)."""
    from app.lms.attempts import engine
    from app.lms.attempts.schemas import StartIn

    require_student(ctx, exam)
    user_id = ctx.user.id
    view = read_set(db, user_id, exam)
    if not view.out.available:
        raise Conflict("This course has no diagnostic to take", code="diagnostic_missing")
    outs = view.out.blocks
    target = next((o for o in outs if o.status == "in_progress"), None) or next(
        (o for o in outs if o.status == "not_started"), None)
    if target is None:
        form = _retake_form(db, user_id, exam, view)
        if form is None:
            raise Conflict("Every block of the diagnostic is finished", code="diagnostic_done",
                           details={"form": view.out.form})
        view = read_set(db, user_id, exam, form=form)
        outs = view.out.blocks
        target = outs[0]
    resumed = target.status == "in_progress"
    state, created = engine.start_attempt(db, ctx, exam, target.assessment_id, StartIn(), now=now, ip_hash=ip_hash,
                                          diagnostic=True)
    upsert_plan(db, user_id, exam.id, now, diagnostic_offered_at=now, diagnostic_form=view.out.form,
                diagnostic_state=view.out.state)
    db.commit()
    log.info("diag_block", extra={"event": "diag_block", "part": target.part, "block_no": target.block_no,
                                  "form": view.out.form, "outcome": "resumed" if resumed else "started"})
    after = next((o for o in outs[target.block_no:] if o.status != "done"), None)
    left = [o for o in outs if o.status != "done"]
    return sch.DiagnosticStartOut(
        attempt=state, created=created, form=view.out.form, part=target.part, block_no=target.block_no,
        blocks_total=len(outs), items=target.items, minutes=target.minutes, minutes_source=target.minutes_source,
        next=after, remaining_blocks=len(left), remaining_minutes=sum(o.minutes or 0 for o in left))


def skip(db: Session, ctx, exam, *, now: datetime) -> sch.DiagnosticSetOut:
    """«Пропустить»: `diagnostic_skipped_at = now`; the state stays derived (a set with a finished block stays
    `partial`)."""
    require_student(ctx, exam)
    user_id = ctx.user.id
    view = read_set(db, user_id, exam)
    state = view.out.state if view.out.state in ("partial", "done") else "skipped"
    upsert_plan(db, user_id, exam.id, now, diagnostic_offered_at=now, diagnostic_skipped_at=now,
                diagnostic_form=view.out.form, diagnostic_state=state)
    db.commit()
    db.expire_all()
    return read_set(db, user_id, exam).out


__all__ = ["read_set", "start", "skip", "mark_offered", "upsert_plan", "published_blocks", "minutes_of",
           "profile_of", "SetView", "Block"]
