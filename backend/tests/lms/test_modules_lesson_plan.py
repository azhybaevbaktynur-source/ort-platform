"""STUDENT_STEP1 S1 (docs/designs/student-lessons.md 2-4): lesson units and the student plan payload.

Staff: `lesson_item_id` link rules (every `details.reason`), attach on create, detach with null, no `rules_version`
bump, cross-module move 409 `lesson_linked` for an attached item (an owner moves with its parts), deleting an owner detaches its items, `placement: tests` of an attached
check 409, duplicate copies links/subject/stage. Student: `stages`, `subject`/`subject_source`, the «NN. » strip only
in fallback mode (a strategy module is `general`, never `math`), the `lesson` block (video state, check points), the
attached rows' owner, `up_next` skipping attached rows, the two progress figures, a legacy course unchanged, a locked
owner without lesson details. Plus the pure fallback table (`modules/plan.py`)."""
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.lms.assessments.models import Assessment
from app.lms.core.models import utcnow
from app.lms.modules import plan
from app.lms.modules.models import CourseModule, ModuleItem
from app.lms.taxonomy.profiles.ort import ORT_PROFILE
from tests.lms.factories import make_submission
from tests.lms.modules_support import (
    C, I, M, lesson_quiz, link_to_ort_exam, make_item, make_module, make_page, make_stage, make_video, published_quiz, record_fact,
    structure_world,
)
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401


# ------------------------------------------------------------------ pure fallback (4.2)

@pytest.mark.parametrize("title", [{"ru": "01. Математика: дроби"}, {"en": "Grammar"}, {"ru": "Как устроен ОРТ"}, {}])
def test_no_stored_subject_means_no_subject(title):
    """2026-12-08: no title guessing; the studio stores every subject."""
    assert plan.subject_of(None, title, "ru", profile=ORT_PROFILE) == (None, None)
    assert plan.subject_of("", title, "ru", profile=ORT_PROFILE) == (None, None)
    assert plan.subject_of("math", title, "ru", profile=ORT_PROFILE) == ("math", "stored")
    assert plan.subject_of("math", title, "ru", profile=None) == (None, None)


def test_display_title_always_strips_the_number():
    """Owner D3 2026-12-08: the leading «NN. » goes for every module, with or without a stored subject."""
    assert plan.display_title_of({"ru": "01. Математика", "en": "1.Math", "ky": "Математика"}, None) == {
        "ru": "Математика", "en": "Math", "ky": "Математика"}
    assert plan.display_title_of({"ru": "01. Математика", "ky": "00. ЖРТ кандай түзүлгөн"}, "math") == {
        "ru": "Математика", "ky": "ЖРТ кандай түзүлгөн"}
    assert plan.display_title_of({"ru": "2024. Год"}, None) == {"ru": "2024. Год"}  # 4 digits: not a number prefix
    assert plan.display_title_of({"ru": "2024. Год"}, "math") == {"ru": "2024. Год"}
    assert plan.display_title_of({"ru": "Ок. 5. Дроби"}, "math") == {"ru": "Ок. 5. Дроби"}  # only a leading number
    assert plan.display_title_of(None, "math") == {}
    assert plan.subject_of("reading", {"ru": "Математика"}, "ru", profile=ORT_PROFILE) == ("reading", "stored")
    assert plan.subject_of(None, {"ru": "Математика"}, "ru", profile=ORT_PROFILE) == (None, None)
    # G1: a stored value outside the profile reads as null
    assert plan.subject_of("chemistry", {"ru": "Математика"}, "ru", profile=ORT_PROFILE) == (None, None)
    # G0: a course without a subject profile has no subject, stored or guessed
    assert plan.subject_of("reading", {"ru": "Математика"}, "ru", profile=None) == (None, None)
    assert plan.subject_of(None, {"ru": "Математика"}, "ru", profile=None) == (None, None)


# ------------------------------------------------------------------ worlds

class LW:
    pass


