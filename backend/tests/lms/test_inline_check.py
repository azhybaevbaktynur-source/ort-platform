"""STUDENT_STEP1 S2 (docs/phases/STUDENT_STEP1_DESIGN.md 5, 7): inline lesson checks.

Owner requirements, each proven here: no key or explanation of a question reaches the browser before that question is
answered (inline state, attempt state/content/result/review/practice-feedback, assessment GET); the verdict, key and
explanation come only in the answer response of that item (and, on a reload, for answered items); an answered item
cannot be answered again; the inline attempt is a normal graded attempt (submitted on the last answer, listed in
`/attempts/mine`, read by the progress routes); both rate limits answer 429; inline only for `placement = lesson`
with at most 10 questions; ORT presets and `tests` quizzes refuse it."""
from __future__ import annotations

import json
import uuid
from datetime import timedelta

from sqlalchemy import select, update

from app.core.config import settings
from app.lms.assignments.sync import mirror_from_assessment
from app.lms.attempts.models import Attempt
from app.lms.content.models import QuestionVersion
from app.lms.core import clock, ratelimit
from app.lms.organizations.defaults import ensure_platform_org
from app.lms.organizations.ids import platform_org_id
from tests.lms.attempt_support import KEY_SENTINEL, attempt_stubs, make_quiz  # noqa: F401
from tests.lms.factories import enroll, make_user
from tests.lms.gradebook_support import no_scored_hooks  # noqa: F401
from tests.lms.modules_support import make_item, make_module
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401

EXPL = "INLINE-EXPLANATION-{}-SENTINEL"


def code(r) -> str:
    return ((r.json() or {}).get("error") or {}).get("code")


def lesson_quiz(db, n=3, *, placement="lesson", **kw):
    """make_quiz with `n` questions (key B, distinct explanations per position), set as a lesson check."""
    kw.setdefault("allowed_attempts", -1)
    kw.setdefault("show_correct_answers", True)
    q = make_quiz(db, sections=(("s1", n, None),), **kw)
    for i, qv_id in enumerate(q.qvs[1], start=1):
        db.execute(update(QuestionVersion.__table__).where(QuestionVersion.__table__.c.id == qv_id)
                   .values(explanation=EXPL.format(i)))  # versions are immutable through the ORM
    q.assessment.placement = placement
    if placement == "lesson":
        q.assessment.omit_from_total = True
    db.commit()
    q.cid = str(q.course.id)
    q.base = f"/courses/{q.course.id}/assessments/{q.assessment.id}"
    return q


async def start(api, q, user=None):
    return await api.call(user or q.student, "POST", f"{q.base}/inline-attempt")


async def answer(api, user, attempt_id, position, choice="B", **extra):
    return await api.call(user, "POST", f"/attempts/{attempt_id}/inline/answer",
                          json={"position": position, "response": {"choice_id": choice}, **extra})


def assert_no_secret(text: str, *, answered=()) -> None:
    """No key and no explanation of an unanswered question in a raw response body."""
    for pos in range(1, 12):
        if pos not in answered:
            assert EXPL.format(pos) not in text, (pos, text)
    assert KEY_SENTINEL not in text
    if not answered:
        # a section's own `"key":"s1"` is not a secret; an answer key is an object
        assert '"key":{' not in text and '"explanation"' not in text and '"correct"' not in text, text


async def every_student_read(api, q, attempt_id, *, answered=()):
    """Every payload the student can reach for this quiz and attempt; none may carry a secret of an unanswered item."""
    paths = [q.base, f"{q.base}/attempts/mine", f"/attempts/{attempt_id}", f"/attempts/{attempt_id}/content",
             f"/attempts/{attempt_id}/inline", f"/attempts/{attempt_id}/practice-feedback",
             f"/attempts/{attempt_id}/result", f"/attempts/{attempt_id}/review"]
    out = {}
    for p in paths:
        r = await api.call(q.student, "GET", p)
        assert r.status_code in (200, 403), (p, r.text)
        assert_no_secret(r.text, answered=answered)
        out[p] = r
    return out


# ------------------------------------------------------------------ the whole flow

