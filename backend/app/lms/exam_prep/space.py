"""«Сегодня»: `GET /courses/{exam}/space` (docs/designs/exam-space.md B.2, B.4, B.5 with the owner's answers of
2026-12-07: Q3 `free_next`, Q4 the forecast, Q5 `parts` without a blended mastery).

The exam space reads the exam course: its mocks and (one course per exam, docs/designs/one-course-per-exam.md) its
own modules, lessons and lesson quizzes. Only the caller's own rows, scoped by user and course in every statement,
never by request input. Every statement is bounded (`MOCK_SCAN_MAX`, `FORECAST_SCAN_MAX`, `PARTS_MODULES_MAX`, the module scan of
`home._modules_next`); no per-item loops. Release rules are today's (`exam_prep.service._released`,
`progress.service.visible_assessments_in`).

G1 (COURSE_GENERALITY_AUDIT 4.2, 7): the exam's profile (`taxonomy`) gives the parts and their order, the subject ->
part mapping (`part_of_answer`), the mock preset and the forecast scale; this file holds no exam's keys.

D4 (DIAGNOSTIC_ONBOARDING_DESIGN C.6): with the diagnostic flag on for the caller and a built study plan, «Далее» and
the free lesson of `free_next` walk the plan (`_plan_step`) and the read adds `plan` (the nudge); see the plan section
for the statements. Without a plan nothing changes."""
from __future__ import annotations

import math
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import and_, case, exists, func, or_, select
from sqlalchemy.orm import Session

from app.lms.access import service as access
from app.lms.access.service import Gate
from app.lms.analytics.scope import final_attempt
from app.lms.assessments.models import Assessment, AssessmentVersion
from app.lms.assignments.models import Assignment
from app.lms.attempts.models import Attempt, AttemptItem, AttemptSection
from app.lms.content.models import BankQuestion, QuestionVersion
from app.lms.course_files.models import CourseFile
from app.lms.courses.lesson_courses import _lessons_where
from app.lms.courses.models import Course
from app.lms.enrollments.models import Enrollment
from app.lms.exam_prep import forecast as fc
from app.lms.exam_prep import space_schemas as sch
from app.lms.core.errors import NotFound
from app.lms.exam_prep.service import (
    _open_attempt, _released, _section_practice, _submission_join, _total_limit, _visible_test, _window_open,
    preset_scale,
)
from app.lms.grading.models import AttemptGrade, Submission
from app.lms.modules.models import (
    CourseModule, ItemCompletionRequirement, ItemProgress, ItemRequirementStatus, ModuleItem, ModuleProgress,
)
from app.lms.modules.plan import subject_of
from app.lms.modules.schemas import ItemLinkOut
from app.lms.organizations.models import Organization
from app.lms.pages.models import Page
from app.lms.plans import gate as plan_gate
from app.lms.plans import ids as plan_ids
from app.lms.plans import review as plan_review
from app.lms.plans import service as plan_svc
from app.lms.plans.models import StudyPlan, StudyPlanModule
from app.lms.progress import service as progress
from app.lms.progress.service import SECTION_MIN_GRADED
from app.lms.statistics.models import AssessmentVersionStats
from app.lms.taxonomy import ExamProfile, template_profile
from app.lms.taxonomy.models import TaxonomyTopic
from app.models.user import User

MOCK_SCAN_MAX = 20  # the exam's published mock-preset tests read for the card (bounded; an exam has a few)
FORECAST_SCAN_MAX = 10  # the newest graded mocks read to find the usable ones (B.4)
PARTS_MODULES_MAX = 500  # modules counted for the lessons of the parts (bounded; ≤ 21 courses)
ACCURACY_DAYS = 90  # B.5: answers of the last 90 days


# ------------------------------------------------------------------ courses

# ------------------------------------------------------------------ lessons of the path

def _org_path():
    return select(Organization.path).where(Organization.id == Course.organization_id).scalar_subquery()


def _item_title(kind, title_override, page_title, page_lang, file_title, assignment_title, url, lang) -> dict:
    """The item title as `home._modules_next` builds it."""
    if title_override:
        return title_override
    if kind == "page":
        return {page_lang: page_title}
    if kind == "file":
        return {lang: file_title}
    if kind == "assignment":
        return assignment_title
    return {lang: url}


def _minutes(duration_s: Optional[int]) -> Optional[int]:
    return math.ceil(duration_s / 60) if duration_s else None


def _step(*, course_id, module_id, item_id, kind, link, is_video, title, duration_s, tier, subject, module_title,
          lang, org_path, lock_paid: bool, profile: ExamProfile) -> sch.SpaceStepOut:
    locked = tier == "paid" and lock_paid and access.is_platform_path(org_path)
    if locked:
        # CP-1 (M1), as the outline's locked rows: no destination (a url item's link is the lesson itself, a page /
        # file id opens a Pro page), an assignment keeps only its kind, and a url item's fallback title (the url) goes
        url = getattr(link, "url", None)
        link = ItemLinkOut(assignment_kind=link.assignment_kind) if kind == "assignment" and link is not None else None
        if kind == "url" and url and isinstance(title, dict) and url in title.values():
            title = {}
    return sch.SpaceStepOut(kind="pro" if locked else "lesson", course_id=course_id, module_id=module_id,
                            item_id=item_id, link=link, is_video=is_video, title=title,
                            subject=subject_of(subject, module_title, lang, profile=profile)[0],
                            minutes=_minutes(duration_s),
                            locked=locked)


def _item_meta(db: Session, item_ids: list) -> dict:
    """item id -> (duration_s, module tier, module subject, module title, course language, organization path)."""
    if not item_ids:
        return {}
    rows = db.execute(
        select(ModuleItem.id, ModuleItem.duration_s, CourseModule.access_tier, CourseModule.subject,
               CourseModule.title, Course.default_language, _org_path())
        .join(CourseModule, CourseModule.id == ModuleItem.module_id).join(Course, Course.id == CourseModule.course_id)
        .where(ModuleItem.id.in_(item_ids))
    ).all()
    return {r[0]: r[1:] for r in rows}


