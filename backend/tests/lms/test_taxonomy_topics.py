"""G2 «topics in the DB» (docs/phases/COURSE_GENERALITY_AUDIT.md 4.3-4.4, 5 test 6).

The admin topic API (create / patch / archive / import, audited, platform admin only), the staff read (paginated,
profile staff only), module `topic_ids` (<= 10, same profile, live; 422 `topic_invalid`; archive keeps links), the
import alias mapping (ru and ky texts -> one id; ORT format unchanged), the analytics grouping by `topic_id` with the
text fallback equal to the pre-G2 output for unlinked data. The topic list here is synthetic (the approved ORT list
lives in the content studio, never in this public repo)."""
from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.lms.attempts import grading
from app.lms.attempts.models import AttemptItem
from app.lms.audit.models import AdminAuditLog
from app.lms.content.models import BankQuestion
from app.lms.core import clock
from app.lms.taxonomy import topics as topics_svc
from app.lms.taxonomy.models import ModuleTopic, TaxonomyTopic
from app.main import app
from tests.lms.factories import auth, enroll, make_course, make_user
from tests.lms.files_support import local_storage  # noqa: F401
from tests.lms.grading_support import CORRECT, grading_plan, make_world, new_attempt  # noqa: F401
from tests.lms.modules_support import link_to_ort_exam, make_module
from tests.lms.s3_support import clean_rate_limits, db  # noqa: F401

ADMIN = "/api/v1/admin/taxonomy/ort/topics"
READ = "/api/v1/taxonomy/ort/topics"

# a synthetic list in the studio's draft shape (`parts` -> rows with `id`, extra fields ignored)
DRAFT = {
    "version": "test", "profile": "ort", "notes": ["synthetic"],
    "parts": {
        "math_1": [
            {"id": "math_1.fractions", "title": {"en": "Fractions", "ru": "Дроби", "ky": "Бөлчөктөр"},
            "aliases": ["Арифметика: Дроби", "Арифметика: Бөлчөктөр"], "weight": {"ru": 3.0}, "diag_items": 2},
            {"id": "math_1.algebra", "title": {"en": "Algebra", "ru": "Алгебра: Выражения и степени",
                                                "ky": "Алгебра: Туюнтмалар жана даражалар"}, "aliases": []},
        ],
        "reading": [
            {"id": "reading.facts", "title": {"en": "Facts", "ru": "Точное понимание фактов",
                                              "ky": "Фактыларды так түшүнүү"}},
        ],
    },
    "gaps": [],
}


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def admin(db):
    return make_user(db, platform_admin=True)


def _topic(client, admin, key="t1", part="math_1", title=None, aliases=None, status=201):
    r = client.post(ADMIN, headers=auth(admin), json={"key": key, "part_key": part,
                                                     "title": title or {"ru": key.upper()}, "aliases": aliases or []})
    assert r.status_code == status, r.text
    return r.json()


def _audit(db, action):
    db.expire_all()
    return db.scalar(select(func.count()).select_from(AdminAuditLog).where(AdminAuditLog.action == action))


# ------------------------------------------------------------------ admin API

