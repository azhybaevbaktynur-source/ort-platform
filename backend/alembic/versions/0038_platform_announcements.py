"""Platform announcements (admin review 2026-12 #14)

Revision ID: 0038_platform_announcements
Revises: 0037_infra_alerts
Create Date: 2026-12-06

Additive: the table `platform_announcements` (banner on the student home, optional email in daily-budgeted batches) and
the audit target type `platform_announcement`. Downgrade drops the table and the audit rows of that target type.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0038_platform_announcements"
down_revision: Union[str, None] = "0037_infra_alerts"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

T = "platform_announcements"
CK_TARGET = "ck_admin_audit_log_target_type_valid"
OLD_TARGETS = ("target_type IN ('user','course','teacher_request','enrollment','organization','invitation',"
               "'exam_template','assessment','access_batch','access_code','access_pass','platform_setting')")
NEW_TARGETS = ("target_type IN ('user','course','teacher_request','enrollment','organization','invitation',"
               "'exam_template','assessment','access_batch','access_code','access_pass','platform_setting',"
               "'platform_announcement')")


def upgrade() -> None:
    op.create_table(
        T,
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("text_ru", sa.String(length=1000), nullable=False),
        sa.Column("text_ky", sa.String(length=1000), nullable=True),
        sa.Column("text_en", sa.String(length=1000), nullable=True),
        sa.Column("level", sa.String(length=16), server_default="info", nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_id", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("send_email", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("email_state", sa.String(length=16), server_default="none", nullable=False),
        sa.Column("email_total", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("email_sent", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("email_failed", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("email_cursor", sa.String(length=64), nullable=True),
        sa.Column("email_day", sa.Date(), nullable=True),
        sa.Column("email_day_sent", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], name=op.f(f"fk_{T}_created_by_id_users"),
                                ondelete="SET NULL"),
        sa.CheckConstraint("level IN ('info','warning')", name=op.f(f"ck_{T}_level_valid")),
        sa.CheckConstraint("email_state IN ('none','queued','sending','done','cancelled')",
                           name=op.f(f"ck_{T}_email_state_valid")),
        sa.CheckConstraint("ends_at IS NULL OR ends_at > starts_at", name=op.f(f"ck_{T}_window_valid")),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{T}")),
    )
    op.create_index("ix_platform_announcements_active", T, ["archived_at", "starts_at"])
    op.create_index("ix_platform_announcements_created_at_id", T, ["created_at", "id"])
    op.create_index("ix_platform_announcements_email_state", T, ["email_state"])

    with op.batch_alter_table("admin_audit_log") as b:
        b.drop_constraint(op.f(CK_TARGET), type_="check")
        b.create_check_constraint(op.f(CK_TARGET), NEW_TARGETS)


def downgrade() -> None:
    op.execute("DELETE FROM admin_audit_log WHERE target_type = 'platform_announcement'")
    with op.batch_alter_table("admin_audit_log") as b:
        b.drop_constraint(op.f(CK_TARGET), type_="check")
        b.create_check_constraint(op.f(CK_TARGET), OLD_TARGETS)
    op.drop_index("ix_platform_announcements_email_state", table_name=T)
    op.drop_index("ix_platform_announcements_created_at_id", table_name=T)
    op.drop_index("ix_platform_announcements_active", table_name=T)
    op.drop_table(T)
