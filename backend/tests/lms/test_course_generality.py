"""G0 «stop the leak» (docs/phases/COURSE_GENERALITY_AUDIT.md 5 test 1 (partial) and 3 (partial), 6).

A general teacher course (no template, not linked to an exam) gets no ORT lesson subjects: the student outline has
`subject: null` everywhere (no title guess, a stored legacy value is not shown), a subject write is 422
`subject_not_available`, and the student's mistakes, saved questions and analytics carry the teacher's own section
names as raw keys. An ORT lesson course (linked to an ORT exam) keeps today's behaviour, title guess included; after
unlinking it reads as a general course."""
from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.lms.attempts import grading
from app.lms.attempts.models import AttemptItem
from app.lms.core import clock
from app.lms.courses.models import Course
from app.lms.modules.models import CourseModule
from app.main import app
from tests.lms.factories import auth
from tests.lms.grading_support import CORRECT, grading_plan, make_world, new_attempt  # noqa: F401
from tests.lms.modules_support import link_to_ort_exam, make_item, make_module, make_page
from tests.lms.s3_support import clean_rate_limits, db  # noqa: F401

pytestmark = pytest.mark.usefixtures("grading_plan")

T0 = clock.now() - timedelta(days=1)
WRONG = {"sc": {"choice_id": "A"}, "num": {"value": "1"}}
SECTIONS = {"sc": "Органика", "ma": "Органика", "tf": "Неорганика", "cmp": "Неорганика", "num": "Органика",
            "st": "Неорганика", "es": "Неорганика"}
# The ORT part and subject keys (COURSE_GENERALITY_AUDIT 5): none of them may appear in a general course's payloads.
ORT_KEYS = {"math_1", "math_2", "analogies", "reading", "grammar", "math", "general", "ort_main"}
TITLES = [{"en": "Reading list: Tolstoy"}, {"en": "Math warm-up for chemists"}, {"en": "Grammar of chemical names"}]


@pytest.fixture
def client():
    return TestClient(app)


