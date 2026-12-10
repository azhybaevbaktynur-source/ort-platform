"""Plan coverage of an exam course (DIAGNOSTIC_ONBOARDING_DESIGN C.3, C.10, C.11): the content checklist of the
studio and the input of the go-live gate. Counts and content ids only (no per-student row, no question text).

Scope: the exam course (its template resolves to a profile) and its live lesson courses (`exam_course_id`); one course
per exam (`lesson_courses.lesson_scope_ids`): the exam's own lessons and content links count as a lesson course's. One
statement per fact, about 13 in all, run only when staff or the admin gate ask:

- topics: the profile's live topics with this language's `weight`, `diag_items`, primary / secondary module and lesson
  links (published live modules and page items);
- modules without a primary topic (live, not the profile's neutral subject; drafts listed with `published = false`) and
  neutral (strategy / intro) modules that are marked primary anyway (allowed by the API, a content rule: reported);
- the diagnostic forms: published blocks per part, items per topic vs `diag_items`, items without `topic_id`;
- lessons without a video: published page items of the lesson courses with no published video attached
  (`lesson_item_id`);
- published full mocks (`profile.mock_preset`);
- leaks (C.8, two statements): the published diagnostic items whose text (stem + options, `taxonomy.topics.norm`, plus
  the image asset) also sits in a published, live, non-diagnostic assessment of these courses that students can reach
  (not in a live module, or in a published item of a published module); the offending assessments by id and title;
- the block funnel (C.10): attempts started / finished / open > 7 days per block (previews and test students left out),
  the measured median minutes, and the onboarding offered / skipped counts of `study_plans`;
- content links of the lesson courses (audit 2026-12 §1, `modules.content_links`, three aggregate statements): lesson
  checks not attached, module reviews in the lesson placement, videos not attached."""
from __future__ import annotations

import math
import uuid
from datetime import timedelta
from typing import Optional

from sqlalchemy import and_, case, exists, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.lms.assessments.models import Assessment, AssessmentItem
from app.lms.assignments.models import Assignment
from app.lms.attempts.models import Attempt
from app.lms.content.models import BankQuestion, QuestionVersion
from app.lms.content.types import get_type
from app.lms.core import clock
from app.lms.core.errors import NotFound
from app.lms.courses.lesson_courses import lesson_scope_ids
from app.lms.courses.models import Course
from app.lms.modules import content_links
from app.lms.modules.models import CourseModule, ModuleItem
from app.lms.modules.plan import subject_of
from app.lms.plans import schemas as sch
from app.lms.plans.models import StudyPlan
from app.lms.statistics.models import AssessmentVersionStats
from app.lms.taxonomy.base import ExamProfile
from app.lms.taxonomy.models import ModuleItemTopic, ModuleTopic, TaxonomyTopic
from app.lms.taxonomy.resolver import template_profile
from app.lms.taxonomy.topics import norm, weight_for
from app.models.user import User

ABANDONED_AFTER = timedelta(days=7)
LIST_MAX = 200
LEAK_LIST_MAX = 20
FINISHED = ("submitted", "needs_review", "graded")


def exam_profile(course: Course) -> ExamProfile:
    """The profile of an exam course (its own template); 404 for any other course."""
    profile = template_profile(course) if course is not None and course.template_key is not None else None
    if profile is None:
        raise NotFound("Plan coverage exists for exam courses only", code="not_found")
    return profile


def _lesson_course_ids(db: Session, exam: Course) -> list[uuid.UUID]:
    return list(db.execute(select(Course.id).where(Course.exam_course_id == exam.id, Course.template_key.is_(None),
                                                   Course.deleted_at.is_(None))
                           .order_by(Course.created_at, Course.id)).scalars())


def _has_links(row) -> bool:
    return bool(row.checks_unattached or row.reviews_in_lessons or row.videos_unattached)


def _topics(db: Session, profile: ExamProfile) -> list[TaxonomyTopic]:
    return list(db.execute(select(TaxonomyTopic).where(TaxonomyTopic.profile_key == profile.key,
                                                       TaxonomyTopic.archived_at.is_(None))
                           .order_by(TaxonomyTopic.position, TaxonomyTopic.id)).scalars())


