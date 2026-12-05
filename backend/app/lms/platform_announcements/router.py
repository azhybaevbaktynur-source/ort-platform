"""Platform announcement routes (admin review 2026-12 #14).

- `/platform/announcements*` (platform admin): list (paginated), the email estimate, create, edit, archive, start and
  cancel the email. Every write is audited (`platform_announcement.*`).
- `GET /me/platform-announcements` (authenticated): the active banners in the caller's language; empty for people who
  teach and for platform admins.
- `POST /internal/announcements/email` (`X-Sweep-Token`, the same 404 as `/internal/maintenance`): one batch run of the
  emails (`sender.run`), called by the 2-hourly usage-alerts workflow. A token run has no actor: nothing is audited."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Header, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.lms.audit import service as audit
from app.lms.core import clock
from app.lms.core.deps import get_lms_user, require_platform_admin
from app.lms.core.pagination import PageOut
from app.lms.maintenance.router import _check_token
from app.lms.platform_announcements import sender, service
from app.lms.platform_announcements.models import TEXT_MAX
from app.models.user import User

admin_router = APIRouter()
me_router = APIRouter()
internal_router = APIRouter()

PLATFORM_ANNOUNCEMENT_POLICIES: dict[tuple[str, str], str] = {
    ("GET", "/api/v1/platform/announcements"): "platform_admin",
    ("GET", "/api/v1/platform/announcements/email-estimate"): "platform_admin",
    ("POST", "/api/v1/platform/announcements"): "platform_admin",  # audited platform_announcement.create
    ("PATCH", "/api/v1/platform/announcements/{announcement_id}"): "platform_admin",  # audited .update
    ("POST", "/api/v1/platform/announcements/{announcement_id}/archive"): "platform_admin",  # audited .archive
    ("POST", "/api/v1/platform/announcements/{announcement_id}/email"): "platform_admin",  # audited .email_start
    ("POST", "/api/v1/platform/announcements/{announcement_id}/email/cancel"): "platform_admin",  # .email_cancel
    ("GET", "/api/v1/me/platform-announcements"): "authenticated",  # active banners; empty for people who teach
    ("POST", "/api/v1/internal/announcements/email"): "internal_token",
}
TARGET = "platform_announcement"

Level = Literal["info", "warning"]
Text = Optional[str]


class AnnouncementIn(BaseModel):
    text_ru: str = Field(..., max_length=TEXT_MAX)
    text_ky: Text = Field(None, max_length=TEXT_MAX)
    text_en: Text = Field(None, max_length=TEXT_MAX)
    level: Level = "info"
    starts_at: Optional[datetime] = None  # empty = now
    ends_at: Optional[datetime] = None
    send_email: bool = False


class AnnouncementPatch(BaseModel):
    text_ru: Text = Field(None, max_length=TEXT_MAX)
    text_ky: Text = Field(None, max_length=TEXT_MAX)
    text_en: Text = Field(None, max_length=TEXT_MAX)
    level: Optional[Level] = None
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None


class AnnouncementOut(BaseModel):
    id: uuid.UUID
    text_ru: str
    text_ky: Optional[str] = None
    text_en: Optional[str] = None
    level: str
    starts_at: datetime
    ends_at: Optional[datetime] = None
    created_at: datetime
    archived_at: Optional[datetime] = None
    status: str  # scheduled | active | ended | archived
    send_email: bool
    email_state: str
    email_total: int
    email_sent: int
    email_failed: int


class EstimateOut(BaseModel):
    recipients: int
    daily_limit: int
    days: int


class ActiveOut(BaseModel):
    id: uuid.UUID
    level: str
    text: str
    starts_at: datetime


class EmailRunOut(BaseModel):
    ran_at: datetime
    sent: int
    failed: int
    announcements: int
    budget_left: int
    errors: list[str]


def _out(a, now: datetime) -> AnnouncementOut:
    return AnnouncementOut(
        id=a.id, text_ru=a.text_ru, text_ky=a.text_ky, text_en=a.text_en, level=a.level,
        starts_at=service._utc(a.starts_at), ends_at=service._utc(a.ends_at), created_at=service._utc(a.created_at),
        archived_at=service._utc(a.archived_at), status=service.status_of(a, now), send_email=a.send_email,
        email_state=a.email_state, email_total=a.email_total, email_sent=a.email_sent, email_failed=a.email_failed)


def _finish(db: Session, a) -> AnnouncementOut:
    db.commit()
    db.refresh(a)
    return _out(a, clock.now())


@admin_router.get("/announcements", response_model=PageOut[AnnouncementOut])
def list_announcements(cursor: Optional[str] = Query(None, max_length=512), limit: Optional[int] = Query(None),
                       admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    page = service.list_page(db, cursor=cursor, limit=limit)
    now = clock.now()
    return PageOut[AnnouncementOut](items=[_out(a, now) for a in page.items], next_cursor=page.next_cursor)


@admin_router.get("/announcements/email-estimate", response_model=EstimateOut)
def email_estimate(admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    return service.estimate(db)


@admin_router.post("/announcements", response_model=AnnouncementOut, status_code=201)
def create_announcement(body: AnnouncementIn, request: Request, admin: User = Depends(require_platform_admin),
                        db: Session = Depends(get_db)):
    a = service.create(db, admin, texts={"ru": body.text_ru, "ky": body.text_ky, "en": body.text_en},
                       level=body.level, starts_at=body.starts_at, ends_at=body.ends_at, send_email=body.send_email)
    audit.record(db, actor=admin, action="platform_announcement.create", target_type=TARGET, target_id=a.id,
                 details={"level": a.level, "send_email": a.send_email, "email_total": a.email_total}, request=request)
    return _finish(db, a)


@admin_router.patch("/announcements/{announcement_id}", response_model=AnnouncementOut)
def edit_announcement(announcement_id: uuid.UUID, body: AnnouncementPatch, request: Request,
                      admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    a = service.get(db, announcement_id)
    changes = body.model_dump(exclude_unset=True)
    changed = service.update(db, a, changes)
    if changed:
        audit.record(db, actor=admin, action="platform_announcement.update", target_type=TARGET, target_id=a.id,
                     details={"fields": changed}, request=request)
    return _finish(db, a)


@admin_router.post("/announcements/{announcement_id}/archive", response_model=AnnouncementOut)
def archive_announcement(announcement_id: uuid.UUID, request: Request, admin: User = Depends(require_platform_admin),
                         db: Session = Depends(get_db)):
    a = service.get(db, announcement_id)
    if service.archive(db, a):
        audit.record(db, actor=admin, action="platform_announcement.archive", target_type=TARGET, target_id=a.id,
                     details={"email_state": a.email_state, "email_sent": a.email_sent}, request=request)
    return _finish(db, a)


@admin_router.post("/announcements/{announcement_id}/email", response_model=AnnouncementOut)
def start_email(announcement_id: uuid.UUID, request: Request, admin: User = Depends(require_platform_admin),
                db: Session = Depends(get_db)):
    a = service.get(db, announcement_id)
    service.start_email(db, a)
    audit.record(db, actor=admin, action="platform_announcement.email_start", target_type=TARGET, target_id=a.id,
                 details={"email_total": a.email_total}, request=request)
    return _finish(db, a)


@admin_router.post("/announcements/{announcement_id}/email/cancel", response_model=AnnouncementOut)
def cancel_email(announcement_id: uuid.UUID, request: Request, admin: User = Depends(require_platform_admin),
                 db: Session = Depends(get_db)):
    a = service.get(db, announcement_id)
    service.cancel_email(db, a)
    audit.record(db, actor=admin, action="platform_announcement.email_cancel", target_type=TARGET, target_id=a.id,
                 details={"email_sent": a.email_sent, "email_total": a.email_total}, request=request)
    return _finish(db, a)


@me_router.get("/me/platform-announcements", response_model=list[ActiveOut])
def my_platform_announcements(lang: Optional[str] = Query(None, max_length=2), user: User = Depends(get_lms_user),
                              db: Session = Depends(get_db)):
    return service.active_for(db, user, lang)


@internal_router.post("/announcements/email", response_model=EmailRunOut)
def run_announcement_emails(x_sweep_token: Optional[str] = Header(None), db: Session = Depends(get_db)):
    """The token is checked before anything else, so a wrong token never learns more than 404."""
    _check_token(x_sweep_token)
    return sender.run(db)