async def test_inline_flow_feedback_lock_finalize(db, api):
    q = lesson_quiz(db, 3)
    r = await start(api, q)
    assert r.status_code == 201, r.text
    st = r.json()
    aid = st["attempt_id"]
    assert (st["status"], st["total"], st["answered"], st["feedback"], st["summary"]) == ("in_progress", 3, 0, [], None)
    qn = st["question"]
    assert qn["position"] == 1 and qn["qv"] == str(q.qvs[1][0]) and qn["type"] == "single_choice"
    assert qn["data"]["stem"] == "s1 question 0" and [c["id"] for c in qn["data"]["data"]["choices"]] == ["A", "B", "C"]
    assert_no_secret(r.text)
    # resume: the same attempt, 200
    r = await start(api, q)
    assert r.status_code == 200 and r.json()["attempt_id"] == aid
    # nothing reachable before an answer carries a key or an explanation
    reads = await every_student_read(api, q, aid)
    assert reads[f"/attempts/{aid}/result"].status_code == 403
    assert code(reads[f"/attempts/{aid}/review"]) == "results_not_available"
    assert reads[f"/attempts/{aid}/practice-feedback"].json() == {"items": []}

    # answer 1: verdict + key + explanation of THAT item only
    r = await answer(api, q.student, aid, 1, "B")
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["feedback"]["position"] == 1 and out["feedback"]["correctness"] == "correct"
    assert out["feedback"]["key"] == {"correct": "B"} and out["feedback"]["explanation"] == EXPL.format(1)
    assert out["next_position"] == 2 and out["summary"] is None
    assert_no_secret(r.text, answered=(1,))
    # an answered item is locked: inline, the old player's autosave, and the check stays idempotent
    r = await answer(api, q.student, aid, 1, "A")
    assert r.status_code == 409 and code(r) == "item_locked"
    r = await api.call(q.student, "PUT", f"/attempts/{aid}/answers",
                       json={"answers": [{"position": 1, "client_ts": 10**12, "response": {"choice_id": "A"}}]})
    assert r.status_code == 409
    r = await api.call(q.student, "POST", f"/attempts/{aid}/items/1/check")
    assert r.status_code == 200 and r.json()["correctness"] == "correct"
    # reload: question 2, feedback for 1 only; other reads leak nothing of 2 and 3
    r = await api.call(q.student, "GET", f"/attempts/{aid}/inline")
    st = r.json()
    assert st["answered"] == 1 and st["question"]["position"] == 2 and [f["position"] for f in st["feedback"]] == [1]
    await every_student_read(api, q, aid, answered=(1,))
    # a blank check of an unanswered item reveals nothing
    r = await api.call(q.student, "POST", f"/attempts/{aid}/items/2/check")
    assert r.status_code == 422 and code(r) == "empty_response"

    r = await answer(api, q.student, aid, 2, "A")
    assert r.status_code == 200 and r.json()["feedback"]["correctness"] == "incorrect"
    assert r.json()["next_position"] == 3
    # the old player's PUT /answers still works on an open item of an inline attempt (no feedback there)
    r = await api.call(q.student, "PUT", f"/attempts/{aid}/answers",
                       json={"answers": [{"position": 3, "client_ts": 5, "response": {"choice_id": "A"}}]})
    assert r.status_code == 200 and r.json()["saved"] == [3]
    assert_no_secret(r.text, answered=(1, 2))
    # the last answer finalizes in the same request
    r = await answer(api, q.student, aid, 3, "B")
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["feedback"]["correctness"] == "correct" and out["next_position"] is None
    assert out["summary"] == {"correct": 2, "total": 3, "points": "2.00", "points_possible": "3.00", "percent": 66.67}
    db.expire_all()
    att = db.get(Attempt, uuid.UUID(aid))
    assert att.status == "graded" and att.submit_reason == "manual" and str(att.raw_score) == "2.00"
    # reload after the finalize
    r = await api.call(q.student, "GET", f"/attempts/{aid}/inline")
    st = r.json()
    assert (st["status"], st["answered"], st["question"]) == ("submitted", 3, None)
    assert st["summary"]["correct"] == 2 and [f["position"] for f in st["feedback"]] == [1, 2, 3]
    r = await answer(api, q.student, aid, 3, "A")
    assert r.status_code == 409 and code(r) == "attempt_closed"
    # a normal attempt: result and review open, listed as graded, read by the progress routes
    assert (await api.call(q.student, "GET", f"/attempts/{aid}/result")).status_code == 200
    rv = (await api.call(q.student, "GET", f"/attempts/{aid}/review")).json()
    assert [i["explanation"] for i in rv["items"]] == [EXPL.format(i) for i in (1, 2, 3)]
    mine = (await api.call(q.student, "GET", f"{q.base}/attempts/mine")).json()
    assert [(m["id"], m["status"]) for m in mine] == [(aid, "graded")]
    r = await api.call(q.student, "GET", f"/courses/{q.cid}/my/mistakes")
    assert r.status_code == 200, r.text
    assert str(q.qvs[1][1]) in r.text or str(q.assessment.id) in r.text, r.text
    assert (await api.call(q.student, "GET", f"/courses/{q.cid}/my/progress")).status_code == 200
    # a new start after the finalize creates a fresh attempt (allowed_attempts unlimited)
    r = await start(api, q)
    assert r.status_code == 201 and r.json()["attempt_id"] != aid


