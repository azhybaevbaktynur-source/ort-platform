"""Session A4 (owner 2026-12-08, consistency audit §5): every test keeps an internal `code` (staff and admin only,
fixed once set, searchable) and a required student display `title`.

Guards: (a) the schema walk: no student response model (every route whose policy a student holds, plus the student
models of the mixed staff/student routes) has a field named code, source_id, source_ref, external_id or bank_title;
(b) the canary: a test with code `zz_canary_code_1` titled «Пробный ОРТ №1» is taken by a student (a wrong answer, a
flag, submit) and no student GET response contains `zz_canary`; (c) the publish refusals `title_required` and
`title_looks_like_code`. Plus the code rules (set while empty, platform admin only afterwards, live uniqueness, staff
search), the diagnostic default titles and the manifest `title`."""
from __future__ import annotations

import re
import typing

import pytest
from fastapi.routing import APIRoute
from pydantic import BaseModel
from sqlalchemy import select

from app.core.config import settings
from app.core.route_inventory import ROUTE_POLICIES
from app.lms.assessments.models import Assessment
from app.main import app
from tests.lms.factories import make_bank, make_question, make_user
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401
from tests.lms.test_exam_space import join, world

FORBIDDEN = {"code", "source_id", "source_ref", "external_id", "bank_title"}
# (model, field) pairs that are not an internal content name: the guardian pairing code a student hands a parent
ALLOWED = {("PairingCodeOut", "code")}
STUDENT_ACTIONS = {"content.read", "course.read", "attempt.read_own", "assessment.take", "assignment.submit",
                   "progress.record", "grades.read_own", "course.leave"}
CANARY = "zz_canary"


@pytest.fixture(autouse=True)
def flags_on(monkeypatch):
    """The exam space flag was removed (one course per exam slice 3): nothing to switch on."""


def student_policy(policy: str) -> bool:
    base, *extra = policy.split("+")
    if base in ("attempt_owner", "authenticated", "public"):
        return True
    return base.startswith("course:") and not ({"staff", "owner"} & set(extra)) \
        and base[len("course:"):] in STUDENT_ACTIONS


def routes():
    def walk(rs):
        for r in rs:
            if hasattr(r, "effective_route_contexts"):
                yield from r.effective_route_contexts()
            elif isinstance(r, APIRoute):
                yield r
    for r in walk(app.routes):
        for m in sorted(r.methods or ()):
            if m not in ("HEAD", "OPTIONS"):
                yield m, r


def models_in(tp, seen: set) -> None:
    if tp is None:
        return
    if typing.get_origin(tp) is not None:
        for arg in typing.get_args(tp):
            models_in(arg, seen)
        return
    if isinstance(tp, type) and issubclass(tp, BaseModel) and tp not in seen:
        seen.add(tp)
        for f in tp.model_fields.values():
            models_in(f.annotation, seen)


def mixed_route_student_models():
    """Routes that answer staff and students with different models declare no response_model; their student models."""
    from app.lms.announcements.schemas import AnnouncementStudentOut
    from app.lms.assessments.schemas import AssessmentLobbyOut, AssessmentStudentSummaryOut
    from app.lms.assignments.schemas import AssignmentStudentOut, StudentGradeOut
    from app.lms.course_files.schemas import CourseFilesStudentPageOut
    from app.lms.courses.schemas import CourseGradingStudentOut, CourseStudentOut
    from app.lms.modules.schemas import ModulesStudentOut
    from app.lms.pages.schemas import PageStudentOut, PageSummaryStudentOut

    return [AnnouncementStudentOut, AssessmentLobbyOut, AssessmentStudentSummaryOut, AssignmentStudentOut,
            StudentGradeOut, CourseFilesStudentPageOut, CourseGradingStudentOut, CourseStudentOut, ModulesStudentOut,
            PageStudentOut, PageSummaryStudentOut]


# ------------------------------------------------------------------ (a) schema walk

def test_student_schemas_never_carry_internal_names():
    bad, checked = [], 0
    for m, r in routes():
        policy = ROUTE_POLICIES.get((m, r.path))
        if policy is None or not student_policy(policy):
            continue
        seen: set = set()
        models_in(r.response_model, seen)
        checked += bool(seen)
        bad += [(m, r.path, mdl.__name__, n) for mdl in seen for n in mdl.model_fields
                if n in FORBIDDEN and (mdl.__name__, n) not in ALLOWED]
    seen = set()
    for mdl in mixed_route_student_models():
        models_in(mdl, seen)
    bad += [("mixed", "-", mdl.__name__, n) for mdl in seen for n in mdl.model_fields
            if n in FORBIDDEN and (mdl.__name__, n) not in ALLOWED]
    assert checked > 100  # the walk sees the student routes
    assert not bad, bad


