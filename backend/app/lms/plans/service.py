"""The study plan: estimates and plan refresh, the student's plan read and write, the staff read
(DIAGNOSTIC_ONBOARDING_DESIGN C.5, C.6, C.9; slice D3).

`refresh(db, user_id, exam)` is the one writer of `topic_estimates`, `study_plan_modules` and the derived columns of
`study_plans`. It runs on events only, inside the event's transaction (the caller commits):
- every final, non-preview attempt in the exam or one of its lesson courses (`on_attempt_final`, registered in
  `attempts.hooks.ATTEMPT_FINAL_HOOKS`, called by `run_scored_hooks` from `grading.finalize` and `grading.manual_score`:
  submit, lazy expiry, sweep, manual grading; diagnostic blocks, checks, tests, mocks and practice alike);
- a module that becomes completed (`on_module_done`, from `modules.evaluator.persist`);
- `PUT /courses/{exam}/plan` (forced).
Debounce: an event within `DEBOUNCE_S` of the plan's last write marks the plan stale (`built_at = NULL`) instead of
rebuilding; the next event after the window, or the student's next `GET /plan`, rebuilds it (`ensure_fresh`). So
nothing is lost and a burst of finalizes (a mock and its release, several lesson checks) costs one build.
Concurrency: the `study_plans` row is created with `INSERT .. ON CONFLICT DO NOTHING` and locked `FOR UPDATE` (a no-op on
SQLite) before anything is written; estimates and modules are upserts. Cost of a build: one GROUP BY over the
student's answers (bounded by one student) plus a fixed number of bounded reads (modules <= `MODULES_MAX`) and the
upserts. Events run only for users the diagnostic flag is on for (`gate.enabled`)."""
from __future__ import annotations

import logging
import math
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import Date, and_, case, cast, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.lms.analytics.scope import COUNTED_STATUSES, final_attempt
from app.lms.assessments.models import Assessment, AssessmentVersion
from app.lms.assessments.rules import preset_section_specs
from app.lms.assignments.models import Assignment
from app.lms.attempts.models import Attempt, AttemptItem
from app.lms.content.models import BankQuestion, QuestionVersion
from app.lms.core import clock
from app.lms.core.errors import NotFound, ValidationFailed
from app.lms.courses.lesson_courses import LESSON_COURSES_MAX, linked_where
from app.lms.courses.models import Course
from app.lms.enrollments.models import Enrollment
from app.lms.modules.models import CourseModule, CourseStage, ModuleItem, ModulePrerequisite, ModuleProgress
from app.lms.plans import build as build_mod
from app.lms.plans import estimate as est
from app.lms.plans import gate, ids, review
from app.lms.plans import schemas as sch
from app.lms.plans.models import StudyPlan, StudyPlanModule, TopicEstimate
from app.lms.progress import service as progress
from app.lms.statistics.models import AssessmentVersionStats
from app.lms.taxonomy.base import ExamProfile
from app.lms.taxonomy.models import ModuleItemTopic, ModuleTopic, TaxonomyTopic
from app.lms.taxonomy.resolver import template_profile
from app.lms.taxonomy.topics import weight_for

log = logging.getLogger("app.lms.plans")

_SP = StudyPlan.__table__
_FINAL = tuple(COUNTED_STATUSES)


# ------------------------------------------------------------------ small helpers

def _insert(db: Session):
    return pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert


def _utc(v: Optional[datetime]) -> Optional[datetime]:
    if v is None:
        return None
    return v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v


def _today(now: datetime) -> date:
    return now.astimezone(progress.BISHKEK).date()


def _as_date(v) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v)[:10])


def _day(db: Session, col):
    """The answer's calendar day in Bishkek, the same calendar as `_today` (UTC+6, no DST): a UTC day made the age
    weight count a same-day answer as one day old between 00:00 and 06:00 Bishkek time."""
    if db.get_bind().dialect.name == "postgresql":
        return cast(func.timezone("Asia/Bishkek", col), Date)
    return func.date(col, "+6 hours")


def _dec(x: float, places: int, cap: float):
    return round(min(max(float(x), 0.0), cap), places)


def exam_profile(exam: Optional[Course]) -> Optional[ExamProfile]:
    """The profile of an exam course (its own template); None for any other course."""
    if exam is None or exam.template_key is None or exam.deleted_at is not None:
        return None
    return template_profile(exam)