async def test_blank_items_of_a_submitted_check_keep_their_keys_hidden(db, api):
    q = lesson_quiz(db, 3)
    aid = (await start(api, q)).json()["attempt_id"]
    assert (await answer(api, q.student, aid, 1, "A")).status_code == 200
    r = await api.call(q.student, "PUT", f"/attempts/{aid}/answers",
                       json={"answers": [{"position": 2, "client_ts": 1, "flagged": True}]})
    assert r.status_code == 200, r.text
    r = await api.call(q.student, "POST", f"/attempts/{aid}/submit", json={})
    assert r.status_code == 200, r.text
    r = await api.call(q.student, "GET", f"/attempts/{aid}/review")
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert items[0]["key"] == {"correct": "B"} and items[0]["explanation"] == EXPL.format(1)
    assert all("key" not in i and "explanation" not in i for i in items[1:])
    await every_student_read(api, q, aid, answered=(1,))
    # the mistakes and saved lists (Повторение) read the same attempt: a flagged blank item carries no key either
    for path in (f"/courses/{q.cid}/my/mistakes", f"/courses/{q.cid}/my/saved"):
        r = await api.call(q.student, "GET", path)
        assert r.status_code == 200, r.text
        assert_no_secret(r.text, answered=(1,))
    mistakes = (await api.call(q.student, "GET", f"/courses/{q.cid}/my/mistakes")).json()["items"]
    assert {m["item"]["position"]: ("key" in m["item"]) for m in mistakes} == {1: True}
    saved = (await api.call(q.student, "GET", f"/courses/{q.cid}/my/saved")).json()["items"]
    assert [(x["position"], x["released"], "key" in x["item"]) for x in saved] == [(2, True, False)]
    fb = (await api.call(q.student, "GET", f"/attempts/{aid}/practice-feedback")).json()["items"]
    assert [f["position"] for f in fb] == [1]
    st = (await api.call(q.student, "GET", f"/attempts/{aid}/inline")).json()
    assert st["status"] == "submitted" and st["answered"] == 1 and st["summary"]["total"] == 3


async def test_review_without_show_correct_answers_has_no_keys(db, api):
    q = lesson_quiz(db, 1, show_correct_answers=False)
    aid = (await start(api, q)).json()["attempt_id"]
    r = await answer(api, q.student, aid, 1, "B")
    assert r.status_code == 200 and r.json()["summary"]["percent"] == 100.0
    rv = (await api.call(q.student, "GET", f"/attempts/{aid}/review")).json()
    assert "key" not in rv["items"][0]


async def test_teacher_settings_hide_keys_the_verdict_stays(db, api):
    """Orchestrator decision (security review 3): `show_correct_answers` off, or results not shown after submit, means
    the verdict alone in every feedback payload (answer, reload, item check, practice-feedback)."""
    for kw in ({"show_correct_answers": False}, {"show_correct_answers": True, "results_policy": "after_close"},
               {"show_correct_answers": True, "results_policy": "never"}):
        q = lesson_quiz(db, 2, **kw)
        aid = (await start(api, q)).json()["attempt_id"]
        r = await answer(api, q.student, aid, 1, "A")
        assert r.status_code == 200, r.text
        fb = r.json()["feedback"]
        assert (fb["correctness"], fb["key"], fb["explanation"]) == ("incorrect", None, None), kw
        assert EXPL.format(1) not in r.text and KEY_SENTINEL not in r.text
        st = (await api.call(q.student, "GET", f"/attempts/{aid}/inline")).json()
        assert [(f["position"], f["key"], f["explanation"]) for f in st["feedback"]] == [(1, None, None)]
        r = await api.call(q.student, "POST", f"/attempts/{aid}/items/1/check")
        assert r.status_code == 200 and r.json()["key"] is None and r.json()["explanation"] is None
        r = await api.call(q.student, "GET", f"/attempts/{aid}/practice-feedback")
        assert [f["key"] for f in r.json()["items"]] == [None] and EXPL.format(1) not in r.text


