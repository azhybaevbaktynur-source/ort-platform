"""Usage alerts dedup table (docs/archive/2026-12-05_USAGE_MONITORING_DESIGN.md 5, slice S1)

Revision ID: 0037_infra_alerts
Revises: 0036_course_videos
Create Date: 2026-12-05

Additive, no data step: `infra_alerts`, one row per (metric_key, level, UTC day) for which an alert email was decided.
The primary key is the lock (`INSERT ... ON CONFLICT DO NOTHING`): at most one email per metric and level per day. Keys
and numbers only, no personal data. Downgrade drops the table; the only loss is the dedup history (at worst one
repeated alert email that day).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0037_infra_alerts"
down_revision: Union[str, None] = "0036_course_videos"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "infra_alerts",
        sa.Column("metric_key", sa.String(64), nullable=False),
        sa.Column("level", sa.String(16), nullable=False),
        sa.Column("sent_on", sa.Date(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("percent", sa.Float(), nullable=True),
        sa.Column("value", sa.Float(), nullable=True),
        sa.Column("recipients", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("metric_key", "level", "sent_on", name=op.f("pk_infra_alerts")),
    )


def downgrade() -> None:
    op.drop_table("infra_alerts")
