from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class UserBrief(BaseModel):
    id: str
    display_name: Optional[str] = None
    email: Optional[str] = None


class TeacherRequestAdminOut(BaseModel):
    id: uuid.UUID
    user: UserBrief
    user_teacher_status: str
    message: Optional[str] = None
    status: str
    reason: Optional[str] = None
    created_at: datetime
    decided_at: Optional[datetime] = None
    decided_by: Optional[UserBrief] = None
    applicant_name: Optional[str] = None
    school: Optional[str] = None
    subject: Optional[str] = None
    phone: Optional[str] = None
    teaches_at: list[str] = []  # active schools or the platform where the applicant is a member, at most 5


class AdminUserOut(BaseModel):
    id: str
    email: str
    display_name: Optional[str] = None
    created_at: datetime
    email_verified: bool
    is_platform_admin: bool
    teacher_status: str
    disabled_at: Optional[datetime] = None
    disabled_reason: Optional[str] = None
    mfa_enabled: bool = False  # S1: two-step login on
    last_login_at: Optional[datetime] = None  # S4: the last full sign-in


class OwnedCourseBrief(BaseModel):
    id: uuid.UUID
    title: dict
    status: str
    deleted_at: Optional[datetime] = None


class RevokeImpactOut(BaseModel):
    students: int
    courses: int


class LinkedAccountOut(BaseModel):
    """S4: the other side of an active parent link; the display name only."""
    id: str
    display_name: Optional[str] = None


class ParentLinksOut(BaseModel):
    parents_count: int  # active links where this person is the student
    parents: list[LinkedAccountOut]  # at most PARENT_LINKS_SHOWN
    children_count: int  # active links where this person is the parent
    children: list[LinkedAccountOut]


class PendingEmailOut(BaseModel):
    new_email: str
    expires_at: datetime
    by_admin: bool


class SignInMethodOut(BaseModel):
    """Item 3 (AUTH_SOCIAL_DESIGN 10, slice C): one way this person can sign in. Never the provider's email or subject."""
    method: Literal["password", "google", "apple"]
    linked_at: Optional[datetime] = None  # providers only


# --- step 3b S3 begin --- (CATALOG_AND_TEACHERS_DESIGN 3.2: Admin → Преподаватели, the person page's «Преподавание»)
class TeacherRowOut(BaseModel):
    """One person who teaches: `independent` (no active school membership), `school` (school memberships only) or
    `both` (an approved or revoked independent teacher who also teaches in a school). Counts: live regular courses
    the person owns or staffs, their distinct active students (no test students, no disabled accounts), and those
    courses that are listed in the catalog."""
    user: UserBrief
    kind: Literal["independent", "school", "both"]
    teacher_status: str
    schools: list[str] = []  # active school memberships (the school's name), at most 3
    school_count: int = 0
    courses: int = 0
    students: int = 0
    listed_courses: int = 0
    last_login_at: Optional[datetime] = None
    since: Optional[datetime] = None  # the approval (latest approved request), else the first teaching membership
    disabled: bool = False
    org_admin_only: bool = False  # admin review #20: a school admin with no teacher status and no `teacher` membership
# --- step 3b S3 end ---


class AdminUserDetailOut(AdminUserOut):
    owned_courses: list[OwnedCourseBrief]
    active_enrollment_count: int
    teacher_requests: list[TeacherRequestAdminOut]
    revoke_impact: RevokeImpactOut  # Accounts: who a revoke freezes (the user's personal organization)
    # --- S4 person page ---
    age_band: Optional[str] = None
    consent_state: str = "legacy"
    consent_due_at: Optional[datetime] = None
    deleted: bool = False
    parent_links: Optional[ParentLinksOut] = None
    pending_email_change: Optional[PendingEmailOut] = None
    sign_in_methods: list[SignInMethodOut] = []  # item 3: password and linked Google / Apple accounts
    teaching: Optional[TeacherRowOut] = None  # step 3b S3: the «Преподавание» card (None: the person does not teach)


class AdminAttemptOut(BaseModel):
    """S4 attempt lookup: that an attempt exists and where it stands. Never answers, scores, results or grades."""
    id: uuid.UUID
    course_id: uuid.UUID
    course_title: dict
    course_default_language: str
    assessment_id: uuid.UUID
    assessment_title: dict
    status: str
    is_practice: bool
    language: str
    started_at: datetime
    submitted_at: Optional[datetime] = None
    submit_reason: Optional[str] = None
    item_count: int
    saved_answers: int


