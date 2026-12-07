"""Diagnostic and study plan, data model (docs/phases/DIAGNOSTIC_ONBOARDING_DESIGN.md C.2, slice D1)

Revision ID: 0042_diagnostic_plan
Revises: 0041_taxonomy_topics
Create Date: 2026-12-07

Additive, short DDL, no data change:
1. `taxonomy_topics.weight` JSON NOT NULL DEFAULT '{}' ({lang: expected items per exam}) and `diag_items` SMALLINT NOT
   NULL DEFAULT 2 (CHECK 1..4).
2. `module_topics.role` VARCHAR(10) NOT NULL DEFAULT 'primary' (CHECK primary | secondary); existing links become
   primary (G2's `topic_ids` meant "the module teaches it").
3. `module_item_topics` (item_id CASCADE, topic_id RESTRICT, role; PK (item_id, topic_id); INDEX topic_id): lesson-level
   topics of page items.
4. `assessments.placement` CHECK gains 'diagnostic' (the existing `placement_lesson_plain` already forces preset none
   and not practice for every non-test placement); + `diagnostic_part` VARCHAR(40), `diagnostic_form` SMALLINT, CHECK
   `diagnostic_fields` (both set, form >= 1, iff placement = diagnostic) and the partial UNIQUE
   `uq_assessments_diagnostic_block` (course_id, diagnostic_form, diagnostic_part) WHERE placement = 'diagnostic' AND
   deleted_at IS NULL.
5. `assessment_version_stats.median_seconds` INTEGER NULL.
6. The plan tables `topic_estimates`, `study_plans`, `study_plan_modules` (empty; slice D3 writes them).

Downgrade drops the tables and columns; it refuses nothing, but diagnostic assessments (placement 'diagnostic') must be
gone first or the restored CHECK fails (D1 creates none).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0042_diagnostic_plan"
down_revision: Union[str, None] = "0041_taxonomy_topics"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UUID = sa.Uuid(as_uuid=True)
JSONType = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
TZ = sa.DateTime(timezone=True)
ROLE_CHECK = "role IN ('primary','secondary')"
CK_PLACEMENT = "ck_assessments_placement_valid"
OLD_PLACEMENT = "placement IN ('tests','lesson')"
NEW_PLACEMENT = "placement IN ('tests','lesson','diagnostic')"
DIAG_FIELDS = ("(placement = 'diagnostic') = (diagnostic_part IS NOT NULL AND diagnostic_form IS NOT NULL "
               "AND diagnostic_form >= 1)")
UQ_BLOCK = "uq_assessments_diagnostic_block"
BLOCK_WHERE = "placement = 'diagnostic' AND deleted_at IS NULL"


def upgrade() -> None:
    with op.batch_alter_table("taxonomy_topics") as b:
        b.add_column(sa.Column("weight", JSONType, server_default=sa.text("'{}'"), nullable=False))
        b.add_column(sa.Column("diag_items", sa.SmallInteger(), server_default="2", nullable=False))
        b.create_check_constraint(op.f("ck_taxonomy_topics_diag_items_valid"), "diag_items >= 1 AND diag_items <= 4")

    with op.batch_alter_table("module_topics") as b:
        b.add_column(sa.Column("role", sa.String(length=10), server_default="primary", nullable=False))
        b.create_check_constraint(op.f("ck_module_topics_role_valid"), ROLE_CHECK)

    op.create_table(
        "module_item_topics",
        sa.Column("item_id", UUID, nullable=False),
        sa.Column("topic_id", UUID, nullable=False),
        sa.Column("role", sa.String(length=10), server_default="primary", nullable=False),
        sa.CheckConstraint(ROLE_CHECK, name=op.f("ck_module_item_topics_role_valid")),
        sa.ForeignKeyConstraint(["item_id"], ["module_items.id"],
                                name=op.f("fk_module_item_topics_item_id_module_items"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["topic_id"], ["taxonomy_topics.id"],
                                name=op.f("fk_module_item_topics_topic_id_taxonomy_topics"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("item_id", "topic_id", name="pk_module_item_topics"),
    )
    op.create_index("ix_module_item_topics_topic_id", "module_item_topics", ["topic_id"])

    with op.batch_alter_table("assessments") as b:
        b.add_column(sa.Column("diagnostic_part", sa.String(length=40), nullable=True))
        b.add_column(sa.Column("diagnostic_form", sa.SmallInteger(), nullable=True))
        b.drop_constraint(op.f(CK_PLACEMENT), type_="check")
        b.create_check_constraint(op.f(CK_PLACEMENT), NEW_PLACEMENT)
        b.create_check_constraint(op.f("ck_assessments_diagnostic_fields"), DIAG_FIELDS)
    op.create_index(UQ_BLOCK, "assessments", ["course_id", "diagnostic_form", "diagnostic_part"], unique=True,
                    postgresql_where=sa.text(BLOCK_WHERE), sqlite_where=sa.text(BLOCK_WHERE))

    with op.batch_alter_table("assessment_version_stats") as b:
        b.add_column(sa.Column("median_seconds", sa.Integer(), nullable=True))

    op.create_table(
        "topic_estimates",
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("course_id", UUID, nullable=False),
        sa.Column("topic_id", UUID, nullable=False),
        sa.Column("w_correct", sa.Numeric(8, 3), server_default="0", nullable=False),
        sa.Column("w_total", sa.Numeric(8, 3), server_default="0", nullable=False),
        sa.Column("n_answers", sa.Integer(), server_default="0", nullable=False),
        sa.Column("n_diag", sa.Integer(), server_default="0", nullable=False),
        sa.Column("n_ext", sa.Integer(), server_default="0", nullable=False),
        sa.Column("p", sa.Numeric(5, 4), nullable=True),
        sa.Column("lo", sa.Numeric(5, 4), nullable=True),
        sa.Column("hi", sa.Numeric(5, 4), nullable=True),
        sa.Column("band", sa.String(length=8), nullable=True),
        sa.Column("last_answer_at", TZ, nullable=True),
        sa.Column("updated_at", TZ, nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_topic_estimates_user_id_users"),
                                ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], name=op.f("fk_topic_estimates_course_id_courses"),
                                ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["topic_id"], ["taxonomy_topics.id"],
                                name=op.f("fk_topic_estimates_topic_id_taxonomy_topics"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("user_id", "course_id", "topic_id", name="pk_topic_estimates"),
    )

    op.create_table(
        "study_plans",
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("course_id", UUID, nullable=False),
        sa.Column("created_at", TZ, nullable=False),
        sa.Column("updated_at", TZ, nullable=False),
        sa.Column("exam_date", sa.Date(), nullable=True),
        sa.Column("weekly_minutes", sa.Integer(), nullable=True),
        sa.Column("diagnostic_state", sa.String(length=12), server_default="none", nullable=False),
        sa.Column("diagnostic_form", sa.SmallInteger(), nullable=True),
        sa.Column("diagnostic_offered_at", TZ, nullable=True),
        sa.Column("diagnostic_skipped_at", TZ, nullable=True),
        sa.Column("fits", sa.Boolean(), nullable=True),
        sa.Column("needed_minutes", sa.Integer(), nullable=True),
        sa.Column("available_minutes", sa.Integer(), nullable=True),
        sa.Column("built_at", TZ, nullable=True),
        sa.CheckConstraint("diagnostic_state IN ('none','skipped','partial','done')",
                           name=op.f("ck_study_plans_diagnostic_state_valid")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_study_plans_user_id_users"),
                                ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], name=op.f("fk_study_plans_course_id_courses"),
                                ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("user_id", "course_id", name="pk_study_plans"),
    )

    op.create_table(
        "study_plan_modules",
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("course_id", UUID, nullable=False),
        sa.Column("module_id", UUID, nullable=False),
        sa.Column("lesson_course_id", UUID, nullable=False),
        sa.Column("mark", sa.String(length=12), server_default="normal", nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("reason", JSONType, server_default=sa.text("'{}'"), nullable=False),
        sa.Column("overridden", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("updated_at", TZ, nullable=False),
        sa.CheckConstraint("mark IN ('start_here','normal','review_first','known','optional')",
                           name=op.f("ck_study_plan_modules_mark_valid")),
        sa.ForeignKeyConstraint(["user_id", "course_id"], ["study_plans.user_id", "study_plans.course_id"],
                                name=op.f("fk_study_plan_modules_user_id_study_plans"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["module_id"], ["course_modules.id"],
                                name=op.f("fk_study_plan_modules_module_id_course_modules"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["lesson_course_id"], ["courses.id"],
                                name=op.f("fk_study_plan_modules_lesson_course_id_courses"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("user_id", "course_id", "module_id", name="pk_study_plan_modules"),
    )


def downgrade() -> None:
    op.drop_table("study_plan_modules")
    op.drop_table("study_plans")
    op.drop_table("topic_estimates")
    with op.batch_alter_table("assessment_version_stats") as b:
        b.drop_column("median_seconds")
    op.drop_index(UQ_BLOCK, table_name="assessments")
    with op.batch_alter_table("assessments") as b:
        b.drop_constraint(op.f("ck_assessments_diagnostic_fields"), type_="check")
        b.drop_constraint(op.f(CK_PLACEMENT), type_="check")
        b.create_check_constraint(op.f(CK_PLACEMENT), OLD_PLACEMENT)
        b.drop_column("diagnostic_form")
        b.drop_column("diagnostic_part")
    op.drop_index("ix_module_item_topics_topic_id", table_name="module_item_topics")
    op.drop_table("module_item_topics")
    with op.batch_alter_table("module_topics") as b:
        b.drop_constraint(op.f("ck_module_topics_role_valid"), type_="check")
        b.drop_column("role")
    with op.batch_alter_table("taxonomy_topics") as b:
        b.drop_constraint(op.f("ck_taxonomy_topics_diag_items_valid"), type_="check")
        b.drop_column("diag_items")
        b.drop_column("weight")
