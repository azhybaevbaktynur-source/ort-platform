"""R6a rescore of submitted attempts after a key / points fix (docs/designs/test-rescore.md 8, unit tests).

Service tests use the hand-made snapshot world of `grading_support` (v1 = the world's version; v2 = a copy with a
new question version or other points, published with `make_assessment_version`). API tests run the real publish."""
from __future__ import annotations

import copy
import hashlib
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.lms.assessments.models import Assessment, AssessmentVersion
from app.lms.attempts import grading, rescore
from app.lms.attempts.models import Attempt, AttemptItem
from app.lms.audit.models import AdminAuditLog
from app.lms.content.models import BankQuestion, QuestionVersion
from app.lms.core import clock
from app.lms.grading import actions
from app.lms.grading import schemas as gs
from app.lms.grading.models import AttemptGrade, GradeEvent, Submission
from app.lms.grading.seeds import PERCENT_V1_ID
from tests.lms.assessment_support import add_q, get, publish, simple_published
from tests.lms.content_support import world as cworld
from tests.lms.factories import enroll, make_assessment_version, make_attempt, make_bank, make_user
from tests.lms.grading_support import CORRECT, grading_plan, items_of, make_world, new_attempt, slot_of  # noqa: F401
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401
from tests.lms.submission_support import ctx_for

pytestmark = pytest.mark.usefixtures("grading_plan")

SC, ES = slot_of("sc"), slot_of("es")


# ------------------------------------------------------------------ helpers

def new_qv(db, q: BankQuestion, *, data=None, default_points=None) -> QuestionVersion:
    """Next immutable version of `q` (a key fix when `data` changes the key)."""
    cur = db.get(QuestionVersion, q.current_version_id)
    stem = f"{cur.stem} v{cur.version_no + 1}"
    v = QuestionVersion(
        question_id=q.id, version_no=cur.version_no + 1, language=cur.language, type=cur.type, stem=stem,
        data=data if data is not None else cur.data, explanation=cur.explanation,
        default_points=default_points if default_points is not None else cur.default_points,
        content_hash=hashlib.sha256(f"{q.id}:{stem}".encode()).hexdigest(), origin="edit", created_by_id=None)
    db.add(v)
    db.flush()
    q.current_version_id = v.id
    db.commit()
    return v


def publish_v2(db, w, mutate) -> AssessmentVersion:
    snap = copy.deepcopy(w.snapshot)
    mutate(snap)
    a = db.get(Assessment, w.assessment.id)
    return make_assessment_version(db, a, w.teacher, snapshot=snap)


def slot(snap, n):
    return next(s for s in snap["slots"]["en"] if s["slot"] == n)


def key_fix_sc(db, w):
    """v2: the single-choice key moves from B to C."""
    qv = new_qv(db, w.questions["sc"], data={**w.questions_data["sc"], "correct": "C"})
    return publish_v2(db, w, lambda s: slot(s, SC).update(qv=str(qv.id)))


def scheme_world(db, **fields):
    w = make_world(db)
    a = db.get(Assessment, w.assessment.id)
    a.grading_scheme_version_id = PERCENT_V1_ID
    a.allowed_attempts = 10
    for k, v in fields.items():
        setattr(a, k, v)
    db.commit()
    w.questions_data = {n: db.get(QuestionVersion, q.current_version_id).data for n, q in w.questions.items()}
    return w


def graded(db, w, user=None, responses=None, no=1, **kw) -> Attempt:
    att = new_attempt(db, w, user=user, responses=responses if responses is not None else dict(CORRECT),
                      attempt_no=no, **kw)
    grading.finalize(db, att.id, reason="manual", now=clock.now())
    db.commit()
    return att


def run(db, w, v2, **kw):
    return rescore.run(db, assessment_id=w.assessment.id, course_id=w.course.id, to_version_id=v2.id,
                       actor_id=w.teacher.id, **kw)


def att(db, a_id) -> Attempt:
    db.expire_all()
    return db.get(Attempt, a_id)


def sub_of(db, w, user) -> Submission:
    db.expire_all()
    return db.execute(select(Submission).where(Submission.assessment_id == w.assessment.id,
                                               Submission.user_id == user.id)).scalar_one()


