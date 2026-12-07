"""Diagnostic slice D2 (docs/phases/DIAGNOSTIC_ONBOARDING_DESIGN.md Part D row D2, C.0 (b), C.3, C.4, C.6, C.10).

The `kind: diagnostic` bundle import (one block per part, quiz banks, topic links, the coverage report, 409 by (form,
part), re-upload by stored ids), the student's set (continuous start = resume / next block / done / missing, skip,
honest minutes, the flag), the engine rules the blocks rely on (untimed, never swept, `allowed_attempts = 1`,
unanswered never wrong, keys only for answered items, no grade event), the exclusions (the diagnostic never appears in
any list, the forecast, mistakes, saved, progress, practice facets: asserted on the JSON), the measured median minutes
(300 s gap cap), the funnel numbers the admin gate reads, and D3's hook point. Every item is synthetic (C.8)."""
from __future__ import annotations

import json
import uuid
from datetime import timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.config import settings
from app.lms.assessments.models import Assessment, AssessmentItem, AssessmentSection, AssessmentVersion
from app.lms.assignments.models import Assignment
from app.lms.attempts.models import Attempt, AttemptItem
from app.lms.content.models import BankQuestion, QuestionBank
from app.lms.core import clock
from app.lms.core.models import utcnow
from app.lms.diagnostic import hooks as diag_hooks
from app.lms.diagnostic import service as diag_svc
from app.lms.grading.models import Submission
from app.lms.organizations.defaults import ensure_platform_org
from app.lms.organizations.ids import platform_org_id
from app.lms.plans import ids as plan_ids
from app.lms.plans.models import StudyPlan
from app.lms.statistics import compute as stats_compute
from app.lms.taxonomy.profiles.ort import ORT_PROFILE
from app.main import app
from tests.lms.diag_fixtures import diagnostic_rows, make_diagnostic_zip, make_topics
from tests.lms.factories import auth, make_bank, make_course, make_question, make_user
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401

PARTS = ORT_PROFILE.part_keys
PER_PART = {"math_1": 2, "math_2": 2, "analogies": 1, "reading": 2, "grammar": 2}
DIAG = "/courses/{}/plan/diagnostic"


@pytest.fixture(autouse=True)
def flags_on(monkeypatch):
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "on")
    monkeypatch.setattr(settings, "LMS_EXAM_SPACE", "on")


class W:
    pass


def world(db, lang="ru"):
    ensure_platform_org(db.connection())
    db.commit()
    w = W()
    w.admin = make_user(db, platform_admin=True, teacher_status="approved", display_name="Admin")
    w.exam = make_course(
        db, w.admin, title={lang: "ОРТ"}, languages=[lang], default_language=lang, status="published",
        visibility="catalog", enrollment_mode="open", organization_id=platform_org_id(), template_key="ort",
        template_version=1, template_locked=True, template_settings={"language": lang}, published_at=utcnow(),
        listing="listed")
    w.lc = make_course(db, w.admin, title={lang: "Подготовка"}, languages=[lang], default_language=lang,
                       status="published", visibility="catalog", enrollment_mode="open",
                       organization_id=platform_org_id(), published_at=utcnow(), listing="listed",
                       exam_course_id=w.exam.id)
    w.topics = make_topics(db, ORT_PROFILE, PER_PART, diag_items={"analogies.t1": 3})
    return w


async def upload(user, cid, data: bytes, *, commit=True, language="ru", **form):
    h = auth(user)
    h["x-forwarded-for"] = f"10.{uuid.uuid4().int % 250}.3.3, 10.255.255.1"
    path = f"/api/v1/courses/{cid}/imports" + ("" if commit else "/preview")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        return await c.post(path, files={"file": ("diag.zip", data, "application/zip")},
                            data={"language": language, **form}, headers=h)


async def imported(w, **kw):
    r = await upload(w.admin, w.exam.id, make_diagnostic_zip(diagnostic_rows(w.topics, **kw)))
    assert r.status_code == 200, r.text
    rep = r.json()
    assert rep["ok"] and rep["committed"], rep
    return rep


def blocks_of(db, w, form=1) -> dict:
    db.expire_all()
    return {a.diagnostic_part: a for a in db.execute(select(Assessment).where(
        Assessment.course_id == w.exam.id, Assessment.placement == "diagnostic", Assessment.diagnostic_form == form,
        Assessment.deleted_at.is_(None))).scalars()}


async def join(api, db, w):
    user = make_user(db, display_name="Student")
    r = await api.call(user, "POST", f"/courses/{w.exam.id}/join")
    assert r.status_code == 200, r.text
    return user


