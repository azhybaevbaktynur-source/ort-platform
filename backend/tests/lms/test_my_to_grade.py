"""Staff redesign R5: `GET /me/to-grade` (the teacher's «На проверке» page, staff-ui-redesign.md §6).

Published live assignments with `pending_review` hand-ins over every course where the caller is an active teacher or
assistant, oldest waiting first, paginated (offset cursor); `total` counts the waiting hand-ins. Students, org admins,
outsiders and the platform admin get an empty list (only their own staff enrollments count). Test-student hand-ins,
deleted assignments, unpublished assignments and deleted courses are left out. Bounded statements (no N+1)."""
from sqlalchemy import update

from app.lms.core.models import utcnow
from app.lms.enrollments.models import Enrollment
from tests.lms.factories import enroll, make_user
from tests.lms.modules_support import make_assignment, structure_world
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401
from tests.lms.test_todo import count_statements, pending


async def mine(api, user, **params):
    qs = "&".join(f"{k}={v}" for k, v in params.items())
    r = await api.call(user, "GET", "/me/to-grade" + (f"?{qs}" if qs else ""))
    assert r.status_code == 200, r.text
    return r.json()


async def test_lists_waiting_work_across_courses_oldest_first(db, api):
    w = structure_world(db)
    w2 = structure_world(db)
    enroll(db, w2.course, w.O, role="teacher")  # the same teacher in a second course
    a1 = make_assignment(db, w.course, w.O, kind="text", title={"en": "Essay"})
    a2 = make_assignment(db, w2.course, w2.O, kind="file", title={"en": "Upload"})
    graded = make_assignment(db, w.course, w.O, kind="text")
    draft = make_assignment(db, w.course, w.O, kind="text", published=False)
    gone = make_assignment(db, w.course, w.O, kind="text")
    pending(db, a1, w.enr, minutes_ago=5)
    pending(db, a1, w.enr2, minutes_ago=1)
    pending(db, a2, w2.enr, minutes_ago=60)
    pending(db, graded, w.enr, state="graded")
    pending(db, draft, w.enr, minutes_ago=90)
    pending(db, gone, w.enr, minutes_ago=120)
    gone.soft_delete(w.O.id)
    db.commit()
    out = await mine(api, w.O)
    assert [i["assignment_id"] for i in out["items"]] == [str(a2.id), str(a1.id)]
    assert [i["needs_grading"] for i in out["items"]] == [1, 2]
    assert out["total"] == 3 and out["next_cursor"] is None
    first = out["items"][0]
    assert first["course_id"] == str(w2.course.id) and first["title"] == {"en": "Upload"} and first["kind"] == "file"
    assert first["course_title"] == dict(w2.course.title) and first["course_default_language"] == w2.course.default_language
    assert first["oldest_submitted_at"]
    # the other course's own teacher sees only that course
    out2 = await mine(api, w2.O)
    assert [i["assignment_id"] for i in out2["items"]] == [str(a2.id)] and out2["total"] == 1


async def test_only_own_staff_enrollments(db, api):
    w = structure_world(db)
    a = make_assignment(db, w.course, w.O, kind="text")
    pending(db, a, w.enr)
    assert (await mine(api, w.T))["total"] == 1  # assistant
    for user in (w.S, w.OA, w.X, make_user(db, platform_admin=True)):
        out = await mine(api, user)
        assert out == {"items": [], "next_cursor": None, "total": 0}
    # a removed teacher sees nothing any more
    db.execute(update(Enrollment).where(Enrollment.course_id == w.course.id, Enrollment.user_id == w.T.id)
               .values(state="removed", removed_at=utcnow()))
    db.commit()
    assert (await mine(api, w.T))["total"] == 0


async def test_test_student_and_deleted_course_left_out(db, api):
    w = structure_world(db)
    a = make_assignment(db, w.course, w.O, kind="text")
    tester = enroll(db, w.course, make_user(db))
    tester.is_test_student = True
    db.commit()
    pending(db, a, tester)
    assert (await mine(api, w.O))["total"] == 0
    pending(db, a, w.enr)
    assert (await mine(api, w.O))["total"] == 1
    w.course.soft_delete(w.O.id)
    db.commit()
    assert (await mine(api, w.O))["items"] == []


async def test_pages_and_bounded_statements(db, api):
    w = structure_world(db)
    a0 = make_assignment(db, w.course, w.O)
    pending(db, a0, w.enr)
    with count_statements() as small:
        await mine(api, w.O, limit=5)
    students = [enroll(db, w.course, make_user(db)) for _ in range(3)]
    for i in range(7):
        a = make_assignment(db, w.course, w.O, title={"en": f"A{i}"})
        for j, e in enumerate(students):
            pending(db, a, e, minutes_ago=1000 - i * 10 - j)
    with count_statements() as large:
        page1 = await mine(api, w.O, limit=5)
    assert [i["title"]["en"] for i in page1["items"]] == [f"A{i}" for i in range(5)]
    assert page1["total"] == 22 and page1["next_cursor"]
    assert len(large) <= len(small) + 1, (len(small), len(large))  # no N+1
    page2 = await mine(api, w.O, limit=5, cursor=page1["next_cursor"])
    assert [i["title"]["en"] for i in page2["items"]][:2] == ["A5", "A6"]
    assert len(page2["items"]) == 3 and page2["next_cursor"] is None


async def test_bad_cursor_is_400(db, api):
    w = structure_world(db)
    r = await api.call(w.O, "GET", "/me/to-grade?cursor=not-a-cursor")
    assert r.status_code in (400, 422) and r.json()["error"]["code"] == "invalid_cursor"
