"""The diagnostic set of an exam course for one student (DIAGNOSTIC_ONBOARDING_DESIGN C.0, C.4, C.6, C.10; slice D2).

A set = the published live `placement = diagnostic` blocks of the exam course, one per profile part and form. A block is
an ordinary untimed attempt (`allowed_attempts = 1`, free navigation): start, autosave, submit and review are the
engine's. Continuous flow (owner 2026-12-07): `start` resumes the open block, else starts the next block in part order,
so the runner calls the same endpoint after every block and the student may stop between blocks and resume later.

Reads (`read_set`): 3 statements (blocks with their cached stats, the caller's block attempts, the plan row).
Writes: `study_plans` only (`diagnostic_form`, `diagnostic_state`, `diagnostic_offered_at`, `diagnostic_skipped_at`),
one upsert per event. Estimates and the plan itself are D3's (`BLOCK_SCORED_HOOKS` in `diagnostic.hooks`).

Form choice: the plan row's `diagnostic_form` when that form has published blocks (D3 sets the next form for a retake),
else the form of the caller's newest block attempt, else the lowest complete form. A form that lost a block stays open
to students who started it and is offered to nobody new (C.9)."""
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
from app.lms.attempts.models import Attempt
from app.lms.core.errors import Conflict, Forbidden
from app.lms.diagnostic import schemas as sch
from app.lms.plans.models import StudyPlan
from app.lms.statistics.models import AssessmentVersionStats
from app.lms.taxonomy.base import ExamProfile
from app.lms.taxonomy.resolver import template_profile

log = logging.getLogger("app.diagnostic")

PLACEMENT = "diagnostic"
MEASURED_MIN_ATTEMPTS = 50   # C.4: measured minutes once 50 students finished the block (its version)
MEASURED_MIN_MINUTES = 2
FINISHED = ("submitted", "needs_review", "graded")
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


def forms_of(blocks: list[Block], profile: ExamProfile) -> dict[int, list[Block]]:
    """{form: its blocks in the profile's part order} (parts outside the profile are ignored)."""
    order = {k: i for i, k in enumerate(profile.part_keys)}
    out: dict[int, list[Block]] = {}
    for b in blocks:
        if b.part in order:
            out.setdefault(b.form, []).append(b)
    for lst in out.values():
        lst.sort(key=lambda b: order[b.part])
    return dict(sorted(out.items()))


def complete_forms(forms: dict[int, list[Block]], profile: ExamProfile) -> list[int]:
    return [f for f, lst in forms.items() if {b.part for b in lst} >= set(profile.part_keys)]


def minutes_of(profile: ExamProfile, b: Block) -> tuple[Optional[int], str]:
    """Honest minutes of a block (C.4): the measured median working time once `MEASURED_MIN_ATTEMPTS` students
    finished it, else the profile's seconds per item x items."""
    if b.median_seconds is not None and b.counted >= MEASURED_MIN_ATTEMPTS:
        return max(MEASURED_MIN_MINUTES, math.ceil(b.median_seconds / 60)), "measured"
    return profile.diagnostic.minutes(b.part, b.items), "estimate"


def derive_state(statuses: list[str], skipped: bool) -> str:
    """none | skipped | partial | done from the form's block statuses (not_started | in_progress | done)."""
    if statuses and all(s == "done" for s in statuses):
        return "done"
    if any(s != "not_started" for s in statuses):
        return "partial"
    return "skipped" if skipped else "none"


def _attempts(db: Session, user_id: str, ids: list) -> list:
    """The caller's non-preview, non-void attempts of the blocks, oldest first (one statement)."""
    if not ids:
        return []
    return db.execute(
        select(Attempt.id, Attempt.assessment_id, Attempt.status, Attempt.started_at, Attempt.result)
        .where(Attempt.user_id == user_id, Attempt.assessment_id.in_(ids), Attempt.is_preview.is_(False),
               Attempt.status != "void")
        .order_by(Attempt.started_at, Attempt.id)).all()


def _counts(result: Optional[dict]) -> tuple[Optional[int], Optional[int]]:
    secs = (result or {}).get("sections") or []
    if not secs:
        return None, None
    return sum(int(s.get("answered") or 0) for s in secs), sum(int(s.get("correct") or 0) for s in secs)


@dataclass
class SetView:
    profile: Optional[ExamProfile]
    out: sch.DiagnosticSetOut
    blocks: list[Block] = field(default_factory=list)       # the chosen form's blocks, part order
    plan: Optional[StudyPlan] = None


