"""ORT subject tests, slice S2 (docs/designs/ort-subject-tests.md 3.1, 3.2, 3.4, 3.7; owner answers 2026-12-17).

The `ort_subject` template and its per-course profile, the course creation settings, the `subject_mismatch` and
preset / import guards, the 13 seeded subject courses, a subject course in the hub, «Сегодня», Тесты and Прогресс,
the catalog, and the rule that no backend code compares a template key with "ort" outside the registry."""
from __future__ import annotations

import re
import uuid
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import select

from app.lms.assessments.rules import ORT_SUBJECT_KEYS
from app.lms.core import clock
from app.lms.core.models import utcnow
from app.lms.courses.models import Course
from app.lms.enrollments.models import Enrollment
from app.lms.grading.seeds import ORT_SUBJECT_V1_ID
from app.lms.modules import ids as module_ids
from app.lms.organizations.bootstrap import ensure_organizations
from app.lms.organizations.defaults import ensure_platform_org
from app.lms.organizations.ids import platform_org_id
from app.lms.organizations.models import OrganizationTemplateGrant
from app.lms.ort.seed import (DEMO_TEACHER_ID, SUBJECT_COURSES, course_id_for, ensure_ort_courses,
                              ensure_ort_subject_courses, subject_course_id_for)
from app.lms.taxonomy import profile_for
from app.lms.taxonomy.profiles import PROFILES
from app.lms.taxonomy.profiles.ort_subject import ORT_SUBJECT_PROFILES
from app.lms.templates import base, registry
from app.lms.templates.ort import ORT
from app.lms.templates.ort_subject import ORT_SUBJECT, course_subject_for
from tests.lms.factories import enroll, make_attempt_section, make_course, make_user
from tests.lms.gradebook_support import graded_assessment, grade_row, no_scored_hooks  # noqa: F401
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401
from tests.lms.test_import_api import imp, zbytes

pytestmark = pytest.mark.usefixtures("no_scored_hooks")

APP = Path(__file__).resolve().parents[2] / "app"


def err(res):
    return res.json()["error"]["code"]


def subject_course(db, owner, subject_key="chemistry", lang="ru", **kw):
    ensure_platform_org(db.connection())
    db.commit()
    kw.setdefault("status", "published")
    return make_course(
        db, owner, title={lang: f"ОРТ: {subject_key}"}, languages=[lang], default_language=lang,
        visibility="catalog", enrollment_mode="open", organization_id=platform_org_id(), template_key="ort_subject",
        template_version=1, template_locked=True, template_settings={"language": lang, "subject_key": subject_key},
        exam_family="ort", subject=course_subject_for(subject_key, lang), published_at=utcnow(), listing="listed",
        **kw)


# =========================================================================== template and profiles

def test_ort_subject_template():
    t = registry.get("ort_subject")
    assert t is ORT_SUBJECT and (t.key, t.version, t.title_key) == ("ort_subject", 1, "templates.ort_subject.title")
    assert t.assessment_presets == ("none", "ort_subject") and t.importer_profiles == ("subject",)
    assert t.section_keys == ORT_SUBJECT_KEYS and t.scheme_version_by_preset == {"ort_subject": ORT_SUBJECT_V1_ID}
    assert (t.result_view, t.passage_display, t.student_layout, t.exam_prep_preset) == (
        "ort", "numbered", "exam_prep", "ort_subject")
    assert t.lock_scope == base.ALL_LOCK_FIELDS and t.refused_question_types == ORT.refused_question_types
    assert t.profile is None and t.exam_family == ORT.exam_family == "ort"
    assert not t.allows_preset("ort_main") and t.allows_preset("ort_subject")
    # the profile is per course (its subject); a course without a valid subject key has none
    c = type("C", (), {"template_key": "ort_subject", "template_settings": {"subject_key": "english"}})()
    assert t.profile_of(c) is ORT_SUBJECT_PROFILES["english"] and profile_for(None, c) is ORT_SUBJECT_PROFILES["english"]
    c.template_settings = {"subject_key": "math_1"}
    assert t.profile_of(c) is None
    # the registry knows the family
    assert registry.is_ort_template("ort") and registry.is_ort_template("ort_subject")
    assert not registry.is_ort_template(None) and not registry.is_ort_template("retired")
    assert registry.ort_template_keys() == ("ort", "ort_subject")
    assert registry.is_ort_course(c) and not registry.is_ort_course(type("G", (), {"template_key": None})())


