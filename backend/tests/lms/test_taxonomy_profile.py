"""G1 «exam profile in code» (docs/phases/COURSE_GENERALITY_AUDIT.md 4.2, 4.4, 5 tests 2 and 3).

The ORT profile is today's constants, nothing new: the parts are `ORT_MAIN_SECTIONS` in order, the subjects and title
words are the old `modules/ids.py` values, the mock is `ort_main`, and `part_of_answer` maps every answer exactly as the
exam space's old `part_of` did. The resolver: an ORT template course and a lesson course linked to it resolve to the
ORT profile; a teacher course, a lesson course linked to a general course and an unlinked lesson course to none.
`CourseOut.profile` carries the compact shape (null without a profile)."""
from __future__ import annotations

import itertools

import pytest
from fastapi.testclient import TestClient

from app.lms.assessments.rules import ORT_MAIN_SECTIONS
from app.lms.courses.models import Course
from app.lms.modules import ids
from app.lms.taxonomy import profile_for
from app.lms.taxonomy.profiles import PROFILES, get
from app.lms.taxonomy.profiles.ort import ORT_PROFILE
from app.lms.taxonomy.schemas import profile_out
from app.lms.templates.general import GENERAL
from app.lms.templates.ort import ORT
from app.main import app
from tests.lms.factories import auth, enroll, make_course, make_user
from tests.lms.modules_support import link_to_ort_exam
from tests.lms.s3_support import clean_rate_limits, db  # noqa: F401

# The pre-G1 constants, copied verbatim (exam_prep/space_schemas.PART_KEYS, modules/ids.MODULE_SUBJECTS and
# SUBJECT_FALLBACK_WORDS, exam_prep/space.MOCK_PRESET)
OLD_PART_KEYS = ("math_1", "math_2", "analogies", "reading", "grammar")
OLD_SUBJECTS = ("math", "analogies", "reading", "grammar", "general")
OLD_TITLE_WORDS = {
    "математика": "math", "math": "math", "mathematics": "math",
    "аналогии": "analogies", "аналогиялар": "analogies", "analogies": "analogies",
    "чтение": "reading", "окуу": "reading", "reading": "reading",
    "грамматика": "grammar", "grammar": "grammar",
}


def old_part_of(section, module_subject, qtype):
    """exam_prep/space.part_of before G1."""
    if section in OLD_PART_KEYS:
        return section
    if module_subject == "math":
        return "math_1" if qtype == "comparison" else "math_2"
    return module_subject if module_subject in OLD_PART_KEYS else None


@pytest.fixture
def client():
    return TestClient(app)


# ------------------------------------------------------------------ the ORT profile = today's constants

def test_ort_profile_is_the_old_constants():
    assert ORT_PROFILE.key == "ort" and PROFILES == {"ort": ORT_PROFILE} and get("ort") is ORT_PROFILE
    assert get(None) is None and get("nct") is None
    assert ORT_PROFILE.part_keys == OLD_PART_KEYS == tuple(k for k, _ in ORT_MAIN_SECTIONS)
    assert ORT_PROFILE.subject_keys == OLD_SUBJECTS == ids.MODULE_SUBJECTS
    assert ORT_PROFILE.neutral_subject == "general"
    assert ORT_PROFILE.legacy_title_words == OLD_TITLE_WORDS
    assert ORT_PROFILE.mock_preset == ORT_PROFILE.scale_preset == "ort_main"
    assert ORT_PROFILE.diagnostic is not None  # D1: the diagnostic spec (tests/lms/test_diagnostic_d1.py)
    # the template reads the profile: the same values as before
    assert ORT.profile is ORT_PROFILE and GENERAL.profile is None
    assert ORT.exam_prep_preset == "ort_main" and ORT.exam_prep_sections == OLD_PART_KEYS
    assert [p.label_key for p in ORT_PROFILE.parts] == [f"sections.{k}" for k in OLD_PART_KEYS]
    assert [p.short_key for p in ORT_PROFILE.parts] == [f"exam.parts.{k}" for k in OLD_PART_KEYS]
    assert [s.label_key for s in ORT_PROFILE.subjects] == [f"modules.plan.subject.{k}" for k in OLD_SUBJECTS]
    # icons: names from the one name -> icon map (calculator, link, book, pencil, light bulb)
    assert [s.icon for s in ORT_PROFILE.subjects] == ["calculator", "link", "book", "pencil", "lightbulb"]