def lesson_world(db):
    """One module with two lessons: page 1 (+ video + check attached via the DB), page 2 (own); an unattached lesson
    check and a tests-placement review."""
    x = LW()
    x.w = w = structure_world(db)
    x.m = make_module(db, w.course, w.O, title={"en": "Fractions"}, subject="math")
    x.p1 = make_item(db, x.m, make_page(db, w.course, w.O, title="Lesson 1"), duration_s=600)
    x.video = make_video(db, w.course, w.O, duration_s=300)
    x.vid = make_item(db, x.m, kind="video", video_id=x.video.id, duration_s=300)
    x.quiz = lesson_quiz(db, w.course, w.O, questions=5)
    x.chk = make_item(db, x.m, x.quiz)
    x.p2 = make_item(db, x.m, make_page(db, w.course, w.O, title="Lesson 2"), duration_s=300)
    x.loose_quiz = lesson_quiz(db, w.course, w.O, questions=3)
    x.loose = make_item(db, x.m, x.loose_quiz)
    x.review = make_item(db, x.m, published_quiz(db, w.course, w.O))  # placement tests
    return x


def _link(db, item, owner):
    db.expire_all()
    row = db.get(ModuleItem, item.id)
    row.lesson_item_id = owner.id
    db.commit()


async def _outline(api, w, user=None):
    r = await api.call(user or w.S, "GET", f"{C(w)}/modules")
    assert r.status_code == 200, r.text
    return r.json()


def _rows(body):
    return {i["id"]: i for m in body["modules"] for i in m["items"]}


def _rv(db, m) -> int:
    db.expire_all()
    return db.get(CourseModule, m.id).rules_version


# ------------------------------------------------------------------ staff: link rules

async def test_link_rules_each_reason(db, api):
    x = lesson_world(db)
    w = x.w

    async def link(item, owner_id, module=None):
        return await api.call(w.O, "PATCH", I(w, module or x.m, item), json={"lesson_item_id": str(owner_id)})

    def reason(r):
        assert r.status_code == 422, r.text
        body = r.json()["error"]
        assert body["code"] == "lesson_link_invalid"
        return body["details"]["reason"]

    other = make_module(db, w.course, w.O)
    far = make_item(db, other, make_page(db, w.course, w.O))
    url = make_item(db, x.m, "https://example.org")
    assert reason(await link(x.p1, x.p1.id)) == "self"
    assert reason(await link(x.vid, far.id)) == "not_same_module"
    assert reason(await link(x.vid, uuid.uuid4())) == "not_same_module"
    assert reason(await link(x.vid, x.chk.id)) == "owner_not_page"
    assert reason(await link(url, x.p1.id)) == "kind_not_attachable"
    assert reason(await link(x.review, x.p1.id)) == "kind_not_attachable"  # placement tests
    assert reason(await link(x.p2, x.p1.id)) == "kind_not_attachable"
    rv = _rv(db, x.m)
    r = await link(x.vid, x.p1.id)
    assert r.status_code == 200 and r.json()["lesson_item_id"] == str(x.p1.id)
    assert (await link(x.chk, x.p1.id)).status_code == 200
    assert _rv(db, x.m) == rv  # a lesson link is no gating rule
    v2 = make_item(db, x.m, kind="video", video_id=make_video(db, w.course, w.O).id)
    assert reason(await link(v2, x.p1.id)) == "owner_has_video"
    assert reason(await link(x.loose, x.p1.id)) == "owner_has_check"
    assert (await link(x.vid, x.p1.id)).status_code == 200  # re-linking to the same owner is fine
    # an owner that is itself attached (only reachable through data written outside the API)
    _link(db, x.p2, x.p1)
    assert reason(await link(v2, x.p2.id)) == "owner_attached"
    # detach with null
    r = await api.call(w.O, "PATCH", I(w, x.m, x.chk), json={"lesson_item_id": None})
    assert r.status_code == 200 and r.json()["lesson_item_id"] is None
    staff = (await api.call(w.O, "GET", f"{C(w)}/modules")).json()["modules"]
    items = {i["id"]: i for i in staff[0]["items"]}
    assert items[str(x.vid.id)]["lesson_item_id"] == str(x.p1.id) and items[str(x.chk.id)]["lesson_item_id"] is None


