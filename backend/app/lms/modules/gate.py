"""Gate enforcement and rules invalidation hooks (PHASE_8A_DESIGN 6.4, 6.5).

S1 created this module so S2 (modules) and S3 (pages, course files) share no file; S2 fills it.

- `touch_assignment(db, ids)`, `touch_pages(db, ids)`, `touch_files(db, ids)`: bump `rules_version` of every live
  module with a live item referencing one of the targets (publish/unpublish/delete/restore of the target), inside the
  caller's transaction (no commit). Return the number of modules bumped.
- `require_access(db, ctx, course, *, page=None, file=None, assignment=None, preset=None)`: students only; raises
  `ModuleLocked` (423 `module_locked`, details `schemas.ModuleLockedDetails`) when every visible module item
  referencing the target is locked (a page matches through its translation group: any language variant); content outside modules is ungated; ORT preset exams are never gated;
  F5a: before the module evaluation, 403 `access_required` when every referencing module is a Pro (`paid`) module and
  the caller is gated by the S3 access `Gate`
  (`LOCK_GATING`, design 13). Read-only: the evaluation is not persisted here (hot path of the attempt start burst,
  and callers such as the attempt start hit the rate limiter afterwards, which needs a session without uncommitted
  writes); `GET /modules` and the facts routes persist."""
from __future__ import annotations

import uuid
from typing import Any, Iterable, Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.lms.core import clock
from app.lms.core.errors import LMSError
from app.lms.modules import evaluator as ev_mod
from app.lms.modules.ids import E_MODULE_LOCKED, REASON_SEQUENTIAL
from app.lms.modules.models import CourseModule, ModuleItem
from app.lms.modules.plan import display_title


class ModuleLocked(LMSError):
    status_code = 423
    code = E_MODULE_LOCKED


# --- Phase 8a S2 begin --- (rules invalidation, design 6.4)

def _ids(values: Iterable[Any]) -> list[uuid.UUID]:
    return [getattr(v, "id", v) for v in (values or [])]


def _touch(db: Session, column, values) -> int:
    targets = values if hasattr(values, "subquery") else _ids(values)  # a list of ids or a SELECT of ids
    if not hasattr(targets, "subquery") and not targets:
        return 0
    modules = select(ModuleItem.module_id).where(column.in_(targets), ModuleItem.deleted_at.is_(None))
    t = CourseModule.__table__
    res = db.execute(update(t).where(t.c.id.in_(modules), t.c.deleted_at.is_(None))
                     .values(rules_version=t.c.rules_version + 1))
    return res.rowcount or 0


def touch_assignment(db: Session, assignment_ids: Iterable[uuid.UUID]) -> int:
    return _touch(db, ModuleItem.assignment_id, assignment_ids)


def touch_pages(db: Session, page_ids: Iterable[uuid.UUID]) -> int:
    """Items point to one page of a translation group; every variant of the group counts (the gate matches by group)."""
    targets = _ids(page_ids)
    if not targets:
        return 0
    from app.lms.pages.models import Page

    groups = select(Page.translation_group_id).where(Page.id.in_(targets))
    return _touch(db, ModuleItem.page_id, select(Page.id).where(Page.translation_group_id.in_(groups)))


def touch_files(db: Session, file_ids: Iterable[uuid.UUID]) -> int:
    return _touch(db, ModuleItem.file_id, file_ids)


# ------------------------------------------------------------------ gate (design 6.5)

def lock_details(structure: "ev_mod.Structure", me: "ev_mod.ModuleEval",
                 ie: Optional["ev_mod.ItemEval"] = None) -> dict:
    """`ModuleLockedDetails` as JSON: module-level reasons when the module is locked, else the sequential blocker.
    Only published modules and visible items are named (the evaluator never yields others)."""
    lang = structure.course.default_language
    reasons = [dict(r) for r in me.reasons]
    if me.state != "locked":
        blocker = ev_mod.sequential_blocker(me)
        if blocker is not None:
            reasons = [{"kind": REASON_SEQUENTIAL, "item_id": blocker.row.id, "title": blocker.row.title(lang)}]
    for r in reasons:
        if r.get("at") is not None:
            r["at"] = r["at"].isoformat()
        for k in ("module_id", "item_id"):
            if r.get(k) is not None:
                r[k] = str(r[k])
    return {"module_id": str(me.module.id), "module_title": display_title(me.module), "reasons": reasons}


def _referencing_tiers(db: Session, course, column, targets: list) -> set:
    """One statement: the `access_tier`s of the live, published modules of this course with a live, published item
    pointing to a target (empty: the target is outside modules). At most two rows."""
    return set(db.execute(
        select(CourseModule.access_tier).join(ModuleItem, CourseModule.id == ModuleItem.module_id)
        .where(column.in_(targets), ModuleItem.deleted_at.is_(None), ModuleItem.published.is_(True),
               CourseModule.course_id == course.id, CourseModule.deleted_at.is_(None),
               CourseModule.published.is_(True)).distinct()
    ).scalars())