def exam_of(db: Session, course_id) -> Optional[Course]:
    """The exam course whose plan an event in `course_id` feeds: the course itself (an exam course with a profile) or
    the exam a lesson course is linked to. At most two `db.get` (identity map)."""
    course = db.get(Course, course_id)
    if course is None:
        return None
    if course.template_key is not None:
        return course if exam_profile(course) is not None else None
    if course.exam_course_id is None:
        return None
    exam = db.get(Course, course.exam_course_id)
    return exam if exam_profile(exam) is not None else None


def scope_courses(db: Session, exam: Course, user_id: str) -> list:
    """[exam id, lesson course ids...]: the exam and its live, published lesson courses the student is an active
    student of (the «Путь» order: published_at, id; at most `LESSON_COURSES_MAX`)."""
    rows = db.execute(
        select(Course.id)
        .join(Enrollment, and_(Enrollment.course_id == Course.id, Enrollment.user_id == user_id,
                               Enrollment.role == "student", Enrollment.state == "active"))
        .where(*linked_where(Course, exam.id))
        .order_by(Course.published_at.asc(), Course.id).limit(LESSON_COURSES_MAX)).scalars().all()
    return [exam.id] + [c for c in rows if c != exam.id]


# ------------------------------------------------------------------ the plan row

def _lock_plan(db: Session, user_id: str, exam_id, now: datetime) -> tuple[dict, bool]:
    """(the locked `study_plans` row as a mapping, created now)."""
    res = db.execute(_insert(db)(_SP).values(user_id=user_id, course_id=exam_id, diagnostic_state="none",
                                             created_at=now, updated_at=now)
                     .on_conflict_do_nothing(index_elements=["user_id", "course_id"]))
    created = (res.rowcount or 0) == 1
    row = db.execute(select(_SP).where(_SP.c.user_id == user_id, _SP.c.course_id == exam_id)
                     .with_for_update()).mappings().one()
    return dict(row), created


# ------------------------------------------------------------------ evidence

def review_ids(db: Session, assessment_ids: list, mock_preset: Optional[str]) -> set:
    """The ids among `assessment_ids` that are module reviews (`plans.review.review_sql`: held by a live module item
    on its own row, long enough); one statement, none for an empty list."""
    if not assessment_ids:
        return set()
    return set(db.execute(
        select(Assessment.id).select_from(ModuleItem)
        .join(Assignment, Assignment.id == ModuleItem.assignment_id)
        .join(Assessment, Assessment.id == Assignment.assessment_id)
        .where(Assessment.id.in_(assessment_ids), ModuleItem.deleted_at.is_(None),
               review.review_sql(ModuleItem, Assessment, mock_preset))).scalars())


def _evidence(db: Session, user_id: str, course_ids: list, visible: dict, profile: ExamProfile,
              now: datetime) -> list[est.Evidence]:
    """One GROUP BY over the student's graded answers of topic-linked questions (C.5)."""
    if not visible:
        return []
    reviews = review_ids(db, [aid for aid, a in visible.items() if a.placement == "lesson"], profile.mock_preset)
    source = {aid: est.source_of(placement=a.placement, preset=a.preset, is_practice=bool(a.is_practice),
                                 mock_preset=profile.mock_preset, review=aid in reviews)
              for aid, a in visible.items()}
    progress._prefer_item_index(db)
    i, qv, bq, a = AttemptItem, QuestionVersion, BankQuestion, Attempt.__table__
    day = _day(db, i.answered_at)
    rows = db.execute(
        select(a.c.assessment_id, bq.topic_id, day, func.sum(progress._weight(i)), func.count(),
               func.max(i.answered_at))
        .select_from(a).join(i, i.attempt_id == a.c.id).join(qv, qv.id == i.question_version_id)
        .join(bq, bq.id == qv.question_id)
        .where(a.c.user_id == user_id, progress._in_courses(a.c.course_id, course_ids), final_attempt(a),
               a.c.assessment_id.in_(list(visible)), progress._answer(i), i.correctness != "pending",
               bq.topic_id.is_not(None), i.answered_at >= now - timedelta(days=ids.MAX_AGE_DAYS + 1))
        .group_by(a.c.assessment_id, bq.topic_id, day)).all()
    return [est.Evidence(topic_id=tid, source=source[aid], day=_as_date(d), value=float(v or 0), n=int(n or 0),
                         last_at=_utc(last)) for aid, tid, d, v, n, last in rows]


def _profile_topics(db: Session, profile: ExamProfile) -> dict:
    return {t.id: t for t in db.execute(select(TaxonomyTopic).where(TaxonomyTopic.profile_key == profile.key)
                                        .order_by(TaxonomyTopic.position, TaxonomyTopic.id)).scalars()}


