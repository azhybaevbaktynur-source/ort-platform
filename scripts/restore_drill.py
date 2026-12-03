"""Restore drill (docs/runbooks/RESTORE.md, PHASE_11_DESIGN 7).

Run it against a Neon branch made at a past timestamp. It checks four things and prints no row contents and never
prints the database URL:
  1. `alembic current` equals the code's head revision.
  2. Row counts of the key tables.
  3. A student read through a local `uvicorn` pointed at the branch (HTTP status only).
  4. Time taken.

    DRILL_DATABASE_URL='<branch url>' backend/venv/bin/python scripts/restore_drill.py [--skip-head] [--port 8188]

`--skip-head` is for a dev database made by create_all (no alembic_version table); never use it on a restored branch.
Exit code 0 only if every check passed. The script only reads the database.

Off-vendor copy (docs/runbooks/BACKUP.md): restore the weekly encrypted dump the owner downloaded from Backblaze B2
into an EMPTY LOCAL database, migrate it to head, then run the same checks. No network calls; the plaintext dump lives
only in a private temp dir and is deleted before the checks run.

    createdb -h 127.0.0.1 -p 5432 -T template0 -E UTF8 ort_drill
    DRILL_DATABASE_URL='postgresql+psycopg2://postgres@127.0.0.1:5432/ort_drill' backend/venv/bin/python \
        scripts/restore_drill.py --from-dump ~/Downloads/ort-2026-12-06-abcdef123456.dump.age \
        --identity ~/secure/ort-backup.key [--pg-bin /opt/homebrew/opt/postgresql@18/bin]

It refuses a non-local host or a database that already has tables. Needs `age` and a `pg_restore` of major 18 or newer.
"""
from __future__ import annotations

import argparse
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND))
# Never load backend/.env (live keys): work from outside backend/, with a throwaway key shared with the local server.
WORK_DIR = tempfile.mkdtemp(prefix="restore_drill_")
os.chdir(WORK_DIR)
os.environ["SECRET_KEY"] = secrets.token_hex(32)

KEY_TABLES = [
    "users", "organizations", "courses", "enrollments", "assessments", "attempts", "attempt_items",
    "grade_events", "assets", "bank_questions", "question_versions",
]


def check_head(engine) -> tuple[bool, str]:
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.script import ScriptDirectory

    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    head = ScriptDirectory.from_config(cfg).get_current_head()
    with engine.connect() as conn:
        current = MigrationContext.configure(conn).get_current_revision()
    return current == head, f"alembic current={current} head={head}"


def count_rows(engine) -> list[tuple[str, int | None]]:
    from sqlalchemy import inspect, text

    existing = set(inspect(engine).get_table_names())
    out: list[tuple[str, int | None]] = []
    with engine.connect() as conn:
        for table in KEY_TABLES:
            out.append((table, conn.execute(text(f'SELECT COUNT(*) FROM "{table}"')).scalar() if table in existing else None))
    return out


def pick_student(engine):
    """(id, token_version) of one active, non-test student with an active enrollment. Nothing else is read."""
    from sqlalchemy import text

    with engine.connect() as conn:
        row = conn.execute(text(
            "SELECT u.id, u.token_version FROM users u JOIN enrollments e ON e.user_id = u.id "
            "WHERE e.role = 'student' AND e.state = 'active' AND e.is_test_student = :f AND u.disabled_at IS NULL "
            "AND u.is_test_student = :f ORDER BY u.id LIMIT 1"), {"f": False}).first()
    return (row[0], row[1] or 0) if row else None


def student_read(url: str, student: tuple[str, int], port: int) -> tuple[bool, str]:
    from app.core.security import create_access_token

    env = {**os.environ, "DATABASE_URL": url, "ENVIRONMENT": "development", "LMS_STORAGE_DRIVER": "db", "PYTHONPATH": str(BACKEND)}
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port), "--log-level", "critical"],
        cwd=WORK_DIR, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        base = f"http://127.0.0.1:{port}"
        for _ in range(60):
            try:
                urllib.request.urlopen(base + "/health", timeout=3).read()
                break
            except Exception:
                time.sleep(1)
        else:
            return False, "local server did not start in 60 s"
        token = create_access_token({"sub": student[0], "tv": student[1]})
        req = urllib.request.Request(base + "/api/v1/me/home", headers={"Authorization": f"Bearer {token}"})
        try:
            status = urllib.request.urlopen(req, timeout=30).status
        except urllib.error.HTTPError as exc:
            status = exc.code
        return status == 200, f"GET /me/home as one student: HTTP {status}"
    finally:
        proc.terminate()
        proc.wait(timeout=15)


LOCAL_HOSTS = {None, "", "localhost", "127.0.0.1", "::1"}
_TOC_EXTENSION = re.compile(r"\b(?:EXTENSION - |COMMENT - EXTENSION )(\S+)")


