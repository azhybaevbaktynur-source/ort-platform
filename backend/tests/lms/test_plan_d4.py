"""Diagnostic slice D4 (DIAGNOSTIC_ONBOARDING_DESIGN C.5 «Module mark», C.6 `space` / `path`; Part D row D4): the study
plan drives «Сегодня» (`next`, `free_next`, the `plan` nudge) and «Путь» (`modules[].plan`, the order inside a stage).
Flag off or no plan: the output is the one before D4. Plan rows are written directly (the builder is D3's, tested
there); every topic and question is synthetic (C.8)."""
from __future__ import annotations

import hashlib
import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import delete, event

from app.core.config import settings
from app.db import session as db_session
from app.lms.assessments.models import AssessmentVersion
from app.lms.assignments.sync import mirror_from_assessment
from app.lms.attempts.models import Attempt
from app.lms.core import clock
from app.lms.exam_prep.path import slim_modules
from app.lms.modules.models import ModuleProgress
from app.lms.plans import service as plan_svc
from app.lms.plans.models import StudyPlan, StudyPlanModule
from app.lms.taxonomy.profiles.ort import ORT_PROFILE
from tests.lms.access_support import give_pass
from tests.lms.diag_fixtures import make_diagnostic_set, make_topics
from tests.lms.factories import make_assessment, make_assessment_version, make_attempt
from tests.lms.gradebook_support import no_scored_hooks  # noqa: F401
from tests.lms.modules_support import make_item as module_item, make_module, make_page, make_stage, record_fact
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401
from tests.lms.test_exam_space import enr_of, join, space, world

pytestmark = pytest.mark.usefixtures("no_scored_hooks", "clean_rate_limits")

PATH = "/courses/{}/path"


@pytest.fixture
def flags(monkeypatch):
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "on")


def plan_rows(db, w, user, rows, *, skipped=False):
    """The stored plan: `rows` = [(module, mark, reason or None)] in plan order (replaces any stored one: D3's hooks
    build a plan when «Путь» evaluates a module to completed)."""
    drop_plan(db, w, user)
    db.add(StudyPlan(user_id=user.id, course_id=w.exam.id, built_at=clock.now(),
                     diagnostic_skipped_at=clock.now() if skipped else None))
    db.flush()
    for pos, (m, mark, reason) in enumerate(rows, start=1):
        db.add(StudyPlanModule(user_id=user.id, course_id=w.exam.id, module_id=m.id, lesson_course_id=m.course_id,
                               mark=mark, position=pos, reason=reason or {}))
    db.commit()


def drop_plan(db, w, user):
    db.execute(delete(StudyPlanModule).where(StudyPlanModule.user_id == user.id))
    db.execute(delete(StudyPlan).where(StudyPlan.user_id == user.id))
    db.commit()


def lesson(db, w, module, title):
    return module_item(db, module, make_page(db, w.lc, w.admin, language="ru", title=title), duration_s=120)


def modules(db, w, n, **kw):
    out = []
    for i in range(n):
        m = make_module(db, w.lc, w.admin, title={"ru": f"Модуль {i}"}, subject="math", **kw)
        out.append((m, lesson(db, w, m, f"Урок {i}")))
    return out


async def path(api, user, w):
    r = await api.call(user, "GET", PATH.format(w.exam.id))
    assert r.status_code == 200, r.text
    return r.json()


async def count(api, user, w, route=space):
    seen = []

    def on(conn, cursor, statement, params, context, executemany):
        if "rate_limit_buckets" not in statement and not statement.strip().upper().startswith("PRAGMA"):
            seen.append(statement)

    event.listen(db_session.engine, "before_cursor_execute", on)
    try:
        await route(api, user, w)
    finally:
        event.remove(db_session.engine, "before_cursor_execute", on)
    return len(seen)


# ------------------------------------------------------------------ flag off / no plan

