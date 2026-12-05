"""Migration 0038_platform_announcements. One row per announcement; not the course `announcements` table.

Texts: `text_ru` is required, `text_ky` / `text_en` fall back to it. Active = `starts_at <= now`, `ends_at` empty or later,
not archived. Email: `email_state` none -> queued -> sending -> done, or cancelled. The sender claims a batch by moving
`email_cursor` (the last recipient user id) with a conditional UPDATE before it sends, so a repeated or concurrent run
never mails a person twice. `email_day` / `email_day_sent`: what this announcement sent on that UTC day; the daily budget
is the sum over every announcement for today (stored state, never memory)."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Optional

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, Uuid, false, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.lms.core.models import utcnow

LEVELS = ("info", "warning")
EMAIL_STATES = ("none", "queued", "sending", "done", "cancelled")
TEXT_MAX = 1000


def _in(col: str, values) -> str:
    return f"{col} IN (" + ",".join(f"'{v}'" for v in values) + ")"


class PlatformAnnouncement(Base):
    __tablename__ = "platform_announcements"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    text_ru: Mapped[str] = mapped_column(String(TEXT_MAX), nullable=False)
    text_ky: Mapped[Optional[str]] = mapped_column(String(TEXT_MAX), nullable=True)
    text_en: Mapped[Optional[str]] = mapped_column(String(TEXT_MAX), nullable=True)
    level: Mapped[str] = mapped_column(String(16), nullable=False, default="info", server_default="info")
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_id: Mapped[Optional[str]] = mapped_column(String(64), ForeignKey("users.id", ondelete="SET NULL"),
                                                         nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow,
                                                 nullable=False)
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    send_email: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    email_state: Mapped[str] = mapped_column(String(16), nullable=False, default="none", server_default="none")
    email_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    email_sent: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    email_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    email_cursor: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    email_day: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    email_day_sent: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))

    __table_args__ = (
        CheckConstraint(_in("level", LEVELS), name="level_valid"),
        CheckConstraint(_in("email_state", EMAIL_STATES), name="email_state_valid"),
        CheckConstraint("ends_at IS NULL OR ends_at > starts_at", name="window_valid"),
        Index("ix_platform_announcements_active", "archived_at", "starts_at"),
        Index("ix_platform_announcements_created_at_id", "created_at", "id"),
        Index("ix_platform_announcements_email_state", "email_state"),
    )