def test_admin_create_patch_archive_restore_audited(db, client, admin):
    t = _topic(client, admin, "math_1.fractions", title={"ru": "Дроби", "ky": "Бөлчөктөр", "en": "Fractions"},
               aliases=["  Арифметика:   Дроби ", "арифметика: дроби"])
    assert t["aliases"] == ["Арифметика: Дроби"] and t["position"] == 1 and t["archived_at"] is None
    assert _audit(db, "taxonomy.topic_create") == 1
    row = db.scalar(select(AdminAuditLog).where(AdminAuditLog.action == "taxonomy.topic_create"))
    assert row.target_type == "taxonomy_topic" and row.target_id == t["id"]
    # key taken, part outside the profile, a string of another topic, bad key, unknown profile, not an admin
    _topic(client, admin, "math_1.fractions", status=409)
    r = client.post(ADMIN, headers=auth(admin), json={"key": "x", "part_key": "chemistry", "title": {"ru": "X"}})
    assert r.status_code == 422 and r.json()["error"]["code"] == "part_invalid"
    r = client.post(ADMIN, headers=auth(admin), json={"key": "y", "part_key": "math_2", "title": {"ru": "ДРОБИ"}})
    assert r.status_code == 409 and r.json()["error"]["code"] == "topic_alias_conflict"
    r = client.post(ADMIN, headers=auth(admin), json={"key": "Bad Key", "part_key": "math_2", "title": {"ru": "Z"}})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_failed"
    r = client.post("/api/v1/admin/taxonomy/nope/topics", headers=auth(admin),
                    json={"key": "z", "part_key": "math_2", "title": {"ru": "Z"}})
    assert r.status_code == 404 and r.json()["error"]["code"] == "profile_not_found"
    teacher = make_user(db, teacher_status="approved")
    r = client.post(ADMIN, headers=auth(teacher), json={"key": "z", "part_key": "math_2", "title": {"ru": "Z"}})
    assert r.status_code == 403
    # patch: title and aliases; the key is read-only
    r = client.patch(f"{ADMIN}/{t['id']}", headers=auth(admin), json={"aliases": ["Дроби и проценты"]})
    assert r.status_code == 200 and r.json()["aliases"] == ["Дроби и проценты"]
    assert _audit(db, "taxonomy.topic_update") == 1
    r = client.patch(f"{ADMIN}/{t['id']}", headers=auth(admin), json={"key": "other"})
    assert r.status_code == 422
    r = client.patch(f"{ADMIN}/{t['id']}", headers=auth(admin), json={"aliases": ["Дроби и проценты"]})
    assert r.status_code == 200 and _audit(db, "taxonomy.topic_update") == 1  # no change, no audit row
    # archive (DELETE) is idempotent and never deletes; a restore checks the strings again
    r = client.delete(f"{ADMIN}/{t['id']}", headers=auth(admin))
    assert r.status_code == 200 and r.json()["archived_at"] is not None
    assert client.delete(f"{ADMIN}/{t['id']}", headers=auth(admin)).status_code == 200
    assert _audit(db, "taxonomy.topic_archive") == 1
    clash = _topic(client, admin, "math_2.fractions", part="math_2", title={"ru": "Дроби"})  # free while archived
    r = client.patch(f"{ADMIN}/{t['id']}", headers=auth(admin), json={"archived": False})
    assert r.status_code == 409 and r.json()["error"]["code"] == "topic_alias_conflict"
    client.delete(f"{ADMIN}/{clash['id']}", headers=auth(admin))
    r = client.patch(f"{ADMIN}/{t['id']}", headers=auth(admin), json={"archived": False})
    assert r.status_code == 200 and r.json()["archived_at"] is None
    assert _audit(db, "taxonomy.topic_restore") == 1
    assert db.scalar(select(func.count()).select_from(TaxonomyTopic)) == 2