async def answer(api, user, attempt_id, position, response):
    r = await api.call(user, "PUT", f"/attempts/{attempt_id}/answers",
                       json={"answers": [{"position": position, "response": response, "client_ts": position}]})
    assert r.status_code == 200, r.text


async def submit(api, user, attempt_id):
    r = await api.call(user, "POST", f"/attempts/{attempt_id}/submit", json={})
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------ import

async def test_import_preview_then_commit_creates_one_block_per_part(db):
    w = world(db)
    data = make_diagnostic_zip(diagnostic_rows(w.topics), titles={"math_1": "Диагностика: Математика 1"})
    pr = await upload(w.admin, w.exam.id, data, commit=False)
    assert pr.status_code == 200, pr.text
    rep = pr.json()
    assert rep["ok"] and not rep["committed"]
    d = rep["diagnostic"]
    assert d["form"] == 1 and [b["part"] for b in d["blocks"]] == list(PARTS)
    assert all(b["assessment_id"] is None for b in d["blocks"])
    assert [b["items"] for b in d["blocks"]] == [4, 4, 3, 4, 4]
    assert all(c["items"] == c["planned"] for c in d["coverage"]) and d["items_without_topic"] == 0
    assert d["parts_missing"] == [] and rep["warnings"] == []
    assert not blocks_of(db, w)  # the preview writes nothing

    r = await upload(w.admin, w.exam.id, data)
    assert r.status_code == 200, r.text
    rep = r.json()
    assert rep["ok"] and rep["committed"] and len(rep["banks"]) == 5
    blocks = blocks_of(db, w)
    assert set(blocks) == set(PARTS)
    ids = {b["part"]: b["assessment_id"] for b in rep["diagnostic"]["blocks"]}
    for part, a in blocks.items():
        assert str(a.id) == ids[part]
        assert (a.status, a.preset, a.navigation, a.allowed_attempts, a.access_tier) == (
            "published", "none", "free", 1, "free")
        assert a.diagnostic_form == 1 and a.show_correct_answers and a.shuffle_choices and not a.is_practice
        assert a.results_policy == "after_submit" and a.languages == ["ru"]
        sec = db.execute(select(AssessmentSection).where(AssessmentSection.assessment_id == a.id)).scalar_one()
        assert sec.time_limit_s is None and sec.key == part  # untimed
        # its own quiz bank, no quiz assignment (no gradebook row, no assignment list)
        bank = db.execute(select(QuestionBank).where(QuestionBank.assessment_id == a.id)).scalar_one()
        assert bank.source_id is None and bank.course_id == w.exam.id
        assert db.scalar(select(func.count()).select_from(Assignment).where(Assignment.assessment_id == a.id)) == 0
        qs = db.execute(select(BankQuestion).where(BankQuestion.bank_id == bank.id)).scalars().all()
        assert qs and all(q.section == part and q.topic_id is not None for q in qs)
        assert all(q.source_ref.startswith("diag_test_f1:" + part) for q in qs)
    assert blocks["math_1"].title == {"ru": "Диагностика: Математика 1"}
    # reading: two passages, two questions each; math_2: the figure became an image
    reading = db.execute(select(AssessmentItem).where(AssessmentItem.assessment_id == blocks["reading"].id)).scalars().all()
    assert sum(1 for i in reading if i.kind == "passage") == 2 and sum(1 for i in reading if i.kind == "question") == 4
    v = db.get(AssessmentVersion, blocks["math_2"].published_version_id)
    assert v.item_count == 4
    by_key = {t.key: t for t in w.topics}
    q1 = db.execute(select(BankQuestion).where(BankQuestion.source_ref == "diag_test_f1:math_1.t1#1")).scalar_one()
    assert q1.topic_id == by_key["math_1.t1"].id and q1.type == "comparison"


async def test_block_follows_the_row_section_and_topic_follows_the_key(db):
    """A math_1-list topic lands in the М1 block even when another bank item of that topic has section math_2; the
    question's topic is its `diag_topic_id`, whatever its section (an answer feeds its topic regardless of section)."""
    w = world(db)
    t = next(t for t in w.topics if t.key == "math_1.t1")
    other = make_bank(db, w.exam, w.admin, title="Lesson checks")
    m2 = make_question(db, other, w.admin, language="ru", section="math_2", topic=t.title["ru"], topic_id=t.id)
    await imported(w)
    blocks = blocks_of(db, w)
    db.expire_all()
    diag_qs = db.execute(select(BankQuestion).where(BankQuestion.topic_id == t.id,
                                                    BankQuestion.bank_id != other.id)).scalars().all()
    assert len(diag_qs) == 2 and {q.section for q in diag_qs} == {"math_1"}
    bank_m1 = db.execute(select(QuestionBank).where(QuestionBank.assessment_id == blocks["math_1"].id)).scalar_one()
    assert {q.bank_id for q in diag_qs} == {bank_m1.id}
    assert db.get(BankQuestion, m2.id).topic_id == t.id  # the same topic id across sections


