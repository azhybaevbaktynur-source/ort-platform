"""Topic routes (docs/phases/COURSE_GENERALITY_AUDIT.md 4.4, slice G2; DIAGNOSTIC_ONBOARDING_DESIGN C.3).

- `GET /taxonomy/{profile}/topics?part=&include_archived=&cursor=&limit=`: platform admins and the staff of a course
  resolving to the profile (403 otherwise); live topics in list order, paginated. `include_archived` is honoured for
  platform admins only. The content studio maps its exact strings to ids from here.
- `/admin/taxonomy/{profile}/topics*` (platform admin): create, patch, archive (DELETE; never a row delete), and the
  import of the approved list (`POST .../import`, JSON, upsert by key; `?dry_run=true` writes nothing). Every write is
  audited (`taxonomy.topic_*`, target `taxonomy_topic`). D1: `weight` / `diag_items` on create, patch and import.
- `POST /admin/taxonomy/{profile}/backfill?dry_run=true|false` (platform admin; D1): sets `bank_questions.topic_id`
  from the topic text of the profile's courses (set-based); the dry run (default) writes nothing and is not audited;
  an applied run is audited `taxonomy.topic_backfill` with the counts."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.lms.audit import service as audit
from app.lms.core.deps import get_lms_user, require_platform_admin
from app.lms.core.pagination import PageOut
from app.lms.taxonomy import topics as svc
from app.models.user import User

router = APIRouter()
admin_router = APIRouter()

_P = "/api/v1/taxonomy/{profile_key}/topics"
_A = "/api/v1/admin/taxonomy/{profile_key}/topics"
TAXONOMY_POLICIES: dict[tuple[str, str], str] = {
    # platform admin, or teacher / assistant of a course resolving to the profile (service, from the DB; else 403)
    ("GET", _P): "authenticated",
    ("POST", _A): "platform_admin",  # audited taxonomy.topic_create
    ("PATCH", _A + "/{topic_id}"): "platform_admin",  # audited taxonomy.topic_update / _archive / _restore
    ("DELETE", _A + "/{topic_id}"): "platform_admin",  # archive; audited taxonomy.topic_archive
    ("POST", _A + "/import"): "platform_admin",  # audited taxonomy.topic_import (not on a dry run)
    # D1: set-based topic_id backfill of the profile's questions; audited taxonomy.topic_backfill (not on a dry run)
    ("POST", "/api/v1/admin/taxonomy/{profile_key}/backfill"): "platform_admin",
}
TARGET = "taxonomy_topic"


class TopicOut(BaseModel):
    id: uuid.UUID
    profile_key: str
    part_key: str
    key: str
    title: dict
    aliases: list[str] = []
    position: int
    archived_at: Optional[datetime] = None
    weight: dict = {}        # D1: {lang: expected items per exam}; a missing language counts 1
    diag_items: int = 2      # D1: diagnostic items of this topic


class TopicImportOut(BaseModel):
    dry_run: bool
    created: list[str] = []
    updated: list[str] = []
    unchanged: int = 0


class BackfillCountsOut(BaseModel):
    questions: int = 0        # live questions
    with_topic: int = 0       # ... with a topic text
    matched: int = 0          # ... whose text names a live topic
    unmatched: int = 0        # ... whose text names none (reported, never changed)
    already_linked: int = 0   # ... with a topic_id before the run
    changed: int = 0          # ... whose topic_id the run sets (dry run: would set)


class BackfillCourseOut(BackfillCountsOut):
    course_id: str
    kind: str  # exam | lesson


class UnmatchedTextOut(BaseModel):
    text: str
    questions: int


class BackfillOut(BaseModel):
    profile: str
    dry_run: bool
    totals: BackfillCountsOut
    courses: list[BackfillCourseOut] = []
    unmatched_texts: list[UnmatchedTextOut] = []  # the 100 most frequent
    unmatched_texts_total: int = 0


def _out(t) -> TopicOut:
    return TopicOut(id=t.id, profile_key=t.profile_key, part_key=t.part_key, key=t.key, title=t.title or {},
                    aliases=list(t.aliases or []), position=t.position, archived_at=t.archived_at,
                    weight=dict(t.weight or {}), diag_items=t.diag_items if t.diag_items is not None else 2)


def _body(data: Any) -> dict:
    if not isinstance(data, dict):
        raise svc._invalid("The body must be a JSON object", "validation_failed", ["body"])
    return data


@router.get("/taxonomy/{profile_key}/topics", response_model=PageOut[TopicOut])
def list_topics(profile_key: str, part: Optional[str] = Query(None, max_length=40),
                include_archived: bool = Query(False), cursor: Optional[str] = Query(None, max_length=512),
                limit: Optional[int] = Query(None), user: User = Depends(get_lms_user), db: Session = Depends(get_db)):
    profile = svc.get_profile(profile_key)
    svc.assert_can_read(db, user, profile)
    page = svc.list_topics(db, profile, part=part, include_archived=include_archived and user.is_platform_admin,
                           cursor=cursor, limit=limit)
    return PageOut[TopicOut](items=[_out(t) for t in page.items], next_cursor=page.next_cursor)


@admin_router.post("/taxonomy/{profile_key}/topics", response_model=TopicOut, status_code=201)
def create_topic(profile_key: str, request: Request, data: Any = Body(...),
                 admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    profile = svc.get_profile(profile_key)
    t = svc.create_topic(db, profile, _body(data))
    audit.record(db, actor=admin, action="taxonomy.topic_create", target_type=TARGET, target_id=t.id,
                 details={"profile": profile.key, "key": t.key, "part": t.part_key}, request=request)
    db.commit()
    return _out(t)


@admin_router.post("/taxonomy/{profile_key}/topics/import", response_model=TopicImportOut)
def import_topics(profile_key: str, request: Request, data: Any = Body(...), dry_run: bool = Query(False),
                  admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    profile = svc.get_profile(profile_key)
    res = svc.import_topics(db, profile, _body(data), dry_run=dry_run)
    if dry_run:
        db.rollback()
    elif res.created or res.updated:
        audit.record(db, actor=admin, action="taxonomy.topic_import", target_type=TARGET, target_id=profile.key,
                     details={"profile": profile.key, "created": len(res.created), "updated": len(res.updated),
                              "unchanged": res.unchanged}, request=request)
        db.commit()
    return TopicImportOut(dry_run=dry_run, created=res.created, updated=res.updated, unchanged=res.unchanged)


@admin_router.patch("/taxonomy/{profile_key}/topics/{topic_id}", response_model=TopicOut)
def update_topic(profile_key: str, topic_id: uuid.UUID, request: Request, data: Any = Body(...),
                 admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    profile = svc.get_profile(profile_key)
    body = _body(data)
    unknown = set(body) - {"part_key", "title", "aliases", "position", "archived", "weight", "diag_items"}
    if unknown:
        raise svc._invalid("Unknown or read-only fields", "validation_failed", ["body", sorted(unknown)[0]])
    t, changed = svc.update_topic(db, profile, topic_id, body)
    if changed:
        action = "taxonomy.topic_update"
        if changed == ["archived"]:
            action = "taxonomy.topic_archive" if t.archived_at is not None else "taxonomy.topic_restore"
        audit.record(db, actor=admin, action=action, target_type=TARGET, target_id=t.id,
                     details={"profile": profile.key, "key": t.key, "fields": changed}, request=request)
        db.commit()
    return _out(t)


@admin_router.delete("/taxonomy/{profile_key}/topics/{topic_id}", response_model=TopicOut)
def archive_topic(profile_key: str, topic_id: uuid.UUID, request: Request,
                  admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    profile = svc.get_profile(profile_key)
    t, changed = svc.archive_topic(db, profile, topic_id)
    if changed:
        audit.record(db, actor=admin, action="taxonomy.topic_archive", target_type=TARGET, target_id=t.id,
                     details={"profile": profile.key, "key": t.key}, request=request)
        db.commit()
    return _out(t)


@admin_router.post("/taxonomy/{profile_key}/backfill", response_model=BackfillOut)
def backfill_topic_ids(profile_key: str, request: Request, dry_run: bool = Query(True),
                       admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    profile = svc.get_profile(profile_key)
    res = svc.backfill(db, profile, dry_run=dry_run)
    if dry_run:
        db.rollback()
    else:  # every applied run is audited, a run that changed nothing too
        audit.record(db, actor=admin, action="taxonomy.topic_backfill", target_type=TARGET, target_id=profile.key,
                     details={"profile": profile.key, **res["totals"],
                              "unmatched_texts": res["unmatched_texts_total"]}, request=request)
        db.commit()
    return BackfillOut(**res)


__all__ = ["router", "admin_router", "TAXONOMY_POLICIES", "TopicOut"]