# ------------------------------------------------------------------ modules

def _modules(db: Session, course_ids: list, live_topics: set, profile: ExamProfile, user_id: str,
             exam_id) -> list[build_mod.ModuleIn]:
    rank = {c: k for k, c in enumerate(course_ids)}
    rows = db.execute(
        select(CourseModule.id, CourseModule.course_id, CourseModule.position, CourseModule.stage_id,
               CourseStage.position, CourseModule.access_tier)
        .outerjoin(CourseStage, CourseStage.id == CourseModule.stage_id)
        .where(CourseModule.course_id.in_(course_ids), CourseModule.deleted_at.is_(None),
               CourseModule.published.is_(True))
        .order_by(CourseModule.course_id, CourseModule.position, CourseModule.id).limit(ids.MODULES_MAX)).all()
    if not rows:
        return []
    big = 10 ** 6
    key = {r[0]: (rank[r[1]], r[4] if r[4] is not None else big, r[2], str(r[0])) for r in rows}
    order = {mid: k for k, mid in enumerate(sorted(key, key=lambda m: key[m]))}
    mods = {r[0]: build_mod.ModuleIn(
        id=r[0], course_id=r[1], group=(rank[r[1]], r[4] if r[4] is not None else big, str(r[3] or "")),
        index=order[r[0]], topics=[], paid=r[5] == "paid") for r in rows}
    mids = list(mods)
    for mid, tid in db.execute(select(ModuleTopic.module_id, ModuleTopic.topic_id)
                               .where(ModuleTopic.module_id.in_(mids), ModuleTopic.role == "primary")
                               .order_by(ModuleTopic.module_id, ModuleTopic.topic_id)):
        if tid in live_topics:
            mods[mid].topics.append(tid)
    for mid, pre in db.execute(select(ModulePrerequisite.module_id, ModulePrerequisite.prerequisite_module_id)
                               .where(ModulePrerequisite.module_id.in_(mids))):
        mods[mid].prereqs.add(pre)
    items = db.execute(
        select(ModuleItem.module_id, ModuleItem.kind, ModuleItem.duration_s, ModuleItem.lesson_item_id,
               Assessment.placement, Assessment.is_practice, Assessment.preset, Assessment.status,
               AssessmentVersion.item_count)
        .outerjoin(Assignment, Assignment.id == ModuleItem.assignment_id)
        .outerjoin(Assessment, and_(Assessment.id == Assignment.assessment_id, Assessment.deleted_at.is_(None)))
        .outerjoin(AssessmentVersion, AssessmentVersion.id == Assessment.published_version_id)
        .where(ModuleItem.module_id.in_(mids), ModuleItem.deleted_at.is_(None), ModuleItem.published.is_(True))
    ).all()
    seconds: dict = {}
    for mid, kind, dur, lesson_item, placement, practice, preset, status, questions in items:
        if kind == "page":
            seconds[mid] = seconds.get(mid, 0) + (dur or ids.LESSON_MINUTES_DEFAULT * 60)
        elif kind == "video" and lesson_item is None:
            seconds[mid] = seconds.get(mid, 0) + (dur or 0)
        elif kind in ("url", "file"):
            seconds[mid] = seconds.get(mid, 0) + (dur or 0)
        elif review.is_review(kind=kind, placement=placement, is_practice=practice, status=status, preset=preset,
                              lesson_item_id=lesson_item, questions=questions, mock_preset=profile.mock_preset):
            mods[mid].has_review = True  # one-course-per-exam: tests placement, or a lesson quiz on its own row
    for mid, s in seconds.items():
        mods[mid].minutes = build_mod.minutes_of(s)
    for iid, tid, mid, pos in db.execute(
            select(ModuleItemTopic.item_id, ModuleItemTopic.topic_id, ModuleItem.module_id, ModuleItem.position)
            .join(ModuleItem, ModuleItem.id == ModuleItemTopic.item_id)
            .where(ModuleItem.module_id.in_(mids), ModuleItem.kind == "page", ModuleItem.deleted_at.is_(None),
                   ModuleItem.published.is_(True), ModuleItemTopic.role == "primary")
            .limit(ids.FIRST_ITEMS_MAX)):
        cur = mods[mid].first_items.get(tid)
        if cur is None or (pos, str(iid)) < (cur[0], str(cur[1])):
            mods[mid].first_items[tid] = (pos, iid)
    for mid, mark in db.execute(select(StudyPlanModule.module_id, StudyPlanModule.mark).where(
            StudyPlanModule.user_id == user_id, StudyPlanModule.course_id == exam_id,
            StudyPlanModule.overridden.is_(True), StudyPlanModule.module_id.in_(mids))):
        mods[mid].override = mark
    return list(mods.values())


