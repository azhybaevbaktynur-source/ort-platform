"""Teacher requests (design 3.5). Services own the transaction."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Literal, Optional

from fastapi import BackgroundTasks, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.lms.audit import service as audit
from app.lms.core import clock, ratelimit
from app.lms.core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from app.lms.privacy.gate import aware
from app.lms.teachers import emails
from app.services import email_queue
from app.lms.teachers.models import TeacherRequest
from app.lms.teachers.schemas import MyTeacherRequestOut, TeacherRequestIn
from app.models.user import User


ME_ORGANIZATIONS_MAX = 100
MINOR_AGE_BANDS = ("under_14", "14_17")  # owner decision Q2: independent teachers are 18 or older
REAPPLY_WAIT_DAYS = 7  # after a rejection (owner Q7)
PHONE_RETENTION_DAYS = 90  # after a rejection or a revoke (owner Q3); an approved teacher's phone stays


def admin_organizations(user: User) -> list[dict]:
    """UX rework 2: organizations the person administers directly, for the header's Organization area. A personal
    organization is never listed: the area is for schools and the platform (docs/archive/2026-11-03_ACCOUNTS.md B)."""
    from sqlalchemy.orm import object_session

    from app.lms.organizations.models import Organization, OrganizationMember

    db = object_session(user)
    if db is None:
        return []
    rows = db.execute(
        select(Organization.id, Organization.name)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(OrganizationMember.user_id == user.id, OrganizationMember.state == "active",
               OrganizationMember.role == "org_admin", Organization.deleted_at.is_(None),
               Organization.kind != "personal")
        .order_by(OrganizationMember.created_at, OrganizationMember.id)
        .limit(ME_ORGANIZATIONS_MAX)
    ).all()
    return [{"id": oid, "name": name} for oid, name in rows]


def can_create_courses(user: User) -> bool:
    """Phase 6 S1 (PHASE_6_DESIGN 2.2): from organization memberships, not from teacher_status."""
    from sqlalchemy.orm import object_session

    from app.lms.organizations.service import can_create_courses as _can

    db = object_session(user)
    return db is not None and _can(db, user)


def is_teacher(user: User) -> bool:
    """Phase 6 S8: the person teaches somewhere (shows the Teaching area; not a permission). Approved teacher_status,
    or an active org membership as teacher/org_admin, or an active staff enrollment in any course (one SQL)."""
    from sqlalchemy import exists, or_
    from sqlalchemy.orm import object_session

    from app.lms.enrollments.models import Enrollment
    from app.lms.organizations.models import Organization, OrganizationMember

    if user.teacher_status == "approved":
        return True
    db = object_session(user)
    if db is None:
        return False
    member = exists().where(
        OrganizationMember.user_id == user.id, OrganizationMember.state == "active",
        OrganizationMember.role.in_(("teacher", "org_admin")),
        Organization.id == OrganizationMember.organization_id, Organization.deleted_at.is_(None))
    staff = exists().where(Enrollment.user_id == user.id, Enrollment.state == "active",
                           Enrollment.role.in_(("teacher", "assistant")))
    return bool(db.execute(select(or_(member, staff))).scalar())


def has_student_enrollments(user: User) -> bool:
    """Owner feedback 2026-11-08 (item 2): the person learns somewhere (shows the Learning area to people who also
    teach; not a permission). An active student enrollment in a course that is not deleted; Student view's test
    enrollments belong to separate test users and never count (one EXISTS on ix_enrollments_user_id_state)."""
    from sqlalchemy import exists
    from sqlalchemy.orm import object_session

    from app.lms.courses.models import Course
    from app.lms.enrollments.models import Enrollment

    db = object_session(user)
    if db is None:
        return False
    learns = exists().where(
        Enrollment.user_id == user.id, Enrollment.state == "active", Enrollment.role == "student",
        Enrollment.is_test_student.is_(False), Course.id == Enrollment.course_id, Course.deleted_at.is_(None))
    return bool(db.execute(select(learns)).scalar())


def approved_notice(user: User):
    """Owner feedback 2026-11-08 (item 2): the home's "application approved" line for an approved teacher, from the same
    rule (`home.service._teacher_application`), for the Teaching list (fix round 2026-11-12 1e: every approved teacher's,
    whatever student enrolments they have; people who teach never see the student home)."""
    from sqlalchemy.orm import object_session

    from app.lms.core import clock
    from app.lms.home.service import _teacher_application

    db = object_session(user)
    if db is None or user.teacher_status != "approved":
        return None
    return _teacher_application(db, user, clock.now())


# --- Fix round 2026-11-12 1c begin --- (the decision line is dismissible, once per account)
def notice_request(db: Session, user: User) -> Optional[TeacherRequest]:
    """The request that holds `notice_dismissed_at` for the line `home.service._teacher_application` shows: for a revoked
    teacher the latest approved request (as `_set_phone_purge`), otherwise the latest request when it is decided."""
    q = select(TeacherRequest).where(TeacherRequest.user_id == user.id)
    if user.teacher_status == "revoked":
        q = q.where(TeacherRequest.status == "approved")
    req = db.execute(
        q.order_by(TeacherRequest.created_at.desc(), TeacherRequest.id.desc()).limit(1)
    ).scalar_one_or_none()
    if req is None or req.status not in ("approved", "rejected"):
        return None
    return req


def dismiss_notice(db: Session, user: User) -> None:
    """Idempotent: the first dismissal's time stays; nothing to close (pending, no request) is a no-op."""
    req = notice_request(db, user)
    if req is not None and req.notice_dismissed_at is None:
        req.notice_dismissed_at = clock.now()
        db.commit()