def test_staff_summary_carries_the_code_and_the_student_summary_does_not():
    from app.lms.assessments.schemas import AssessmentStaffSummaryOut, AssessmentStudentSummaryOut

    assert "code" in AssessmentStaffSummaryOut.model_fields
    assert "code" not in AssessmentStudentSummaryOut.model_fields


# ------------------------------------------------------------------ helpers

async def create(api, user, cid, ok=201, **body):
    body.setdefault("preset", "none")
    body.setdefault("languages", ["ru"])
    r = await api.call(user, "POST", f"/courses/{cid}/assessments", json=body)
    assert r.status_code == ok, r.text
    return r.json()


async def patch(api, user, cid, aid, ok=200, **body):
    cur = (await api.call(user, "GET", f"/courses/{cid}/assessments/{aid}")).json()
    r = await api.call(user, "PATCH", f"/courses/{cid}/assessments/{aid}", json={"draft_rev": cur["draft_rev"], **body})
    assert r.status_code == ok, r.text
    return r.json()


async def with_question(api, db, w, a, language="ru", **qkw):
    bank = make_bank(db, w.exam, w.admin, **qkw.pop("bank", {}))
    q = make_question(db, bank, w.admin, language=language, **qkw)
    s = (await api.call(w.admin, "POST", f"/courses/{w.exam.id}/assessments/{a['id']}/sections", json={})).json()
    r = await api.call(w.admin, "POST", f"/courses/{w.exam.id}/assessments/{a['id']}/sections/{s['id']}/items",
                       json={"kind": "question", "question_id": str(q.id)})
    assert r.status_code in (200, 201), r.text
    return q


async def publish(api, user, cid, aid):
    return await api.call(user, "POST", f"/courses/{cid}/assessments/{aid}/publish", json={})


# ------------------------------------------------------------------ (b) canary

async def test_canary_code_never_reaches_a_student(api, db):
    w = world(db)
    a = await create(api, w.admin, w.exam.id, title={"ru": "Пробный ОРТ №1"}, code="zz_canary_code_1")
    assert a["code"] == "zz_canary_code_1"
    await with_question(api, db, w, a, bank={"title": "zz_canary_bank", "source_id": "zz_canary_src"},
                        source_ref="zz_canary_src:math_1:1")
    r = await api.call(w.admin, "PATCH", f"/platform/access/exams/{a['id']}", json={"access_tier": "free"})
    assert r.status_code == 200, r.text
    r = await publish(api, w.admin, w.exam.id, a["id"])
    assert r.status_code == 200, r.text
    st = await join(api, db, w)
    r = await api.call(st, "POST", f"/courses/{w.exam.id}/assessments/{a['id']}/attempts", json={})
    assert r.status_code == 201, r.text
    att = r.json()["id"]
    r = await api.call(st, "PUT", f"/attempts/{att}/answers", json={"answers": [
        {"position": 1, "response": {"choice_id": "A"}, "flagged": True, "client_ts": 1}]})  # wrong ("B" is right)
    assert r.status_code == 200, r.text
    r = await api.call(st, "POST", f"/attempts/{att}/submit", json={})
    assert r.status_code == 200, r.text

    e, aid = w.exam.id, a["id"]
    named = [f"/courses/{e}/space", f"/courses/{e}/progress", f"/courses/{e}/exam-prep", f"/courses/{e}/assessments",
             f"/courses/{e}/assessments/{aid}", f"/courses/{e}/my/mistakes", f"/courses/{e}/my/saved",
             f"/courses/{e}/my/mistakes?scope=exam", f"/courses/{e}/my/saved?scope=exam", f"/attempts/{att}/result",
             f"/attempts/{att}/review", f"/courses/{e}/grades/mine", "/me/home"]
    ids = {"course_id": str(e), "assessment_id": aid, "attempt_id": att}
    every = []
    for m, r in routes():
        policy = ROUTE_POLICIES.get((m, r.path))
        if m != "GET" or policy is None or not student_policy(policy):
            continue
        params = set(re.findall(r"{(\w+)}", r.path))
        if params <= set(ids):
            every.append(r.path.removeprefix("/api/v1").format(**ids))
    assert len(every) > 30
    ok = 0
    for p in named + sorted(set(every) - set(named)):
        path, _, query = p.partition("?")
        r = await api.call(st, "GET", path, params=dict(kv.split("=") for kv in query.split("&")) if query else None)
        if p in named:
            assert r.status_code == 200, (p, r.text)
        ok += r.status_code == 200
        assert CANARY.encode() not in r.content, p
    assert ok >= 40  # most student GET routes answer this student with a body
    mistakes = (await api.call(st, "GET", f"/courses/{e}/my/mistakes")).json()
    assert mistakes["items"] and mistakes["items"][0]["assessment_title"] == {"ru": "Пробный ОРТ №1"}
    # staff see the code
    r = await api.call(w.admin, "GET", f"/courses/{e}/assessments")
    assert "zz_canary_code_1" in r.text


