"""Migration 0042 (DIAGNOSTIC_ONBOARDING_DESIGN C.2, slice D1). Needs a throwaway Postgres: ALEMBIC_TEST_DATABASE_URL."""
import os

import pytest
from sqlalchemy import inspect, text

TEST_URL = os.getenv("ALEMBIC_TEST_DATABASE_URL")
if not TEST_URL:
    pytest.skip("ALEMBIC_TEST_DATABASE_URL not set", allow_module_level=True)

from tests.test_migrations import alembic_engine  # noqa: E402,F401

TABLES = {"module_item_topics", "topic_estimates", "study_plans", "study_plan_modules"}


def test_0042_diagnostic_plan_on_pg(alembic_engine):  # noqa: F811
    """Additive: topic weight / diag_items with defaults on existing rows, existing module links become primary, the
    item links and the three plan tables appear, `placement` knows 'diagnostic' with its fields (both or neither) and
    one live block per (course, form, part); down drops everything, up again restores it."""
    from alembic import command

    from app.db.migrate import _config
    from tests.test_migration_0014 import _migrate
    from tests.test_migration_0015 import _upgrade

    engine = _migrate(TEST_URL)[0]
    cfg = _config(TEST_URL)
    with engine.connect() as conn:
        cfg.attributes["connection"] = conn
        _upgrade(cfg, conn, "0041_taxonomy_topics")
        tid = conn.execute(text(
            "INSERT INTO taxonomy_topics (id, created_at, updated_at, profile_key, part_key, key, title, position) "
            "VALUES (gen_random_uuid(), now(), now(), 'ort', 'reading', 'reading.facts', '{\"ru\": \"F\"}', 1) "
            "RETURNING id")).scalar()
        conn.commit()
        _upgrade(cfg, conn, "0042_diagnostic_plan")
        assert TABLES <= set(inspect(conn).get_table_names())
        assert conn.execute(text("SELECT weight, diag_items FROM taxonomy_topics WHERE id = :i"),
                            {"i": tid}).one() == ({}, 2)
        cols = {c["name"]: c for c in inspect(conn).get_columns("assessments")}
        assert cols["diagnostic_part"]["nullable"] and cols["diagnostic_form"]["nullable"]
        assert "median_seconds" in {c["name"] for c in inspect(conn).get_columns("assessment_version_stats")}
        assert "role" in {c["name"] for c in inspect(conn).get_columns("module_topics")}
        defs = dict(conn.execute(text(
            "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE conrelid = 'assessments'::regclass AND contype = 'c'")).all())
        assert "'diagnostic'" in defs["ck_assessments_placement_valid"]
        assert "ck_assessments_diagnostic_fields" in defs
        idx = {i["name"]: i for i in inspect(conn).get_indexes("assessments")}
        assert idx["uq_assessments_diagnostic_block"]["unique"]
        fks = {f["name"]: f for f in inspect(conn).get_foreign_keys("module_item_topics")}
        assert fks["fk_module_item_topics_item_id_module_items"]["options"].get("ondelete") == "CASCADE"
        assert fks["fk_module_item_topics_topic_id_taxonomy_topics"]["options"].get("ondelete") == "RESTRICT"
        with pytest.raises(Exception):
            conn.execute(text("UPDATE taxonomy_topics SET diag_items = 5"))
        conn.rollback()
        command.downgrade(cfg, "0041_taxonomy_topics")
        conn.commit()
        assert not (TABLES & set(inspect(conn).get_table_names()))
        assert "diagnostic_part" not in {c["name"] for c in inspect(conn).get_columns("assessments")}
        assert "weight" not in {c["name"] for c in inspect(conn).get_columns("taxonomy_topics")}
        _upgrade(cfg, conn, "0042_diagnostic_plan")
        assert "study_plans" in inspect(conn).get_table_names()
    engine.dispose()
