"""The diagnostic go-live gate's `no_leak` check (DIAGNOSTIC_ONBOARDING_DESIGN C.8, C.11): a published diagnostic item
whose text (stem + options, normalised) also sits in a published, reachable non-diagnostic assessment of the exam or
its lesson courses is a leak; plan-coverage reports `leaked_items` and the offending assessments by id and title only.
Every item is synthetic (C.8)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.lms.assessments.models import Assessment
from app.lms.assignments.ids import assignment_id_for
from app.lms.assignments.models import Assignment
from app.lms.taxonomy.profiles.ort import ORT_PROFILE
from app.main import app
from tests.lms.diag_fixtures import make_diagnostic_set, make_topics
from tests.lms.factories import (
    auth, make_assessment, make_assessment_version, make_bank, make_course, make_question, make_user,
)
from tests.lms.modules_support import make_item, make_module
from tests.lms.s3_support import clean_rate_limits, db  # noqa: F401

GATE = "/api/v1/admin/diagnostic-gate"
PARTS = ("math_1", "math_2", "analogies", "reading", "grammar")


@pytest.fixture
def client():
    return TestClient(app)


def _exam(db, owner, lang="ru"):
    return make_course(db, owner, status="published", template_key="ort", template_version=1, template_locked=True,
                       template_settings={"language": lang}, default_language=lang, languages=[lang])


def _world(db):
    owner = make_user(db, teacher_status="approved")
    admin = make_user(db, platform_admin=True)
    exam = _exam(db, owner)
    lesson = make_course(db, owner, status="published", default_language="ru", languages=["ru"],
                         exam_course_id=exam.id)
    topics = make_topics(db, ORT_PROFILE, {p: 1 for p in PARTS})
    make_diagnostic_set(db, exam, owner, topics)  # stems «Placeholder <key> #n», options 3 / 4
    return owner, admin, exam, lesson


def _quiz(db, course, owner, stems, *, publish=True, placement="lesson", data=None):
    bank = make_bank(db, course, owner, title="Lesson checks")
    qs = [make_question(db, bank, owner, language="ru", stem=s, **({"data": data} if data else {})) for s in stems]
    a = make_assessment(db, course, owner, title={"ru": "Проверка урока"}, placement=placement, languages=["ru"],
                        sections=[{}], items=qs)
    if publish:
        make_assessment_version(db, a, owner)
    return a


def _coverage(client, owner, exam):
    r = client.get(f"/api/v1/courses/{exam.id}/plan-coverage", headers=auth(owner))
    assert r.status_code == 200, r.text
    return r.json()


def _no_leak(client, admin, exam):
    r = client.get(GATE, headers=auth(admin))
    assert r.status_code == 200, r.text
    row = next(c for c in r.json()["courses"] if c["course_id"] == str(exam.id))
    return next(c for c in row["checks"] if c["key"] == "no_leak"), row


def test_a_published_lesson_quiz_with_diagnostic_items_is_a_leak(db, client):
    owner, admin, exam, lesson = _world(db)
    quiz = _quiz(db, lesson, owner, ["  placeholder MATH_1.t1   #1 ", "Placeholder grammar.t1 #2", "Своё задание"])
    module = make_module(db, lesson, owner, title={"ru": "Урок"})
    make_item(db, module, db.get(Assignment, assignment_id_for(quiz.id)))
    cov = _coverage(client, owner, exam)
    assert cov["leaked_items"] == 2
    assert cov["leaked_assessments"] == [{"assessment_id": str(quiz.id), "title": {"ru": "Проверка урока"}, "count": 2}]
    check, row = _no_leak(client, admin, exam)
    assert not check["ok"] and check["counts"] == {"leaked_items": 2, "assessments": 1} and not row["ready"]
    assert [c["key"] for c in row["checks"]] == ["coverage", "no_leak", "videos", "mock", "owner_phone"]
    assert row["leaked_assessments"][0]["assessment_id"] == str(quiz.id)
    assert "Placeholder" not in str(cov) and "Своё" not in str(row)  # ids and titles only

    # the module unpublished: students can't reach the quiz
    module.published = False
    db.commit()
    assert _coverage(client, owner, exam)["leaked_items"] == 0
    module.published = True
    db.commit()
    assert _coverage(client, owner, exam)["leaked_items"] == 2
    # the quiz unpublished
    quiz.status = "draft"
    quiz.published_version_id = None
    db.commit()
    cov = _coverage(client, owner, exam)
    assert cov["leaked_items"] == 0 and cov["leaked_assessments"] == []
    check, _ = _no_leak(client, admin, exam)
    assert check["ok"]


def test_a_published_test_outside_any_module_counts_and_options_matter(db, client):
    owner, admin, exam, lesson = _world(db)
    _quiz(db, exam, owner, ["Placeholder reading.t1 #1"], placement="tests")
    other = {"choices": [{"id": "A", "text": "7"}, {"id": "B", "text": "8"}], "correct": "A"}
    _quiz(db, lesson, owner, ["Placeholder reading.t1 #2"], data=other)  # same stem, other options: no leak
    cov = _coverage(client, owner, exam)
    assert cov["leaked_items"] == 1 and len(cov["leaked_assessments"]) == 1


def test_drafts_and_other_exams_never_count(db, client):
    owner, admin, exam, lesson = _world(db)
    _quiz(db, lesson, owner, ["Placeholder math_1.t1 #1"], publish=False)
    other_exam = _exam(db, owner)
    other_lesson = make_course(db, owner, status="published", default_language="ru", languages=["ru"],
                               exam_course_id=other_exam.id)
    _quiz(db, other_exam, owner, ["Placeholder math_1.t1 #1"], placement="tests")
    _quiz(db, other_lesson, owner, ["Placeholder math_1.t1 #2"])
    cov = _coverage(client, owner, exam)
    assert cov["leaked_items"] == 0 and cov["leaked_assessments"] == []
    check, _ = _no_leak(client, admin, exam)
    assert check["ok"] and check["counts"]["leaked_items"] == 0
    # a deleted quiz never counts either
    leaked = _quiz(db, lesson, owner, ["Placeholder math_2.t1 #1"])
    assert _coverage(client, owner, exam)["leaked_items"] == 1
    from app.lms.core.models import utcnow
    db.get(Assessment, leaked.id).deleted_at = utcnow()
    db.commit()
    assert _coverage(client, owner, exam)["leaked_items"] == 0
