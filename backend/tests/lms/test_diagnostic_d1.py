"""Diagnostic slice D1 (docs/designs/diagnostic.md Part D row D1, C.1-C.3, C.11, C.12).

The profile's diagnostic spec, `weight` / `diag_items` on the admin topic API and the import (an upsert by key that
fills them), link roles on module and lesson topics, `GET /courses/{exam}/plan-coverage`, the admin gate
(`GET/PUT /admin/diagnostic-gate`), the set-based topic backfill (`POST /admin/taxonomy/{profile}/backfill`), the
privacy registry of the plan tables, and the leak guards (counts and ids only; no diagnostic item in the repo). Every
topic and question here is synthetic (C.8)."""
from __future__ import annotations

import dataclasses
import os
import re
import uuid
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.lms.access.models import PlatformSetting
from app.lms.assessments.models import Assessment, AssessmentVersion
from app.lms.audit.models import AdminAuditLog
from app.lms.content.models import BankQuestion
from app.lms.core import clock
from app.lms.modules.models import CourseModule
from app.lms.plans.models import StudyPlan, StudyPlanModule, TopicEstimate
from app.lms.taxonomy import topics as topics_svc
from app.lms.taxonomy.base import DiagnosticSpec
from app.lms.taxonomy.models import ModuleItemTopic, ModuleTopic, TaxonomyTopic
from app.lms.taxonomy.profiles.ort import ORT_PROFILE
from app.main import app
from tests.lms.diag_fixtures import make_diagnostic_set, make_topics
from tests.lms.factories import (
    auth, enroll, make_assessment, make_assessment_version, make_attempt, make_bank, make_course, make_question,
    make_user,
)
from tests.lms.factories import make_item as make_assessment_item
from tests.lms.modules_support import make_item, make_module, make_page, make_video
from tests.lms.s3_support import clean_rate_limits, db  # noqa: F401

ADMIN = "/api/v1/admin/taxonomy/ort/topics"
BACKFILL = "/api/v1/admin/taxonomy/ort/backfill"
GATE = "/api/v1/admin/diagnostic-gate"
PARTS = ("math_1", "math_2", "analogies", "reading", "grammar")


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def admin(db):
    return make_user(db, platform_admin=True)


def _exam(db, owner, lang="ru"):
    return make_course(db, owner, status="published", template_key="ort", template_version=1, template_locked=True,
                       template_settings={"language": lang}, default_language=lang, languages=[lang])


def _lesson_course(db, owner, exam):
    """One course per exam (slice 3): the lessons live in the exam course itself."""
    return exam


def _audits(db, action):
    db.expire_all()
    return db.scalar(select(func.count()).select_from(AdminAuditLog).where(AdminAuditLog.action == action))


# ------------------------------------------------------------------ profile

def test_ort_profile_has_a_diagnostic_with_five_parts_seconds():
    spec = ORT_PROFILE.diagnostic
    assert isinstance(spec, DiagnosticSpec) and spec.items_per_topic == 2 and ORT_PROFILE.diagnostic_preset == "none"
    assert spec.seconds_per_item == {"math_1": 90, "math_2": 90, "analogies": 60, "reading": 120, "grammar": 70}
    assert set(spec.seconds_per_item) == set(ORT_PROFILE.part_keys)
    # C.4: form A 14 / 12 / 6 / 8 / 10 items -> 21 / 18 / 6 / 16 / 12 minutes
    assert [spec.minutes(p, n) for p, n in zip(PARTS, (14, 12, 6, 8, 10))] == [21, 18, 6, 16, 12]
    assert spec.minutes("chemistry", 3) is None


def test_a_profile_without_a_diagnostic_yields_none(db):
    bare = dataclasses.replace(ORT_PROFILE, diagnostic=None)
    assert bare.diagnostic is None and bare.diagnostic_preset is None
    assert topics_svc.default_diag_items(bare) == 2
    from app.lms.plans import gate
    from app.lms.templates import registry

    keys = {t.key for t in registry.all() if t.profile is not None and t.profile.diagnostic is not None}
    assert keys == {"ort"}  # only templates whose profile has a diagnostic reach the gate
    assert gate.exam_courses(db) == [] or all(c.template_key in keys for c in gate.exam_courses(db))


# ------------------------------------------------------------------ weight and diag_items