def _first_items(db: Session, uid: str, course_ids: list, *, free_only: bool = False) -> dict:
    """Courses the caller never opened (their enrolment has no `module_progress` row yet, e.g. a fresh implicit row):
    course id -> the first visible item of the first published module (`free_only`: of the first free module). One
    statement (row_number per course); caches only, never evaluates."""
    from app.lms.home.service import _item_target_visible
    from app.lms.modules.video import parse_video

    if not course_ids:
        return {}
    rank = func.row_number().over(partition_by=Course.id, order_by=(CourseModule.position, CourseModule.id,
                                                                    ModuleItem.position, ModuleItem.id)).label("rn")
    cond = [Course.id.in_(course_ids), CourseModule.deleted_at.is_(None), CourseModule.published.is_(True),
            ModuleItem.deleted_at.is_(None), ModuleItem.published.is_(True), ModuleItem.kind != "header",
            _item_target_visible(), ~exists().where(ModuleProgress.enrollment_id == Enrollment.id)]
    if free_only:
        cond.append(CourseModule.access_tier != "paid")
    ranked = (
        select(Course.id.label("course_id"), CourseModule.id.label("module_id"), ModuleItem.id.label("item_id"),
               ModuleItem.kind, ModuleItem.title_override, ModuleItem.page_id, ModuleItem.file_id,
               ModuleItem.assignment_id, ModuleItem.url, ModuleItem.duration_s,
               Page.title.label("page_title"), Page.language.label("page_lang"),
               CourseFile.title.label("file_title"), Assignment.title.label("assignment_title"),
               Assignment.kind.label("assignment_kind"), Assignment.assessment_id,
               CourseModule.access_tier.label("tier"), CourseModule.subject.label("subject"),
               CourseModule.title.label("module_title"), Course.default_language.label("lang"),
               _org_path().label("org_path"), rank)
        .select_from(ModuleItem)
        .join(CourseModule, CourseModule.id == ModuleItem.module_id)
        .join(Course, Course.id == CourseModule.course_id)
        .join(Enrollment, and_(Enrollment.course_id == Course.id, Enrollment.user_id == uid,
                               Enrollment.role == "student", Enrollment.state == "active"))
        .outerjoin(Page, Page.id == ModuleItem.page_id)
        .outerjoin(CourseFile, CourseFile.id == ModuleItem.file_id)
        .outerjoin(Assignment, Assignment.id == ModuleItem.assignment_id)
        .where(*cond)
    ).subquery()
    out = {}
    for r in db.execute(select(ranked).where(ranked.c.rn == 1)).all():
        link = ItemLinkOut(page_id=r.page_id, file_id=r.file_id, assignment_id=r.assignment_id,
                           assessment_id=r.assessment_id if r.kind == "assignment" else None,
                           assignment_kind=r.assignment_kind if r.kind == "assignment" else None, url=r.url)
        out[r.course_id] = dict(
            course_id=r.course_id, module_id=r.module_id, item_id=r.item_id, kind=r.kind, link=link,
            is_video=r.kind == "url" and parse_video(r.url) is not None,
            title=_item_title(r.kind, r.title_override, r.page_title, r.page_lang, r.file_title, r.assignment_title,
                              r.url, r.lang),
            duration_s=r.duration_s, tier=r.tier, subject=r.subject, module_title=r.module_title, lang=r.lang,
            org_path=r.org_path)
    return out


def _path_step(db: Session, uid: str, linked: list, profile: ExamProfile, *, lock_paid: bool,
               free_only: bool = False) -> Optional[sch.SpaceStepOut]:
    """The first not-done lesson of the path (course order, then the course's own "continue" rule of
    `home._modules_next`); Pro modules are kept (`kind = pro` when locked) unless `free_only`."""
    if not linked:
        return None
    return _path_steps(db, uid, {None: linked}, {None: profile}, lock_paid=lock_paid, free_only=free_only).get(None)


def _path_steps(db: Session, uid: str, groups: dict, profiles: dict, *, lock_paid: bool,
                free_only: bool = False) -> dict:
    """`_path_step` for several exams at once (E4, the hub: `groups` = exam id -> its linked courses in path order,
    `profiles` = exam id -> profile): the same statements as one exam (the module scan, the item meta and the first
    items of never-opened courses, each over every course of every group), so the count does not grow with the
    number of exams. Returns exam id -> step (absent: no lesson left)."""
    from app.lms.home.service import _modules_next

    every = [cid for linked in groups.values() for cid in linked]
    if not every:
        return {}
    nexts = _modules_next(db, uid, course_ids=every, max_out=len(every), keep_paid=not free_only)
    picks = {n.course_id: n for n in nexts}
    meta = _item_meta(db, [n.item_id for n in nexts])
    if free_only:  # with a pass nothing is dropped above: keep only free modules
        picks = {c: n for c, n in picks.items() if n.item_id in meta and meta[n.item_id][1] != "paid"}
    rest = [c for c in every if c not in picks]
    first = _first_items(db, uid, rest, free_only=free_only) if rest else {}
    out: dict = {}
    for key, linked in groups.items():
        for cid in linked:
            n = picks.get(cid)
            if n is not None:
                duration_s, tier, subject, module_title, lang, org_path = meta.get(n.item_id, (None,) * 6)
                out[key] = _step(course_id=cid, module_id=n.module_id, item_id=n.item_id, kind=n.kind, link=n.link,
                                 is_video=n.is_video, title=n.title, duration_s=duration_s, tier=tier,
                                 subject=subject, module_title=module_title, lang=lang, org_path=org_path,
                                 lock_paid=lock_paid, profile=profiles[key])
                break
            f = first.get(cid)
            if f is not None:
                out[key] = _step(**f, lock_paid=lock_paid, profile=profiles[key])
                break
    return out


# ------------------------------------------------------------------ the study plan (DIAGNOSTIC_ONBOARDING_DESIGN D4)
#
# Only when the diagnostic flag is on for the caller (`plans.gate.enabled`) and the caller has built plan rows for this
# exam; otherwise nothing below runs and the output is the one before D4. Never builds or refreshes the plan (a stale
# plan is used as is). Statements: `_plan_head` (the plan header, the diagnostic blocks with the caller's final /
# taken flags and the presence of module rows: one statement; the +1 of the space read) and, only when «Далее» needs
# the path, `_plan_items` (the module rows of the plan joined to the first not-done items of the lesson courses: one
# statement that replaces `_path_step`'s two to four; `free_next` reuses its rows). D5 polish: with no `study_plans`
# row yet the header still reads the diagnostic blocks (the nudge that sends a new student to the onboarding) and
# «Далее» keeps `_path_step`; a `next` from a plan module carries its reason (`_step_plan`: one topic read, only when
# the plan row names weak topics).