async def test_import_coverage_warnings_never_refuse(db):
    w = world(db)
    rows = diagnostic_rows(w.topics, items_of={"math_2.t1": 1})
    rows = [r for r in rows if r["section"] != "grammar"]
    rows[0]["diag_topic_id"], rows[0]["topic"] = "no.such.topic", "Нет такой темы"
    r = await upload(w.admin, w.exam.id, make_diagnostic_zip(rows))
    assert r.status_code == 200, r.text
    rep = r.json()
    assert rep["ok"] and rep["committed"]
    codes = {i["code"] for i in rep["warnings"]}
    assert {"diag_under_covered", "topic_unmatched", "part_missing"} <= codes
    d = rep["diagnostic"]
    assert d["parts_missing"] == ["grammar"] and d["items_without_topic"] == 1
    cov = {c["key"]: c for c in d["coverage"]}
    assert cov["math_2.t1"] == {**cov["math_2.t1"], "items": 1, "planned": 2}
    assert cov["math_1.t1"]["items"] == 1 and cov["grammar.t1"]["items"] == 0
    under = {i["params"]["topic"] for i in rep["warnings"] if i["code"] == "diag_under_covered"}
    assert under == {"math_2.t1", "math_1.t1"}  # grammar is reported as a missing part, not per topic
    unmatched = next(i for i in rep["warnings"] if i["code"] == "topic_unmatched")
    assert unmatched["params"]["rows"] == [1] and unmatched["params"]["count"] == 1
    assert set(blocks_of(db, w)) == set(PARTS) - {"grammar"}


async def test_second_upload_of_a_form_is_409_unless_the_manifest_names_the_blocks(db):
    w = world(db)
    rep = await imported(w)
    ids = {b["part"]: b["assessment_id"] for b in rep["diagnostic"]["blocks"]}
    before = {p: a.published_version_id for p, a in blocks_of(db, w).items()}

    r = await upload(w.admin, w.exam.id, make_diagnostic_zip(diagnostic_rows(w.topics)))
    assert r.status_code == 409 and r.json()["error"]["code"] == "diagnostic_exists", r.text
    assert {b["part"]: b["assessment_id"] for b in r.json()["error"]["details"]["blocks"]} == ids
    pr = await upload(w.admin, w.exam.id, make_diagnostic_zip(diagnostic_rows(w.topics)), commit=False)
    assert pr.status_code == 409  # the preview says it too

    wrong = dict(ids, math_1=str(uuid.uuid4()))
    r = await upload(w.admin, w.exam.id, make_diagnostic_zip(diagnostic_rows(w.topics), assessments=wrong))
    assert r.status_code == 200 and not r.json()["ok"]
    assert {e["code"] for e in r.json()["errors"]} == {"diagnostic_assessment_mismatch"}

    # same content, stored ids named: nothing changes (no new version)
    r = await upload(w.admin, w.exam.id, make_diagnostic_zip(diagnostic_rows(w.topics), assessments=ids))
    assert r.status_code == 200 and r.json()["committed"], r.text
    after = blocks_of(db, w)
    assert {p: a.published_version_id for p, a in after.items()} == before
    assert all(b["replaces"] for b in r.json()["diagnostic"]["blocks"])

    # changed stems: the same blocks get a new version; no duplicate questions
    r = await upload(w.admin, w.exam.id,
                     make_diagnostic_zip(diagnostic_rows(w.topics, stem_tag=" (v2)"), assessments=ids))
    assert r.status_code == 200 and r.json()["committed"], r.text
    after = blocks_of(db, w)
    assert {p: str(a.id) for p, a in after.items()} == ids
    assert after["math_2"].published_version_id != before["math_2"]
    assert after["math_1"].published_version_id == before["math_1"]  # comparisons have no stem
    n = db.scalar(select(func.count()).select_from(BankQuestion).join(
        QuestionBank, QuestionBank.id == BankQuestion.bank_id).where(QuestionBank.assessment_id.in_(
            [uuid.UUID(i) for i in ids.values()])))
    assert n == 19