# ------------------------------------------------------------------ refusals

async def test_tests_quiz_ort_and_long_checks_refuse_inline(db, api):
    tests_q = lesson_quiz(db, 2, placement="tests")
    r = await start(api, tests_q)
    assert r.status_code == 409 and code(r) == "not_inline"
    ort = lesson_quiz(db, 2, placement="tests")
    ort.assessment.preset = "ort_main"
    db.commit()
    r = await start(api, ort)
    assert r.status_code == 409 and code(r) == "not_inline"
    # a normal attempt of a tests quiz is never served inline
    r = await api.call(tests_q.student, "POST", f"{tests_q.base}/attempts", json={})
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    assert code(await api.call(tests_q.student, "GET", f"/attempts/{tid}/inline")) == "not_inline"
    r = await answer(api, tests_q.student, tid, 1)
    assert r.status_code == 409 and code(r) == "not_inline"
    # > 10 questions: inline_too_long (the client uses the player); 10 is fine
    r = await start(api, lesson_quiz(db, 11))
    assert r.status_code == 409 and code(r) == "inline_too_long" and r.json()["error"]["details"] == {"max": 10}
    assert (await start(api, lesson_quiz(db, 10))).status_code == 201
    db.expire_all()
    assert db.scalar(select(Attempt.id).where(Attempt.assessment_id == ort.assessment.id)) is None


async def test_timed_lesson_quiz_is_not_inline(db, api):
    q = lesson_quiz(db, 2, time_limit_s=600)
    r = await start(api, q)
    assert r.status_code == 409 and code(r) == "not_inline"
    db.expire_all()
    assert db.scalar(select(Attempt.id).where(Attempt.assessment_id == q.assessment.id)) is None


async def test_ineligible_lesson_attempt_from_the_player_gets_no_inline_or_item_check(db, api):
    """Security review 3: a timed or > 10-question lesson quiz started in the player has no per-item check, no
    practice feedback and no inline state or answer (the rules are checked on every inline read, not only at start)."""
    for q in (lesson_quiz(db, 2, time_limit_s=600), lesson_quiz(db, 11)):
        r = await api.call(q.student, "POST", f"{q.base}/attempts", json={})
        assert r.status_code == 201, r.text
        tid = r.json()["id"]
        r = await api.call(q.student, "PUT", f"/attempts/{tid}/answers",
                           json={"answers": [{"position": 1, "client_ts": 1, "response": {"choice_id": "B"}}]})
        assert r.status_code == 200, r.text
        for method, path in (("POST", f"/attempts/{tid}/items/1/check"), ("GET", f"/attempts/{tid}/practice-feedback"),
                             ("GET", f"/attempts/{tid}/inline")):
            r = await api.call(q.student, method, path)
            assert r.status_code == 409 and code(r) in ("not_inline", "inline_too_long"), (path, r.text)
            assert_no_secret(r.text)
        r = await answer(api, q.student, tid, 2)
        assert r.status_code == 409 and code(r) in ("not_inline", "inline_too_long")
        # a resume through the inline start refuses the same way
        r = await start(api, q)
        assert r.status_code == 409 and code(r) in ("not_inline", "inline_too_long")


async def test_ownership_bad_position_and_bad_response(db, api):
    q = lesson_quiz(db, 2)
    aid = (await start(api, q)).json()["attempt_id"]
    other = make_user(db)
    enroll(db, q.course, other)
    assert (await api.call(other, "GET", f"/attempts/{aid}/inline")).status_code == 404
    assert (await answer(api, other, aid, 1)).status_code == 404
    r = await answer(api, q.student, aid, 7)
    assert r.status_code == 404 and code(r) == "item_not_found"
    r = await api.call(q.student, "POST", f"/attempts/{aid}/inline/answer",
                       json={"position": 1, "response": {"choice_id": ["A"]}})
    assert r.status_code == 422 and code(r) == "invalid_response"
    st = (await api.call(q.student, "GET", f"/attempts/{aid}/inline")).json()
    assert st["answered"] == 0 and st["question"]["position"] == 1
    outsider = make_user(db)
    assert (await start(api, q, outsider)).status_code in (403, 404)


