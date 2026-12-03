"""Pooler safety on real Postgres (PLATFORM_STRATEGY 5.3 items 1 and 7). Set LMS_PG_TEST_DATABASE_URL (an empty DB).

- The attempt sweep holds a transaction-level advisory lock for the whole sweep: one sweeper at a time, and nothing is
  left behind on any backend when it ends (a session-level lock leaked behind a transaction-mode pooler).
- The statement timeout is `SET LOCAL` per transaction: it cuts a long statement and never stays on the connection.
The `pgbouncer` tests run the same checks through a local PgBouncer in transaction mode (like Neon's -pooler host);
they are skipped when the `pgbouncer` binary is not installed."""
import os
import shutil
import signal
import socket
import subprocess
import tempfile
import threading
import time

import pytest

PG_URL = os.getenv("LMS_PG_TEST_DATABASE_URL")
if not PG_URL:
    pytest.skip("LMS_PG_TEST_DATABASE_URL not set", allow_module_level=True)

from sqlalchemy import create_engine, make_url, select, text  # noqa: E402
from sqlalchemy.exc import OperationalError  # noqa: E402
from sqlalchemy.orm import Session as OrmSession, sessionmaker  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.db import session as db_session  # noqa: E402
from app.db.session import NO_STATEMENT_TIMEOUT, Base, install_statement_timeout, no_statement_timeout  # noqa: E402
import app.models  # noqa: E402,F401
from app.lms.attempts import autosave, engine as attempt_engine, sweep  # noqa: E402
from app.lms.attempts.models import Attempt  # noqa: E402
from app.lms.core import clock  # noqa: E402
from app.lms.courses.models import Course  # noqa: E402
from app.models.user import User  # noqa: E402
from app.core.authz import AuthzContext, enrollment_role_resolver  # noqa: E402
from app.lms.attempts.schemas import StartIn  # noqa: E402
from tests.lms.attempt_support import attempt_stubs, frozen_clock, make_quiz  # noqa: E402,F401
from tests.lms.factories import enroll, make_user  # noqa: E402

LOCK_SQL = text("SELECT pid, granted FROM pg_locks WHERE locktype = 'advisory' AND classid = 0 AND objid = :k "
                "AND objsubid = 1")


@pytest.fixture(scope="module")
def pg_engine():
    e = create_engine(PG_URL, pool_size=30, max_overflow=0)
    Base.metadata.drop_all(bind=e)
    Base.metadata.create_all(bind=e)
    yield e
    Base.metadata.drop_all(bind=e)
    e.dispose()


@pytest.fixture
def pg(pg_engine, monkeypatch):
    monkeypatch.setattr(db_session, "engine", pg_engine)
    monkeypatch.setattr(settings, "ATTEMPT_SWEEP_INTERVAL_S", 10**9)
    autosave.reset_autosave_bucket()
    sweep.reset_sweep_state()
    return pg_engine


@pytest.fixture
def setup_db(pg):
    s = sessionmaker(bind=pg, autoflush=False)()
    yield s
    s.close()


def _expired_attempts(db, Session, frozen_clock, n):
    q = make_quiz(db, sections=[("a", 2, None)], time_limit_s=600, student=False)
    for _ in range(n):
        u = make_user(db)
        enroll(db, q.course, u)
        with Session() as s:
            user, course = s.get(User, u.id), s.get(Course, q.course.id)
            ctx = AuthzContext(user, s, enrollment_role_resolver(s, user.id))
            attempt_engine.start_attempt(s, ctx, course, q.assessment.id, StartIn(), now=clock.now())
    frozen_clock.advance(2000)


def _lock_rows(direct):
    with direct.connect() as c:
        return c.execute(LOCK_SQL, {"k": sweep.SWEEP_LOCK_KEY}).all()


