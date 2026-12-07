"""«Прогресс»: `GET /courses/{exam}/progress` (docs/phases/EXAM_SPACE_DESIGN.md B.4, B.5, B.6 with the owner's answers
of 2026-12-07: Q4 the forecast label, Q5 no blended mastery, Q9 Повторение as a block of this tab).

Per part of the exam's profile, in the profile's order: the accuracy and lessons of «Сегодня» (one definition,
`space.answers_by_part` / `space._lessons_by_part`, over the exam and the caller's lesson courses of it), the part's
value in the last usable full mocks, the part's topics (rated first, weakest first) and the section practice set
«Тренировать» opens. Then the released mock history, the goal, the forecast and the open mistakes of all the exam's
courses.

Only the caller's own rows, scoped by user and course in every statement. A fixed number of statements whatever the
number of answers, attempts, modules or topics: the membership fallback, the course list, the visible assessments,
answers (2), topic titles (≤ 1), lessons (1), usable mocks (1), history (1), goal (1), practice sets (1), open mistakes (1); the scale is a
cached immutable read. The read writes only through `exam_membership.heal` (the logged fallback of `GET /space`).

G1 (COURSE_GENERALITY_AUDIT 7): parts, the mock preset and the scale come from the profile; no exam's keys here."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.lms.assessments.models import Assessment, AssessmentItem
from app.lms.core.errors import NotFound
from app.lms.courses.models import Course
from app.lms.enrollments import exam_membership
from app.lms.exam_prep import forecast as fc
from app.lms.exam_prep import schemas as prep_sch
from app.lms.exam_prep import space
from app.lms.exam_prep import space_schemas as sch
from app.lms.exam_prep.models import ExamGoal
from app.lms.exam_prep.service import PRACTICE_SCAN_MAX, _released_results, preset_scale
from app.lms.progress import service as progress
from app.lms.progress.service import TOPIC_MIN_GRADED
from app.lms.taxonomy import ExamProfile, template_profile
from app.models.user import User

MOCK_SECTIONS_MAX = 3  # B.5: the part's values in the last three usable mocks
PART_TOPICS_MAX = 5  # topics listed under a part (rated first, weakest first)


def part_topics(topics: dict, part: str, names: dict) -> list[sch.PartTopicOut]:
    """The topics of one part from `space.answers_by_part(..., with_topics=True)` (G2: a linked topic by its id, titled
    from `taxonomy_topics` in `names`; else the question's text): rated first (weakest first), then the rest (most
    answers first), at most `PART_TOPICS_MAX`."""
    rows = []
    for (key, (tid, text)), (correct, graded) in topics.items():
        if key != part:
            continue
        acc = round(correct / graded, 4) if graded else None
        title = names.get(tid, text) if tid is not None else text
        rows.append(sch.PartTopicOut(topic=str(title or ""), topic_id=tid, correct=round(correct, 2), graded=graded,
                                     accuracy=acc, rated=graded >= TOPIC_MIN_GRADED))
    rows.sort(key=lambda t: (not t.rated, (t.accuracy or 0.0) if t.rated else 0.0, -t.graded, t.topic))
    return rows[:PART_TOPICS_MAX]


def section_practices(db: Session, exam: Course, keys: tuple[str, ...]) -> dict:
    """part key -> the first published practice set whose every block draws from that section (the rule of
    `service._section_practice`, all parts in one statement)."""
    rows = db.execute(
        select(AssessmentItem.assessment_id, AssessmentItem.pick_filter)
        .join(Assessment, Assessment.id == AssessmentItem.assessment_id)
        .where(Assessment.course_id == exam.id, Assessment.is_practice.is_(True), Assessment.status == "published",
               Assessment.deleted_at.is_(None), Assessment.published_version_id.isnot(None),
               AssessmentItem.kind == "pick")
        .order_by(Assessment.position, Assessment.id, AssessmentItem.position).limit(PRACTICE_SCAN_MAX)
    ).all()
    sets: dict = {}
    for aid, flt in rows:
        sets.setdefault(aid, []).append((flt or {}).get("section"))
    out: dict = {}
    for aid, secs in sets.items():
        if secs and len(set(secs)) == 1 and secs[0] in keys:
            out.setdefault(secs[0], aid)
    return out


def _mock_history(usable: list, keys: tuple[str, ...]) -> dict:
    """part key -> the part's values in the newest `MOCK_SECTIONS_MAX` usable mocks, oldest first."""
    newest = list(reversed(usable[:MOCK_SECTIONS_MAX]))
    values = [(aid, at, space.section_values(result, secs)) for aid, _value, at, result, secs in newest]
    return {k: [sch.MockSectionOut(attempt_id=aid, at=at, value=v.get(k)) for aid, at, v in values] for k in keys}