PLAN_BLOCKS_MAX = 60  # diagnostic blocks read for the nudge (forms x parts; an exam has a few)
PLAN_ITEM_ROWS_MAX = 3 * plan_ids.MODULES_MAX  # <= 3 rows per module (continue item, review quiz, weak-topic lesson)


def _plan_head(db: Session, exam: Course, uid: str, profile: ExamProfile) -> tuple[Optional[sch.SpacePlanOut], bool]:
    """(the caller's plan header for `exam` with the diagnostic summary, built). The summary follows `GET /plan`'s
    `diagnostic` rules (the current form, the state, the blocks not final, their minutes). `built`: a `study_plans` row
    with `study_plan_modules` rows («Далее» then walks the plan). Header None: a row without module rows, or no row and
    no published diagnostic block (D5 polish: no row with blocks gives the summary, state `none` and the nudge until a
    block is taken). One statement: the exam row with the plan flags as subqueries, LEFT JOIN its published diagnostic
    blocks (always at least one row)."""
    sp = StudyPlan.__table__
    mine_plan = and_(sp.c.user_id == uid, sp.c.course_id == exam.id)
    has_row = exists().where(mine_plan)
    skipped_at = select(sp.c.diagnostic_skipped_at).where(mine_plan).limit(1).scalar_subquery()
    has_modules = exists().where(StudyPlanModule.user_id == uid, StudyPlanModule.course_id == exam.id)
    cols = [has_row.label("has_row"), skipped_at.label("skipped_at"), has_modules.label("has_modules")]
    if profile.diagnostic is not None:
        mine = and_(Attempt.assessment_id == Assessment.id, Attempt.user_id == uid, Attempt.is_preview.is_(False))
        final = exists().where(mine, Attempt.status.in_(plan_svc._FINAL))
        taken = exists().where(mine, Attempt.status.in_(("in_progress",) + plan_svc._FINAL + ("submitted",)))
        stmt = (
            select(*cols, Assessment.id.label("block_id"), Assessment.diagnostic_form, Assessment.diagnostic_part,
                   AssessmentVersion.item_count, AssessmentVersion.id.label("version_id"),
                   AssessmentVersionStats.median_seconds, AssessmentVersionStats.attempts_counted,
                   final.label("final"), taken.label("taken"))
            .select_from(Course)
            .outerjoin(Assessment, and_(Assessment.course_id == Course.id, Assessment.placement == "diagnostic",
                                        Assessment.deleted_at.is_(None), Assessment.status == "published"))
            .outerjoin(AssessmentVersion, AssessmentVersion.id == Assessment.published_version_id)
            .outerjoin(AssessmentVersionStats, AssessmentVersionStats.assessment_version_id == AssessmentVersion.id)
            .order_by(Assessment.diagnostic_form, Assessment.diagnostic_part)
        )
    else:
        stmt = select(*cols).select_from(Course)
    rows = db.execute(stmt.where(Course.id == exam.id).limit(PLAN_BLOCKS_MAX)).all()
    if not rows or (rows[0].has_row and not rows[0].has_modules):
        return None, False
    built = bool(rows[0].has_row)
    skipped = rows[0].skipped_at is not None
    if profile.diagnostic is None:
        return (sch.SpacePlanOut(state="skipped" if skipped else "none") if built else None), built
    blocks, attempts, medians, final_ids = [], {}, {}, set()
    for r in rows:
        if r.block_id is None or r.version_id is None:
            continue
        blocks.append(plan_svc._Block(r.block_id, r.diagnostic_form, r.diagnostic_part, r.item_count, r.version_id))
        if r.final:
            final_ids.add(r.block_id)
        if r.taken or r.final:  # `_current_form` / `_state` read the presence and whether the status is final
            attempts[r.block_id] = (None, plan_svc._FINAL[0] if r.final else "in_progress")
        medians[r.version_id] = (r.median_seconds, r.attempts_counted)
    if not built and not blocks:
        return None, False
    forms = plan_svc._forms(blocks, profile)
    form = plan_svc._current_form(forms, attempts, profile)
    state = plan_svc._state(forms, attempts, form, skipped, profile)
    parts = forms.get(form) or {}
    left, minutes, next_part = 0, 0, None
    for key in profile.part_keys:
        b = parts.get(key)
        if b is None or b.id in final_ids:
            continue
        left += 1
        minutes += plan_svc._minutes_of_block(b, medians, profile)[0] or 0
        next_part = next_part or key
    if state == "done":
        left, minutes, next_part = 0, 0, None
    return sch.SpacePlanOut(state=state, nudge=left > 0, next_part=next_part, remaining_blocks=left,
                            remaining_minutes=minutes if parts else None), built


