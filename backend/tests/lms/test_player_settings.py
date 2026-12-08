"""Session A3: the one player's settings on the attempt state (`attempts/player.py`; docs/rules/UI_CONTRACT.md §1).

Contract: the ORT preset is pinned exactly (AGENTS.md rule 9: the timer, the section header, flag + map + review page,
no feedback; nothing can switch it to the diagnostic chrome), and one test per mode (exam, test, practice,
diagnostic), pure and through the API (`POST .../attempts`, `GET /attempts/{id}`, `POST .../plan/diagnostic/start`)."""
from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

from sqlalchemy import select

from app.lms.assessments.models import Assessment
from app.lms.attempts.player import player_settings
from app.lms.ort.seed import course_id_for, ensure_ort_courses
from tests.lms.assessment_support import bank_of
from tests.lms.attempt_support import make_quiz
from tests.lms.content_support import world as content_world
from tests.lms.factories import make_user
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401
from tests.lms.test_diagnostic_d2 import flags_on  # noqa: F401
from tests.lms.test_diagnostic_d2 import DIAG, imported, join
from tests.lms.test_diagnostic_d2 import world as diag_world
from tests.lms.test_ort_seed import insert_export
from tests.lms.test_practice import mk_set
from tests.lms.test_practice import start as practice_start

DEADLINE = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)

ORT_EXAM = {
    "mode": "exam", "timer": "deadline", "navigation": "section_forward_only", "display": "one_per_page",
    "header": "section", "flag": True, "question_map": True, "review_page": True, "feedback": "none", "end": "result",
    "hotkeys": True,
}
DIAGNOSTIC = {
    "mode": "diagnostic", "timer": "none", "navigation": "free", "display": "one_per_page", "header": "block",
    "flag": False, "question_map": False, "review_page": False, "feedback": "none", "end": "diagnostic_next",
    "hotkeys": True,
}


def settings_of(preset="none", placement="tests", *, practice=False, deadline=None, navigation="free",
                display="one_per_page") -> dict:
    a = SimpleNamespace(preset=preset, placement=placement)
    return player_settings(a, is_practice=practice, deadline_at=deadline, navigation=navigation,
                           display_mode=display).model_dump()


# ------------------------------------------------------------------ pure contract, one per mode

def test_ort_presets_are_the_exam_mode_exactly():
    for preset in ("ort_main", "ort_subject"):
        assert settings_of(preset, deadline=DEADLINE, navigation="section_forward_only") == ORT_EXAM


def test_test_mode_shows_the_timer_only_when_set():
    base = {"mode": "test", "navigation": "free", "display": "one_per_page", "header": "section", "flag": True,
            "question_map": True, "review_page": True, "feedback": "none", "end": "result", "hotkeys": True}
    assert settings_of() == {**base, "timer": "none"}
    assert settings_of(deadline=DEADLINE) == {**base, "timer": "deadline"}
    assert settings_of(placement="lesson", display="scrolling") == {**base, "timer": "none", "display": "scrolling"}


def test_practice_mode_checks_and_has_no_flag():
    assert settings_of(practice=True) == {
        "mode": "practice", "timer": "none", "navigation": "free", "display": "one_per_page", "header": "section",
        "flag": False, "question_map": True, "review_page": True, "feedback": "on_check", "end": "result",
        "hotkeys": True}


def test_diagnostic_mode_has_no_timer_map_flag_or_review_page():
    assert settings_of(placement="diagnostic") == DIAGNOSTIC
    # even a block with a deadline never shows a timer
    assert settings_of(placement="diagnostic", deadline=DEADLINE) == DIAGNOSTIC


# ------------------------------------------------------------------ through the API

async def test_ort_main_attempt_state_carries_the_exam_settings(db, api):
    insert_export(db, exam_set_id="exam_bundle_tsoomo19_ru", language="ru", keep_images=False)
    rep = ensure_ort_courses(db, samples=False)
    assert rep.ok, rep
    cid = course_id_for("ru")
    a = db.scalars(select(Assessment).where(Assessment.course_id == cid)).one()
    assert a.preset == "ort_main"
    student = make_user(db)
    assert (await api.call(student, "POST", f"/courses/{cid}/join")).status_code == 200
    r = await api.call(student, "POST", f"/courses/{cid}/assessments/{a.id}/attempts", json={"language": "ru"})
    assert r.status_code == 201, r.text
    assert r.json()["player"] == ORT_EXAM
    again = await api.call(student, "GET", f"/attempts/{r.json()['id']}")
    assert again.status_code == 200 and again.json()["player"] == ORT_EXAM


async def test_test_and_practice_attempts_carry_their_modes(db, api):
    q = make_quiz(db, time_limit_s=600)
    r = await api.call(q.student, "POST", f"/courses/{q.course.id}/assessments/{q.assessment.id}/attempts", json={})
    assert r.status_code == 201, r.text
    p = r.json()["player"]
    assert (p["mode"], p["timer"], p["flag"], p["question_map"], p["feedback"], p["end"]) == (
        "test", "deadline", True, True, "none", "result")

    w = content_world(db)
    bank, _ = bank_of(db, w.course, w.O, 4)
    state = await practice_start(api, w.S, w, await mk_set(api, w, bank, 2))
    p = state["player"]
    assert (p["mode"], p["timer"], p["flag"], p["feedback"], p["end"]) == ("practice", "none", False, "on_check",
                                                                         "result")


async def test_diagnostic_block_start_and_resume_carry_the_diagnostic_settings(db, api):
    w = diag_world(db)
    await imported(w)
    st = await join(api, db, w)
    r = await api.call(st, "POST", DIAG.format(w.exam.id) + "/start")
    assert r.status_code == 201, r.text
    att = r.json()["attempt"]
    assert att["player"] == DIAGNOSTIC
    got = await api.call(st, "GET", f"/attempts/{att['id']}")
    assert got.status_code == 200 and got.json()["player"] == DIAGNOSTIC
    resumed = await api.call(st, "POST", DIAG.format(w.exam.id) + "/start")
    assert resumed.status_code == 200 and resumed.json()["attempt"]["id"] == att["id"]
    assert resumed.json()["attempt"]["player"] == DIAGNOSTIC
