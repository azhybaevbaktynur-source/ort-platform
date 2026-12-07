"""Landing page counters (step 3c, owner decision D5; docs/phases/LANDING_DESIGN.md §6)

Revision ID: 0045_landing_counts
Revises: 0044_email_canonical
Create Date: 2026-12-08

`landing_counts`: one row per UTC day, kind (`landing_view` from the landing's beacon, `signup` at account creation)
and language, with a count. No personal data: no address, no user id, no cookie. A new table only; nothing backfilled.
Downgrade drops the table.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0045_landing_counts"
down_revision: Union[str, None] = "0044_email_canonical"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "landing_counts",
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("lang", sa.String(length=2), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.CheckConstraint("kind IN ('landing_view','signup')", name=op.f("ck_landing_counts_kind_valid")),
        sa.CheckConstraint("lang IN ('en','ky','ru')", name=op.f("ck_landing_counts_lang_valid")),
        sa.CheckConstraint("count >= 0", name=op.f("ck_landing_counts_count_valid")),
        sa.PrimaryKeyConstraint("day", "kind", "lang", name=op.f("pk_landing_counts")),
    )


def downgrade() -> None:
    op.drop_table("landing_counts")