# --- Fix round 2026-11-12 1c end ---


def set_locale(db: Session, user: User, locale: str) -> User:
    user.locale = locale
    db.commit()
    return user


def reapply_available_at(req: TeacherRequest) -> Optional[datetime]:
    """Rejected rows only: when the person may apply again."""
    if req.status != "rejected" or req.decided_at is None:
        return None
    return aware(req.decided_at) + timedelta(days=REAPPLY_WAIT_DAYS)


def _latest_request(db: Session, user_id: str) -> Optional[TeacherRequest]:
    return db.execute(
        select(TeacherRequest).where(TeacherRequest.user_id == user_id)
        .order_by(TeacherRequest.created_at.desc(), TeacherRequest.id.desc()).limit(1)
    ).scalar_one_or_none()


def _locked_applicant(db: Session, user: User) -> User:
    """Takes the user row lock and runs every check up to the age confirmation, in the order of 2026-11-03_ACCOUNTS.md B."""
    from app.lms.privacy import service as privacy

    locked = privacy._lock_user(db, user.id)
    if locked.teacher_status == "approved":
        raise Conflict("Already a teacher", code="already_teacher")
    pending = db.execute(
        select(TeacherRequest.id).where(TeacherRequest.user_id == locked.id, TeacherRequest.status == "pending")
    ).first()
    if pending or locked.teacher_status == "pending":
        raise Conflict("A request is already pending", code="request_pending")
    if locked.teacher_status != "revoked":  # a revoke, or an approval and a revoke, after the rejection doesn't count
        latest = _latest_request(db, locked.id)
        available_at = reapply_available_at(latest) if latest is not None else None
        if available_at is not None and clock.now() < available_at:
            raise Conflict("Wait before applying again", code="reapply_wait",
                           details={"available_at": available_at.isoformat().replace("+00:00", "Z")})
    if locked.age_band in MINOR_AGE_BANDS:
        raise Forbidden("Independent teachers must be 18 or older", code="teacher_age_required")
    return locked


def submit_request(db: Session, user: User, data: TeacherRequestIn) -> TeacherRequest:
    from app.lms.privacy import service as privacy

    # Rate limit first, before any write in this session (own connection, survives rollback).
    ratelimit.enforce(f"teacher_req:{user.id}", ratelimit.TEACHER_REQUEST_24H)
    locked = _locked_applicant(db, user)
    accepted = None
    if locked.age_band is None:
        refused = ValidationFailed("Confirm your age and accept the policies", code="age_confirmation_required")
        if not data.age_confirmed:
            raise refused
        try:
            accepted = privacy.accepted_policies(db, "18_plus", data.policy_version_ids)
        except ValidationFailed:
            raise refused from None
        locked = _locked_applicant(db, user)  # again: seeding missing policies commits, which frees the row lock
    if locked.age_band is None:  # never overwrites a band: only a NULL one, under the lock
        privacy.apply_age_band(db, locked, "18_plus", accepted, source="prompt", locale=None, due_at=None)
    req = TeacherRequest(user_id=locked.id, message=data.message, status="pending",
                         applicant_name=data.applicant_name, school=data.school, subject=data.subject,
                         phone=data.phone)
    db.add(req)
    locked.teacher_status = "pending"
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise Conflict("A request is already pending", code="request_pending")
    return req