async def test_flag_off_or_no_plan_output_is_unchanged(db, api, flags, monkeypatch):
    w = world(db)
    (a, ia), (b, ib) = modules(db, w, 2)
    s = await join(api, db, w)
    await path(api, s, w)  # evaluates the modules (D3's module-done hook may build a plan)
    drop_plan(db, w, s)
    before = await space(api, s, w)  # flag on, no plan
    assert "plan" not in before and before["next"]["item_id"] == str(ia.id)
    plain_path = await path(api, s, w)
    assert all("plan" not in m for m in plain_path["courses"][0]["modules"])
    plan_rows(db, w, s, [(a, "known", None), (b, "normal", None)])
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "off")
    assert await space(api, s, w) == before
    assert await path(api, s, w) == plain_path
    own = (await api.call(s, "GET", f"/courses/{w.lc.id}/modules")).json()
    assert slim_modules(own["modules"]) == plain_path["courses"][0]["modules"]  # perf 2026-12-13: «Путь» is slimmed
    # allow-list mode: only the listed user
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "allowlist")
    assert await space(api, s, w) == before
    # a study_plans row without module rows is no plan
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "on")
    db.execute(delete(StudyPlanModule).where(StudyPlanModule.user_id == s.id))
    db.commit()
    assert await space(api, s, w) == before


# ------------------------------------------------------------------ «Далее» along the plan

async def test_known_is_skipped_and_restored_by_override(db, api, flags):
    w = world(db)
    (a, ia), (b, ib) = modules(db, w, 2)
    s = await join(api, db, w)
    plan_rows(db, w, s, [(a, "known", None), (b, "normal", None)])
    body = await space(api, s, w)
    assert body["next"] == {**body["next"], "kind": "lesson", "module_id": str(b.id), "item_id": str(ib.id)}
    assert body["plan"] == {"state": "none", "nudge": False, "next_part": None, "remaining_blocks": 0,
                            "remaining_minutes": None}
    r = await api.call(s, "PUT", f"/courses/{w.exam.id}/plan",
                       json={"overrides": [{"module_id": str(a.id), "mark": "normal"}]})
    assert r.status_code == 200, r.text
    assert (await space(api, s, w))["next"]["item_id"] == str(ia.id)
    # folded again by hand: skipped again
    r = await api.call(s, "PUT", f"/courses/{w.exam.id}/plan",
                       json={"overrides": [{"module_id": str(a.id), "mark": "known"}]})
    assert r.status_code == 200, r.text
    assert (await space(api, s, w))["next"]["item_id"] == str(ib.id)


async def test_start_here_names_the_first_weak_lesson(db, api, flags):
    w = world(db)
    (a, ia), = modules(db, w, 1)
    weak = make_module(db, w.lc, w.admin, title={"ru": "Дроби"}, subject="math")
    p1 = lesson(db, w, weak, "Введение")
    p2 = lesson(db, w, weak, "Дроби")
    s = await join(api, db, w)
    plan_rows(db, w, s, [(weak, "start_here", {"weak": [], "first_item_id": str(p2.id)}), (a, "normal", None)])
    nxt = (await space(api, s, w))["next"]
    assert nxt == {**nxt, "kind": "lesson", "module_id": str(weak.id), "item_id": str(p2.id),
                   "title": {"ru": "Дроби"}, "minutes": 2}
    record_fact(db, enr_of(db, w.lc, s), p2)  # done: the module's continue item
    assert (await space(api, s, w))["next"]["item_id"] == str(p1.id)
    record_fact(db, enr_of(db, w.lc, s), p1)
    assert (await space(api, s, w))["next"]["item_id"] == str(ia.id)
    # a first_item_id that is not a visible lesson (unpublished): the continue item
    drop_plan(db, w, s)
    p3 = lesson(db, w, weak, "Скрыт")
    p3.published = False
    db.commit()
    p4 = lesson(db, w, weak, "Новый")
    plan_rows(db, w, s, [(weak, "start_here", {"first_item_id": str(p3.id)}), (a, "normal", None)])
    assert (await space(api, s, w))["next"]["item_id"] == str(p4.id)