async def test_import_refused_outside_an_exam_course_and_for_unknown_parts(db):
    w = world(db)
    plain = make_course(db, w.admin, languages=["ru"], default_language="ru")
    r = await upload(w.admin, plain.id, make_diagnostic_zip(diagnostic_rows(w.topics)))
    assert r.status_code == 200 and not r.json()["ok"]
    assert [e["code"] for e in r.json()["errors"]] == ["diagnostic_not_supported"]
    rows = diagnostic_rows(w.topics)
    rows[0]["section"] = "biology"
    rows[0]["column_a"] = rows[0]["column_b"] = ""
    rows[0].update(stem="s", option_a="a", option_b="b", option_c="c", option_d="d", correct_option="A")
    r = await upload(w.admin, w.exam.id, make_diagnostic_zip(rows))
    assert r.status_code == 200 and not r.json()["ok"]
    assert {e["code"] for e in r.json()["errors"]} == {"diagnostic_part_unknown"}
    assert not blocks_of(db, w)
    # a JSONL questions file is a diagnostic-only extension
    data = make_diagnostic_zip(diagnostic_rows(w.topics), extra_manifest={"kind": None})
    r = await upload(w.admin, w.exam.id, data)
    assert r.status_code == 200 and {e["code"] for e in r.json()["errors"]} == {"questions_file_unsupported"}
    # a student cannot import
    student = make_user(db)
    r = await upload(student, w.exam.id, make_diagnostic_zip(diagnostic_rows(w.topics)))
    assert r.status_code in (403, 404)


# ------------------------------------------------------------------ the student's set

async def test_generic_start_route_never_starts_a_diagnostic_block(api, db, monkeypatch):
    w = world(db)
    await imported(w)
    blocks = blocks_of(db, w)
    st = await join(api, db, w)
    for mode in ("off", "on"):
        monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", mode)
        r = await api.call(st, "POST", f"/courses/{w.exam.id}/assessments/{blocks['grammar'].id}/attempts")
        assert r.status_code == 404 and r.json()["error"]["code"] == "assessment_not_found"
        r = await api.call(st, "GET", f"/courses/{w.exam.id}/assessments/{blocks['grammar'].id}")  # no lobby either
        assert r.status_code == 404
    assert db.scalar(select(func.count()).select_from(Attempt).where(Attempt.user_id == st.id)) == 0