def forecast_rules() -> sch.ForecastRulesOut:
    return sch.ForecastRulesOut(window_days=fc.WINDOW_DAYS, max_mocks=fc.MAX_MOCKS,
                                single_half_width=int(fc.SINGLE_HALF_WIDTH), min_half_width=int(fc.MIN_HALF_WIDTH))


def exam_progress(db: Session, exam: Course, user: User, *, now: datetime,
                  language: Optional[str] = None) -> sch.ExamProgressOut:
    """`language`: the reader's UI language for the topic titles (else the exam's default language)."""
    profile: Optional[ExamProfile] = template_profile(exam)
    if profile is None:  # an exam-prep template without a profile: no space (as `space.space`)
        raise NotFound("Not available for this course", code="exam_prep_not_available")
    uid = user.id
    exam_membership.heal(db, user, exam)  # the logged fallback; writes nothing in the normal case
    courses = [exam.id] + space.linked_courses(db, exam, uid)
    visible = progress.visible_assessments_in(db, courses, uid, now)
    accuracy, topics = space.answers_by_part(db, uid, courses, visible, now, profile, with_topics=True)
    base = space._parts(space._lessons_by_part(db, uid, courses, profile), accuracy, profile)
    usable = space.usable_mock_rows(db, exam, uid, now, profile)
    mocks = _mock_history(usable, profile.part_keys)
    practices = section_practices(db, exam, profile.part_keys)
    open_by_section = progress.count_open_by_section(db, uid, courses, list(visible)) if visible else {}
    names = progress.topic_names(db, [tid for (_k, (tid, _t)) in topics], language or exam.default_language)
    parts = [sch.ProgressPartOut(**p.model_dump(), mocks=mocks.get(p.key, []), topics=part_topics(topics, p.key, names),
                                 practice_assessment_id=practices.get(p.key),
                                 open_mistakes=open_by_section.get(p.key, 0)) for p in base]

    scores = [(value, at) for _aid, value, at, _r, _s in usable]
    band = space._forecast(db, scores, now, profile)
    results = _released_results(db, exam, uid, profile.mock_preset, now)
    history = [prep_sch.ScorePoint(attempt_id=r.id, assessment_id=r.assessment_id, title=r.title, at=r.submitted_at,
                                   value=r.display_value) for r in reversed(results)]
    target = db.execute(select(ExamGoal.target_score).where(ExamGoal.user_id == uid,
                                                            ExamGoal.course_id == exam.id)).scalar()
    lo, hi = preset_scale(db, profile.scale_preset)
    open_mistakes = sum(open_by_section.values())
    return sch.ExamProgressOut(
        exam_course_id=exam.id, parts=parts,
        forecast=sch.ForecastOut(low=band.low, high=band.high, based_on=band.based_on, newest_at=band.newest_at)
        if band else None,
        forecast_stale=band is None and fc.stale(scores, now), forecast_rules=forecast_rules(),
        history=history, goal=prep_sch.GoalOut(target_score=target, scale_min=lo, scale_max=hi),
        open_mistakes=open_mistakes)


__all__ = ["exam_progress", "part_topics", "section_practices", "MOCK_SECTIONS_MAX", "PART_TOPICS_MAX"]