def _plan_items(db: Session, uid: str, exam: Optional[Course], linked: list, profile: ExamProfile, *,
                max_rows: int = PLAN_ITEM_ROWS_MAX) -> list:
    """The not-done, visible items «Далее» may name in the caller's lesson courses, with the module's plan row: per
    module the first one (the `home._modules_next` "continue" rule: a requirement without a `met` status, a lesson
    without a `viewed` fact, a test without a submitted submission; item order), the first review quiz (`plans.review`'s
    rule, whatever its placement) and, in a `start_here` module, its page lessons (to
    find `reason.first_item_id`). Modules folded as `known` and modules whose stored state is `locked` (prerequisites,
    sequential; the evaluator stays authoritative) are left out; a module without a stored state (a course never
    opened) is open, as in `_first_items`. One statement, at most `PLAN_ITEM_ROWS_MAX` rows; caches only."""
    from app.lms.home.service import _item_target_visible
    from app.lms.modules import ids as mids

    if not linked:
        return []
    met = and_(ItemRequirementStatus.item_id == ModuleItem.id, ItemRequirementStatus.enrollment_id == Enrollment.id,
               ItemRequirementStatus.met.is_(True))
    viewed = exists().where(ItemProgress.item_id == ModuleItem.id, ItemProgress.enrollment_id == Enrollment.id,
                            ItemProgress.event == "viewed")
    submitted = exists().where(Submission.assignment_id == ModuleItem.assignment_id,
                               Submission.enrollment_id == Enrollment.id, Submission.state.in_(mids.SUBMIT_MET_STATES))
    not_done = or_(
        and_(ItemCompletionRequirement.item_id.isnot(None), ItemRequirementStatus.item_id.is_(None)),
        and_(ItemCompletionRequirement.item_id.is_(None), ModuleItem.kind.in_(mids.LESSON_KINDS), ~viewed),
        and_(ItemCompletionRequirement.item_id.is_(None), ModuleItem.kind == "assignment", ~submitted),
    )
    is_review = case((plan_review.review_sql(ModuleItem, Assessment, profile.mock_preset), 1), else_=0)
    rn = func.row_number().over(partition_by=ModuleItem.module_id, order_by=(ModuleItem.position, ModuleItem.id))
    rv = func.row_number().over(partition_by=(ModuleItem.module_id, is_review),
                                order_by=(ModuleItem.position, ModuleItem.id))
    ranked = (
        select(Course.id.label("course_id"), CourseModule.id.label("module_id"), ModuleItem.id.label("item_id"),
               ModuleItem.kind, ModuleItem.title_override, ModuleItem.page_id, ModuleItem.file_id,
               ModuleItem.assignment_id, ModuleItem.url, ModuleItem.duration_s,
               Page.title.label("page_title"), Page.language.label("page_lang"),
               CourseFile.title.label("file_title"), Assignment.title.label("assignment_title"),
               Assignment.kind.label("assignment_kind"), Assignment.assessment_id,
               CourseModule.access_tier.label("tier"), CourseModule.subject.label("subject"),
               CourseModule.title.label("module_title"), CourseModule.position.label("module_pos"),
               Course.default_language.label("lang"), _org_path().label("org_path"),
               StudyPlanModule.mark.label("mark"), StudyPlanModule.position.label("plan_pos"),
               StudyPlanModule.reason.label("reason"),
               is_review.label("is_review"), rn.label("rn"), rv.label("rv"))
        .select_from(ModuleItem)
        .join(CourseModule, CourseModule.id == ModuleItem.module_id)
        .join(Course, Course.id == CourseModule.course_id)
        .join(Enrollment, and_(Enrollment.course_id == Course.id, Enrollment.user_id == uid,
                               Enrollment.role == "student", Enrollment.state == "active"))
        .outerjoin(ModuleProgress, and_(ModuleProgress.enrollment_id == Enrollment.id,
                                        ModuleProgress.module_id == CourseModule.id))
        .outerjoin(StudyPlanModule, and_(StudyPlanModule.user_id == uid,
                                         # the plan's exam: `exam`, else (the hub) the course itself
                                         StudyPlanModule.course_id == (exam.id if exam is not None else Course.id),
                                         StudyPlanModule.module_id == CourseModule.id))
        .outerjoin(ItemCompletionRequirement, ItemCompletionRequirement.item_id == ModuleItem.id)
        .outerjoin(ItemRequirementStatus, met)
        .outerjoin(Page, Page.id == ModuleItem.page_id)
        .outerjoin(CourseFile, CourseFile.id == ModuleItem.file_id)
        .outerjoin(Assignment, Assignment.id == ModuleItem.assignment_id)
        .outerjoin(Assessment, Assessment.id == Assignment.assessment_id)
        .where(Course.id.in_(linked), CourseModule.deleted_at.is_(None), CourseModule.published.is_(True),
               ModuleItem.deleted_at.is_(None), ModuleItem.published.is_(True), ModuleItem.kind != "header",
               _item_target_visible(), not_done,
               or_(ModuleProgress.state.is_(None), ModuleProgress.state != "locked"),
               or_(StudyPlanModule.mark.is_(None), StudyPlanModule.mark != "known"))
    ).subquery()
    c = ranked.c
    return db.execute(
        select(ranked)
        .where(or_(c.rn == 1, and_(c.is_review == 1, c.rv == 1), and_(c.mark == "start_here", c.kind == "page")))
        .order_by(c.plan_pos.is_(None), c.plan_pos, c.module_id, c.rn).limit(max_rows)
    ).all()


def _as_uuid(value) -> Optional[uuid.UUID]:
    try:
        return uuid.UUID(str(value)) if value else None
    except (TypeError, ValueError):
        return None


def _step_plan(db: Session, head) -> Optional[sch.SpaceStepPlanOut]:
    """D5 polish: the reason line of «Далее» from the plan row `head` (a module of the stored plan only): the mark,
    the module title and the weak topics of `reason.weak` (one read of at most `STEP_WEAK_TOPICS_MAX` topics, only
    when the row names some; archived topics are left out)."""
    if head.mark is None or head.plan_pos is None:
        return None
    weak = [u for u in (_as_uuid(x) for x in ((head.reason or {}).get("weak") or [])) if u is not None]
    weak = list(dict.fromkeys(weak))[:sch.STEP_WEAK_TOPICS_MAX]
    titles: list = []
    if weak:
        found = {tid: title for tid, title in db.execute(
            select(TaxonomyTopic.id, TaxonomyTopic.title)
            .where(TaxonomyTopic.id.in_(weak), TaxonomyTopic.archived_at.is_(None)))}
        titles = [found[t] for t in weak if found.get(t)]
    return sch.SpaceStepPlanOut(mark=head.mark, module_title=head.module_title or None, weak_topics=titles)