def _mock_minutes(profile: ExamProfile) -> int:
    return sum(s for _k, s in preset_section_specs(profile.mock_preset)) // 60 if profile.mock_preset else 0


# ------------------------------------------------------------------ the diagnostic (blocks, state)

class _Block:
    __slots__ = ("id", "form", "part", "items", "version_id")

    def __init__(self, id_, form, part, items, version_id):
        self.id, self.form, self.part, self.items, self.version_id = id_, form, part, int(items or 0), version_id


def diagnostic_blocks(db: Session, exam: Course) -> list[_Block]:
    """The published, live diagnostic blocks of the exam (one statement)."""
    return [_Block(*r) for r in db.execute(
        select(Assessment.id, Assessment.diagnostic_form, Assessment.diagnostic_part, AssessmentVersion.item_count,
               Assessment.published_version_id)
        .join(AssessmentVersion, AssessmentVersion.id == Assessment.published_version_id)
        .where(Assessment.course_id == exam.id, Assessment.placement == "diagnostic",
               Assessment.deleted_at.is_(None), Assessment.status == "published")
        .order_by(Assessment.diagnostic_form, Assessment.diagnostic_part))]


def _block_attempts(db: Session, user_id: str, block_ids: list) -> dict:
    """{assessment id: (attempt id, status, started_at, submitted_at)} of the student's latest attempt per block."""
    if not block_ids:
        return {}
    out: dict = {}
    for aid, att, status, started, submitted in db.execute(
            select(Attempt.assessment_id, Attempt.id, Attempt.status, Attempt.started_at, Attempt.submitted_at)
            .where(Attempt.user_id == user_id, Attempt.assessment_id.in_(block_ids), Attempt.is_preview.is_(False),
                   Attempt.status.in_(("in_progress",) + _FINAL + ("submitted",)))
            .order_by(Attempt.started_at, Attempt.id)):
        out[aid] = (att, status, _utc(started), _utc(submitted))
    return out


def _forms(blocks: list[_Block], profile: ExamProfile) -> dict:
    forms: dict = {}
    for b in blocks:
        forms.setdefault(b.form, {})[b.part] = b
    return forms


def _complete(parts: dict, profile: ExamProfile) -> bool:
    return all(k in parts for k in profile.part_keys)


def _current_form(forms: dict, attempts: dict, profile: ExamProfile) -> Optional[int]:
    taken = [f for f, parts in forms.items() if any(b.id in attempts for b in parts.values())]
    if taken:
        return max(taken)
    complete = sorted(f for f, parts in forms.items() if _complete(parts, profile))
    return complete[0] if complete else None


def _state(forms: dict, attempts: dict, form: Optional[int], skipped: bool, profile: ExamProfile) -> str:
    parts = forms.get(form) or {}
    final = [b for b in parts.values() if b.id in attempts and attempts[b.id][1] in _FINAL]
    if final and len(final) == len(parts):
        return "done"
    if final:
        return "partial"
    return "skipped" if skipped else "none"


# ------------------------------------------------------------------ writes

def _write_estimates(db: Session, user_id: str, exam_id, estimates: dict, now: datetime) -> None:
    t = TopicEstimate.__table__
    rows = [dict(user_id=user_id, course_id=exam_id, topic_id=tid, w_correct=_dec(e.w_correct, 3, 99999),
                 w_total=_dec(e.w_total, 3, 99999), n_answers=e.n_answers, n_diag=e.n_diag, n_ext=e.n_ext,
                 p=_dec(e.p, 4, 1), lo=_dec(e.lo, 4, 1), hi=_dec(e.hi, 4, 1), band=e.band,
                 last_answer_at=e.last_answer_at, updated_at=now)
            for tid, e in sorted(estimates.items(), key=lambda kv: str(kv[0]))]
    if rows:
        stmt = _insert(db)(t).values(rows)
        cols = ("w_correct", "w_total", "n_answers", "n_diag", "n_ext", "p", "lo", "hi", "band", "last_answer_at",
                "updated_at")
        db.execute(stmt.on_conflict_do_update(index_elements=["user_id", "course_id", "topic_id"],
                                              set_={c: stmt.excluded[c] for c in cols}))
    gone = delete(t).where(t.c.user_id == user_id, t.c.course_id == exam_id)
    if rows:
        gone = gone.where(t.c.topic_id.not_in([r["topic_id"] for r in rows]))
    db.execute(gone)