def _run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def restore_from_dump(url: str, dump: Path, identity: Path, pg_bin: Path | None) -> tuple[bool, str]:
    """Decrypt an age-encrypted `pg_dump -Fc` file, restore it into an empty local database and migrate to head.

    The plaintext dump is written only inside a private temp dir (mode 0700) and removed before returning. Messages never
    contain the URL or the password."""
    from sqlalchemy import create_engine, inspect, text
    from sqlalchemy.engine import make_url

    target = make_url(url)
    if not target.drivername.startswith("postgresql"):
        return False, "--from-dump needs a PostgreSQL DRILL_DATABASE_URL"
    if target.host not in LOCAL_HOSTS:
        return False, "--from-dump restores only into a local database (localhost, 127.0.0.1, ::1 or a socket)"
    age = shutil.which("age")
    pg_restore = str(pg_bin / "pg_restore") if pg_bin else shutil.which("pg_restore")
    if not age:
        return False, "age not found (brew install age)"
    if not pg_restore or not Path(pg_restore).exists():
        return False, "pg_restore not found (pass --pg-bin, PostgreSQL 18 client)"
    if not dump.is_file() or not identity.is_file():
        return False, "dump file or identity file not found"

    engine = create_engine(url)
    try:
        if inspect(engine).get_table_names():
            return False, "DRILL_DATABASE_URL is not empty: create a fresh database for the drill"
        with engine.connect() as conn:
            available = {r[0] for r in conn.execute(text("SELECT name FROM pg_available_extensions"))}
    finally:
        engine.dispose()

    env = {**os.environ}
    if target.password:
        env["PGPASSWORD"] = str(target.password)
    libpq_url = target.set(drivername="postgresql", password=None).render_as_string(hide_password=False)
    tmp = Path(tempfile.mkdtemp(prefix="drill_dump_"))
    plain = tmp / "db.dump"
    t0 = time.time()
    try:
        r = _run([age, "--decrypt", "--identity", str(identity), "--output", str(plain), str(dump)])
        if r.returncode != 0:
            return False, "age could not decrypt the file (wrong identity or damaged file)"
        r = _run([pg_restore, "--list", str(plain)])
        if r.returncode != 0:
            return False, "pg_restore --list failed: " + r.stderr.strip()[-300:]
        kept, skipped = [], set()
        for line in r.stdout.splitlines():
            m = _TOC_EXTENSION.search(line)
            if m and not line.lstrip().startswith(";") and m.group(1) not in available:
                skipped.add(m.group(1))
                continue
            kept.append(line)
        toc = tmp / "toc.list"
        toc.write_text("\n".join(kept) + "\n")
        for name in sorted(skipped):
            print(f"note extension {name}: not installed locally, skipped (the app does not use it)")
        r = _run([pg_restore, "--no-owner", "--no-acl", "--exit-on-error", "--single-transaction",
                  "--use-list", str(toc), "--dbname", libpq_url, str(plain)], env=env)
        if r.returncode != 0:
            return False, "pg_restore failed: " + r.stderr.strip()[-300:]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if tmp.exists():
        return False, "could not delete the plaintext dump in " + str(tmp)
    restored = time.time() - t0

    from alembic import command
    from alembic.config import Config

    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.attributes["sqlalchemy_url"] = url
    cfg.attributes["configure_logger"] = False
    os.environ["DATABASE_URL"] = url  # the app settings imported by alembic/env.py point at the drill database too
    try:
        command.upgrade(cfg, "head")
    except Exception as exc:  # noqa: BLE001
        return False, f"alembic upgrade head failed: {type(exc).__name__}"
    return True, f"decrypted, restored ({restored:.1f} s), plaintext deleted, alembic upgrade head done"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-head", action="store_true")
    parser.add_argument("--port", type=int, default=8188)
    parser.add_argument("--from-dump", type=Path, help="encrypted dump (.dump.age) downloaded from B2")
    parser.add_argument("--identity", type=Path, help="the owner's age identity file (private key)")
    parser.add_argument("--pg-bin", type=Path, help="directory holding pg_restore (default: from PATH)")
    args = parser.parse_args()
    url = os.environ.get("DRILL_DATABASE_URL", "")
    if not url:
        print("Set DRILL_DATABASE_URL (the restored branch, or an empty local database with --from-dump).")
        return 2
    if bool(args.from_dump) != bool(args.identity):
        print("--from-dump and --identity go together.")
        return 2
    if args.skip_head and args.from_dump:
        print("--skip-head cannot be used with --from-dump.")
        return 2
    from sqlalchemy import create_engine

    started = time.time()
    if args.from_dump:
        good, msg = restore_from_dump(url, args.from_dump.expanduser(), args.identity.expanduser(), args.pg_bin)
        print(("OK   " if good else "FAIL ") + msg)
        if not good:
            print("RESULT: FAIL")
            return 1
    engine = create_engine(url)
    ok = True
    if args.skip_head:
        print("head check: skipped")
    else:
        good, msg = check_head(engine)
        ok &= good
        print(("OK   " if good else "FAIL ") + msg)
    for table, n in count_rows(engine):
        print(f"{'OK   ' if n is not None else 'FAIL '}rows {table}: {n if n is not None else 'table missing'}")
        ok &= n is not None
    student = pick_student(engine)
    if student is None:
        print("FAIL no active student found to read as")
        ok = False
    else:
        good, msg = student_read(url, student, args.port)
        ok &= good
        print(("OK   " if good else "FAIL ") + msg)
    print(f"time taken: {time.time() - started:.1f} s")
    print("RESULT: " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