def my_request_out(req: TeacherRequest) -> MyTeacherRequestOut:
    out = MyTeacherRequestOut.model_validate(req)
    out.reapply_available_at = reapply_available_at(req)
    return out


def my_requests(db: Session, user: User, limit: int = 10) -> list[TeacherRequest]:
    return list(db.execute(
        select(TeacherRequest).where(TeacherRequest.user_id == user.id)
        .order_by(TeacherRequest.created_at.desc(), TeacherRequest.id.desc()).limit(limit)
    ).scalars())


def _locked_request(db: Session, request_id: uuid.UUID) -> TeacherRequest:
    req = db.execute(
        select(TeacherRequest).where(TeacherRequest.id == request_id).with_for_update()
    ).scalar_one_or_none()
    if req is None:
        raise NotFound("Teacher request not found", code="not_found")
    if req.status != "pending":
        raise Conflict("Request is not pending", code="not_pending")
    return req


def _decision_mail(user: User, kind: str, *, reason: Optional[str] = None,
                   reapply_at: Optional[datetime] = None) -> Optional[emails.DecisionEmail]:
    """Built before the commit (the row is loaded), sent after it. None: nobody to write to, or nothing that could be
    built; the decision goes on either way."""
    try:
        return emails.for_user(user, kind, reason=reason, reapply_at=reapply_at)
    except Exception:
        emails.logger.exception("teacher decision email could not be built")
        return None


def _set_phone_purge(db: Session, user_id: str, value: Optional[datetime]) -> None:
    """On the person's latest approved request (revoke: a date; re-approval without a new request: cleared)."""
    latest = db.execute(
        select(TeacherRequest).where(TeacherRequest.user_id == user_id, TeacherRequest.status == "approved")
        .order_by(TeacherRequest.created_at.desc(), TeacherRequest.id.desc()).limit(1)
    ).scalar_one_or_none()
    if latest is not None:
        latest.phone_purge_after = value


def _reopen_notice(db: Session, user_id: str) -> None:
    """Fix round 2026-11-12 1c: the revoked line lives on the latest approved request; clear an earlier dismissal there."""
    latest = db.execute(
        select(TeacherRequest).where(TeacherRequest.user_id == user_id, TeacherRequest.status == "approved")
        .order_by(TeacherRequest.created_at.desc(), TeacherRequest.id.desc()).limit(1)
    ).scalar_one_or_none()
    if latest is not None:
        latest.notice_dismissed_at = None


def _ensure_may_become_teacher(user: User) -> None:
    """Every approval, not only applying: an older request, or an age band corrected after applying, must not get through
    (owner decision Q2). A disabled account would otherwise become a teacher the moment it is enabled again."""
    if user.disabled_at is not None:
        raise Conflict("This account is disabled", code="teacher_account_disabled")
    if user.is_test_student:
        raise Conflict("Invalid transition", code="invalid_transition")
    if user.age_band in MINOR_AGE_BANDS:
        raise Conflict("Independent teachers must be 18 or older", code="teacher_age_required")


def _send_after(db: Session, background: Optional[BackgroundTasks], mail) -> None:
    """Z2: the decision email after the commit and the response (at once without `background`); never fails the call."""
    if mail is not None:
        email_queue.queue(background, db, f"teacher_{mail.kind}", emails.send, mail)


def approve(db: Session, admin: User, request_id: uuid.UUID, note: Optional[str], request: Request,
            background: Optional[BackgroundTasks] = None) -> TeacherRequest:
    req = _locked_request(db, request_id)
    user = db.get(User, req.user_id)
    _ensure_may_become_teacher(user)
    before = user.teacher_status
    req.status = "approved"
    req.decided_by_id = admin.id
    req.decided_at = clock.now()
    req.reason = note
    req.phone_purge_after = None
    user.teacher_status = "approved"
    org_id = _approve_personal_org(db, user)  # Phase 6 S1
    audit.record(
        db, actor=admin, action="teacher_request.approve", target_type="teacher_request",
        target_id=str(req.id), reason=note,
        details={"user_id": user.id, "from": before, "to": "approved",
                 "organization_id": str(org_id) if org_id else None},
        request=request,
    )
    mail = _decision_mail(user, "approved")
    db.commit()
    _send_after(db, background, mail)
    return req


