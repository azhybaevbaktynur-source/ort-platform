"""Journey fix 2026-12 (sux-fix1): a lesson check's access follows the module that holds it, never its own `access_tier`.

Platform-course quizzes default to `access_tier = paid` (S3), so every lesson check was refused (403 `access_required`)
for students without Pro, even in a free module. Rule: for `placement = lesson`, a free module -> free, a Pro module ->
Pro; the column is ignored. Proven for the inline start and answer, the old player start, the lobby and the student
list, and the resume of an open attempt after the pass ended."""
from __future__ import annotations

from sqlalchemy import update

from app.lms.access.models import AccessPass
from app.lms.assignments.sync import mirror_from_assessment
from app.lms.core import clock
from app.lms.organizations.defaults import ensure_platform_org
from app.lms.organizations.ids import platform_org_id
from tests.lms.access_support import give_pass
from tests.lms.attempt_support import attempt_stubs  # noqa: F401
from tests.lms.factories import enroll, make_user
from tests.lms.gradebook_support import no_scored_hooks  # noqa: F401
from tests.lms.modules_support import make_item, make_module
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401
from tests.lms.test_inline_check import answer, code, lesson_quiz, start


def platform_check(db, *, module_tier: str, n: int = 2):
    """A lesson check (`access_tier = paid`, the platform default) in a platform course, held by a module of
    `module_tier`; the course always has a Pro module, so the Pro rules are live."""
    ensure_platform_org(db.connection())
    db.commit()
    q = lesson_quiz(db, n)
    q.course.organization_id = platform_org_id()
    q.assessment.access_tier = "paid"
    db.commit()
    asg = mirror_from_assessment(db, q.assessment)
    db.commit()
    free = make_module(db, q.course, q.teacher, title={"en": "Free"})
    pro = make_module(db, q.course, q.teacher, title={"en": "Pro"}, access_tier="paid")
    make_item(db, free if module_tier == "free" else pro, asg)
    if module_tier == "free":
        make_item(db, pro, None)  # a header: the Pro module exists and is published
    return q


async def lobby(api, q, user=None):
    r = await api.call(user or q.student, "GET", q.base)
    assert r.status_code == 200, r.text
    return r.json()


async def test_free_module_check_is_open_without_pro(db, api):
    q = platform_check(db, module_tier="free")
    lb = await lobby(api, q)
    assert (lb["locked"], lb["access_tier"], lb["can_start"]) == (False, "free", True)
    r = await start(api, q)
    assert r.status_code == 201, r.text
    aid = r.json()["attempt_id"]
    r = await answer(api, q.student, aid, 1, "B")
    assert r.status_code == 200, r.text
    assert (await api.call(q.student, "GET", f"/attempts/{aid}/inline")).status_code == 200
    # the old player start of the same check (a second attempt; the first is still open, so it resumes it)
    r = await api.call(q.student, "POST", f"{q.base}/attempts", json={})
    assert r.status_code in (200, 201), r.text
    rows = (await api.call(q.student, "GET", f"/courses/{q.cid}/assessments")).json()
    row = next(x for x in (rows.get("items", rows) if isinstance(rows, dict) else rows) if x["id"] == str(q.assessment.id))
    assert (row["locked"], row["access_tier"]) == (False, "free")


async def test_pro_module_check_is_refused_without_pro(db, api):
    q = platform_check(db, module_tier="pro")
    r = await start(api, q)
    assert r.status_code == 403 and code(r) == "access_required"
    r = await api.call(q.student, "POST", f"{q.base}/attempts", json={})
    assert r.status_code == 403 and code(r) == "access_required"


async def test_pro_student_opens_both(db, api):
    for tier in ("free", "pro"):
        q = platform_check(db, module_tier=tier)
        give_pass(db, q.student)
        lb = await lobby(api, q)
        assert lb["locked"] is False and lb["can_start"] is True
        r = await start(api, q)
        assert r.status_code == 201, (tier, r.text)
        r = await answer(api, q.student, r.json()["attempt_id"], 1, "B")
        assert r.status_code == 200, (tier, r.text)


async def test_free_column_in_a_pro_module_is_still_pro(db, api):
    q = platform_check(db, module_tier="pro")
    q.assessment.access_tier = "free"
    db.commit()
    r = await start(api, q)
    assert r.status_code == 403 and code(r) == "access_required"


async def test_resume_follows_the_module_after_the_pass_ends(db, api):
    for tier, refused in (("free", False), ("pro", True)):
        q = platform_check(db, module_tier=tier, n=3)
        p = give_pass(db, q.student)
        r = await start(api, q)
        assert r.status_code == 201, r.text
        aid = r.json()["attempt_id"]
        assert (await answer(api, q.student, aid, 1, "B")).status_code == 200
        db.execute(update(AccessPass).where(AccessPass.id == p.id).values(revoked_at=clock.now()))
        db.commit()
        r = await answer(api, q.student, aid, 2, "B")
        if refused:
            assert r.status_code == 403 and code(r) == "access_required", r.text
        else:
            assert r.status_code == 200, r.text


async def test_non_platform_course_is_unaffected(db, api):
    # a non-platform course: a lesson check in a "paid" module is never locked (Pro exists only in platform courses)
    q = lesson_quiz(db, 2)
    q.assessment.access_tier = "paid"
    db.commit()
    asg = mirror_from_assessment(db, q.assessment)
    db.commit()
    make_item(db, make_module(db, q.course, q.teacher, title={"en": "M"}), asg)
    other = make_user(db)
    enroll(db, q.course, other)
    r = await start(api, q, other)
    assert r.status_code == 201, r.text


async def test_check_no_module_holds_keeps_its_own_tier(db, api):
    # an unplaced lesson check never opens a paid quiz: no module holds it -> its own `access_tier` decides
    for tier, refused in (("paid", True), ("free", False)):
        ensure_platform_org(db.connection())
        db.commit()
        q = lesson_quiz(db, 2)
        q.course.organization_id = platform_org_id()
        q.assessment.access_tier = tier
        db.commit()
        mirror_from_assessment(db, q.assessment)
        db.commit()
        lb = await lobby(api, q)
        assert lb["locked"] is refused and lb["access_tier"] == tier, (tier, lb)
        r = await api.call(q.student, "POST", f"{q.base}/attempts", json={})
        if refused:
            assert r.status_code == 403 and code(r) == "access_required", r.text
        else:
            assert r.status_code in (200, 201), r.text