def test_weight_per_language_and_diag_items_on_the_admin_api(db, client, admin):
    r = client.post(ADMIN, headers=auth(admin), json={"key": "analogies.a", "part_key": "analogies",
                                                     "title": {"ru": "Аналогии"}, "weight": {"ru": 6.6, "ky": 4.2},
                                                     "diag_items": 4})
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["weight"] == {"ru": 6.6, "ky": 4.2} and t["diag_items"] == 4
    r = client.post(ADMIN, headers=auth(admin), json={"key": "grammar.g", "part_key": "grammar",
                                                     "title": {"ru": "Грамматика"}})
    assert r.json()["weight"] == {} and r.json()["diag_items"] == 2  # the profile's items_per_topic
    for bad in ({"weight": {"de": 1}}, {"weight": {"ru": -1}}, {"weight": {"ru": True}}, {"weight": [1]},
                {"weight": {"ru": "6"}}, {"diag_items": 0}, {"diag_items": 5}, {"diag_items": "2"},
                {"diag_items": True}):
        r = client.post(ADMIN, headers=auth(admin), json={"key": "x.y", "part_key": "grammar",
                                                         "title": {"ru": "X"}, **bad})
        assert r.status_code == 422 and r.json()["error"]["code"] == "validation_failed", bad
        r = client.patch(f"{ADMIN}/{t['id']}", headers=auth(admin), json=bad)
        assert r.status_code == 422, bad
    r = client.patch(f"{ADMIN}/{t['id']}", headers=auth(admin), json={"weight": {"ru": 3}, "diag_items": 2})
    assert r.status_code == 200 and r.json()["weight"] == {"ru": 3.0} and r.json()["diag_items"] == 2
    row = db.scalar(select(AdminAuditLog).where(AdminAuditLog.action == "taxonomy.topic_update"))
    assert set(row.details["fields"]) == {"weight", "diag_items"}
    r = client.patch(f"{ADMIN}/{t['id']}", headers=auth(admin), json={"weight": None})
    assert r.status_code == 200 and r.json()["weight"] == {}
    teacher = make_user(db, teacher_status="approved")
    assert client.patch(f"{ADMIN}/{t['id']}", headers=auth(teacher), json={"diag_items": 3}).status_code == 403


def test_builder_weight_reads_the_course_language_missing_counts_one():
    assert topics_svc.weight_for({"ru": 6.6, "ky": 4.2}, "ru") == 6.6
    assert topics_svc.weight_for({"ru": 6.6, "ky": 4.2}, "ky") == 4.2
    assert topics_svc.weight_for({"ru": 6.6}, "ky") == 1.0
    assert topics_svc.weight_for({}, "ru") == 1.0 and topics_svc.weight_for(None, None) == 1.0


def test_import_is_an_upsert_by_key_that_fills_weight_and_diag_items(db, client, admin):
    imp = ADMIN + "/import"
    draft = {"profile": "ort", "parts": {
        "analogies": [{"id": "analogies.a", "title": {"ru": "Аналогии", "ky": "Аналогиялар"},
                       "weight": {"ru": 20, "ky": 18}, "diag_items": 4},
                      {"id": "analogies.c", "title": {"ru": "Дополнение предложений"}, "weight": {"ru": 10}}],
        "math_1": [{"id": "math_1.f", "title": {"ru": "Дроби"}, "aliases": ["Арифметика: Дроби"]}]}}
    r = client.post(imp, headers=auth(admin), json=draft)
    assert r.status_code == 200 and sorted(r.json()["created"]) == ["analogies.a", "analogies.c", "math_1.f"]
    rows = {t.key: t for t in db.scalars(select(TaxonomyTopic))}
    assert rows["analogies.a"].weight == {"ru": 20.0, "ky": 18.0} and rows["analogies.a"].diag_items == 4
    assert rows["analogies.c"].diag_items == 2 and rows["math_1.f"].weight == {}
    # the same file again: nothing changes
    r = client.post(imp, headers=auth(admin), json=draft)
    assert r.json()["created"] == [] and r.json()["updated"] == [] and r.json()["unchanged"] == 3
    # new weights fill the stored rows; a row without them keeps what is stored
    draft["parts"]["analogies"][1]["weight"] = {"ru": 10, "ky": 12}
    draft["parts"]["analogies"][1]["diag_items"] = 2
    del draft["parts"]["analogies"][0]["weight"]
    r = client.post(imp, headers=auth(admin), json=draft)
    assert r.json()["updated"] == ["analogies.c"] and r.json()["unchanged"] == 2
    db.expire_all()
    rows = {t.key: t for t in db.scalars(select(TaxonomyTopic))}
    assert rows["analogies.a"].weight == {"ru": 20.0, "ky": 18.0}
    assert rows["analogies.c"].weight == {"ru": 10.0, "ky": 12.0}
    # a bad value anywhere refuses the whole file
    draft["parts"]["math_1"][0]["diag_items"] = 9
    r = client.post(imp, headers=auth(admin), json=draft)
    assert r.status_code == 422 and r.json()["error"]["details"][0]["loc"][-1] == "diag_items"
    # dry run writes nothing
    draft["parts"]["math_1"][0]["diag_items"] = 3
    r = client.post(imp + "?dry_run=true", headers=auth(admin), json=draft)
    assert r.json()["updated"] == ["math_1.f"]
    db.expire_all()
    assert db.scalar(select(TaxonomyTopic.diag_items).where(TaxonomyTopic.key == "math_1.f")) == 2