# ------------------------------------------------------------------ (c) publish refusals

async def test_publish_refuses_a_missing_or_code_like_title(api, db):
    w = world(db)
    a = await create(api, w.admin, w.exam.id, title={"en": "Mock one"}, code="ort_mock_1")
    await with_question(api, db, w, a)
    r = await publish(api, w.admin, w.exam.id, a["id"])  # no ru title (course default and test language)
    assert r.status_code == 422 and r.json()["error"]["code"] == "title_required", r.text
    assert {tuple(d["loc"]) for d in r.json()["error"]["details"]} == {("title", "ru")}

    await patch(api, w.admin, w.exam.id, a["id"], title={"ru": "ort_mock_1"})  # equals the code
    r = await publish(api, w.admin, w.exam.id, a["id"])
    assert r.status_code == 422 and r.json()["error"]["code"] == "title_looks_like_code", r.text

    await patch(api, w.admin, w.exam.id, a["id"], title={"ru": "math_1_part"})  # a key
    r = await publish(api, w.admin, w.exam.id, a["id"])
    assert r.status_code == 422 and r.json()["error"]["code"] == "title_looks_like_code", r.text

    await patch(api, w.admin, w.exam.id, a["id"], title={"ru": "Пробный ОРТ №2", "en": "Mock 2"})
    r = await publish(api, w.admin, w.exam.id, a["id"])
    assert r.status_code == 200, r.text


async def test_publish_needs_every_test_language(api, db):
    w = world(db)
    w.exam.languages = ["ru", "ky"]
    db.commit()
    a = await create(api, w.admin, w.exam.id, title={"ru": "Пробный ОРТ"}, languages=["ru", "ky"])
    await with_question(api, db, w, a)
    r = await publish(api, w.admin, w.exam.id, a["id"])
    assert r.status_code == 422 and r.json()["error"]["code"] == "title_required", r.text
    assert {tuple(d["loc"]) for d in r.json()["error"]["details"]} == {("title", "ky")}


# ------------------------------------------------------------------ code rules

async def test_code_is_set_once_then_only_a_platform_admin_changes_it(api, db):
    w = world(db)
    teacher = make_user(db, teacher_status="approved")
    from tests.lms.factories import enroll

    enroll(db, w.exam, teacher, role="teacher")
    a = await create(api, teacher, w.exam.id, title={"ru": "Тест"})
    assert a["code"] is None
    a = await patch(api, teacher, w.exam.id, a["id"], code="ort_test_7")  # empty -> set: any editor
    assert a["code"] == "ort_test_7"
    await patch(api, teacher, w.exam.id, a["id"], ok=403, code="ort_test_8")
    await patch(api, teacher, w.exam.id, a["id"], ok=403, code=None)
    a = await patch(api, teacher, w.exam.id, a["id"], code="ort_test_7")  # unchanged: fine
    a = await patch(api, w.admin, w.exam.id, a["id"], code="ort_test_8")  # the platform admin (DB flag)
    assert a["code"] == "ort_test_8"
    await patch(api, teacher, w.exam.id, a["id"], ok=422, code="Bad Code")  # format
    # unique among live tests: 409 on create and patch; a deleted test frees its code
    await create(api, teacher, w.exam.id, ok=409, title={"ru": "Другой"}, code="ort_test_8")
    b = await create(api, teacher, w.exam.id, title={"ru": "Другой"})
    await patch(api, teacher, w.exam.id, b["id"], ok=409, code="ort_test_8")
    r = await api.call(w.admin, "DELETE", f"/courses/{w.exam.id}/assessments/{a['id']}")
    assert r.status_code in (200, 204), r.text
    b = await patch(api, teacher, w.exam.id, b["id"], code="ort_test_8")
    r = await api.call(w.admin, "POST", f"/courses/{w.exam.id}/assessments/{a['id']}/restore")
    assert r.status_code == 409 and r.json()["error"]["code"] == "code_taken", r.text
    # staff search by code (case-insensitive) and by title
    r = await api.call(teacher, "GET", f"/courses/{w.exam.id}/assessments", params={"q": "TEST_8"})
    assert [x["id"] for x in r.json()["items"]] == [b["id"]]
    r = await api.call(teacher, "GET", f"/courses/{w.exam.id}/assessments", params={"q": "nothing_like_it"})
    assert r.json()["items"] == []