def reject(db: Session, admin: User, request_id: uuid.UUID, reason: str, request: Request,
           background: Optional[BackgroundTasks] = None) -> TeacherRequest:
    req = _locked_request(db, request_id)
    user = db.get(User, req.user_id)
    before = user.teacher_status
    at = clock.now()
    req.status = "rejected"
    req.decided_by_id = admin.id
    req.decided_at = at
    req.reason = reason
    req.phone_purge_after = at + timedelta(days=PHONE_RETENTION_DAYS)
    user.teacher_status = "none"
    audit.record(
        db, actor=admin, action="teacher_request.reject", target_type="teacher_request",
        target_id=str(req.id), reason=reason,
        details={"user_id": user.id, "from": before, "to": "none"}, request=request,
    )
    mail = _decision_mail(user, "rejected", reason=reason, reapply_at=reapply_available_at(req))
    db.commit()
    _send_after(db, background, mail)
    return req


def set_teacher_status(
    db: Session, admin: User, user_id: str, status: Literal["approved", "revoked"],
    reason: Optional[str], request: Request, background: Optional[BackgroundTasks] = None,
) -> User:
    user = db.execute(select(User).where(User.id == user_id).with_for_update()).scalar_one_or_none()
    if user is None:
        raise NotFound("User not found", code="user_not_found")
    before = user.teacher_status
    at = clock.now()
    if status == "approved":
        if before == "approved":
            raise Conflict("Invalid transition", code="invalid_transition")
        _ensure_may_become_teacher(user)
        pending = db.execute(
            select(TeacherRequest).where(TeacherRequest.user_id == user.id, TeacherRequest.status == "pending")
            .with_for_update()
        ).scalar_one_or_none()
        if pending is not None:
            pending.status = "approved"
            pending.decided_by_id = admin.id
            pending.decided_at = at
            pending.reason = reason
        db.flush()  # the row above, when there is one, is now the latest approved request
        _set_phone_purge(db, user.id, None)
    else:
        if before != "approved":
            raise Conflict("Invalid transition", code="invalid_transition")
        _set_phone_purge(db, user.id, at + timedelta(days=PHONE_RETENTION_DAYS))
        _reopen_notice(db, user.id)  # fix round 2026-11-12 1c: a closed "approved" line must not hide the revoke
    user.teacher_status = status
    # --- Phase 6 S1 begin --- approval creates (or resumes) the personal organization; revoke suspends it
    details = {"from": before, "to": status}
    if status == "approved":
        org_id = _approve_personal_org(db, user)
        details["organization_id"] = str(org_id) if org_id else None
    else:
        from app.lms.organizations.ids import personal_org_id
        from app.lms.organizations.service import suspend_personal_org

        suspend_personal_org(db, user, reason)
        details["organization_id"] = str(personal_org_id(user.id))
        # step 3b S1, owner D10 (2026-11-13): the person's courses leave the catalog list (`listing` → off, audited
        # per course for the admin overview's attention list); students keep their access; re-grant does not relist
        from app.lms.courses.listing import off_on_revoke

        details["courses_unlisted"] = len(off_on_revoke(db, admin, user, request=request))
    # --- Phase 6 S1 end ---
    audit.record(
        db, actor=admin, action="user.teacher_status.set", target_type="user", target_id=user.id,
        reason=reason, details=details, request=request,
    )
    mail = _decision_mail(user, status)
    db.commit()
    _send_after(db, background, mail)
    return user


# --- Phase 6 S1 begin ---
def _approve_personal_org(db: Session, user: User):
    """Approval of an independent teacher: personal organization + org_admin membership, in the caller's
    transaction (PHASE_6_DESIGN 7). Platform admins get none (they create courses in the platform org)."""
    from app.lms.organizations.service import ensure_personal_org

    if user.is_platform_admin:
        return None
    return ensure_personal_org(db, user)
# --- Phase 6 S1 end ---