def test_archive_keeps_the_estimates(db, client, admin):
    owner = make_user(db, teacher_status="approved")
    exam = _exam(db, owner)
    student = make_user(db)
    [t] = make_topics(db, ORT_PROFILE, {"reading": 1})
    db.add(TopicEstimate(user_id=student.id, course_id=exam.id, topic_id=t.id, n_answers=2, n_diag=2))
    db.commit()
    r = client.delete(f"{ADMIN}/{t.id}", headers=auth(admin))
    assert r.status_code == 200 and r.json()["archived_at"] is not None
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(TopicEstimate)) == 1
    assert db.get(TaxonomyTopic, t.id) is not None


# ------------------------------------------------------------------ link roles

def _staff_world(db):
    owner = make_user(db, teacher_status="approved")
    exam = _exam(db, owner)
    lesson = _lesson_course(db, owner, exam)
    topics = make_topics(db, ORT_PROFILE, {"math_1": 6, "math_2": 6})
    return owner, exam, lesson, topics


def _mod_url(course, m):
    return f"/api/v1/courses/{course.id}/modules/{m.id}"


def test_module_topics_with_roles(db, client):
    owner, exam, lesson, topics = _staff_world(db)
    m = make_module(db, lesson, owner, subject="math")
    rules = m.rules_version
    body = {"topics": [{"topic_id": str(topics[0].id), "role": "primary"},
                       {"topic_id": str(topics[1].id), "role": "secondary"}]}
    r = client.patch(_mod_url(lesson, m), headers=auth(owner), json=body)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["topics"] == [{"topic_id": str(topics[0].id), "role": "primary"},
                             {"topic_id": str(topics[1].id), "role": "secondary"}]
    assert out["topic_ids"] == [str(topics[0].id), str(topics[1].id)]
    db.expire_all()
    assert db.get(CourseModule, m.id).rules_version == rules  # topics are no gating rule
    # a role change alone is a change
    body["topics"][1]["role"] = "primary"
    assert client.patch(_mod_url(lesson, m), headers=auth(owner), json=body).json()["topics"][1]["role"] == "primary"
    # role validation, one topic twice with two roles, the 10 cap, both fields at once
    for bad, code in (
            ({"topics": [{"topic_id": str(topics[0].id), "role": "main"}]}, "topic_invalid"),
            ({"topics": [{"topic_id": str(topics[0].id), "role": "primary"},
                         {"topic_id": str(topics[0].id), "role": "secondary"}]}, "topic_invalid"),
            ({"topics": [{"topic_id": str(t.id), "role": "secondary"} for t in topics[:11]]}, "topic_invalid"),
            ({"topics": [], "topic_ids": []}, "validation_failed")):
        r = client.patch(_mod_url(lesson, m), headers=auth(owner), json=bad)
        assert r.status_code == 422 and r.json()["error"]["code"] == code, (bad, r.text)
    # the same topic twice with the same role is one link
    r = client.patch(_mod_url(lesson, m), headers=auth(owner), json={"topics": [
        {"topic_id": str(topics[2].id), "role": "secondary"}, {"topic_id": str(topics[2].id), "role": "secondary"}]})
    assert r.json()["topics"] == [{"topic_id": str(topics[2].id), "role": "secondary"}]
    # G2's topic_ids: the all-primary shorthand
    r = client.patch(_mod_url(lesson, m), headers=auth(owner), json={"topic_ids": [str(topics[2].id)]})
    assert r.json()["topics"] == [{"topic_id": str(topics[2].id), "role": "primary"}]
    # create with roles
    r = client.post(f"/api/v1/courses/{lesson.id}/modules", headers=auth(owner), json={
        "title": {"ru": "Новый"}, "topics": [{"topic_id": str(topics[3].id), "role": "secondary"}]})
    assert r.status_code == 201 and db.scalar(select(ModuleTopic.role).where(
        ModuleTopic.module_id == uuid.UUID(r.json()["id"]))) == "secondary"


def test_a_strategy_module_may_be_primary_the_api_allows_it(db, client):
    owner, exam, lesson, topics = _staff_world(db)
    m = make_module(db, lesson, owner, subject="general")
    r = client.patch(_mod_url(lesson, m), headers=auth(owner),
                     json={"topics": [{"topic_id": str(topics[0].id), "role": "primary"}]})
    assert r.status_code == 200  # a content rule: plan-coverage reports it (test below)