async def test_a_code_only_change_needs_no_republish(api, db):
    w = world(db)
    a = await create(api, w.admin, w.exam.id, title={"ru": "Тест"})
    await with_question(api, db, w, a)
    assert (await publish(api, w.admin, w.exam.id, a["id"])).status_code == 200
    a = await patch(api, w.admin, w.exam.id, a["id"], code="ort_set_later")
    assert a["code"] == "ort_set_later" and a["has_unpublished_changes"] is False


async def test_admin_exam_list_shows_and_searches_the_code(api, db):
    w = world(db)
    a = await create(api, w.admin, w.exam.id, title={"ru": "Пробный ОРТ №3"}, code="ort_coomo_15_ru_mf_y")
    await create(api, w.admin, w.exam.id, title={"ru": "Другой тест"})
    r = await api.call(w.admin, "GET", "/platform/access/exams", params={"q": "coomo_15"})
    assert r.status_code == 200, r.text
    rows = r.json()["items"]
    assert [x["id"] for x in rows] == [a["id"]] and rows[0]["code"] == "ort_coomo_15_ru_mf_y"


def test_code_column_is_unique_among_live_tests(db):
    from app.lms.assessments.models import CODE_PATTERN

    assert CODE_PATTERN == "^[a-z0-9][a-z0-9_.-]*$"
    names = {ix.name for ix in Assessment.__table__.indexes}
    assert {"uq_assessments_code_live", "ix_assessments_code_lower"} <= names
    assert db.execute(select(Assessment.code).limit(1)).all() is not None


# ------------------------------------------------------------------ importers

def test_diagnostic_default_title_names_the_part_in_the_course_language():
    from app.lms.diagnostic.importer import default_title
    from app.lms.taxonomy.profiles.ort import ORT_PROFILE

    assert default_title(ORT_PROFILE, "math_1", "ru") == "Диагностика: Математика I (Сравнение)"
    assert default_title(ORT_PROFILE, "reading", "ky") == "Диагностика: Окуу жана түшүнүү"
    assert default_title(ORT_PROFILE, "grammar", "en") == "Diagnostic: Practical grammar"
    assert default_title(ORT_PROFILE, "unknown_part", "ru") == "Диагностика"
    for part in ORT_PROFILE.part_keys:
        assert part not in default_title(ORT_PROFILE, part, "ru")
        assert all(p.title(lang) for p in ORT_PROFILE.parts for lang in ("ru", "ky", "en"))


def test_manifest_title_is_checked():
    from app.lms.content.importers.bundle import manifest_test_title
    from app.lms.content.importers.parsed import Issues

    issues = Issues()
    assert manifest_test_title({}, issues, "b", "manifest.json") is None
    assert manifest_test_title({"title": {"ru": " Пробный ОРТ №1 ", "ky": "Сынак ЖРТ №1"}}, issues, "b",
                               "manifest.json") == {"ru": "Пробный ОРТ №1", "ky": "Сынак ЖРТ №1"}
    assert not issues.errors
    for bad in ("Пробный", {"xx": "t"}, {"ru": ""}, {"ru": "x" * 201}, {}):
        issues = Issues()
        assert manifest_test_title({"title": bad}, issues, "b", "manifest.json") is False
        assert [e.code for e in issues.errors] == ["manifest_title_invalid"]