def test_subject_profiles():
    assert set(ORT_SUBJECT_PROFILES) == set(ORT_SUBJECT_KEYS)
    for k, p in ORT_SUBJECT_PROFILES.items():
        assert p.key == f"ort_subject:{k}" and PROFILES[p.key] is p
        assert p.part_keys == (k,) and p.parts[0].label_key == p.parts[0].short_key == f"sections.{k}"
        assert (p.subjects, p.neutral_subject, p.diagnostic) == ((), None, None)
        assert p.mock_preset == p.scale_preset == "ort_subject" and p.passage_display == "numbered"
        assert p.mock_label_key == "exam.mock.subjectTitle"
    assert PROFILES["ort"].mock_label_key is None  # the main ORT mock keeps its label
    assert module_ids.MODULE_SUBJECTS == ("math", "analogies", "reading", "grammar", "general")  # unchanged
    assert course_subject_for("advanced_math", "ky") == "math" and course_subject_for("native_language", "ru") == \
        "russian" and course_subject_for("native_language", "ky") == "kyrgyz"


def test_no_hard_coded_ort_template_checks():
    """Design 3.7: a new ORT-family template must not silently miss a check; the registry decides (`is_ort_course`).
    `importer_profile == "ort"` (exam template specs) is another field, not a template key."""
    pattern = re.compile(r"""[=!]=\s*["']ort["']|["']ort["']\s*[=!]=""")
    allowed = {("lms/exam_templates/spec.py", 'spec_dict.get("importer_profile") == "ort"')}
    found = []
    for path in APP.rglob("*.py"):
        rel = path.relative_to(APP).as_posix()
        if rel == "lms/templates/registry.py":
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if pattern.search(line) and not any(rel == f and s in line for f, s in allowed):
                found.append(f"{rel}:{n}: {line.strip()}")
    assert found == [], "use app.lms.templates.registry.is_ort_course / is_ort_template:\n" + "\n".join(found)


# =========================================================================== course creation and guards

async def test_create_subject_course_settings_and_family(db, api):
    admin = make_user(db, platform_admin=True, teacher_status="approved")
    ensure_organizations(db)
    keys = set(db.execute(select(OrganizationTemplateGrant.template_key).where(
        OrganizationTemplateGrant.organization_id == platform_org_id())).scalars())
    assert keys == {"ort", "ort_subject"}
    ensure_organizations(db)  # idempotent
    assert db.query(OrganizationTemplateGrant).filter_by(organization_id=platform_org_id()).count() == 2
    body = {"title": {"ru": "ОРТ: Химия"}, "languages": ["ru"], "default_language": "ru",
            "organization_id": str(platform_org_id()), "template_key": "ort_subject"}
    for extra in ({}, {"subject_key": "math_1"}, {"subject_key": "nope"}):
        r = await api.call(admin, "POST", "/courses", json={**body, **extra})
        assert r.status_code == 422 and err(r) == "subject_key_required", r.text
    r = await api.call(admin, "POST", "/courses", json={**body, "subject_key": "native_language"})
    assert r.status_code == 201, r.text
    out = r.json()
    assert (out["exam_family"], out["subject"]) == ("ort", "russian")
    assert out["template"]["key"] == "ort_subject" and out["template"]["family"] == "ort"
    assert out["template"]["subject_key"] == "native_language"
    assert out["template"]["section_keys"] == ["native_language"]  # the course's one subject (design 3.6)
    assert out["profile"]["key"] == "ort_subject:native_language"
    assert out["profile"]["mock_label_key"] == "exam.mock.subjectTitle"
    c = db.get(Course, uuid.UUID(out["id"]))
    assert c.template_settings == {"language": "ru", "subject_key": "native_language"} and c.template_locked
    # the main ORT template keeps its settings; GET /courses/templates names the family
    r = await api.call(admin, "POST", "/courses", json={**body, "template_key": "ort", "subject_key": "chemistry"})
    assert r.status_code == 201 and db.get(Course, uuid.UUID(r.json()["id"])).template_settings == {"language": "ru"}
    r = await api.call(admin, "GET", "/courses/templates", params={"organization_id": str(platform_org_id())})
    assert r.json() == [{"key": "ort", "title_key": "templates.ort.title", "family": "ort"},
                        {"key": "ort_subject", "title_key": "templates.ort_subject.title", "family": "ort"}]