def rescore_events(db, attempt_id=None):
    db.expire_all()
    q = select(GradeEvent).where(GradeEvent.reason == rescore.RESCORE_REASON)
    if attempt_id is not None:
        q = q.where(GradeEvent.attempt_id == attempt_id)
    return list(db.execute(q).scalars())


# ------------------------------------------------------------------ key and points fixes

def test_key_fix_rescores_and_writes_one_event(db):
    w = scheme_world(db)
    a1 = graded(db, w)  # every answer right under v1 (essay pending)
    before = att(db, a1.id)
    raw0, possible0, sec0 = before.raw_score, before.points_possible, before.result["sections"][0]["raw"]
    submitted0 = before.submitted_at
    v2 = key_fix_sc(db, w)
    out = run(db, w, v2)
    assert (out.rescored, out.changed, out.structure_changed, out.pending) == (1, 1, 0, 0)
    after = att(db, a1.id)
    assert after.assessment_version_id == v2.id
    assert after.raw_score == raw0 - 2 and after.points_possible == possible0
    assert after.result["sections"][0]["raw"] == str(Decimal(sec0) - 2)
    it = items_of(db, after)[SC]
    assert it.correctness == "incorrect" and it.score == 0
    assert str(it.question_version_id) == slot(db.get(AssessmentVersion, v2.id).snapshot, SC)["qv"]
    assert after.submitted_at == submitted0 and after.attempt_no == 1
    evs = rescore_events(db, a1.id)
    assert len(evs) == 1 and evs[0].event == "regraded"
    assert evs[0].old["assessment_version_id"] == str(w.version.id)
    assert evs[0].new["assessment_version_id"] == str(v2.id)
    assert Decimal(evs[0].old["attempt_raw_score"]) == raw0 and Decimal(evs[0].new["attempt_raw_score"]) == raw0 - 2
    s = sub_of(db, w, w.student)
    assert s.raw_points == raw0 - 2
    ag = db.get(AttemptGrade, a1.id)
    assert ag is not None and ag.scheme_version_id == PERCENT_V1_ID
    # idempotent: nothing left to do
    again = run(db, w, v2)
    assert (again.rescored, again.pending) == (0, 0)
    assert len(rescore_events(db, a1.id)) == 1


def test_points_change_updates_points_possible_and_sections(db):
    w = scheme_world(db)
    a1 = graded(db, w)
    before = att(db, a1.id)
    raw0, possible0, sec_possible0 = before.raw_score, before.points_possible, before.result["sections"][0]["possible"]
    v2 = publish_v2(db, w, lambda s: slot(s, SC).update(points="5.00"))
    out = run(db, w, v2)
    assert out.rescored == 1 and out.changed == 1
    after = att(db, a1.id)
    assert after.points_possible == possible0 + 3
    assert after.raw_score == raw0 + 3  # the right answer earns the new maximum
    sec = after.result["sections"][0]
    assert Decimal(sec["possible"]) == Decimal(sec_possible0) + 3
    assert items_of(db, after)[SC].score == Decimal("5.00")


def test_manual_score_and_override_survive(db):
    w = scheme_world(db)
    a1 = graded(db, w)
    ctx = ctx_for(db, w.teacher)
    from types import SimpleNamespace

    grading.manual_score(db, ctx, w.course, a1.id, ES,
                         SimpleNamespace(points=Decimal("8"), feedback="good", model_fields_set={"feedback"}))
    s = sub_of(db, w, w.student)
    actions.override(db, ctx_for(db, w.teacher), w.course, s.id,
                     gs.OverrideIn(points=Decimal("3"), reason="kept", version=s.version))
    # v2: the key fix and the essay worth 5 instead of 10 (the manual 8 is now above the maximum)
    qv = new_qv(db, w.questions["sc"], data={**w.questions_data["sc"], "correct": "C"})

    def mutate(snap):
        slot(snap, SC).update(qv=str(qv.id))
        slot(snap, ES).update(points="5.00")
    v2 = publish_v2(db, w, mutate)
    out = run(db, w, v2)
    assert out.rescored == 1
    es = items_of(db, att(db, a1.id))[ES]
    assert es.manual_score == Decimal("8.00") and es.feedback == "good" and es.correctness == "correct"
    s = sub_of(db, w, w.student)
    assert s.override_points == Decimal("3.00") and s.effective_points == Decimal("3.00")
    ev = rescore_events(db, a1.id)[0]
    assert ev.new["manual_over_max"] == [ES]