def _overlapping_sweeps(monkeypatch, direct):
    """Sweep A pauses inside its work; sweep B runs meanwhile. Returns (A's count, B's count, locks seen mid-sweep)."""
    entered, release = threading.Event(), threading.Event()
    real = sweep._sweep
    calls = []

    def paused(eng, now, limit):
        calls.append(1)
        entered.set()
        assert release.wait(30)
        return real(eng, now, limit)

    monkeypatch.setattr(sweep, "_sweep", paused)
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("a", sweep.run_sweep()))
    t.start()
    try:
        assert entered.wait(30)
        mid_locks = _lock_rows(direct)
        with direct.connect() as c:
            states = [c.execute(text("SELECT state FROM pg_stat_activity WHERE pid = :p"), {"p": r.pid}).scalar()
                      for r in mid_locks]
        out["b"] = sweep.run_sweep()       # the lock is held by A's open transaction: B skips at once
    finally:
        release.set()
        t.join(30)
        monkeypatch.setattr(sweep, "_sweep", real)
    assert len(calls) == 1                 # only A did any work
    assert states == ["idle in transaction"] * len(mid_locks)   # the lock lives in A's open transaction
    return out["a"], out["b"], mid_locks


# ----------------------------------------------------------------------------------------------------- sweep lock


def test_overlapping_sweeps_one_works_the_other_skips(setup_db, pg, frozen_clock, monkeypatch):
    Session = sessionmaker(bind=pg, autoflush=False)
    _expired_attempts(setup_db, Session, frozen_clock, 4)
    a, b, mid_locks = _overlapping_sweeps(monkeypatch, pg)
    assert (a, b) == (4, 0)
    assert len(mid_locks) == 1 and mid_locks[0].granted      # one backend held it while sweeping
    assert _lock_rows(pg) == []                                # released when the sweep ended


def test_sweep_leaves_no_lock_behind_and_the_next_sweep_works(setup_db, pg, frozen_clock):
    Session = sessionmaker(bind=pg, autoflush=False)
    _expired_attempts(setup_db, Session, frozen_clock, 2)
    assert sweep.run_sweep() == 2
    assert _lock_rows(pg) == []                                # no backend keeps the key (the pooler leak)
    assert sweep.run_sweep() == 0                              # nothing left, but the lock was acquired
    _expired_attempts(setup_db, Session, frozen_clock, 3)
    assert sweep.run_sweep() == 3
    assert _lock_rows(pg) == []
    setup_db.expire_all()
    assert {r.submit_reason for r in setup_db.scalars(select(Attempt))} == {"sweep"}


def test_sweep_releases_the_lock_when_the_work_fails(setup_db, pg, frozen_clock, monkeypatch):
    def boom(eng, now, limit):
        raise RuntimeError("work failed")

    monkeypatch.setattr(sweep, "_sweep", boom)
    with pytest.raises(RuntimeError):
        sweep.run_sweep()
    assert _lock_rows(pg) == []


# ------------------------------------------------------------------------------------------------ statement timeout


@pytest.fixture
def short_timeout_engine(pg_engine):
    e = install_statement_timeout(create_engine(PG_URL, pool_size=1, max_overflow=0), 200)
    yield e
    e.dispose()


def _session_default(eng) -> str:
    """statement_timeout of the pooled server connection outside any SQLAlchemy transaction (no begin event)."""
    raw = eng.raw_connection()
    try:
        cur = raw.cursor()
        cur.execute("SHOW statement_timeout")
        value = cur.fetchone()[0]
        raw.rollback()
        return value
    finally:
        raw.close()


def _check_timeout(eng):
    with eng.connect() as c:
        with pytest.raises(OperationalError) as e:
            c.execute(text("SELECT pg_sleep(1)"))
        assert getattr(e.value.orig, "pgcode", None) == "57014"   # query_canceled
        c.rollback()
        assert c.execute(text("SHOW statement_timeout")).scalar() == "200ms"   # every new transaction gets it
        c.commit()
    assert _session_default(eng) == "0"                          # SET LOCAL never stays on the connection


def test_statement_timeout_cuts_a_long_query_and_does_not_leak(short_timeout_engine):
    _check_timeout(short_timeout_engine)


