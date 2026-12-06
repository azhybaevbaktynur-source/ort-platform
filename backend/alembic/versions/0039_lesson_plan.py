"""Lesson plan: stages, module subjects, lesson units (docs/phases/STUDENT_STEP1_DESIGN.md 2)

Revision ID: 0039_lesson_plan
Revises: 0038_platform_announcements
Create Date: 2026-12-06

Additive, short DDL: the table `course_stages` (trilingual title, dense position per course), `course_modules.subject`
(nullable, checked) and `course_modules.stage_id` (nullable FK, indexed), `module_items.lesson_item_id` (nullable self FK,
indexed: a video or lesson check attached to a page item of the same module). Existing rows keep NULLs: the student read
model computes the subject fallback at read time. Downgrade drops the three columns, their indexes and the table.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0039_lesson_plan"
down_revision: Union[str, None] = "0038_platform_announcements"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UUID = sa.Uuid(as_uuid=True)
JSONType = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
SUBJECTS = ("math", "analogies", "reading", "grammar", "general")
CK_SUBJECT = "ck_course_modules_subject_valid"
FK_STAGE = "fk_course_modules_stage_id_course_stages"
IX_STAGE = "ix_course_modules_stage_id"
FK_LESSON = "fk_module_items_lesson_item_id_module_items"
IX_LESSON = "ix_module_items_lesson_item_id"


def upgrade() -> None:
    op.create_table(
        "course_stages",
        sa.Column("id", UUID, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("course_id", UUID, nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", JSONType, nullable=False),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], name=op.f("fk_course_stages_course_id_courses"),
                                ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_course_stages")),
    )
    op.create_index("ix_course_stages_course_id_position", "course_stages", ["course_id", "position"])

    with op.batch_alter_table("course_modules") as b:
        b.add_column(sa.Column("subject", sa.String(length=16), nullable=True))
        b.add_column(sa.Column("stage_id", UUID, nullable=True))
        b.create_check_constraint(op.f(CK_SUBJECT),
                                  "subject IS NULL OR subject IN (" + ",".join(f"'{s}'" for s in SUBJECTS) + ")")
        b.create_foreign_key(op.f(FK_STAGE), "course_stages", ["stage_id"], ["id"], ondelete="RESTRICT")
    op.create_index(IX_STAGE, "course_modules", ["stage_id"])

    with op.batch_alter_table("module_items") as b:
        b.add_column(sa.Column("lesson_item_id", UUID, nullable=True))
        b.create_foreign_key(op.f(FK_LESSON), "module_items", ["lesson_item_id"], ["id"], ondelete="RESTRICT")
    op.create_index(IX_LESSON, "module_items", ["lesson_item_id"])


def downgrade() -> None:
    op.drop_index(IX_LESSON, table_name="module_items")
    with op.batch_alter_table("module_items") as b:
        b.drop_constraint(op.f(FK_LESSON), type_="foreignkey")
        b.drop_column("lesson_item_id")
    op.drop_index(IX_STAGE, table_name="course_modules")
    with op.batch_alter_table("course_modules") as b:
        b.drop_constraint(op.f(FK_STAGE), type_="foreignkey")
        b.drop_constraint(op.f(CK_SUBJECT), type_="check")
        b.drop_column("stage_id")
        b.drop_column("subject")
    op.drop_index("ix_course_stages_course_id_position", table_name="course_stages")
    op.drop_table("course_stages")