async def test_review_first_offers_the_review_quiz(db, api, flags):
    w = world(db)
    rev = make_module(db, w.lc, w.admin, title={"ru": "Проценты"}, subject="math")
    p1 = lesson(db, w, rev, "Проценты")
    check = make_assessment(db, w.lc, w.admin, placement="lesson", title={"ru": "Проверка"})
    make_assessment_version(db, check, w.admin)
    module_item(db, rev, mirror_from_assessment(db, check))
    quiz = make_assessment(db, w.lc, w.admin, placement="tests", title={"ru": "Обзор модуля"})
    make_assessment_version(db, quiz, w.admin)
    quiz_item = module_item(db, rev, mirror_from_assessment(db, quiz))
    db.commit()
    s = await join(api, db, w)
    plan_rows(db, w, s, [(rev, "review_first", None)])
    nxt = (await space(api, s, w))["next"]
    assert nxt == {**nxt, "kind": "lesson", "module_id": str(rev.id), "item_id": str(quiz_item.id)}
    assert nxt["link"]["assessment_id"] == str(quiz.id)
    # a normal module: its continue item (the lesson)
    db.execute(StudyPlanModule.__table__.update().values(mark="normal"))
    db.commit()
    assert (await space(api, s, w))["next"]["item_id"] == str(p1.id)


async def test_optional_comes_after_the_rest_and_unplanned_before_optional(db, api, flags):
    w = world(db)
    (o, io), (n, i_n) = modules(db, w, 2)
    s = await join(api, db, w)
    plan_rows(db, w, s, [(o, "optional", None), (n, "normal", None)])
    assert (await space(api, s, w))["next"]["item_id"] == str(i_n.id)
    new = make_module(db, w.lc, w.admin, title={"ru": "Новый"}, subject="math")  # published after the build
    i_new = lesson(db, w, new, "Новый урок")
    record_fact(db, enr_of(db, w.lc, s), i_n)
    assert (await space(api, s, w))["next"]["item_id"] == str(i_new.id)
    record_fact(db, enr_of(db, w.lc, s), i_new)
    assert (await space(api, s, w))["next"]["item_id"] == str(io.id)
    record_fact(db, enr_of(db, w.lc, s), io)
    assert (await space(api, s, w))["next"]["kind"] == "open_path"


async def test_a_locked_module_is_passed_over(db, api, flags):
    w = world(db)
    (a, ia), (b, ib) = modules(db, w, 2)
    s = await join(api, db, w)
    plan_rows(db, w, s, [(a, "start_here", None), (b, "normal", None)])
    e = enr_of(db, w.lc, s)
    db.add(ModuleProgress(enrollment_id=e.id, module_id=a.id, state="locked", evaluated_rules_version=1,
                          evaluated_at=clock.now()))
    db.add(ModuleProgress(enrollment_id=e.id, module_id=b.id, state="unlocked", evaluated_rules_version=1,
                          evaluated_at=clock.now()))
    db.commit()
    assert (await space(api, s, w))["next"]["item_id"] == str(ib.id)


async def test_pro_module_of_the_plan_and_free_next_stays_free(db, api, flags):
    w = world(db)
    paid = make_module(db, w.lc, w.admin, title={"ru": "Pro"}, subject="math", access_tier="paid")
    ip = lesson(db, w, paid, "Pro")
    (f, i_f), (g, ig) = modules(db, w, 2)
    s = await join(api, db, w)
    plan_rows(db, w, s, [(paid, "start_here", None), (f, "known", None), (g, "normal", None)])
    body = await space(api, s, w)
    assert body["next"] == {**body["next"], "kind": "pro", "item_id": str(ip.id), "locked": True}
    assert body["free_next"] == {**body["free_next"], "kind": "lesson", "item_id": str(ig.id), "locked": False}
    give_pass(db, s)
    body = await space(api, s, w)
    assert body["next"] == {**body["next"], "kind": "lesson", "item_id": str(ip.id), "locked": False}
    assert body["free_next"] is None