def _values(obj):
    """Every string value of a JSON payload (keys of `by_section` dicts too)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _values(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _values(v)
    elif isinstance(obj, str):
        yield obj


def _submit(db, w, responses, minutes):
    att = new_attempt(db, w, responses=responses, attempt_no=minutes)
    stamped = [k + 1 for k, name in enumerate(w.questions) if name in responses]
    db.query(AttemptItem).filter(AttemptItem.attempt_id == att.id, AttemptItem.position.in_(stamped)).update(
        {"answered_at": T0 + timedelta(minutes=minutes) - timedelta(seconds=30), "flagged": True},
        synchronize_session=False)
    db.commit()
    grading.finalize(db, att.id, reason="manual", now=T0 + timedelta(minutes=minutes))
    db.commit()
    return att


def _general_world(db):
    w = make_world(db)
    for name, q in w.questions.items():
        q.section = SECTIONS[name]
        q.topic = "Алканы"
    db.commit()
    return w


def test_general_course_has_no_ort_subjects_and_raw_sections(db, client):
    w = _general_world(db)
    course = db.get(Course, w.course.id)
    assert course.template_key is None and course.exam_course_id is None
    base = f"/api/v1/courses/{w.course.id}"
    # teacher: modules through the API; a subject write is refused, null is fine
    mids = []
    for title in TITLES:
        r = client.post(f"{base}/modules", headers=auth(w.teacher), json={"title": title, "published": True})
        assert r.status_code == 201, r.text
        mids.append(r.json()["id"])
    r = client.post(f"{base}/modules", headers=auth(w.teacher), json={"title": {"en": "x"}, "subject": "math"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "subject_not_available"
    r = client.patch(f"{base}/modules/{mids[0]}", headers=auth(w.teacher), json={"subject": "analogies"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "subject_not_available"
    r = client.patch(f"{base}/modules/{mids[0]}", headers=auth(w.teacher), json={"subject": None})
    assert r.status_code == 200 and r.json()["subject"] is None
    # a legacy stored subject (written before G0; no data change) is neither refused on resend nor shown
    legacy = make_module(db, w.course, w.teacher, title={"en": "04. Organic chemistry"}, subject="reading")
    r = client.patch(f"{base}/modules/{legacy.id}", headers=auth(w.teacher),
                     json={"subject": "reading", "title": {"en": "04. Organic chemistry"}})
    assert r.status_code == 200 and r.json()["subject"] == "reading"
    page = make_page(db, w.course, w.teacher, title="Alkanes")
    make_item(db, db.get(CourseModule, uuid.UUID(mids[1])), page)

    # student: the plan has no subject anywhere (no title guess)
    outline = client.get(f"{base}/modules", headers=auth(w.student))
    assert outline.status_code == 200, outline.text
    mods = outline.json()["modules"]
    assert len(mods) == 4
    assert all(m["subject"] is None and m["subject_source"] is None for m in mods)
    assert [m["title"]["en"] for m in mods[:3]] == [t["en"] for t in TITLES]

    # mistakes, saved, progress and activity carry the teacher's sections as raw keys
    _submit(db, w, {**WRONG, "st": CORRECT["st"]}, 1)
    mistakes = client.get(f"{base}/my/mistakes", headers=auth(w.student)).json()
    assert {m["section"] for m in mistakes["items"]} == {"Органика"}
    saved = client.get(f"{base}/my/saved", headers=auth(w.student)).json()
    assert {s["section"] for s in saved["items"]} == {"Органика", "Неорганика"}
    progress = client.get(f"{base}/my/progress", headers=auth(w.student)).json()
    assert {s["section"] for s in progress["by_section"]} == {"Органика", "Неорганика"}
    assert {t["topic"] for t in progress["by_topic"]} == {"Алканы"}
    activity = client.get(f"{base}/my/activity", headers=auth(w.student)).json()
    assert set().union(*(d["by_section"] for d in activity["days"])) <= {"Органика", "Неорганика"}

    # no ORT part or subject key leaks into any of these payloads
    for payload in (outline.json(), mistakes, saved, progress, activity):
        assert not (set(_values(payload)) & ORT_KEYS)


def test_ort_lesson_course_keeps_subjects_and_title_guess(db, client):
    w = make_world(db)
    exam = link_to_ort_exam(db, w.course, w.teacher)
    base = f"/api/v1/courses/{w.course.id}"
    guessed = make_module(db, w.course, w.teacher, title={"en": "Math warm-up"})
    general = make_module(db, w.course, w.teacher, title={"en": "How the exam works"})
    r = client.patch(f"{base}/modules/{general.id}", headers=auth(w.teacher), json={"subject": "analogies"})
    assert r.status_code == 200 and r.json()["subject"] == "analogies"
    r = client.patch(f"{base}/modules/{general.id}", headers=auth(w.teacher), json={"subject": None})
    assert r.status_code == 200
    mods = {m["id"]: m for m in client.get(f"{base}/modules", headers=auth(w.student)).json()["modules"]}
    assert (mods[str(guessed.id)]["subject"], mods[str(guessed.id)]["subject_source"]) == ("math", "title")
    assert (mods[str(general.id)]["subject"], mods[str(general.id)]["subject_source"]) == ("general", "title")
    # the ORT exam course itself (template) keeps subjects too
    r = client.post(f"/api/v1/courses/{exam.id}/modules", headers=auth(w.teacher),
                    json={"title": {"en": "Reading"}, "subject": "reading"})
    assert r.status_code == 201 and r.json()["subject"] == "reading", r.text
    # unlinked: a general course again (no guess, a stored subject reads as null)
    db.get(Course, w.course.id).exam_course_id = None
    db.commit()
    mods = client.get(f"{base}/modules", headers=auth(w.student)).json()["modules"]
    assert all(m["subject"] is None for m in mods)
    r = client.patch(f"{base}/modules/{guessed.id}", headers=auth(w.teacher), json={"subject": "math"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "subject_not_available"
