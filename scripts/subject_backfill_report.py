"""Module subjects: stored value vs today's title guess (docs/phases/COURSE_GENERALITY_AUDIT.md 8 Q3; owner 2026-12-07:
store the subjects, then remove the title guessing, DRY RUN FIRST and report to the owner before anything is written).

READ ONLY: this script never writes. For every live module of a course that resolves to the exam profile (its template
courses and the lesson courses linked to them) it reports the stored `subject`, the subject the title fallback guesses
(`modules.plan.fallback_subject`, the same rule the student outline uses) and the proposed stored value (the stored one
when set, else the guess). Rows where a stored value differs from the guess are listed for review.

    backend/venv/bin/python scripts/subject_backfill_report.py --database-url URL --out report.md [--json report.json]

It refuses a non-local database unless `--allow-remote` is given.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from backfill_topic_ids import _local, _setup, _title, profile_courses  # noqa: E402


def run(db, profile) -> dict:
    from sqlalchemy import select

    from app.lms.modules.models import CourseModule
    from app.lms.modules.plan import fallback_subject

    report = {"profile": profile.key, "courses": []}
    for cid, title, lang, kind in profile_courses(db, profile):
        mods = db.execute(select(CourseModule.id, CourseModule.position, CourseModule.title, CourseModule.subject)
                          .where(CourseModule.course_id == cid, CourseModule.deleted_at.is_(None))
                          .order_by(CourseModule.position, CourseModule.id)).all()
        rows, counts = [], Counter()
        for mid, pos, mtitle, stored in mods:
            guess = fallback_subject(mtitle, lang, profile)
            if stored and profile.subject(stored) is None:
                status = "stored_outside_profile"
            elif stored:
                status = "stored_agrees" if stored == guess else "stored_differs"
            else:
                status = "fill_from_guess" if guess != profile.neutral_subject else "fill_neutral"
            counts[status] += 1
            rows.append({"module_id": str(mid), "position": pos, "title": _title(mtitle, lang), "stored": stored,
                         "guess": guess, "proposed": stored or guess, "status": status})
        report["courses"].append({"course_id": str(cid), "title": _title(title, lang), "kind": kind,
                                  "modules": len(rows), "counts": dict(counts), "rows": rows})
    return report


STATUSES = ("stored_agrees", "stored_differs", "stored_outside_profile", "fill_from_guess", "fill_neutral")


def markdown(report: dict) -> str:
    tot = Counter()
    for c in report["courses"]:
        tot.update(c["counts"])
    lines = [f"# Module subjects (dry run, nothing written): profile `{report['profile']}`", "",
             "`stored_agrees`: stored = title guess. `stored_differs`: stored and guess differ (review). "
             "`fill_from_guess`: no stored value; the guess would be stored. `fill_neutral`: no stored value; the "
             "guess is the neutral subject (intro / strategy). `stored_outside_profile`: a stored value the profile "
             "does not know (reads as null).", "",
             "Total: " + ", ".join(f"{s} {tot.get(s, 0)}" for s in STATUSES), "",
             "| Course | Kind | Modules | " + " | ".join(STATUSES) + " |", "|---|---|---|" + "---|" * len(STATUSES)]
    for c in report["courses"]:
        lines.append(f"| {c['title']} (`{c['course_id'][:8]}`) | {c['kind']} | {c['modules']} | "
                     + " | ".join(str(c["counts"].get(s, 0)) for s in STATUSES) + " |")
    for c in report["courses"]:
        if not c["rows"]:
            continue
        lines += ["", f"## {c['title']} (`{c['course_id'][:8]}`)", "",
                  "| # | Module | Stored | Title guess | Proposed | Status |", "|---|---|---|---|---|---|"]
        for r in c["rows"]:
            lines.append(f"| {r['position']} | {r['title']} | {r['stored'] or '—'} | {r['guess'] or '—'} | "
                         f"{r['proposed'] or '—'} | {r['status']} |")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--database-url", required=True)
    ap.add_argument("--profile", default="ort")
    ap.add_argument("--allow-remote", action="store_true")
    ap.add_argument("--out", help="markdown report (default: stdout)")
    ap.add_argument("--json", help="also write the report as JSON here")
    a = ap.parse_args(argv)
    if not _local(a.database_url) and not a.allow_remote:
        print("refused: not a local database (pass --allow-remote deliberately)", file=sys.stderr)
        return 2
    out = str(Path(a.out).resolve()) if a.out else None
    js = str(Path(a.json).resolve()) if a.json else None
    _setup(a.database_url)
    from app.db.session import SessionLocal
    from app.lms import models  # noqa: F401
    from app.lms.taxonomy.topics import get_profile

    profile = get_profile(a.profile)
    db = SessionLocal()
    try:
        report = run(db, profile)
        db.rollback()  # read only
    finally:
        db.close()
    text = markdown(report)
    if out:
        Path(out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    if js:
        Path(js).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    tot = Counter()
    for c in report["courses"]:
        tot.update(c["counts"])
    print(f"courses={len(report['courses'])} modules={sum(c['modules'] for c in report['courses'])} "
          + " ".join(f"{s}={tot.get(s, 0)}" for s in STATUSES), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