async def test_a_students_plan_never_reaches_another(db, api, flags):
    w = world(db)
    (a, ia), (b, ib) = modules(db, w, 2)
    s1 = await join(api, db, w)
    s2 = await join(api, db, w)
    plan_rows(db, w, s1, [(a, "known", None), (b, "normal", None)])
    one = await space(api, s1, w)
    two = await space(api, s2, w)
    assert one["next"]["item_id"] == str(ib.id) and "plan" in one
    assert two["next"]["item_id"] == str(ia.id) and "plan" not in two
    assert all("plan" not in m for m in (await path(api, s2, w))["courses"][0]["modules"])
    plan_rows(db, w, s2, [(b, "known", None), (a, "normal", None)])
    assert (await space(api, s2, w))["next"]["item_id"] == str(ia.id)
    assert (await space(api, s1, w))["next"]["item_id"] == str(ib.id)
    record_fact(db, enr_of(db, w.lc, s2), ia)  # s2's progress never moves s1
    assert (await space(api, s1, w))["next"]["item_id"] == str(ib.id)


# ------------------------------------------------------------------ the nudge

async def test_nudge_with_remaining_blocks_and_minutes(db, api, flags):
    w = world(db)
    (a, _ia), = modules(db, w, 1)
    topics = make_topics(db, ORT_PROFILE, {"math_1": 1, "math_2": 1, "analogies": 1, "reading": 1, "grammar": 1})
    blocks = make_diagnostic_set(db, w.exam, w.admin, topics)
    for b in blocks.values():  # 12 items per block (a new published version: versions are immutable)
        b.last_version_no += 1
        v = AssessmentVersion(assessment_id=b.id, kind="published", version_no=b.last_version_no,
                              snapshot={"schema": 1, "languages": ["ru"], "sections": [], "slots": {}},
                              content_hash=hashlib.sha256(uuid.uuid4().bytes).hexdigest(), draft_rev=b.draft_rev,
                              item_count=12, points_possible=Decimal(12), created_by_id=w.admin.id)
        db.add(v)
        db.flush()
        b.published_version_id = v.id
    db.commit()
    s = await join(api, db, w)
    plan_rows(db, w, s, [(a, "normal", None)])
    full = plan_svc.read_plan(db, w.exam, s.id).diagnostic.remaining_minutes  # GET /plan's minutes
    assert full == sum(ORT_PROFILE.diagnostic.minutes(k, 12) for k in ORT_PROFILE.part_keys) > 0
    plan = (await space(api, s, w))["plan"]
    assert plan == {"state": "none", "nudge": True, "next_part": "math_1", "remaining_blocks": 5,
                    "remaining_minutes": full}
    # skipped (owner Q2): skippable, the nudge stays
    drop_plan(db, w, s)
    plan_rows(db, w, s, [(a, "normal", None)], skipped=True)
    assert (await space(api, s, w))["plan"]["state"] == "skipped"
    assert (await space(api, s, w))["plan"]["nudge"] is True

    def final(part, status="graded"):
        b = blocks[part]
        return make_attempt(db, b, db.get(AssessmentVersion, b.published_version_id), s, status=status,
                            submitted_at=clock.now() - timedelta(minutes=1), attempt_no=1)

    final("math_1")
    final("math_2", status="in_progress")  # open: still remaining
    plan = (await space(api, s, w))["plan"]
    mine = plan_svc.read_plan(db, w.exam, s.id).diagnostic
    assert plan == {"state": "partial", "nudge": True, "next_part": "math_2", "remaining_blocks": 4,
                    "remaining_minutes": mine.remaining_minutes}
    assert mine.state == "partial" and mine.next_part == "math_2" and 0 < mine.remaining_minutes < full
    for part in ("analogies", "reading", "grammar"):
        final(part)
    db.execute(Attempt.__table__.update().where(Attempt.user_id == s.id).values(status="graded"))
    db.commit()
    assert (await space(api, s, w))["plan"] == {"state": "done", "nudge": False, "next_part": None,
                                                "remaining_blocks": 0, "remaining_minutes": 0}


async def test_space_never_builds_the_plan(db, api, flags):
    w = world(db)
    modules(db, w, 1)
    s = await join(api, db, w)
    assert "plan" not in await space(api, s, w)
    assert db.get(StudyPlan, (s.id, w.exam.id)) is None


# ------------------------------------------------------------------ «Путь»