def _write_modules(db: Session, user_id: str, exam_id, plan: build_mod.PlanResult, now: datetime) -> None:
    t = StudyPlanModule.__table__
    rows = [dict(user_id=user_id, course_id=exam_id, module_id=m.module_id, lesson_course_id=m.course_id,
                 mark=m.mark, position=m.position, reason=m.reason, overridden=m.overridden, updated_at=now)
            for m in plan.modules]
    if rows:
        stmt = _insert(db)(t).values(rows)
        cols = ("lesson_course_id", "mark", "position", "reason", "overridden", "updated_at")
        db.execute(stmt.on_conflict_do_update(index_elements=["user_id", "course_id", "module_id"],
                                              set_={c: stmt.excluded[c] for c in cols}))
    gone = delete(t).where(t.c.user_id == user_id, t.c.course_id == exam_id)
    if rows:
        gone = gone.where(t.c.module_id.not_in([r["module_id"] for r in rows]))
    db.execute(gone)


# ------------------------------------------------------------------ refresh

def refresh(db: Session, user_id: str, exam: Course, *, now: Optional[datetime] = None, force: bool = False) -> bool:
    """Rebuild the student's estimates and plan for `exam` (idempotent; the caller commits). Returns True when it
    built, False when debounced (the plan is then marked stale) or `exam` has no profile."""
    profile = exam_profile(exam)
    if profile is None:
        return False
    now = now or clock.now()
    plan, created = _lock_plan(db, user_id, exam.id, now)
    last = _utc(plan["updated_at"])
    if not force and not created and last is not None and now - last < timedelta(seconds=ids.DEBOUNCE_S):
        if plan["built_at"] is not None:
            db.execute(update(_SP).where(_SP.c.user_id == user_id, _SP.c.course_id == exam.id)
                       .values(built_at=None, updated_at=plan["updated_at"]))
        return False
    _build(db, plan, exam, profile, user_id, now)
    return True


def _build(db: Session, plan: dict, exam: Course, profile: ExamProfile, user_id: str, now: datetime) -> None:
    course_ids = scope_courses(db, exam, user_id)
    visible = progress.visible_assessments_in(db, course_ids, user_id, now, include_diagnostic=True)  # D2
    topics = _profile_topics(db, profile)
    estimates = {t: e for t, e in est.aggregate(_evidence(db, user_id, course_ids, visible, profile, now),
                                                _today(now)).items() if t in topics}
    live = {tid for tid, t in topics.items() if t.archived_at is None}
    archived_used = sorted(str(t) for t in estimates if t not in live)
    if archived_used:
        log.info("plan_topic_archived", extra={"course_id": str(exam.id), "topics": archived_used})
    modules = _modules(db, course_ids, live, profile, user_id, exam.id)
    weights = {tid: weight_for(t.weight, exam.default_language) for tid, t in topics.items()}
    result = build_mod.build_plan(modules, {t: e for t, e in estimates.items() if t in live}, weights,
                                  today=_today(now), exam_date=plan["exam_date"],
                                  weekly_minutes=plan["weekly_minutes"], mock_minutes=_mock_minutes(profile))
    _write_estimates(db, user_id, exam.id, estimates, now)
    _write_modules(db, user_id, exam.id, result, now)
    blocks = diagnostic_blocks(db, exam) if profile.diagnostic is not None else []
    attempts = _block_attempts(db, user_id, [b.id for b in blocks])
    forms = _forms(blocks, profile)
    form = _current_form(forms, attempts, profile)
    state = _state(forms, attempts, form, plan["diagnostic_skipped_at"] is not None, profile)
    db.execute(update(_SP).where(_SP.c.user_id == user_id, _SP.c.course_id == exam.id).values(
        built_at=now, updated_at=now, fits=result.fits, needed_minutes=result.needed_minutes,
        available_minutes=result.available_minutes, diagnostic_state=state, diagnostic_form=form))


def _safe_refresh(db: Session, user_id: str, exam: Course, *, source: str) -> None:
    """An event never fails because of the plan: its own savepoint, logged."""
    try:
        with db.begin_nested():
            refresh(db, user_id, exam)
    except Exception:  # noqa: BLE001 - the plan is derived data; the rebuild script repairs it
        log.exception("plan_refresh_failed", extra={"course_id": str(exam.id), "source": source})


def ensure_fresh(db: Session, user_id: str, exam: Course) -> bool:
    """Build a missing or stale plan (the student's `GET /plan`); True when it wrote (the caller commits)."""
    row = db.execute(select(_SP.c.built_at).where(_SP.c.user_id == user_id, _SP.c.course_id == exam.id)).first()
    if row is not None and row[0] is not None:
        return False
    return refresh(db, user_id, exam, force=True)


