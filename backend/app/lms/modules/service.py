"""Modules and items (PHASE_8A_DESIGN 5.2, 6.4, 7.1).

Every write: `course:content.manage`, then `lock_course` (the course row FOR UPDATE serializes structure writes; last
write wins, no `rev`), one transaction, `rules_version += 1` on every affected module (invariant 6; a publish change
of a module also bumps its dependents). Prerequisites always point to a live, earlier module of the same course
(invariant 2): `set_prerequisites`, `reorder_modules` and `restore_module` refuse anything else with 422.

Read models: the staff outline (never evaluated, warnings computed), the student outline (evaluated through
`evaluator`, allow-listed shapes) and the org admin outline (student shape, `state = None`, no one's progress)."""
from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Iterable, Optional
from urllib.parse import urlparse

from sqlalchemy import and_, delete, func, or_, select, true, union, update
from sqlalchemy.orm import Session, object_session

from app.core.authz import A, AuthzContext
from app.lms.core import clock, ratelimit
from app.lms.core.errors import Conflict, NotFound, ValidationFailed
from app.lms.courses import service as course_svc
from app.lms.courses.models import Course
from app.lms.enrollments.models import not_test_enrollment
from app.lms.modules import evaluator as ev_mod
from app.lms.modules import ids
from app.lms.modules import schemas as sch
from app.lms.modules.plan import display_title, subject_of
from app.lms.taxonomy import ExamProfile, profile_for
from app.lms.taxonomy import topics as topics_svc  # G2
from app.lms.modules.video import parse_video
from app.lms.modules.models import (
    CourseModule, CourseStage, ItemCompletionRequirement, ItemRequirementStatus, ModuleItem, ModulePrerequisite,
    ModuleProgress,
)

STAFF_ROLES = ("teacher", "assistant")


# =========================================================================== errors and loaders

def module_not_found() -> NotFound:
    return NotFound("Module not found", code="module_not_found")


def item_not_found() -> NotFound:
    return NotFound("Module item not found", code="module_item_not_found")


def _invalid(msg: str, code: str, details=None) -> ValidationFailed:
    return ValidationFailed(msg, code=code, details=details)


def is_staff(ctx: AuthzContext, course: Course) -> bool:
    return ctx.role_for(course.id) in STAFF_ROLES


def _manage(db: Session, ctx: AuthzContext, course: Course) -> Course:
    course_svc.require_course(ctx, A.CONTENT_MANAGE, course)
    course_svc.assert_not_sandbox(course)  # Phase 8b fix L4: no course structure in a template sandbox
    return course_svc.lock_course(db, course)


def load_module(db: Session, course: Course, module_id: uuid.UUID, *, include_deleted: bool = False) -> CourseModule:
    stmt = select(CourseModule).where(CourseModule.id == module_id, CourseModule.course_id == course.id)
    if not include_deleted:
        stmt = stmt.where(CourseModule.deleted_at.is_(None))
    m = db.execute(stmt.execution_options(populate_existing=True)).scalar_one_or_none()
    if m is None:
        raise module_not_found()
    return m


def load_item(db: Session, module: CourseModule, item_id: uuid.UUID) -> ModuleItem:
    it = db.execute(select(ModuleItem).where(ModuleItem.id == item_id, ModuleItem.module_id == module.id,
                                             ModuleItem.deleted_at.is_(None))
                    .execution_options(populate_existing=True)).scalar_one_or_none()
    if it is None:
        raise item_not_found()
    return it


def _live_modules(db: Session, course: Course) -> list[CourseModule]:
    return list(db.execute(select(CourseModule).where(CourseModule.course_id == course.id,
                                                      CourseModule.deleted_at.is_(None))
                           .order_by(CourseModule.position, CourseModule.id)
                           .execution_options(populate_existing=True)).scalars())


def _live_items(db: Session, module_id: uuid.UUID) -> list[ModuleItem]:
    return list(db.execute(select(ModuleItem).where(ModuleItem.module_id == module_id,
                                                    ModuleItem.deleted_at.is_(None))
                           .order_by(ModuleItem.position, ModuleItem.id)
                           .execution_options(populate_existing=True)).scalars())


def _bump(db: Session, module_ids: Iterable[uuid.UUID]) -> None:
    """`rules_version += 1` in SQL (never from a possibly stale attribute)."""
    targets = list({m for m in module_ids if m is not None})
    if not targets:
        return
    t = CourseModule.__table__
    db.execute(update(t).where(t.c.id.in_(targets)).values(rules_version=t.c.rules_version + 1))