def test_long_jobs_opt_out_per_connection_and_per_session(short_timeout_engine):
    eng = short_timeout_engine
    with eng.connect() as c:                                     # migrations
        c.execution_options(**NO_STATEMENT_TIMEOUT)
        c.execute(text("SELECT pg_sleep(0.4)"))
        assert c.execute(text("SHOW statement_timeout")).scalar() == "0"
        c.commit()
    s = no_statement_timeout(OrmSession(bind=eng))               # seeds and maintenance
    try:
        s.execute(text("SELECT pg_sleep(0.4)"))
        s.commit()
        assert s.execute(text("SHOW statement_timeout")).scalar() == "0"   # every transaction of the session
        s.commit()
    finally:
        s.close()
    with OrmSession(bind=eng) as s:                              # the same server connection, a normal session
        assert s.execute(text("SHOW statement_timeout")).scalar() == "200ms"
    assert _session_default(eng) == "0"


def test_a_later_set_local_in_the_transaction_wins(short_timeout_engine):
    with short_timeout_engine.connect() as c:                   # e.g. quiz statistics set their own cap
        c.execute(text("SET LOCAL statement_timeout = '2s'"))
        c.execute(text("SELECT pg_sleep(0.4)"))
        c.commit()


# ---------------------------------------------------------------------------------- through PgBouncer (transaction)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def bouncer_url(pg_engine):
    binary = shutil.which("pgbouncer")
    if not binary:
        pytest.skip("pgbouncer not installed")
    url = make_url(PG_URL)
    port = _free_port()
    work = tempfile.mkdtemp(prefix="pgb_")
    ini = os.path.join(work, "pgbouncer.ini")
    with open(ini, "w") as f:
        f.write(f"""[databases]
* = host={url.host or '127.0.0.1'} port={url.port or 5432} user={url.username or 'postgres'}
[pgbouncer]
listen_addr = 127.0.0.1
listen_port = {port}
unix_socket_dir =
auth_type = any
pool_mode = transaction
default_pool_size = 2
max_client_conn = 50
server_reset_query =
logfile = {work}/pgbouncer.log
pidfile = {work}/pgbouncer.pid
""")
    proc = subprocess.Popen([binary, ini], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.05)
        else:
            pytest.skip("pgbouncer did not start")
        yield url.set(host="127.0.0.1", port=port).render_as_string(hide_password=False)
    finally:
        proc.send_signal(signal.SIGQUIT)                         # immediate shutdown (SIGTERM waits for clients)
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(10)
        shutil.rmtree(work, ignore_errors=True)


@pytest.fixture
def via_bouncer(bouncer_url, pg, monkeypatch):
    """The app engine (and so the sweep's own engine) goes through the transaction-mode pooler."""
    eng = create_engine(bouncer_url, pool_size=5, max_overflow=0)
    monkeypatch.setattr(db_session, "engine", eng)
    yield eng
    for e in sweep._engines.pop(bouncer_url, None), eng:
        if e is not None:
            e.dispose()


def test_pgbouncer_sweeps_never_leak_the_lock(setup_db, pg, via_bouncer, frozen_clock, monkeypatch):
    Session = sessionmaker(bind=pg, autoflush=False)
    _expired_attempts(setup_db, Session, frozen_clock, 3)
    for _ in range(5):                                           # many sweeps, server connections reshuffled
        sweep.run_sweep()
        assert _lock_rows(pg) == []
    setup_db.expire_all()
    assert {r.submit_reason for r in setup_db.scalars(select(Attempt))} == {"sweep"}
    _expired_attempts(setup_db, Session, frozen_clock, 2)
    a, b, mid_locks = _overlapping_sweeps(monkeypatch, pg)
    assert (a, b) == (2, 0) and len(mid_locks) == 1
    assert _lock_rows(pg) == []
    assert sweep.run_sweep() == 0                                # the lock is free again through the pooler


def test_pgbouncer_statement_timeout_is_per_transaction(bouncer_url):
    eng = install_statement_timeout(create_engine(bouncer_url, pool_size=1, max_overflow=0), 200)
    try:
        _check_timeout(eng)
    finally:
        eng.dispose()
