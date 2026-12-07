"""Rebuild stored study plans (docs/phases/DIAGNOSTIC_ONBOARDING_DESIGN.md C.2, C.5; slice D3).

`topic_estimates`, `study_plan_modules` and the derived columns of `study_plans` are derived data: this script
rebuilds them from the students' answers with the same function the events use (`app.lms.plans.service.refresh`,
forced). For migrations (a changed weight in `app/lms/plans/ids.py`) and repairs. Bounded: at most `--limit` plans
(default 1000), one transaction per plan. Only existing plans are rebuilt (a plan is created by the student's own
events or `GET /plan`).

DRY RUN by default: every plan is rebuilt inside its transaction, compared and rolled back; the report says how many
would change.

    backend/venv/bin/python scripts/rebuild_plans.py --database-url URL [--course EXAM_ID] [--user USER_ID] [--apply]

It refuses a non-local database unless `--allow-remote` is given. Never run --apply on production without the owner.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path
from urllib.parse import urlparse

BACKEND = Path(__file__).resolve().parent.parent / "backend"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", ""}


def _setup(url: str) -> None:
    """Import the app with the target URL and outside backend/ (backend/.env holds live keys: never loaded)."""
    os.environ["DATABASE_URL"] = url
    os.chdir(tempfile.mkdtemp(prefix="rebuild_plans_"))
    sys.path.insert(0, str(BACKEND))


def _local(url: str) -> bool:
    if url.startswith("sqlite"):
        return True
    return (urlparse(url.replace("postgresql+psycopg2", "postgresql")).hostname or "") in LOCAL_HOSTS


def _snapshot(db, user_id, course_id) -> tuple:
    from sqlalchemy import select

    from app.lms.plans.models import StudyPlanModule, TopicEstimate

    est = sorted((str(r.topic_id), r.band, str(r.w_total), r.n_answers, r.n_ext) for r in db.execute(
        select(TopicEstimate).where(TopicEstimate.user_id == user_id, TopicEstimate.course_id == course_id)).scalars())
    mods = sorted((str(r.module_id), r.mark, r.position) for r in db.execute(
        select(StudyPlanModule).where(StudyPlanModule.user_id == user_id,
                                      StudyPlanModule.course_id == course_id)).scalars())
    return tuple(est), tuple(mods)


def run(db, *, course_id=None, user_id=None, apply: bool = False, limit: int = 1000) -> dict:
    """Rebuild the stored plans (all, one exam's, one user's); dry run unless `apply`."""
    from app.lms.courses.models import Course
    from app.lms.plans import service

    report = {"applied": apply, "plans": 0, "changed": 0, "skipped": 0, "failed": 0}
    for uid, cid in service.plan_pairs(db, course_id=course_id, user_id=user_id, limit=limit):
        report["plans"] += 1
        exam = db.get(Course, cid)
        if service.exam_profile(exam) is None:
            report["skipped"] += 1
            continue
        try:
            before = _snapshot(db, uid, cid)
            service.refresh(db, uid, exam, force=True)
            db.flush()
            db.expire_all()
            if _snapshot(db, uid, cid) != before:
                report["changed"] += 1
            if apply:
                db.commit()
            else:
                db.rollback()
        except Exception:  # noqa: BLE001 - reported, the next plan continues
            db.rollback()
            report["failed"] += 1
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--database-url", required=True)
    ap.add_argument("--course", help="one exam course id")
    ap.add_argument("--user", help="one user id")
    ap.add_argument("--limit", type=int, default=1000)
    ap.add_argument("--apply", action="store_true", help="write the rebuilt plans (default: dry run)")
    ap.add_argument("--allow-remote", action="store_true")
    a = ap.parse_args(argv)
    if not _local(a.database_url) and not a.allow_remote:
        print("refused: not a local database (pass --allow-remote deliberately)", file=sys.stderr)
        return 2
    _setup(a.database_url)
    from app.db.session import SessionLocal
    from app.lms import models  # noqa: F401  (every table)

    db = SessionLocal()
    try:
        report = run(db, course_id=uuid.UUID(a.course) if a.course else None, user_id=a.user, apply=a.apply,
                     limit=max(1, a.limit))
        if not a.apply:
            db.rollback()
    finally:
        db.close()
    print(json.dumps(report))
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
