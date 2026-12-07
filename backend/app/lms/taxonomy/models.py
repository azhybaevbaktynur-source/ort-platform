"""Topics of an exam profile (docs/phases/COURSE_GENERALITY_AUDIT.md 4.3, slice G2; migration 0041_taxonomy_topics).

- `TaxonomyTopic`: one row per topic of a profile (`profile_key` is a code profile key, `part_key` one of its parts:
  service checks, no FK). Topics are content: platform admins and the content studio write them over
  `/admin/taxonomy/{profile}/topics`; they are archived, never deleted (`module_topics` and `bank_questions.topic_id`
  reference them with RESTRICT). `aliases`: the free-text topic strings imports carry, in any language.
- `ModuleTopic`: the topics a module teaches (<= 10, same profile). DIAGNOSTIC_ONBOARDING_DESIGN D1 adds `role` here and
  `weight` / `diag_items` on the topic; keep both additive.

Imported by `app/lms/models.py`; not by `taxonomy/__init__` (that stays light: `modules.ids` imports it at load)."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Index, Integer, PrimaryKeyConstraint, String, UniqueConstraint, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.lms.core.models import TimestampMixin, UUIDPKMixin
from app.lms.core.types import JSONType


class TaxonomyTopic(UUIDPKMixin, TimestampMixin, Base):
    __tablename__ = "taxonomy_topics"

    profile_key: Mapped[str] = mapped_column(String(32), nullable=False)
    part_key: Mapped[str] = mapped_column(String(40), nullable=False)
    key: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[dict] = mapped_column(JSONType, nullable=False)  # LocalizedText {en, ky, ru}
    aliases: Mapped[list] = mapped_column(JSONType, nullable=False, default=list, server_default=text("'[]'"))
    position: Mapped[int] = mapped_column(Integer, nullable=False)  # list order within the profile (service-owned)
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("profile_key", "key", name="uq_taxonomy_topics_profile_key_key"),
        Index("ix_taxonomy_topics_profile_part_position", "profile_key", "part_key", "position"),
    )


class ModuleTopic(Base):
    __tablename__ = "module_topics"

    module_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("course_modules.id", ondelete="CASCADE"), nullable=False)
    topic_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("taxonomy_topics.id", ondelete="RESTRICT"), nullable=False)

    __table_args__ = (
        PrimaryKeyConstraint("module_id", "topic_id", name="pk_module_topics"),
        Index("ix_module_topics_topic_id", "topic_id"),
    )


__all__ = ["TaxonomyTopic", "ModuleTopic"]
