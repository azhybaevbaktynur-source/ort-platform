"""Shared guards and storage for the Frankfurt load test (docs/designs/frankfurt-loadtest-plan.md). No secrets here.

Every step calls `guard()` first. It refuses to run unless:
  * there is no `.env` in the working directory (the generator must never pick up live credentials);
  * API_ORIGIN is this machine, or an https host whose name contains "loadtest" and is not a production host;
  * LT_DATABASE_URL is set and the database holds at most LT_MAX_FOREIGN_USERS users outside @loadtest.example
    (a copy of production, which holds real students, is refused);
and, for steps that talk to the API, the seeded load-test teacher can sign in through API_ORIGIN, which proves that the
API and LT_DATABASE_URL are the same synthetic database (`handshake()`).
Connection strings and passwords live in environment variables and in the load-test database only; never in files of
the repository. Synthetic passwords are random per seed and stored in the load-test database (table lt_meta).
"""
import json
import os
import sys
import time
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
LOADTEST = os.path.dirname(HERE)
RESULTS = os.path.join(LOADTEST, "results")
EMAIL_DOMAIN = "loadtest.example"
# Production API hosts. The guard also requires "loadtest" in any remote host name, so a new production name is refused too.
PRODUCTION_HOSTS = {"ort-platform-w77q.onrender.com"}
LOCAL_HOSTS = {"127.0.0.1", "localhost"}


def die(msg: str) -> None:
    sys.exit(f"[frankfurt] refused: {msg}")


def api_origin() -> str:
    origin = os.environ.get("API_ORIGIN", "").rstrip("/")
    if not origin:
        die("API_ORIGIN is not set")
    u = urlparse(origin)
    deny = PRODUCTION_HOSTS | {h.strip() for h in os.environ.get("LT_DENY_HOSTS", "").split(",") if h.strip()}
    if u.hostname in deny:
        die(f"{u.hostname} is a production host")
    if u.hostname not in LOCAL_HOSTS:
        if u.scheme != "https":
            die("a remote API_ORIGIN must use https")
        if "loadtest" not in (u.hostname or ""):
            die(f"remote API_ORIGIN {u.hostname} does not contain 'loadtest' (name the temporary service ort-loadtest-api)")
    return origin


def db_url() -> str:
    url = os.environ.get("LT_DATABASE_URL", "")
    if not url:
        die("LT_DATABASE_URL is not set")
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if not url.startswith("postgresql"):
        die("LT_DATABASE_URL must be PostgreSQL")
    return url


def engine():
    from sqlalchemy import create_engine
    return create_engine(db_url(), pool_pre_ping=True, pool_size=2, max_overflow=2)


def guard(need_api: bool = True) -> dict:
    if os.path.exists(".env") or os.path.exists(os.path.join("backend", ".env")):
        die("a .env file is present in the working directory; run from a worktree or on the generator")
    out = {"db_host": urlparse(db_url().replace("+psycopg2", "")).hostname}
    if need_api:
        out["api_origin"] = api_origin()
    from sqlalchemy import text
    with engine().connect() as c:
        has_users = c.execute(text("SELECT to_regclass('public.users') IS NOT NULL")).scalar()
        if not has_users:
            die("the database has no users table yet: let the load-test API service start once (it migrates)")
        foreign = c.execute(text("SELECT count(*) FROM users WHERE email NOT LIKE :d"), {"d": f"%@{EMAIL_DOMAIN}"}).scalar()
    limit = int(os.environ.get("LT_MAX_FOREIGN_USERS", "10"))
    if foreign > limit:
        die(f"the database holds {foreign} users outside @{EMAIL_DOMAIN} (limit {limit}): not a synthetic database")
    out["foreign_users"] = foreign
    return out


def ensure_tables() -> None:
    from sqlalchemy import text
    with engine().begin() as c:
        c.execute(text("CREATE TABLE IF NOT EXISTS lt_meta (key text PRIMARY KEY, value jsonb NOT NULL, "
                       "updated_at timestamptz NOT NULL DEFAULT now())"))
        c.execute(text("CREATE TABLE IF NOT EXISTS lt_tokens (user_id text PRIMARY KEY, token text NOT NULL, "
                       "issued_at timestamptz NOT NULL DEFAULT now())"))
        c.execute(text("CREATE TABLE IF NOT EXISTS lt_results (id bigserial PRIMARY KEY, label text NOT NULL, "
                       "kind text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), body jsonb NOT NULL)"))


def meta_get(key: str):
    from sqlalchemy import text
    with engine().connect() as c:
        if not c.execute(text("SELECT to_regclass('public.lt_meta') IS NOT NULL")).scalar():
            return None
        row = c.execute(text("SELECT value FROM lt_meta WHERE key = :k"), {"k": key}).first()
    return row[0] if row else None


def meta_set(key: str, value) -> None:
    from sqlalchemy import text
    with engine().begin() as c:
        c.execute(text("INSERT INTO lt_meta (key, value) VALUES (:k, CAST(:v AS jsonb)) ON CONFLICT (key) DO UPDATE "
                       "SET value = EXCLUDED.value, updated_at = now()"), {"k": key, "v": json.dumps(value)})


def state() -> dict:
    st = meta_get("state")
    if not st:
        die("no seed in this database: run the seed step first")
    return st


def save_result(label: str, kind: str, body: dict) -> str:
    """Result JSON in loadtest/results/ and a copy in lt_results (the generator's disk is temporary)."""
    from sqlalchemy import text
    os.makedirs(RESULTS, exist_ok=True)
    path = os.path.join(RESULTS, f"frankfurt_{label}_{kind}.json")
    json.dump(body, open(path, "w"), indent=1, default=str)
    with engine().begin() as c:
        c.execute(text("INSERT INTO lt_results (label, kind, body) VALUES (:l, :k, CAST(:b AS jsonb))"),
                  {"l": label, "k": kind, "b": json.dumps(body, default=str)})
    return path


def login(client, email: str, password: str):
    """One real sign-in (bcrypt on the server). Returns (token or None, status code or exception name, ms)."""
    t = time.perf_counter()
    try:
        r = client.post("/api/v1/auth/login", json={"email": email, "password": password, "lang": "ru"})
        code = r.status_code
        tok = r.json().get("access_token") if code == 200 else None
    except Exception as e:  # transport errors count as errors
        tok, code = None, type(e).__name__
    return tok, code, round((time.perf_counter() - t) * 1000, 2)


def handshake() -> dict:
    """The load-test teacher signs in through API_ORIGIN: proves API and LT_DATABASE_URL are one synthetic database."""
    import httpx
    st = state()
    with httpx.Client(base_url=api_origin(), timeout=60) as cl:
        health = cl.get("/health").json()
        tok, code, ms = login(cl, st["teacher_email"], st["teacher_password"])
    if not tok:
        die(f"the load-test teacher cannot sign in through API_ORIGIN (status {code}): API and LT_DATABASE_URL differ")
    return {"teacher_token": tok, "health": health, "login_ms": ms}


def pg_proxy_bytes() -> dict | None:
    """Local dry run only: byte counters of pg_byte_proxy.py (DB -> client = what Neon bills as egress)."""
    p = os.environ.get("LT_PG_PROXY_STATS")
    if not p or not os.path.exists(p):
        return None
    time.sleep(1.2)  # the proxy writes its counters every 0.5 s
    return json.load(open(p))
