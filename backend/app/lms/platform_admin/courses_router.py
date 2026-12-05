"""Platform-admin course moderation (prefix /platform). The only admin entry into courses; every
mutation and every roster view is written to the audit log in the same transaction."""
from __future__ import annotations

import uuid
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.lms.audit import service as audit
from app.lms.core.deps import require_platform_admin
from app.lms.core.pagination import PageOut
from app.lms.courses import service as svc
from app.lms.courses.models import Course
from app.lms.courses.scopes import regular_courses  # Phase 8b S1
from app.lms.courses.schemas import (
    AdminCatalogRowOut, AdminCourseOut, AdminTransferIn, ListingNoteIn, OptionalReasonIn, ReasonIn, admin_course_out,
)
from app.lms.enrollments import service as enr_svc
from app.lms.enrollments.models import Enrollment
from app.lms.enrollments.schemas import RosterEntryOut, roster_entry
from app.models.user import User

router = APIRouter()


def _attach_orgs(db: Session, courses, outs) -> None:
    """One batched lookup of the organization names for a page of courses (no N+1)."""
    from app.lms.courses.schemas import AdminCourseOrgOut
    from app.lms.organizations.models import Organization

    ids = {c.organization_id for c in courses if c.organization_id}
    names = {i: n for i, n in db.execute(select(Organization.id, Organization.name).where(Organization.id.in_(ids))).all()} if ids else {}
    for c, o in zip(courses, outs):
        if c.organization_id in names:
            o.organization = AdminCourseOrgOut(id=c.organization_id, name=names[c.organization_id])


def _one(db: Session, course_id: uuid.UUID, admin: Optional[User] = None) -> AdminCourseOut:
    row = db.execute(svc.admin_courses_query().where(Course.id == course_id)).first()
    if row is None:
        raise svc.not_found_course()
    out = admin_course_out(row[0], row[1], row[2])
    _attach_orgs(db, [row[0]], [out])
    if admin is not None:  # same context and action as the normal course routes
        from app.core.authz import A, AuthzContext, can, enrollment_role_resolver

        out.can_open = can(AuthzContext(admin, db, enrollment_role_resolver(db, admin.id)), A.COURSE_READ, row[0])
    # F7b: the detail carries the cover and the platform flag (platform admins set the cover of platform courses)
    from app.lms.courses.cover import cover_url
    from app.lms.modules.service import is_platform_course

    out.cover_url = cover_url(db, row[0])
    out.is_platform_course = is_platform_course(db, row[0])
    return out


def _exam_prep_platform_where():
    """TEACHER_TO_STUDENT_MAP 2.6 (S3): `?exam_prep=true` keeps the live platform courses whose course template has
    the exam-prep layout: the choices of the exam-link select in course settings (one request, the rule of
    `courses.service._check_exam_link`'s target)."""
    from app.lms.access.service import platform_path_clause
    from app.lms.organizations.models import Organization
    from app.lms.templates import registry

    keys = [tpl.key for tpl in registry.all() if tpl.key and tpl.student_layout == "exam_prep"]
    platform_orgs = select(Organization.id).where(platform_path_clause(Organization.path))
    return (Course.deleted_at.is_(None), Course.template_key.in_(keys), Course.organization_id.in_(platform_orgs))