@pytest.mark.parametrize("change", ["add", "remove", "reorder", "section"])
def test_structure_change_is_skipped(db, change):
    w = scheme_world(db)
    a1 = graded(db, w)
    raw0 = att(db, a1.id).raw_score

    def mutate(snap):
        slots = snap["slots"]["en"]
        if change == "add":
            extra = dict(slots[0], slot=len(slots) + 1, item_id=str(uuid.uuid4()), block=len(slots) + 1)
            slots.append(extra)
        elif change == "remove":
            slots.pop()
        elif change == "reorder":
            slots[0]["item_id"], slots[1]["item_id"] = slots[1]["item_id"], slots[0]["item_id"]
        else:
            slots[0]["section_pos"] = 2
    v2 = publish_v2(db, w, mutate)
    out = run(db, w, v2)
    assert (out.rescored, out.structure_changed, out.pending) == (0, 1, 0)
    after = att(db, a1.id)
    assert after.assessment_version_id == w.version.id and after.raw_score == raw0
    assert rescore_events(db) == []
    pv = rescore.preview(db, db.get(Assessment, w.assessment.id), db.get(AssessmentVersion, v2.id).snapshot,
                         to_version_id=v2.id)
    assert (pv.eligible, pv.structure_changed) == (0, 1) and pv.from_versions[0].compatible is False
    # one audit row for the skipped attempt
    rows = db.execute(select(AdminAuditLog).where(AdminAuditLog.action == "assessment.rescore")).scalars().all()
    assert len(rows) == 1 and rows[0].details["structure_changed"] == 1


def test_pick_slot_maps_by_question_id(db):
    w = scheme_world(db, )
    q1, q2 = w.questions["sc"], w.questions["tf"]
    q1v1, q2v1 = q1.current_version_id, q2.current_version_id
    snap = {"schema": 1, "languages": ["en"], "navigation": "free", "time_limit_s": None, "shuffle_items": False,
            "shuffle_choices": False, "item_count": 1, "points_possible": "1.00",
            "sections": [{"pos": 1, "key": "s", "title": None, "instructions": None, "time_limit_s": None,
                          "rules": {}}],
            "slots": {"en": [{"slot": 1, "section_pos": 1, "item_id": str(uuid.uuid4()), "kind": "pick",
                              "count": 1, "points": "1.00", "block": 1,
                              "pool": [{"qv": str(q1v1), "pv": None}, {"qv": str(q2v1), "pv": None}]}]}}
    a = db.get(Assessment, w.assessment.id)
    v1 = make_assessment_version(db, a, w.teacher, snapshot=snap)
    t = make_attempt(db, a, v1, w.student, attempt_no=1, item_count=1, points_possible=Decimal("1"))
    db.add(AttemptItem(attempt_id=t.id, position=1, section_pos=1, slot=1, question_version_id=q1v1,
                       response={"choice_id": "B"}))
    db.commit()
    grading.finalize(db, t.id, reason="manual", now=clock.now())
    db.commit()
    assert att(db, t.id).raw_score == Decimal("1.00")
    q1v2 = new_qv(db, q1, data={**w.questions_data["sc"], "correct": "A"})
    snap2 = copy.deepcopy(snap)
    snap2["slots"]["en"][0]["pool"] = [{"qv": str(q1v2.id), "pv": None}, {"qv": str(q2v1), "pv": None}]
    v2 = make_assessment_version(db, a, w.teacher, snapshot=snap2)
    pv = rescore.preview(db, a, snap2, to_version_id=v2.id)
    assert pv.eligible == 1 and pv.key_changes == 1
    out = run(db, w, v2)
    assert out.rescored == 1 and out.changed == 1
    after = att(db, t.id)
    it = items_of(db, after)[1]
    assert it.question_version_id == q1v2.id and it.correctness == "incorrect"
    assert after.raw_score == Decimal("0.00") and after.assessment_version_id == v2.id