def _modules(db: Session, profile: ExamProfile, course_ids: list, languages: dict) -> list[sch.CoverageModuleOut]:
    """Live modules of the courses with their primary / secondary counts (two statements)."""
    mods = db.execute(select(CourseModule.id, CourseModule.course_id, CourseModule.title, CourseModule.subject,
                             CourseModule.published)
                      .where(CourseModule.course_id.in_(course_ids), CourseModule.deleted_at.is_(None))
                      .order_by(CourseModule.course_id, CourseModule.position, CourseModule.id)).all()
    counts: dict = {}
    if mods:
        live = select(CourseModule.id).where(CourseModule.course_id.in_(course_ids), CourseModule.deleted_at.is_(None))
        for mid, role, n in db.execute(select(ModuleTopic.module_id, ModuleTopic.role, func.count())
                                       .where(ModuleTopic.module_id.in_(live))
                                       .group_by(ModuleTopic.module_id, ModuleTopic.role)):
            counts[(mid, role)] = n
    out = []
    for mid, cid, title, subject, published in mods:
        resolved, _src = subject_of(subject, title, languages.get(cid), profile=profile)
        out.append(sch.CoverageModuleOut(module_id=mid, course_id=cid, title=title or {}, published=bool(published),
                                         subject=resolved, primary=counts.get((mid, "primary"), 0),
                                         secondary=counts.get((mid, "secondary"), 0)))
    return out


def _topic_links(db: Session, course_ids: list) -> tuple[dict, dict]:
    """({(topic, role): (published, draft) live modules}, {(topic, role): (published, draft) live page items})
    (two statements). Published = the module (and item) published; draft = live but the module or the item is not."""
    def pair(rows) -> dict:
        return {(tid, role): (int(p or 0), int(n) - int(p or 0)) for tid, role, p, n in rows}

    mod_counts = pair(db.execute(
        select(ModuleTopic.topic_id, ModuleTopic.role, func.sum(case((CourseModule.published.is_(True), 1), else_=0)),
               func.count())
        .join(CourseModule, CourseModule.id == ModuleTopic.module_id)
        .where(CourseModule.course_id.in_(course_ids), CourseModule.deleted_at.is_(None))
        .group_by(ModuleTopic.topic_id, ModuleTopic.role)))
    item_counts = pair(db.execute(
        select(ModuleItemTopic.topic_id, ModuleItemTopic.role,
               func.sum(case((and_(CourseModule.published.is_(True), ModuleItem.published.is_(True)), 1), else_=0)),
               func.count())
        .join(ModuleItem, ModuleItem.id == ModuleItemTopic.item_id)
        .join(CourseModule, CourseModule.id == ModuleItem.module_id)
        .where(CourseModule.course_id.in_(course_ids), CourseModule.deleted_at.is_(None),
               ModuleItem.deleted_at.is_(None), ModuleItem.kind == "page")
        .group_by(ModuleItemTopic.topic_id, ModuleItemTopic.role)))
    return mod_counts, item_counts


def _blocks(db: Session, exam: Course) -> list[Assessment]:
    return list(db.execute(select(Assessment).where(Assessment.course_id == exam.id,
                                                    Assessment.placement == "diagnostic",
                                                    Assessment.deleted_at.is_(None))
                           .order_by(Assessment.diagnostic_form, Assessment.diagnostic_part)).scalars())


def _published(a: Assessment) -> bool:
    return a.status == "published" and a.published_version_id is not None


def _block_items(db: Session, ids: list) -> dict:
    """{(assessment id, topic id | None): question items} of the blocks (one statement)."""
    if not ids:
        return {}
    return {(aid, tid): n for aid, tid, n in db.execute(
        select(AssessmentItem.assessment_id, BankQuestion.topic_id, func.count())
        .join(BankQuestion, BankQuestion.id == AssessmentItem.question_id)
        .where(AssessmentItem.assessment_id.in_(ids), AssessmentItem.kind == "question")
        .group_by(AssessmentItem.assessment_id, BankQuestion.topic_id))}


