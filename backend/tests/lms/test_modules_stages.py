"""STUDENT_STEP1 S1 (docs/phases/STUDENT_STEP1_DESIGN.md 2, 3): course plan stages and module subject/stage.

Stage CRUD (positions dense, `limit_reached`), `PUT stages/order` (`order_incomplete`), delete detaches its modules;
staff only (`course:content.manage`); a module's `subject` and `stage_id` (stage of another course 422, unknown 404,
explicit null clears) never bump `rules_version`."""
import uuid

from sqlalchemy import select

from app.lms.modules import ids
from app.lms.modules.models import CourseModule, CourseStage
from tests.lms.modules_support import C, M, link_to_ort_exam, make_module, make_stage, structure_world
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401


def _rv(db, mid) -> int:
    db.expire_all()
    return db.get(CourseModule, uuid.UUID(str(mid))).rules_version


async def _stage(api, w, title, **body):
    r = await api.call(w.O, "POST", f"{C(w)}/stages", json={"title": {"ru": title}, **body})
    assert r.status_code == 201, r.text
    return r.json()


async def test_stage_crud_order_and_positions(db, api):
    w = structure_world(db)
    a = await _stage(api, w, "Знакомство с ОРТ")
    b = await _stage(api, w, "Математика")
    c = await _stage(api, w, "Первый", position=1)
    assert (a["position"], b["position"], c["position"]) == (1, 2, 1)
    assert set(c) == {"id", "position", "title", "modules_count"} and c["modules_count"] == 0
    r = await api.call(w.O, "GET", f"{C(w)}/stages")
    assert r.status_code == 200
    assert [(s["title"]["ru"], s["position"]) for s in r.json()["stages"]] == [
        ("Первый", 1), ("Знакомство с ОРТ", 2), ("Математика", 3)]
    # rename
    r = await api.call(w.O, "PATCH", f"{C(w)}/stages/{a['id']}", json={"title": {"ru": "Старт", "ky": "Башталыш"}})
    assert r.status_code == 200 and r.json()["title"] == {"ru": "Старт", "ky": "Башталыш"}
    assert (await api.call(w.O, "PATCH", f"{C(w)}/stages/{a['id']}", json={"title": None})).status_code == 422
    r = await api.call(w.O, "PATCH", f"{C(w)}/stages/{uuid.uuid4()}", json={"title": {"ru": "x"}})
    assert r.status_code == 404 and r.json()["error"]["code"] == "stage_not_found"
    # order: every id exactly once
    r = await api.call(w.O, "PUT", f"{C(w)}/stages/order", json={"ids": [b["id"], a["id"]]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "order_incomplete"
    r = await api.call(w.O, "PUT", f"{C(w)}/stages/order", json={"ids": [b["id"], a["id"], c["id"]]})
    assert r.status_code == 204
    stages = (await api.call(w.O, "GET", f"{C(w)}/stages")).json()["stages"]
    assert [s["id"] for s in stages] == [b["id"], a["id"], c["id"]] and [s["position"] for s in stages] == [1, 2, 3]
    # a stage of another course is not found here
    other = structure_world(db)
    foreign = make_stage(db, other.course)
    r = await api.call(w.O, "PATCH", f"{C(w)}/stages/{foreign.id}", json={"title": {"ru": "x"}})
    assert r.status_code == 404
    assert (await api.call(w.O, "DELETE", f"{C(w)}/stages/{foreign.id}")).status_code == 404


async def test_stage_cap(db, api, monkeypatch):
    w = structure_world(db)
    monkeypatch.setattr(ids, "STAGES_PER_COURSE_MAX", 2)
    await _stage(api, w, "A")
    await _stage(api, w, "B")
    r = await api.call(w.O, "POST", f"{C(w)}/stages", json={"title": {"ru": "C"}})
    assert r.status_code == 422 and r.json()["error"]["code"] == "limit_reached"
    r = await api.call(w.O, "POST", f"{C(w)}/stages", json={"title": {"ru": "x" * (ids.STAGE_TITLE_MAX + 1)}})
    assert r.status_code == 422


async def test_delete_stage_detaches_modules_and_redenses(db, api):
    w = structure_world(db)
    s1, s2, s3 = make_stage(db, w.course), make_stage(db, w.course), make_stage(db, w.course)
    live = make_module(db, w.course, stage_id=s2.id)
    gone = make_module(db, w.course, stage_id=s2.id)
    keep = make_module(db, w.course, stage_id=s3.id)
    s1_id, s2_id, s3_id = s1.id, s2.id, s3.id
    assert (await api.call(w.O, "DELETE", M(w, gone))).status_code == 204  # a deleted module keeps its stage
    stages = (await api.call(w.O, "GET", f"{C(w)}/stages")).json()["stages"]
    assert [s["modules_count"] for s in stages] == [0, 1, 1]  # live modules only
    rv = _rv(db, live.id)
    assert (await api.call(w.O, "DELETE", f"{C(w)}/stages/{s2_id}")).status_code == 204
    db.expire_all()
    assert db.get(CourseModule, live.id).stage_id is None and db.get(CourseModule, gone.id).stage_id is None
    assert db.get(CourseModule, keep.id).stage_id == s3_id
    assert db.execute(select(CourseStage.id).where(CourseStage.id == s2_id)).first() is None
    assert _rv(db, live.id) == rv  # no gating rule changed
    stages = (await api.call(w.O, "GET", f"{C(w)}/stages")).json()["stages"]
    assert [(s["id"], s["position"]) for s in stages] == [(str(s1_id), 1), (str(s3_id), 2)]
    assert (await api.call(w.O, "DELETE", f"{C(w)}/stages/{s2_id}")).status_code == 404


async def test_stages_are_staff_only(db, api):
    w = structure_world(db)
    s = make_stage(db, w.course)
    for user in (w.S, w.OA):
        assert (await api.call(user, "GET", f"{C(w)}/stages")).status_code == 403
        assert (await api.call(user, "POST", f"{C(w)}/stages", json={"title": {"ru": "x"}})).status_code == 403
        assert (await api.call(user, "DELETE", f"{C(w)}/stages/{s.id}")).status_code == 403
    assert (await api.call(w.X, "GET", f"{C(w)}/stages")).status_code == 404
    assert (await api.call(w.T, "GET", f"{C(w)}/stages")).status_code == 200  # the assistant manages content


async def test_module_subject_and_stage(db, api):
    w = structure_world(db)
    link_to_ort_exam(db, w.course, w.O)  # G0: subjects only in an ORT-resolved course
    s = make_stage(db, w.course)
    r = await api.call(w.O, "POST", f"{C(w)}/modules",
                       json={"title": {"ru": "Дроби"}, "subject": "math", "stage_id": str(s.id)})
    assert r.status_code == 201, r.text
    m = r.json()
    assert m["subject"] == "math" and m["stage_id"] == str(s.id) and m["rules_version"] == 1
    assert (await api.call(w.O, "POST", f"{C(w)}/modules", json={"title": {"ru": "x"}, "subject": "physics"})
            ).status_code == 422
    # stage of another course: 422; unknown stage: 404
    foreign = make_stage(db, structure_world(db).course)
    r = await api.call(w.O, "PATCH", M(w, m["id"]), json={"stage_id": str(foreign.id)})
    assert r.status_code == 422 and r.json()["error"]["code"] == "stage_other_course"
    r = await api.call(w.O, "PATCH", M(w, m["id"]), json={"stage_id": str(uuid.uuid4())})
    assert r.status_code == 404 and r.json()["error"]["code"] == "stage_not_found"
    r = await api.call(w.O, "POST", f"{C(w)}/modules", json={"title": {"ru": "x"}, "stage_id": str(foreign.id)})
    assert r.status_code == 422 and r.json()["error"]["code"] == "stage_other_course"
    # explicit null clears; neither field bumps rules_version
    r = await api.call(w.O, "PATCH", M(w, m["id"]), json={"subject": None, "stage_id": None})
    assert r.status_code == 200 and r.json()["subject"] is None and r.json()["stage_id"] is None
    r = await api.call(w.O, "PATCH", M(w, m["id"]), json={"subject": "reading", "stage_id": str(s.id)})
    assert r.json()["subject"] == "reading" and r.json()["rules_version"] == 1
    # any other field still bumps
    r = await api.call(w.O, "PATCH", M(w, m["id"]), json={"published": True, "subject": "grammar"})
    assert r.json()["rules_version"] == 2 and r.json()["subject"] == "grammar"
    staff = (await api.call(w.O, "GET", f"{C(w)}/modules")).json()["modules"]
    assert staff[0]["subject"] == "grammar" and staff[0]["stage_id"] == str(s.id)
    assert (await api.call(w.O, "GET", f"{C(w)}/stages")).json()["stages"][0]["modules_count"] == 1