def test_import_draft_dry_run_then_upsert(db, client, admin):
    r = client.post(f"{ADMIN}/import?dry_run=true", headers=auth(admin), json=DRAFT)
    assert r.status_code == 200, r.text
    assert r.json() == {"dry_run": True, "created": ["math_1.fractions", "math_1.algebra", "reading.facts"],
                        "updated": [], "unchanged": 0}
    assert db.scalar(select(func.count()).select_from(TaxonomyTopic)) == 0 and _audit(db, "taxonomy.topic_import") == 0
    r = client.post(f"{ADMIN}/import", headers=auth(admin), json=DRAFT)
    assert r.status_code == 200 and len(r.json()["created"]) == 3
    assert _audit(db, "taxonomy.topic_import") == 1
    # again: unchanged, no audit row; then one title changed
    r = client.post(f"{ADMIN}/import", headers=auth(admin), json=DRAFT)
    assert r.json()["unchanged"] == 3 and r.json()["created"] == [] and _audit(db, "taxonomy.topic_import") == 1
    changed = {**DRAFT, "parts": {**DRAFT["parts"], "reading": [
        {"id": "reading.facts", "title": {"en": "Facts!", "ru": "Точное понимание фактов"}}]}}
    r = client.post(f"{ADMIN}/import", headers=auth(admin), json=changed)
    assert r.json()["updated"] == ["reading.facts"] and r.json()["unchanged"] == 2
    # a file of another profile, a duplicate key, a clash between two rows: nothing written
    r = client.post(f"{ADMIN}/import", headers=auth(admin), json={**DRAFT, "profile": "nct"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "profile_mismatch"
    dup = {"topics": [{"key": "a", "part_key": "grammar", "title": {"ru": "A"}},
                      {"key": "a", "part_key": "grammar", "title": {"ru": "B"}}]}
    assert client.post(f"{ADMIN}/import", headers=auth(admin), json=dup).status_code == 422
    clash = {"topics": [{"key": "b", "part_key": "grammar", "title": {"ru": "Дроби"}}]}
    r = client.post(f"{ADMIN}/import", headers=auth(admin), json=clash)
    assert r.status_code == 409 and r.json()["error"]["code"] == "topic_alias_conflict"
    assert db.scalar(select(func.count()).select_from(TaxonomyTopic)) == 3


# ------------------------------------------------------------------ staff read

def test_staff_read_scoped_and_paginated(db, client, admin):
    client.post(f"{ADMIN}/import", headers=auth(admin), json=DRAFT)
    w = make_world(db)
    link_to_ort_exam(db, w.course, w.teacher)
    general_teacher = make_user(db, teacher_status="approved")
    make_course(db, general_teacher, status="published")
    # the staff of an ORT lesson course read; a student, a general teacher and an outsider do not
    assert client.get(READ, headers=auth(w.teacher)).status_code == 200
    assert client.get(READ, headers=auth(w.student)).status_code == 403
    assert client.get(READ, headers=auth(general_teacher)).status_code == 403
    assert client.get("/api/v1/taxonomy/nope/topics", headers=auth(admin)).status_code == 404
    # pagination in list order, part filter
    r = client.get(READ, headers=auth(w.teacher), params={"limit": 2}).json()
    assert [t["key"] for t in r["items"]] == ["math_1.fractions", "math_1.algebra"] and r["next_cursor"]
    r2 = client.get(READ, headers=auth(w.teacher), params={"limit": 2, "cursor": r["next_cursor"]}).json()
    assert [t["key"] for t in r2["items"]] == ["reading.facts"] and r2["next_cursor"] is None
    r = client.get(READ, headers=auth(w.teacher), params={"part": "reading"}).json()
    assert [t["key"] for t in r["items"]] == ["reading.facts"]
    assert client.get(READ, headers=auth(w.teacher), params={"part": "chemistry"}).status_code == 422
    # archived: hidden; admins may ask for them, staff may not
    tid = next(t["id"] for t in client.get(READ, headers=auth(admin)).json()["items"] if t["key"] == "reading.facts")
    client.delete(f"{ADMIN}/{tid}", headers=auth(admin))
    assert len(client.get(READ, headers=auth(w.teacher), params={"include_archived": True}).json()["items"]) == 2
    assert len(client.get(READ, headers=auth(admin), params={"include_archived": True}).json()["items"]) == 3


# ------------------------------------------------------------------ module topic_ids

def _ids(client, admin):
    return {t["key"]: t["id"] for t in client.get(READ, headers=auth(admin), params={"limit": 100}).json()["items"]}


def test_module_topics_profile_scoped_and_archive_keeps_links(db, client, admin):
    client.post(f"{ADMIN}/import", headers=auth(admin), json=DRAFT)
    ids = _ids(client, admin)
    w = make_world(db)
    exam = link_to_ort_exam(db, w.course, w.teacher)
    base = f"/api/v1/courses/{w.course.id}/modules"
    r = client.post(base, headers=auth(w.teacher),
                    json={"title": {"en": "Fractions"}, "topic_ids": [ids["math_1.fractions"], ids["math_1.algebra"]]})
    assert r.status_code == 201, r.text
    mid = r.json()["id"]
    assert r.json()["topic_ids"] == [ids["math_1.fractions"], ids["math_1.algebra"]]
    staff = client.get(base, headers=auth(w.teacher)).json()["modules"]
    assert staff[0]["topic_ids"] == [ids["math_1.fractions"], ids["math_1.algebra"]]
    # the exam course itself accepts the same topics
    r = client.post(f"/api/v1/courses/{exam.id}/modules", headers=auth(w.teacher),
                    json={"title": {"en": "Facts"}, "topic_ids": [ids["reading.facts"]]})
    assert r.status_code == 201 and r.json()["topic_ids"] == [ids["reading.facts"]]
    exam_mid = r.json()["id"]
    # unknown, another profile's, more than ten: 422 topic_invalid
    other = TaxonomyTopic(profile_key="nct", part_key="x", key="nct.x", title={"ru": "X"}, aliases=[], position=1)
    db.add(other)
    db.commit()
    for bad in ([str(uuid.uuid4())], [str(other.id)], [ids["math_1.fractions"]] + [str(uuid.uuid4()) for _ in range(10)]):
        r = client.patch(f"{base}/{mid}", headers=auth(w.teacher), json={"topic_ids": bad})
        assert r.status_code == 422 and r.json()["error"]["code"] == "topic_invalid", r.text
    # archive keeps the link (and a resend of the stored list), but a new link to an archived topic is refused
    client.delete(f"{ADMIN}/{ids['math_1.algebra']}", headers=auth(admin))
    staff = client.get(base, headers=auth(w.teacher)).json()["modules"]
    assert ids["math_1.algebra"] in staff[0]["topic_ids"]
    r = client.patch(f"{base}/{mid}", headers=auth(w.teacher),
                     json={"topic_ids": [ids["math_1.fractions"], ids["math_1.algebra"]]})
    assert r.status_code == 200
    r = client.patch(f"/api/v1/courses/{exam.id}/modules/{exam_mid}", headers=auth(w.teacher),
                     json={"topic_ids": [ids["math_1.algebra"]]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "topic_invalid"
    # no rules bump for a topics-only change; [] clears
    rv = db.execute(select(ModuleTopic)).all()
    assert len(rv) == 3
    r = client.patch(f"{base}/{mid}", headers=auth(w.teacher), json={"topic_ids": []})
    assert r.status_code == 200 and r.json()["topic_ids"] == [] and r.json()["rules_version"] == 1
    # duplicating a module copies its links
    client.patch(f"{base}/{mid}", headers=auth(w.teacher), json={"topic_ids": [ids["math_1.fractions"]]})
    r = client.post(f"{base}/{mid}/duplicate", headers=auth(w.teacher))
    assert r.status_code in (200, 201), r.text
    assert r.json()["topic_ids"] == [ids["math_1.fractions"]]


def test_general_course_has_no_topics(db, client, admin):
    client.post(f"{ADMIN}/import", headers=auth(admin), json=DRAFT)
    ids = _ids(client, admin)
    w = make_world(db)
    base = f"/api/v1/courses/{w.course.id}/modules"
    r = client.post(base, headers=auth(w.teacher), json={"title": {"en": "x"}, "topic_ids": [ids["reading.facts"]]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "topic_invalid"
    r = client.post(base, headers=auth(w.teacher), json={"title": {"en": "x"}, "topic_ids": []})
    assert r.status_code == 201 and r.json()["topic_ids"] == []
    # questions of a general course never link, whatever their text
    bank = w.bank
    r = client.post(f"/api/v1/courses/{w.course.id}/banks/{bank.id}/questions", headers=auth(w.teacher),
                    json={"type": "single_choice", "language": "en", "stem": "2+2?", "default_points": 1,
                          "topic": "Дроби", "data": {"choices": [{"id": "A", "text": "3"}, {"id": "B", "text": "4"}],
                                                     "correct": "B"}})
    assert r.status_code == 201, r.text
    assert r.json()["topic_id"] is None


# ------------------------------------------------------------------ question linking (API, import)

def test_question_api_links_by_title_or_alias_case_folded(db, client, admin):
    client.post(f"{ADMIN}/import", headers=auth(admin), json=DRAFT)
    ids = _ids(client, admin)
    w = make_world(db)
    link_to_ort_exam(db, w.course, w.teacher)
    url = f"/api/v1/courses/{w.course.id}/banks/{w.bank.id}/questions"
    body = {"type": "single_choice", "language": "en", "stem": "2+2?", "default_points": 1,
            "data": {"choices": [{"id": "A", "text": "3"}, {"id": "B", "text": "4"}], "correct": "B"}}
    got = {}
    for text in ("Дроби", "БӨЛЧӨКТӨР", "Арифметика:  бөлчөктөр", "math_1.fractions", "Дроби и проценты", None):
        r = client.post(url, headers=auth(w.teacher), json={**body, "topic": text})
        assert r.status_code == 201, r.text
        got[text] = r.json()["topic_id"]
    assert {got[t] for t in ("Дроби", "БӨЛЧӨКТӨР", "Арифметика:  бөлчөктөр", "math_1.fractions")} == \
        {ids["math_1.fractions"]}
    assert got["Дроби и проценты"] is None and got[None] is None
    # a meta edit follows the text
    qid = next(q.id for q in db.scalars(select(BankQuestion).where(BankQuestion.topic == "Дроби")))
    r = client.patch(f"/api/v1/courses/{w.course.id}/questions/{qid}", headers=auth(w.teacher),
                     json={"meta": {"topic": "Точное понимание фактов"}})
    assert r.status_code == 200, r.text
    db.expire_all()
    assert str(db.get(BankQuestion, qid).topic_id) == ids["reading.facts"]


@pytest.mark.usefixtures("local_storage")
async def test_bundle_import_maps_aliases_format_unchanged(db, admin):
    from tests.lms.test_import_api import imp, zbytes

    client = TestClient(app)
    client.post(f"{ADMIN}/import", headers=auth(admin), json=DRAFT)
    ids = _ids(client, admin)
    from tests.lms.content_support import world

    w = world(db, languages=("ru", "ky", "en"))
    w.course.template_key, w.course.template_version = "ort", 1
    db.commit()
    res = await imp(w.O, w.cid, zbytes(), exam_type="full_main")
    assert res.status_code == 200 and res.json()["ok"], res.text
    db.expire_all()
    rows = db.execute(select(BankQuestion.topic, BankQuestion.topic_id)).all()
    assert len(rows) == 150
    linked = {(t, str(tid) if tid else None) for t, tid in rows}
    assert ("Алгебра: Выражения и степени", ids["math_1.algebra"]) in linked
    assert ("Точное понимание фактов", ids["reading.facts"]) in linked
    assert all(tid is None for t, tid in linked if t not in ("Алгебра: Выражения и степени",
                                                               "Точное понимание фактов"))
    # the text stays as imported (format unchanged); a re-import keeps the links
    n = sum(1 for t, _ in rows if t in ("Алгебра: Выражения и степени", "Точное понимание фактов"))
    assert n >= 2
    res = await imp(w.O, w.cid, zbytes(), exam_type="full_main")
    assert res.json()["ok"]
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(BankQuestion).where(BankQuestion.topic_id.is_not(None))) == n


# ------------------------------------------------------------------ analytics

T0 = clock.now() - timedelta(days=1)
WRONG = {"sc": {"choice_id": "A"}, "num": {"value": "1"}}


def _submit(db, w, responses, minutes):
    att = new_attempt(db, w, responses=responses, attempt_no=minutes)
    stamped = [k + 1 for k, name in enumerate(w.questions) if name in responses]
    db.query(AttemptItem).filter(AttemptItem.attempt_id == att.id, AttemptItem.position.in_(stamped)).update(
        {"answered_at": T0 + timedelta(minutes=minutes) - timedelta(seconds=30)}, synchronize_session=False)
    db.commit()
    grading.finalize(db, att.id, reason="manual", now=T0 + timedelta(minutes=minutes))
    db.commit()


@pytest.mark.usefixtures("grading_plan")
def test_progress_by_topic_id_with_text_fallback(db, client, admin):
    w = make_world(db)
    link_to_ort_exam(db, w.course, w.teacher)
    texts = {"sc": "Дроби", "num": "Бөлчөктөр", "ma": "Дроби"}
    for name, q in w.questions.items():
        q.section = "s1"
        q.topic = texts.get(name, "Алканы")
    db.commit()
    _submit(db, w, {**CORRECT, **WRONG}, 1)
    url = f"/api/v1/courses/{w.course.id}/my/progress"
    before = client.get(url, headers=auth(w.student)).json()
    assert {t["topic"] for t in before["by_topic"]} == {"Дроби", "Бөлчөктөр", "Алканы"}
    assert all(t["topic_id"] is None for t in before["by_topic"])
    # topics exist but nothing is linked yet: byte-for-byte the same output
    client.post(f"{ADMIN}/import", headers=auth(admin), json=DRAFT)
    assert client.get(url, headers=auth(w.student)).json() == before
    # link (as an import or the backfill does): the ru and ky texts become one topic, titled in the course language
    m = topics_svc.matcher_for(db, topics_svc.get_profile("ort"))
    for q in w.questions.values():
        q.topic_id = m.match(q.topic)
    db.commit()
    after = client.get(url, headers=auth(w.student)).json()
    fid = _ids(client, admin)["math_1.fractions"]
    by = {(t["topic_id"], t["topic"]): t for t in after["by_topic"]}
    assert set(by) == {(fid, "Fractions"), (None, "Алканы")}
    merged = by[(fid, "Fractions")]
    parts = [t for t in before["by_topic"] if t["topic"] in ("Дроби", "Бөлчөктөр")]
    assert merged["total"] == sum(t["total"] for t in parts)
    assert merged["graded"] == sum(t["graded"] for t in parts)
    assert merged["correct"] == sum(t["correct"] for t in parts)
    assert after["by_section"] == before["by_section"]
    assert by[(None, "Алканы")] == next(t for t in before["by_topic"] if t["topic"] == "Алканы")


def test_enrolled_assistant_reads(db, client, admin):
    w = make_world(db)
    link_to_ort_exam(db, w.course, w.teacher)
    a = make_user(db)
    enroll(db, w.course, a, "assistant", source="staff_add")
    assert client.get(READ, headers=auth(a)).status_code == 200