def _attempt_funnel(db: Session, ids: list) -> dict:
    """{assessment id: (started, finished, abandoned)} over students' attempts (one statement)."""
    if not ids:
        return {}
    old = clock.now() - ABANDONED_AFTER
    rows = db.execute(
        select(Attempt.assessment_id, func.count(),
               func.sum(case((Attempt.status.in_(FINISHED), 1), else_=0)),
               func.sum(case((and_(Attempt.status == "in_progress", Attempt.started_at < old), 1), else_=0)))
        .join(User, User.id == Attempt.user_id)
        .where(Attempt.assessment_id.in_(ids), Attempt.is_preview.is_(False), User.is_test_student.is_(False))
        .group_by(Attempt.assessment_id))
    return {aid: (int(s or 0), int(f or 0), int(a or 0)) for aid, s, f, a in rows}


def _medians(db: Session, version_ids: list) -> dict:
    if not version_ids:
        return {}
    return {vid: (sec, n) for vid, sec, n in db.execute(
        select(AssessmentVersionStats.assessment_version_id, AssessmentVersionStats.median_seconds,
               AssessmentVersionStats.attempts_counted)
        .where(AssessmentVersionStats.assessment_version_id.in_(version_ids)))}


def _funnel(db: Session, exam: Course) -> sch.FunnelOut:
    offered, skipped = db.execute(select(func.count(StudyPlan.diagnostic_offered_at),
                                         func.count(StudyPlan.diagnostic_skipped_at))
                                  .where(StudyPlan.course_id == exam.id)).one()
    return sch.FunnelOut(offered=int(offered or 0), skipped=int(skipped or 0))


def _lessons(db: Session, lesson_ids: list) -> tuple[int, int, list[sch.LessonRefOut]]:
    """(published page items, ... without a published video attached, the first LIST_MAX of those)."""
    if not lesson_ids:
        return 0, 0, []
    video = aliased(ModuleItem)
    has_video = exists().where(video.lesson_item_id == ModuleItem.id, video.kind == "video",
                               video.deleted_at.is_(None), video.published.is_(True))
    base = (select(ModuleItem.id, ModuleItem.module_id, CourseModule.course_id)
            .join(CourseModule, CourseModule.id == ModuleItem.module_id)
            .where(CourseModule.course_id.in_(lesson_ids), CourseModule.deleted_at.is_(None),
                   CourseModule.published.is_(True), ModuleItem.deleted_at.is_(None), ModuleItem.published.is_(True),
                   ModuleItem.kind == "page"))
    rows =db.execute(base.add_columns(has_video.label("v"))
                      .order_by(CourseModule.course_id, CourseModule.position, ModuleItem.position)).all()
    total = len(rows)
    without = [r for r in rows if not r.v]
    return total, len(without), [sch.LessonRefOut(item_id=r[0], module_id=r[1], course_id=r[2])
                                 for r in without[:LIST_MAX]]


def _mocks(db: Session, exam: Course, profile: ExamProfile) -> int:
    if not profile.mock_preset:
        return 0
    return int(db.scalar(select(func.count()).select_from(Assessment).where(
        Assessment.course_id == exam.id, Assessment.preset == profile.mock_preset, Assessment.deleted_at.is_(None),
        Assessment.status == "published", Assessment.published_version_id.is_not(None),
        Assessment.placement == "tests", Assessment.is_practice.is_(False))) or 0)


def _text_key(qtype: str, stem: Optional[str], data, image) -> Optional[tuple]:
    """The matching form of a question's text: normalised stem, sorted normalised option texts, image asset id; None
    for a question with no text and no image (it can't be matched)."""
    try:
        options = get_type(qtype).search_strings(data or {})
    except Exception:  # an unknown type or odd data: the stem alone
        options = []
    opts = tuple(sorted(o for o in (norm(x) for x in options if isinstance(x, str)) if o))
    asset = image.get("asset_id") if isinstance(image, dict) else None
    text = norm(stem)
    if not text and not opts and not asset:
        return None
    return text, opts, str(asset) if asset else None