async def test_module_locked_and_pro_locked_starts(db, api, monkeypatch):
    monkeypatch.setattr(settings, "INLINE_START_RATE_PER_DAY", 1)  # a refused start never uses the day's quota
    q = lesson_quiz(db, 2)
    asg = mirror_from_assessment(db, q.assessment)
    db.commit()
    later = make_module(db, q.course, q.teacher, title={"en": "Later"}, unlock_at=clock.now() + timedelta(days=3))
    make_item(db, later, asg)
    for _ in range(3):
        r = await start(api, q)
        assert r.status_code == 423 and code(r) == "module_locked"
    # security review 5: the gates answer before the inline rules (a locked, too long check is 423, not 409)
    long_q = lesson_quiz(db, 11)
    long_asg = mirror_from_assessment(db, long_q.assessment)
    db.commit()
    make_item(db, make_module(db, long_q.course, long_q.teacher, title={"en": "Later"},
                              unlock_at=clock.now() + timedelta(days=3)), long_asg)
    r = await start(api, long_q)
    assert r.status_code == 423 and code(r) == "module_locked"

    ensure_platform_org(db.connection())
    db.commit()
    ids = [q.assessment.id, long_q.assessment.id]
    for n in (2, 11):  # Pro answers before the inline rules too (a locked, too long check is 403)
        p = lesson_quiz(db, n)
        p.course.organization_id = platform_org_id()
        db.commit()
        asg = mirror_from_assessment(db, p.assessment)
        db.commit()
        make_item(db, make_module(db, p.course, p.teacher, title={"en": "Free"}), None)
        make_item(db, make_module(db, p.course, p.teacher, title={"en": "Pro"}, access_tier="paid"), asg)
        r = await start(api, p)
        assert r.status_code == 403 and code(r) == "access_required"
        ids.append(p.assessment.id)
    db.expire_all()
    assert db.scalar(select(Attempt.id).where(Attempt.assessment_id.in_(ids))) is None


async def test_staff_preview_is_inline_too(db, api):
    q = lesson_quiz(db, 2)
    r = await start(api, q, q.teacher)
    assert r.status_code == 201, r.text
    aid = r.json()["attempt_id"]
    r = await answer(api, q.teacher, aid, 1)
    assert r.status_code == 200 and r.json()["feedback"]["correctness"] == "correct"
    db.expire_all()
    assert db.get(Attempt, uuid.UUID(aid)).is_preview is True


# ------------------------------------------------------------------ rate limits

async def test_inline_start_limit_counts_new_attempts_per_quiz(db, api, monkeypatch):
    monkeypatch.setattr(settings, "INLINE_START_RATE_PER_DAY", 2)
    q = lesson_quiz(db, 1)
    for _ in range(2):
        r = await start(api, q)
        assert r.status_code == 201, r.text
        assert (await start(api, q)).status_code == 200  # a resume is free
        assert (await answer(api, q.student, r.json()["attempt_id"], 1)).json()["summary"] is not None
    r = await start(api, q)
    assert r.status_code == 429 and code(r) == "rate_limited", r.text
    # per quiz: another lesson check of the same student still starts
    other = lesson_quiz(db, 1)
    enroll(db, other.course, q.student)
    other.student = q.student
    assert (await start(api, other)).status_code == 201


async def test_lobby_and_inline_starts_share_the_daily_counter(db, api, monkeypatch):
    """Security review 1: a lesson attempt started in the lobby counts against the same 5/day as the inline start."""
    monkeypatch.setattr(settings, "INLINE_START_RATE_PER_DAY", 2)
    q = lesson_quiz(db, 1)
    lobby = f"{q.base}/attempts"
    for _ in range(2):
        r = await api.call(q.student, "POST", lobby, json={})
        assert r.status_code == 201, r.text
        assert (await api.call(q.student, "POST", lobby, json={})).status_code == 200  # resume: free
        assert (await answer(api, q.student, r.json()["id"], 1)).status_code == 200  # finalizes
    r = await start(api, q)
    assert r.status_code == 429 and code(r) == "rate_limited"
    r = await api.call(q.student, "POST", lobby, json={})
    assert r.status_code == 429 and code(r) == "rate_limited"
    # and the other way round
    q2 = lesson_quiz(db, 1)
    for _ in range(2):
        r = await start(api, q2)
        assert r.status_code == 201
        assert (await answer(api, q2.student, r.json()["attempt_id"], 1)).status_code == 200
    assert (await api.call(q2.student, "POST", f"{q2.base}/attempts", json={})).status_code == 429
    # a `tests` quiz never uses the counter
    t = lesson_quiz(db, 1, placement="tests")
    for _ in range(3):
        r = await api.call(t.student, "POST", f"{t.base}/attempts", json={})
        assert r.status_code == 201, r.text
        assert (await api.call(t.student, "POST", f"/attempts/{r.json()['id']}/submit", json={})).status_code == 200


