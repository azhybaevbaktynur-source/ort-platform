"""The study plan tables (docs/phases/DIAGNOSTIC_ONBOARDING_DESIGN.md C.2, C.12; migration 0042_diagnostic_plan).

Slice D1 creates them empty; slice D3 writes them (events only, C.5). All three are personal data of the student
(privacy registry: deleted with the account, exported), keyed by (user, exam course):

- `TopicEstimate`: the inferred per-topic estimate (derived, rebuildable from `attempt_items`).
- `StudyPlan`: the plan header: the student's own exam date and weekly minutes, the onboarding / diagnostic state.
- `StudyPlanModule`: the recommended order and mark of each module, with the topic ids behind the mark."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, ForeignKey, ForeignKeyConstraint, Integer, Numeric, PrimaryKeyConstraint,
    SmallInteger, String, Uuid, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.lms.core.models import TimestampMixin, utcnow
from app.lms.core.types import JSONType

DIAGNOSTIC_STATES = ("none", "skipped", "partial", "done")
MARKS = ("start_here", "normal", "review_first", "known", "optional")


def _user_fk():
    return mapped_column(String(64), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)


def _course_fk(**kw):
    return mapped_column(Uuid(as_uuid=True), ForeignKey("courses.id", ondelete="RESTRICT"), nullable=False, **kw)


class TopicEstimate(Base):
    __tablename__ = "topic_estimates"

    user_id: Mapped[str] = _user_fk()
    course_id: Mapped[uuid.UUID] = _course_fk()  # the exam course
    topic_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("taxonomy_topics.id", ondelete="RESTRICT"), nullable=False)
    w_correct: Mapped[Decimal] = mapped_column(Numeric(8, 3), nullable=False, default=0, server_default="0")
    w_total: Mapped[Decimal] = mapped_column(Numeric(8, 3), nullable=False, default=0, server_default="0")
    n_answers: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    n_diag: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    n_ext: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")  # C.5 `known` guard
    p: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4), nullable=True)
    lo: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4), nullable=True)
    hi: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4), nullable=True)
    band: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    last_answer_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow,
                                                 onupdate=utcnow)

    # the PK's (user_id, course_id) prefix serves the design's INDEX (user_id, course_id)
    __table_args__ = (PrimaryKeyConstraint("user_id", "course_id", "topic_id", name="pk_topic_estimates"),)


class StudyPlan(TimestampMixin, Base):
    __tablename__ = "study_plans"

    user_id: Mapped[str] = _user_fk()
    course_id: Mapped[uuid.UUID] = _course_fk()  # the exam course
    exam_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    weekly_minutes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    diagnostic_state: Mapped[str] = mapped_column(String(12), nullable=False, default="none", server_default="none")
    diagnostic_form: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)
    diagnostic_offered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    diagnostic_skipped_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    fits: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    needed_minutes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    available_minutes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    built_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        PrimaryKeyConstraint("user_id", "course_id", name="pk_study_plans"),
        CheckConstraint("diagnostic_state IN ('none','skipped','partial','done')", name="diagnostic_state_valid"),
    )


class StudyPlanModule(Base):
    __tablename__ = "study_plan_modules"

    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    course_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    module_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("course_modules.id", ondelete="CASCADE"), nullable=False)
    lesson_course_id: Mapped[uuid.UUID] = _course_fk()
    mark: Mapped[str] = mapped_column(String(12), nullable=False, default="normal", server_default="normal")
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict, server_default=text("'{}'"))
    overridden: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow,
                                                 onupdate=utcnow)

    __table_args__ = (
        PrimaryKeyConstraint("user_id", "course_id", "module_id", name="pk_study_plan_modules"),
        ForeignKeyConstraint(["user_id", "course_id"], ["study_plans.user_id", "study_plans.course_id"],
                             name="fk_study_plan_modules_user_id_study_plans", ondelete="CASCADE"),
        CheckConstraint("mark IN ('start_here','normal','review_first','known','optional')", name="mark_valid"),
    )


__all__ = ["TopicEstimate", "StudyPlan", "StudyPlanModule", "DIAGNOSTIC_STATES", "MARKS"]