def test_excluded_attempts_are_untouched(db):
    w = scheme_world(db)
    users = [make_user(db) for _ in range(4)]
    for u in users:
        enroll(db, w.course, u)
    open_ = new_attempt(db, w, user=users[0], responses=dict(CORRECT), attempt_no=1)
    void = graded(db, w, user=users[1])
    void_row = att(db, void.id)
    void_row.status = "void"
    db.commit()
    prev = graded(db, w, user=users[2], no=None, preview=True)
    practice = graded(db, w, user=users[3])
    p = att(db, practice.id)
    p.is_practice = True
    db.commit()
    v2 = key_fix_sc(db, w)
    out = run(db, w, v2)
    assert out.rescored == 0
    for t in (open_, void, prev, practice):
        assert att(db, t.id).assessment_version_id == w.version.id
    assert rescore_events(db) == []


def test_diagnostic_block_moves_attempt_without_grades(db):
    w = scheme_world(db, placement="diagnostic", diagnostic_part="math", diagnostic_form=1)
    a1 = graded(db, w)
    v2 = key_fix_sc(db, w)
    out = run(db, w, v2)
    assert out.rescored == 1
    assert att(db, a1.id).assessment_version_id == v2.id
    assert db.execute(select(func.count()).select_from(Submission).where(
        Submission.assessment_id == w.assessment.id)).scalar_one() == 0
    assert rescore_events(db) == []
    assert db.execute(select(AdminAuditLog).where(AdminAuditLog.action == "assessment.rescore")).scalar_one()


def test_cap_leaves_pending_and_next_run_finishes(db):
    w = scheme_world(db)
    ids = []
    for _ in range(3):
        u = make_user(db)
        enroll(db, w.course, u)
        ids.append(graded(db, w, user=u).id)
    v2 = key_fix_sc(db, w)
    first = run(db, w, v2, cap=2, chunk=1)
    assert (first.rescored, first.pending) == (2, 1)
    second = run(db, w, v2)
    assert (second.rescored, second.pending) == (1, 0)
    assert all(att(db, i).assessment_version_id == v2.id for i in ids)
    assert len(rescore_events(db)) == 3


# ------------------------------------------------------------------ API: publish, preview, rescore

def _submit(db, a: Assessment, v: AssessmentVersion, user, choice: str) -> Attempt:
    """A graded attempt on `v` answering `choice` on every single-choice slot."""
    slots = v.snapshot["slots"]["en"]
    t = make_attempt(db, a, v, user, attempt_no=1, item_count=len(slots),
                     points_possible=sum(Decimal(s["points"]) for s in slots))
    for s in slots:
        db.add(AttemptItem(attempt_id=t.id, position=s["slot"], section_pos=s["section_pos"], slot=s["slot"],
                           question_version_id=uuid.UUID(s["qv"]), response={"choice_id": choice}))
    db.commit()
    grading.finalize(db, t.id, reason="manual", now=clock.now())
    db.commit()
    return t


async def _published_with_attempt(db, api):
    w = cworld(db)
    out, qs = await simple_published(api, db, w, 2)
    aid = uuid.UUID(out["assessment"]["id"])
    a = db.get(Assessment, aid)
    v1 = db.get(AssessmentVersion, a.published_version_id)
    t = _submit(db, a, v1, w.S, "B")  # B is right under v1
    assert att(db, t.id).raw_score == Decimal("2.00")
    return w, a, v1, qs, t


def _key_fix(db, q):
    return new_qv(db, q, data={**db.get(QuestionVersion, q.current_version_id).data, "correct": "A"})


async def test_publish_409_carries_rescore_preview_and_confirm_rescores(db, api):
    w, a, v1, qs, t = await _published_with_attempt(db, api)
    _key_fix(db, qs[0])
    res = await publish(api, w.O, w.cid, str(a.id))
    assert res.status_code == 409 and res.json()["error"]["code"] == "confirm_required"
    pv = res.json()["error"]["details"]["rescore_preview"]
    assert (pv["eligible"], pv["key_changes"], pv["points_changes"], pv["structure_changed"]) == (1, 1, 0, 0)
    assert [i["slot"] for i in pv["changed_items"]] == [1] and pv["changed_items"][0]["key_changed"] is True
    ok = await publish(api, w.O, w.cid, str(a.id), confirm=True)
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["rescore"]["rescored"] == 1 and body["rescore"]["changed"] == 1 and body["rescore"]["pending"] == 0
    assert body["rescore"]["to_version_id"] == body["version"]["id"]
    after = att(db, t.id)
    assert str(after.assessment_version_id) == body["version"]["id"] and after.raw_score == Decimal("1.00")
    log = db.execute(select(AdminAuditLog).where(AdminAuditLog.action == "assessment.rescore")).scalar_one()
    assert log.details["trigger"] == "publish" and log.details["from_version_ids"] == [str(v1.id)]
    assert log.target_id == str(a.id)