def _dependents(db: Session, module_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
    targets = list(module_ids)
    if not targets:
        return set()
    return set(db.execute(select(ModulePrerequisite.module_id)
                          .where(ModulePrerequisite.prerequisite_module_id.in_(targets))).scalars())


def _transitive_dependents(db: Session, course: Course, module_id: uuid.UUID) -> set[uuid.UUID]:
    edges: dict[uuid.UUID, set] = {}
    course_modules = select(CourseModule.id).where(CourseModule.course_id == course.id)
    for mid, pid in db.execute(select(ModulePrerequisite.module_id, ModulePrerequisite.prerequisite_module_id)
                               .where(ModulePrerequisite.module_id.in_(course_modules))):
        edges.setdefault(pid, set()).add(mid)
    seen, todo = {module_id}, [module_id]
    while todo:
        for nxt in edges.get(todo.pop(), ()):
            if nxt not in seen:
                seen.add(nxt)
                todo.append(nxt)
    return seen


def _place(rows: list, row, position: Optional[int]) -> list:
    """Insert `row` at 1-based `position` (None or beyond the end: append) and rewrite dense positions."""
    rows = [r for r in rows if r.id != row.id]
    idx = len(rows) if position is None else max(0, min(position - 1, len(rows)))
    rows.insert(idx, row)
    for i, r in enumerate(rows, start=1):
        if r.position != i:
            r.position = i
    return rows


def _place_group(rows: list, group: list, position: Optional[int]) -> list:
    """`_place` for a lesson: `group[0]` at 1-based `position` among the other rows, the rest of `group` right after."""
    ids_ = {r.id for r in group}
    rows = [r for r in rows if r.id not in ids_]
    idx = len(rows) if position is None else max(0, min(position - 1, len(rows)))
    rows[idx:idx] = group
    _redense(rows)
    return rows


def _redense(rows: list) -> None:
    for i, r in enumerate(rows, start=1):
        if r.position != i:
            r.position = i


def _check_url(url: str) -> str:
    value = url.strip()
    parsed = urlparse(value)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc or any(c.isspace() for c in value):
        raise _invalid("Only http(s) links are allowed", ids.E_URL_INVALID, [{"loc": ["url"], "msg": "invalid url"}])
    return value


def _check_requirement(kind: str, req: Optional[sch.RequirementIn]) -> None:
    if req is None:
        return
    if kind == "header" or (req.type in ids.ASSIGNMENT_ONLY_REQUIREMENTS and kind != "assignment"):
        raise _invalid("This requirement does not fit the item", ids.E_REQUIREMENT_KIND_MISMATCH,
                       {"kind": kind, "type": req.type})


def _check_target(db: Session, course: Course, data: sch.ItemIn) -> None:
    """The target must be a live row of this course (404 as everywhere else)."""
    if data.kind == "page":
        from app.lms.pages.models import Page

        ok = db.execute(select(Page.id).where(Page.id == data.page_id, Page.course_id == course.id,
                                              Page.deleted_at.is_(None))).first()
        if ok is None:
            raise NotFound("Page not found", code="page_not_found")
    elif data.kind == "file":
        from app.lms.course_files.models import CourseFile

        ok = db.execute(select(CourseFile.id).where(CourseFile.id == data.file_id, CourseFile.course_id == course.id,
                                                    CourseFile.deleted_at.is_(None))).first()
        if ok is None:
            raise NotFound("Course file not found", code="course_file_not_found")
    elif data.kind == "assignment":
        from app.lms.assignments import handins, scopes

        if db.execute(scopes.one(course.id, data.assignment_id)).scalar_one_or_none() is None:
            raise handins.assignment_not_found()
    elif data.kind == "video":
        _live_video(db, course, data.video_id)


def _live_video(db: Session, course: Course, video_id: uuid.UUID):
    """LESSON_VIDEOS V2: a live video of this course (404 `video_not_found`)."""
    from app.lms.course_videos import service as video_svc

    return video_svc.load(db, course, video_id)


def video_item_duration(duration_s: Optional[int]) -> Optional[int]:
    """The video's duration stored on its item (`module_items.duration_s`, so SQL lesson aggregates see it) when it
    fits the column's range; the read models use the video's own value either way."""
    if duration_s is not None and ids.DURATION_S_MIN <= duration_s <= ids.DURATION_S_MAX:
        return duration_s
    return None


def item_duration(r: ev_mod.ItemRow) -> Optional[int]:
    """A row's lesson length: a video item's is its file's (LESSON_VIDEOS V3), others the typed `duration_s`."""
    if r.kind == "video":
        return r.video_duration_s
    return r.item.duration_s


def _limit(what: str, maximum: int) -> ValidationFailed:
    return _invalid(f"Too many {what}", ids.E_LIMIT_REACHED, {"what": what, "max": maximum})


def _utc(dt):
    return ev_mod.utc(dt)


# --- F5a begin --- (COURSE_LESSONS_DESIGN 2, 3, 5: lesson durations and Pro modules)

def is_platform_course(db: Session, course: Course) -> bool:
    """The course's organization tree is the platform organization's (one statement)."""
    from app.lms.access.service import is_platform_path
    from app.lms.organizations.models import Organization

    path = db.execute(select(Organization.path).where(Organization.id == course.organization_id)).scalar()
    return is_platform_path(path)


def _check_tier(db: Session, course: Course, tier: Optional[str]) -> None:
    """Owner 2026-11-07: the Pro switch exists only in platform courses (422 elsewhere; `free` is always accepted)."""
    if tier == "paid" and not is_platform_course(db, course):
        raise _invalid("Pro modules exist only in platform courses", "validation_failed",
                       [{"loc": ["access_tier"], "msg": "paid only in platform courses"}])


def _check_duration(kind: str, duration_s: Optional[int]) -> None:
    if duration_s is not None and kind not in ids.DURATION_KINDS:
        raise _invalid("A duration fits only a lesson (page, file or link)", "validation_failed",
                       [{"loc": ["duration_s"], "msg": f"no duration on a {kind} item"}])


def has_paid_module(st: ev_mod.Structure) -> bool:
    return any(m.published and m.access_tier == "paid" for m in st.modules)


def tier_gated(db: Session, course: Course, user_id: str, st: Optional[ev_mod.Structure] = None) -> bool:
    """Whether Pro modules lock for this student here: the S3 `Gate` (platform course, no active pass, not a test
    student). No statement when the course has no published `paid` module."""
    if st is not None and not has_paid_module(st):
        return False
    from app.lms.access import service as access

    return access.course_gate(db, course, user_id).gated


def lesson_where():
    """THE lesson rule (one definition; course cards, catalog, «Уроки» entry, exam space parts, hub exam cards, plan
    coverage): a live, published `page|file|url|video` item of a live, published module whose target is published and
    live, and that is not attached to another item (`lesson_item_id IS NULL`: a video or check attached to a page is
    part of that lesson, never a lesson of its own). Conditions over `ModuleItem` joined to its `CourseModule` and LEFT
    JOINed to its `Page` and `CourseFile`; the caller adds the course condition."""
    from app.lms.course_files.models import CourseFile
    from app.lms.pages.models import Page

    return (CourseModule.deleted_at.is_(None), CourseModule.published.is_(True), ModuleItem.deleted_at.is_(None),
            ModuleItem.published.is_(True), ModuleItem.kind.in_(ids.LESSON_KINDS), ModuleItem.lesson_item_id.is_(None),
            or_(ModuleItem.kind.in_(("url", "video")),  # a video cannot be deleted while an item uses it
                and_(ModuleItem.kind == "page", Page.published.is_(True), Page.deleted_at.is_(None)),
                and_(ModuleItem.kind == "file", CourseFile.published.is_(True), CourseFile.deleted_at.is_(None))))


def lesson_from(q):
    """`q` (a select over `ModuleItem`) joined as `lesson_where` reads it: the module, the page and the file."""
    from app.lms.course_files.models import CourseFile
    from app.lms.pages.models import Page

    return (q.join(CourseModule, CourseModule.id == ModuleItem.module_id)
            .outerjoin(Page, Page.id == ModuleItem.page_id)
            .outerjoin(CourseFile, CourseFile.id == ModuleItem.file_id))


def lesson_exists(course_id_expr):
    """EXISTS a lesson (`lesson_where`) of the course. `course_id_expr` may be a value or a correlated column (home)."""
    return (lesson_from(select(ModuleItem.id).select_from(ModuleItem))
            .where(CourseModule.course_id == course_id_expr, *lesson_where()).exists())


def _assignment_ref(match, tier_cond, *, via_assessment: bool = False):
    """EXISTS a live, published item of a live, published module (`tier_cond`) whose assignment matches `match`.
    `via_assessment` joins the assignment so `match` can name the quiz (`Assignment.assessment_id`) in the same
    EXISTS: the caller's assessment then correlates one level up (a nested scalar subquery would not correlate)."""
    q = select(ModuleItem.id).join(CourseModule, CourseModule.id == ModuleItem.module_id)
    if via_assessment:
        from app.lms.assignments.models import Assignment

        q = q.join(Assignment, Assignment.id == ModuleItem.assignment_id)
    return (q.where(match, ModuleItem.deleted_at.is_(None), ModuleItem.published.is_(True),
                    CourseModule.deleted_at.is_(None), CourseModule.published.is_(True), tier_cond)
            .exists())


def pro_only_assignment(assignment_id_expr):
    """SQL: the assignment is referenced by a live, published item of a live, published Pro (`paid`) module and by
    no such item of a free module (the `require_access` rule before the module evaluation). Correlates with the
    caller's `assignment_id_expr` (a column or a scalar subquery)."""
    match = ModuleItem.assignment_id == assignment_id_expr
    return and_(_assignment_ref(match, CourseModule.access_tier == "paid"),
                ~_assignment_ref(match, CourseModule.access_tier != "paid"))


def pro_only_assessment(model):
    """`pro_only_assignment` for a quiz (an Assessment entity or alias): through its mirrored assignment
    (`Assignment.assessment_id`), joined inside each EXISTS so `model` correlates with the caller's query."""
    from app.lms.assignments.models import Assignment

    match = Assignment.assessment_id == model.id
    return and_(_assignment_ref(match, CourseModule.access_tier == "paid", via_assessment=True),
                ~_assignment_ref(match, CourseModule.access_tier != "paid", via_assessment=True))

def held_assessment(model):
    """SQL: a live, published item of a live, published module (any tier) holds the quiz `model` (sux-fix1: a lesson
    check no module holds keeps its own `access_tier`)."""
    from app.lms.assignments.models import Assignment

    return _assignment_ref(Assignment.assessment_id == model.id, true(), via_assessment=True)
# --- F5a end ---


# --- STUDENT_STEP1 S1 begin --- (STUDENT_STEP1_DESIGN 2, 3: stages, subjects, lesson links; never a rules bump)

# G2 / D1: topics (with roles) are no gating rule either
PLAN_ONLY_MODULE_FIELDS = frozenset({"subject", "stage_id", "topic_ids", "topics"})
PLAN_ONLY_ITEM_FIELDS = frozenset({"lesson_item_id", "topic_ids", "topics"})
TOPIC_FIELDS = frozenset({"topic_ids", "topics"})


def _topic_links(data) -> Optional[list]:
    """D1: the `[(topic id, role)]` a module / item write sends (`topics` with roles, or G2's all-primary `topic_ids`);
    None when it sends neither."""
    fields = data.model_fields_set
    if "topics" in fields:
        return [(t.topic_id, t.role) for t in data.topics or []]
    if "topic_ids" in fields:
        return [(t, "primary") for t in data.topic_ids or []]
    return None


def _topic_field(data) -> str:
    return "topic_ids" if "topic_ids" in data.model_fields_set else "topics"


def stage_not_found() -> NotFound:
    return NotFound("Stage not found", code=ids.E_STAGE_NOT_FOUND)


def lesson_link_invalid(reason: str) -> ValidationFailed:
    return _invalid("This item cannot be part of that lesson", ids.E_LESSON_LINK_INVALID, {"reason": reason})


def lesson_linked() -> Conflict:
    return Conflict("The item is part of a lesson; detach it first", code=ids.E_LESSON_LINKED)


def _check_stage(db: Session, course: Course, stage_id: Optional[uuid.UUID]) -> None:
    """A module's stage: a stage of this course (404 `stage_not_found`; another course's: 422 `stage_other_course`)."""
    if stage_id is None:
        return
    course_id = db.execute(select(CourseStage.course_id).where(CourseStage.id == stage_id)).scalar_one_or_none()
    if course_id is None:
        raise stage_not_found()
    if course_id != course.id:
        raise _invalid("The stage belongs to another course", ids.E_STAGE_OTHER_COURSE,
                       [{"loc": ["stage_id"], "msg": "stage of another course"}])


def _check_subject(db: Session, course: Course, subject: Optional[str]) -> None:
    """G0/G1 (COURSE_GENERALITY_AUDIT 4.4): a module subject only in a course with an exam profile (ORT and the lesson
    courses linked to it) and only one of its subjects; elsewhere a non-null subject is 422 `subject_not_available`
    (null always clears)."""
    if subject is None:
        return
    profile = profile_for(db, course)
    if profile is None or profile.subject(subject) is None:
        raise _invalid("This course has no lesson subjects", ids.E_SUBJECT_NOT_AVAILABLE,
                       [{"loc": ["subject"], "msg": "subjects are not available in this course"}])


def _stages(db: Session, course: Course) -> list[CourseStage]:
    return list(db.execute(select(CourseStage).where(CourseStage.course_id == course.id)
                           .order_by(CourseStage.position, CourseStage.id)
                           .execution_options(populate_existing=True)).scalars())


def _load_stage(db: Session, course: Course, stage_id: uuid.UUID) -> CourseStage:
    s = db.execute(select(CourseStage).where(CourseStage.id == stage_id, CourseStage.course_id == course.id)
                   .execution_options(populate_existing=True)).scalar_one_or_none()
    if s is None:
        raise stage_not_found()
    return s


def _stage_counts(db: Session, course: Course) -> dict:
    return dict(db.execute(select(CourseModule.stage_id, func.count())
                           .where(CourseModule.course_id == course.id, CourseModule.deleted_at.is_(None),
                                  CourseModule.stage_id.isnot(None))
                           .group_by(CourseModule.stage_id)).all())


def _stage_out(s: CourseStage, counts: dict) -> sch.StageOut:
    return sch.StageOut(id=s.id, position=s.position, title=dict(s.title or {}), modules_count=int(counts.get(s.id, 0)))


def list_stages(db: Session, ctx: AuthzContext, course: Course) -> sch.StagesOut:
    """`GET _C/stages` (staff): every stage by position (<= 30, no cursor)."""
    course_svc.require_course(ctx, A.CONTENT_MANAGE, course)
    counts = _stage_counts(db, course)
    return sch.StagesOut(stages=[_stage_out(s, counts) for s in _stages(db, course)])


def stage_out_for(db: Session, course: Course, stage_id: uuid.UUID) -> sch.StageOut:
    return _stage_out(_load_stage(db, course, stage_id), _stage_counts(db, course))


def create_stage(db: Session, ctx: AuthzContext, course: Course, data: sch.StageIn) -> CourseStage:
    _manage(db, ctx, course)
    stages = _stages(db, course)
    if len(stages) >= ids.STAGES_PER_COURSE_MAX:
        raise _limit("stages", ids.STAGES_PER_COURSE_MAX)
    s = CourseStage(course_id=course.id, title=dict(data.title), position=len(stages) + 1)
    db.add(s)
    db.flush()
    _place(stages, s, data.position)
    db.commit()
    return s


def update_stage(db: Session, ctx: AuthzContext, course: Course, stage_id: uuid.UUID,
                 data: sch.StageUpdateIn) -> CourseStage:
    _manage(db, ctx, course)
    s = _load_stage(db, course, stage_id)
    if "title" in data.model_fields_set:
        s.title = dict(data.title)
    db.commit()
    return s


def reorder_stages(db: Session, ctx: AuthzContext, course: Course, order: list[uuid.UUID]) -> None:
    _manage(db, ctx, course)
    stages = _stages(db, course)
    if len(order) != len(set(order)) or set(order) != {s.id for s in stages}:
        raise _invalid("ids must list every stage exactly once", ids.E_ORDER_INCOMPLETE)
    by_id = {s.id: s for s in stages}
    _redense([by_id[i] for i in order])
    db.commit()


def delete_stage(db: Session, ctx: AuthzContext, course: Course, stage_id: uuid.UUID) -> None:
    """Its modules (live or deleted) become ungrouped in one UPDATE; the stage row is removed; positions re-densed."""
    _manage(db, ctx, course)
    s = _load_stage(db, course, stage_id)
    t = CourseModule.__table__
    db.execute(update(t).where(t.c.stage_id == s.id).values(stage_id=None))
    db.execute(delete(CourseStage).where(CourseStage.id == s.id))
    db.flush()
    _redense(_stages(db, course))
    db.commit()


def _is_lesson_quiz(db: Session, assignment_id: Optional[uuid.UUID]) -> bool:
    from app.lms.assessments.models import Assessment
    from app.lms.assignments.models import Assignment

    if assignment_id is None:
        return False
    placement = db.execute(select(Assessment.placement).join(Assignment, Assignment.assessment_id == Assessment.id)
                           .where(Assignment.id == assignment_id, Assignment.kind == "quiz")).scalar_one_or_none()
    return placement == "lesson"


def _check_lesson_link(db: Session, module: CourseModule, owner_id: uuid.UUID, *, kind: str,
                       assignment_id: Optional[uuid.UUID], item_id: Optional[uuid.UUID] = None) -> None:
    """2, invariants: the owner is a live page item of the same module that is not itself attached; the item is a
    video or a lesson-placement quiz; the owner keeps <= 1 video and <= 1 check (422 `lesson_link_invalid`)."""
    if item_id is not None and owner_id == item_id:
        raise lesson_link_invalid(ids.LINK_SELF)
    owner = db.execute(select(ModuleItem).where(ModuleItem.id == owner_id, ModuleItem.module_id == module.id,
                                                ModuleItem.deleted_at.is_(None))).scalar_one_or_none()
    if owner is None:
        raise lesson_link_invalid(ids.LINK_NOT_SAME_MODULE)
    if owner.kind != "page":
        raise lesson_link_invalid(ids.LINK_OWNER_NOT_PAGE)
    if owner.lesson_item_id is not None:
        raise lesson_link_invalid(ids.LINK_OWNER_ATTACHED)
    if kind == "video":
        slot = "video"
    elif kind == "assignment" and _is_lesson_quiz(db, assignment_id):
        slot = "assignment"
    else:
        raise lesson_link_invalid(ids.LINK_KIND_NOT_ATTACHABLE)
    taken = db.execute(select(ModuleItem.id).where(
        ModuleItem.module_id == module.id, ModuleItem.lesson_item_id == owner.id, ModuleItem.deleted_at.is_(None),
        ModuleItem.kind == slot, *([ModuleItem.id != item_id] if item_id is not None else [])).limit(1)).first()
    if taken is not None:
        raise lesson_link_invalid(ids.LINK_OWNER_HAS_VIDEO if slot == "video" else ids.LINK_OWNER_HAS_CHECK)


def assert_no_lesson_link(db: Session, assessment_id: uuid.UUID) -> None:
    """3: `placement: tests` is refused (409 `lesson_linked`) while a live attached item references the quiz."""
    from app.lms.assignments.models import Assignment

    hit = db.execute(select(ModuleItem.id).join(Assignment, Assignment.id == ModuleItem.assignment_id)
                     .where(Assignment.assessment_id == assessment_id, ModuleItem.lesson_item_id.isnot(None),
                            ModuleItem.deleted_at.is_(None)).limit(1)).first()
    if hit is not None:
        raise lesson_linked()
# --- STUDENT_STEP1 S1 end ---


# =========================================================================== modules

def create_module(db: Session, ctx: AuthzContext, course: Course, data: sch.ModuleIn) -> CourseModule:
    _manage(db, ctx, course)
    _check_tier(db, course, data.access_tier)
    _check_stage(db, course, data.stage_id)  # STUDENT_STEP1
    _check_subject(db, course, data.subject)  # G0
    links = topics_svc.check_links(db, course, _topic_links(data), field_name=_topic_field(data))  # G2, D1 roles
    live = _live_modules(db, course)
    if len(live) >= ids.MODULES_PER_COURSE_MAX:
        raise _limit("modules", ids.MODULES_PER_COURSE_MAX)
    m = CourseModule(course_id=course.id, title=dict(data.title), position=len(live) + 1,
                     published=data.published, unlock_at=_utc(data.unlock_at), sequential=data.sequential,
                     completion_mode=data.completion_mode, rules_version=1, created_by_id=ctx.user.id,
                     access_tier=data.access_tier, subject=data.subject, stage_id=data.stage_id)
    db.add(m)
    if links:
        db.flush()
        topics_svc.set_links(db, topics_svc.MODULE_LINKS, m.id, links)
    db.commit()
    return m


def update_module(db: Session, ctx: AuthzContext, course: Course, module_id: uuid.UUID,
                  data: sch.ModuleUpdateIn) -> CourseModule:
    _manage(db, ctx, course)
    m = load_module(db, course, module_id)
    fields = data.model_fields_set
    if "access_tier" in fields:
        _check_tier(db, course, data.access_tier)
    if "stage_id" in fields:
        _check_stage(db, course, data.stage_id)  # STUDENT_STEP1
    if "subject" in fields and data.subject != m.subject:
        _check_subject(db, course, data.subject)  # G0: resending the stored value is a no-op
    links = _topic_links(data)
    if links is not None:  # G2 / D1: replaces the links; an archived topic already linked may be resent
        topics_svc.set_links(db, topics_svc.MODULE_LINKS, m.id, topics_svc.check_links(
            db, course, links, current=topics_svc.current_module_topics(db, m.id), field_name=_topic_field(data)))
    published_changed = "published" in fields and bool(data.published) != bool(m.published)
    for f in fields:
        if f in TOPIC_FIELDS:
            continue
        v = getattr(data, f)
        if f == "title":
            v = dict(v)
        elif f == "unlock_at":
            v = _utc(v)
        setattr(m, f, v)
    db.flush()
    if not fields or fields - PLAN_ONLY_MODULE_FIELDS:  # STUDENT_STEP1: subject and stage are no gating rule (no bump)
        _bump(db, {m.id} | (_dependents(db, [m.id]) if published_changed else set()))
    db.commit()
    return m


def delete_module(db: Session, ctx: AuthzContext, course: Course, module_id: uuid.UUID) -> None:
    """Soft delete; items stay; prerequisites pointing to it are kept and ignored (staff warning)."""
    _manage(db, ctx, course)
    m = load_module(db, course, module_id)
    m.soft_delete(ctx.user.id)
    db.flush()
    _redense(_live_modules(db, course))
    _bump(db, {m.id} | _dependents(db, [m.id]))
    db.commit()


def restore_module(db: Session, ctx: AuthzContext, course: Course, module_id: uuid.UUID) -> CourseModule:
    """Back between its live prerequisites and its live dependents (before the first dependent, else at the end);
    422 `prerequisite_order` when they were reordered so that no such place exists."""
    _manage(db, ctx, course)
    m = load_module(db, course, module_id, include_deleted=True)
    if m.deleted_at is None:
        raise Conflict("Module is not deleted", code="not_deleted")
    live = _live_modules(db, course)
    if len(live) >= ids.MODULES_PER_COURSE_MAX:
        raise _limit("modules", ids.MODULES_PER_COURSE_MAX)
    pos = {x.id: i for i, x in enumerate(live, start=1)}
    prereq_ids = set(db.execute(select(ModulePrerequisite.prerequisite_module_id)
                                .where(ModulePrerequisite.module_id == m.id)).scalars())
    dependents = _dependents(db, [m.id])
    after = max([pos[p] for p in prereq_ids if p in pos], default=0)
    before = min([pos[d] for d in dependents if d in pos], default=len(live) + 1)
    if after >= before:
        pairs = [{"module_id": str(d), "prerequisite_module_id": str(m.id)} for d in dependents if d in pos
                 and pos[d] <= after] + [{"module_id": str(m.id), "prerequisite_module_id": str(p)}
                                         for p in prereq_ids if p in pos and pos[p] >= before]
        raise _invalid("The module cannot be restored in an order that keeps its prerequisites",
                       ids.E_PREREQUISITE_ORDER, {"pairs": pairs})
    m.restore()
    _place(live, m, before)
    db.flush()
    _bump(db, {m.id} | dependents)
    db.commit()
    return m


def reorder_modules(db: Session, ctx: AuthzContext, course: Course, order: list[uuid.UUID]) -> None:
    _manage(db, ctx, course)
    live = _live_modules(db, course)
    if len(order) != len(set(order)) or set(order) != {m.id for m in live}:
        raise _invalid("ids must list every live module exactly once", ids.E_ORDER_INCOMPLETE)
    new_pos = {mid: i for i, mid in enumerate(order, start=1)}
    broken = []
    course_modules = select(CourseModule.id).where(CourseModule.course_id == course.id)
    for mid, pid in db.execute(select(ModulePrerequisite.module_id, ModulePrerequisite.prerequisite_module_id)
                               .where(ModulePrerequisite.module_id.in_(course_modules))):
        if mid in new_pos and pid in new_pos and new_pos[pid] >= new_pos[mid]:
            broken.append({"module_id": str(mid), "prerequisite_module_id": str(pid)})
    if broken:
        raise _invalid("This order would put a prerequisite after its module", ids.E_PREREQUISITE_ORDER,
                       {"pairs": broken})
    moved = []
    for m in live:
        if m.position != new_pos[m.id]:
            m.position = new_pos[m.id]
            moved.append(m.id)
    db.flush()
    _bump(db, moved)
    db.commit()


def set_prerequisites(db: Session, ctx: AuthzContext, course: Course, module_id: uuid.UUID,
                      module_ids: list[uuid.UUID]) -> CourseModule:
    """Replace the set. New entries must be live, earlier modules of this course (422 `prerequisite_invalid`, never a
    silent drop); entries already present are kept as they are (a deleted one stays until removed)."""
    _manage(db, ctx, course)
    m = load_module(db, course, module_id)
    wanted = list(dict.fromkeys(module_ids))
    current = set(db.execute(select(ModulePrerequisite.prerequisite_module_id)
                             .where(ModulePrerequisite.module_id == m.id)).scalars())
    for pid in wanted:
        if pid in current:
            continue
        reason = None
        p = db.get(CourseModule, pid) if pid != m.id else m
        if pid == m.id:
            reason = ids.PREREQ_NOT_EARLIER
        elif p is None or p.course_id != course.id:
            reason = ids.PREREQ_NOT_SAME_COURSE
        elif p.deleted_at is not None:
            reason = ids.PREREQ_DELETED
        elif p.position >= m.position:
            reason = ids.PREREQ_NOT_EARLIER
        if reason is not None:
            raise _invalid("Invalid prerequisite", ids.E_PREREQUISITE_INVALID,
                           {"module_id": str(m.id), "prerequisite_module_id": str(pid), "reason": reason})
    drop = current - set(wanted)
    if drop:
        db.execute(delete(ModulePrerequisite).where(ModulePrerequisite.module_id == m.id,
                                                    ModulePrerequisite.prerequisite_module_id.in_(list(drop))))
    for pid in wanted:
        if pid not in current:
            db.add(ModulePrerequisite(module_id=m.id, prerequisite_module_id=pid))
    db.flush()
    _bump(db, [m.id])
    db.commit()
    return m


# =========================================================================== items

def add_item(db: Session, ctx: AuthzContext, course: Course, module_id: uuid.UUID, data: sch.ItemIn,
             *, commit: bool = True) -> ModuleItem:
    _manage(db, ctx, course)
    m = load_module(db, course, module_id)
    _check_requirement(data.kind, data.requirement)
    _check_duration(data.kind, data.duration_s)
    url = _check_url(data.url) if data.kind == "url" else None
    _check_target(db, course, data)
    duration_s = data.duration_s
    if data.kind == "video":
        duration_s = video_item_duration(_live_video(db, course, data.video_id).duration_s)
    if data.lesson_item_id is not None:  # STUDENT_STEP1: attach in the same call (the studio's upload)
        _check_lesson_link(db, m, data.lesson_item_id, kind=data.kind, assignment_id=data.assignment_id)
    items = _live_items(db, m.id)
    if len(items) >= ids.ITEMS_PER_MODULE_MAX:
        raise _limit("items", ids.ITEMS_PER_MODULE_MAX)
    it = ModuleItem(module_id=m.id, kind=data.kind, position=len(items) + 1, indent=data.indent,
                    title_override=dict(data.title_override) if data.title_override else None,
                    published=data.published, page_id=data.page_id, file_id=data.file_id,
                    assignment_id=data.assignment_id, url=url, duration_s=duration_s, video_id=data.video_id,
                    lesson_item_id=data.lesson_item_id)
    db.add(it)
    db.flush()
    _place(items, it, data.position)
    if data.requirement is not None:
        db.add(ItemCompletionRequirement(item_id=it.id, type=data.requirement.type,
                                         threshold=data.requirement.threshold))
    db.flush()
    _bump(db, [m.id])
    if commit:
        db.commit()
    return it


def update_item(db: Session, ctx: AuthzContext, course: Course, module_id: uuid.UUID, item_id: uuid.UUID,
                data: sch.ItemUpdateIn) -> ModuleItem:
    _manage(db, ctx, course)
    m = load_module(db, course, module_id)
    it = load_item(db, m, item_id)
    fields = data.model_fields_set
    if "url" in fields:
        if it.kind != "url":
            raise _invalid("url only on a link item", "validation_failed", [{"loc": ["url"], "msg": "not a url item"}])
        it.url = _check_url(data.url)
    if "video_id" in fields:  # LESSON_VIDEOS V2: replace the file; the item (and its facts) stays
        if it.kind != "video":
            raise _invalid("video_id only on a video item", "validation_failed",
                           [{"loc": ["video_id"], "msg": "not a video item"}])
        video = _live_video(db, course, data.video_id)
        it.video_id = video.id
        it.duration_s = video_item_duration(video.duration_s)
    if "title_override" in fields:
        it.title_override = dict(data.title_override) if data.title_override else None
    if "indent" in fields:
        it.indent = data.indent
    if "published" in fields:
        it.published = data.published
    if "duration_s" in fields:
        _check_duration(it.kind, data.duration_s)
        it.duration_s = data.duration_s
    if "lesson_item_id" in fields:  # STUDENT_STEP1: attach (validated) or detach (`null`)
        if data.lesson_item_id is not None:
            _check_lesson_link(db, m, data.lesson_item_id, kind=it.kind, assignment_id=it.assignment_id,
                               item_id=it.id)
        it.lesson_item_id = data.lesson_item_id
    links = _topic_links(data)
    if links is not None:  # D1: the lesson's topics, page items only
        if links and it.kind != "page":
            raise _invalid("Topics only on a lesson page", topics_svc.E_ITEM_KIND_INVALID,
                           [{"loc": ["body", _topic_field(data)], "msg": "not a page item", "kind": it.kind}])
        topics_svc.set_links(db, topics_svc.ITEM_LINKS, it.id, topics_svc.check_links(
            db, course, links, current=topics_svc.current_links(db, topics_svc.ITEM_LINKS, it.id),
            field_name=_topic_field(data)))
    db.flush()
    if not fields or fields - PLAN_ONLY_ITEM_FIELDS:  # a lesson link is no gating rule (no bump)
        _bump(db, [m.id])
    db.commit()
    return it


def move_item(db: Session, ctx: AuthzContext, course: Course, module_id: uuid.UUID, item_id: uuid.UUID,
              data: sch.ItemMoveIn) -> ModuleItem:
    _manage(db, ctx, course)
    src = load_module(db, course, module_id)
    it = load_item(db, src, item_id)
    dst = src if data.module_id == src.id else load_module(db, course, data.module_id)
    if dst.id != src.id and it.lesson_item_id is not None:
        raise lesson_linked()  # STUDENT_STEP1: an attached video or check stays with its lesson (detach first)
    # Teacher outline 2026-12-13: a lesson page moves with its attached video and check (right after it, in their
    # order), within the module and to another one; the links stay valid (same module)
    parts = [r for r in _live_items(db, src.id) if r.lesson_item_id == it.id]
    group = [it, *parts]
    moved = {r.id for r in group}
    if dst.id == src.id:
        _place_group(_live_items(db, src.id), group, data.position)
    else:
        target = _live_items(db, dst.id)
        if len(target) + len(group) > ids.ITEMS_PER_MODULE_MAX:
            raise _limit("items", ids.ITEMS_PER_MODULE_MAX)
        for r in group:
            r.module_id = dst.id
        db.flush()  # the loaders below use populate_existing
        _redense([r for r in _live_items(db, src.id) if r.id not in moved])
        _place_group(target, group, data.position)
    db.flush()
    _bump(db, [src.id, dst.id])
    db.commit()
    return it


def reorder_items(db: Session, ctx: AuthzContext, course: Course, module_id: uuid.UUID,
                  order: list[uuid.UUID]) -> None:
    _manage(db, ctx, course)
    m = load_module(db, course, module_id)
    items = _live_items(db, m.id)
    if len(order) != len(set(order)) or set(order) != {i.id for i in items}:
        raise _invalid("ids must list every live item exactly once", ids.E_ORDER_INCOMPLETE)
    by_id = {i.id: i for i in items}
    _redense([by_id[i] for i in order])
    db.flush()
    _bump(db, [m.id])
    db.commit()


def delete_item(db: Session, ctx: AuthzContext, course: Course, module_id: uuid.UUID, item_id: uuid.UUID) -> None:
    """Requirement row first; facts and status rows stay (they count for nothing on a deleted item)."""
    _manage(db, ctx, course)
    m = load_module(db, course, module_id)
    it = load_item(db, m, item_id)
    db.execute(delete(ItemCompletionRequirement).where(ItemCompletionRequirement.item_id == it.id))
    t = ModuleItem.__table__  # STUDENT_STEP1: an owner's video and check become own rows (one UPDATE)
    db.execute(update(t).where(t.c.lesson_item_id == it.id).values(lesson_item_id=None))
    it.soft_delete(ctx.user.id)
    db.flush()
    _redense(_live_items(db, m.id))
    _bump(db, [m.id])
    db.commit()


def _stricter(old, new) -> bool:
    """A higher min score / percent (same type) is stricter; a lower or equal one keeps the remembered `met`."""
    return old is not None and new is not None and Decimal(new) > Decimal(old)


def set_requirement(db: Session, ctx: AuthzContext, course: Course, module_id: uuid.UUID, item_id: uuid.UUID,
                    data: sch.RequirementIn) -> ModuleItem:
    _manage(db, ctx, course)
    m = load_module(db, course, module_id)
    it = load_item(db, m, item_id)
    _check_requirement(it.kind, data)
    row = db.get(ItemCompletionRequirement, it.id, populate_existing=True)
    if row is None or row.type != data.type or _stricter(row.threshold, data.threshold):
        # A new, different or stricter requirement must not inherit the remembered `met` of the old one
        # (evaluator: `met = memory or now`). Drop the item's status rows in this transaction; the append-only facts
        # stay, so view / mark_done / submit are re-met from them on the next read. `module_progress` is left alone:
        # its state is monotone (invariant 4), so a module already completed stays completed and only a not-yet-
        # completed module sees the new rule (PHASE_8A_DESIGN 6.4; reapply relocks on purpose).
        db.execute(delete(ItemRequirementStatus).where(ItemRequirementStatus.item_id == it.id))
    if row is None:
        db.add(ItemCompletionRequirement(item_id=it.id, type=data.type, threshold=data.threshold))
    else:
        row.type, row.threshold = data.type, data.threshold
    db.flush()
    _bump(db, [m.id])
    db.commit()
    return it


def clear_requirement(db: Session, ctx: AuthzContext, course: Course, module_id: uuid.UUID,
                      item_id: uuid.UUID) -> ModuleItem:
    _manage(db, ctx, course)
    m = load_module(db, course, module_id)
    it = load_item(db, m, item_id)
    db.execute(delete(ItemCompletionRequirement).where(ItemCompletionRequirement.item_id == it.id))
    db.flush()
    _bump(db, [m.id])
    db.commit()
    return it


def create_quiz_item(db: Session, ctx: AuthzContext, course: Course, module_id: uuid.UUID, data):
    """7a `create_assignment(kind=quiz)` + `add_item`. The 7a/7c create path commits the assessment itself, so the
    module checks run first and a failed `add_item` soft-deletes the new quiz again (no orphan quiz). The item is
    published: the quiz's own publish state decides what students see (invariant 1). Preset (ORT) exams are not
    made here (409 `template_locked`; the 7c editor edits free quizzes)."""
    from app.lms.assignments import service as asvc

    course_svc.require_course(ctx, A.CONTENT_MANAGE, course)
    course_svc.assert_not_sandbox(course)  # Phase 8b fix L4: no course structure in a template sandbox
    if data.kind != "quiz" or data.quiz is None:
        raise _invalid("A module quiz needs kind quiz and the quiz body", "quiz_body_required",
                       [{"loc": ["kind"], "msg": "kind must be quiz"}])
    if data.quiz.preset not in (None, "none"):
        raise Conflict("Preset exams are not created from a module", code=ids.E_TEMPLATE_LOCKED,
                       details={"field": "preset"})
    m = load_module(db, course, module_id)
    if len(_live_items(db, m.id)) >= ids.ITEMS_PER_MODULE_MAX:
        raise _limit("items", ids.ITEMS_PER_MODULE_MAX)
    db.rollback()  # end the read transaction before the 7a create path (it commits on its own)
    a = asvc.create_assignment(db, ctx, course, data)
    try:
        it = add_item(db, ctx, course, module_id, sch.ItemIn(kind="assignment", assignment_id=a.id, published=True))
    except BaseException:
        db.rollback()
        from app.lms.assessments import builder

        builder.soft_delete_assessment(db, ctx, course, a.assessment_id)
        raise
    db.refresh(a)
    return it, a


# =========================================================================== re-apply (6.4)

def reapply(db: Session, ctx: AuthzContext, course: Course, module_id: Optional[uuid.UUID] = None,
            *, request=None) -> int:
    """Delete the progress caches for the course (or the module and its transitive dependents) and bump their
    `rules_version`: the only path that can relock. Returns the number of students whose caches were cleared."""
    course_svc.require_course(ctx, A.CONTENT_MANAGE, course)
    course_svc.assert_not_sandbox(course)  # Phase 8b fix L4: no course structure in a template sandbox
    ratelimit.enforce(f"module_reapply:{ctx.user.id}", ratelimit.module_reapply_limit())  # before any write
    course_svc.lock_course(db, course)
    if module_id is not None:
        load_module(db, course, module_id)
        scope = select(CourseModule.id).where(CourseModule.id.in_(list(_transitive_dependents(db, course, module_id))))
    else:
        scope = select(CourseModule.id).where(CourseModule.course_id == course.id)
    scope_ids = list(db.execute(scope).scalars())
    items = select(ModuleItem.id).where(ModuleItem.module_id.in_(scope_ids))
    students = union(
        select(ModuleProgress.enrollment_id).where(ModuleProgress.module_id.in_(scope_ids),
                                                   not_test_enrollment(ModuleProgress.enrollment_id)),
        select(ItemRequirementStatus.enrollment_id).where(ItemRequirementStatus.item_id.in_(items),
                                                          not_test_enrollment(ItemRequirementStatus.enrollment_id)),
    ).subquery()
    cleared = db.execute(select(func.count()).select_from(students)).scalar_one()
    db.execute(delete(ModuleProgress).where(ModuleProgress.module_id.in_(scope_ids)))
    db.execute(delete(ItemRequirementStatus).where(ItemRequirementStatus.item_id.in_(items)))
    _bump(db, scope_ids)
    from app.lms.audit import service as audit

    audit.record(db, actor=ctx.user, action=ids.AUDIT_MODULE_REAPPLY, target_type="course", target_id=str(course.id),
                 details={"module_id": str(module_id) if module_id is not None else None, "modules": len(scope_ids),
                          "cleared_students": cleared},
                 request=request)
    db.commit()
    return int(cleared)


# =========================================================================== read models

def _f(v) -> Optional[float]:
    return None if v is None else float(v)


def _item_warnings(r: ev_mod.ItemRow) -> list[sch.WarningOut]:
    out = []
    if r.kind in ids.TARGET_KINDS:
        if r.target_deleted:
            out.append(sch.WarningOut(code=ids.W_TARGET_DELETED, module_id=r.item.module_id, item_id=r.id))
        elif not r.target_published:
            out.append(sch.WarningOut(code=ids.W_TARGET_UNPUBLISHED, module_id=r.item.module_id, item_id=r.id))
        if r.req_type is not None and not r.target_visible:
            out.append(sch.WarningOut(code=ids.W_REQUIREMENT_ON_UNPUBLISHED_TARGET, module_id=r.item.module_id,
                                      item_id=r.id))
    return out


def item_staff_out(r: ev_mod.ItemRow, topics: Optional[list] = None) -> sch.ItemStaffOut:
    it = r.item
    target = None
    if it.kind in ids.TARGET_KINDS:
        target = sch.ItemTargetOut(title=r.target_title, published=r.target_published, deleted=r.target_deleted,
                                   language=r.language, assignment_kind=r.assignment_kind,
                                   assessment_id=r.assessment_id, placement=r.placement)
    return sch.ItemStaffOut(
        id=it.id, module_id=it.module_id, kind=it.kind, position=it.position, indent=it.indent,
        title_override=it.title_override, published=bool(it.published), page_id=it.page_id, file_id=it.file_id,
        assignment_id=it.assignment_id, url=it.url, video_id=it.video_id,
        requirement=sch.RequirementStaffOut(type=r.req_type, threshold=_f(r.threshold)) if r.req_type else None,
        target=target, warnings=_item_warnings(r), duration_s=item_duration(r), lesson_item_id=it.lesson_item_id,
        topics=[sch.TopicLinkOut(topic_id=t, role=role) for t, role in topics or []])


def _module_staff_out(st: ev_mod.Structure, m: CourseModule) -> sch.ModuleStaffOut:
    warnings = []
    for pid in st.prereqs.get(m.id, []):
        pm = st.by_id.get(pid)
        if pm is None:
            warnings.append(sch.WarningOut(code=ids.W_PREREQUISITE_DELETED, module_id=pid))
        elif not pm.published:
            warnings.append(sch.WarningOut(code=ids.W_PREREQUISITE_UNPUBLISHED, module_id=pid))
    if (m.access_tier or "free") == "paid" and m.deleted_at is None:  # §12.3.2: the first published module is Pro
        first = next((x for x in st.modules if x.published), None)
        if first is not None and first.id == m.id:
            warnings.append(sch.WarningOut(code=ids.W_FIRST_MODULE_PRO, module_id=m.id))
    visible = [r for r in st.items.get(m.id, []) if r.visible and r.kind != "header"]
    return sch.ModuleStaffOut(
        id=m.id, title=m.title or {}, position=m.position, published=bool(m.published), unlock_at=_utc(m.unlock_at),
        sequential=bool(m.sequential), completion_mode=m.completion_mode, rules_version=m.rules_version,
        prerequisites=list(st.prereqs.get(m.id, [])),
        items=[item_staff_out(r, _item_topics_of(st).get(r.id)) for r in st.items.get(m.id, [])],
        warnings=warnings, deleted_at=_utc(m.deleted_at), access_tier=m.access_tier or "free",
        duration_s=sum(item_duration(r) or 0 for r in visible),
        # STUDENT_STEP1 4.1: an attached video is part of its lesson, not a lesson of its own
        lessons_count=sum(1 for r in visible if r.kind in ids.LESSON_KINDS
                          and not (r.kind == "video" and r.lesson_item_id is not None)),
        subject=m.subject, stage_id=m.stage_id, topic_ids=[t for t, _ in _topics_of(st).get(m.id, [])],
        topics=[sch.TopicLinkOut(topic_id=t, role=role) for t, role in _topics_of(st).get(m.id, [])])


def _topics_of(st: ev_mod.Structure) -> dict:
    """G2 / D1: {module id: [(topic id, role)]} of the structure's modules (one query, cached on the structure)."""
    cache = st.__dict__
    if "_module_topics" not in cache:
        mods = st.modules + st.deleted_modules
        cache["_module_topics"] = topics_svc.links_of(object_session(st.course), topics_svc.MODULE_LINKS,
                                                      [m.id for m in mods])
    return cache["_module_topics"]


def _item_topics_of(st: ev_mod.Structure) -> dict:
    """D1: {item id: [(topic id, role)]} of the structure's page items (one query, cached on the structure)."""
    cache = st.__dict__
    if "_item_topics" not in cache:
        ids_ = [r.id for rows in st.items.values() for r in rows if r.kind == "page"]
        cache["_item_topics"] = topics_svc.links_of(object_session(st.course), topics_svc.ITEM_LINKS, ids_)
    return cache["_item_topics"]


def staff_outline(db: Session, course: Course, *, include_deleted: bool = False) -> sch.ModulesStaffOut:
    st = ev_mod.load_structure(db, course, include_deleted=include_deleted)
    return sch.ModulesStaffOut(modules=[_module_staff_out(st, m) for m in st.modules + st.deleted_modules],
                               is_platform_course=is_platform_course(db, course))  # F5c


def staff_module_out(db: Session, course: Course, module_id: uuid.UUID) -> sch.ModuleStaffOut:
    st = ev_mod.load_structure(db, course, include_deleted=True)
    m = next((x for x in st.modules + st.deleted_modules if x.id == module_id), None)
    if m is None:
        raise module_not_found()
    return _module_staff_out(st, m)


def staff_item_out(db: Session, course: Course, item_id: uuid.UUID) -> sch.ItemStaffOut:
    st = ev_mod.load_structure(db, course)
    for rows in st.items.values():
        for r in rows:
            if r.id == item_id:
                return item_staff_out(r, _item_topics_of(st).get(r.id))
    raise item_not_found()


def _link(r: ev_mod.ItemRow) -> Optional[sch.ItemLinkOut]:
    it = r.item
    if it.kind == "page":
        return sch.ItemLinkOut(page_id=it.page_id)
    if it.kind == "file":
        return sch.ItemLinkOut(file_id=it.file_id)
    if it.kind == "assignment":
        return sch.ItemLinkOut(assignment_id=it.assignment_id, assessment_id=r.assessment_id,
                               assignment_kind=r.assignment_kind, placement=r.placement)
    if it.kind == "url":
        return sch.ItemLinkOut(url=it.url)
    return None


def _gating_exempt(course: Course, r: ev_mod.ItemRow) -> bool:
    """8a UX M6: a quiz whose assessment the course template exempts from gating (ORT preset exams, `LOCK_GATING`)
    still starts inside a locked module (gate.require_access), so the student outline never shows it as locked.
    Same rule as `gate._ort_exempt`."""
    if r.kind != "assignment" or r.preset is None:
        return False
    from app.lms.templates import service as tpl
    from app.lms.templates.base import LOCK_GATING

    return tpl.is_locked(course, LOCK_GATING, preset=r.preset)


def item_done(ie: ev_mod.ItemEval, mem: Optional[ev_mod.Memory]) -> bool:
    """F5a (design 4): requirement -> met; no requirement: lesson -> a `viewed` fact, assignment -> a submission in
    `SUBMIT_MET_STATES`. Reported truthfully on a locked row too."""
    r = ie.row
    if r.kind == "header" or mem is None:
        return False
    if r.req_type is not None:
        return bool(ie.met)
    if r.kind == "assignment":
        sub = mem.subs.get(r.item.assignment_id)
        return sub is not None and sub.state in ids.SUBMIT_MET_STATES
    return r.id in mem.facts.viewed


def _item_student_out(course: Course, ie: ev_mod.ItemEval, *, evaluated: bool,
                      due_overrides: Optional[dict] = None, mem: Optional[ev_mod.Memory] = None,
                      tier_locked: bool = False) -> sch.ItemStudentOut:
    lang = course.default_language
    r = ie.row
    req = None
    if r.req_type is not None:
        req = sch.RequirementStudentOut(type=r.req_type, threshold=_f(r.threshold),
                                        met=bool(ie.met) if evaluated else False,
                                        best_score_percent=_f(ie.best) if evaluated else None)
    # an exempt item is open even in a locked module (the module itself may still read `locked`)
    exempt = _gating_exempt(course, r)
    rules_locked = bool(ie.locked) and not exempt if evaluated else False
    # F5a: a Pro module without a pass locks every row (ORT preset exams keep their own tier); a rule wins the reason
    access_locked = evaluated and tier_locked and not exempt and r.kind != "header"
    locked = rules_locked or access_locked
    reason = ids.REASON_MODULE if rules_locked else (ids.REASON_ACCESS if access_locked else None)
    # a locked item carries no destination (a url item would leak it before the gate opens); an assignment keeps
    # only its kind, which picks the row icon (quiz / file / text)
    link, title = _link(r), r.title(lang)
    if locked:
        link = sch.ItemLinkOut(assignment_kind=r.assignment_kind) if r.kind == "assignment" else None
        if r.kind == "url" and not r.item.title_override:
            title = {}  # the fallback title of a url item is the url itself (the UI shows "Untitled item")
    due = None if locked else (due_overrides or {}).get(r.item.assignment_id) or r.due_at
    # U7: a video lesson (allowlisted YouTube / Vimeo url); like the link, never on a locked row
    video = None
    if r.kind == "url" and not locked:
        parsed = parse_video(r.item.url)
        video = sch.VideoOut(**parsed) if parsed else None
    # LESSON_VIDEOS V3: a platform-hosted video; the URL comes only from `.../play`, never on a locked row
    video_file = None
    if r.kind == "video" and not locked and r.video_duration_s is not None:
        video_file = sch.VideoFileOut(duration_s=r.video_duration_s, has_captions=r.video_has_captions)
    done = item_done(ie, mem) if evaluated else False
    # redesign S4 (§7 Q4): viewed but not done (a requirement not met yet); owners also count their parts below
    started = evaluated and mem is not None and r.kind != "header" and not done and r.id in mem.facts.viewed
    return sch.ItemStudentOut(id=r.id, kind=r.kind, title=title, indent=r.item.indent,
                              locked=locked, requirement=req, link=link, due_at=_utc(due), video=video,
                              duration_s=item_duration(r) if r.kind != "header" else None,
                              done=done, locked_reason=reason, video_file=video_file, started=started)


def _subject_profile_of(st: ev_mod.Structure) -> Optional[ExamProfile]:
    """G1: the course's exam profile (`taxonomy.profile_for`), resolved once per structure."""
    cache = st.__dict__
    if "_subject_profile" not in cache:
        cache["_subject_profile"] = profile_for(object_session(st.course), st.course)
    return cache["_subject_profile"]


def module_student_out(st: ev_mod.Structure, me: ev_mod.ModuleEval, *, evaluated: bool = True,
                       due_overrides: Optional[dict] = None, mem: Optional[ev_mod.Memory] = None,
                       gated: bool = False) -> sch.ModuleStudentOut:
    """`gated`: the caller's S3 `Gate.gated` for the course (`tier_gated`); a `paid` module then locks for them."""
    from app.lms.modules.gate import lock_details

    m = me.module
    reasons = []
    if evaluated and me.state == "locked":
        reasons = [sch.LockReasonOut(**r) for r in lock_details(st, me)["reasons"]]
    tier_locked = bool(evaluated and gated and m.access_tier == "paid")
    items = [_item_student_out(st.course, ie, evaluated=evaluated, due_overrides=due_overrides, mem=mem,
                               tier_locked=tier_locked) for ie in me.items]
    _attach_lessons(me, items, mem)  # STUDENT_STEP1: `lesson_item_id` on attached rows, `lesson` on owners
    _mark_reviews(st, me, items)  # redesign S4: the module review rows (the grid's star)
    pairs = [(ie, io) for ie, io in zip(me.items, items) if io.kind != "header"]
    rows = [i for i in items if i.kind != "header"]
    own = [io for ie, io in pairs if io.lesson_item_id is None and not ie.row.is_lesson_check]  # 1.6
    checks = [io for ie, io in pairs if ie.row.is_lesson_check]
    subject, source = subject_of(m.subject, m.title, st.course.default_language, profile=_subject_profile_of(st))
    out = sch.ModuleStudentOut(
        id=m.id, title=display_title(m), state=me.state if evaluated else None, unlock_at=_utc(m.unlock_at),
        sequential=bool(m.sequential), completion_mode=m.completion_mode,
        current_position=me.current_position if evaluated else None, lock_reasons=reasons, items=items,
        access_tier=m.access_tier or "free", access_locked=tier_locked, done=sum(1 for i in own if i.done),
        total=len(own), duration_s=sum(i.duration_s or 0 for i in rows), subject=subject, subject_source=source,
        stage_id=m.stage_id, number=m.position)
    out._checks_done = sum(1 for i in checks if i.done)
    out._checks_total = len(checks)
    return out


# --- STUDENT_STEP1 S1 begin --- (STUDENT_STEP1_DESIGN 4: lesson units in the student outline)

def _check_out(ie: ev_mod.ItemEval, io: sch.ItemStudentOut, mem: Optional[ev_mod.Memory]) -> sch.LessonCheckOut:
    """The attached check's state from the latest submission (`Memory.subs`, already loaded); points only once the
    grade is released (as everywhere a student reads a score). Redesign S4: `best_percent` = the best released percent
    known without another read (the requirement's stored best, `ie.best`, and the latest released submission)."""
    r = ie.row
    sub = mem.subs.get(r.item.assignment_id) if mem is not None else None
    done = sub is not None and sub.state in ids.SUBMIT_MET_STATES
    points = possible = None
    if done and sub.state == "graded" and sub.released_at is not None and sub.effective_points is not None:
        points = float(sub.effective_points)
        pp = sub.points_possible if sub.points_possible is not None else r.points_possible
        possible = float(pp) if pp is not None else None
    percents = [float(ie.best)] if ie.best is not None else []
    if points is not None and possible:
        percents.append(round(points / possible * 100, 2))
    return sch.LessonCheckOut(assessment_id=None if io.locked else r.assessment_id, questions=r.questions,
                              state="done" if done else "none", points=points, points_possible=possible,
                              best_percent=max(percents) if percents else None)


def _mark_reviews(st: ev_mod.Structure, me: ev_mod.ModuleEval, items: list[sch.ItemStudentOut]) -> None:
    """Redesign S4: `review` on the module review quizzes (`plans.review.is_review`, the one definition; the rows are
    visible, so published; a module item is never a practice set). Set on locked rows too (the grid's locked star)."""
    from app.lms.plans.review import is_review

    profile = _subject_profile_of(st)
    mock = profile.mock_preset if profile is not None else None
    for ie, io in zip(me.items, items):
        r = ie.row
        if r.kind == "assignment" and r.assessment_id is not None:
            io.review = is_review(kind=r.kind, placement=r.placement, is_practice=False, status="published",
                                  preset=r.preset, lesson_item_id=r.lesson_item_id, questions=r.questions,
                                  mock_preset=mock)


def _attach_lessons(me: ev_mod.ModuleEval, items: list[sch.ItemStudentOut], mem: Optional[ev_mod.Memory]) -> None:
    """An attached row carries its owner only while the owner is a visible page row of the module (else it reads as
    an own row); an unlocked owner gets the `lesson` block (first attached video and check)."""
    owners = {ie.row.id: io for ie, io in zip(me.items, items) if ie.row.kind == "page"}
    attached: dict = {}
    for ie, io in zip(me.items, items):
        oid = ie.row.lesson_item_id
        if oid is not None and oid in owners and ie.row.kind in ("video", "assignment"):
            io.lesson_item_id = oid
            attached.setdefault(oid, []).append((ie, io))
    for oid, parts in attached.items():
        owner = owners[oid]
        if owner.locked:
            continue  # a locked row carries no lesson details
        video = next(((ie, io) for ie, io in parts if ie.row.kind == "video"), None)
        check = next(((ie, io) for ie, io in parts if ie.row.is_lesson_check), None)
        # redesign S4 (§7 Q4): a lesson is started once any part of it was touched, until it is done
        if not owner.done and mem is not None and not owner.started:
            owner.started = any(
                ie.row.id in mem.facts.viewed or io.done
                or (ie.row.kind == "assignment" and mem.subs.get(ie.row.item.assignment_id) is not None)
                for ie, io in parts)
        owner.lesson = sch.LessonOut(video_item_id=video[1].id if video else None,
                                     video_done=bool(video and video[1].done),
                                     check_item_id=check[1].id if check else None,
                                     check=_check_out(check[0], check[1], mem) if check else None)


def _stages_out(st: ev_mod.Structure, modules: list[sch.ModuleStudentOut]) -> list[sch.StageStudentOut]:
    """Stages with at least one visible module, by position; a module counts as done when all its rows are."""
    by_stage: dict = {}
    for mo in modules:
        if mo.stage_id is not None:
            by_stage.setdefault(mo.stage_id, []).append(mo)
    out = []
    for s in st.stages:
        ms = by_stage.get(s.id)
        if not ms:
            continue
        out.append(sch.StageStudentOut(id=s.id, position=s.position, title=dict(s.title or {}),
                                       modules_total=len(ms),
                                       modules_done=sum(1 for mo in ms if mo.total > 0 and mo.done >= mo.total)))
    return out
# --- STUDENT_STEP1 S1 end ---


def _up_next(modules: list[sch.ModuleStudentOut]) -> Optional[sch.ItemRefOut]:
    """F5a (design 4): the first visible non-header item in course order that is not locked and not done; an attached
    row (video or check of a lesson) is never "up next": its lesson page is (STUDENT_STEP1 1.5)."""
    for mo in modules:
        for io in mo.items:
            if io.kind != "header" and io.lesson_item_id is None and not io.locked and not io.done:
                return sch.ItemRefOut(module_id=mo.id, module_title=mo.title, item_id=io.id, kind=io.kind,
                                      title=io.title, link=io.link)
    return None


def _progress(modules: list[sch.ModuleStudentOut]) -> sch.ProgressOut:
    return sch.ProgressOut(done=sum(m.done for m in modules), total=sum(m.total for m in modules),
                           duration_s=sum(m.duration_s for m in modules),
                           checks_done=sum(m._checks_done for m in modules),
                           checks_total=sum(m._checks_total for m in modules))


def _due_overrides(db: Session, st: ev_mod.Structure, enrollment_id: uuid.UUID) -> dict:
    """UX rework: the student's own due dates (assignment id -> date) for the outline's assignment rows; one statement."""
    assignment_ids = {r.item.assignment_id for rows in st.items.values() for r in rows if r.item.assignment_id}
    if not assignment_ids:
        return {}
    from app.lms.assignments.models import AssignmentOverride as O

    return dict(db.execute(select(O.assignment_id, O.due_at).where(
        O.enrollment_id == enrollment_id, O.assignment_id.in_(assignment_ids), O.due_at.isnot(None))).all())


def student_outline(st: ev_mod.Structure, ev: ev_mod.Evaluation, *, db: Optional[Session] = None,
                    enrollment_id: Optional[uuid.UUID] = None, mem: Optional[ev_mod.Memory] = None,
                    gated: bool = False) -> sch.ModulesStudentOut:
    overrides = _due_overrides(db, st, enrollment_id) if db is not None and enrollment_id is not None else None
    modules = [module_student_out(st, me, due_overrides=overrides, mem=mem, gated=gated)
               for me in ev.modules.values() if me.visible]
    return sch.ModulesStudentOut(modules=modules, up_next=_up_next(modules), progress=_progress(modules),
                                 stages=_stages_out(st, modules))


def observer_outline(st: ev_mod.Structure) -> sch.ModulesStudentOut:
    """Org admin (A13): every published module and visible item in the student shape, nobody's progress."""
    out = []
    for m in st.modules:
        if not m.published:
            continue
        me = ev_mod.ModuleEval(module=m, visible=True, state="locked",
                               items=[ev_mod.ItemEval(row=r) for r in st.items.get(m.id, []) if r.visible])
        out.append(module_student_out(st, me, evaluated=False))
    return sch.ModulesStudentOut(modules=out, up_next=None, progress=_progress(out), stages=_stages_out(st, out))


def outline_for(db: Session, ctx: AuthzContext, course: Course, *, include_deleted: bool = False):
    """`GET _C/modules`: staff outline, evaluated student outline (persists changed caches) or org admin outline."""
    course_svc.require_course(ctx, A.CONTENT_READ, course)
    role = ctx.role_for(course.id)
    if role in STAFF_ROLES:
        return staff_outline(db, course, include_deleted=include_deleted)
    if role == "student":
        enr = course_svc.get_enrollment(db, course.id, ctx.user.id)
        st, mem, ev = ev_mod.evaluate(db, course, enr.id, clock.now())
        db.commit()
        gated = tier_gated(db, course, ctx.user.id, st)
        return student_outline(st, ev, db=db, enrollment_id=enr.id, mem=mem, gated=gated)
    return observer_outline(ev_mod.load_structure(db, course))


def student_progress(db: Session, ctx: AuthzContext, course: Course, enrollment_id: uuid.UUID
                     ) -> sch.ModulesStudentOut:
    """`GET _C/modules/progress/{enrollment_id}`: one student of this course, as that student would see it."""
    from app.lms.enrollments.models import Enrollment

    course_svc.require_course(ctx, A.ATTEMPT_READ_ALL, course)
    enr = db.execute(select(Enrollment).where(Enrollment.id == enrollment_id, Enrollment.course_id == course.id,
                                              Enrollment.role == "student",
                                              Enrollment.is_test_student.is_(False))).scalar_one_or_none()
    if enr is None:
        raise NotFound("Enrollment not found", code="enrollment_not_found")
    st, mem, ev = ev_mod.evaluate(db, course, enr.id, clock.now(), persist_changes=enr.state == "active")
    db.commit()
    gated = tier_gated(db, course, enr.user_id, st)  # as that student would see it
    return student_outline(st, ev, db=db, enrollment_id=enr.id, mem=mem, gated=gated)


# --- Phase 8c S1 begin --- (PHASE_8C_DESIGN 3.4, 7: the "Unsorted" group and module duplicate)

UNSORTED_LIMIT_DEFAULT = 20
UNSORTED_LIMIT_MAX = 50
_COPY_SUFFIX = {"en": " (copy)", "ky": " (көчүрмө)", "ru": " (копия)"}


def require_structure_reader(ctx: AuthzContext, course: Course) -> None:
    """Staff (teacher, assistant) and org admins of the course's organization (A13: titles and publish state only);
    students 403; outsiders 404. In Student view the caller reads as a student, so 403."""
    from app.lms.core.errors import Forbidden

    course_svc.require_course(ctx, A.CONTENT_READ, course)
    role = ctx.role_for(course.id)
    if role in STAFF_ROLES or (role is None and ctx.org_admin_for(course.organization_id)):
        return
    raise Forbidden("Action not permitted")


def _referenced_by_live_item(target_col, target_expr):
    """EXISTS a live item of a live module whose `target_col` equals `target_expr` (8a indexes
    `ix_module_items_{assignment,page,file}_id`)."""
    return (select(ModuleItem.id).join(CourseModule, CourseModule.id == ModuleItem.module_id)
            .where(target_col == target_expr, ModuleItem.deleted_at.is_(None), CourseModule.deleted_at.is_(None))
            .exists())


def _unsorted_assignments_where(course: Course):
    from app.lms.assessments.models import Assessment
    from app.lms.assignments.models import Assignment

    conds = [Assignment.course_id == course.id, Assignment.deleted_at.is_(None),
             ~_referenced_by_live_item(ModuleItem.assignment_id, Assignment.id)]
    from app.lms.templates.registry import is_ort_course

    if is_ort_course(course):
        # ORT courses list their preset exams on the Course page (exam list), not as unsorted items
        preset = select(Assessment.preset).where(Assessment.id == Assignment.assessment_id).scalar_subquery()
        conds.append(or_(Assignment.assessment_id.is_(None), func.coalesce(preset, "none") == "none"))
    return Assignment, and_(*conds)


def _unsorted_pages_where(course: Course):
    """One row per translation group: the group's earliest live variant (created_at, id), when no live item of a live
    module references a live variant of the group."""
    from sqlalchemy.orm import aliased

    from app.lms.pages.models import Page

    sib, ref = aliased(Page), aliased(Page)
    earlier = (select(sib.id).where(
        sib.translation_group_id == Page.translation_group_id, sib.deleted_at.is_(None),
        or_(sib.created_at < Page.created_at, and_(sib.created_at == Page.created_at, sib.id < Page.id))).exists())
    referenced = (select(ModuleItem.id).join(CourseModule, CourseModule.id == ModuleItem.module_id)
                  .join(ref, ref.id == ModuleItem.page_id)
                  .where(ref.translation_group_id == Page.translation_group_id, ref.deleted_at.is_(None),
                         ModuleItem.deleted_at.is_(None), CourseModule.deleted_at.is_(None)).exists())
    return Page, and_(Page.course_id == course.id, Page.deleted_at.is_(None), ~earlier, ~referenced)


def _unsorted_files_where(course: Course):
    from app.lms.course_files.models import CourseFile

    return CourseFile, and_(CourseFile.course_id == course.id, CourseFile.deleted_at.is_(None),
                            ~_referenced_by_live_item(ModuleItem.file_id, CourseFile.id))


def _unsorted_page(db: Session, course: Course, kind: str, cursor: Optional[str], limit: int) -> sch.UnsortedPageOut:
    from app.lms.pages.service import keyset_page

    if kind == "assignment":
        model, where = _unsorted_assignments_where(course)
        cols = [(model.position, "int"), (model.id, "uuid")]
        key = lambda r: (r.position, r.id)  # noqa: E731
    elif kind == "page":
        model, where = _unsorted_pages_where(course)
        cols = [(model.title, "str"), (model.id, "uuid")]
        key = lambda r: (r.title, r.id)  # noqa: E731
    else:
        model, where = _unsorted_files_where(course)
        cols = [(model.folder, "str"), (model.title, "str"), (model.id, "uuid")]
        key = lambda r: (r.folder, r.title, r.id)  # noqa: E731
    rows, nxt = keyset_page(db, select(model).where(where), cols, key, cursor=cursor, limit=limit, descending=False)
    total = int(db.execute(select(func.count()).select_from(model).where(where)).scalar_one())
    if kind == "assignment":
        items = [sch.UnsortedItemOut(kind="assignment", id=a.id, title=dict(a.title or {}), published=bool(a.published),
                                     assignment_kind=a.kind, assessment_id=a.assessment_id,
                                     updated_at=_utc(a.updated_at)) for a in rows]
    elif kind == "page":
        variants: dict = {}
        if rows:
            from app.lms.pages.models import Page

            for gid, pid, lang in db.execute(
                    select(Page.translation_group_id, Page.id, Page.language)
                    .where(Page.course_id == course.id, Page.deleted_at.is_(None),
                           Page.translation_group_id.in_([p.translation_group_id for p in rows]))
                    .order_by(Page.translation_group_id, Page.language, Page.id)):
                variants.setdefault(gid, []).append(sch.UnsortedVariantOut(id=pid, language=lang))
        items = [sch.UnsortedItemOut(kind="page", id=p.id, title=p.title, published=bool(p.published),
                                     language=p.language, translation_group_id=p.translation_group_id,
                                     variants=variants.get(p.translation_group_id, []),
                                     updated_at=_utc(p.updated_at)) for p in rows]
    else:
        items = [sch.UnsortedItemOut(kind="file", id=f.id, title=f.title, published=bool(f.published),
                                     folder=f.folder, updated_at=_utc(f.updated_at)) for f in rows]
    return sch.UnsortedPageOut(items=items, next_cursor=nxt, total=total)


def unsorted(db: Session, ctx: AuthzContext, course: Course, *, kind: Optional[str] = None,
             cursor: Optional[str] = None, limit: Optional[int] = None) -> sch.UnsortedOut:
    """`GET _C/modules/unsorted`: live assignments (every kind; ORT preset exams only outside ORT courses), page groups
    and course files that no live item of a live module references. Per kind: one keyset page + one COUNT (+ one
    variants query for pages); bounded by `limit <= 50`, independent of the course size."""
    require_structure_reader(ctx, course)
    if cursor is not None and kind is None:
        raise _invalid("A cursor needs a kind", "invalid_cursor")
    n = max(1, min(limit or UNSORTED_LIMIT_DEFAULT, UNSORTED_LIMIT_MAX))
    kinds = [kind] if kind is not None else ["assignment", "page", "file"]
    pages = {k: _unsorted_page(db, course, k, cursor, n) for k in kinds}
    return sch.UnsortedOut(assignments=pages.get("assignment"), pages=pages.get("page"), files=pages.get("file"))


def _copy_title(title: Optional[dict]) -> dict:
    out = {}
    for lang, value in (title or {}).items():
        suffix = _COPY_SUFFIX.get(lang, _COPY_SUFFIX["en"])
        out[lang] = (value or "")[: max(0, ids.MODULE_TITLE_MAX - len(suffix))] + suffix
    return out or {"en": "Module" + _COPY_SUFFIX["en"]}


def duplicate_module(db: Session, ctx: AuthzContext, course: Course, module_id: uuid.UUID) -> CourseModule:
    """`POST _C/modules/{mid}/duplicate`: a draft copy placed right after the original (title + " (copy)" in every
    language; `unlock_at`, `sequential`, `completion_mode`, live items and their requirements copied with the same
    targets; prerequisites not copied). Under `lock_course`; 422 `limit_reached` at the module cap; the modules moved
    down get `rules_version += 1` (as a reorder)."""
    _manage(db, ctx, course)
    src = load_module(db, course, module_id)
    live = _live_modules(db, course)
    if len(live) >= ids.MODULES_PER_COURSE_MAX:
        raise _limit("modules", ids.MODULES_PER_COURSE_MAX)
    copy = CourseModule(course_id=course.id, title=_copy_title(src.title), position=src.position + 1,
                        published=False, unlock_at=src.unlock_at, sequential=bool(src.sequential),
                        completion_mode=src.completion_mode, rules_version=1, created_by_id=ctx.user.id,
                        access_tier=src.access_tier, subject=src.subject, stage_id=src.stage_id)
    db.add(copy)
    db.flush()
    # G2 / D1: same course, same topics and roles
    topics_svc.set_links(db, topics_svc.MODULE_LINKS, copy.id,
                         list(topics_svc.current_links(db, topics_svc.MODULE_LINKS, src.id).items()))
    before = {m.id: m.position for m in live}
    _place(live, copy, src.position + 1)
    items = _live_items(db, src.id)
    reqs = {r.item_id: r for r in db.execute(select(ItemCompletionRequirement).where(
        ItemCompletionRequirement.item_id.in_([it.id for it in items]))).scalars()} if items else {}
    new_ids: dict = {}  # STUDENT_STEP1: old item id -> copy, so lesson links point inside the copy
    for it in items:
        new = ModuleItem(module_id=copy.id, kind=it.kind, position=it.position, indent=it.indent,
                         title_override=dict(it.title_override) if it.title_override else None,
                         published=bool(it.published), page_id=it.page_id, file_id=it.file_id,
                         assignment_id=it.assignment_id, url=it.url, duration_s=it.duration_s,
                         video_id=it.video_id)
        db.add(new)
        db.flush()
        new_ids[it.id] = new
        if it.kind == "page":  # D1: the lesson's topics come along
            topics_svc.set_links(db, topics_svc.ITEM_LINKS, new.id,
                                 list(topics_svc.current_links(db, topics_svc.ITEM_LINKS, it.id).items()))
        req = reqs.get(it.id)
        if req is not None:
            db.add(ItemCompletionRequirement(item_id=new.id, type=req.type, threshold=req.threshold))
    for it in items:
        owner = new_ids.get(it.lesson_item_id) if it.lesson_item_id is not None else None
        if owner is not None:
            new_ids[it.id].lesson_item_id = owner.id
    db.flush()
    _bump(db, [m.id for m in live if m.id in before and before[m.id] != m.position])
    db.commit()
    return copy
# --- Phase 8c S1 end ---


__all__ = ["create_module", "update_module", "delete_module", "restore_module", "reorder_modules",
           "set_prerequisites", "add_item", "update_item", "move_item", "reorder_items", "delete_item",
           "set_requirement", "clear_requirement", "create_quiz_item", "reapply", "staff_outline", "outline_for",
           "student_progress", "student_outline", "module_student_out", "item_staff_out", "list_stages",
           "create_stage", "update_stage", "reorder_stages", "delete_stage", "stage_out_for", "assert_no_lesson_link"]