async def test_item_check_of_a_lesson_attempt_shares_the_answer_limit(db, api, monkeypatch):
    """Security review 2: PUT /answers + /items/{p}/check of a lesson attempt counts against `inline_answer_limit`."""
    monkeypatch.setattr(settings, "INLINE_ANSWER_RATE_PER_MIN", 3)
    monkeypatch.setattr(ratelimit, "_now", lambda: 1_800_000_000)
    q = lesson_quiz(db, 5)
    tid = (await api.call(q.student, "POST", f"{q.base}/attempts", json={})).json()["id"]
    for pos in (1, 2, 3, 4):
        r = await api.call(q.student, "PUT", f"/attempts/{tid}/answers",
                           json={"answers": [{"position": pos, "client_ts": 1, "response": {"choice_id": "B"}}]})
        assert r.status_code == 200
    assert (await api.call(q.student, "POST", f"/attempts/{tid}/items/1/check")).status_code == 200
    assert (await api.call(q.student, "POST", f"/attempts/{tid}/items/2/check")).status_code == 200
    assert (await answer(api, q.student, tid, 5)).status_code == 200  # the inline answer: the same counter
    r = await api.call(q.student, "POST", f"/attempts/{tid}/items/3/check")
    assert r.status_code == 429 and code(r) == "rate_limited"
    st = (await api.call(q.student, "GET", f"/attempts/{tid}/inline")).json()
    assert st["answered"] == 3


async def test_concurrent_answer_of_the_same_item_is_item_locked(db, api, monkeypatch):
    """Security review 4: when the response UPDATE writes nothing because another request answered the item first,
    the caller gets 409 `item_locked`, not `attempt_closed`."""
    from types import SimpleNamespace

    from app.lms.attempts import practice

    q = lesson_quiz(db, 2)
    aid = (await start(api, q)).json()["attempt_id"]
    assert (await answer(api, q.student, aid, 1, "B")).status_code == 200
    real = practice._read_row

    def stale(db_, attempt_id, position, *, lock=False):  # the locked read ran before the other answer landed
        row = real(db_, attempt_id, position, lock=lock)
        if lock and row is not None:
            return SimpleNamespace(**{**row._asdict(), "correctness": None, "score": None})
        return row

    monkeypatch.setattr(practice, "_read_row", stale)
    r = await answer(api, q.student, aid, 1, "A")
    assert r.status_code == 409 and code(r) == "item_locked", r.text


async def test_inline_answer_limit_per_user_per_minute(db, api, monkeypatch):
    monkeypatch.setattr(settings, "INLINE_ANSWER_RATE_PER_MIN", 2)
    monkeypatch.setattr(ratelimit, "_now", lambda: 1_800_000_000)  # one fixed window
    q = lesson_quiz(db, 4)
    aid = (await start(api, q)).json()["attempt_id"]
    assert (await answer(api, q.student, aid, 1)).status_code == 200
    assert (await answer(api, q.student, aid, 2)).status_code == 200
    r = await answer(api, q.student, aid, 3)
    assert r.status_code == 429 and code(r) == "rate_limited"
    st = (await api.call(q.student, "GET", f"/attempts/{aid}/inline")).json()
    assert st["answered"] == 2 and st["question"]["position"] == 3
    monkeypatch.setattr(ratelimit, "_now", lambda: 1_800_000_000 + 60)
    assert (await answer(api, q.student, aid, 3)).status_code == 200


def test_payload_question_json_is_plain(db):
    """`question.data` is the student payload entry: JSON round-trips without a key or explanation field."""
    q = lesson_quiz(db, 1)
    from app.lms.assessments import cache
    raw = json.loads(cache.get_student_payload(db, q.version.id, "en").raw)
    entry = raw["questions"][str(q.qvs[1][0])]
    assert "explanation" not in entry and "correct" not in json.dumps(entry["data"])