def _page_group_ids(db: Session, page: Any) -> list:
    """Every page id of the page's translation group (S3 request): a module item tracks one variant, and opening any
    other language variant of a locked page directly must be locked too."""
    from app.lms.pages.models import Page

    pid = getattr(page, "id", page)
    group = getattr(page, "translation_group_id", None)
    if group is None:
        group = db.execute(select(Page.translation_group_id).where(Page.id == pid)).scalar()
    if group is None:
        return [pid]
    return list(db.execute(select(Page.id).where(Page.translation_group_id == group)).scalars()) or [pid]


def _platform_unplaced(db: Session, course: Any, *, page_targets: Optional[list]) -> bool:
    """CP-1 (docs/designs/content-protection.md M5, agent decision 2026-12-08): in a course of the platform organization
    a page or file that no published item of a published module references is not for students (404): an unpublished
    Pro module, or a paid PDF uploaded but not placed, must not be readable by every student. The course home page
    (`home_kind = page`, any language variant) stays readable. Teacher and organization courses are unchanged."""
    if page_targets is not None and getattr(course, "home_kind", None) == "page" \
            and getattr(course, "home_page_id", None) in set(page_targets):
        return False
    from app.lms.access.service import is_platform_path
    from app.lms.organizations.models import Organization

    path = db.execute(select(Organization.path).where(Organization.id == course.organization_id)).scalar()
    return is_platform_path(path)


def require_access(db: Session, ctx: Any, course: Any, *, page: Optional[Any] = None, file: Optional[Any] = None,
                   assignment: Optional[Any] = None, preset: Optional[str] = None) -> None:
    """Raise 423 `module_locked` when a student may not open the target yet. `page`/`file`/`assignment`: a row or its
    id (exactly one). `preset`: the quiz's assessment preset when the caller has it (else read when needed)."""
    if ctx.role_for(course.id) != "student":
        return  # staff are never gated; org admins (A13) read published content
    if page is not None:
        column, targets = ModuleItem.page_id, _page_group_ids(db, page)
    elif file is not None:
        column, targets = ModuleItem.file_id, [getattr(file, "id", file)]
    elif assignment is not None:
        column, targets = ModuleItem.assignment_id, [getattr(assignment, "id", assignment)]
    else:
        return
    if assignment is not None and preset is not None and _ort_exempt(course, preset):
        return
    tiers = _referencing_tiers(db, course, column, targets)
    if not tiers:
        if assignment is None and _platform_unplaced(db, course, page_targets=targets if page is not None else None):
            from app.lms.core.errors import NotFound

            if page is not None:
                raise NotFound("Page not found", code="page_not_found")
            raise NotFound("File not found", code="course_file_not_found")
        return  # content outside modules is ungated, as today (teacher and organization courses)
    if assignment is not None and preset is None and _ort_exempt(course, _preset_of(db, assignment, targets[0])):
        return
    # F5a (COURSE_LESSONS_DESIGN 5): a Pro (`paid`) reference is locked for a caller gated by the S3 access `Gate`
    # (platform course, no active pass, not a test student). Referenced only by Pro modules -> 403 `access_required`
    # before the module evaluation; otherwise a Pro reference counts as locked below ("any open reference").
    gated = False
    if "paid" in tiers:
        from app.lms.access import service as access

        gated = access.course_gate(db, course, ctx.user.id).gated
        if gated and tiers == {"paid"}:
            raise access.access_required()
    from app.lms.courses import service as course_svc

    enr = course_svc.get_enrollment(db, course.id, ctx.user.id)
    if enr is None or enr.state != "active" or enr.role != "student":
        return  # the target route's own authorization answers
    structure, _mem, ev = ev_mod.evaluate(db, course, enr.id, clock.now(), persist_changes=False)
    attr = {"page_id": "page_id", "file_id": "file_id", "assignment_id": "assignment_id"}[column.key]
    wanted = set(targets)
    refs = [(me, ie) for me in ev.modules.values() for ie in me.items if getattr(ie.row.item, attr) in wanted]
    if not refs:
        return  # not visible: the route answers 404 itself

    def tier_locked(m_eval) -> bool:
        return gated and m_eval.module.access_tier == "paid"

    if any(not ie.locked and not tier_locked(me) for me, ie in refs):
        return  # open through at least one module
    if any(not ie.locked for _me, ie in refs):
        # every reference the module rules leave open is a Pro one: a pass would open it
        from app.lms.access.service import access_required

        raise access_required()
    me, ie = refs[0]
    raise ModuleLocked("This item is locked until the module requirements are met",
                       details=lock_details(structure, me, ie))


def _preset_of(db: Session, assignment: Any, assignment_id: uuid.UUID) -> Optional[str]:
    from app.lms.assessments.models import Assessment
    from app.lms.assignments.models import Assignment

    assessment_id = getattr(assignment, "assessment_id", None)
    if assessment_id is None and not hasattr(assignment, "kind"):
        assessment_id = db.execute(select(Assignment.assessment_id).where(Assignment.id == assignment_id)).scalar()
    if assessment_id is None:
        return None
    return db.execute(select(Assessment.preset).where(Assessment.id == assessment_id)).scalar()


def _ort_exempt(course: Any, preset: Optional[str]) -> bool:
    if preset is None:
        return False
    from app.lms.templates import service as tpl
    from app.lms.templates.base import LOCK_GATING

    return tpl.is_locked(course, LOCK_GATING, preset=preset)
# --- Phase 8a S2 end ---