def _plan_step(rows: list, linked: list, profile: ExamProfile, *, lock_paid: bool,
               free_only: bool = False, db: Optional[Session] = None) -> Optional[sch.SpaceStepOut]:
    """«Далее» along the plan (C.5, C.6): modules in plan order, `optional` ones after the rest (and after modules the
    stored plan does not know yet, which follow in course order); `known` ones were left out by `_plan_items` (a
    module restored by hand is `normal` again). The first module with a not-done item: a `start_here` module names
    `reason.first_item_id` while that lesson is not done and visible, a `review_first` module its review quiz while
    not submitted, any other its continue item. Pro: the step is `pro` when locked (as `_path_step`); `free_only`
    keeps free modules only (`free_next`). With `db` (the `next` step) the step carries the plan reason
    (`_step_plan`)."""
    from app.lms.modules.video import parse_video

    rank = {cid: k for k, cid in enumerate(linked)}
    mods: dict = {}
    for r in rows:
        m = mods.setdefault(r.module_id, {"first": None, "review": None, "items": {}, "any": r})
        if r.rn == 1:
            m["first"] = r
        if r.is_review == 1 and r.rv == 1:
            m["review"] = r
        m["items"][r.item_id] = r

    def order(m: dict) -> tuple:
        r = m["any"]
        if r.plan_pos is None:
            return (1, 0, rank.get(r.course_id, len(rank)), r.module_pos or 0, str(r.module_id))
        return (2 if r.mark == "optional" else 0, r.plan_pos, 0, 0, str(r.module_id))

    for m in sorted(mods.values(), key=order):
        head = m["any"]
        if free_only and head.tier == "paid":
            continue
        pick = None
        if head.mark == "start_here":
            target = m["items"].get(_as_uuid((head.reason or {}).get("first_item_id")))
            if target is not None and target.kind == "page":
                pick = target
        elif head.mark == "review_first":
            pick = m["review"]
        pick = pick or m["first"]
        if pick is None:
            continue
        link = ItemLinkOut(page_id=pick.page_id, file_id=pick.file_id, assignment_id=pick.assignment_id,
                           assessment_id=pick.assessment_id if pick.kind == "assignment" else None,
                           assignment_kind=pick.assignment_kind if pick.kind == "assignment" else None, url=pick.url)
        step = _step(course_id=pick.course_id, module_id=pick.module_id, item_id=pick.item_id, kind=pick.kind,
                     link=link, is_video=pick.kind == "url" and parse_video(pick.url) is not None,
                     title=_item_title(pick.kind, pick.title_override, pick.page_title, pick.page_lang,
                                       pick.file_title, pick.assignment_title, pick.url, pick.lang),
                     duration_s=pick.duration_s, tier=pick.tier, subject=pick.subject,
                     module_title=pick.module_title, lang=pick.lang, org_path=pick.org_path, lock_paid=lock_paid,
                     profile=profile)
        if db is not None:
            step.plan = _step_plan(db, head)
        return step
    return None


# ------------------------------------------------------------------ the mock (Пробный ОРТ)

def _mock_rows(db: Session, exam: Course, uid: str, now: datetime, gate: Gate, profile: ExamProfile) -> list:
    """The exam's published, live tests of the profile's mock preset (tests placement, not practice) with the
    caller's counts: one statement."""
    mine = and_(Attempt.assessment_id == Assessment.id, Attempt.user_id == uid, Attempt.course_id == exam.id,
                Attempt.is_preview.is_(False), Attempt.is_practice.is_(False))
    used = select(func.count()).where(mine, Attempt.status != "void").scalar_subquery()
    last = select(func.max(Attempt.submitted_at)).where(mine, Attempt.status != "void").scalar_subquery()
    open_id = (select(Attempt.id).where(mine, Attempt.status == "in_progress")
               .order_by(Attempt.started_at.desc(), Attempt.id.desc()).limit(1).scalar_subquery())
    return db.execute(
        select(Assessment.id, Assessment.title, Assessment.allowed_attempts, Assessment.published_version_id,
               used.label("used"), last.label("last"), open_id.label("open_id"),
               case((_window_open(now), 1), else_=0).label("window"),
               case((gate.locked_sql(Assessment), 1), else_=0).label("locked"))
        .where(_visible_test(exam.id), Assessment.preset == profile.mock_preset)
        .order_by(Assessment.position, Assessment.id).limit(MOCK_SCAN_MAX)
    ).all()


def _startable(r) -> bool:
    return bool(r.window) and r.allowed_attempts != 0 and (r.allowed_attempts == -1 or (r.used or 0) < r.allowed_attempts)


def _pick_mock(rows: list, *, free_only: bool = False):
    """(row, status): the open attempt, else the first not taken (free first), else the one taken longest ago."""
    if free_only:
        rows = [r for r in rows if not r.locked and not r.open_id and _startable(r)]
    opened = [r for r in rows if r.open_id]
    if opened:
        return opened[0], "in_progress"
    untaken = [r for r in rows if not r.used]
    if untaken:
        return sorted(untaken, key=lambda r: bool(r.locked))[0], "not_started"  # stable: position order kept
    taken = sorted(rows, key=lambda r: (not _startable(r), r.last is None, r.last or datetime.min))
    return (taken[0], "done") if taken else (None, "none")


def _mock_card(db: Session, exam: Course, uid: str, now: datetime, rows: list) -> sch.MockCardOut:
    row, status = _pick_mock(rows)
    if row is None:
        return sch.MockCardOut(status="none")
    snap, items = db.execute(select(AssessmentVersion.snapshot, AssessmentVersion.item_count)
                             .where(AssessmentVersion.id == row.published_version_id)).one()
    limit = _total_limit(snap)
    card = sch.MockCardOut(status=status, assessment_id=row.id, title=row.title,
                           minutes=limit // 60 if limit else None, items=int(items or 0),
                           attempt_id=row.open_id if status == "in_progress" else None,
                           locked=bool(row.locked) and status != "in_progress",
                           available=status == "in_progress" or _startable(row))
    if status == "done":
        last = db.execute(
            select(AttemptGrade.display_value, Attempt.submitted_at)
            .select_from(Attempt).join(Assessment, Assessment.id == Attempt.assessment_id)
            .join(Submission, _submission_join())
            .outerjoin(AttemptGrade, AttemptGrade.attempt_id == Attempt.id)
            .where(Attempt.user_id == uid, Attempt.course_id == exam.id, Attempt.assessment_id == row.id,
                   Attempt.is_preview.is_(False), Attempt.is_practice.is_(False), _released(now))
            .order_by(Attempt.submitted_at.desc(), Attempt.id.desc()).limit(1)
        ).first()
        card.last = sch.MockLastOut(value=last[0], at=last[1]) if last else sch.MockLastOut(at=row.last)
    return card


