"""DB-backed fixed-window rate limiter (works across workers, no Redis).

`hit` uses its own connection and commits immediately, so the counter survives a rollback of
the request's session. Call `hit`/`peek` only when the request session has no uncommitted
writes (SQLite would otherwise wait on its own file lock).
"""
from __future__ import annotations

import hashlib
import logging
import random
import threading
import time
from dataclasses import dataclass

from sqlalchemy import BigInteger, Index, Integer, String, and_, create_engine, delete, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Mapped, mapped_column

from app.db import session as db_session
from app.db.session import Base
from app.core.config import settings
from app.lms.core.errors import RateLimited

logger = logging.getLogger(__name__)


class RateLimitBucket(Base):
    __tablename__ = "rate_limit_buckets"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    window_start: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False)
    expires_at: Mapped[int] = mapped_column(BigInteger, nullable=False)

    __table_args__ = (Index("ix_rate_limit_buckets_expires_at", "expires_at"),)


@dataclass(frozen=True)
class Limit:
    name: str
    limit: int
    window_seconds: int
    is_ip_rule: bool = False


JOIN_USER_10M = Limit("join_user_10m", 10, 600)
JOIN_USER_24H = Limit("join_user_24h", 30, 86400)
JOIN_IP_FAIL_10M = Limit("join_ip_fail_10m", 60, 600, is_ip_rule=True)
TEACHER_REQUEST_24H = Limit("teacher_request_24h", 3, 86400)
STAFF_ADD_1H = Limit("staff_add_1h", 30, 3600)
LISTING_REQUEST_24H = Limit("listing_request_24h", 20, 86400)  # step 3b: catalog listing requests, per person


def student_view_limit() -> Limit:
    """UX rework S1: entering Student view (a token and, the first time, a test student)."""
    return Limit("student_view_1h", 120, 3600)


def student_view_reset_limit() -> Limit:
    """UX rework S1: every reset leaves one retired test student behind, so resets are bounded."""
    return Limit("student_view_reset_1h", 30, 3600)


def attempt_start_limit() -> Limit:
    """Phase 3 (P3-28): attempt starts, per user. Built per call so settings overrides apply."""
    return Limit("attempt_start_10m", settings.ATTEMPT_START_RATE_PER_10M, 600)


# --- CP-1 begin --- (docs/designs/content-protection.md H1, M2; built per call so settings overrides apply)
def attempt_start_day_limit() -> Limit:
    """New student attempts a day across every assessment, per user (staff previews are not counted)."""
    return Limit("attempt_start_24h", settings.ATTEMPT_START_RATE_PER_DAY, 86400)


def practice_check_limits() -> list[Limit]:
    """Item checks (`POST /attempts/{id}/items/{pos}/check`; each reveals a key), per user: a minute and a day."""
    return [Limit("practice_check_1m", settings.PRACTICE_CHECK_RATE_PER_MIN, 60),
            Limit("practice_check_24h", settings.PRACTICE_CHECK_RATE_PER_DAY, 86400)]
# --- CP-1 end ---


# --- STUDENT_STEP1 S2 begin --- (inline lesson checks, design 5.3; built per call so settings overrides apply)
def inline_start_limit() -> Limit:
    """New inline attempts, keyed `user:assessment` (resumes are free)."""
    return Limit("inline_start_24h", settings.INLINE_START_RATE_PER_DAY, 86400)


def inline_answer_limit() -> Limit:
    """Inline answers, keyed by user."""
    return Limit("inline_answer_1m", settings.INLINE_ANSWER_RATE_PER_MIN, 60)
# --- STUDENT_STEP1 S2 end ---


# --- Phase 7a S4 begin --- (PHASE_7A_DESIGN 3.8)
def access_code_fail_limit() -> Limit:
    """Quiz access code tries, per user and assessment: 10 per 10 minutes (every try counts, security review 7a)."""
    return Limit("access_code_fail_10m", 10, 600)


def access_code_day_limit() -> Limit:
    """Quiz access code tries, per user and assessment: 30 per 24 hours."""
    return Limit("access_code_try_24h", 30, 86400)


def access_code_ip_limit() -> Limit:
    """Quiz access code tries, per client IP and assessment (enforced only with RATE_LIMIT_IP_ENFORCE)."""
    return Limit("access_code_ip_10m", 2000, 600, is_ip_rule=True)  # counts successes: one school shares an IP (F3)
