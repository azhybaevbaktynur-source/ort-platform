"""Migration 0037 (usage alerts, USAGE_MONITORING_DESIGN 5) on the production-like fixture DB of 0013/0014, migrated
through 0036.

After 0037: `infra_alerts` exists and is empty, the primary key is `(metric_key, level, sent_on)` (a second row for the
same metric, level and day is refused; another level or another day is accepted), the other tables are untouched.
Down: the table is gone; up again: the same.

SQLite: always (throwaway files). PostgreSQL: with ALEMBIC_TEST_DATABASE_URL (an empty database that is wiped)."""
import os
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app.db.migrate import _config
from tests.test_migration_0014 import _migrate
from tests.test_migration_0015 import _upgrade

REV = "0037_infra_alerts"
PREV = "0036_course_videos"
T0 = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
D0 = date(2026, 12, 5)
INSERT = text("INSERT INTO infra_alerts (metric_key, level, sent_on, sent_at, percent, value, recipients) "
              "VALUES (:k, :l, :d, :t, 72.5, 7.25, 1)")


def _tables(conn) -> set[str]:
    return set(inspect(conn).get_table_names())


def _check(conn) -> None:
    insp = inspect(conn)
    assert "infra_alerts" in insp.get_table_names()
    assert conn.execute(text("SELECT count(*) FROM infra_alerts")).scalar() == 0
    assert insp.get_pk_constraint("infra_alerts")["constrained_columns"] == ["metric_key", "level", "sent_on"]
    cols = {c["name"]: c for c in insp.get_columns("infra_alerts")}
    assert set(cols) == {"metric_key", "level", "sent_on", "sent_at", "percent", "value", "recipients"}
    assert sorted(n for n, c in cols.items() if not c["nullable"]) == sorted(
        ["metric_key", "level", "sent_on", "sent_at", "recipients"])
    conn.execute(INSERT, {"k": "r2.storage.cloudflare", "l": "warning", "d": D0, "t": T0})
    conn.execute(INSERT, {"k": "r2.storage.cloudflare", "l": "critical", "d": D0, "t": T0})  # another level
    conn.execute(INSERT, {"k": "r2.storage.cloudflare", "l": "warning", "d": date(2026, 12, 6), "t": T0})  # next day
    assert conn.execute(text("SELECT count(*) FROM infra_alerts")).scalar() == 3
    with pytest.raises(IntegrityError):
        conn.execute(INSERT, {"k": "r2.storage.cloudflare", "l": "warning", "d": D0, "t": T0})
    conn.rollback()
    assert conn.execute(text("SELECT count(*) FROM infra_alerts")).scalar() == 0


def _run(url) -> None:
    from alembic import command

    engine = _migrate(url)[0]
    cfg = _config(url)
    with engine.connect() as conn:
        cfg.attributes["connection"] = conn
        _upgrade(cfg, conn, PREV)
        before = _tables(conn)
        users = conn.execute(text("SELECT count(*) FROM users")).scalar()
        assert "infra_alerts" not in before
        _upgrade(cfg, conn, REV)
        assert _tables(conn) == before | {"infra_alerts"}
        _check(conn)
        command.downgrade(cfg, PREV)
        conn.commit()
        assert _tables(conn) == before
        assert conn.execute(text("SELECT count(*) FROM users")).scalar() == users
        _upgrade(cfg, conn, REV)
        _check(conn)
    engine.dispose()


def test_0037_up_down_up_sqlite(tmp_path):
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


def test_0037_up_down_up_on_pg(pg_engine):
    _run(PG_URL)
