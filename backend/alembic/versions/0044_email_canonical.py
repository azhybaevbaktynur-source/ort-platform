"""Canonical e-mail for the accounts-per-mailbox cap (docs/designs/content-protection.md H2, slice CP-1)

Revision ID: 0044_email_canonical
Revises: 0043_separate_consent
Create Date: 2026-12-08

1. `users.email_canonical` (nullable VARCHAR) and a NON-unique index `ix_users_email_canonical`.
2. Backfill: every row gets `canonical(email)` (lowercase; `+tag` dropped; Gmail / Googlemail without dots, one
   domain), the same rule as `app.models.user.canonical_email`. Done in Python in batches of 1,000 keyed by id, so the
   rule is the application's and no long statement holds the table.

Existing accounts that already share a canonical address are left as they are (the index is not unique): nothing is
merged or disabled, they keep signing in. A NEW account (registration, social sign-up, verification, email change)
is refused (`email_mailbox_limit`) only once its mailbox already holds MAX_ACCOUNTS_PER_MAILBOX (3) live accounts.
Downgrade drops the index and the column.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0044_email_canonical"
down_revision: Union[str, None] = "0043_separate_consent"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_GMAIL = ("gmail.com", "googlemail.com")
_BATCH = 1000


def _canonical(email):
    """A frozen copy of `app.models.user.canonical_email` (a migration never imports application code)."""
    if email is None:
        return None
    e = email.strip().lower()
    local, sep, domain = e.rpartition("@")
    if not sep or not local:
        return e
    base = local.split("+", 1)[0] or local
    if domain in _GMAIL:
        base = base.replace(".", "") or base
        domain = "gmail.com"
    return f"{base}@{domain}"


def upgrade() -> None:
    op.add_column("users", sa.Column("email_canonical", sa.String(), nullable=True))
    op.create_index("ix_users_email_canonical", "users", ["email_canonical"], unique=False)
    bind = op.get_bind()
    users = sa.table("users", sa.column("id", sa.String()), sa.column("email", sa.String()),
                     sa.column("email_canonical", sa.String()))
    stmt = (sa.update(users).where(users.c.id == sa.bindparam("uid"))
            .values(email_canonical=sa.bindparam("canon")))
    last = ""
    while True:
        rows = bind.execute(sa.select(users.c.id, users.c.email).where(users.c.id > last)
                            .order_by(users.c.id).limit(_BATCH)).all()
        if not rows:
            break
        bind.execute(stmt, [{"uid": r.id, "canon": _canonical(r.email)} for r in rows])
        last = rows[-1].id


def downgrade() -> None:
    op.drop_index("ix_users_email_canonical", table_name="users")
    op.drop_column("users", "email_canonical")
