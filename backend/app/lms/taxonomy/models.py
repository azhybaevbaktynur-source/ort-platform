"""Topics of an exam profile (docs/phases/COURSE_GENERALITY_AUDIT.md 4.3, slice G2; migration 0041_taxonomy_topics).

- `TaxonomyTopic`: one row per topic of a profile (`profile_key` is a code profile key, `part_key` one of its parts:
  service checks, no FK). Topics are content: platform admins and the content studio write them over
  `/admin/taxonomy/{profile}/topics`; they are archived, never deleted (`module_topics` and `bank_questions.topic_id`
  reference them with RESTRICT). `aliases`: the free-text topic strings imports carry, in any language.
- `ModuleTopic`: the topics of a module (<= 10, same profile) with a `role` (D1): `primary` = the module teaches it,
  `secondary` = it mentions or uses it. The plan, «С чего начать» and «Далее» read primary links only.
- `ModuleItemTopic` (D1, 0042): the same for a lesson (a page item), <= 10.
- D1 also adds `weight` ({lang: expected items per exam}, missing language -> 1) and `diag_items` (diagnostic items per
  topic, 1..4) on the topic (DIAGNOSTIC_ONBOARDING_DESIGN C.1-C.2).

Imported by `app/lms/models.py`; not by `taxonomy/__init__` (that stays light: `modules.ids` imports it at load)."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, Index, Integer, PrimaryKeyConstraint, SmallInteger, String, UniqueConstraint,
    Uuid, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.lms.core.models import TimestampMixin, UUIDPKMixin
from app.lms.core.types import JSONType

ROLES = ("primary", "secondary")  # D1: link roles of module and lesson topics
ROLE_CHECK = "role IN ('primary','secondary')"


class TaxonomyTopic(UUIDPKMixin, TimestampMixin, Base):
    __tablename__ = "taxonomy_topics"

    profile_key: Mapped[str] = mapped_column(String(32), nullable=False)
    part_key: Mapped[str] = mapped_column(String(40), nullable=False)
    key: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[dict] = mapped_column(JSONType, nullable=False)  # LocalizedText {en, ky, ru}
    aliases: Mapped[list] = mapped_column(JSONType, nullable=False, default=list, server_default=text("'[]'"))
    position: Mapped[int] = mapped_column(Integer, nullable=False)  # list order within the profile (service-owned)
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # D1 (0042): {lang: expected items of this topic per exam in that language}, e.g. {"ru": 6.6, "ky": 4.2}
    weight: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict, server_default=text("'{}'"))
    diag_items: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=2, server_default="2")

    __table_args__ = (
        UniqueConstraint("profile_key", "key", name="uq_taxonomy_topics_profile_key_key"),
        CheckConstraint("diag_items >= 1 AND diag_items <= 4", name="diag_items_valid"),
        Index("ix_taxonomy_topics_profile_part_position", "profile_key", "part_key", "position"),
    )


class ModuleTopic(Base):
    __tablename__ = "module_topics"

    module_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("course_modules.id", ondelete="CASCADE"), nullable=False)
    topic_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("taxonomy_topics.id", ondelete="RESTRICT"), nullable=False)
    role: Mapped[str] = mapped_column(String(10), nullable=False, default="primary", server_default="primary")  # D1

    __table_args__ = (
        PrimaryKeyConstraint("module_id", "topic_id", name="pk_module_topics"),
        CheckConstraint(ROLE_CHECK, name="role_valid"),
        Index("ix_module_topics_topic_id", "topic_id"),
    )


class ModuleItemTopic(Base):
    """D1 (0042): the topics of a lesson (page items only, <= 10, service-checked)."""
    __tablename__ = "module_item_topics"

    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("module_items.id", ondelete="CASCADE"), nullable=False)
    topic_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("taxonomy_topics.id", ondelete="RESTRICT"), nullable=False)
    role: Mapped[str] = mapped_column(String(10), nullable=False, default="primary", server_default="primary")

    __table_args__ = (
        PrimaryKeyConstraint("item_id", "topic_id", name="pk_module_item_topics"),
        CheckConstraint(ROLE_CHECK, name="role_valid"),
        Index("ix_module_item_topics_topic_id", "topic_id"),
    )


__all__ = ["TaxonomyTopic", "ModuleTopic", "ModuleItemTopic", "ROLES"]
