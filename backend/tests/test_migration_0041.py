"""Migration 0041 (G2 topics, COURSE_GENERALITY_AUDIT 4.3). Needs a throwaway Postgres: ALEMBIC_TEST_DATABASE_URL."""
import os

import pytest
from sqlalchemy import inspect, text

TEST_URL = os.getenv("ALEMBIC_TEST_DATABASE_URL")
if not TEST_URL:
    pytest.skip("ALEMBIC_TEST_DATABASE_URL not set", allow_module_level=True)

from tests.test_migrations import alembic_engine  # noqa: E402,F401


def test_0041_taxonomy_topics_on_pg(alembic_engine):  # noqa: F811
    """`taxonomy_topics`, `module_topics` and `bank_questions.topic_id` are added (existing questions keep NULL: no data
    change); a question's topic is RESTRICT (archive, never delete), the key is unique per profile and the audit CHECK
    knows `taxonomy_topic`; down drops all three, up again restores them."""
    from alembic import command

    from app.db.migrate import _config
    from tests.test_migration_0014 import _migrate
    from tests.test_migration_0015 import _upgrade

    engine = _migrate(TEST_URL)[0]
    cfg = _config(TEST_URL)
    with engine.connect() as conn:
        cfg.attributes["connection"] = conn
        _upgrade(cfg, conn, "0040_exam_space")
        n = conn.execute(text("SELECT count(*) FROM bank_questions")).scalar()
        _upgrade(cfg, conn, "0041_taxonomy_topics")
        assert {"taxonomy_topics", "module_topics"} <= set(inspect(conn).get_table_names())
        col = {c["name"]: c for c in inspect(conn).get_columns("bank_questions")}["topic_id"]
        assert col["nullable"]
        assert conn.execute(text("SELECT count(*) FROM bank_questions WHERE topic_id IS NULL")).scalar() == n
        fks = {f["name"]: f for f in inspect(conn).get_foreign_keys("bank_questions")}
        assert fks["fk_bank_questions_topic_id_taxonomy_topics"]["options"].get("ondelete") == "RESTRICT"
        mfks = {f["name"]: f for f in inspect(conn).get_foreign_keys("module_topics")}
        assert mfks["fk_module_topics_module_id_course_modules"]["options"].get("ondelete") == "CASCADE"
        assert mfks["fk_module_topics_topic_id_taxonomy_topics"]["options"].get("ondelete") == "RESTRICT"
        assert "ix_bank_questions_topic_id" in {i["name"] for i in inspect(conn).get_indexes("bank_questions")}
        assert "ix_module_topics_topic_id" in {i["name"] for i in inspect(conn).get_indexes("module_topics")}
        defs = dict(conn.execute(text(
            "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE conrelid = 'admin_audit_log'::regclass AND contype = 'c'")).all())
        assert "'taxonomy_topic'" in defs["ck_admin_audit_log_target_type_valid"]
        insert = ("INSERT INTO taxonomy_topics (id, created_at, updated_at, profile_key, part_key, key, title, position) "
                  "VALUES (gen_random_uuid(), now(), now(), 'ort', 'reading', 'reading.facts', '{\"ru\": \"F\"}', 1) "
                  "RETURNING id")
        tid = conn.execute(text(insert)).scalar()
        assert conn.execute(text("SELECT aliases FROM taxonomy_topics WHERE id = :i"), {"i": tid}).scalar() == []
        conn.commit()
        with pytest.raises(Exception):
            conn.execute(text(insert))  # UNIQUE (profile_key, key)
        conn.rollback()
        command.downgrade(cfg, "0040_exam_space")
        conn.commit()
        assert not ({"taxonomy_topics", "module_topics"} & set(inspect(conn).get_table_names()))
        assert "topic_id" not in {c["name"] for c in inspect(conn).get_columns("bank_questions")}
        _upgrade(cfg, conn, "0041_taxonomy_topics")
        assert "taxonomy_topics" in inspect(conn).get_table_names()
    engine.dispose()
