from datetime import datetime, timezone
import sqlalchemy as sa
from sqlalchemy import BigInteger, Column, String, Integer, DateTime, Boolean, ForeignKey, CheckConstraint, Index
from app.db.session import Base


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True)
    email = Column(String, unique=True, index=True, nullable=False)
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