# --- Phase 7a S4 end ---


def grade_item_limit() -> Limit:
    """Phase 3 (P3-28): manual item scoring, per user."""
    return Limit("grade_item_1h", settings.GRADE_ITEM_RATE_PER_HOUR, 3600)


def grades_release_limit() -> Limit:
    """Phase 4 (P4-21): release/unrelease grades, per user."""
    return Limit("grades_release_1h", settings.GRADES_RELEASE_RATE_PER_HOUR, 3600)


def grades_regrade_limit() -> Limit:
    """Phase 4 (P4-21): regrade requests, per user."""
    return Limit("grades_regrade_1h", settings.GRADES_REGRADE_RATE_PER_HOUR, 3600)


def scheme_write_limit() -> Limit:
    """Phase 4 (P4-21): grading scheme create/version/title/delete/restore, per user."""
    return Limit("scheme_write_1h", settings.SCHEME_WRITE_RATE_PER_HOUR, 3600)


def scheme_preview_limit() -> Limit:
    """Phase 4 (P4-21): scheme preview, per user."""
    return Limit("scheme_preview_1m", settings.SCHEME_PREVIEW_RATE_PER_MIN, 60)


# --- Phase 8a S2 begin --- (PHASE_8A_DESIGN 6.6, 7.1)
def progress_limit() -> Limit:
    """Module item view + mark-done facts, per user (shared by both routes)."""
    from app.lms.modules.ids import PROGRESS_RATE_PER_HOUR

    return Limit("progress_1h", PROGRESS_RATE_PER_HOUR, 3600)


def module_reapply_limit() -> Limit:
    """"Re-apply rules" (course or module scope), per user."""
    from app.lms.modules.ids import REAPPLY_RATE_PER_HOUR

    return Limit("module_reapply_1h", REAPPLY_RATE_PER_HOUR, 3600)
# --- Phase 8a S2 end ---


def sandbox_open_limit() -> Limit:
    """Phase 8b fix L3: opening an exam template's sandbox (ensure + sync), per user."""
    from app.lms.exam_templates.ids import SANDBOX_OPEN_RATE_PER_HOUR

    return Limit("sandbox_open_1h", SANDBOX_OPEN_RATE_PER_HOUR, 3600)

# --- Phase 11 S4 begin --- (PHASE_11_DESIGN 5.1)
# Security review: an email-only rule low enough to stop guessing lets anyone lock a student out of sign-in, so the
# tight rule is per email and address; the email-only caps stay high, for guessing spread over many addresses.
LOGIN_EMAIL_IP_FAIL_10M = Limit("login_email_ip_fail_10m", 10, 600)
LOGIN_EMAIL_FAIL_10M = Limit("login_email_fail_10m", 100, 600)
LOGIN_EMAIL_FAIL_24H = Limit("login_email_fail_24h", 500, 86400)
LOGIN_IP_FAIL_10M = Limit("login_ip_fail_10m", 300, 600, is_ip_rule=True)
REGISTER_IP_1H = Limit("register_ip_1h", 120, 3600, is_ip_rule=True)
# CP-1 (H2): a day's registrations from one address; a school or a mobile carrier (CGNAT) shares an address, so the
# hour rule stays at 120 and the day caps the sustained rate at 300 (was 2,880)
REGISTER_IP_24H = Limit("register_ip_24h", 300, 86400, is_ip_rule=True)
VERIFY_IP_FAIL_10M = Limit("verify_ip_fail_10m", 60, 600, is_ip_rule=True)
FORGOT_EMAIL_1H = Limit("forgot_email_1h", 5, 3600)
FORGOT_IP_1H = Limit("forgot_ip_1h", 60, 3600, is_ip_rule=True)
RESET_IP_FAIL_10M = Limit("reset_ip_fail_10m", 30, 600, is_ip_rule=True)
PAIR_CREATE_USER_1H = Limit("pair_create_user_1h", 5, 3600)
PAIR_REDEEM_USER_10M = Limit("pair_redeem_user_10m", 10, 600)
PAIR_REDEEM_USER_24H = Limit("pair_redeem_user_24h", 30, 86400)
PAIR_REDEEM_IP_FAIL_10M = Limit("pair_redeem_ip_fail_10m", 60, 600, is_ip_rule=True)
# --- Phase 11 S4 end ---
# --- S1 admin security begin --- two-step login (app/lms/mfa): every try on one challenge counts; wrong codes count per
# account across challenges, setup screens and code-confirmed admin actions
MFA_CHALLENGE_TRY = Limit("mfa_challenge_try", 5, 900)
MFA_USER_FAIL_1H = Limit("mfa_user_fail_1h", 10, 3600)
MFA_SETUP_1H = Limit("mfa_setup_1h", 10, 3600)
# security review: every /auth/mfa try counts up front (parallel challenges cannot burst past the failure rule)
MFA_USER_TRY_1H = Limit("mfa_user_try_1h", 30, 3600)
MFA_IP_TRY_10M = Limit("mfa_ip_try_10m", 120, 600, is_ip_rule=True)
# --- Social sign-in begin --- (AUTH_SOCIAL_DESIGN 5): password login is unaffected by these buckets
OAUTH_START_IP_10M = Limit("oauth_start_ip_10m", 60, 600, is_ip_rule=True)  # every hit
OAUTH_CALLBACK_IP_10M = Limit("oauth_callback_ip_10m", 60, 600, is_ip_rule=True)  # every hit (a token call each)
OAUTH_COMPLETE_IP_10M = Limit("oauth_complete_ip_10m", 120, 600, is_ip_rule=True)  # every hit
OAUTH_COMPLETE_IP_FAIL_10M = Limit("oauth_complete_ip_fail_10m", 30, 600, is_ip_rule=True)  # bad ticket, bad profile
# --- Social sign-in end ---


