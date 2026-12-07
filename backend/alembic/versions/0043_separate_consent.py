"""Separate consent and its withdrawal (docs/legal/REVIEW_2026-12.md, slice legal-l1)

Revision ID: 0043_separate_consent
Revises: 0042_diagnostic_plan
Create Date: 2026-12-08

Short DDL, no data change:
1. `policy_versions.kind` CHECK gains 'consent' (the separate consent to processing and storage abroad).
2. `users.consent_state` CHECK gains 'withdrawn' (a person of 14 or more withdrew that consent: the account is
   restricted to the privacy screens until they give it again or the deletion it opened is carried out).

Downgrade restores both CHECKs; it fails while a 'consent' policy row or a 'withdrawn' user exists (policy rows are
immutable, so a downgrade after the first start on this revision is not expected).
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0043_separate_consent"
down_revision: Union[str, None] = "0042_diagnostic_plan"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# 0017 created both CHECKs through the metadata naming convention, so PostgreSQL holds them with the prefix twice
# (`ck_users_ck_users_consent_state_valid`); the plain name is dropped too in case a database differs.
CK_KIND = "ck_policy_versions_ck_policy_versions_kind_valid"
OLD_KIND = "kind IN ('privacy','terms','guardian_consent')"
NEW_KIND = "kind IN ('privacy','terms','guardian_consent','consent')"
CK_STATE = "ck_users_ck_users_consent_state_valid"
OLD_STATE = "consent_state IN ('legacy','ok','pending_guardian','exempt')"
NEW_STATE = "consent_state IN ('legacy','ok','pending_guardian','exempt','withdrawn')"
PLAIN = {CK_KIND: "ck_policy_versions_kind_valid", CK_STATE: "ck_users_consent_state_valid"}


def _swap(table: str, name: str, sql: str) -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {name}")
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {PLAIN[name]}")
        op.execute(f"ALTER TABLE {table} ADD CONSTRAINT {name} CHECK ({sql})")
        return
    with op.batch_alter_table(table) as b:
        b.drop_constraint(op.f(name), type_="check")
        b.create_check_constraint(op.f(name), sql)


def upgrade() -> None:
    _swap("policy_versions", CK_KIND, NEW_KIND)
    _swap("users", CK_STATE, NEW_STATE)


def downgrade() -> None:
    _swap("users", CK_STATE, OLD_STATE)
    _swap("policy_versions", CK_KIND, OLD_KIND)
