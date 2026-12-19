"""R6a ORT rescore parity (docs/designs/test-rescore.md 8; AGENTS rule 9: ORT scoring is fixed).

The ORT (ru) exam of the production seed path. Student A submits on v1; three keys are fixed (two of A's wrong
answers become right, one right answer becomes wrong) and the teacher publishes v2 (rescore on by default).
Student B then submits the very same answers on v2. A's rescored attempt must equal B's fresh one: attempt
raw_score / points_possible / result, every item's version / correctness / score, the attempt_grades row (scaled
score, percentile, sections, label, thresholds) and the submission (raw, effective, display value, percentile,
thresholds, breakdown). The ORT parity, gradebook golden and exam-rule tests stay untouched."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal as D

from sqlalchemy import select

from app.lms.assessments.models import Assessment
from app.lms.attempts.models import Attempt, AttemptItem
from app.lms.content.models import BankQuestion, QuestionVersion
from app.lms.content.service import new_question_version
from app.lms.core import clock as clock_module
from app.lms.courses.models import Course
from app.lms.grading.models import AttemptGrade, GradeEvent, Submission
from app.lms.ort.seed import course_id_for, ensure_ort_courses
from tests.lms.factories import enroll, make_user
from tests.lms.s3_support import Api, clean_rate_limits, db  # noqa: F401
from tests.lms.test_ort_e2e_api import Clock, response_for
from tests.lms.test_ort_seed import insert_export

# (answered, wrong) per section, as test_ort_gradebook_golden's student A
PLAN = {1: (30, 5), 2: (21, 0), 3: (30, 3), 4: (30, 0), 5: (30, 2)}
AG_FIELDS = ("scheme_version_id", "display_value", "label", "percentile", "passed", "thresholds", "sections")
SUB_FIELDS = ("state", "attempts_counted", "raw_points", "points_possible", "late_deduction", "effective_points",
              "scheme_version_id", "display_value", "label", "percentile", "passed", "thresholds", "breakdown")


async def _start(api, student, cid, aid) -> dict:
    st = await api.call(student, "POST", f"/courses/{cid}/assessments/{aid}/attempts", json={"language": "ru"})
    assert st.status_code == 201, st.text
    return st.json()


async def _answer_and_submit(api, student, state: dict, responses: dict) -> None:
    """`responses`: position -> response; sections closed in order (forward-only), then submit."""
    tid = state["id"]
    items = sorted(state["items"], key=lambda i: i["position"])
    ts = 1000
    for pos in range(1, 6):
        c = await api.call(student, "GET", f"/attempts/{tid}/content?section={pos}")
        assert c.status_code == 200, c.text
        sec = [i for i in items if i["section_pos"] == pos and i["position"] in responses]
        for k in range(0, len(sec), 20):
            batch = []
            for it in sec[k:k + 20]:
                ts += 1
                batch.append({"position": it["position"], "client_ts": ts, "response": responses[it["position"]]})
            r = await api.call(student, "PUT", f"/attempts/{tid}/answers", json={"answers": batch})
            assert r.status_code == 200, r.text
        if pos < 5:
            r = await api.call(student, "POST", f"/attempts/{tid}/sections/{pos}/close")
            assert r.status_code == 200, r.text
    sub = await api.call(student, "POST", f"/attempts/{tid}/submit", json={})
    assert sub.status_code == 200 and sub.json()["status"] == "graded", sub.text


def _fix_key(db, qv_id, new_correct: str) -> None:
    v = db.get(QuestionVersion, qv_id)
    q = db.get(BankQuestion, v.question_id)
    data = dict(v.data)
    data["correct"] = new_correct
    new_question_version(db, q, {"type": v.type, "stem": v.stem, "data": data, "explanation": v.explanation,
                                 "default_points": v.default_points, "image": v.image},
                         actor_id=None, origin="edit")
    db.commit()


def _other(qv: QuestionVersion, answer: dict) -> str:
    """A key that differs from both the old key and the given answer (a right answer becomes wrong)."""
    if qv.type == "comparison":
        return next(c for c in "ABCD" if c not in (qv.data["correct"], answer.get("choice")))
    return next(c["id"] for c in qv.data["choices"] if c["id"] not in (qv.data["correct"], answer.get("choice_id")))


def _answered(qv: QuestionVersion, answer: dict) -> str:
    return answer["choice"] if qv.type == "comparison" else answer["choice_id"]


def _row(obj, fields) -> dict:
    return {f: getattr(obj, f) for f in fields}


async def test_ort_rescore_equals_fresh_submit(db, monkeypatch):
    clk = Clock(datetime.now(timezone.utc).replace(microsecond=0))
    monkeypatch.setattr(clock_module, "now", clk.now)
    api = Api()
    insert_export(db, exam_set_id="exam_bundle_tsoomo19_ru", language="ru", keep_images=False)
    rep = ensure_ort_courses(db, samples=False)
    assert rep.ok and rep.assessments_published == 1, rep
    cid = course_id_for("ru")
    a = db.scalars(select(Assessment).where(Assessment.course_id == cid)).one()
    aid = a.id
    v1_id = a.published_version_id
    teacher = make_user(db, teacher_status="approved")
    enroll(db, db.get(Course, cid), teacher, role="teacher", source="staff_add")
    sa, sb = make_user(db), make_user(db)
    for s in (sa, sb):
        r = await api.call(s, "POST", f"/courses/{cid}/join")
        assert r.status_code == 200, r.text

    # ---- A on v1
    state_a = await _start(api, sa, cid, aid)
    items_a = sorted(state_a["items"], key=lambda i: i["position"])
    qvs = {str(v.id): v for v in db.scalars(select(QuestionVersion).where(
        QuestionVersion.id.in_([uuid.UUID(i["qv"]) for i in items_a])))}
    responses: dict[int, dict] = {}
    for pos in range(1, 6):
        upto, wrong = PLAN[pos]
        for idx, it in enumerate([i for i in items_a if i["section_pos"] == pos][:upto]):
            responses[it["position"]] = response_for(qvs[it["qv"]], idx >= wrong)
    await _answer_and_submit(api, sa, state_a, responses)
    att_a = db.get(Attempt, uuid.UUID(state_a["id"]))
    raw_v1 = att_a.raw_score
    assert raw_v1 == D("131.00")

    # ---- fix three keys: two of A's wrong answers (math_1 position 1, analogies) become right, one right
    # answer (math_2, all right) becomes wrong -> raw + 1
    by_sec = {p: [i for i in items_a if i["section_pos"] == p] for p in range(1, 6)}
    wrong1, wrong3, right2 = by_sec[1][0], by_sec[3][0], by_sec[2][0]
    for it in (wrong1, wrong3):
        _fix_key(db, uuid.UUID(it["qv"]), _answered(qvs[it["qv"]], responses[it["position"]]))
    _fix_key(db, uuid.UUID(right2["qv"]), _other(qvs[right2["qv"]], responses[right2["position"]]))

    pub = await api.call(teacher, "POST", f"/courses/{cid}/assessments/{aid}/publish", json={})
    assert pub.status_code == 409 and pub.json()["error"]["code"] == "confirm_required", pub.text
    pv = pub.json()["error"]["details"]["rescore_preview"]
    assert (pv["eligible"], pv["key_changes"], pv["points_changes"], pv["structure_changed"]) == (1, 3, 0, 0)
    pub = await api.call(teacher, "POST", f"/courses/{cid}/assessments/{aid}/publish", json={"confirm": True})
    assert pub.status_code == 200, pub.text
    assert pub.json()["rescore"]["rescored"] == 1 and pub.json()["rescore"]["changed"] == 1
    v2_id = uuid.UUID(pub.json()["version"]["id"])

    # ---- B on v2 with the very same answers
    state_b = await _start(api, sb, cid, aid)
    items_b = sorted(state_b["items"], key=lambda i: i["position"])
    assert [(i["position"], i["section_pos"]) for i in items_b] == [(i["position"], i["section_pos"]) for i in items_a]
    await _answer_and_submit(api, sb, state_b, responses)

    db.expire_all()
    att_a = db.get(Attempt, uuid.UUID(state_a["id"]))
    att_b = db.get(Attempt, uuid.UUID(state_b["id"]))
    assert att_a.assessment_version_id == att_b.assessment_version_id == v2_id
    assert att_a.raw_score == raw_v1 + 1
    assert (att_a.raw_score, att_a.points_possible, att_a.result, att_a.status) == \
        (att_b.raw_score, att_b.points_possible, att_b.result, att_b.status)

    def item_rows(t):
        return [(i.position, i.slot, i.question_version_id, i.correctness, i.score) for i in db.scalars(
            select(AttemptItem).where(AttemptItem.attempt_id == t.id).order_by(AttemptItem.position))]
    assert item_rows(att_a) == item_rows(att_b)

    ga, gb = db.get(AttemptGrade, att_a.id), db.get(AttemptGrade, att_b.id)
    assert ga is not None and _row(ga, AG_FIELDS) == _row(gb, AG_FIELDS)
    assert ga.display_value is not None and ga.percentile is not None

    def sub(user):
        return db.scalars(select(Submission).where(Submission.assessment_id == aid,
                                                   Submission.user_id == user.id)).one()
    s_a, s_b = sub(sa), sub(sb)
    assert _row(s_a, SUB_FIELDS) == _row(s_b, SUB_FIELDS)
    assert s_a.kept_attempt_id == att_a.id and s_b.kept_attempt_id == att_b.id

    ev = db.scalars(select(GradeEvent).where(GradeEvent.attempt_id == att_a.id, GradeEvent.reason == "rescore")).one()
    assert ev.old["assessment_version_id"] == str(v1_id) and ev.new["assessment_version_id"] == str(v2_id)