def login_failure_rules(clean_email: str, ip_key) -> list[tuple[str, Limit]]:
    """The failures-only rules of /auth/login; the password checks of the two-step login setup count on the same ones."""
    rules = [(f"email:{clean_email}:ip:{ip_key or 'none'}", LOGIN_EMAIL_IP_FAIL_10M),
             (f"email:{clean_email}", LOGIN_EMAIL_FAIL_10M),
             (f"email:{clean_email}", LOGIN_EMAIL_FAIL_24H)]
    if ip_key:
        rules.append((f"ip:{ip_key}", LOGIN_IP_FAIL_10M))
    return rules
# --- S1 admin security end ---

_CLEANUP_PROBABILITY = 1 / 200
_CLEANUP_BATCH = 1000

_rl_engines: dict = {}
_rl_lock = threading.Lock()


def _engine():
    """Own small pool on Postgres so a request never waits on the app pool while holding a
    rate-limit connection (and vice versa). SQLite reuses the app engine (shared file DB)."""
    app_engine = db_session.engine
    if app_engine.dialect.name != "postgresql":
        return app_engine
    url = app_engine.url.render_as_string(hide_password=False)
    eng = _rl_engines.get(url)
    if eng is None:
        with _rl_lock:
            eng = _rl_engines.get(url)
            if eng is None:
                eng = create_engine(
                    url, connect_args=dict(db_session.connect_args),
                    pool_size=2, max_overflow=3, pool_timeout=5, pool_pre_ping=True, pool_recycle=300,
                )
                db_session.install_statement_timeout(eng)
                _rl_engines[url] = eng
    return eng


def _now() -> int:
    return int(time.time())


def _bucket_key(key: str, rule: Limit) -> str:
    # Distinct rules on the same key must not share a counter; the hash is never truncated.
    return f"{rule.name}:{hashlib.sha256(key.encode('utf-8')).hexdigest()}"


def _window(now: int, rule: Limit) -> int:
    return now - now % rule.window_seconds


def _cleanup(engine, now: int) -> None:
    t = RateLimitBucket.__table__
    try:
        with engine.begin() as conn:
            if engine.dialect.name == "postgresql":
                conn.execute(
                    text("DELETE FROM rate_limit_buckets WHERE ctid IN (SELECT ctid FROM rate_limit_buckets "
                         "WHERE expires_at < :now LIMIT :n)"),
                    {"now": now, "n": _CLEANUP_BATCH},
                )
            else:
                conn.execute(delete(t).where(t.c.expires_at < now))
    except Exception:  # cleanup is best-effort
        logger.warning("rate limit cleanup failed", exc_info=True)