def _question_rows(*cols):
    return (select(*cols, QuestionVersion.type, QuestionVersion.stem, QuestionVersion.data, QuestionVersion.image)
            .select_from(AssessmentItem)
            .join(BankQuestion, BankQuestion.id == AssessmentItem.question_id)
            .join(QuestionVersion, QuestionVersion.id == BankQuestion.current_version_id)
            .where(AssessmentItem.kind == "question"))


def _leaks(db: Session, block_ids: list, course_ids: list) -> tuple[int, list[sch.LeakedAssessmentOut]]:
    """(diagnostic items whose text a visible other assessment shows, the first LEAK_LIST_MAX of those assessments).
    Two statements, the second streamed; staff and the admin gate only."""
    if not block_ids:
        return 0, []
    diag_keys = [k for k in (_text_key(t, st, d, im) for _i, t, st, d, im in db.execute(
        _question_rows(AssessmentItem.id).where(AssessmentItem.assessment_id.in_(block_ids)))) if k is not None]
    wanted = set(diag_keys)
    if not wanted:
        return 0, []
    in_module = (select(ModuleItem.id)
                 .join(Assignment, Assignment.id == ModuleItem.assignment_id)
                 .join(CourseModule, CourseModule.id == ModuleItem.module_id)
                 .where(Assignment.assessment_id == Assessment.id, ModuleItem.deleted_at.is_(None),
                        CourseModule.deleted_at.is_(None)))
    shown = in_module.where(ModuleItem.published.is_(True), CourseModule.published.is_(True))
    stmt = (_question_rows(Assessment.id, Assessment.title)
            .join(Assessment, Assessment.id == AssessmentItem.assessment_id)
            .where(Assessment.course_id.in_(course_ids), Assessment.placement != "diagnostic",
                   Assessment.deleted_at.is_(None), Assessment.status == "published",
                   Assessment.published_version_id.is_not(None),
                   or_(~in_module.exists(), shown.exists()))
            .execution_options(yield_per=500))
    hits: dict = {}
    matched: set = set()
    for aid, title, t, st, d, im in db.execute(stmt):
        key = _text_key(t, st, d, im)
        if key is None or key not in wanted:
            continue
        matched.add(key)
        row = hits.setdefault(aid, [title or {}, 0])
        row[1] += 1
    rows = sorted(hits.items(), key=lambda kv: (-kv[1][1], str(kv[0])))[:LEAK_LIST_MAX]
    return (sum(1 for k in diag_keys if k in matched),
            [sch.LeakedAssessmentOut(assessment_id=aid, title=title, count=n) for aid, (title, n) in rows])


def _minutes(seconds: Optional[int]) -> Optional[int]:
    return max(2, math.ceil(seconds / 60)) if seconds is not None else None  # D2: 0 s is a measure


def block_outs(db: Session, blocks: list[Assessment], items: dict) -> list[sch.DiagnosticBlockOut]:
    ids = [a.id for a in blocks]
    funnel = _attempt_funnel(db, ids)
    medians = _medians(db, [a.published_version_id for a in blocks if a.published_version_id is not None])
    out = []
    for a in blocks:
        started, finished, abandoned = funnel.get(a.id, (0, 0, 0))
        sec, counted = medians.get(a.published_version_id, (None, 0))
        out.append(sch.DiagnosticBlockOut(
            assessment_id=a.id, form=a.diagnostic_form, part=a.diagnostic_part, published=_published(a),
            items=sum(n for (aid, _t), n in items.items() if aid == a.id), started=started, finished=finished,
            abandoned=abandoned, median_minutes=_minutes(sec), attempts_counted=int(counted or 0)))
    return out


