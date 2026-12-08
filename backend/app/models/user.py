from datetime import datetime, timezone
import sqlalchemy as sa
from sqlalchemy import (BigInteger, Column, String, Integer, DateTime, Boolean, ForeignKey, CheckConstraint, Index,
                        event)
from app.db.session import Base

GMAIL_DOMAINS = frozenset({"gmail.com", "googlemail.com"})


def canonical_email(email):
    """CP-1 (docs/designs/content-protection.md H2): the mailbox an address delivers to, for the accounts-per-mailbox cap
    check only (sign-in and mail use the stored address unchanged). Lowercase; `+tag` dropped for every provider;
    Gmail / Googlemail also ignore dots and are one domain. Must match migration 0044_email_canonical's backfill."""
    if email is None:
        return None
    e = email.strip().lower()
    local, sep, domain = e.rpartition("@")
    if not sep or not local:
        return e
    base = local.split("+", 1)[0] or local
    if domain in GMAIL_DOMAINS:
        base = base.replace(".", "") or base
        domain = "gmail.com"
    return f"{base}@{domain}"


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True)
    email = Column(String, unique=True, index=True, nullable=False)
    # CP-1 (H2): `canonical_email(email)`, kept in step by the `set` listener below; NOT unique (a mailbox may hold up
    # to MAX_ACCOUNTS_PER_MAILBOX accounts), checked by registration, social sign-up, verification and email change
    email_canonical = Column(String, nullable=True, index=True)
    password_hash = Column(String, nullable=False)
    phone = Column(String, nullable=True)
    display_name = Column(String, nullable=True)
    reset_token = Column(String, nullable=True, index=True)  # sha256 of the emailed reset token, never the token itself
    reset_token_expires = Column(DateTime, nullable=True)
    reset_requested_at = Column(DateTime, nullable=True)
    # False only for self-registered accounts that have not entered the emailed one-time code yet.
    # Accounts created by admins/seeds (and all accounts that existed before verification) count as verified.
    email_verified = Column(Boolean, default=True, nullable=False)
    email_code_hash = Column(String, nullable=True)
    email_code_expires = Column(DateTime, nullable=True)
    email_code_attempts = Column(Integer, default=0, nullable=False)
    email_code_sent_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    # Phase 1 (LMS): platform admin flag, teacher approval, UI locale, account disable
    is_platform_admin = Column(Boolean, default=False, nullable=False, server_default=sa.false())
    teacher_status = Column(String(16), default="none", nullable=False, server_default="none")
    locale = Column(String(2), nullable=True)
    age_band = Column(String(16), nullable=True)  # reserved
    disabled_at = Column(DateTime(timezone=True), nullable=True)
    disabled_by_id = Column(String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    disabled_reason = Column(String(500), nullable=True)
    # UX rework S1: the per-course test student of Student view (app/lms/student_view); never signs in, limited by a
    # deny-by-default route allow-list and excluded from every staff list, count and lock
    is_test_student = Column(Boolean, default=False, nullable=False, server_default=sa.false())
    # Phase 11 S1 (PHASE_11_DESIGN 2): `legacy` = existing account, nothing restricted; see app/lms/privacy/gate.py
    consent_state = Column(String(20), default="legacy", nullable=False, server_default="legacy")
    consent_due_at = Column(DateTime(timezone=True), nullable=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)  # the row stays as a tombstone (privacy/anonymize.py)
    token_version = Column(Integer, default=0, nullable=False, server_default="0")
    # S1 admin security (app/lms/mfa): two-step login. The TOTP secret is stored only encrypted (AES-GCM, key derived from
    # SECRET_KEY); `mfa_pending_secret_enc` holds a secret shown during setup until a code confirms it. `mfa_last_step`
    # is the last accepted 30-second time step: a code is never accepted twice.
    mfa_secret_enc = Column(String(255), nullable=True)
    mfa_pending_secret_enc = Column(String(255), nullable=True)
    mfa_enabled_at = Column(DateTime(timezone=True), nullable=True)
    mfa_last_step = Column(BigInteger, nullable=True)
    # S4 person page: set when a full sign-in issues a token (password, email-code verify, the two-step login step);
    # never on /auth/refresh
    last_login_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint("teacher_status IN ('none','pending','approved','revoked')", name="teacher_status_valid"),
        CheckConstraint("locale IS NULL OR locale IN ('en','ru','ky')", name="locale_valid"),
        CheckConstraint(
            "age_band IS NULL OR age_band IN ('under_14','14_17','18_plus')", name="age_band_valid"
        ),
        CheckConstraint(
            "consent_state IN ('legacy','ok','pending_guardian','exempt','withdrawn')", name="consent_state_valid"
        ),
        Index("ix_users_teacher_status", "teacher_status"),
        Index("ix_users_created_at_id", "created_at", "id"),  # S4: the admin users list pages by (created_at, id)
    )



@event.listens_for(User.email, "set")
def _sync_email_canonical(target, value, _old, _initiator):
    """Every ORM write of `users.email` (constructor included) keeps `email_canonical` in step."""
    target.email_canonical = canonical_email(value)


def mailbox_full(db, email, *, exclude_id=None) -> bool:
    """CP-1 (H2): whether the mailbox of `email` already holds `MAX_ACCOUNTS_PER_MAILBOX` live, verified accounts
    (test students and deleted tombstones aside; `exclude_id` is the account being created or moved). People keep a
    few accounts on one mailbox on purpose (teacher and student are separate accounts, `+alias`), so only an account
    beyond the cap is refused. One indexed read of at most the cap's rows."""
    from app.core.config import settings

    cap = int(settings.MAX_ACCOUNTS_PER_MAILBOX)
    canon = canonical_email(email)
    if not canon or cap <= 0:
        return False
    stmt = sa.select(User.id).where(User.email_canonical == canon, User.email_verified.is_(True),
                                    User.deleted_at.is_(None), User.is_test_student.is_(False))
    if exclude_id is not None:
        stmt = stmt.where(User.id != exclude_id)
    return len(db.execute(stmt.limit(cap)).all()) >= cap