def test_lesson_topics_page_items_only(db, client):
    owner, exam, lesson, topics = _staff_world(db)
    m = make_module(db, lesson, owner, subject="math")
    page_item = make_item(db, m, make_page(db, lesson, owner, language="ru"))
    url_item = make_item(db, m, "https://example.test/a")
    url = f"{_mod_url(lesson, m)}/items/{page_item.id}"
    r = client.patch(url, headers=auth(owner), json={"topics": [
        {"topic_id": str(topics[0].id), "role": "primary"}, {"topic_id": str(topics[1].id), "role": "secondary"}]})
    assert r.status_code == 200, r.text
    assert r.json()["topics"] == [{"topic_id": str(topics[0].id), "role": "primary"},
                                  {"topic_id": str(topics[1].id), "role": "secondary"}]
    outline = client.get(f"/api/v1/courses/{lesson.id}/modules", headers=auth(owner)).json()
    item = next(i for mod in outline["modules"] for i in mod["items"] if i["id"] == str(page_item.id))
    assert [t["role"] for t in item["topics"]] == ["primary", "secondary"]
    r = client.patch(f"{_mod_url(lesson, m)}/items/{url_item.id}", headers=auth(owner),
                     json={"topic_ids": [str(topics[0].id)]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "item_kind_invalid"
    assert client.patch(f"{_mod_url(lesson, m)}/items/{url_item.id}", headers=auth(owner),
                        json={"topics": []}).status_code == 200
    r = client.patch(url, headers=auth(owner), json={"topic_ids": [str(t.id) for t in topics[:11]]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "topic_invalid"
    r = client.patch(url, headers=auth(owner), json={"topic_ids": [str(topics[2].id)]})
    assert r.json()["topics"] == [{"topic_id": str(topics[2].id), "role": "primary"}]
    # a duplicated module takes its lessons' topics along
    r = client.post(f"{_mod_url(lesson, m)}/duplicate", headers=auth(owner))
    assert r.status_code in (200, 201), r.text
    assert db.scalar(select(func.count()).select_from(ModuleItemTopic)) == 2
    # a course without a profile: no topics
    plain = make_course(db, owner, status="published")
    pm = make_module(db, plain, owner)
    pi = make_item(db, pm, make_page(db, plain, owner))
    r = client.patch(f"{_mod_url(plain, pm)}/items/{pi.id}", headers=auth(owner),
                     json={"topic_ids": [str(topics[0].id)]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "topic_invalid"


# ------------------------------------------------------------------ plan coverage

def _coverage_world(db):
    owner = make_user(db, teacher_status="approved")
    exam = _exam(db, owner)
    lesson = _lesson_course(db, owner, exam)
    topics = make_topics(db, ORT_PROFILE, {"math_1": 2, "math_2": 1, "analogies": 1, "reading": 1, "grammar": 1},
                         diag_items={"analogies.t1": 4}, weight={"math_1.t1": {"ru": 6.6, "ky": 4.2}})
    t = {x.key: x for x in topics}
    m1 = make_module(db, lesson, owner, subject="math")
    db.add_all([ModuleTopic(module_id=m1.id, topic_id=t["math_1.t1"].id, role="primary"),
                ModuleTopic(module_id=m1.id, topic_id=t["math_1.t2"].id, role="secondary")])
    strategy = make_module(db, lesson, owner, subject="general")
    db.add(ModuleTopic(module_id=strategy.id, topic_id=t["math_2.t1"].id, role="primary"))
    bare = make_module(db, lesson, owner, subject="math")
    draft = make_module(db, lesson, owner, subject="reading", published=False)
    p1 = make_item(db, m1, make_page(db, lesson, owner, language="ru"))
    db.add(ModuleItemTopic(item_id=p1.id, topic_id=t["math_1.t1"].id, role="primary"))
    make_item(db, m1, kind="video", video_id=make_video(db, lesson, owner).id, lesson_item_id=p1.id)
    p2 = make_item(db, m1, make_page(db, lesson, owner, language="ru"))
    db.commit()
    blocks = make_diagnostic_set(db, exam, owner, topics, skip_parts=("grammar",), items_of={"math_1.t2": 1})
    bank = make_bank(db, exam, owner)
    stray = make_question(db, bank, owner, language="ru", section="reading", stem="Placeholder untagged")
    make_assessment_item(db, blocks["reading"], _section(db, blocks["reading"]), question=stray)
    mock =make_assessment(db, exam, owner, preset="ort_main", languages=["ru"])
    make_assessment_version(db, mock, owner)
    return owner, exam, lesson, t, blocks, {"m1": m1, "strategy": strategy, "bare": bare, "draft": draft,
                                            "p1": p1, "p2": p2}


def _section(db, assessment):
    from app.lms.assessments.models import AssessmentSection

    return db.execute(select(AssessmentSection).where(AssessmentSection.assessment_id == assessment.id)).scalars().first()


def test_plan_coverage_counts(db, client):
    owner, exam, lesson, t, blocks, mods = _coverage_world(db)
    r = client.get(f"/api/v1/courses/{exam.id}/plan-coverage", headers=auth(owner))
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["language"] == "ru" and c["profile"] == "ort" and c["has_diagnostic"]
    assert "lesson_course_ids" not in c
    by = {x["key"]: x for x in c["topics"]}
    assert by["math_1.t1"]["weight"] == 6.6 and by["math_1.t2"]["weight"] == 1.0  # ru; missing -> 1
    assert (by["math_1.t1"]["primary_modules"], by["math_1.t1"]["primary_lessons"]) == (1, 1)
    assert (by["math_1.t2"]["primary_modules"], by["math_1.t2"]["secondary_modules"]) == (0, 1)
    assert by["analogies.t1"]["diag_items"] == 4 and by["analogies.t1"]["diagnostic_items"] == {"1": 4}
    assert by["math_1.t2"]["diagnostic_items"] == {"1": 1} and by["grammar.t1"]["diagnostic_items"] == {}
    # every topic without a primary module (the strategy module's primary link counts: it is a link, reported below)
    assert c["topics_without_primary_module"] == 4  # math_1.t2, analogies, reading, grammar
    assert {m["module_id"] for m in c["modules_without_primary_topic"]} == {str(mods["bare"].id),
                                                                             str(mods["draft"].id)}
    assert c["modules_without_primary_published"] == 1
    assert [m["module_id"] for m in c["neutral_modules_with_primary"]] == [str(mods["strategy"].id)]
    assert c["neutral_modules_with_primary_published"] == 1
    [form] = c["forms"]
    assert form["form"] == 1 and not form["complete"] and form["parts_missing"] == ["grammar"]
    assert {b["part"] for b in form["blocks"]} == {"math_1", "math_2", "analogies", "reading"}
    assert form["items_without_topic"] == 1  # the untagged reading question
    assert form["topics_under_covered"] == 2  # math_1.t2 (1 of 2) and grammar (no block)
    assert form["items"] == 2 + 1 + 2 + 4 + 2 + 1
    assert (c["lessons_total"], c["lessons_without_video"]) == (2, 1)
    assert c["lessons_without_video_items"] == [{"item_id": str(mods["p2"].id), "module_id": str(mods["m1"].id),
                                                 "course_id": str(lesson.id)}]
    assert c["mocks_published"] == 1


def test_plan_coverage_draft_counts_next_to_published(db, client):
    owner, exam, lesson, t, blocks, mods = _coverage_world(db)
    draft = mods["draft"]  # an unpublished module
    db.add(ModuleTopic(module_id=draft.id, topic_id=t["math_1.t1"].id, role="primary"))
    hidden = make_item(db, mods["m1"], make_page(db, lesson, owner, language="ru"), published=False)
    db.add(ModuleItemTopic(item_id=hidden.id, topic_id=t["math_1.t1"].id, role="secondary"))
    db.add(ModuleItemTopic(item_id=make_item(db, draft, make_page(db, lesson, owner, language="ru")).id,
                           topic_id=t["math_1.t1"].id, role="primary"))
    db.commit()
    c = client.get(f"/api/v1/courses/{exam.id}/plan-coverage", headers=auth(owner)).json()
    x = {y["key"]: y for y in c["topics"]}["math_1.t1"]
    assert (x["primary_modules"], x["primary_modules_draft"], x["secondary_modules_draft"]) == (1, 1, 0)
    assert (x["primary_lessons"], x["primary_lessons_draft"], x["secondary_lessons"],
            x["secondary_lessons_draft"]) == (1, 1, 0, 1)


def test_plan_coverage_funnel_counts_students_only(db, client):
    owner, exam, lesson, t, blocks, mods = _coverage_world(db)
    a = blocks["math_1"]
    v = db.get(AssessmentVersion, a.published_version_id)
    done, stale, fresh, tester = (make_user(db) for _ in range(4))
    tester.is_test_student = True
    db.commit()
    make_attempt(db, a, v, done, status="graded", submitted_at=clock.now())
    make_attempt(db, a, v, stale, started_at=clock.now() - timedelta(days=8))
    make_attempt(db, a, v, fresh)
    make_attempt(db, a, v, tester, status="graded", submitted_at=clock.now())
    make_attempt(db, a, v, owner, is_preview=True)
    db.add_all([StudyPlan(user_id=u.id, course_id=exam.id, diagnostic_offered_at=clock.now()) for u in (done, stale)]
               + [StudyPlan(user_id=fresh.id, course_id=exam.id, diagnostic_offered_at=clock.now(),
                            diagnostic_skipped_at=clock.now())])
    db.commit()
    c = client.get(f"/api/v1/courses/{exam.id}/plan-coverage", headers=auth(owner)).json()
    block = next(b for b in c["forms"][0]["blocks"] if b["part"] == "math_1")
    assert (block["started"], block["finished"], block["abandoned"]) == (3, 1, 1)
    assert c["funnel"] == {"offered": 3, "skipped": 1}


def test_plan_coverage_is_staff_only_and_exam_only(db, client):
    owner, exam, lesson, t, blocks, mods = _coverage_world(db)
    student = make_user(db)
    enroll(db, exam, student)
    assert client.get(f"/api/v1/courses/{exam.id}/plan-coverage", headers=auth(student)).status_code in (403, 404)
    assert client.get(f"/api/v1/courses/{exam.id}/plan-coverage",
                      headers=auth(make_user(db, teacher_status="approved"))).status_code in (403, 404)
    plain = make_course(db, owner, status="published", default_language="ru", languages=["ru"])
    r = client.get(f"/api/v1/courses/{plain.id}/plan-coverage", headers=auth(owner))  # not an exam course
    assert r.status_code == 404


# ------------------------------------------------------------------ the gate

def _green_world(db):
    owner = make_user(db, teacher_status="approved")
    exam = _exam(db, owner)
    lesson = _lesson_course(db, owner, exam)
    topics = make_topics(db, ORT_PROFILE, {p: 1 for p in PARTS})
    for t in topics:
        m = make_module(db, lesson, owner, subject={"math_1": "math", "math_2": "math"}.get(t.part_key, t.part_key))
        db.add(ModuleTopic(module_id=m.id, topic_id=t.id, role="primary"))
        page = make_item(db, m, make_page(db, lesson, owner, language="ru"))
        make_item(db, m, kind="video", video_id=make_video(db, lesson, owner).id, lesson_item_id=page.id)
    intro = make_module(db, lesson, owner, subject="general")  # a strategy module without a primary topic is fine
    db.add(ModuleTopic(module_id=intro.id, topic_id=topics[0].id, role="secondary"))
    db.commit()
    make_diagnostic_set(db, exam, owner, topics)
    mock = make_assessment(db, exam, owner, preset="ort_main", languages=["ru"])
    make_assessment_version(db, mock, owner)
    return owner, exam


def _gate_row(client, admin, exam):
    r = client.get(GATE, headers=auth(admin))
    assert r.status_code == 200, r.text
    return r.json(), next(c for c in r.json()["courses"] if c["course_id"] == str(exam.id))


def test_gate_rows_checks_and_the_owner_checkbox(db, client, admin):
    owner, exam = _green_world(db)
    gate, row = _gate_row(client, admin, exam)
    assert gate["flag"]["mode"] in ("off", "allowlist", "on")
    checks = {c["key"]: c for c in row["checks"]}
    assert [c["key"] for c in row["checks"]] == ["coverage", "no_leak", "videos", "mock", "owner_phone"]
    assert checks["coverage"]["ok"] and checks["no_leak"]["ok"] and checks["videos"]["ok"] and checks["mock"]["ok"], row
    assert not checks["owner_phone"]["ok"] and not row["ready"] and row["owner_phone_ok_on"] is None
    assert checks["videos"]["counts"] == {"lessons": 5, "without_video": 0}
    assert row["form"] == 1 and len(row["blocks"]) == 5
    # the owner's journey: a dated, audited check; false removes it
    r = client.put(f"{GATE}/{exam.id}", headers=auth(admin), json={"owner_phone_ok": True})
    assert r.status_code == 200 and r.json()["ready"] and r.json()["owner_phone_ok_on"] == clock.now().date().isoformat()
    assert db.get(PlatformSetting, f"diag_gate.{exam.id}.owner_phone_ok").value == {"date": clock.now().date().isoformat()}
    assert client.put(f"{GATE}/{exam.id}", headers=auth(admin), json={"owner_phone_ok": True}).status_code == 200
    assert _audits(db, "diagnostic.gate_update") == 1  # a resend changes nothing
    r = client.put(f"{GATE}/{exam.id}", headers=auth(admin), json={"owner_phone_ok": False})
    assert not r.json()["ready"] and _audits(db, "diagnostic.gate_update") == 2
    db.expire_all()
    assert db.get(PlatformSetting, f"diag_gate.{exam.id}.owner_phone_ok") is None
    # a red check: one lesson without its video
    m = db.scalar(select(CourseModule).where(CourseModule.subject == "grammar"))
    make_item(db, m, make_page(db, db.get(type(exam), m.course_id), owner, language="ru"))
    _, row = _gate_row(client, admin, exam)
    videos = next(c for c in row["checks"] if c["key"] == "videos")
    assert not videos["ok"] and videos["counts"]["without_video"] == 1


def test_gate_coverage_fails_on_a_strategy_module_marked_primary(db, client, admin):
    owner, exam = _green_world(db)
    intro = db.scalar(select(CourseModule).where(CourseModule.subject == "general"))
    db.execute(ModuleTopic.__table__.update().where(ModuleTopic.module_id == intro.id).values(role="primary"))
    db.commit()
    _, row = _gate_row(client, admin, exam)
    cov = next(c for c in row["checks"] if c["key"] == "coverage")
    assert not cov["ok"] and cov["counts"]["neutral_modules_with_primary"] == 1


def test_gate_is_platform_admin_only(db, client, admin):
    owner, exam = _green_world(db)
    assert client.get(GATE, headers=auth(owner)).status_code == 403
    assert client.put(f"{GATE}/{exam.id}", headers=auth(owner), json={"owner_phone_ok": True}).status_code == 403
    plain = make_course(db, owner, status="published")
    assert client.put(f"{GATE}/{plain.id}", headers=auth(admin), json={"owner_phone_ok": True}).status_code == 404
    assert client.put(f"{GATE}/{exam.id}", headers=auth(admin), json={"owner_phone_ok": True, "x": 1}).status_code == 422


# ------------------------------------------------------------------ backfill

def _backfill_world(db):
    owner = make_user(db, teacher_status="approved")
    exam = _exam(db, owner)
    lesson = _lesson_course(db, owner, exam)
    general = make_course(db, owner, status="published")
    counting = TaxonomyTopic(profile_key="ort", part_key="math_1", key="math_1.count",
                             title={"ru": "Счёт и вычисления"}, aliases=["Устный счёт"], position=1)
    db.add(counting)
    [algebra] = make_topics(db, ORT_PROFILE, {"math_2": 1})
    db.commit()
    lesson_bank, exam_bank, general_bank = (make_bank(db, c, owner) for c in (lesson, exam, general))
    texts = {lesson_bank: ["СЧЕТ И ВЫЧИСЛЕНИЯ", "устный  счет", "Синоним math_2.t1", "Неизвестно", None],
             exam_bank: ["math_2.t1", "Неизвестно", "Неизвестно"], general_bank: ["Счёт и вычисления"]}
    for bank, ts in texts.items():
        for text in ts:
            make_question(db, bank, owner, topic=text)
    linked = make_question(db, exam_bank, owner, topic="math_2.t1", topic_id=algebra.id)
    return owner, exam, lesson, general, counting, algebra, linked


def test_backfill_dry_run_writes_nothing_then_applies_idempotently(db, client, admin):
    owner, exam, lesson, general, counting, algebra, linked = _backfill_world(db)
    r = client.post(BACKFILL, headers=auth(admin))  # dry run by default
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["dry_run"] and out["profile"] == "ort"
    assert out["totals"] == {"questions": 9, "with_topic": 8, "matched": 5, "unmatched": 3, "already_linked": 1,
                             "changed": 4}
    assert out["unmatched_texts"] == [{"text": "Неизвестно", "questions": 3}] and out["unmatched_texts_total"] == 1
    assert {c["course_id"] for c in out["courses"]} == {str(exam.id), str(lesson.id)}  # never the teacher course
    assert db.scalar(select(func.count()).select_from(BankQuestion).where(BankQuestion.topic_id.is_not(None))) == 1
    assert _audits(db, "taxonomy.topic_backfill") == 0
    r = client.post(BACKFILL + "?dry_run=false", headers=auth(admin))
    assert r.status_code == 200 and r.json()["totals"]["changed"] == 4 and not r.json()["dry_run"]
    db.expire_all()
    got = {q.topic: q.topic_id for q in db.scalars(select(BankQuestion).where(BankQuestion.topic.is_not(None)))
           if q.topic_id is not None}
    assert got["СЧЕТ И ВЫЧИСЛЕНИЯ"] == counting.id and got["устный  счет"] == counting.id  # ё = е, case, spaces
    assert got["Синоним math_2.t1"] == algebra.id and got["math_2.t1"] == algebra.id
    teacher_q = db.scalar(select(BankQuestion).where(BankQuestion.topic == "Счёт и вычисления"))
    assert teacher_q.topic_id is None  # the teacher course is never touched
    assert _audits(db, "taxonomy.topic_backfill") == 1
    row = db.scalar(select(AdminAuditLog).where(AdminAuditLog.action == "taxonomy.topic_backfill"))
    assert row.target_type == "taxonomy_topic" and row.details["changed"] == 4
    # idempotent: a second run changes nothing
    r = client.post(BACKFILL + "?dry_run=false", headers=auth(admin))
    assert r.json()["totals"]["changed"] == 0 and r.json()["totals"]["already_linked"] == 5
    teacher = make_user(db, teacher_status="approved")
    assert client.post(BACKFILL, headers=auth(teacher)).status_code == 403
    assert client.post("/api/v1/admin/taxonomy/nope/backfill", headers=auth(admin)).status_code == 404


def test_import_matching_reads_yo_as_ye(db):
    topic = TaxonomyTopic(profile_key="ort", part_key="math_1", key="math_1.c", title={"ru": "Счёт"}, position=1)
    db.add(topic)
    db.commit()
    m = topics_svc.matcher_for(db, ORT_PROFILE)
    assert m.match("счет") == topic.id and m.match(" СЧЁТ ") == topic.id and m.match("счеты") is None


# ------------------------------------------------------------------ privacy and leak guards

def test_the_plan_tables_are_deleted_with_the_account_and_exported(db):
    from app.lms.privacy import anonymize, export

    owner = make_user(db, teacher_status="approved")
    exam = _exam(db, owner)
    lesson = _lesson_course(db, owner, exam)
    m = make_module(db, lesson, owner)
    [t] = make_topics(db, ORT_PROFILE, {"reading": 1})
    student, other = make_user(db), make_user(db)
    for u in (student, other):
        db.add(StudyPlan(user_id=u.id, course_id=exam.id, weekly_minutes=120))
        db.add(TopicEstimate(user_id=u.id, course_id=exam.id, topic_id=t.id, n_answers=2))
    db.flush()
    for u in (student, other):
        db.add(StudyPlanModule(user_id=u.id, course_id=exam.id, module_id=m.id, lesson_course_id=lesson.id,
                               mark="start_here", position=1, reason={"weak": [str(t.id)]}))
    db.commit()
    sections = {s.name: s for s in export.sections()}
    for name in ("study_plans", "study_plan_modules", "topic_estimates"):
        rows = list(export._rows(sections[name], student.id))
        assert len(rows) == 1, name
    assert list(export._rows(sections["study_plans"], student.id))[0]["weekly_minutes"] == 120
    anonymize._scrub_enrollments(db, student.id, owner.id, clock.now())
    db.commit()
    for model in (StudyPlan, StudyPlanModule, TopicEstimate):
        assert db.scalar(select(func.count()).select_from(model).where(model.user_id == student.id)) == 0
        assert db.scalar(select(func.count()).select_from(model).where(model.user_id == other.id)) == 1


def test_coverage_and_gate_carry_counts_and_ids_only(db, client, admin):
    owner, exam, lesson, t, blocks, mods = _coverage_world(db)
    student = make_user(db, email="pupil.leak@test.example")
    v = db.get(AssessmentVersion, blocks["math_1"].published_version_id)
    make_attempt(db, blocks["math_1"], v, student, status="graded", submitted_at=clock.now())
    db.add(StudyPlan(user_id=student.id, course_id=exam.id, diagnostic_offered_at=clock.now()))
    db.commit()
    texts = [client.get(f"/api/v1/courses/{exam.id}/plan-coverage", headers=auth(owner)).text,
             client.get(GATE, headers=auth(admin)).text]
    for text in texts:
        assert student.id not in text and "pupil.leak" not in text and owner.id not in text
        assert "Placeholder" not in text  # no question text


def test_no_diagnostic_content_file_in_the_public_repo():
    """C.8: diagnostic items reach the platform over the import API only; the repo holds no bundle, CSV or JSON file
    of them (tests build synthetic items in code: `tests/lms/diag_fixtures.py`)."""
    root = Path(__file__).resolve().parents[3]
    skip = {"node_modules", ".git", "venv", ".venv", ".next", ".open-next", "__pycache__", ".claude", ".wrangler"}
    bad = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip]
        for name in filenames:
            if Path(name).suffix.lower() in (".zip", ".csv", ".json", ".xlsx", ".jsonl") and re.search(r"diag", name,
                                                                                                      re.I):
                bad.append(str((Path(dirpath) / name).relative_to(root)))
    assert bad == [], bad
