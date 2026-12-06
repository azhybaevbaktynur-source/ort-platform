"""Exam space: implicit exam membership (docs/phases/EXAM_SPACE_DESIGN.md B.1, C.1; owner answer Q1 of 2026-12-07)

Revision ID: 0040_exam_space
Revises: 0039_lesson_plan
Create Date: 2026-12-07

1. `enrollments.source` CHECK `source_valid` gains `'exam'` (drop and recreate; the model holds the same list).
2. One-time fill (PostgreSQL only; SQLite builds from the models and has no data): every active, non-test student of an
   exam course gets an `enrollments` row (`role = student`, `state = active`, `source = 'exam'`, the exam enrolment's
   `content_language`) in each ELIGIBLE lesson course of that exam. Eligible is a frozen SQL copy of
   `app.lms.courses.lesson_courses.eligible_course_ids` (linked, published, not deleted, open-joinable:
   `app.lms.enrollments.service.open_joinable_sql`, no seat limit): migrations never import application code. A private lesson course
   gets nothing. One INSERT … SELECT … ON CONFLICT DO NOTHING: idempotent (running it again inserts nothing) and
   never touches an existing row (a hand-joined, removed or staff enrolment stays as it is).

Downgrade: the implicit rows keep their history (attempts reference enrollments), so they become `source = 'open'`
and the CHECK loses `'exam'`. This is permanent: upgrading again does not turn them back into `'exam'` rows (they then
count as hand-joined: always visible, and leaving the exam no longer removes them).
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0040_exam_space"
down_revision: Union[str, None] = "0039_lesson_plan"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CK = "ck_enrollments_source_valid"
OLD_SOURCES = "source IN ('owner','join_code','staff_add','admin','invite','form','open','org_admin_self')"
NEW_SOURCES = "source IN ('owner','join_code','staff_add','admin','invite','form','open','org_admin_self','exam')"

FILL_SQL = """
INSERT INTO enrollments (id, created_at, updated_at, course_id, user_id, role, state, source, content_language,
                         activated_at, is_test_student)
SELECT gen_random_uuid(), now(), now(), lc.id, e.user_id, 'student', 'active', 'exam', e.content_language, now(), false
FROM enrollments e
JOIN courses exam ON exam.id = e.course_id AND exam.deleted_at IS NULL
JOIN users u ON u.id = e.user_id AND NOT u.is_test_student
JOIN courses lc ON lc.exam_course_id = exam.id
JOIN organizations o ON o.id = lc.organization_id
WHERE e.role = 'student' AND e.state = 'active' AND NOT e.is_test_student
  AND lc.status = 'published' AND lc.deleted_at IS NULL
  AND o.status = 'active' AND lc.sandbox_for_template_id IS NULL AND lc.enrollment_mode = 'open'
  AND lc.visibility = 'catalog' AND lc.listing <> 'blocked' AND lc.enrollment_limit IS NULL
ON CONFLICT DO NOTHING
"""


def upgrade() -> None:
    with op.batch_alter_table("enrollments") as b:
        b.drop_constraint(op.f(CK), type_="check")
        b.create_check_constraint(op.f(CK), NEW_SOURCES)
    if op.get_bind().dialect.name == "postgresql":
        op.execute(FILL_SQL)


def downgrade() -> None:
    op.execute("UPDATE enrollments SET source = 'open' WHERE source = 'exam'")
    with op.batch_alter_table("enrollments") as b:
        b.drop_constraint(op.f(CK), type_="check")
        b.create_check_constraint(op.f(CK), OLD_SOURCES)