async def test_subject_course_guards(db, api):
    t = make_user(db, teacher_status="approved")
    c = subject_course(db, t, "chemistry")
    cid = str(c.id)
    url = f"/courses/{cid}/assessments"
    r = await api.call(t, "POST", url, json={"title": {"ru": "x"}, "preset": "ort_main", "languages": ["ru"]})
    assert r.status_code == 422 and err(r) == "preset_not_available", r.text
    r = await api.call(t, "POST", url, json={"title": {"ru": "x"}, "preset": "ort_subject", "subject_key": "biology",
                                            "languages": ["ru"]})
    assert r.status_code == 422 and err(r) == "subject_mismatch", r.text
    r = await api.call(t, "POST", url, json={"title": {"ru": "Химия: предметный тест №1"}, "preset": "ort_subject",
                                            "subject_key": "chemistry", "languages": ["ru"]})
    assert r.status_code == 201, r.text
    assert [s["key"] for s in r.json()["sections"]] == ["chemistry"]
    assert r.json()["grading_scheme_version_id"] == str(ORT_SUBJECT_V1_ID)
    free = await api.call(t, "POST", url, json={"title": {"ru": "Свободный"}, "languages": ["ru"]})
    assert free.status_code == 201 and free.json()["preset"] == "none"
    # the quiz assignment path refuses another subject too
    r = await api.call(t, "POST", f"/courses/{cid}/assignments", json={
        "title": {"ru": "x"}, "kind": "quiz", "quiz": {"preset": "ort_subject", "subject_key": "history",
                                                       "languages": ["ru"]}})
    assert r.status_code == 422 and err(r) == "subject_mismatch", r.text
    # a hand-in assignment is refused in an ORT-family course (`is_ort_course`)
    r = await api.call(t, "POST", f"/courses/{cid}/assignments", json={
        "title": {"ru": "x"}, "kind": "text", "points_possible": 10})
    assert r.status_code == 409 and err(r) == "template_locked", r.text
    # imports: the `subject` profile only
    for exam_type in ("full_main", "practice_bank"):
        res = await imp(t, cid, zbytes(), commit=False, exam_type=exam_type)
        assert res.status_code == 422 and err(res) == "import_profile_not_available", res.text
    assert (await imp(t, cid, zbytes(), commit=False, exam_type="subject")).status_code == 200


# =========================================================================== seed

def test_seed_creates_the_13_subject_courses_idempotently(db):
    admin = make_user(db, platform_admin=True, teacher_status="approved")
    rep = ensure_ort_subject_courses(db)
    assert rep.errors == [] and len(rep.courses_created) == 13 and rep.admins_enrolled >= 13
    db.expire_all()
    rows = {(lang, subject): (key, title) for lang, subject, key, title in SUBJECT_COURSES}
    assert len(rows) == 13 and ("ky", "english") not in rows
    assert rows[("ky", "kyrgyz")] == ("native_language", "ЖРТ: Кыргыз тили (адабият жана мамлекеттик тил)")
    for (lang, subject), (key, title) in rows.items():
        c = db.get(Course, subject_course_id_for(lang, subject))
        assert c.title == {"en": title, "ky": title, "ru": title}
        assert (c.status, c.visibility, c.enrollment_mode, c.listing) == ("draft", "catalog", "open", "listed")
        assert (c.languages, c.default_language, c.owner_id) == ([lang], lang, DEMO_TEACHER_ID)
        assert (c.template_key, c.template_version, c.template_locked) == ("ort_subject", 1, True)
        assert c.template_settings == {"language": lang, "subject_key": key}
        assert (c.exam_family, c.subject, c.organization_id) == ("ort", subject, platform_org_id())
        assert key in ORT_SUBJECT_KEYS and course_subject_for(key, lang) == subject
        roles = {e.user_id: e.role for e in db.scalars(select(Enrollment).where(Enrollment.course_id == c.id))}
        assert roles[DEMO_TEACHER_ID] == roles[admin.id] == "teacher" and set(roles.values()) == {"teacher"}
    assert {lang for lang, *_ in SUBJECT_COURSES} == {"ru", "ky"}
    assert [t for lang, _s, _k, t in SUBJECT_COURSES if lang == "ru"] == [
        "ОРТ: Математика", "ОРТ: Физика", "ОРТ: Химия", "ОРТ: Биология", "ОРТ: История", "ОРТ: Английский язык",
        "ОРТ: Русский язык"]
    # an edited title (and a published status) stays: the seed never rewrites an existing row
    c = db.get(Course, subject_course_id_for("ru", "math"))
    c.title, c.status = {"ru": "ОРТ: Математика (предметный)"}, "published"
    db.commit()
    again = ensure_ort_subject_courses(db)
    assert again.errors == [] and again.courses_created == [] and again.admins_enrolled == 0
    db.expire_all()
    c = db.get(Course, subject_course_id_for("ru", "math"))
    assert c.title == {"ru": "ОРТ: Математика (предметный)"} and c.status == "published"
    assert db.query(Course).filter(Course.template_key == "ort_subject").count() == 13