class ReasonIn(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class PasswordResetSentOut(BaseModel):
    sent: bool


class AuditRefOut(BaseModel):
    """Admin review #2: an object the entry mentions, named (`name`, or a localized `title`), with the admin page it
    links to (`link_kind` user / course / organization / access_batch, `link_id`); `missing` when it no longer exists."""
    kind: str
    id: str
    name: Optional[str] = None
    title: Optional[dict[str, str]] = None
    missing: bool = False
    link_kind: Optional[str] = None
    link_id: Optional[str] = None


class AuditEntryOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    actor: UserBrief
    action: str
    target_type: str
    target_id: str
    reason: Optional[str] = None
    details: Optional[dict[str, Any]] = None
    target_kind: Optional[str] = None  # step 3b S3: an organization target's kind (the viewer labels `personal`)
    target_ref: Optional[AuditRefOut] = None  # admin review #2: the target's name and admin page
    detail_refs: dict[str, AuditRefOut] = Field(default_factory=dict)  # admin review #2: ids in `details`, named


class SummaryOut(BaseModel):
    pending_teacher_requests: int
    storage_level: str  # UX rework 2: the overview's two cards come from one answer


class OverviewDatabaseOut(BaseModel):
    level: str  # ok | notice | warning | critical (`infra.capacity.db_level`)
    percent: Optional[float] = None
    fits: Optional[int] = None
    used_bytes: Optional[int] = None
    limit_bytes: Optional[int] = None
    measured_at: Optional[datetime] = None


class OverviewUsageOut(BaseModel):
    """Admin review #8: one Services card at warning or critical (its worst measured metric)."""
    provider: str
    metric: str
    level: str  # warning | critical
    percent: float


class OverviewBackupOut(BaseModel):
    """Admin review #8: the backup card's problem: `stale` (none newer than BACKUP_STALE_DAYS), `none`, `failed`."""
    issue: str
    level: str
    last_backup_at: Optional[datetime] = None
    days_since: Optional[int] = None


class OverviewDeletionOut(BaseModel):
    """Admin review #8: pending deletion requests past their deadline / due within 3 days."""
    overdue: int
    due_soon: int


class OverviewTrendDayOut(BaseModel):
    """Admin review #12: one UTC day of the 30-day chart."""
    day: date
    signups: int
    active_students: int
    submitted: int


class OverviewLandingDayOut(BaseModel):
    """3c D5: one UTC day of the landing counters."""
    day: date
    views: int
    signups: int


class OverviewLandingLangOut(BaseModel):
    views: int = 0
    signups: int = 0


class OverviewLandingOut(BaseModel):
    """3c D5 (LANDING_DESIGN §6): landing visits (the beacon) and sign-ups (counted at account creation), 30 UTC days."""
    views: int
    signups: int
    by_lang: dict[str, OverviewLandingLangOut]
    days: list[OverviewLandingDayOut]


class OverviewOut(BaseModel):
    """FB8-5 S4: the admin overview's metrics and attention items (cached 60 s; D-FB8-5-4)."""
    users_total: int
    active_students_7d: int
    pro_active: int
    attempts_submitted_7d: int
    pending_teacher_requests: int
    catalog_pending: int = 0  # step 3b S1: courses waiting for a catalog decision (tile «Заявки в каталог»)
    catalog_revoked_7d: int = 0  # owner D10: courses that left the catalog in 7 days because the teacher was revoked
    storage_level: str
    reveals_last_hour: int
    reveal_alert: bool
    # DB_STORAGE_REVIEW 7.4: the stored database measurement (Services panel); None when it could not be read
    database: Optional[OverviewDatabaseOut] = None
    # admin review #8: None when that part could not be read (it fails alone)
    usage: Optional[list[OverviewUsageOut]] = None
    backup: Optional[OverviewBackupOut] = None
    deletion_requests: Optional[OverviewDeletionOut] = None
    trend: list[OverviewTrendDayOut] = Field(default_factory=list)  # admin review #12: 30 UTC days, oldest first
    landing: Optional[OverviewLandingOut] = None  # 3c D5; None when it could not be read (it fails alone)
    computed_at: datetime


class ApproveIn(BaseModel):
    note: Optional[str] = Field(default=None, max_length=500)


class RejectIn(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class TeacherStatusIn(BaseModel):
    status: Literal["approved", "revoked"]
    reason: Optional[str] = Field(default=None, max_length=500)


class DisableIn(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


# --- S1 admin security begin ---
class PlatformAdminIn(BaseModel):
    """Make (`true`) or remove (`false`) a platform admin; the acting admin's current authenticator code confirms it."""
    platform_admin: bool
    reason: str = Field(min_length=1, max_length=500)
    code: str = Field(min_length=1, max_length=40)


class EndSessionsIn(BaseModel):
    reason: str = Field(min_length=1, max_length=500)
# --- S1 admin security end ---


# --- admin fix round #9/#10 begin --- (person page «Курсы»; audit log filters)
class AdminUserEnrollmentOut(BaseModel):
    """One of the person's enrollments (any state), with the course it belongs to."""
    enrollment_id: uuid.UUID
    course_id: uuid.UUID
    course_title: dict
    course_default_language: str
    course_status: str
    course_deleted: bool
    role: str
    state: str
    source: str
    since: datetime
    removed_at: Optional[datetime] = None
    is_owner: bool


class AdminEnrollIn(BaseModel):
    course_id: uuid.UUID
    reason: Optional[str] = Field(default=None, max_length=500)


class OptionalReasonBody(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=500)


class AuditActionsOut(BaseModel):
    actions: list[str]
# --- admin fix round #9/#10 end ---