def hit(key: str, rule: Limit) -> tuple[bool, int]:
    """Count one event. Returns (allowed, retry_after_seconds).

    IP rules only count (and log) unless settings.RATE_LIMIT_IP_ENFORCE is True."""
    engine = _engine()
    now = _now()
    ws = _window(now, rule)
    expires = ws + rule.window_seconds
    t = RateLimitBucket.__table__
    ins = (pg_insert if engine.dialect.name == "postgresql" else sqlite_insert)(t).values(
        key=_bucket_key(key, rule), window_start=ws, count=1, expires_at=expires
    )
    stmt = ins.on_conflict_do_update(
        index_elements=[t.c.key, t.c.window_start], set_={"count": t.c.count + 1}
    ).returning(t.c.count)
    with engine.begin() as conn:
        count = conn.execute(stmt).scalar_one()
    if random.random() < _CLEANUP_PROBABILITY:
        _cleanup(engine, now)
    if count <= rule.limit:
        return True, 0
    if rule.is_ip_rule and not settings.RATE_LIMIT_IP_ENFORCE:
        logger.info("rate limit (log-only) rule=%s key_hash=%s count=%s", rule.name,
                    hashlib.sha256(key.encode("utf-8")).hexdigest()[:16], count)
        return True, 0
    return False, max(1, expires - now)


def peek(key: str, rule: Limit) -> tuple[bool, int]:
    """Read only. allowed=True means the next event would still be counted below the limit."""
    engine = _engine()
    now = _now()
    ws = _window(now, rule)
    t = RateLimitBucket.__table__
    with engine.connect() as conn:
        count = conn.execute(
            select(t.c.count).where(t.c.key == _bucket_key(key, rule), t.c.window_start == ws)
        ).scalar_one_or_none() or 0
    if count < rule.limit:
        return True, 0
    if rule.is_ip_rule and not settings.RATE_LIMIT_IP_ENFORCE:
        return True, 0
    return False, max(1, ws + rule.window_seconds - now)


def enforce(key: str, rule: Limit) -> None:
    allowed, retry = hit(key, rule)
    if not allowed:
        raise RateLimited("Too many requests", details={"retry_after_seconds": retry})


# --- Phase 11 S4 begin --- (PHASE_11_DESIGN 5.1) Auth routes: never a 500 and never a closed door because of the limiter.
def peek_all(rules: list[tuple[str, Limit]]) -> tuple[bool, int]:
    """One read for all rules of a failures-only check, so a successful login costs one query and no write. Same answer
    as `peek` per rule; the longest wait wins. An unreachable limiter lets the request through."""
    keyed = [(key, rule) for key, rule in rules if not rule.is_ip_rule or settings.RATE_LIMIT_IP_ENFORCE]
    if not keyed:
        return True, 0
    try:
        now = _now()
        t = RateLimitBucket.__table__
        wanted = {(_bucket_key(key, rule), _window(now, rule)): rule for key, rule in keyed}
        with _engine().connect() as conn:
            rows = conn.execute(select(t.c.key, t.c.window_start, t.c.count).where(
                or_(*(and_(t.c.key == k, t.c.window_start == ws) for k, ws in wanted)))).all()
    except Exception:
        logger.warning("rate limit check failed, request allowed", exc_info=True)
        return True, 0
    retry = 0
    for key, window_start, count in rows:
        rule = wanted[(key, window_start)]
        if count >= rule.limit:
            retry = max(retry, max(1, window_start + rule.window_seconds - now))
    return retry == 0, retry


def record_failures(rules: list[tuple[str, Limit]]) -> None:
    """Count one failure on every rule. Best effort: the caller's answer is already decided."""
    for key, rule in rules:
        try:
            hit(key, rule)
        except Exception:
            logger.warning("rate limit count failed rule=%s", rule.name, exc_info=True)


def hit_all(rules: list[tuple[str, Limit]]) -> tuple[bool, int]:
    """Count one event on the rules in order, stopping at the first refusal. An unreachable limiter lets it through."""
    for key, rule in rules:
        try:
            allowed, retry = hit(key, rule)
        except Exception:
            logger.warning("rate limit count failed rule=%s, request allowed", rule.name, exc_info=True)
            continue
        if not allowed:
            return False, retry
    return True, 0
# --- Phase 11 S4 end ---