def test_seed_does_not_touch_the_main_ort_courses(db):
    ensure_ort_courses(db, samples=False)
    before = {lang: dict(db.get(Course, course_id_for(lang)).title) for lang in ("ky", "ru")}
    ensure_ort_subject_courses(db)
    db.expire_all()
    for lang in ("ky", "ru"):
        c = db.get(Course, course_id_for(lang))
        assert (c.template_key, c.title, c.subject) == ("ort", before[lang], None)


# =========================================================================== student surfaces

class W:
    pass


async def world(db, api, subject_key="chemistry"):
    w = W()
    w.admin = make_user(db, platform_admin=True, teacher_status="approved")
    w.exam = subject_course(db, w.admin, subject_key)
    w.s = make_user(db, display_name="Student")
    r = await api.call(w.s, "POST", f"/courses/{w.exam.id}/join")
    assert r.status_code == 200, r.text
    w.enr = db.execute(select(Enrollment).where(Enrollment.course_id == w.exam.id,
                                                Enrollment.user_id == w.s.id)).scalar_one()
    w.key = subject_key
    return w


def subject_test(db, w, title, **kw):
    kw.setdefault("allowed_attempts", -1)
    return graded_assessment(db, w.exam, w.admin, points=40, scheme_version_id=ORT_SUBJECT_V1_ID,
                             preset="ort_subject", title={"ru": title}, **kw)


def subject_result(db, w, a, v, value, *, attempt_no=1, days_ago=1):
    att, _sub = grade_row(db, a, v, w.enr, w.s, 30, display_value=Decimal(str(value)),
                          scheme_version_id=ORT_SUBJECT_V1_ID, attempt_no=attempt_no,
                          submitted_at=clock.now() - timedelta(days=days_ago))
    att.result = {"sections": [{"pos": 1, "key": w.key, "raw": "30", "possible": "40", "answered": 40,
                                "correct": 30}], "pending_review": 0}
    db.commit()
    make_attempt_section(db, att, 1, closed_at=clock.now(), close_reason="submit")
    return att


async def get(api, user, path):
    r = await api.call(user, "GET", path)
    assert r.status_code == 200, r.text
    return r.json()


async def test_subject_course_space_hub_tests_and_progress(db, api):
    w = await world(db, api)
    first, v1 = subject_test(db, w, "Химия: предметный тест №1")
    second, _v2 = subject_test(db, w, "Химия: предметный тест №2")
    other, _ = graded_assessment(db, w.exam, w.admin, points=5, preset="none", title={"ru": "Свободный"})
    subject_result(db, w, first, v1, 112)
    # «Сегодня»: one part (the subject), the mock card = the next subject test, a forecast on 60-150, no plan
    space = await get(api, w.s, f"/courses/{w.exam.id}/space")
    assert [p["key"] for p in space["parts"]] == ["chemistry"]
    assert space["mock"]["assessment_id"] == str(second.id) and space["mock"]["status"] == "not_started"
    assert space["next"]["kind"] == "mock" and space["next"]["assessment_id"] == str(second.id)
    assert space["forecast"]["based_on"] == 1 and 60 <= space["forecast"]["low"] <= space["forecast"]["high"] <= 150
    assert space.get("plan") is None
    # the hub card: one icon, the last result on 150, «Далее» = the untaken subject test
    hub = await get(api, w.s, "/me/home")
    card = next(e for e in hub["exams"] if e["exam_course_id"] == str(w.exam.id))
    assert card["part_icons"] == ["science"]
    assert Decimal(card["last_mock"]["value"]) == 112 and Decimal(card["last_mock"]["max_value"]) == 150
    assert card["next"]["kind"] == "mock" and card["next"]["assessment_id"] == str(second.id)
    course_card = next(c for c in hub["courses"] if c["id"] == str(w.exam.id))
    assert (course_card["exam_family"], course_card["subject"], course_card["template_key"]) == (
        "ort", "chemistry", "ort_subject")
    # Тесты: the subject tests only (the free test is not a mock); the page's bars = the subject
    lib = await get(api, w.s, f"/courses/{w.exam.id}/exam-prep/library")
    assert {x["id"] for x in lib["items"]} == {str(first.id), str(second.id)} and str(other.id) not in str(lib)
    page = await get(api, w.s, f"/courses/{w.exam.id}/exam-prep")
    assert [b["key"] for b in page["sections"]] == ["chemistry"]
    assert (Decimal(page["goal"]["scale_min"]), Decimal(page["goal"]["scale_max"])) == (60, 150)
    # Прогресс: history, goal and forecast on 60-150
    r = await api.call(w.s, "PUT", f"/courses/{w.exam.id}/exam-prep/goal", json={"target_score": 200})
    assert r.status_code == 422 and err(r) == "goal_out_of_range", r.text
    r = await api.call(w.s, "PUT", f"/courses/{w.exam.id}/exam-prep/goal", json={"target_score": 140})
    assert r.status_code == 200, r.text
    prog = await get(api, w.s, f"/courses/{w.exam.id}/progress")
    assert [p["key"] for p in prog["parts"]] == ["chemistry"]
    assert [Decimal(h["value"]) for h in prog["history"]] == [112]
    assert prog["goal"] == {**prog["goal"], "target_score": 140}
    assert (Decimal(prog["goal"]["scale_min"]), Decimal(prog["goal"]["scale_max"])) == (60, 150)
    assert prog["forecast"] == space["forecast"]