async def test_path_marks_and_order_inside_a_stage(db, api, flags):
    w = world(db)
    stage = make_stage(db, w.lc, title={"ru": "Основа"})
    m1, m2, m3, m4 = (make_module(db, w.lc, w.admin, title={"ru": f"М{i}"}, subject="math", stage_id=stage.id)
                      for i in range(4))
    loose = make_module(db, w.lc, w.admin, title={"ru": "Вне"}, subject="general")
    for m in (m1, m2, m3, m4, loose):
        lesson(db, w, m, "Урок")
    s = await join(api, db, w)
    plan_rows(db, w, s, [(m3, "start_here", {"weak": ["t"]}), (m1, "normal", None), (loose, "normal", None),
                         (m2, "known", None)])  # m4: not in the stored plan
    mods = (await path(api, s, w))["courses"][0]["modules"]
    assert [m["id"] for m in mods] == [str(x.id) for x in (m3, m1, m2, m4, loose)]
    by = {m["id"]: m for m in mods}
    assert by[str(m3.id)]["plan"] == {"mark": "start_here", "reason": {"weak": ["t"]}}
    assert by[str(m2.id)]["plan"]["mark"] == "known" and "plan" not in by[str(m4.id)]
    assert by[str(loose.id)]["plan"] == {"mark": "normal", "reason": {}}


# ------------------------------------------------------------------ statement counts

async def test_statement_counts(db, api, flags, monkeypatch):
    w = world(db)
    (a, _), (b, _) = modules(db, w, 2)
    s = await join(api, db, w)
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "off")
    await path(api, s, w)  # evaluate once (the stored states are then stable)
    off = await count(api, s, w)
    path_off = await count(api, s, w, route=path)
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "on")
    # E5: env `on` reads the stored mode + allow-list rows (one primary-key read, the cost `allowlist` always had)
    assert await count(api, s, w) == off + 2  # no plan: the flag read and the header read only
    plan_rows(db, w, s, [(a, "known", None), (b, "normal", None)])
    with_plan = await count(api, s, w)
    assert with_plan <= off + 2, (with_plan, off)
    assert await count(api, s, w, route=path) == path_off + 2
    # flat in the content and the plan's size (diagnostic blocks included)
    extra = modules(db, w, 4)
    topics = make_topics(db, ORT_PROFILE, {"math_1": 1, "math_2": 1, "analogies": 1, "reading": 1, "grammar": 1})
    make_diagnostic_set(db, w.exam, w.admin, topics)
    await path(api, s, w)  # evaluate the new modules
    plan_rows(db, w, s, [(a, "known", None), (b, "normal", None)] + [(m, "optional", None) for m, _ in extra])
    assert await count(api, s, w) == with_plan
    assert await count(api, s, w, route=path) == path_off + 2
    # a Pro-locked next with free_next along the same rows: still within the budget
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "off")
    paid = make_module(db, w.lc, w.admin, title={"ru": "Pro"}, subject="math", access_tier="paid", position=0)
    lesson(db, w, paid, "Pro")
    await path(api, s, w)
    locked_off = await count(api, s, w)
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "on")
    plan_rows(db, w, s, [(paid, "start_here", None), (a, "normal", None)])
    assert await count(api, s, w) <= locked_off + 2


# ------------------------------------------------------------------ D5 polish: no plan row yet, the reason of «Далее»

def diag_world(db):
    w = world(db)
    topics = make_topics(db, ORT_PROFILE, {"math_1": 1, "math_2": 1, "analogies": 1, "reading": 1, "grammar": 1})
    blocks = make_diagnostic_set(db, w.exam, w.admin, topics)
    return w, topics, blocks