@router.get("/courses", response_model=PageOut[AdminCourseOut])
def list_courses(q: Optional[str] = Query(None, max_length=100),
                 status: Optional[Literal["draft", "published", "concluded"]] = None,
                 deleted: Optional[bool] = None, owner_id: Optional[str] = Query(None, max_length=64),
                 exam_prep: Optional[bool] = None, catalog: Optional[bool] = None,
                 cursor: Optional[str] = None, limit: int = 25,
                 admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    stmt = svc.admin_courses_query().where(regular_courses())  # Phase 8b S1: sandboxes are never listed
    if exam_prep is True:
        stmt = stmt.where(*_exam_prep_platform_where())
    if q:
        needle = "%" + svc.like_escape(q.strip().lower()) + "%"
        stmt = stmt.where(or_(
            func.lower(cast(Course.title, String)).like(needle, escape="\\"),
            func.lower(User.email).like(needle, escape="\\"),
        ))
    if status:
        stmt = stmt.where(Course.status == status)
    if catalog is True:  # admin review #13: «in the catalog» = the listing state `listed` (as the Catalog page)
        stmt = stmt.where(Course.listing == "listed")
    elif catalog is False:
        stmt = stmt.where(func.coalesce(Course.listing, "off") != "listed")
    if deleted is True:
        stmt = stmt.where(Course.deleted_at.is_not(None))
    elif deleted is False:
        stmt = stmt.where(Course.deleted_at.is_(None))
    if owner_id:
        stmt = stmt.where(Course.owner_id == owner_id)
    rows, nxt = svc.paginate_rows(db, stmt, sort_col=Course.created_at, id_col=Course.id,
                                  entity_of=lambda r: r[0], cursor=cursor, limit=limit)
    items = [admin_course_out(r[0], r[1], r[2]) for r in rows]
    _attach_orgs(db, [r[0] for r in rows], items)
    return PageOut[AdminCourseOut](items=items, next_cursor=nxt)


@router.get("/courses/{course_id}", response_model=AdminCourseOut)
def get_course(course_id: uuid.UUID, admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    return _one(db, course_id, admin)


@router.get("/courses/{course_id}/people", response_model=PageOut[RosterEntryOut])
def course_people(course_id: uuid.UUID, request: Request, cursor: Optional[str] = None, limit: int = 25,
                  admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    course = svc.load_course(db, course_id, include_deleted=True)
    rows, nxt = svc.paginate_rows(
        db, enr_svc.roster_query(course.id, state=None), sort_col=Enrollment.created_at, id_col=Enrollment.id,
        entity_of=lambda r: r[0], cursor=cursor, limit=limit, descending=False,
    )
    audit.record(db, actor=admin, action="course.roster.view", target_type="course", target_id=str(course.id),
                 request=request)
    db.commit()
    return PageOut[RosterEntryOut](items=[roster_entry(e, u, course.owner_id) for e, u in rows], next_cursor=nxt)


@router.post("/courses/{course_id}/delete", response_model=AdminCourseOut)
def delete_course(course_id: uuid.UUID, data: ReasonIn, request: Request,
                  admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    course = svc.load_course(db, course_id, include_deleted=True)
    svc.soft_delete_course(db, admin, course, by_admin=True, reason=data.reason, request=request)
    return _one(db, course_id, admin)


@router.post("/courses/{course_id}/restore", response_model=AdminCourseOut)
def restore_course(course_id: uuid.UUID, data: ReasonIn, request: Request,
                   admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    course = svc.load_course(db, course_id, include_deleted=True)
    svc.restore_course(db, admin, course, by_admin=True, reason=data.reason, request=request)
    return _one(db, course_id, admin)


@router.post("/courses/{course_id}/unlist", response_model=AdminCourseOut)
def unlist_course(course_id: uuid.UUID, data: OptionalReasonIn, request: Request,
                  admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    course = svc.load_course(db, course_id, include_deleted=True)
    svc.set_unlisted(db, admin, course, unlisted=True, reason=data.reason, request=request)
    return _one(db, course_id, admin)


@router.post("/courses/{course_id}/relist", response_model=AdminCourseOut)
def relist_course(course_id: uuid.UUID, data: OptionalReasonIn, request: Request,
                  admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    course = svc.load_course(db, course_id, include_deleted=True)
    svc.set_unlisted(db, admin, course, unlisted=False, reason=data.reason, request=request)
    return _one(db, course_id, admin)


# --- step 3b S1 begin --- (CATALOG_AND_TEACHERS_DESIGN 2.4, 4.2: Admin → Каталог)
@router.get("/catalog", response_model=PageOut[AdminCatalogRowOut])
def list_catalog_listings(state: Literal["pending", "listed", "declined", "blocked"] = "pending",
                          cursor: Optional[str] = None, limit: int = 25,
                          admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    from app.lms.courses import listing

    items, nxt = listing.admin_catalog_page(db, state, cursor=cursor, limit=limit)
    return PageOut[AdminCatalogRowOut](items=items, next_cursor=nxt)


@router.post("/courses/{course_id}/listing/approve", response_model=AdminCourseOut)
def approve_listing(course_id: uuid.UUID, data: ListingNoteIn, request: Request, background: BackgroundTasks,
                    admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    from app.lms.courses import listing

    course = svc.load_course(db, course_id)
    listing.approve(db, admin, course, data.note, request=request, background=background)
    return _one(db, course_id, admin)


@router.post("/courses/{course_id}/listing/decline", response_model=AdminCourseOut)
def decline_listing(course_id: uuid.UUID, data: ListingNoteIn, request: Request, background: BackgroundTasks,
                    admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    from app.lms.courses import listing

    course = svc.load_course(db, course_id)
    listing.decline(db, admin, course, data.note, request=request, background=background)
    return _one(db, course_id, admin)
# --- step 3b S1 end ---


@router.post("/courses/{course_id}/transfer-ownership", response_model=AdminCourseOut)
def transfer_ownership(course_id: uuid.UUID, data: AdminTransferIn, request: Request,
                       admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    course = svc.load_course(db, course_id, include_deleted=True)
    svc.transfer_ownership(db, admin, course, data.new_owner_user_id, by_admin=True, reason=data.reason,
                           request=request)
    return _one(db, course_id, admin)


# --- Phase 6 S2b begin --- (template lock: platform admin only, audited; PHASE_6_DESIGN 5.4)
from app.lms.templates import service as _tpl  # noqa: E402
from app.lms.templates.schemas import PlatformCoursePatchIn, PlatformCourseTemplateOut  # noqa: E402


@router.patch("/courses/{course_id}", response_model=PlatformCourseTemplateOut)
def patch_course(course_id: uuid.UUID, data: PlatformCoursePatchIn, request: Request,
                 admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    course = svc.load_course(db, course_id, include_deleted=True, for_update=True)
    _tpl.set_template_locked(db, admin, course, data.template_locked, reason=data.reason, request=request)
    db.refresh(course)
    return PlatformCourseTemplateOut(id=course.id, template_key=course.template_key,
                                     template_version=course.template_version,
                                     template_locked=bool(course.template_locked),
                                     template=_tpl.course_template_out(course))
# --- Phase 6 S2b end ---