async def test_continuous_start_resume_next_block_and_done(api, db):
    w = world(db)
    await imported(w)
    blocks = blocks_of(db, w)
    st = await join(api, db, w)

    r = await api.call(st, "GET", DIAG.format(w.exam.id))
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["available"] and s["state"] == "none" and s["form"] == 1 and s["forms"] == 1
    assert [b["part"] for b in s["blocks"]] == list(PARTS) and s["next_part"] == "math_1"
    spec = ORT_PROFILE.diagnostic
    want = [spec.minutes(p, n) for p, n in zip(PARTS, (4, 4, 3, 4, 4))]  # honest minutes per block (estimate)
    assert [b["minutes"] for b in s["blocks"]] == want and {b["minutes_source"] for b in s["blocks"]} == {"estimate"}
    assert s["remaining_blocks"] == 5 and s["remaining_minutes"] == sum(want)
    plan = db.get(StudyPlan, (st.id, w.exam.id))
    assert plan is not None and plan.diagnostic_offered_at is not None and plan.diagnostic_state == "none"

    r = await api.call(st, "POST", DIAG.format(w.exam.id) + "/start")
    assert r.status_code == 201, r.text
    b1 = r.json()
    assert (b1["part"], b1["block_no"], b1["blocks_total"], b1["created"]) == ("math_1", 1, 5, True)
    assert b1["next"]["part"] == "math_2" and b1["remaining_blocks"] == 5
    att1 = b1["attempt"]
    assert att1["assessment_id"] == str(blocks["math_1"].id) and att1["deadline_at"] is None
    assert att1["navigation"] == "free"

    # save and exit, then the same call resumes the open block
    await answer(api, st, att1["id"], 1, {"choice": "C"})
    r = await api.call(st, "POST", DIAG.format(w.exam.id) + "/start")
    assert r.status_code == 200 and r.json()["attempt"]["id"] == att1["id"] and not r.json()["created"]

    await submit(api, st, att1["id"])
    db.expire_all()
    items = db.execute(select(AttemptItem).where(AttemptItem.attempt_id == uuid.UUID(att1["id"]))
                       .order_by(AttemptItem.position)).scalars().all()
    assert items[0].correctness == "correct"
    assert [i.correctness for i in items[1:]] == ["unanswered"] * 3  # never `incorrect`
    plan_out = (await api.call(st, "GET", f"/courses/{w.exam.id}/plan")).json()  # D3 rebuilt it on finalize
    assert plan_out["diagnostic"]["state"] == "partial" and plan_out["diagnostic"]["form"] == 1
    from app.lms.plans.models import TopicEstimate

    db.expire_all()
    t1 = next(t for t in w.topics if t.key == "math_1.t1")
    est = db.get(TopicEstimate, (st.id, w.exam.id, t1.id))  # the plan reads the diagnostic answers (D3)
    assert est is not None and est.n_diag == 1 and est.n_answers == 1  # the 3 blank items are no evidence

    # continuous: the same call opens the next block
    r = await api.call(st, "POST", DIAG.format(w.exam.id) + "/start")
    assert r.status_code == 201 and r.json()["part"] == "math_2" and r.json()["block_no"] == 2
    att2 = r.json()["attempt"]
    await answer(api, st, att2["id"], 1, {"choice_id": "A"})  # wrong
    await submit(api, st, att2["id"])

    # stop between blocks; later the set resumes at the next block
    s = (await api.call(st, "GET", DIAG.format(w.exam.id))).json()
    assert s["state"] == "partial" and s["next_part"] == "analogies" and s["remaining_blocks"] == 3
    done1 = s["blocks"][0]
    assert (done1["status"], done1["answered"], done1["correct"]) == ("done", 1, 1)
    assert (s["blocks"][1]["answered"], s["blocks"][1]["correct"]) == (1, 0)
    assert s["blocks"][2]["status"] == "not_started" and s["blocks"][2]["answered"] is None

    for part in PARTS[2:]:
        r = await api.call(st, "POST", DIAG.format(w.exam.id) + "/start")
        assert r.status_code == 201 and r.json()["part"] == part, r.text
        if part == "grammar":
            assert r.json()["next"] is None and r.json()["remaining_blocks"] == 1
        await submit(api, st, r.json()["attempt"]["id"])  # all blank: every item unanswered, nothing wrong

    r = await api.call(st, "POST", DIAG.format(w.exam.id) + "/start")
    assert r.status_code == 409 and r.json()["error"]["code"] == "diagnostic_done"
    s = (await api.call(st, "GET", DIAG.format(w.exam.id))).json()
    assert s["state"] == "done" and s["remaining_blocks"] == 0 and s["next_part"] is None
    plan_out = (await api.call(st, "GET", f"/courses/{w.exam.id}/plan")).json()
    assert plan_out["diagnostic"]["state"] == "done" and not plan_out["diagnostic"]["retake_allowed"]
    assert [b["assessment_id"] for b in plan_out["diagnostic"]["blocks"]] == [b["assessment_id"] for b in s["blocks"]]
    wrong = db.scalar(select(func.count()).select_from(AttemptItem).join(Attempt, Attempt.id == AttemptItem.attempt_id)
                      .where(Attempt.user_id == st.id, AttemptItem.correctness == "incorrect"))
    assert wrong == 1  # only the one wrong answer; every blank item is `unanswered`

    # no retake on the same form, and the generic start route never starts a diagnostic block (404, even with the flag
    # on): only `/plan/diagnostic/start` does
    r = await api.call(st, "POST", f"/courses/{w.exam.id}/assessments/{blocks['math_1'].id}/attempts")
    assert r.status_code == 404 and r.json()["error"]["code"] == "assessment_not_found"


async def test_review_shows_keys_only_for_answered_items_and_no_grade_event(api, db):
    w = world(db)
    await imported(w)
    st = await join(api, db, w)
    att = (await api.call(st, "POST", DIAG.format(w.exam.id) + "/start")).json()["attempt"]
    await answer(api, st, att["id"], 2, {"choice": "A"})
    await submit(api, st, att["id"])
    r = await api.call(st, "GET", f"/attempts/{att['id']}/review")
    assert r.status_code == 200, r.text
    items = {i["position"]: i for i in r.json()["items"]}
    assert items[2].get("key") is not None
    assert all(items[p].get("key") is None for p in (1, 3, 4))
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(Submission).where(
        Submission.user_id == st.id)) == 0  # the gradebook hook returned early