def _mock_step(card: sch.MockCardOut, exam: Course, last_at=None) -> sch.SpaceStepOut:
    return sch.SpaceStepOut(kind="mock", course_id=exam.id, assessment_id=card.assessment_id, title=card.title,
                            subject="mock", minutes=card.minutes, locked=card.locked, last_at=last_at)


# ------------------------------------------------------------------ parts (B.5, Q5)

def _lesson_done(uid: str):
    """1 when the caller's lesson row (joined to its `Enrollment`) is done: a met requirement, or a viewed lesson without
    one (`modules.service.item_done`'s rule for a lesson)."""
    met = exists().where(ItemRequirementStatus.item_id == ModuleItem.id,
                         ItemRequirementStatus.enrollment_id == Enrollment.id, ItemRequirementStatus.met.is_(True))
    req = exists().where(ItemCompletionRequirement.item_id == ModuleItem.id)
    viewed = exists().where(ItemProgress.item_id == ModuleItem.id, ItemProgress.enrollment_id == Enrollment.id,
                            ItemProgress.event == "viewed")
    return case((or_(and_(req, met), and_(~req, viewed)), 1), else_=0)


def _lessons_from(q, uid: str):
    """`q` over the caller's lessons (`_lessons_where`: the one lesson rule) of their active student enrolments."""
    return (q.select_from(ModuleItem)
            .join(CourseModule, CourseModule.id == ModuleItem.module_id)
            .join(Course, Course.id == CourseModule.course_id)
            .join(Enrollment, and_(Enrollment.course_id == Course.id, Enrollment.user_id == uid,
                                   Enrollment.role == "student", Enrollment.state == "active"))
            .outerjoin(Page, Page.id == ModuleItem.page_id)
            .outerjoin(CourseFile, CourseFile.id == ModuleItem.file_id))


def lesson_progress(db: Session, uid: str, course_ids: list) -> dict:
    """course id -> (done, total) of the caller's lessons (the hub's exam cards «Уроки: X из Y»; the same rows and done
    rule as `_lessons_by_part`). A course without a lesson is absent. One statement."""
    if not course_ids:
        return {}
    rows = db.execute(_lessons_from(select(Course.id, func.sum(_lesson_done(uid)), func.count(ModuleItem.id)), uid)
                      .where(Course.id.in_(course_ids), *_lessons_where()).group_by(Course.id)).all()
    return {cid: (int(done or 0), int(total or 0)) for cid, done, total in rows}


MODULE_DOTS_MAX = 400  # module rows read for the hub's strips (an ORT course has ~30; bounded)
NEXT_LESSONS_MAX = 200  # lesson rows of the «Далее» modules (a module has under 15; bounded)


def module_progress(db: Session, uid: str, course_ids: list) -> dict:
    """Redesign slice 5: course id -> [(done, total)] per module with lessons, in studio order (the hub's module strip;
    the same rows and done rule as `lesson_progress`, whose per-course sums it also gives). One statement."""
    if not course_ids:
        return {}
    rows = db.execute(
        _lessons_from(select(Course.id, CourseModule.id, func.sum(_lesson_done(uid)), func.count(ModuleItem.id)), uid)
        .where(Course.id.in_(course_ids), *_lessons_where())
        .group_by(Course.id, CourseModule.id, CourseModule.position)
        .order_by(Course.id, CourseModule.position, CourseModule.id).limit(MODULE_DOTS_MAX)).all()
    out: dict = {}
    for cid, _mid, done, total in rows:
        out.setdefault(cid, []).append((int(done or 0), int(total or 0)))
    return out


def module_lessons(db: Session, uid: str, module_ids: list) -> dict:
    """Redesign slice 5: module id -> [(item id, done)] of its lessons in studio order (the continue card's strip of
    the «Далее» module). One statement for every module."""
    if not module_ids:
        return {}
    rows = db.execute(
        _lessons_from(select(CourseModule.id, ModuleItem.id, _lesson_done(uid)), uid)
        .where(CourseModule.id.in_(module_ids), *_lessons_where())
        .order_by(CourseModule.id, ModuleItem.position, ModuleItem.id).limit(NEXT_LESSONS_MAX)).all()
    out: dict = {}
    for mid, iid, done in rows:
        out.setdefault(mid, []).append((iid, bool(done)))
    return out


def _lessons_by_part(db: Session, uid: str, course_ids: list, profile: ExamProfile) -> dict:
    """part -> [done, total]: the lessons (the one lesson rule) of published modules by the module subject
    (`profile.parts_of_subject`: ORT `math` counts for both М1 and М2, `general` nowhere; Pro modules count in the
    total). Done: `_lesson_done`. One statement."""
    counts = (
        _lessons_from(select(CourseModule.id.label("mid"), func.count(ModuleItem.id).label("total"),
                             func.sum(_lesson_done(uid)).label("done")), uid)
        .where(Course.id.in_(course_ids), *_lessons_where())
        .group_by(CourseModule.id).subquery())
    rows = db.execute(
        select(CourseModule.subject, CourseModule.title, Course.default_language, counts.c.total, counts.c.done)
        .join(counts, counts.c.mid == CourseModule.id).join(Course, Course.id == CourseModule.course_id)
        .order_by(CourseModule.id).limit(PARTS_MODULES_MAX)
    ).all()
    out = {k: [0, 0] for k in profile.part_keys}
    for subject, title, lang, total, n_done in rows:
        subj = subject_of(subject, title, lang, profile=profile)[0]
        for k in profile.parts_of_subject(subj):
            out[k][0] += int(n_done or 0)
            out[k][1] += int(total or 0)
    return out


def topic_cols():
    """The topic an answer is grouped under on «Прогресс» (B.5 weak topics): G2's one grouping of the analytics
    (`progress.topic_group_cols`: the linked profile topic id, else the question's free text)."""
    return progress.topic_group_cols(BankQuestion)


def _accuracy_by_part(db: Session, uid: str, course_ids: list, visible: dict, now: datetime,
                      profile: ExamProfile) -> dict:
    """part -> [correct, graded]: `answers_by_part` without topics."""
    return answers_by_part(db, uid, course_ids, visible, now, profile)[0]


