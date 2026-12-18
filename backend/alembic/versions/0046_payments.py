"""Finik QR payments: the `payments` table (docs/designs/finik-payments.md)

Revision ID: 0046_payments
Revises: 0045_assessment_code
Create Date: 2026-12-18

Additive: one new table, no change to an existing one (Pro stays an `access_passes` chain; a paid payment links the
pass it granted). Downgrade drops the table.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0046_payments"
down_revision: Union[str, None] = "0045_assessment_code"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "payments",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("provider", sa.String(length=16), server_default="finik", nullable=False),
        sa.Column("plan", sa.String(length=16), nullable=False),
        sa.Column("amount_kgs", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=12), server_default="created", nullable=False),
        sa.Column("provider_tx_id", sa.String(length=128), nullable=True),
        sa.Column("provider_op_id", sa.String(length=160), nullable=True),
        sa.Column("pass_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("review_reason", sa.String(length=32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('created','pending','paid','failed','review')",
                           name=op.f("ck_payments_status_valid")),
        sa.CheckConstraint("provider IN ('finik')", name=op.f("ck_payments_provider_valid")),
        sa.CheckConstraint("plan IN ('month_1','month_3','season')", name=op.f("ck_payments_plan_valid")),
        sa.CheckConstraint("amount_kgs > 0", name=op.f("ck_payments_amount_positive")),
        sa.CheckConstraint("status <> 'paid' OR (pass_id IS NOT NULL AND paid_at IS NOT NULL)",
                           name=op.f("ck_payments_paid_has_pass")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_payments_user_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["pass_id"], ["access_passes.id"], name=op.f("fk_payments_pass_id_access_passes"),
                                ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payments")),
        sa.UniqueConstraint("provider", "provider_tx_id", name=op.f("uq_payments_provider")),
        sa.UniqueConstraint("pass_id", name=op.f("uq_payments_pass_id")),
    )
    op.create_index("ix_payments_user_id_created_at", "payments", ["user_id", "created_at"])
    op.create_index("ix_payments_status_created_at", "payments", ["status", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_payments_status_created_at", table_name="payments")
    op.drop_index("ix_payments_user_id_created_at", table_name="payments")
    op.drop_table("payments")
