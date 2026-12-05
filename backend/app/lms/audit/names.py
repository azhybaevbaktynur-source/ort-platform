"""Names for the objects an audit page mentions (admin review 2026-12 #2).

`resolve(db, rows)` returns, per row, a reference for the target and for each known id in `details`
(`organization_id`, `course_id`, `user_id`, ...): a display name (or a localized title) and the admin page it links
to. Every kind is looked up once for the whole page (one statement per kind that occurs, never one per row). An id
that no longer exists comes back with `missing=True` so the viewer shows a «deleted» fallback.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

# the admin pages a reference can link to (the viewer builds the URL)
LINK_KINDS = ("user", "course", "organization", "access_batch")

# details keys that hold an id of a known kind
DETAIL_REF_KEYS: dict[str, str] = {
    "organization_id": "organization", "source_organization_id": "organization",
    "course_id": "course",
    "user_id": "user", "from_user_id": "user", "to_user_id": "user", "former_owner_user_id": "user",
    "test_user_id": "user", "redeemed_by_id": "user",
    "batch_id": "access_batch", "code_id": "access_code", "pass_id": "access_pass",
    "template_id": "exam_template", "assessment_id": "assessment", "invitation_id": "invitation",
}

_UUID_KINDS = {"course", "organization", "access_batch", "access_code", "access_pass", "exam_template",
               "assessment", "teacher_request", "enrollment", "invitation", "platform_announcement"}


@dataclass
class Ref:
    kind: str
    id: str
    name: Optional[str] = None
    title: Optional[dict] = None
    missing: bool = False
    link_kind: Optional[str] = None
    link_id: Optional[str] = None


@dataclass
class RowRefs:
    target: Optional[Ref] = None
    details: dict[str, Ref] = field(default_factory=dict)


def _uuids(ids: Iterable[str]) -> dict[uuid.UUID, str]:
    out = {}
    for s in ids:
        try:
            out[uuid.UUID(str(s))] = s
        except ValueError:
            continue
    return out


def _user_name(display_name: Optional[str], email: Optional[str]) -> Optional[str]:
    return display_name or email


def _lookup(db: Session, kind: str, ids: set[str]) -> dict[str, Ref]:
    """{id: Ref} for the ids of one kind that exist (one statement). Users are loaded by `resolve`."""
    from app.models.user import User

    found: dict[str, Ref] = {}
    keys = _uuids(ids)
    if not keys:
        return found
    in_ = list(keys)
    if kind == "course":
        from app.lms.courses.models import Course
        for cid, title in db.execute(select(Course.id, Course.title).where(Course.id.in_(in_))):
            s = keys[cid]
            found[s] = Ref(kind, s, title=title if isinstance(title, dict) else None, link_kind="course", link_id=s)
    elif kind == "organization":
        from app.lms.organizations.models import Organization
        for oid, name in db.execute(select(Organization.id, Organization.name).where(Organization.id.in_(in_))):
            s = keys[oid]
            found[s] = Ref(kind, s, name=name, link_kind="organization", link_id=s)
    elif kind == "access_batch":
        from app.lms.access.models import ActivationCodeBatch as B
        for bid, label in db.execute(select(B.id, B.label).where(B.id.in_(in_))):
            s = keys[bid]
            found[s] = Ref(kind, s, name=label, link_kind="access_batch", link_id=s)
    elif kind == "access_code":
        from app.lms.access.models import ActivationCode as C, ActivationCodeBatch as B
        for cid, bid, label, last4 in db.execute(
                select(C.id, C.batch_id, B.label, C.last4).join(B, B.id == C.batch_id).where(C.id.in_(in_))):
            s = keys[cid]
            found[s] = Ref(kind, s, name=f"{label} · …{last4}", link_kind="access_batch", link_id=str(bid))
    elif kind == "access_pass":
        from app.lms.access.models import AccessPass as P
        for pid, uid, dn, em in db.execute(
                select(P.id, P.user_id, User.display_name, User.email).join(User, User.id == P.user_id)
                .where(P.id.in_(in_))):
            s = keys[pid]
            found[s] = Ref(kind, s, name=_user_name(dn, em), link_kind="user", link_id=uid)
    elif kind == "exam_template":
        from app.lms.exam_templates.models import ExamTemplate as T
        for tid, title in db.execute(select(T.id, T.title).where(T.id.in_(in_))):
            s = keys[tid]
            found[s] = Ref(kind, s, title=title if isinstance(title, dict) else None)
    elif kind == "assessment":
        from app.lms.assessments.models import Assessment as A
        for aid, title in db.execute(select(A.id, A.title).where(A.id.in_(in_))):
            s = keys[aid]
            found[s] = Ref(kind, s, title=title if isinstance(title, dict) else None)
    elif kind == "teacher_request":
        from app.lms.teachers.models import TeacherRequest as R
        for rid, uid, dn, em in db.execute(
                select(R.id, R.user_id, User.display_name, User.email).join(User, User.id == R.user_id)
                .where(R.id.in_(in_))):
            s = keys[rid]
            found[s] = Ref(kind, s, name=_user_name(dn, em), link_kind="user", link_id=uid)
    elif kind == "enrollment":
        from app.lms.enrollments.models import Enrollment as E
        for eid, uid, dn, em in db.execute(
                select(E.id, E.user_id, User.display_name, User.email).join(User, User.id == E.user_id)
                .where(E.id.in_(in_))):
            s = keys[eid]
            found[s] = Ref(kind, s, name=_user_name(dn, em), link_kind="user", link_id=uid)
    elif kind == "invitation":
        from app.lms.organizations.models import Invitation as I
        for iid, email in db.execute(select(I.id, I.email).where(I.id.in_(in_))):
            s = keys[iid]
            found[s] = Ref(kind, s, name=email)
    elif kind == "platform_announcement":  # admin review #14: the start of the Russian text
        from app.lms.platform_announcements.models import PlatformAnnouncement as PA
        for aid, text in db.execute(select(PA.id, PA.text_ru).where(PA.id.in_(in_))):
            s = keys[aid]
            found[s] = Ref(kind, s, name=text if len(text) <= 60 else text[:59].rstrip() + "…")
    return found


_KNOWN = {"user"} | _UUID_KINDS


def resolve(db: Session, rows: list, actor_ids: Iterable[str] = ()) -> tuple[list[RowRefs], dict]:
    """One `RowRefs` per row, in order, and {user id: User} for the actors and every user the page names (the
    actors share the one `users` statement)."""
    from app.models.user import User

    wanted: dict[str, set[str]] = {}
    for r in rows:
        if r.target_type in _KNOWN and r.target_id:
            wanted.setdefault(r.target_type, set()).add(str(r.target_id))
        for key, kind in DETAIL_REF_KEYS.items():
            v = (r.details or {}).get(key) if isinstance(r.details, dict) else None
            if isinstance(v, str) and v:
                wanted.setdefault(kind, set()).add(v)
    table: dict[tuple[str, str], Ref] = {}
    user_ids = set(actor_ids) | wanted.pop("user", set())
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(user_ids)))} if user_ids else {}
    for u in users.values():
        table[("user", u.id)] = Ref("user", u.id, name=_user_name(u.display_name, u.email), link_kind="user",
                                    link_id=u.id)
    for kind, ids in wanted.items():
        for s, ref in _lookup(db, kind, ids).items():
            table[(kind, s)] = ref

    def ref(kind: str, s: str) -> Ref:
        return table.get((kind, s)) or Ref(kind, s, missing=True)

    out = []
    for r in rows:
        rr = RowRefs()
        if r.target_type in _KNOWN and r.target_id:
            rr.target = ref(r.target_type, str(r.target_id))
        if isinstance(r.details, dict):
            for key, kind in DETAIL_REF_KEYS.items():
                v = r.details.get(key)
                if isinstance(v, str) and v:
                    rr.details[key] = ref(kind, v)
        out.append(rr)
    return out, users