# ------------------------------------------------------------------ event hooks

def on_attempt_final(db: Session, attempt: Attempt) -> None:
    """`ATTEMPT_FINAL_HOOKS`: every final, non-preview attempt (diagnostic, check, test, mock, practice)."""
    if attempt.is_preview or attempt.status not in _FINAL:
        return
    if gate.env_mode() == "off":  # the kill switch: no statement
        return
    exam = exam_of(db, attempt.course_id)
    if exam is None or not gate.enabled(db, attempt.user_id):
        return
    _safe_refresh(db, attempt.user_id, exam, source="attempt")


def on_module_done(db: Session, enrollment_id, course_id) -> None:
    """`modules.evaluator.persist`: a module of a student's enrolment became completed."""
    if gate.env_mode() == "off":  # the kill switch: no statement
        return
    exam = exam_of(db, course_id)
    if exam is None:
        return
    row = db.execute(select(Enrollment.user_id, Enrollment.role).where(Enrollment.id == enrollment_id)).first()
    if row is None or row[1] != "student" or not gate.enabled(db, row[0]):
        return
    _safe_refresh(db, row[0], exam, source="module")


def register_hooks() -> None:
    from app.lms.attempts.hooks import ATTEMPT_FINAL_HOOKS

    if on_attempt_final not in ATTEMPT_FINAL_HOOKS:
        ATTEMPT_FINAL_HOOKS.append(on_attempt_final)


# ------------------------------------------------------------------ reads

def _minutes_of_block(b: _Block, medians: dict, profile: ExamProfile) -> tuple[Optional[int], str]:
    sec, counted = medians.get(b.version_id, (None, 0))
    if sec and (counted or 0) >= ids.DIAG_MEASURED_MIN_ATTEMPTS:
        return max(2, math.ceil(sec / 60)), "measured"
    return (profile.diagnostic.minutes(b.part, b.items) if profile.diagnostic else None), "estimate"


def _block_counts(db: Session, attempt_ids: list) -> dict:
    """{attempt id: (answered, correct)} (one statement)."""
    if not attempt_ids:
        return {}
    i = AttemptItem
    answered = case((and_(i.answered_at.is_not(None), or_(i.correctness.is_(None), i.correctness != "unanswered")),
                     1), else_=0)
    return {aid: (int(n or 0), float(c or 0)) for aid, n, c in db.execute(
        select(i.attempt_id, func.sum(answered), func.sum(progress._weight(i)))
        .where(i.attempt_id.in_(attempt_ids)).group_by(i.attempt_id))}


def _plan_done_share(db: Session, user_id: str, module_ids: list) -> float:
    if not module_ids:
        return 0.0
    done = db.scalar(select(func.count(func.distinct(ModuleProgress.module_id)))
                     .join(Enrollment, Enrollment.id == ModuleProgress.enrollment_id)
                     .where(Enrollment.user_id == user_id, ModuleProgress.module_id.in_(module_ids),
                            ModuleProgress.state == "completed")) or 0
    return done / len(module_ids)