async def test_main_ort_and_subject_course_stay_apart(db, api):
    """A student of both: the main course's mock card never offers a subject test and vice versa."""
    w = await world(db, api, "advanced_math")
    main = make_course(db, w.admin, title={"ru": "ОРТ"}, languages=["ru"], default_language="ru", status="published",
                       visibility="catalog", enrollment_mode="open", organization_id=platform_org_id(),
                       template_key="ort", template_version=1, template_locked=True, exam_family="ort",
                       template_settings={"language": "ru"}, published_at=utcnow(), listing="listed")
    enroll(db, main, w.s, "student")
    subj, _ = subject_test(db, w, "Математика: предметный тест №1")
    space = await get(api, w.s, f"/courses/{main.id}/space")
    assert space["mock"]["status"] == "none" and len(space["parts"]) == 5
    space = await get(api, w.s, f"/courses/{w.exam.id}/space")
    assert space["mock"]["assessment_id"] == str(subj.id) and [p["key"] for p in space["parts"]] == ["advanced_math"]
    hub = await get(api, w.s, "/me/home")
    icons = {e["exam_course_id"]: e["part_icons"] for e in hub["exams"]}
    assert icons == {str(main.id): ["compare", "calculator", "link", "book", "pencil"],
                     str(w.exam.id): ["calculator"]}


async def test_catalog_lists_subject_courses_under_ort(db, api):
    ensure_ort_courses(db, samples=False)
    ensure_ort_subject_courses(db)
    s = make_user(db)
    r = await api.call(s, "GET", "/catalog/exams")
    ids = [x["id"] for f in r.json() for x in f["courses"]]
    assert str(subject_course_id_for("ru", "math")) not in ids  # drafts are not listed
    for lang, subject in (("ru", "chemistry"), ("ru", "math"), ("ky", "kyrgyz")):
        c = db.get(Course, subject_course_id_for(lang, subject))
        c.status, c.published_at = "published", utcnow()
    db.commit()
    r = await api.call(s, "GET", "/catalog/exams")
    assert r.status_code == 200, r.text
    ort = next(f for f in r.json() if f["family"] == "ort")["courses"]
    assert [(x["subject"], x["template_key"]) for x in ort] == [
        (None, "ort"), (None, "ort"), ("math", "ort_subject"), ("chemistry", "ort_subject"),
        ("kyrgyz", "ort_subject")]
    assert ort[2]["id"] == str(subject_course_id_for("ru", "math"))
    # S3b: the family view's cards carry the template key too (the «Предметные тесты» group)
    r = await api.call(s, "GET", "/catalog/courses", params={"exam": "ort", "limit": 50})
    assert r.status_code == 200, r.text
    cards = [(x["subject"], x["template_key"]) for x in r.json()["items"]]
    assert cards[:2] == [(None, "ort"), (None, "ort")]
    assert sorted(cards[2:]) == [("chemistry", "ort_subject"), ("kyrgyz", "ort_subject"), ("math", "ort_subject")]