def answers_by_part(db: Session, uid: str, course_ids: list, visible: dict, now: datetime, profile: ExamProfile,
                    *, with_topics: bool = False) -> tuple[dict, dict]:
    """(part -> [correct, graded], (part, topic) -> [correct, graded]) over the caller's answers of the last 90 days
    (the one answer definition of `progress.service`: final, non-preview attempts on assessments whose results are
    visible; blank never counts). Two statements: answers grouped by (assessment, section, question type[, topic]);
    the module subject of the assessments whose questions carry no part key. The part of an answer:
    `profile.part_of_answer` (B.5). Topics (`with_topics`): (part, (topic id, text)) for linked or named ones only
    (`topic_cols`)."""
    out = {k: [0.0, 0] for k in profile.part_keys}
    topics: dict = {}
    if not visible:
        return out, topics
    progress._prefer_item_index(db)
    start = progress.window(ACCURACY_DAYS, now)[2]
    i, qv, bq, a = AttemptItem, QuestionVersion, BankQuestion, Attempt.__table__
    graded = case((i.correctness != "pending", 1), else_=0)
    keys = [a.c.assessment_id, bq.section, qv.type] + (list(topic_cols()) if with_topics else [])
    rows = db.execute(
        select(*keys, func.sum(progress._weight(i)), func.sum(graded))
        .select_from(a).join(i, i.attempt_id == a.c.id).join(qv, qv.id == i.question_version_id)
        .join(bq, bq.id == qv.question_id)
        .where(a.c.user_id == uid, progress._in_courses(a.c.course_id, course_ids), final_attempt(a),
               a.c.assessment_id.in_(list(visible)), progress._answer(i), i.answered_at >= start)
        .group_by(*keys)
    ).all()
    unresolved = {r[0] for r in rows if r[1] not in out}
    subjects: dict = {}
    if unresolved:
        for aid, subject, title, lang in db.execute(
                select(Assignment.assessment_id, CourseModule.subject, CourseModule.title, Course.default_language)
                .select_from(ModuleItem).join(Assignment, Assignment.id == ModuleItem.assignment_id)
                .join(CourseModule, CourseModule.id == ModuleItem.module_id)
                .join(Course, Course.id == CourseModule.course_id)
                .where(Assignment.assessment_id.in_(unresolved), ModuleItem.kind == "assignment",
                       ModuleItem.deleted_at.is_(None), ModuleItem.published.is_(True),
                       CourseModule.deleted_at.is_(None), CourseModule.published.is_(True))
                .order_by(CourseModule.position, CourseModule.id, ModuleItem.position, ModuleItem.id)
                .limit(len(unresolved) * 4)).all():
            subjects.setdefault(aid, subject_of(subject, title, lang, profile=profile)[0])
    for row in rows:
        aid, section, qtype = row[0], row[1], row[2]
        correct, n_graded = float(row[-2] or 0), int(row[-1] or 0)
        key = profile.part_of_answer(section, subjects.get(aid), qtype)
        if key is None:
            continue
        out[key][0] += correct
        out[key][1] += n_graded
        topic = (row[3], row[4]) if with_topics else None
        if topic and (topic[0] is not None or topic[1]):
            t = topics.setdefault((key, topic), [0.0, 0])
            t[0] += correct
            t[1] += n_graded
    return out, topics


def _parts(lessons: dict, accuracy: dict, profile: ExamProfile) -> list[sch.PartOut]:
    out = []
    for key in profile.part_keys:
        correct, n = accuracy[key]
        out.append(sch.PartOut(
            key=key, lessons=sch.LessonsDoneOut(done=lessons[key][0], total=lessons[key][1]),
            accuracy=sch.AccuracyOut(graded=n, correct=round(correct, 2), value=round(correct / n, 4) if n else None,
                                     rated=n >= SECTION_MIN_GRADED)))
    return out


# ------------------------------------------------------------------ forecast (B.4, Q4)

def _usable_mocks(db: Session, exam: Course, uid: str, now: datetime, profile: ExamProfile) -> list[tuple]:
    """(scaled score, submitted_at) of the caller's usable full mocks, newest first (`usable_mock_rows`)."""
    return [(r[1], r[2]) for r in usable_mock_rows(db, exam, uid, now, profile)]


def section_values(result: Optional[dict], grade_sections: Optional[list]) -> dict:
    """part key -> the scheme's per-section scaled value of one attempt (`attempt_grades.sections` is keyed by the
    section position, `attempts.result.sections` names the position's key); absent when the scheme has none."""
    keys = {int(s["pos"]): s.get("key") for s in (result or {}).get("sections", [])
            if isinstance(s, dict) and s.get("pos") is not None}
    out = {}
    for s in grade_sections or []:
        try:
            key = keys.get(int(s.get("pos")))
        except (TypeError, ValueError):
            continue
        if key is not None and s.get("display_value") is not None:
            out[key] = s["display_value"]
    return out


def usable_mock_rows(db: Session, exam: Course, uid: str, now: datetime, profile: ExamProfile) -> list[tuple]:
    """(attempt id, scaled score, submitted_at, result, grade sections) of the caller's usable full mocks, newest
    first: the profile's mock preset, tests placement, not practice, in the exam course, `graded` (never void), not a
    preview, every section closed, each part with at least `SECTION_MIN_GRADED` answers, released and visible. One
    statement (at most `FORECAST_SCAN_MAX` rows)."""
    keys = profile.part_keys
    if not keys or not profile.mock_preset:
        return []
    closed = (select(func.count()).where(AttemptSection.attempt_id == Attempt.id, AttemptSection.closed_at.isnot(None))
              .scalar_subquery())
    open_section = exists().where(AttemptSection.attempt_id == Attempt.id, AttemptSection.closed_at.is_(None))
    rows = db.execute(
        select(Attempt.id, AttemptGrade.display_value, Attempt.submitted_at, Attempt.result, AttemptGrade.sections)
        .select_from(Attempt).join(Assessment, Assessment.id == Attempt.assessment_id)
        .join(Submission, _submission_join())
        .join(AttemptGrade, AttemptGrade.attempt_id == Attempt.id)
        .where(Attempt.user_id == uid, Attempt.course_id == exam.id, Attempt.is_preview.is_(False),
               Attempt.is_practice.is_(False), Attempt.status == "graded", Assessment.deleted_at.is_(None),
               Assessment.preset == profile.mock_preset, Assessment.is_practice.is_(False),
               func.coalesce(Assessment.placement, "tests") == "tests", AttemptGrade.display_value.isnot(None),
               _released(now), closed >= len(keys), ~open_section)
        .order_by(Attempt.submitted_at.desc(), Attempt.id.desc()).limit(FORECAST_SCAN_MAX)
    ).all()
    out = []
    for aid, value, at, result, grade_sections in rows:
        stored = {s.get("key"): s for s in (result or {}).get("sections", []) if isinstance(s, dict)}
        if all(int((stored.get(k) or {}).get("answered") or 0) >= SECTION_MIN_GRADED for k in keys):
            out.append((aid, value, at, result, grade_sections))
    return out


