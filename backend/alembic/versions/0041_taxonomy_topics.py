"""Taxonomy topics (docs/phases/COURSE_GENERALITY_AUDIT.md 4.3, slice G2)

Revision ID: 0041_taxonomy_topics
Revises: 0040_exam_space
Create Date: 2026-12-07

Additive, short DDL, no data change:
1. `taxonomy_topics`: the topics of an exam profile (profile and part keys are code: no FK), trilingual title,
   aliases (the free-text strings imports carry), list position, `archived_at`. UNIQUE (profile_key, key); INDEX
   (profile_key, part_key, position).
2. `module_topics` (module_id CASCADE, topic_id RESTRICT; PK (module_id, topic_id); INDEX topic_id).
3. `bank_questions.topic_id` nullable FK RESTRICT + INDEX (analytics by topic). Existing rows stay NULL: the backfill is
   `scripts/backfill_topic_ids.py` (dry run first, owner-visible), never this migration.
4. `admin_audit_log.target_type` CHECK gains `'taxonomy_topic'` (drop and recreate; the model holds the same list).

Downgrade drops the column, both tables and the audit rows of the topics (as 0038 does for its target type).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0041_taxonomy_topics"
down_revision: Union[str, None] = "0040_exam_space"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UUID = sa.Uuid(as_uuid=True)
JSONType = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
T = "taxonomy_topics"
FK_BQ = "fk_bank_questions_topic_id_taxonomy_topics"
IX_BQ = "ix_bank_questions_topic_id"
CK_TARGET = "ck_admin_audit_log_target_type_valid"
_TARGETS = ("target_type IN ('user','course','teacher_request','enrollment','organization','invitation',"
            "'exam_template','assessment','access_batch','access_code','access_pass','platform_setting',"
            "'platform_announcement'")
OLD_TARGETS = _TARGETS + ")"
NEW_TARGETS = _TARGETS + ",'taxonomy_topic')"


def upgrade() -> None:
    op.create_table(
        T,
        sa.Column("id", UUID, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("profile_key", sa.String(length=32), nullable=False),
        sa.Column("part_key", sa.String(length=40), nullable=False),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("title", JSONType, nullable=False),
        sa.Column("aliases", JSONType, server_default=sa.text("'[]'"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{T}")),
        sa.UniqueConstraint("profile_key", "key", name="uq_taxonomy_topics_profile_key_key"),
    )
    op.create_index("ix_taxonomy_topics_profile_part_position", T, ["profile_key", "part_key", "position"])

    op.create_table(
        "module_topics",
        sa.Column("module_id", UUID, nullable=False),
        sa.Column("topic_id", UUID, nullable=False),
        sa.ForeignKeyConstraint(["module_id"], ["course_modules.id"],
                                name=op.f("fk_module_topics_module_id_course_modules"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["topic_id"], [f"{T}.id"],
                                name=op.f("fk_module_topics_topic_id_taxonomy_topics"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("module_id", "topic_id", name="pk_module_topics"),
    )
    op.create_index("ix_module_topics_topic_id", "module_topics", ["topic_id"])

    with op.batch_alter_table("bank_questions") as b:
        b.add_column(sa.Column("topic_id", UUID, nullable=True))
        b.create_foreign_key(op.f(FK_BQ), T, ["topic_id"], ["id"], ondelete="RESTRICT")
    op.create_index(IX_BQ, "bank_questions", ["topic_id"])

    with op.batch_alter_table("admin_audit_log") as b:
        b.drop_constraint(op.f(CK_TARGET), type_="check")
        b.create_check_constraint(op.f(CK_TARGET), NEW_TARGETS)


def downgrade() -> None:
    op.execute("DELETE FROM admin_audit_log WHERE target_type = 'taxonomy_topic'")
    with op.batch_alter_table("admin_audit_log") as b:
        b.drop_constraint(op.f(CK_TARGET), type_="check")
        b.create_check_constraint(op.f(CK_TARGET), OLD_TARGETS)
    op.drop_index(IX_BQ, table_name="bank_questions")
    with op.batch_alter_table("bank_questions") as b:
        b.drop_constraint(op.f(FK_BQ), type_="foreignkey")
        b.drop_column("topic_id")
    op.drop_index("ix_module_topics_topic_id", table_name="module_topics")
    op.drop_table("module_topics")
    op.drop_index("ix_taxonomy_topics_profile_part_position", table_name=T)
    op.drop_table(T)