async def test_attach_on_create(db, api):
    x = lesson_world(db)
    w = x.w
    v = make_video(db, w.course, w.O)
    r = await api.call(w.O, "POST", f"{M(w, x.m)}/items",
                       json={"kind": "video", "video_id": str(v.id), "lesson_item_id": str(x.p2.id), "published": True})
    assert r.status_code == 201, r.text
    assert r.json()["lesson_item_id"] == str(x.p2.id)
    r = await api.call(w.O, "POST", f"{M(w, x.m)}/items",
                       json={"kind": "video", "video_id": str(v.id), "lesson_item_id": str(x.p2.id)})
    assert r.status_code == 422 and r.json()["error"]["details"]["reason"] == "owner_has_video"
    r = await api.call(w.O, "POST", f"{M(w, x.m)}/items",
                       json={"kind": "url", "url": "https://example.org", "lesson_item_id": str(x.p2.id)})
    assert r.status_code == 422 and r.json()["error"]["details"]["reason"] == "kind_not_attachable"
    q = lesson_quiz(db, w.course, w.O)
    r = await api.call(w.O, "POST", f"{M(w, x.m)}/items",
                       json={"kind": "assignment", "assignment_id": str(q.id), "lesson_item_id": str(x.p2.id)})
    assert r.status_code == 201 and r.json()["lesson_item_id"] == str(x.p2.id)


