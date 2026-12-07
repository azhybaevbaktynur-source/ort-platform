"""G2 dry-run scripts (`scripts/backfill_topic_ids.py`, `scripts/subject_backfill_report.py`) on a synthetic list: the
dry runs write nothing, count matched / unmatched per profile course, and never read a teacher course."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

from sqlalchemy import func, select

from app.lms.content.models import BankQuestion
from app.lms.modules.models import CourseModule
from app.lms.taxonomy import topics as topics_svc
from tests.lms.factories import make_bank, make_course, make_question, make_user
from tests.lms.modules_support import link_to_ort_exam, make_module
from tests.lms.s3_support import clean_rate_limits, db  # noqa: F401
from tests.lms.test_taxonomy_topics import DRAFT

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"


def _load(name):
    sys.path.insert(0, str(SCRIPTS))
    try:
        spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(str(SCRIPTS))


def _world(db):
    t = make_user(db, teacher_status="approved")
    lesson = make_course(db, t, status="published", default_language="ru", languages=["ru"])
    exam = link_to_ort_exam(db, lesson, t)
    general = make_course(db, t, status="published")
    for course, texts in ((lesson, ["Дроби", "бөлчөктөр", "Неизвестно", None]), (general, ["Дроби"])):
        bank = make_bank(db, course, t)
        for text in texts:
            make_question(db, bank, t, topic=text)
    return t, lesson, exam, general


def test_backfill_dry_run_from_file(db, tmp_path):
    bf = _load("backfill_topic_ids")
    _, lesson, exam, general = _world(db)
    path = tmp_path / "list.json"
    path.write_text(json.dumps(DRAFT, ensure_ascii=False), encoding="utf-8")
    profile = topics_svc.get_profile("ort")
    report = bf.run(db, profile, bf.file_index(profile, str(path)), apply=False, from_file=True)
    by = {c["course_id"]: c for c in report["courses"]}
    assert str(general.id) not in by and set(by) == {str(lesson.id), str(exam.id)}
    c = by[str(lesson.id)]
    assert (c["questions"], c["with_topic"], c["matched"], c["unmatched"]) == (4, 3, 2, 1)
    assert c["unmatched_strings"] == {"Неизвестно": 1}
    assert "| 4 | 3 | 2 | 1 | 0 |" in bf.markdown(report)
    assert db.scalar(select(func.count()).select_from(BankQuestion).where(BankQuestion.topic_id.is_not(None))) == 0


def test_backfill_apply_from_database(db):
    from tests.lms.test_taxonomy_topics import TestClient, app, auth  # noqa: F401

    bf = _load("backfill_topic_ids")
    _, lesson, _, general = _world(db)
    admin = make_user(db, platform_admin=True)
    TestClient(app).post("/api/v1/admin/taxonomy/ort/topics/import", headers=auth(admin), json=DRAFT)
    profile = topics_svc.get_profile("ort")
    report = bf.run(db, profile, bf.db_index(db, profile), apply=True, from_file=False)
    assert sum(c["would_change"] for c in report["courses"]) == 2
    db.expire_all()
    linked = db.execute(select(BankQuestion.topic).where(BankQuestion.topic_id.is_not(None))).scalars().all()
    assert sorted(linked) == ["Дроби", "бөлчөктөр"]  # the general course's «Дроби» stays unlinked
    again = bf.run(db, profile, bf.db_index(db, profile), apply=False, from_file=False)
    assert sum(c["would_change"] for c in again["courses"]) == 0


def test_subject_report_writes_nothing(db):
    sr = _load("subject_backfill_report")
    t, lesson, _, general = _world(db)
    make_module(db, lesson, t, title={"ru": "01. Математика: дроби"})
    make_module(db, lesson, t, title={"ru": "Как устроен тест"})
    make_module(db, lesson, t, title={"ru": "Чтение"}, subject="grammar")
    make_module(db, general, t, title={"ru": "Математика"})
    before = db.execute(select(CourseModule.id, CourseModule.subject)).all()
    report = sr.run(db, topics_svc.get_profile("ort"))
    rows = {r["title"]: r for c in report["courses"] for r in c["rows"]}
    assert set(rows) == {"01. Математика: дроби", "Как устроен тест", "Чтение"}
    assert (rows["01. Математика: дроби"]["status"], rows["01. Математика: дроби"]["proposed"]) == \
        ("fill_from_guess", "math")
    assert rows["Как устроен тест"]["status"] == "fill_neutral"
    assert (rows["Чтение"]["status"], rows["Чтение"]["guess"], rows["Чтение"]["proposed"]) == \
        ("stored_differs", "reading", "grammar")
    assert "stored_differs 1" in sr.markdown(report)
    db.expire_all()
    assert db.execute(select(CourseModule.id, CourseModule.subject)).all() == before