def _diagnostic_out(db: Session, exam: Course, profile: ExamProfile, user_id: str, plan: Optional[dict],
                    plan_modules: list, now: datetime) -> tuple[sch.PlanDiagnosticOut, dict]:
    """(the diagnostic part of PlanOut, {part: PartDiagOut} of the current form)."""
    if profile.diagnostic is None:
        return sch.PlanDiagnosticOut(state="none"), {}
    blocks = diagnostic_blocks(db, exam)
    attempts = _block_attempts(db, user_id, [b.id for b in blocks])
    forms = _forms(blocks, profile)
    form = _current_form(forms, attempts, profile)
    skipped = bool(plan and plan.get("diagnostic_skipped_at"))
    state = _state(forms, attempts, form, skipped, profile)
    medians = {}
    vids = [b.version_id for b in blocks if b.version_id is not None and b.form == form]
    if vids:
        medians = {vid: (s, n) for vid, s, n in db.execute(
            select(AssessmentVersionStats.assessment_version_id, AssessmentVersionStats.median_seconds,
                   AssessmentVersionStats.attempts_counted)
            .where(AssessmentVersionStats.assessment_version_id.in_(vids)))}
    parts = forms.get(form) or {}
    counts = _block_counts(db, [attempts[b.id][0] for b in parts.values() if b.id in attempts])
    out_blocks, part_diag, remaining, next_part = [], {}, 0, None
    for key in profile.part_keys:
        b = parts.get(key)
        if b is None:
            continue
        minutes, source = _minutes_of_block(b, medians, profile)
        att = attempts.get(b.id)
        status = "not_started" if att is None else ("in_progress" if att[1] == "in_progress" else "done")
        answered, correct = counts.get(att[0], (0, 0.0)) if att else (0, 0.0)
        out_blocks.append(sch.PlanBlockOut(
            part=key, assessment_id=b.id, attempt_id=att[0] if att else None, items=b.items, minutes=minutes,
            minutes_source=source, status=status, answered=answered,
            correct=correct if status == "done" else None))
        part_diag[key] = sch.PartDiagOut(correct=correct if status == "done" else 0.0,
                                         answered=answered if status == "done" else 0, planned=b.items)
        if status != "done":
            remaining += minutes or 0
            if next_part is None:
                next_part = key
    retake = False
    complete = sorted(f for f, p in forms.items() if _complete(p, profile))
    taken = {f for f, p in forms.items() if any(b.id in attempts for b in p.values())}
    if state == "done" and len(complete) >= 2 and any(f not in taken and f > max(taken) for f in complete):
        last = max((a[3] for a in attempts.values() if a[3] is not None), default=None)
        if last is not None and now - last >= timedelta(days=ids.DIAG_RETAKE_DAYS):
            retake = True
        else:
            active = [m.module_id for m in plan_modules if m.mark not in ("known", "optional")]
            retake = _plan_done_share(db, user_id, active) >= ids.DIAG_RETAKE_PLAN_DONE
    return sch.PlanDiagnosticOut(state=state, form=form, blocks=out_blocks,
                                 next_part=next_part if state != "done" else None,
                                 remaining_minutes=remaining if state != "done" else 0,
                                 retake_allowed=retake), part_diag


def _title(title: Optional[dict], key: str, language: Optional[str]) -> str:
    title = title or {}
    return next((title[k] for k in (language, "ru", "ky", "en") if k and title.get(k)), key)


def _pro_locked(db: Session, modules: list, user_id: str) -> int:
    paid = [m for m in modules if (m.reason or {}).get("paid") and m.mark not in ("known", "optional")]
    if not paid:
        return 0
    from app.lms.access import service as access

    locked = 0
    by_course: dict = {}
    for m in paid:
        by_course.setdefault(m.course_id, []).append(m)
    for cid, ms in by_course.items():
        course = db.get(Course, cid)
        if course is not None and access.course_gate(db, course, user_id).gated:
            locked += len(ms)
    return locked


def read_plan(db: Session, exam: Course, user_id: str, *, language: Optional[str] = None,
              now: Optional[datetime] = None) -> sch.PlanOut:
    """The stored plan (no rebuild): header, modules, estimates over the profile's live topics, the diagnostic."""
    profile = exam_profile(exam)
    if profile is None:
        raise NotFound("Not available for this course", code="plan_not_available")
    now = now or clock.now()
    language = language or exam.default_language
    row = db.execute(select(_SP).where(_SP.c.user_id == user_id, _SP.c.course_id == exam.id)).mappings().first()
    plan = dict(row) if row is not None else None
    mods = [sch.PlanModuleOut(module_id=m.module_id, course_id=m.lesson_course_id, mark=m.mark, position=m.position,
                              reason=m.reason or {}, overridden=bool(m.overridden))
            for m in db.execute(select(StudyPlanModule).where(StudyPlanModule.user_id == user_id,
                                                              StudyPlanModule.course_id == exam.id)
                                .order_by(StudyPlanModule.position, StudyPlanModule.module_id)).scalars()]
    stored = {e.topic_id: e for e in db.execute(select(TopicEstimate).where(
        TopicEstimate.user_id == user_id, TopicEstimate.course_id == exam.id)).scalars()}
    topics = [t for t in _profile_topics(db, profile).values() if t.archived_at is None]
    topic_outs, per_part = [], {}
    for t in topics:
        e = stored.get(t.id)
        band = (e.band if e is not None and e.band else "unknown")
        p = float(e.p) if e is not None and e.p is not None else None
        topic_outs.append(sch.PlanTopicOut(topic_id=t.id, part=t.part_key, title=_title(t.title, t.key, language),
                                           band=band, lean=est.lean_of(band, p),
                                           n_answers=e.n_answers if e is not None else 0,
                                           dots=est.dots(e.n_answers if e is not None else 0)))
        if e is not None:
            per_part.setdefault(t.part_key, []).append(est.Estimate(
                w_correct=float(e.w_correct or 0), w_total=float(e.w_total or 0), n_answers=e.n_answers,
                n_diag=e.n_diag, n_ext=e.n_ext))
    diagnostic, part_diag = _diagnostic_out(db, exam, profile, user_id, plan, mods, now)
    part_outs = []
    for key in profile.part_keys:
        combined = est.combine(per_part.get(key, []))
        part_outs.append(sch.PlanPartOut(key=key, diag=part_diag.get(key), band=combined.band, lean=combined.lean))
    out = sch.PlanOut(course_id=exam.id, diagnostic=diagnostic, parts=part_outs, topics=topic_outs, modules=mods,
                      pro_locked_in_plan=_pro_locked(db, mods, user_id))
    if plan is not None:
        out.exam_date = plan["exam_date"]
        out.weekly_minutes = plan["weekly_minutes"]
        out.fits = plan["fits"]
        out.needed_minutes = plan["needed_minutes"]
        out.available_minutes = plan["available_minutes"]
        out.built_at = _utc(plan["built_at"])
        if plan["exam_date"] is not None:
            days_left = max(0, (plan["exam_date"] - _today(now)).days)
            out.weeks_left = days_left // 7
            out.focus_mocks = days_left < ids.FOCUS_DAYS
            out.weekly_minutes_assumed = plan["weekly_minutes"] is None
    return out