async def test_untimed_block_is_never_swept_and_resumes_days_later(api, db):
    from app.lms.attempts import sweep

    w = world(db)
    await imported(w)
    st = await join(api, db, w)
    att = (await api.call(st, "POST", DIAG.format(w.exam.id) + "/start")).json()["attempt"]
    later = clock.now() + timedelta(days=30)
    assert uuid.UUID(att["id"]) not in sweep.expired_ids(db, later, 1000)
    sweep.run_sweep()
    db.expire_all()
    assert db.get(Attempt, uuid.UUID(att["id"])).status == "in_progress"
    r = await api.call(st, "POST", DIAG.format(w.exam.id) + "/start")
    assert r.status_code == 200 and r.json()["attempt"]["id"] == att["id"]


async def test_skip_then_start_and_the_rules_of_the_routes(api, db, monkeypatch):
    w = world(db)
    st = await join(api, db, w)
    # no diagnostic imported yet: nothing to take
    s = (await api.call(st, "GET", DIAG.format(w.exam.id))).json()
    assert not s["available"] and s["blocks"] == [] and s["state"] == "none"
    r = await api.call(st, "POST", DIAG.format(w.exam.id) + "/start")
    assert r.status_code == 409 and r.json()["error"]["code"] == "diagnostic_missing"
    await imported(w)

    r = await api.call(st, "POST", DIAG.format(w.exam.id) + "/skip")
    assert r.status_code == 200 and r.json()["state"] == "skipped", r.text
    db.expire_all()
    plan = db.get(StudyPlan, (st.id, w.exam.id))
    assert plan.diagnostic_skipped_at is not None and plan.diagnostic_offered_at is not None
    r = await api.call(st, "POST", DIAG.format(w.exam.id) + "/start")
    assert r.status_code == 201
    assert (await api.call(st, "GET", DIAG.format(w.exam.id))).json()["state"] == "skipped"  # nothing finished yet

    # staff read (no write) but never take it; a lesson course or a stranger: 404 / 403
    r = await api.call(w.admin, "GET", DIAG.format(w.exam.id))
    assert r.status_code == 200 and r.json()["state"] == "none"
    assert (await api.call(w.admin, "POST", DIAG.format(w.exam.id) + "/start")).status_code == 403
    assert (await api.call(st, "GET", DIAG.format(w.lc.id))).status_code in (403, 404)
    assert (await api.call(make_user(db), "GET", DIAG.format(w.exam.id))).status_code in (403, 404)

    # the flag: off -> 404; allowlist -> only listed ids
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "off")
    assert (await api.call(st, "GET", DIAG.format(w.exam.id))).status_code == 404
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "allowlist")
    assert (await api.call(st, "POST", DIAG.format(w.exam.id) + "/start")).status_code == 404
    from app.lms.access.models import PlatformSetting

    db.add(PlatformSetting(key="features.diagnostic.allowlist", value={"user_ids": [st.id]}, updated_at=utcnow()))
    db.commit()
    assert (await api.call(st, "GET", DIAG.format(w.exam.id))).status_code == 200


# ------------------------------------------------------------------ the diagnostic is never anywhere else