# ------------------------------------------------------------------ free next (Q3)

def _open_mistakes(db: Session, uid: str, visible: dict) -> bool:
    """Open mistakes in any of the exam's courses (`progress.count_open` per course that has a visible assessment;
    bounded by the courses)."""
    by_course: dict = {}
    for a in visible.values():
        by_course.setdefault(a.course_id, []).append(a.id)
    return any(progress.count_open(db, uid, cid, ids) > 0 for cid, ids in by_course.items())


def _free_next(db: Session, exam: Course, uid: str, *, rows: list, gate: Gate, parts: list, visible: dict,
               linked: list, lock_paid: bool, profile: ExamProfile,
               plan_items: Optional[list] = None) -> Optional[sch.SpaceStepOut]:
    """The first available of: a free mock not taken (or taken longest ago), a free section practice set (the weakest
    rated part first, then the profile's part order), mistakes review, a free lesson not done (D4: with a plan, the
    first free one along the plan, `known` skipped; `plan_items` = `_plan_items`' rows)."""
    row, _status = _pick_mock(rows, free_only=True)
    if row is not None:
        return sch.SpaceStepOut(kind="mock", course_id=exam.id, assessment_id=row.id, title=row.title,
                                subject="mock", last_at=row.last)
    if not gate.locked(is_practice=True, access_tier=None):
        rated = sorted((p for p in parts if p.accuracy.rated and p.accuracy.value is not None),
                       key=lambda p: p.accuracy.value)
        order = [p.key for p in rated] + [k for k in profile.part_keys if k not in {p.key for p in rated}]
        for section in order:
            found = _section_practice(db, exam, section)
            if found is not None:
                return sch.SpaceStepOut(kind="practice", course_id=exam.id, assessment_id=found.assessment_id,
                                        subject=section)
    if _open_mistakes(db, uid, visible):
        return sch.SpaceStepOut(kind="mistakes", course_id=exam.id)
    if plan_items is not None:
        return _plan_step(plan_items, linked, profile, lock_paid=lock_paid, free_only=True)
    return _path_step(db, uid, linked, profile, lock_paid=lock_paid, free_only=True)


# ------------------------------------------------------------------ the read

def _forecast(db: Session, usable: list, now: datetime, profile: ExamProfile) -> Optional[fc.Forecast]:
    """The band on the scale of the profile's scale preset (read only when a usable mock exists; cached)."""
    if not usable:
        return None
    lo, hi = preset_scale(db, profile.scale_preset)
    if lo is None or hi is None:
        return None
    return fc.forecast(usable, now, scale=(int(lo), int(hi)))


def space(db: Session, exam: Course, user: User, *, now: datetime) -> sch.ExamSpaceOut:
    profile = template_profile(exam)
    if profile is None:  # an exam-prep template without a profile: no space (the router checked `is_exam_prep`)
        raise NotFound("Not available for this course", code="exam_prep_not_available")
    uid = user.id
    courses = [exam.id]  # one course per exam: the path is the exam's own modules
    gate = access.course_gate(db, exam, uid, now=now)
    lock_paid = not gate.has_pass and not gate.test_student and not getattr(user, "is_test_student", False)
    rows = _mock_rows(db, exam, uid, now, gate, profile)
    mock = _mock_card(db, exam, uid, now, rows)
    visible = progress.visible_assessments_in(db, courses, uid, now)
    parts = _parts(_lessons_by_part(db, uid, courses, profile),
                   _accuracy_by_part(db, uid, courses, visible, now, profile), profile)
    usable = _usable_mocks(db, exam, uid, now, profile)
    band = _forecast(db, usable, now, profile)
    plan, built = _plan_head(db, exam, uid, profile) if plan_gate.enabled(db, uid) else (None, False)  # D4
    plan_items: Optional[list] = None

    step: Optional[sch.SpaceStepOut] = None
    if mock.status == "in_progress":
        step = sch.SpaceStepOut(kind="resume", course_id=exam.id, attempt_id=mock.attempt_id,
                                assessment_id=mock.assessment_id, title=mock.title, subject="mock",
                                minutes=mock.minutes)
    else:
        resume = _open_attempt(db, exam, uid, gate)
        if resume is not None:
            step = sch.SpaceStepOut(kind="resume", course_id=exam.id, attempt_id=resume.attempt_id,
                                    assessment_id=resume.assessment_id, title=resume.title)
    if step is None and built:  # D4: «Далее» along the plan
        plan_items = _plan_items(db, uid, exam, courses, profile)
        step = _plan_step(plan_items, courses, profile, lock_paid=lock_paid, db=db)
    step = step or (_path_step(db, uid, courses, profile, lock_paid=lock_paid) if not built else None)
    if step is None and mock.status in ("not_started", "done") and mock.available:
        step = _mock_step(mock, exam, last_at=mock.last.at if mock.last else None)
    step = step or sch.SpaceStepOut(kind="open_path")
    free = None
    if step.locked or step.kind == "open_path":
        if built and plan_items is None:
            plan_items = _plan_items(db, uid, exam, courses, profile)
        free = _free_next(db, exam, uid, rows=rows, gate=gate, parts=parts, visible=visible, linked=courses,
                          lock_paid=lock_paid, profile=profile, plan_items=plan_items)
    return sch.ExamSpaceOut(
        exam_course_id=exam.id, next=step, free_next=free, mock=mock, parts=parts,
        forecast=sch.ForecastOut(low=band.low, high=band.high, based_on=band.based_on, newest_at=band.newest_at)
        if band else None,
        forecast_stale=band is None and fc.stale(usable, now), plan=plan)


__all__ = ["space"]
