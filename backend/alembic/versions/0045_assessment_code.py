"""Internal test code: `assessments.code` (owner 2026-12-08, consistency audit §5; session A4)

Revision ID: 0045_assessment_code
Revises: 0044_email_canonical
Create Date: 2026-12-08

1. `assessments.code` VARCHAR(120) NULL; Postgres CHECK `code ~ '^[a-z0-9][a-z0-9_.-]*$'` (`ck_assessments_code_format`).
2. Backfill (Python over two small reads, one UPDATE per filled row):
   a. `code` = the `source_id` of the single sourced question bank the test draws from (question items' banks plus
      pick banks; exactly one distinct `source_id`), when it fits the format; a code goes to one row only (live rows
      first, then the oldest), so the backfill never collides, also not with a soft-deleted row restored later;
   b. then a title of the form «ОРТ: <code>» (any language) gives its code, under the same rules.
3. Partial unique index `uq_assessments_code_live` (code) WHERE deleted_at IS NULL, and `ix_assessments_code_lower`
   on lower(code) for staff search.

Additive and short: the old instance keeps serving (it never reads the column). Downgrade drops the indexes, the
constraint and the column.
"""
import json
import re
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0045_assessment_code"
down_revision: Union[str, None] = "0044_email_canonical"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_CODE = re.compile(r"^[a-z0-9][a-z0-9_.-]*$")
_ORT_PREFIX = "ОРТ: "

_SOURCES = sa.text(
    "SELECT s.assessment_id, min(s.source_id) AS code FROM ("
    " SELECT ai.assessment_id AS assessment_id, qb.source_id AS source_id FROM assessment_items ai"
    "  JOIN bank_questions bq ON bq.id = ai.question_id JOIN question_banks qb ON qb.id = bq.bank_id"
    "  WHERE qb.source_id IS NOT NULL"
    " UNION"
    " SELECT ai.assessment_id, qb.source_id FROM assessment_items ai"
    "  JOIN question_banks qb ON qb.id = ai.pick_bank_id WHERE qb.source_id IS NOT NULL"
    ") s GROUP BY s.assessment_id HAVING count(DISTINCT s.source_id) = 1"
)


def _ok(code) -> bool:
    return isinstance(code, str) and len(code) <= 120 and bool(_CODE.match(code))


def upgrade() -> None:
    bind = op.get_bind()
    op.add_column("assessments", sa.Column("code", sa.String(length=120), nullable=True))
    if bind.dialect.name == "postgresql":
        op.create_check_constraint("ck_assessments_code_format", "assessments",
                                   "code ~ '^[a-z0-9][a-z0-9_.-]*$'")

    rows = bind.execute(sa.text(
        "SELECT id, title, deleted_at, created_at FROM assessments ORDER BY (deleted_at IS NULL) DESC, created_at, id"
    )).all()
    sourced = {str(r.assessment_id): r.code for r in bind.execute(_SOURCES)}
    taken: set = set()
    fill: dict = {}
    for r in rows:  # a. the single sourced bank
        code = sourced.get(str(r.id))
        if _ok(code) and code not in taken:
            taken.add(code)
            fill[r.id] = code
    for r in rows:  # b. «ОРТ: <code>» titles
        if r.id in fill:
            continue
        title = r.title
        if isinstance(title, str):
            title = json.loads(title)
        for v in (title or {}).values():
            code = v.strip()[len(_ORT_PREFIX):].strip() if isinstance(v, str) and v.strip().startswith(_ORT_PREFIX) \
                else None
            if _ok(code) and code not in taken:
                taken.add(code)
                fill[r.id] = code
                break
    if fill:
        assessments = sa.table("assessments", sa.column("id"), sa.column("code", sa.String()))
        bind.execute(sa.update(assessments).where(assessments.c.id == sa.bindparam("aid"))
                     .values(code=sa.bindparam("c")), [{"aid": k, "c": v} for k, v in fill.items()])

    op.create_index("uq_assessments_code_live", "assessments", ["code"], unique=True,
                    postgresql_where=sa.text("deleted_at IS NULL"), sqlite_where=sa.text("deleted_at IS NULL"))
    op.create_index("ix_assessments_code_lower", "assessments", [sa.text("lower(code)")], unique=False)


def downgrade() -> None:
    op.drop_index("ix_assessments_code_lower", table_name="assessments")
    op.drop_index("uq_assessments_code_live", table_name="assessments")
    if op.get_bind().dialect.name == "postgresql":
        op.drop_constraint("ck_assessments_code_format", "assessments", type_="check")
    op.drop_column("assessments", "code")