async def test_move_delete_placement_and_duplicate(db, api):
    x = lesson_world(db)
    w = x.w
    _link(db, x.vid, x.p1)
    _link(db, x.chk, x.p1)
    other = make_module(db, w.course, w.O)
    # an attached video or check never moves to another module on its own
    r = await api.call(w.O, "PUT", f"{I(w, x.m, x.vid)}/move", json={"module_id": str(other.id), "position": 1})
    assert r.status_code == 409 and r.json()["error"]["code"] == "lesson_linked"
    r = await api.call(w.O, "PUT", f"{I(w, x.m, x.vid)}/move", json={"module_id": str(x.m.id), "position": 1})
    assert r.status_code == 200  # within the module: fine
    assert (await api.call(w.O, "PUT", f"{I(w, x.m, x.p2)}/move",
                           json={"module_id": str(other.id), "position": 1})).status_code == 200
    # placement tests while attached: 409; after detaching: fine
    asm = db.get(Assessment, x.quiz.assessment_id)
    r = await api.call(w.O, "PATCH", f"{C(w)}/assessments/{asm.id}", json={"draft_rev": asm.draft_rev,
                                                                           "placement": "tests"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "lesson_linked"
    # duplicate: subject, stage and links copied, the links point inside the copy
    s = make_stage(db, w.course)
    assert (await api.call(w.O, "PATCH", M(w, x.m), json={"stage_id": str(s.id)})).status_code == 200
    r = await api.call(w.O, "POST", f"{M(w, x.m)}/duplicate")
    assert r.status_code == 201, r.text
    copy = r.json()
    assert copy["subject"] == "math" and copy["stage_id"] == str(s.id)
    by_kind = {}
    for it in copy["items"]:
        by_kind.setdefault(it["kind"], []).append(it)
    owner = next(i for i in copy["items"] if i["page_id"] == str(db.get(ModuleItem, x.p1.id).page_id))
    linked = [i for i in copy["items"] if i["lesson_item_id"]]
    assert {i["lesson_item_id"] for i in linked} == {owner["id"]} and len(linked) == 2
    # deleting the owner detaches its items (one UPDATE)
    assert (await api.call(w.O, "DELETE", I(w, x.m, x.p1))).status_code == 204
    db.expire_all()
    assert db.get(ModuleItem, x.vid.id).lesson_item_id is None and db.get(ModuleItem, x.chk.id).lesson_item_id is None
    asm = db.get(Assessment, x.quiz.assessment_id)
    assert (await api.call(w.O, "DELETE", I(w, copy["id"], owner["id"]))).status_code == 204
    r = await api.call(w.O, "PATCH", f"{C(w)}/assessments/{asm.id}", json={"draft_rev": asm.draft_rev,
                                                                           "placement": "tests"})
    assert r.status_code == 200, r.text


# ------------------------------------------------------------------ student payload

async def test_student_lesson_unit_payload(db, api):
    x = lesson_world(db)
    w = x.w
    _link(db, x.vid, x.p1)
    _link(db, x.chk, x.p1)
    link_to_ort_exam(db, w.course, w.O)  # G0: subjects only in an ORT-resolved course
    body = await _outline(api, w)
    rows = _rows(body)
    mod = body["modules"][0]
    assert mod["subject"] == "math" and mod["subject_source"] == "stored" and mod["number"] == 1
    assert mod["title"] == {"en": "Fractions"} and mod["stage_id"] is None and body["stages"] == []
    owner = rows[str(x.p1.id)]
    assert owner["lesson_item_id"] is None
    assert owner["lesson"] == {"video_item_id": str(x.vid.id), "video_done": False, "check_item_id": str(x.chk.id),
                               "check": {"assessment_id": str(x.quiz.assessment_id), "questions": 5, "state": "none",
                                         "points": None, "points_possible": None, "best_percent": None}}
    assert rows[str(x.vid.id)]["lesson_item_id"] == str(x.p1.id) and rows[str(x.vid.id)]["lesson"] is None
    assert rows[str(x.chk.id)]["lesson_item_id"] == str(x.p1.id)
    assert rows[str(x.chk.id)]["link"]["assessment_id"] == str(x.quiz.assessment_id)
    assert rows[str(x.p2.id)]["lesson"] is None  # a page without attachments is a plain lesson
    # own rows that are not lesson checks: p1, p2, review; checks: chk + the unattached one
    assert (mod["done"], mod["total"]) == (0, 3)
    assert body["progress"] == {"done": 0, "total": 3, "duration_s": 600 + 300 + 300, "checks_done": 0,
                                "checks_total": 2}
    assert body["up_next"]["item_id"] == str(x.p1.id) and body["up_next"]["module_title"] == {"en": "Fractions"}
    # the owner viewed: up_next skips the attached video and check, goes to lesson 2
    record_fact(db, w.enr, x.p1)
    record_fact(db, w.enr, x.vid)
    make_submission(db, db.get(Assessment, x.quiz.assessment_id), w.enr, assignment_id=x.quiz.id, state="graded",
                    effective_points=Decimal("4"), points_possible=Decimal("5"), released_at=utcnow())
    body = await _outline(api, w)
    rows = _rows(body)
    assert body["up_next"]["item_id"] == str(x.p2.id)
    lesson = rows[str(x.p1.id)]["lesson"]
    assert lesson["video_done"] is True
    assert lesson["check"] == {"assessment_id": str(x.quiz.assessment_id), "questions": 5, "state": "done",
                               "points": 4.0, "points_possible": 5.0, "best_percent": 80.0}
    assert body["progress"]["done"] == 1 and body["progress"]["checks_done"] == 1
    # unreleased grade: done, but no points
    make_submission(db, db.get(Assessment, x.loose_quiz.assessment_id), w.enr, assignment_id=x.loose_quiz.id,
                    state="pending_review")
    body = await _outline(api, w)
    assert body["progress"]["checks_done"] == 2
    # staff lessons_count: an attached video is part of its lesson
    staff = (await api.call(w.O, "GET", f"{C(w)}/modules")).json()["modules"][0]
    assert staff["lessons_count"] == 2


async def test_attached_row_of_an_invisible_owner_is_an_own_row(db, api):
    x = lesson_world(db)
    w = x.w
    _link(db, x.vid, x.p2)
    db.get(ModuleItem, x.p2.id).published = False
    db.commit()
    rows = _rows(await _outline(api, w))
    assert str(x.p2.id) not in rows and rows[str(x.vid.id)]["lesson_item_id"] is None


async def test_locked_owner_carries_no_lesson_details(db, api):
    x = lesson_world(db)
    w = x.w
    _link(db, x.vid, x.p1)
    _link(db, x.chk, x.p1)
    db.get(CourseModule, x.m.id).unlock_at = datetime.now(timezone.utc) + timedelta(days=3)
    db.commit()
    body = await _outline(api, w)
    rows = _rows(body)
    assert rows[str(x.p1.id)]["locked"] is True and rows[str(x.p1.id)]["lesson"] is None
    assert rows[str(x.chk.id)]["link"] == {"page_id": None, "file_id": None, "assignment_id": None,
                                           "assessment_id": None, "assignment_kind": "quiz", "url": None,
                                           "placement": None}
    assert body["up_next"] is None


async def test_stages_subjects_and_title_fallback(db, api):
    w = structure_world(db)
    link_to_ort_exam(db, w.course, w.O)  # G0: an ORT lesson course keeps the title fallback
    s1, s2, empty = make_stage(db, w.course, title={"ru": "Старт"}), make_stage(db, w.course), make_stage(db, w.course)
    intro = make_module(db, w.course, w.O, title={"ru": "01. Как устроен ОРТ"}, stage_id=s1.id)
    strat = make_module(db, w.course, w.O, title={"ru": "02. Стратегия: математика"}, stage_id=s1.id)
    mathm = make_module(db, w.course, w.O, title={"ru": "03. Математика: дроби", "en": "3. Math"}, stage_id=s2.id)
    stored = make_module(db, w.course, w.O, title={"ru": "04. Чтение"}, subject="grammar")
    hidden = make_module(db, w.course, w.O, title={"ru": "Скрытый"}, stage_id=empty.id, published=False)
    p = make_item(db, intro, make_page(db, w.course, w.O))
    make_item(db, strat, make_page(db, w.course, w.O))
    make_item(db, mathm, make_page(db, w.course, w.O))
    make_item(db, stored, make_page(db, w.course, w.O))
    make_item(db, hidden, make_page(db, w.course, w.O))
    record_fact(db, w.enr, p)
    body = await _outline(api, w)
    mods = {m["id"]: m for m in body["modules"]}
    assert (mods[str(intro.id)]["subject"], mods[str(intro.id)]["subject_source"]) == (None, None)
    assert mods[str(strat.id)]["subject"] is None  # no title guessing
    assert mods[str(mathm.id)]["subject"] is None
    assert mods[str(stored.id)]["subject"] == "grammar" and mods[str(stored.id)]["subject_source"] == "stored"
    assert mods[str(intro.id)]["title"] == {"ru": "Как устроен ОРТ"}
    assert mods[str(mathm.id)]["title"] == {"ru": "Математика: дроби", "en": "Math"}
    assert mods[str(stored.id)]["title"] == {"ru": "Чтение"}  # owner D3: stripped with a stored subject too
    assert [m["number"] for m in body["modules"]] == [1, 2, 3, 4]
    assert mods[str(intro.id)]["stage_id"] == str(s1.id) and mods[str(stored.id)]["stage_id"] is None
    # stages with a visible module only, by position; a module is done when all its rows are
    assert body["stages"] == [
        {"id": str(s1.id), "position": 1, "title": {"ru": "Старт"}, "modules_total": 2, "modules_done": 1},
        {"id": str(s2.id), "position": 2, "title": dict(s2.title), "modules_total": 1, "modules_done": 0},
    ]
    assert body["up_next"]["module_title"] == {"ru": "Стратегия: математика"}
    # the org admin reads the same shape (nobody's progress)
    obs = await _outline(api, w, w.OA)
    assert [s["modules_done"] for s in obs["stages"]] == [0, 0]
    assert obs["modules"][0]["title"] == {"ru": "Как устроен ОРТ"}
    # the staff outline keeps the stored title and subject (no fallback)
    staff = {m["id"]: m for m in (await api.call(w.O, "GET", f"{C(w)}/modules")).json()["modules"]}
    assert staff[str(intro.id)]["title"] == {"ru": "01. Как устроен ОРТ"} and staff[str(intro.id)]["subject"] is None


async def test_legacy_course_progress_unchanged(db, api):
    """No stages, no links, no lesson checks: the figures are the F5a ones and the checks figures are zero."""
    w = structure_world(db)
    m = make_module(db, w.course, w.O, title={"en": "Module"})
    p = make_item(db, m, make_page(db, w.course, w.O), duration_s=600)
    make_item(db, m, None, title_override={"en": "Header"})
    make_item(db, m, published_quiz(db, w.course, w.O))
    make_item(db, m, "https://example.org", duration_s=120)
    record_fact(db, w.enr, p)
    body = await _outline(api, w)
    assert body["progress"] == {"done": 1, "total": 3, "duration_s": 720, "checks_done": 0, "checks_total": 0}
    # G0: a general course has no subject (no title guess)
    assert body["stages"] == [] and body["modules"][0]["subject"] is None
    assert all(i["lesson_item_id"] is None and i["lesson"] is None for i in body["modules"][0]["items"])
    assert db.execute(select(func.count()).select_from(ModuleItem)
                      .where(ModuleItem.lesson_item_id.isnot(None))).scalar() == 0



def _order(db, module):
    return [i.id for i in db.execute(select(ModuleItem).where(ModuleItem.module_id == module.id,
                                                              ModuleItem.deleted_at.is_(None))
                                     .order_by(ModuleItem.position)
                                     .execution_options(populate_existing=True)).scalars()]


async def test_lesson_moves_with_its_parts(db, api):
    """Teacher outline 2026-12-13: moving a lesson page moves its attached video and check, right after it, within the
    module and to another module (positions dense in both); the student lesson stays one unit."""
    x = lesson_world(db)
    w = x.w
    _link(db, x.vid, x.p1)
    _link(db, x.chk, x.p1)
    # within the module: p1 to the end -> p2, loose, review, p1, vid, chk
    r = await api.call(w.O, "PUT", f"{I(w, x.m, x.p1)}/move", json={"module_id": str(x.m.id), "position": 4})
    assert r.status_code == 200, r.text
    assert _order(db, x.m) == [x.p2.id, x.loose.id, x.review.id, x.p1.id, x.vid.id, x.chk.id]
    # to another module (one item already there), at position 1
    other = make_module(db, w.course, w.O)
    first = make_item(db, other, make_page(db, w.course, w.O, title="Other"))
    r = await api.call(w.O, "PUT", f"{I(w, x.m, x.p1)}/move", json={"module_id": str(other.id), "position": 1})
    assert r.status_code == 200, r.text
    assert _order(db, other) == [x.p1.id, x.vid.id, x.chk.id, first.id]
    assert _order(db, x.m) == [x.p2.id, x.loose.id, x.review.id]
    positions = db.execute(select(ModuleItem.position).where(ModuleItem.module_id == other.id)
                           .order_by(ModuleItem.position)).scalars().all()
    assert positions == [1, 2, 3, 4]
    for it in (x.vid, x.chk):
        assert db.get(ModuleItem, it.id, populate_existing=True).lesson_item_id == x.p1.id
    # the student sees one lesson with its video and check in the new module
    owner = _rows(await _outline(api, w))[str(x.p1.id)]
    assert owner["lesson"]["video_item_id"] == str(x.vid.id) and owner["lesson"]["check_item_id"] == str(x.chk.id)
