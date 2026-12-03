import os
from sqlalchemy import create_engine, event, MetaData
from sqlalchemy.orm import Session, sessionmaker, declarative_base
from app.core.config import settings

raw_db_url = os.getenv("DATABASE_URL") or settings.DATABASE_URL or "sqlite:///./test.db"

# Render, Heroku, Supabase, Neon use postgres:// which SQLAlchemy 2.0 requires as postgresql://
if raw_db_url.startswith("postgres://"):
    raw_db_url = raw_db_url.replace("postgres://", "postgresql://", 1)
# SQLAlchemy 2.1 maps bare postgresql:// to psycopg 3, which is not installed; pin psycopg2.
if raw_db_url.startswith("postgresql://"):
    raw_db_url = raw_db_url.replace("postgresql://", "postgresql+psycopg2://", 1)

# For SQLite relative paths, ensure absolute path and directory exists
if raw_db_url.startswith("sqlite:///./"):
    subpath = raw_db_url.replace("sqlite:///./", "")
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
    target_path = os.path.join(base_dir, subpath)
    os.makedirs(os.path.dirname(target_path), exist_ok=True)
    db_url = f"sqlite:///{target_path}"
else:
    db_url = raw_db_url

connect_args = {"check_same_thread": False} if db_url.startswith("sqlite") else {}

engine_kwargs = {"connect_args": connect_args, "pool_pre_ping": True}
if not db_url.startswith("sqlite"):
    # Sized per worker; keep (workers x (pool_size + max_overflow + 5 rate-limit + 2 sweep)) below the database
    # limit. The admission gate (app/lms/core/admission.py) admits at most pool_size + max_overflow requests per
    # worker by default, so requests queue in the event loop rather than on the pool (B1); a pool wait is therefore
    # rare and should fail within seconds instead of holding a thread.
    engine_kwargs.update(
        pool_size=int(os.getenv("DB_POOL_SIZE", "5")),
        max_overflow=int(os.getenv("DB_MAX_OVERFLOW", "5")),
        pool_recycle=int(os.getenv("DB_POOL_RECYCLE", "300")),
        pool_timeout=int(os.getenv("DB_POOL_TIMEOUT", "3")),
    )

# Cap on the time of one statement, in ms (PostgreSQL only; 0 = no cap). Pooler-safe: issued as
# `SET LOCAL statement_timeout` at the start of every transaction (a transaction-mode pooler such as Neon's -pooler
# host rejects the startup option and does not keep session `SET`s). Long jobs opt out: a connection with the
# execution option NO_STATEMENT_TIMEOUT (migrations) or a session marked with `no_statement_timeout` (startup seeds,
# maintenance runs). A route that sets its own `SET LOCAL statement_timeout` later in the transaction wins.
STATEMENT_TIMEOUT_MS = int(os.getenv("DB_STATEMENT_TIMEOUT_MS", "15000"))
STATEMENT_TIMEOUT_OPTION = "lms_statement_timeout_ms"
NO_STATEMENT_TIMEOUT = {STATEMENT_TIMEOUT_OPTION: 0}
_NO_TIMEOUT_INFO_KEY = "lms_no_statement_timeout"


def _set_local_timeout(conn, ms: int) -> None:
    # Straight on the DBAPI cursor: one fixed statement per transaction, kept out of the statement events (the
    # per-route statement budgets in the tests count queries, not this transaction setting).
    cur = conn.connection.cursor()
    try:
        cur.execute(f"SET LOCAL statement_timeout = {max(int(ms), 0)}")
    finally:
        cur.close()


def install_statement_timeout(eng, default_ms: int | None = None):
    """Issue `SET LOCAL statement_timeout` when each transaction of `eng` begins. No-op off PostgreSQL."""
    if eng.dialect.name != "postgresql":
        return eng
    default = STATEMENT_TIMEOUT_MS if default_ms is None else int(default_ms)

    def _on_begin(conn):
        opts = conn.get_execution_options()
        ms = int(opts[STATEMENT_TIMEOUT_OPTION]) if STATEMENT_TIMEOUT_OPTION in opts else default
        if ms > 0 or STATEMENT_TIMEOUT_OPTION in opts:
            _set_local_timeout(conn, ms)

    event.listen(eng, "begin", _on_begin)
    return eng


def no_statement_timeout(db: Session) -> Session:
    """Mark a session whose transactions may run long statements (seeds, maintenance): no statement cap."""
    db.info[_NO_TIMEOUT_INFO_KEY] = True
    return db


@event.listens_for(Session, "after_begin")
def _lift_statement_timeout(session, transaction, connection):
    if session.info.get(_NO_TIMEOUT_INFO_KEY) and connection.dialect.name == "postgresql":
        _set_local_timeout(connection, 0)


engine = install_statement_timeout(create_engine(db_url, **engine_kwargs))

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}
Base = declarative_base(metadata=MetaData(naming_convention=NAMING_CONVENTION))


def get_db():
    """FastAPI dependency yielding a SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