def test_part_of_answer_equals_the_old_part_of():
    sections = [None, "", "Органика", "algebra", "advanced_math", *OLD_PART_KEYS, *OLD_SUBJECTS]
    subjects = [None, "chemistry", "math_1", *OLD_SUBJECTS]
    qtypes = [None, "comparison", "single_choice", "multiple_answers"]
    for section, subject, qtype in itertools.product(sections, subjects, qtypes):
        if subject == "math_1":  # never a stored subject (CHECK); the old helper passed it through
            continue
        assert ORT_PROFILE.part_of_answer(section, subject, qtype) == old_part_of(section, subject, qtype), (
            section, subject, qtype)


def test_parts_of_subject():
    assert ORT_PROFILE.parts_of_subject("math") == ("math_1", "math_2")
    assert ORT_PROFILE.parts_of_subject("reading") == ("reading",)
    assert ORT_PROFILE.parts_of_subject("general") == ()
    assert ORT_PROFILE.parts_of_subject("chemistry") == () and ORT_PROFILE.parts_of_subject(None) == ()


def test_profile_out_is_compact():
    out = profile_out(ORT_PROFILE).model_dump()
    assert set(out) == {"key", "parts", "subjects", "neutral_subject"}
    assert out["parts"][0] == {"key": "math_1", "label_key": "sections.math_1", "short_key": "exam.parts.math_1",
                               "icon": "calculator"}
    assert out["subjects"][0] == {"key": "math", "label_key": "modules.plan.subject.math", "icon": "calculator",
                                  "parts": ["math_1", "math_2"]}
    assert out["subjects"][-1]["parts"] == [] and out["neutral_subject"] == "general"
    assert profile_out(None) is None


# ------------------------------------------------------------------ resolver

def test_resolver_cases(db):
    teacher = make_user(db, teacher_status="approved")
    exam = make_course(db, teacher, status="published", template_key="ort", template_version=1, template_locked=True,
                       template_settings={"language": "en"})
    general = make_course(db, teacher, status="published")
    lesson = make_course(db, teacher, status="published", exam_course_id=exam.id)
    to_general = make_course(db, teacher, status="published", exam_course_id=general.id)
    unknown = make_course(db, teacher, status="published", template_key="retired", template_version=1)
    assert profile_for(db, exam) is ORT_PROFILE
    assert profile_for(db, lesson) is ORT_PROFILE
    assert profile_for(db, general) is None
    assert profile_for(db, to_general) is None  # linked to a course without a profile
    assert profile_for(db, unknown) is None      # an unknown stored template key reads as general
    assert profile_for(db, None) is None
    assert profile_for(None, lesson) is None     # no session: no lookup
    db.get(Course, lesson.id).exam_course_id = None
    db.commit()
    assert profile_for(db, db.get(Course, lesson.id)) is None


def test_course_out_profile(db, client):
    teacher = make_user(db, teacher_status="approved")
    student = make_user(db)
    general = make_course(db, teacher, status="published")
    enroll(db, general, student)
    lesson = make_course(db, teacher, status="published")
    enroll(db, lesson, student)
    exam = link_to_ort_exam(db, lesson, teacher)
    r = client.get(f"/api/v1/courses/{general.id}", headers=auth(student))
    assert r.status_code == 200 and r.json()["profile"] is None
    for cid, who in ((lesson.id, student), (exam.id, teacher)):
        r = client.get(f"/api/v1/courses/{cid}", headers=auth(who))
        assert r.status_code == 200, r.text
        profile = r.json()["profile"]
        assert profile["key"] == "ort" and [p["key"] for p in profile["parts"]] == list(OLD_PART_KEYS)
        assert [s["key"] for s in profile["subjects"]] == list(OLD_SUBJECTS)
    # unlinked: no profile
    db.get(Course, lesson.id).exam_course_id = None
    db.commit()
    assert client.get(f"/api/v1/courses/{lesson.id}", headers=auth(student)).json()["profile"] is None