async def test_the_diagnostic_never_appears_in_any_list_or_the_forecast(api, db):
    w = world(db)
    await imported(w)
    blocks = blocks_of(db, w)
    st = await join(api, db, w)
    att1 = (await api.call(st, "POST", DIAG.format(w.exam.id) + "/start")).json()["attempt"]
    await answer(api, st, att1["id"], 1, {"choice": "A"})  # wrong: would be a mistake anywhere else
    r = await api.call(st, "PUT", f"/attempts/{att1['id']}/answers",
                       json={"answers": [{"position": 2, "flagged": True, "client_ts": 9}]})
    assert r.status_code == 200, r.text
    await submit(api, st, att1["id"])
    att2 = (await api.call(st, "POST", DIAG.format(w.exam.id) + "/start")).json()["attempt"]  # open block

    secret = {str(a.id) for a in blocks.values()} | {att1["id"], att2["id"]}
    secret |= {str(q) for q in db.execute(select(BankQuestion.id).join(
        QuestionBank, QuestionBank.id == BankQuestion.bank_id).where(
        QuestionBank.assessment_id.in_([a.id for a in blocks.values()]))).scalars()}
    e = w.exam.id
    paths = [f"/courses/{e}/space", f"/courses/{e}/path", f"/courses/{e}/progress", f"/courses/{e}/exam-prep",
             f"/courses/{e}/exam-prep/library", f"/courses/{e}/assessments", f"/courses/{e}/my/mistakes",
             f"/courses/{e}/my/mistakes?status=fixed", f"/courses/{e}/my/saved", f"/courses/{e}/my/progress",
             f"/courses/{e}/my/activity", f"/courses/{e}", "/me/home", "/me/home/courses",
             f"/courses/{e}/my/mistakes?scope=exam", f"/courses/{e}/my/saved?scope=exam"]
    bodies = {}
    for p in paths:
        path, _, query = p.partition("?")
        params = dict(kv.split("=") for kv in query.split("&")) if query else None
        r = await api.call(st, "GET", path, params=params)
        assert r.status_code == 200, (p, r.text)
        bodies[p] = r.json()
        text = json.dumps(r.json())
        assert not any(s in text for s in secret), p
    space = bodies[f"/courses/{e}/space"]
    assert space["forecast"] is None and space["next"]["kind"] != "resume"
    assert space["mock"]["assessment_id"] is None if "assessment_id" in space["mock"] else True
    assert bodies[f"/courses/{e}/my/progress"]["assessments_done"] == 0
    assert bodies[f"/courses/{e}/my/mistakes"]["items"] == [] and bodies[f"/courses/{e}/my/saved"]["items"] == []
    assert bodies[f"/courses/{e}/assessments"]["items"] == []
    assert bodies[f"/courses/{e}/exam-prep/library"]["items"] == []
    for part in bodies[f"/courses/{e}/space"]["parts"]:
        assert part["accuracy"]["graded"] == 0  # no accuracy from the diagnostic answers

    # practice can never draw from a block's quiz bank (facets 404, a set refused)
    bank = db.execute(select(QuestionBank).where(QuestionBank.assessment_id == blocks["math_2"].id)).scalar_one()
    r = await api.call(w.admin, "GET", f"/courses/{e}/practice/facets", params={"bank_id": str(bank.id)})
    assert r.status_code == 404, r.text
    r = await api.call(w.admin, "POST", f"/courses/{e}/practice",
                       json={"title": {"ru": "Тренировка"}, "languages": ["ru"],
                             "blocks": [{"bank_id": str(bank.id), "count": 1}]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "quiz_bank_private", r.text
    # the staff bank list (shared banks) does not list the blocks' quiz banks either
    r = await api.call(w.admin, "GET", f"/courses/{e}/banks", params={"kind": "shared"})
    assert r.status_code == 200 and str(bank.id) not in r.text


# ------------------------------------------------------------------ minutes, funnel, hook point

def test_median_working_seconds_caps_pauses_at_300_s(db):
    """C.4: working time = sum of min(gap, 300 s) over answered items; the median over first attempts."""
    from app.lms.attempts.models import Attempt as AT
    from app.lms.statistics.compute import first_attempts, median_working_seconds
    from tests.lms.factories import enroll, make_assessment, make_assessment_version

    w = world(db)
    a = make_assessment(db, w.exam, w.admin, languages=["ru"])
    v = make_assessment_version(db, a, w.admin)
    t0 = clock.now() - timedelta(days=1)
    for gaps in ((60, 400, 60), (30, 30), (100, 1000, 1000, 50)):  # 420, 60, 100+300+300+50 = 750
        u = make_user(db)
        enr = enroll(db, w.exam, u)
        at = AT(assessment_id=a.id, assessment_version_id=v.id, course_id=w.exam.id, enrollment_id=enr.id,
                user_id=u.id, attempt_no=1, language="ru", status="graded", started_at=t0, submitted_at=t0,
                item_count=len(gaps), points_possible=1, raw_score=0)
        db.add(at)
        db.flush()
        t = t0
        for i, g in enumerate(gaps, start=1):
            t = t + timedelta(seconds=g)
            db.add(AttemptItem(attempt_id=at.id, position=i, section_pos=1, slot=i,
                               question_version_id=_any_qv(db, w), answered_at=t, correctness="correct"))
        db.add(AttemptItem(attempt_id=at.id, position=len(gaps) + 1, section_pos=1, slot=len(gaps) + 1,
                           question_version_id=_any_qv(db, w), answered_at=None, correctness="unanswered"))
    db.commit()
    first = first_attempts(v.id)
    assert median_working_seconds(db, first, db.get_bind().dialect.name) == 420


def _any_qv(db, w):
    q = getattr(w, "_qv", None)
    if q is None:
        bank = make_bank(db, w.exam, w.admin)
        w._qv = q = make_question(db, bank, w.admin, language="ru").current_version_id
    return q


async def test_measured_minutes_replace_the_estimate_and_the_funnel_is_real(api, db, monkeypatch):
    from app.lms.diagnostic import router as diag_router

    w = world(db)
    await imported(w)
    blocks = blocks_of(db, w)
    s1 = await join(api, db, w)
    s2 = await join(api, db, w)
    s3 = await join(api, db, w)
    for st in (s1, s2):
        att = (await api.call(st, "POST", DIAG.format(w.exam.id) + "/start")).json()["attempt"]
        await answer(api, st, att["id"], 1, {"choice": "C"})
        await submit(api, st, att["id"])
    await api.call(s2, "POST", DIAG.format(w.exam.id) + "/start")  # s2: block 2 open
    assert (await api.call(s3, "POST", DIAG.format(w.exam.id) + "/skip")).status_code == 200

    # the background refresh computed the block's statistics with its median working time
    diag_router.reset_refresh_state()
    diag_router.refresh_stats(w.exam.id)
    from app.lms.statistics.models import AssessmentVersionStats

    db.expire_all()
    row = db.get(AssessmentVersionStats, blocks["math_1"].published_version_id)
    assert row is not None and row.attempts_counted == 2 and row.median_seconds is not None
    monkeypatch.setattr(plan_ids, "DIAG_MEASURED_MIN_ATTEMPTS", 2)
    s = (await api.call(s3, "GET", DIAG.format(w.exam.id))).json()
    assert s["blocks"][0]["minutes_source"] == "measured" and s["blocks"][0]["minutes"] >= 2
    assert s["blocks"][1]["minutes_source"] == "estimate"

    # the gate card's funnel (D1 reads it from plan-coverage): real counts
    r = await api.call(w.admin, "GET", f"/courses/{w.exam.id}/plan-coverage")
    assert r.status_code == 200, r.text
    cov = r.json()
    assert cov["funnel"]["offered"] == 3 and cov["funnel"]["skipped"] == 1
    form = next(f for f in cov["forms"] if f["form"] == 1)
    assert form["complete"] and [b["part"] for b in form["blocks"]] == list(PARTS)
    by_part = {b["part"]: b for b in form["blocks"]}
    assert (by_part["math_1"]["started"], by_part["math_1"]["finished"]) == (2, 2)
    assert (by_part["math_2"]["started"], by_part["math_2"]["finished"]) == (1, 0)
    assert by_part["math_1"]["attempts_counted"] == 2 and by_part["math_1"]["median_minutes"] is not None
    assert form["items_without_topic"] == 0 and form["topics_under_covered"] == 0


async def test_retake_only_with_a_second_form_after_d3_allows_it(api, db):
    """Q9: no retake on the same form; with a second complete form, D3's `retake_allowed` (30 days) makes `start`
    open form 2's first block. The log hook recognises a block without a statement."""
    w = world(db)
    await imported(w)
    st = await join(api, db, w)
    for _ in PARTS:
        att = (await api.call(st, "POST", DIAG.format(w.exam.id) + "/start")).json()["attempt"]
        await submit(api, st, att["id"])
    r = await api.call(st, "POST", DIAG.format(w.exam.id) + "/start")
    assert r.status_code == 409 and r.json()["error"]["code"] == "diagnostic_done"  # one form: never a retake

    r = await upload(w.admin, w.exam.id, make_diagnostic_zip(diagnostic_rows(w.topics, stem_tag=" B"), form=2,
                                                             source_id="diag_test_f2"))
    assert r.status_code == 200 and r.json()["committed"], r.text
    r = await api.call(st, "POST", DIAG.format(w.exam.id) + "/start")
    assert r.status_code == 409  # a second form, but the last block is fresh (< 30 days) and the plan barely started

    db.execute(Attempt.__table__.update().where(Attempt.user_id == st.id).values(
        submitted_at=clock.now() - timedelta(days=31), started_at=clock.now() - timedelta(days=31)))
    db.commit()
    r = await api.call(st, "POST", DIAG.format(w.exam.id) + "/start")
    assert r.status_code == 201, r.text
    assert (r.json()["form"], r.json()["part"], r.json()["block_no"]) == (2, "math_1", 1)
    s = (await api.call(st, "GET", DIAG.format(w.exam.id))).json()
    assert s["form"] == 2 and s["blocks"][0]["status"] == "in_progress" and s["forms"] == 2

    from tests.lms.factories import make_assessment
    plain = make_assessment(db, w.exam, w.admin)
    assert diag_hooks.loaded_block(db, Attempt(assessment_id=plain.id)) is None
    block = blocks_of(db, w)["math_1"]
    assert diag_hooks.loaded_block(db, Attempt(assessment_id=block.id)) is block