async def test_rescore_submitted_false_then_banner_and_manual_rescore(db, api):
    w, a, v1, qs, t = await _published_with_attempt(db, api)
    _key_fix(db, qs[0])
    ok = await publish(api, w.O, w.cid, str(a.id), confirm=True, rescore_submitted=False)
    assert ok.status_code == 200 and ok.json()["rescore"] is None
    assert att(db, t.id).assessment_version_id == v1.id
    base = f"/courses/{w.cid}/assessments/{a.id}"
    pv = await api.call(w.O, "GET", f"{base}/rescore/preview")
    assert pv.status_code == 200 and pv.json()["eligible"] == 1 and pv.json()["key_changes"] == 1
    assert pv.json()["from_versions"][0]["version_no"] == 1
    # an unchanged publish never rescores
    same = await publish(api, w.O, w.cid, str(a.id), confirm=True)
    assert same.json()["unchanged"] is True and same.json()["rescore"] is None
    assert att(db, t.id).assessment_version_id == v1.id
    # students and outsiders: no access
    assert (await api.call(w.S, "GET", f"{base}/rescore/preview")).status_code == 403
    assert (await api.call(w.S, "POST", f"{base}/rescore")).status_code == 403
    assert (await api.call(w.X, "POST", f"{base}/rescore")).status_code in (403, 404)
    r = await api.call(w.T, "POST", f"{base}/rescore")
    assert r.status_code == 200, r.text
    assert (r.json()["rescored"], r.json()["changed"], r.json()["pending"]) == (1, 1, 0)
    assert att(db, t.id).raw_score == Decimal("1.00")
    log = db.execute(select(AdminAuditLog).where(AdminAuditLog.action == "assessment.rescore")).scalar_one()
    assert log.details["trigger"] == "manual" and log.actor_id == w.T.id
    pv = await api.call(w.O, "GET", f"{base}/rescore/preview")
    assert pv.json()["eligible"] == 0
    again = await api.call(w.O, "POST", f"{base}/rescore")
    assert again.json()["rescored"] == 0
    assert db.execute(select(func.count()).select_from(AdminAuditLog).where(
        AdminAuditLog.action == "assessment.rescore")).scalar_one() == 1  # nothing done, nothing audited


async def test_stem_only_change_publishes_without_rescore(db, api):
    w, a, v1, qs, t = await _published_with_attempt(db, api)
    new_qv(db, qs[0])  # same key and points
    ok = await publish(api, w.O, w.cid, str(a.id), confirm=True)
    assert ok.status_code == 200 and ok.json()["rescore"] is None
    assert att(db, t.id).assessment_version_id == v1.id


async def test_rescore_not_published(db, api):
    w = cworld(db)
    from tests.lms.assessment_support import mk, section

    a = await mk(api, w.O, w.cid)
    s = await section(api, w.O, w.cid, a["id"])
    bank = make_bank(db, w.course, w.O)
    from tests.lms.assessment_support import sc
    await add_q(api, w.O, w.cid, a["id"], s["id"], sc(db, bank, w.O).id)
    base = f"/courses/{w.cid}/assessments/{a['id']}"
    r = await api.call(w.O, "POST", f"{base}/rescore")
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_published"
    pv = await api.call(w.O, "GET", f"{base}/rescore/preview")
    assert pv.status_code == 200 and pv.json()["eligible"] == 0
    assert (await get(api, w.O, w.cid, a["id"]))["status"] == "draft"


def test_audit_label_exists():
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[3] / "frontend" / "src" / "lib" / "i18n"
    for lang in ("en", "ky", "ru"):
        d = json.loads((root / f"{lang}.json").read_text(encoding="utf-8"))
        assert d["platformAdmin"]["auditActions"]["assessment_rescore"]