async def test_no_plan_row_with_a_diagnostic_gives_state_none_and_the_nudge(db, api, flags, monkeypatch):
    w, _topics, blocks = diag_world(db)
    (_a, ia), = modules(db, w, 1)
    s = await join(api, db, w)
    drop_plan(db, w, s)
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "off")
    off = await space(api, s, w)
    assert "plan" not in off and "plan" not in off["next"]
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "on")
    on = await space(api, s, w)
    full = plan_svc.read_plan(db, w.exam, s.id).diagnostic.remaining_minutes
    assert on["plan"] == {"state": "none", "nudge": True, "next_part": "math_1", "remaining_blocks": 5,
                          "remaining_minutes": full}
    assert {k: v for k, v in on.items() if k != "plan"} == off  # «Далее» stays the path's: no plan to walk
    assert on["next"]["item_id"] == str(ia.id) and "plan" not in on["next"]
    assert db.get(StudyPlan, (s.id, w.exam.id)) is None  # never builds
    # a block taken: partial, still the nudge (no redirect on the frontend: the state is not `none`)
    b = blocks["math_1"]
    make_attempt(db, b, db.get(AssessmentVersion, b.published_version_id), s, status="graded",
                 submitted_at=clock.now() - timedelta(minutes=1), attempt_no=1)
    plan = (await space(api, s, w))["plan"]
    assert plan["state"] == "partial" and plan["nudge"] is True and plan["remaining_blocks"] == 4
    # the flag off: byte-identical to before
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "off")
    assert "plan" not in await space(api, s, w)


async def test_no_plan_row_and_no_published_block_has_no_plan(db, api, flags):
    w = world(db)
    topics = make_topics(db, ORT_PROFILE, {"math_1": 1})
    make_diagnostic_set(db, w.exam, w.admin, topics, publish=False)  # drafts only
    modules(db, w, 1)
    s = await join(api, db, w)
    drop_plan(db, w, s)
    assert "plan" not in await space(api, s, w)


async def test_no_plan_row_statement_count(db, api, flags, monkeypatch):
    w, _topics, _blocks = diag_world(db)
    modules(db, w, 2)
    s = await join(api, db, w)
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "off")
    await path(api, s, w)
    drop_plan(db, w, s)
    await space(api, s, w)  # warm (the first read after the join writes once)
    off = await count(api, s, w)
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "on")
    assert await count(api, s, w) == off + 2  # E5: + the flag read (env `on` reads the stored mode)
    assert await count(api, s, w) == off + 2


async def test_next_carries_the_plan_reason(db, api, flags, monkeypatch):
    w = world(db)
    topics = make_topics(db, ORT_PROFILE, {"math_1": 2})
    (a, ia), = modules(db, w, 1)
    weak = make_module(db, w.lc, w.admin, title={"ru": "Дроби", "ky": "Бөлчөктөр"}, subject="math")
    pw = lesson(db, w, weak, "Дроби")
    s = await join(api, db, w)
    reason = {"weak": [str(topics[1].id), str(uuid.uuid4()), str(topics[0].id)], "first_item_id": str(pw.id)}
    plan_rows(db, w, s, [(weak, "start_here", reason), (a, "normal", None)])
    nxt = (await space(api, s, w))["next"]
    assert nxt["item_id"] == str(pw.id)
    assert nxt["plan"] == {"mark": "start_here", "module_title": {"ru": "Дроби", "ky": "Бөлчөктөр"},
                           "weak_topics": [topics[1].title, topics[0].title]}  # reason order, unknown ids dropped
    # an archived topic is left out
    topics[1].archived_at = clock.now()
    db.commit()
    assert (await space(api, s, w))["next"]["plan"]["weak_topics"] == [topics[0].title]
    # a module without weak topics: the mark and the module title only
    record_fact(db, enr_of(db, w.lc, s), pw)
    nxt = (await space(api, s, w))["next"]
    assert nxt["item_id"] == str(ia.id)
    assert nxt["plan"] == {"mark": "normal", "module_title": {"ru": "Модуль 0"}, "weak_topics": []}
    # the flag off: no reason
    monkeypatch.setattr(settings, "LMS_DIAGNOSTIC", "off")
    assert "plan" not in (await space(api, s, w))["next"]


async def test_a_module_the_plan_does_not_know_has_no_reason(db, api, flags):
    w = world(db)
    (a, _ia), = modules(db, w, 1)
    other = make_module(db, w.lc, w.admin, title={"ru": "Новый"}, subject="math", position=0)
    po = lesson(db, w, other, "Новый")
    s = await join(api, db, w)
    await path(api, s, w)
    plan_rows(db, w, s, [(a, "known", None)])  # `other` is not in the stored plan
    nxt = (await space(api, s, w))["next"]
    assert nxt["item_id"] == str(po.id) and "plan" not in nxt