def read_set(db: Session, user_id: str, exam) -> SetView:
    """The caller's view of the exam's diagnostic (3 statements; 0 for a course without a diagnostic)."""
    profile = profile_of(exam)
    if profile is None:
        return SetView(None, sch.DiagnosticSetOut())
    forms = forms_of(published_blocks(db, exam.id), profile)
    complete = complete_forms(forms, profile)
    every = [b for lst in forms.values() for b in lst]
    rows = _attempts(db, user_id, [b.id for b in every])
    plan = db.get(StudyPlan, (user_id, exam.id))
    form_of = {b.id: b.form for b in every}
    if plan is not None and plan.diagnostic_form in forms:
        form = plan.diagnostic_form
    elif rows:
        form = form_of[rows[-1].assessment_id]
    else:
        form = complete[0] if complete else None
    if form is None:
        return SetView(profile, sch.DiagnosticSetOut(forms=len(complete)), [], plan)
    blocks = forms[form]
    mine: dict = {}
    for r in rows:
        mine.setdefault(r.assessment_id, []).append(r)
    outs: list[sch.DiagnosticBlockOut] = []
    for no, b in enumerate(blocks, start=1):
        minutes, source = minutes_of(profile, b)
        own = mine.get(b.id, [])
        open_ = next((r for r in own if r.status == "in_progress"), None)
        done = next((r for r in reversed(own) if r.status in FINISHED), None)
        o = sch.DiagnosticBlockOut(part=b.part, block_no=no, assessment_id=b.id, items=b.items, minutes=minutes,
                                   minutes_source=source)
        if open_ is not None:
            o.status, o.attempt_id = "in_progress", open_.id
        elif done is not None:
            o.status, o.attempt_id = "done", done.id
            o.answered, o.correct = _counts(done.result)
        outs.append(o)
    started = any(o.status != "not_started" for o in outs)
    nxt = next((o for o in outs if o.status == "in_progress"), None) or next(
        (o for o in outs if o.status == "not_started"), None)
    left = [o for o in outs if o.status != "done"]
    skipped = plan is not None and plan.diagnostic_skipped_at is not None
    out = sch.DiagnosticSetOut(
        available=form in complete or started, state=derive_state([o.status for o in outs], skipped), form=form,
        forms=len(complete), blocks=outs, next_part=nxt.part if nxt else None, remaining_blocks=len(left),
        remaining_minutes=sum(o.minutes or 0 for o in left))
    return SetView(profile, out, blocks, plan)


# ------------------------------------------------------------------ writes (study_plans)

def upsert_plan(db: Session, user_id: str, course_id: uuid.UUID, now: datetime, *, keep_offered: bool = True,
                **values) -> None:
    """INSERT ... ON CONFLICT (user, course) DO UPDATE of the given `study_plans` columns (no commit). With
    `keep_offered` an existing `diagnostic_offered_at` is kept (the first offer counts)."""
    table = StudyPlan.__table__
    if db.get_bind().dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert as dialect_insert
    else:
        from sqlalchemy.dialects.sqlite import insert as dialect_insert
    row = dict(user_id=user_id, course_id=course_id, created_at=now, updated_at=now, diagnostic_state="none")
    row.update(values)
    ins = dialect_insert(table).values(**row)
    set_ = {k: ins.excluded[k] for k in values}
    if keep_offered and "diagnostic_offered_at" in values:
        set_["diagnostic_offered_at"] = func.coalesce(table.c.diagnostic_offered_at, ins.excluded.diagnostic_offered_at)
    set_["updated_at"] = ins.excluded.updated_at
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


def start(db: Session, ctx, exam, *, now: datetime, ip_hash: Optional[str] = None) -> sch.DiagnosticStartOut:
    """Resume the open block, else start the next block of the form (one call per block: continuous flow).
    409 `diagnostic_missing` (no form to take), 409 `diagnostic_done` (every block finished; no retake on the same
    form). The engine's rules apply as for any attempt (`allowed_attempts = 1`, the start rate limit)."""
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
        raise Conflict("Every block of the diagnostic is finished", code="diagnostic_done",
                       details={"form": view.out.form})
    resumed = target.status == "in_progress"
    state, created = engine.start_attempt(db, ctx, exam, target.assessment_id, StartIn(), now=now, ip_hash=ip_hash)
    statuses = [("in_progress" if o is target else o.status) for o in outs]
    skipped = view.plan is not None and view.plan.diagnostic_skipped_at is not None
    upsert_plan(db, user_id, exam.id, now, diagnostic_offered_at=now, diagnostic_form=view.out.form,
                diagnostic_state=derive_state(statuses, skipped))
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
    """«Пропустить»: `diagnostic_skipped_at = now`; the state stays derived (a started set stays `partial`)."""
    require_student(ctx, exam)
    user_id = ctx.user.id
    view = read_set(db, user_id, exam)
    statuses = [o.status for o in view.out.blocks]
    upsert_plan(db, user_id, exam.id, now, keep_offered=True, diagnostic_offered_at=now, diagnostic_skipped_at=now,
                diagnostic_form=view.out.form, diagnostic_state=derive_state(statuses, True))
    db.commit()
    db.expire_all()
    return read_set(db, user_id, exam).out


__all__ = ["read_set", "start", "skip", "mark_offered", "upsert_plan", "derive_state", "published_blocks",
           "forms_of", "complete_forms", "minutes_of", "profile_of", "SetView", "Block", "MEASURED_MIN_ATTEMPTS"]
