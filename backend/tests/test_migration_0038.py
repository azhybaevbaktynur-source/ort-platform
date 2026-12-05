"""Migration 0038 (platform announcements, admin review 2026-12 #14) on the production-like fixture DB of 0013/0014,
migrated through 0037.

After 0038: `platform_announcements` exists and is empty with its checks (level, email state, the window), and the audit
log accepts the target type `platform_announcement`. Down: the table and that target type are gone; up again: the same.

SQLite: always (throwaway files). PostgreSQL: with ALEMBIC_TEST_DATABASE_URL (an empty database that is wiped)."""
import os
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app.db.migrate import _config
from tests.test_migration_0014 import _migrate
from tests.test_migration_0015 import _upgrade

REV = "0038_platform_announcements"
PREV = "0037_infra_alerts"
T0 = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
T1 = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
INSERT = text("INSERT INTO platform_announcements (id, text_ru, level, starts_at, ends_at, created_at, updated_at, "
              "email_state) VALUES (:id, 'Текст', :level, :s, :e, :s, :s, :state)")
AUDIT = text("INSERT INTO admin_audit_log (id, actor_id, action, target_type, target_id, created_at) "
             "VALUES (:id, :actor, 'platform_announcement.create', 'platform_announcement', 'x', :t)")


def _tables(conn) -> set[str]:
    return set(inspect(conn).get_table_names())


def _id(conn) -> str:
    return uuid.uuid4().hex if conn.dialect.name == "sqlite" else str(uuid.uuid4())


def _bad(conn, stmt, params) -> None:
    with pytest.raises(IntegrityError):
        with conn.begin_nested():
            conn.execute(stmt, params)


def _check(conn) -> None:
    insp = inspect(conn)
    assert conn.execute(text("SELECT count(*) FROM platform_announcements")).scalar() == 0
    cols = {c["name"]: c for c in insp.get_columns("platform_announcements")}
    assert {"text_ru", "text_ky", "text_en", "level", "starts_at", "ends_at", "created_by_id", "archived_at", "send_email",
            "email_state", "email_total", "email_sent", "email_failed", "email_cursor", "email_day",
            "email_day_sent"} <= set(cols)
    assert not cols["text_ru"]["nullable"] and cols["text_ky"]["nullable"] and cols["ends_at"]["nullable"]
    ok = {"id": _id(conn), "level": "warning", "s": T0, "e": T1, "state": "queued"}
    conn.execute(INSERT, ok)
    _bad(conn, INSERT, {**ok, "id": _id(conn), "level": "critical"})
    _bad(conn, INSERT, {**ok, "id": _id(conn), "state": "paused"})
    _bad(conn, INSERT, {**ok, "id": _id(conn), "e": T0})  # the end must be after the start
    actor = conn.execute(text("SELECT id FROM users LIMIT 1")).scalar()
    if actor is not None:
        conn.execute(AUDIT, {"id": _id(conn), "actor": actor, "t": T0})
    conn.rollback()


def _run(url) -> None:
    from alembic import command

    engine = _migrate(url)[0]
    cfg = _config(url)
    with engine.connect() as conn:
        cfg.attributes["connection"] = conn
        _upgrade(cfg, conn, PREV)
        before = _tables(conn)
        users = conn.execute(text("SELECT count(*) FROM users")).scalar()
        assert "platform_announcements" not in before
        _upgrade(cfg, conn, REV)
        assert _tables(conn) == before | {"platform_announcements"}
        _check(conn)
        command.downgrade(cfg, PREV)
        conn.commit()
        assert _tables(conn) == before
        assert conn.execute(text("SELECT count(*) FROM users")).scalar() == users
        _upgrade(cfg, conn, REV)
        _check(conn)
    engine.dispose()


def test_0038_up_down_up_sqlite(tmp_path):
    _run(f"sqlite:///{tmp_path}/m.db")


PG_URL = os.getenv("ALEMBIC_TEST_DATABASE_URL")


@pytest.fixture
def pg_engine():
    if not PG_URL:
        pytest.skip("ALEMBIC_TEST_DATABASE_URL not set")
    engine = create_engine(PG_URL)
    _wipe(engine)
    yield engine
    _wipe(engine)
    engine.dispose()


def _wipe(engine):
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))


def test_0038_up_down_up_on_pg(pg_engine):
    _run(PG_URL)