def plan_coverage(db: Session, exam: Course) -> sch.PlanCoverageOut:
    profile = exam_profile(exam)
    lesson_ids = _lesson_course_ids(db, exam)
    course_ids = lesson_scope_ids(exam.id, lesson_ids)  # one course per exam: the exam's own lessons count too
    languages = dict(db.execute(select(Course.id, Course.default_language).where(Course.id.in_(course_ids))).all())
    language = exam.default_language
    topics = _topics(db, profile)
    modules = _modules(db, profile, course_ids, languages)
    mod_counts, item_counts = _topic_links(db, course_ids)

    blocks = _blocks(db, exam)
    order = {k: i for i, k in enumerate(profile.part_keys)}  # D2: blocks in the profile's part order (the funnel)
    blocks.sort(key=lambda a: (a.diagnostic_form, order.get(a.diagnostic_part, len(order)), a.diagnostic_part))
    published = [a for a in blocks if _published(a)]
    items = _block_items(db, [a.id for a in published])
    block_rows = block_outs(db, blocks, items)
    form_of = {a.id: a.diagnostic_form for a in published}
    per_form_topic: dict = {}
    for (aid, tid), n in items.items():
        key = (form_of[aid], tid)
        per_form_topic[key] = per_form_topic.get(key, 0) + n

    topic_outs = []
    for t in topics:
        topic_outs.append(sch.CoverageTopicOut(
            topic_id=t.id, key=t.key, part_key=t.part_key, title=t.title or {}, weight=weight_for(t.weight, language),
            diag_items=t.diag_items, primary_modules=mod_counts.get((t.id, "primary"), (0, 0))[0],
            secondary_modules=mod_counts.get((t.id, "secondary"), (0, 0))[0],
            primary_lessons=item_counts.get((t.id, "primary"), (0, 0))[0],
            secondary_lessons=item_counts.get((t.id, "secondary"), (0, 0))[0],
            primary_modules_draft=mod_counts.get((t.id, "primary"), (0, 0))[1],
            secondary_modules_draft=mod_counts.get((t.id, "secondary"), (0, 0))[1],
            primary_lessons_draft=item_counts.get((t.id, "primary"), (0, 0))[1],
            secondary_lessons_draft=item_counts.get((t.id, "secondary"), (0, 0))[1],
            diagnostic_items={f: n for (f, tid), n in sorted(per_form_topic.items(), key=lambda kv: kv[0][0])
                              if tid == t.id}))

    forms = []
    for form in sorted({a.diagnostic_form for a in blocks}):
        rows = [b for b in block_rows if b.form == form]
        present = {b.part for b in rows if b.published}
        missing = [p for p in profile.part_keys if p not in present]
        forms.append(sch.DiagnosticFormOut(
            form=form, complete=not missing, parts_missing=missing, blocks=rows,
            items=sum(n for (f, _t), n in per_form_topic.items() if f == form),
            items_without_topic=per_form_topic.get((form, None), 0),
            topics_under_covered=sum(1 for t in topics if per_form_topic.get((form, t.id), 0) < t.diag_items)))

    neutral = profile.neutral_subject
    no_primary = [m for m in modules if m.primary == 0 and (neutral is None or m.subject != neutral)]
    neutral_primary = [m for m in modules if neutral is not None and m.subject == neutral and m.primary > 0]
    lessons_total, lessons_missing, lesson_refs = _lessons(db, course_ids)
    leaked_items, leaked = _leaks(db, [a.id for a in published], course_ids)
    links = content_links.counts_by_course(db, course_ids)
    return sch.PlanCoverageOut(
        course_id=exam.id, language=language, profile=profile.key, has_diagnostic=profile.diagnostic is not None,
        lesson_course_ids=lesson_ids, topics=topic_outs,
        topics_without_primary_module=sum(1 for t in topic_outs if t.primary_modules == 0),
        modules_without_primary_topic=no_primary[:LIST_MAX], neutral_modules_with_primary=neutral_primary[:LIST_MAX],
        modules_without_primary_published=sum(1 for m in no_primary if m.published),
        neutral_modules_with_primary_published=sum(1 for m in neutral_primary if m.published),
        forms=forms, lessons_total=lessons_total, lessons_without_video=lessons_missing,
        lessons_without_video_items=lesson_refs, mocks_published=_mocks(db, exam, profile), funnel=_funnel(db, exam),
        leaked_items=leaked_items, leaked_assessments=leaked, content_links=content_links.total(links.values()),
        content_links_courses=[sch.CourseContentLinksOut(course_id=cid, **links[cid].model_dump())
                               for cid in course_ids if cid != exam.id or _has_links(links[cid])])


__all__ = ["plan_coverage", "exam_profile", "block_outs"]
