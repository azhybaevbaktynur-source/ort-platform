"""Backfill `bank_questions.topic_id` from the free-text `topic` (docs/phases/COURSE_GENERALITY_AUDIT.md 4.3, slice G2).

Matching is the import's (`app.lms.taxonomy.topics`): the text, case-folded with whitespace runs collapsed, equals a
topic's key, a title value or an alias. Exact only. Only courses that resolve to the profile are read (its template
courses and the lesson courses linked to them); a teacher course is never touched.

DRY RUN by default: reads only, and reports per course the questions with a topic text, how many match, how many are
already linked, and every unmatched string with its count.

    # before the list is in the database: match against the approved list file (the studio's draft format)
    backend/venv/bin/python scripts/backfill_topic_ids.py --database-url URL --topics topic_list.json --out report.md
    # after the admin imported the list: match against the database topics; --apply writes (owner-visible step)
    backend/venv/bin/python scripts/backfill_topic_ids.py --database-url URL [--apply]

It refuses a non-local database unless `--allow-remote` is given, and `--apply` with `--topics` (ids come from the
database only). Never run --apply on production without the owner (G2 brief; audit Q3).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlparse

BACKEND = Path(__file__).resolve().parent.parent / "backend"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", ""}


def _setup(url: str) -> None:
    """Import the app with the target URL and outside backend/ (backend/.env holds live keys: never loaded)."""
    os.environ["DATABASE_URL"] = url
    os.chdir(tempfile.mkdtemp(prefix="backfill_topics_"))
    sys.path.insert(0, str(BACKEND))


def _local(url: str) -> bool:
    if url.startswith("sqlite"):
        return True
    return (urlparse(url.replace("postgresql+psycopg2", "postgresql")).hostname or "") in LOCAL_HOSTS


def profile_courses(db, profile):
    """[(course id, title, language, kind)] of the courses resolving to `profile` (template, then linked lesson)."""
    from sqlalchemy import select

    from app.lms.courses.models import Course
    from app.lms.templates import registry

    keys = [t.key for t in registry.all() if t.profile is not None and t.profile.key == profile.key]
    exams = db.execute(select(Course.id, Course.title, Course.default_language)
                       .where(Course.template_key.in_(keys), Course.deleted_at.is_(None))).all()
    exam_ids = [e[0] for e in exams]
    lessons = db.execute(select(Course.id, Course.title, Course.default_language)
                         .where(Course.template_key.is_(None), Course.exam_course_id.in_(exam_ids),
                                Course.deleted_at.is_(None))).all() if exam_ids else []
    return [(c[0], c[1], c[2], "exam") for c in exams] + [(c[0], c[1], c[2], "lesson") for c in lessons]


def file_index(profile, path: str) -> dict:
    """{normalised string: topic key} from the approved list file (validated as the admin import does)."""
    from app.lms.taxonomy import topics as t

    rows = t._import_items(profile, json.loads(Path(path).read_text(encoding="utf-8")))
    index: dict = {}
    for r in rows:
        key = t.clean_key(r.get("key", r.get("id")), r["_loc"])
        for s in t.strings_of(key, t.clean_title(r.get("title"), r["_loc"]), t.clean_aliases(r.get("aliases"), r["_loc"])):
            index.setdefault(s, key)
    return index


def db_index(db, profile) -> dict:
    """{normalised string: topic id} of the live database topics."""
    from app.lms.taxonomy import topics as t

    return dict(t.matcher_for(db, profile).index)


def _title(value, lang) -> str:
    value = value or {}
    return value.get(lang) or next((v for v in value.values() if v), "") if isinstance(value, dict) else str(value)


def run(db, profile, index: dict, *, apply: bool, from_file: bool) -> dict:
    from sqlalchemy import func, select, update

    from app.lms.content.models import BankQuestion, QuestionBank
    from app.lms.taxonomy.topics import norm

    report = {"profile": profile.key, "source": "file" if from_file else "database", "applied": apply, "courses": []}
    for cid, title, lang, kind in profile_courses(db, profile):
        banks = select(QuestionBank.id).where(QuestionBank.course_id == cid)
        rows = db.execute(select(BankQuestion.topic, BankQuestion.topic_id, func.count())
                          .where(BankQuestion.bank_id.in_(banks), BankQuestion.deleted_at.is_(None))
                          .group_by(BankQuestion.topic, BankQuestion.topic_id)).all()
        c = {"course_id": str(cid), "title": _title(title, lang), "kind": kind, "questions": 0, "with_topic": 0,
             "matched": 0, "unmatched": 0, "already_linked": 0, "would_change": 0, "unmatched_strings": {}}
        changes = defaultdict(int)
        for text, tid, n in rows:
            c["questions"] += n
            if tid is not None:
                c["already_linked"] += n
            if not text:
                continue
            c["with_topic"] += n
            target = index.get(norm(text))
            if target is None:
                c["unmatched"] += n
                c["unmatched_strings"][text] = c["unmatched_strings"].get(text, 0) + n
                continue
            c["matched"] += n
            if from_file or tid is None or str(tid) != str(target):
                c["would_change"] += n
                changes[(text, target)] += n
        if apply and not from_file:
            for (text, target), _n in changes.items():
                db.execute(update(BankQuestion).where(BankQuestion.bank_id.in_(banks), BankQuestion.topic == text,
                                                      BankQuestion.deleted_at.is_(None))
                           .values(topic_id=target))
            db.commit()
        c["unmatched_strings"] = dict(sorted(c["unmatched_strings"].items(), key=lambda kv: (-kv[1], kv[0])))
        report["courses"].append(c)
    return report


def markdown(report: dict) -> str:
    total = {k: sum(c[k] for c in report["courses"]) for k in ("questions", "with_topic", "matched", "unmatched",
                                                               "already_linked", "would_change")}
    lines = [f"# Topic backfill {'(APPLIED)' if report['applied'] else '(dry run)'}: profile `{report['profile']}`",
             "", f"Matched against the {report['source']} list. Nothing is written in a dry run.", "",
             f"Total: {total['questions']} questions, {total['with_topic']} with a topic text, {total['matched']} "
             f"matched, {total['unmatched']} unmatched, {total['already_linked']} already linked.", "",
             "| Course | Kind | Questions | With topic | Matched | Unmatched | Already linked |", "|---|---|---|---|---|---|---|"]
    for c in report["courses"]:
        lines.append(f"| {c['title']} (`{c['course_id'][:8]}`) | {c['kind']} | {c['questions']} | {c['with_topic']} | "
                     f"{c['matched']} | {c['unmatched']} | {c['already_linked']} |")
    for c in report["courses"]:
        if c["unmatched_strings"]:
            lines += ["", f"## Unmatched in {c['title']} (`{c['course_id'][:8]}`)", "", "| Text | Questions |", "|---|---|"]
            lines += [f"| {t} | {n} |" for t, n in c["unmatched_strings"].items()]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--database-url", required=True)
    ap.add_argument("--profile", default="ort")
    ap.add_argument("--topics", help="approved list JSON (studio draft format); default: the database topics")
    ap.add_argument("--apply", action="store_true", help="write topic_id (database topics only)")
    ap.add_argument("--allow-remote", action="store_true")
    ap.add_argument("--out", help="write the markdown report here (default: stdout)")
    ap.add_argument("--json", help="also write the report as JSON here")
    a = ap.parse_args(argv)
    if not _local(a.database_url) and not a.allow_remote:
        print("refused: not a local database (pass --allow-remote deliberately)", file=sys.stderr)
        return 2
    if a.apply and a.topics:
        print("refused: --apply takes topic ids from the database; drop --topics", file=sys.stderr)
        return 2
    topics_path = str(Path(a.topics).resolve()) if a.topics else None
    out = str(Path(a.out).resolve()) if a.out else None
    js = str(Path(a.json).resolve()) if a.json else None
    _setup(a.database_url)
    from app.db.session import SessionLocal
    from app.lms import models  # noqa: F401  (every table)
    from app.lms.taxonomy.topics import get_profile

    profile = get_profile(a.profile)
    db = SessionLocal()
    try:
        index = file_index(profile, topics_path) if topics_path else db_index(db, profile)
        report = run(db, profile, index, apply=a.apply, from_file=bool(topics_path))
        if not a.apply:
            db.rollback()
    finally:
        db.close()
    text = markdown(report)
    if out:
        Path(out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    if js:
        Path(js).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    tot = {k: sum(c[k] for c in report["courses"]) for k in ("with_topic", "matched", "unmatched")}
    print(f"courses={len(report['courses'])} with_topic={tot['with_topic']} matched={tot['matched']} "
          f"unmatched={tot['unmatched']} applied={report['applied']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