# ------------------------------------------------------------------ the student's write

def update_plan(db: Session, exam: Course, user_id: str, data: sch.PlanIn, *,
                now: Optional[datetime] = None) -> None:
    """`PUT /plan`: exam date (today or later; null clears), weekly minutes (30..2400; null clears), overrides of
    modules of the student's plan (`normal` restores a folded module, `known` folds one by hand). Forces a rebuild.
    The caller commits."""
    now = now or clock.now()
    fields = data.model_fields_set
    if "exam_date" in fields and data.exam_date is not None and data.exam_date < _today(now):
        raise ValidationFailed("The exam date is in the past", code="exam_date_past")
    ensure_fresh(db, user_id, exam)
    _lock_plan(db, user_id, exam.id, now)
    values = {}
    if "exam_date" in fields:
        values["exam_date"] = data.exam_date
    if "weekly_minutes" in fields:
        values["weekly_minutes"] = data.weekly_minutes
    if values:
        db.execute(update(_SP).where(_SP.c.user_id == user_id, _SP.c.course_id == exam.id).values(**values))
    if data.overrides:
        t = StudyPlanModule.__table__
        wanted = {o.module_id: o.mark for o in data.overrides}
        have = set(db.execute(select(t.c.module_id).where(t.c.user_id == user_id, t.c.course_id == exam.id,
                                                          t.c.module_id.in_(list(wanted)))).scalars())
        missing = [str(m) for m in wanted if m not in have]
        if missing:
            raise ValidationFailed("Module is not in the plan", code="module_not_in_plan",
                                   details={"module_ids": missing[:20]})
        for mid, mark in wanted.items():
            db.execute(update(t).where(t.c.user_id == user_id, t.c.course_id == exam.id, t.c.module_id == mid)
                       .values(mark=mark, overridden=True, updated_at=now))
    refresh(db, user_id, exam, now=now, force=True)


# ------------------------------------------------------------------ staff and admin

def require_student(db: Session, exam: Course, user_id: str) -> None:
    """404 unless `user_id` has a student enrolment in the exam course (active or not: the plan stays readable)."""
    found = db.execute(select(Enrollment.id).where(Enrollment.course_id == exam.id, Enrollment.user_id == user_id,
                                                   Enrollment.role == "student").limit(1)).first()
    if found is None:
        raise NotFound("Student not found", code="student_not_found")


def plan_pairs(db: Session, *, course_id=None, user_id: Optional[str] = None, limit: int = 1000) -> list:
    """(user id, exam course id) of the stored plans (the rebuild script), bounded."""
    stmt = select(_SP.c.user_id, _SP.c.course_id).order_by(_SP.c.course_id, _SP.c.user_id).limit(limit)
    if course_id is not None:
        stmt = stmt.where(_SP.c.course_id == course_id)
    if user_id is not None:
        stmt = stmt.where(_SP.c.user_id == user_id)
    return [tuple(r) for r in db.execute(stmt)]


__all__ = ["refresh", "ensure_fresh", "on_attempt_final", "on_module_done", "register_hooks", "read_plan",
           "update_plan", "require_student", "exam_of", "exam_profile", "scope_courses", "plan_pairs",
           "diagnostic_blocks"]
