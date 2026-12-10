"""Phase 6b S6a: `GET /me/home` (PHASE_6_DESIGN 8.4): shape, server limits (3/3/3/10), ordering, released-only
results, suspended organizations, pending invitations, isolation and a fixed statement count."""
import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import event

from app.core.route_inventory import ROUTE_POLICIES
from app.db import session as db_session
from app.lms.assignments.ids import assignment_id_for
from app.lms.core import clock
from app.lms.home.schemas import (
    COURSE_KEYS, HOME_KEYS, IN_PROGRESS_KEYS, NEXT_UP_KEYS, RESULT_KEYS, TODO_KEYS, TODO_MAX,
)
from app.lms.invitations.service import hash_token, new_token
from app.lms.organizations.defaults import ensure_platform_org
from app.lms.organizations.ids import platform_org_id
from app.lms.organizations.models import Invitation
from tests.lms.factories import enroll, make_attempt, make_course, make_user
from tests.lms.gradebook_support import grade_row, graded_assessment, no_scored_hooks  # noqa: F401
from tests.lms.org_support import make_org
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401

pytestmark = pytest.mark.usefixtures("no_scored_hooks")

FORBIDDEN = {"join_code", "email", "user_id", "raw_score", "raw_points", "effective_points", "points_possible",
             "correct", "answer_key", "key", "enrollment_id", "override_reason", "settings"}


def walk_keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from walk_keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk_keys(v)


def now():
    return clock.now()


def teacher(db, name="Teacher"):
    return make_user(db, teacher_status="approved", display_name=name)


def course(db, owner, title="Course", status="published", **kw):
    return make_course(db, owner, title={"en": title, "ru": title + " ru"}, status=status, **kw)


def assessment(db, c, owner, **kw):
    kw.setdefault("allowed_attempts", 1)
    return graded_assessment(db, c, owner, **kw)


async def home(api, user):
    r = await api.call(user, "GET", "/me/home")
    assert r.status_code == 200, r.text
    return r.json()


class Counter:
    def __init__(self):
        self.statements = []

    def __enter__(self):
        event.listen(db_session.engine, "before_cursor_execute", self._on)
        return self

    def __exit__(self, *a):
        event.remove(db_session.engine, "before_cursor_execute", self._on)

    def _on(self, conn, cursor, statement, params, context, executemany):
        if "rate_limit_buckets" in statement or statement.strip().upper().startswith(("PRAGMA", "SELECT 1")):
            return
        self.statements.append(statement)


# ------------------------------------------------------------------ policy, auth, shape

def test_route_policy_declared():
    assert ROUTE_POLICIES[("GET", "/api/v1/me/home")] == "authenticated"


async def test_needs_login(db, api):
    assert (await api.call(None, "GET", "/me/home")).status_code == 401


async def test_empty_home(db, api):
    body = await home(api, make_user(db))
    assert set(body) == HOME_KEYS
    assert body == {"in_progress": [], "next_up": [], "latest_results": [], "courses": [], "courses_total": 0,
                    "exams": [],  # exam space E4 (no flag since one course per exam slice 3)
                    "pending_invitations": 0, "modules_next": [], "announcements": [],  # + Phase 8a S3
                    "pending_applications": [],  # + Phase 9 S4
                    "todo": [],  # + UX rework
                    "teacher_application": None,  # + Accounts
                    "platform_courses": []}  # + Exam prep S2


async def test_full_shape_and_no_private_fields(db, api):
    t = teacher(db)
    s = make_user(db, display_name="Student")
    c = course(db, t)
    enr = enroll(db, c, s)
    a1, v1 = assessment(db, c, t, due_at=now() + timedelta(days=1))
    a2, v2 = assessment(db, c, t)
    a3, v3 = assessment(db, c, t, allowed_attempts=-1)
    make_attempt(db, a2, v2, s, enrollment=enr)
    grade_row(db, a3, v3, enr, s, 7)
    body = await home(api, s)
    assert set(body) == HOME_KEYS
    assert [set(x) for x in body["in_progress"]] == [IN_PROGRESS_KEYS]
    assert {frozenset(x) for x in body["next_up"]} == {NEXT_UP_KEYS}
    assert [set(x) for x in body["latest_results"]] == [RESULT_KEYS]
    assert [set(x) for x in body["courses"]] == [COURSE_KEYS]
    assert not (set(walk_keys(body)) & FORBIDDEN), set(walk_keys(body)) & FORBIDDEN
    assert body["in_progress"][0]["assessment_id"] == str(a2.id)
    assert body["in_progress"][0]["course_title"] == {"en": "Course", "ru": "Course ru"}  # localized dicts
    # a1 (due) first, then a3 (unlimited, one attempt used); a2 has an open attempt -> only under in_progress
    assert [x["assessment_id"] for x in body["next_up"]] == [str(a1.id), str(a3.id)]
    assert body["next_up"][0]["attempts_left"] == 1 and body["next_up"][1]["attempts_left"] is None
    res = body["latest_results"][0]
    assert res["assessment_id"] == str(a3.id) and Decimal(res["display_value"]) == Decimal("70.00")
    assert res["scheme_type"] == "percent" and res["is_personal_best"] is False
    crs = body["courses"][0]
    assert crs["id"] == str(c.id) and crs["owner_display_name"] == "Teacher" and crs["in_progress"] is True
    assert crs["is_platform_course"] is False and crs["next_due_at"] is not None
    assert body["courses_total"] == 1


# ------------------------------------------------------------------ limits and ordering

async def test_server_limits(db, api):
    t = teacher(db)
    s = make_user(db)
    courses = [course(db, t, title=f"C{i}") for i in range(12)]
    for c in courses:
        enroll(db, c, s)
    for i, c in enumerate(courses[:5]):
        a, v = assessment(db, c, t, allowed_attempts=3)
        make_attempt(db, a, v, s)
        a, v = assessment(db, c, t)
        grade_row(db, a, v, s_enr(db, c, s), s, 5)
        assessment(db, c, t)
    body = await home(api, s)
    assert len(body["in_progress"]) == 3 and len(body["next_up"]) == 3 and len(body["latest_results"]) == 3
    assert len(body["courses"]) == 10 and body["courses_total"] == 12
    # courses newest first
    assert [x["id"] for x in body["courses"]] == [str(c.id) for c in reversed(courses)][:10]


def s_enr(db, c, s):
    from sqlalchemy import select

    from app.lms.enrollments.models import Enrollment
    return db.execute(select(Enrollment).where(Enrollment.course_id == c.id, Enrollment.user_id == s.id)).scalar_one()


async def test_in_progress_newest_first_and_previews_hidden(db, api):
    t = teacher(db)
    s = make_user(db)
    c = course(db, t)
    enr = enroll(db, c, s)
    ids = []
    for i in range(4):
        a, v = assessment(db, c, t)
        ids.append(make_attempt(db, a, v, s, enrollment=enr, started_at=now() - timedelta(hours=10 - i)).id)
    a, v = assessment(db, c, t)
    make_attempt(db, a, v, s, enrollment=enr, is_preview=True, started_at=now())
    body = await home(api, s)
    assert [x["attempt_id"] for x in body["in_progress"]] == [str(i) for i in reversed(ids)][:3]


async def test_next_up_order_and_filters(db, api):
    t = teacher(db)
    s = make_user(db)
    c = course(db, t)
    enr = enroll(db, c, s)
    n = now()
    late, _ = assessment(db, c, t, due_at=n + timedelta(days=5))
    soon, _ = assessment(db, c, t, due_at=n + timedelta(days=1))
    nodue_until, _ = assessment(db, c, t, available_until=n + timedelta(days=2))
    nodue, _ = assessment(db, c, t)
    later, _ = assessment(db, c, t, available_from=n + timedelta(days=3), due_at=n + timedelta(days=9))
    # excluded: closed, exhausted, draft, deleted, concluded course
    assessment(db, c, t, available_until=n - timedelta(minutes=1))
    ex, exv = assessment(db, c, t, allowed_attempts=1)
    make_attempt(db, ex, exv, s, enrollment=enr, status="graded", submitted_at=n)
    from tests.lms.factories import make_assessment
    make_assessment(db, c, t)  # draft
    gone, _ = assessment(db, c, t)
    gone.deleted_at = n
    db.commit()
    concluded = course(db, t, status="concluded")
    enroll(db, concluded, s)
    assessment(db, concluded, t, due_at=n + timedelta(hours=1))

    body = await home(api, s)
    assert [x["assessment_id"] for x in body["next_up"]] == [str(soon.id), str(late.id), str(later.id)]
    # with the due ones done, undated ones follow: available_until first, then neither
    for a in (soon, late, later):
        a.deleted_at = n
    db.commit()
    body = await home(api, s)
    assert [x["assessment_id"] for x in body["next_up"]] == [str(nodue_until.id), str(nodue.id)]
    concluded_row = next(x for x in body["courses"] if x["id"] == str(concluded.id))
    assert concluded_row["next_due_at"] is None


async def test_voided_attempts_do_not_count(db, api):
    t = teacher(db)
    s = make_user(db)
    c = course(db, t)
    enr = enroll(db, c, s)
    a, v = assessment(db, c, t, allowed_attempts=2)
    make_attempt(db, a, v, s, enrollment=enr, status="void", submitted_at=now())
    make_attempt(db, a, v, s, enrollment=enr, status="graded", attempt_no=2, submitted_at=now())
    body = await home(api, s)
    assert body["next_up"][0]["attempts_left"] == 1


# ------------------------------------------------------------------ latest results

async def test_latest_results_released_and_visible_only(db, api):
    t = teacher(db)
    s = make_user(db)
    c = course(db, t)
    enr = enroll(db, c, s)
    n = now()
    shown = []
    for i in range(2):
        a, v = assessment(db, c, t)
        grade_row(db, a, v, enr, s, 5 + i, released_at=n - timedelta(hours=5 - i))
        shown.append(a)
    a, v = assessment(db, c, t)
    grade_row(db, a, v, enr, s, 9, released=False)  # manual release pending
    a, v = assessment(db, c, t, results_policy="never")
    grade_row(db, a, v, enr, s, 9)
    a, v = assessment(db, c, t, results_policy="after_close", available_until=n + timedelta(days=1))
    grade_row(db, a, v, enr, s, 9)  # window still open
    a, v = assessment(db, c, t)
    grade_row(db, a, v, enr, s, 9, state="pending_review")
    closed, cv = assessment(db, c, t, results_policy="after_close", available_until=n - timedelta(hours=1))
    grade_row(db, closed, cv, enr, s, 4, released_at=n - timedelta(hours=1))
    body = await home(api, s)
    assert [x["assessment_id"] for x in body["latest_results"]] == [str(closed.id), str(shown[1].id), str(shown[0].id)]
    # after_close with another student still in progress: hidden again (same rule as /grades/mine)
    other = make_user(db)
    make_attempt(db, closed, cv, other, enrollment=enroll(db, c, other))
    body = await home(api, s)
    assert [x["assessment_id"] for x in body["latest_results"]] == [str(shown[1].id), str(shown[0].id)]


async def test_personal_best(db, api):
    t = teacher(db)
    s = make_user(db)
    c = course(db, t)
    enr = enroll(db, c, s)
    n = now()

    def two(kept_raw, other_raw, i, kept_second=True):
        a, v = assessment(db, c, t, allowed_attempts=3)
        first, sub = grade_row(db, a, v, enr, s, other_raw if kept_second else kept_raw, attempt_no=1,
                               released_at=n - timedelta(minutes=i))
        second, _ = grade_row(db, a, v, enr, s, kept_raw if kept_second else other_raw, attempt_no=2, sub=sub)
        sub.kept_attempt_id = second.id if kept_second else first.id
        db.commit()
        return a

    best = two(8, 5, 1)
    tie = two(5, 5, 2)
    worse = two(3, 6, 3)  # policy "latest": kept is lower than another attempt
    single, sv = assessment(db, c, t)
    grade_row(db, single, sv, enr, s, 10, released_at=n - timedelta(minutes=4))
    body = await home(api, s)
    got = {x["assessment_id"]: x["is_personal_best"] for x in body["latest_results"]}
    assert got == {str(best.id): True, str(tie.id): False, str(worse.id): False}
    best.deleted_at = n
    db.commit()
    got = {x["assessment_id"]: x["is_personal_best"] for x in (await home(api, s))["latest_results"]}
    assert got == {str(tie.id): False, str(worse.id): False, str(single.id): False}


# ------------------------------------------------------------------ organizations, courses

async def test_suspended_org_lists_course_but_nothing_to_start(db, api):
    t = teacher(db)
    s = make_user(db)
    org = make_org(db, "Paused", status="suspended")
    c = course(db, t, organization_id=org.id)
    enr = enroll(db, c, s)
    a, v = assessment(db, c, t, due_at=now() + timedelta(days=1))
    done, dv = assessment(db, c, t)
    grade_row(db, done, dv, enr, s, 6)
    body = await home(api, s)
    assert body["next_up"] == []
    assert [x["id"] for x in body["courses"]] == [str(c.id)] and body["courses"][0]["next_due_at"] is None
    assert [x["assessment_id"] for x in body["latest_results"]] == [str(done.id)]  # results stay readable
    org.status = "active"
    db.commit()
    body = await home(api, s)
    assert [x["assessment_id"] for x in body["next_up"]] == [str(a.id)] and body["courses"][0]["next_due_at"]


async def test_platform_course_flag_and_owner_name(db, api):
    ensure_platform_org(db.connection())
    db.commit()
    t = teacher(db, name=None)
    s = make_user(db)
    plat = course(db, t, organization_id=platform_org_id())
    own = course(db, t)
    enroll(db, plat, s)
    enroll(db, own, s)
    rows = {x["id"]: x for x in (await home(api, s))["courses"]}
    assert rows[str(plat.id)]["is_platform_course"] is True and rows[str(own.id)]["is_platform_course"] is False
    assert rows[str(own.id)]["owner_display_name"] == "—"  # never the owner's email


async def test_only_active_student_enrollments(db, api):
    t = teacher(db)
    s = make_user(db, teacher_status="approved")
    mine = course(db, t, title="Mine")
    enroll(db, mine, s)
    teaching = course(db, s, title="Teaching")  # s owns it (teacher enrollment)
    assessment(db, teaching, s)
    removed = course(db, t, title="Removed")
    enroll(db, removed, s, state="removed")
    assessment(db, removed, t)
    draft = course(db, t, title="Draft", status="draft")
    enroll(db, draft, s)
    deleted = course(db, t, title="Deleted")
    enroll(db, deleted, s)
    deleted.deleted_at = now()
    db.commit()
    body = await home(api, s)
    assert [x["id"] for x in body["courses"]] == [str(mine.id)] and body["courses_total"] == 1
    assert body["next_up"] == []


# ------------------------------------------------------------------ invitations

def _invite(db, org, inviter, email, **kw):
    fields = dict(token_hash=hash_token(new_token()), email=email, organization_id=org.id, role="teacher",
                  language="en", invited_by_id=inviter.id, expires_at=now() + timedelta(days=14))
    fields.update(kw)
    inv = Invitation(**fields)
    db.add(inv)
    db.commit()
    return inv


async def test_pending_invitations_count(db, api):
    admin = make_user(db)
    s = make_user(db, email=f"Mixed.{uuid.uuid4().hex[:6]}@Test.example")
    org = make_org(db)
    org2 = make_org(db)
    email = s.email.lower()
    _invite(db, org, admin, email)
    _invite(db, org2, admin, email, role="org_admin")
    _invite(db, org, admin, email, revoked_at=now())
    _invite(db, org, admin, email, expires_at=now() - timedelta(minutes=1))
    _invite(db, org, admin, email, accepted_at=now(), accepted_user_id=s.id)
    _invite(db, org, admin, "someone.else@test.example")
    gone = make_org(db)
    _invite(db, gone, admin, email)
    gone.deleted_at = now()
    db.commit()
    assert (await home(api, s))["pending_invitations"] == 2


# ------------------------------------------------------------------ isolation

async def test_other_students_data_never_appears(db, api):
    t = teacher(db)
    s, other = make_user(db), make_user(db)
    c = course(db, t)
    enr = enroll(db, c, s)
    oenr = enroll(db, c, other)
    theirs = course(db, t, title="Theirs")
    tenr = enroll(db, theirs, other)
    a, v = assessment(db, c, t, allowed_attempts=2)
    make_attempt(db, a, v, other, enrollment=oenr)
    b, bv = assessment(db, c, t)
    grade_row(db, b, bv, oenr, other, 9)
    ta, tv = assessment(db, theirs, t)
    grade_row(db, ta, tv, tenr, other, 9)
    body = await home(api, s)
    assert body["in_progress"] == [] and body["latest_results"] == []
    assert [x["id"] for x in body["courses"]] == [str(c.id)] and body["courses"][0]["in_progress"] is False
    # the other student's attempts do not use up the caller's attempts
    assert {x["assessment_id"]: x["attempts_left"] for x in body["next_up"]} == {str(a.id): 2, str(b.id): 1}
    assert enr.id != oenr.id


# ------------------------------------------------------------------ Student UI U2 (STUDENT_UI_DESIGN §4.1)

async def test_student_layout_exam_prep_for_ort_general_for_teacher_course(db, api):
    ensure_platform_org(db.connection())
    db.commit()
    t = teacher(db)
    s = make_user(db)
    ort = course(db, t, organization_id=platform_org_id(), template_key="ort", template_version=1, template_locked=True)
    own = course(db, t)
    enroll(db, ort, s)
    enroll(db, own, s)
    rows = {x["id"]: x for x in (await home(api, s))["courses"]}
    assert rows[str(ort.id)]["student_layout"] == "exam_prep"
    assert rows[str(own.id)]["student_layout"] == "general"
    r = await api.call(s, "GET", "/me/home/courses")  # the "show all" list carries the same field
    assert r.status_code == 200, r.text
    assert {x["id"]: x["student_layout"] for x in r.json()["items"]} == {str(ort.id): "exam_prep", str(own.id): "general"}


async def test_exam_prep_course_carries_menu_features(db, api):
    """Student UI U9 (review item 5): the shell's menu reads `features` from the course list; STUDENT_IA_DESIGN 6.2.1:
    all six flags of `GET /courses/{id}`, for every course."""
    from tests.lms.modules_support import make_item, make_module

    ensure_platform_org(db.connection())
    db.commit()
    t = teacher(db)
    s = make_user(db)
    ort = course(db, t, organization_id=platform_org_id(), template_key="ort", template_version=1, template_locked=True)
    own = course(db, t)
    enroll(db, ort, s)
    enroll(db, own, s)
    make_module(db, own, t)  # a general course: a published module is its «Уроки»
    rows = {x["id"]: x for x in (await home(api, s))["courses"]}
    none = {"modules": False, "files": False, "announcements": False, "practice": False, "tests": False,
            "hand_ins": False, "lesson_quizzes": False}
    assert rows[str(ort.id)]["features"] == none
    assert rows[str(own.id)]["features"] == {**none, "modules": True}
    m = make_module(db, ort, t)
    make_item(db, m)  # F5a: a header is not a lesson
    assert {x["id"]: x["features"] for x in (await home(api, s))["courses"]}[str(ort.id)]["modules"] is False
    make_item(db, m, "https://example.com/lesson")
    make_module(db, ort, t, published=False)
    assessment(db, ort, t, is_practice=True)
    r = await api.call(s, "GET", "/me/home/courses")
    assert r.status_code == 200, r.text
    assert {x["id"]: x["features"] for x in r.json()["items"]}[str(ort.id)] == {**none, "modules": True,
                                                                                "practice": True}


# ------------------------------------------------------------------ statement budget

def _fill(db, n_courses, n_assessments):
    t = teacher(db)
    s = make_user(db)
    for i in range(n_courses):
        c = course(db, t, title=f"C{i}")
        enr = enroll(db, c, s)
        for j in range(n_assessments):
            a, v = assessment(db, c, t, allowed_attempts=3, due_at=now() + timedelta(days=j + 1))
            if j % 3 == 0:
                make_attempt(db, a, v, s, enrollment=enr)
            elif j % 3 == 1:
                grade_row(db, a, v, enr, s, j % 10, attempt_no=1)
            if j == 0:  # Phase 7a S4: overrides and accommodations are LEFT JOINs, never extra statements
                add_override(db, a, enr, due_at=now() + timedelta(hours=j + 2), extra_attempts=1)
        add_accommodation(db, c, enr, extra_attempts=1, extra_time_percent=25)
        hand_in_assignment(db, c, t, "text", due_at=now() + timedelta(days=2))
        manual_grade(db, hand_in_assignment(db, c, t, "file"), enr, s)
    return s


async def test_statement_count_is_fixed(db, api):
    small = _fill(db, 1, 3)
    big = _fill(db, 14, 6)
    counts = {}
    for name, user in (("small", small), ("big", big)):
        await home(api, user)
        with Counter() as c:
            body = await home(api, user)
        if name == "big":
            assert len(body["courses"]) == 10 and body["courses_total"] == 14
            assert len(body["in_progress"]) == 3 and len(body["next_up"]) == 3 and len(body["latest_results"]) == 3
        counts[name] = len(c.statements)
        # user, courses (+total, in_progress), next_due, in_progress, next_up, results, attempts, invitations;
        # Phase 8a S3: modules strip (+ its current items when any module is open), announcements;
        # UX rework: todo's in-progress attempts (its other rows are the next_up statement's);
        # one course card: module progress of the page's courses, one grouped statement;
        # Accounts: the caller's latest teacher request, one indexed statement;
        # Exam prep S2: the platform's open courses ("From the platform"), one statement
        # F7a: the course cards' cover, tests and lessons, one statement for the page
        # STUDENT_IA_DESIGN 6.2.2 (3a S1): the cards' last results, one windowed statement (next step and features
        # come from the statements above; the strip reads the cards' module scan)
        # Exam space E4: the flag's allow-list read (one primary-key read in `allowlist` mode, until the switch E5)
        assert counts[name] <= 18, "\n".join(st[:120] for st in c.statements)
    assert counts["small"] == counts["big"], counts


# ------------------------------------------------------------------ Phase 7a S4: assignments (PHASE_7A_DESIGN 3.9)

def hand_in_assignment(db, c, owner, kind="text", *, published=True, **kw):
    from sqlalchemy import func, select

    from app.lms.assignments.models import Assignment

    pos = (db.execute(select(func.max(Assignment.position)).where(Assignment.course_id == c.id)).scalar() or 0) + 1
    a = Assignment(course_id=c.id, kind=kind, title={"en": f"{kind} work"}, points_possible=Decimal("10"),
                   published=published, position=pos, created_by_id=owner.id, **kw)
    db.add(a)
    db.commit()
    return a


def hand_in(db, assignment, enr, user):
    from app.lms.assignments.models import AssignmentSubmission
    from app.lms.grading.models import Submission

    sub = Submission(course_id=assignment.course_id, assignment_id=assignment.id, assessment_id=None,
                     enrollment_id=enr.id, user_id=user.id, state="pending_review", kept_policy="latest",
                     computed_at=now())
    db.add(sub)
    db.flush()
    db.add(AssignmentSubmission(submission_id=sub.id, assignment_id=assignment.id, enrollment_id=enr.id,
                                user_id=user.id, attempt_no=1, kind="text", body_text="my essay",
                                submitted_at=now()))
    db.commit()
    return sub


def manual_grade(db, assignment, enr, user, *, released=True):
    from app.lms.grading.models import Submission
    from app.lms.grading.seeds import PERCENT_V1_ID

    sub = Submission(course_id=assignment.course_id, assignment_id=assignment.id, assessment_id=None,
                     enrollment_id=enr.id, user_id=user.id, state="graded", kept_policy="latest",
                     raw_points=Decimal("8"), points_possible=Decimal("10"), effective_points=Decimal("8"),
                     scheme_version_id=PERCENT_V1_ID, display_value=Decimal("80.00"), computed_at=now(),
                     released_at=now() if released else None)
    db.add(sub)
    db.commit()
    return sub


def add_accommodation(db, c, enr, **kw):
    from app.lms.accommodations.models import EnrollmentAccommodation

    db.add(EnrollmentAccommodation(enrollment_id=enr.id, course_id=c.id, **kw))
    db.commit()


def add_override(db, a, enr, **kw):
    from app.lms.assignments.models import AssignmentOverride

    db.add(AssignmentOverride(assignment_id=assignment_id_for(a.id), enrollment_id=enr.id, course_id=a.course_id,
                              **kw))
    db.commit()


async def test_next_up_lists_hand_in_assignments_until_handed_in(db, api):
    t = teacher(db)
    s = make_user(db)
    c = course(db, t)
    enr = enroll(db, c, s)
    n = now()
    quiz, _ = assessment(db, c, t, due_at=n + timedelta(days=3))
    text = hand_in_assignment(db, c, t, "text", due_at=n + timedelta(days=1))
    file = hand_in_assignment(db, c, t, "file", due_at=n + timedelta(days=2))
    hand_in_assignment(db, c, t, "none", due_at=n + timedelta(hours=1))  # never listed
    hand_in_assignment(db, c, t, "text", published=False, due_at=n + timedelta(hours=1))
    hand_in_assignment(db, c, t, "text", available_until=n - timedelta(minutes=1))  # closed
    gone = hand_in_assignment(db, c, t, "file", due_at=n + timedelta(hours=1))
    gone.deleted_at = n
    db.commit()
    body = await home(api, s)
    rows = body["next_up"]
    assert {frozenset(x) for x in rows} == {NEXT_UP_KEYS}
    assert [x["assignment_id"] for x in rows] == [str(text.id), str(file.id), str(assignment_id_for(quiz.id))]
    assert [x["kind"] for x in rows] == ["text", "file", "quiz"]
    assert rows[0]["assessment_id"] is None and rows[0]["attempts_left"] is None
    assert rows[2]["assessment_id"] == str(quiz.id) and rows[2]["attempts_left"] == 1
    assert body["courses"][0]["next_due_at"][:16] == (n + timedelta(days=1)).isoformat()[:16]
    hand_in(db, text, enr, s)
    rows = (await home(api, s))["next_up"]
    assert [x["kind"] for x in rows] == ["file", "quiz"]


async def test_next_up_uses_own_effective_dates_and_attempts(db, api):
    t = teacher(db)
    s, other = make_user(db), make_user(db)
    c = course(db, t)
    enr = enroll(db, c, s)
    enroll(db, c, other)
    n = now()
    first, _ = assessment(db, c, t, due_at=n + timedelta(days=1))
    second, _ = assessment(db, c, t, due_at=n + timedelta(days=2))
    closed, _ = assessment(db, c, t, available_until=n - timedelta(hours=1))
    used, uv = assessment(db, c, t, allowed_attempts=1, due_at=n + timedelta(days=4))
    make_attempt(db, used, uv, s, enrollment=enr, status="graded", submitted_at=n)
    add_override(db, second, enr, due_at=n + timedelta(hours=1))           # moves ahead for this student only
    add_override(db, closed, enr, available_until=n + timedelta(days=3))   # reopened for this student only
    add_accommodation(db, c, enr, extra_attempts=1)                         # one more attempt everywhere
    mine = (await home(api, s))["next_up"]
    assert [x["assessment_id"] for x in mine] == [str(second.id), str(first.id), str(used.id)]
    assert mine[0]["due_at"][:16] == (n + timedelta(hours=1)).isoformat()[:16]
    assert mine[0]["attempts_left"] == 2 and mine[2]["attempts_left"] == 1
    theirs = (await home(api, other))["next_up"]
    assert [x["assessment_id"] for x in theirs] == [str(first.id), str(second.id), str(used.id)]
    assert theirs[1]["due_at"][:16] == (n + timedelta(days=2)).isoformat()[:16]
    for a in (first, second, used):
        a.deleted_at = n
    db.commit()
    mine = (await home(api, s))["next_up"]
    assert [x["assessment_id"] for x in mine] == [str(closed.id)]
    assert mine[0]["available_until"][:16] == (n + timedelta(days=3)).isoformat()[:16]
    assert (await home(api, other))["next_up"] == []


async def test_latest_results_include_released_manual_grades(db, api):
    t = teacher(db)
    s = make_user(db)
    c = course(db, t)
    enr = enroll(db, c, s)
    q, qv = assessment(db, c, t)
    grade_row(db, q, qv, enr, s, 7)
    essay = hand_in_assignment(db, c, t, "text")
    manual_grade(db, essay, enr, s)
    hidden = hand_in_assignment(db, c, t, "file")
    manual_grade(db, hidden, enr, s, released=False)
    unpublished = hand_in_assignment(db, c, t, "none", published=False)
    manual_grade(db, unpublished, enr, s)
    body = await home(api, s)
    res = body["latest_results"]
    assert [set(x) for x in res] == [RESULT_KEYS, RESULT_KEYS]
    by_kind = {x["kind"]: x for x in res}
    assert set(by_kind) == {"quiz", "text"}
    assert by_kind["text"]["assignment_id"] == str(essay.id) and by_kind["text"]["assessment_id"] is None
    assert Decimal(by_kind["text"]["display_value"]) == Decimal("80.00") and by_kind["text"]["title"]["en"]
    assert by_kind["quiz"]["assignment_id"] == str(assignment_id_for(q.id))
    assert by_kind["quiz"]["assessment_id"] == str(q.id)
    assert not (set(walk_keys(body)) & FORBIDDEN)


# ------------------------------------------------------------------ Phase 8a S3: modules strip (PHASE_8A_DESIGN 6.7)

async def test_modules_next_reads_caches_only(db, api):
    from app.lms.core.models import utcnow
    from app.lms.home.schemas import MODULES_NEXT_KEYS
    from app.lms.modules.models import ItemRequirementStatus, ModuleProgress
    from tests.lms.modules_support import (
        make_course_file, make_item, make_module, make_page, record_fact, structure_world,
    )

    w = structure_world(db)
    now = utcnow()

    def progress(m, state):
        db.add(ModuleProgress(enrollment_id=w.enr.id, module_id=m.id, state=state, evaluated_rules_version=1,
                              evaluated_at=now))
        db.commit()

    done = make_module(db, w.course, w.O)
    open_ = make_module(db, w.course, w.O, title={"en": "Week 2"})
    page = make_page(db, w.course, w.O, title="Read me")
    hidden = make_page(db, w.course, w.O, published=False)
    d_item = make_item(db, done, page, requirement=("view",))
    make_item(db, open_)  # header: never "next"
    make_item(db, open_, hidden, requirement=("view",))  # target unpublished: invisible
    met = make_item(db, open_, page, requirement=("view",))
    nxt = make_item(db, open_, make_course_file(db, w.course, w.O, title="Notes.pdf"), requirement=("view",))
    lesson = make_item(db, open_, page)  # no requirement: next once unviewed (F5a)
    # nothing stored yet: nothing to show (the strip never evaluates)
    assert (await home(api, w.S))["modules_next"] == []
    progress(done, "completed")
    progress(open_, "started")
    db.add(ItemRequirementStatus(enrollment_id=w.enr.id, item_id=met.id, met=True, met_at=now))
    db.commit()
    # F5a: a completed module counts too; its unmet item would be next
    rows = (await home(api, w.S))["modules_next"]
    assert [r["item_id"] for r in rows] == [str(d_item.id)]
    db.add(ItemRequirementStatus(enrollment_id=w.enr.id, item_id=d_item.id, met=True, met_at=now))
    db.commit()
    rows = (await home(api, w.S))["modules_next"]
    assert len(rows) == 1 and set(rows[0]) == MODULES_NEXT_KEYS
    r = rows[0]
    assert (r["module_id"], r["item_id"], r["kind"], r["state"]) == (str(open_.id), str(nxt.id), "file", "started")
    assert r["title"] == {"en": "Notes.pdf"} and r["module_title"] == {"en": "Week 2"}
    assert r["course_title"] == w.course.title and r["link"]["file_id"] == str(nxt.file_id)
    # F5a: then the lesson without a requirement until it is viewed
    db.add(ItemRequirementStatus(enrollment_id=w.enr.id, item_id=nxt.id, met=True, met_at=now))
    db.commit()
    assert [r["item_id"] for r in (await home(api, w.S))["modules_next"]] == [str(lesson.id)]
    record_fact(db, w.enr, lesson)
    assert (await home(api, w.S))["modules_next"] == []
    # G12: a video url lesson is flagged, a plain link is not
    for url, flag in (("https://www.youtube.com/watch?v=dQw4w9WgXcQ", True), ("https://example.com/x", False)):
        u = make_item(db, open_, url)
        rows = (await home(api, w.S))["modules_next"]
        assert [(r["item_id"], r["is_video"]) for r in rows] == [(str(u.id), flag)]
        db.delete(u)
        db.commit()
    db.query(ItemRequirementStatus).filter(ItemRequirementStatus.item_id == nxt.id).delete()
    db.commit()
    # the other student's caches are not mine; staff get nothing
    assert (await home(api, w.S2))["modules_next"] == []
    assert (await home(api, w.O))["modules_next"] == []
    # an unpublished module disappears
    open_.published = False
    db.commit()
    assert (await home(api, w.S))["modules_next"] == []


async def test_modules_next_first_not_done_item_per_module(db, api):
    """F5a review: one row per module leaves the database (row_number); the pick is still the first not-done item of
    the first open module that has one, however many done items come before it."""
    from app.lms.core.models import utcnow
    from app.lms.modules.models import ModuleProgress
    from tests.lms.modules_support import make_item, make_module, make_page, record_fact, structure_world

    w = structure_world(db)
    now = utcnow()
    done_mod = make_module(db, w.course, w.O, title={"en": "All seen"})
    busy = make_module(db, w.course, w.O, title={"en": "Busy"})
    page = make_page(db, w.course, w.O, title="P")
    for m in (done_mod, busy):
        db.add(ModuleProgress(enrollment_id=w.enr.id, module_id=m.id, state="completed", evaluated_rules_version=1,
                              evaluated_at=now))
    db.commit()
    record_fact(db, w.enr, make_item(db, done_mod, page))
    seen = [make_item(db, busy, page) for _ in range(25)]
    for it in seen:
        record_fact(db, w.enr, it)
    target = make_item(db, busy, "https://example.com/next")
    make_item(db, busy, "https://example.com/after")
    rows = (await home(api, w.S))["modules_next"]
    assert [(r["module_id"], r["item_id"]) for r in rows] == [(str(busy.id), str(target.id))]
    record_fact(db, w.enr, target)
    rows = (await home(api, w.S))["modules_next"]
    assert [r["item_id"] for r in rows] != [str(target.id)] and len(rows) == 1


# ------------------------------------------------------------------ todo (UX_REWORK_DESIGN C)

async def test_todo_order_overdue_and_links(db, api):
    t = teacher(db)
    s = make_user(db)
    c = course(db, t)
    enr = enroll(db, c, s)
    n = now()
    no_date = hand_in_assignment(db, c, t, "text")
    later, _ = assessment(db, c, t, due_at=n + timedelta(days=3))
    running, running_v = assessment(db, c, t, due_at=n + timedelta(days=9))
    soon = hand_in_assignment(db, c, t, "file", due_at=n + timedelta(days=1))
    late = hand_in_assignment(db, c, t, "text", due_at=n - timedelta(days=1))
    attempt = make_attempt(db, running, running_v, s, enrollment=enr)
    body = await home(api, s)
    rows = body["todo"]
    assert {frozenset(x) for x in rows} == {TODO_KEYS}
    assert not (set(walk_keys(rows)) & FORBIDDEN), set(walk_keys(rows)) & FORBIDDEN
    # in progress first (even with the latest date), then soonest due (overdue on top), no date last
    assert [x["assignment_id"] for x in rows] == [str(assignment_id_for(running.id)), str(late.id), str(soon.id),
                                                  str(assignment_id_for(later.id)), str(no_date.id)]
    assert rows[0]["attempt_id"] == str(attempt.id) and rows[0]["assessment_id"] == str(running.id)
    assert rows[0]["kind"] == "quiz" and rows[0]["overdue"] is False
    assert all(x["attempt_id"] is None for x in rows[1:])
    assert [x["overdue"] for x in rows] == [False, True, False, False, False]
    assert rows[3]["assessment_id"] == str(later.id) and rows[1]["assessment_id"] is None
    assert rows[1]["course_id"] == str(c.id) and rows[1]["course_title"] == {"en": "Course", "ru": "Course ru"}
    assert rows[4]["due_at"] is None and rows[4]["available_until"] is None


async def test_todo_excludes_what_cannot_be_done(db, api):
    t = teacher(db)
    s = make_user(db)
    c = course(db, t)
    enr = enroll(db, c, s)
    n = now()
    keep = hand_in_assignment(db, c, t, "text", due_at=n + timedelta(days=1))
    hand_in_assignment(db, c, t, "text", published=False)  # unpublished
    hand_in_assignment(db, c, t, "none")  # nothing to hand in
    hand_in_assignment(db, c, t, "text", available_until=n - timedelta(minutes=1))  # closed
    gone = hand_in_assignment(db, c, t, "file")
    gone.deleted_at = n
    done = hand_in_assignment(db, c, t, "file")
    hand_in(db, done, enr, s)
    draft, _ = assessment(db, c, t)
    draft.status = "draft"  # unpublished quiz
    db.commit()
    used, used_v = assessment(db, c, t)  # its only attempt is used
    grade_row(db, used, used_v, enr, s, 7)
    # a draft course and another student's course never appear
    hidden = course(db, t, title="Hidden", status="draft")
    enroll(db, hidden, s)
    hand_in_assignment(db, hidden, t, "text")
    hand_in_assignment(db, course(db, t, title="Other"), t, "text")
    assert [x["assignment_id"] for x in (await home(api, s))["todo"]] == [str(keep.id)]


async def test_todo_uses_own_effective_dates(db, api):
    t = teacher(db)
    s, other = make_user(db), make_user(db)
    c = course(db, t)
    enr, other_enr = enroll(db, c, s), enroll(db, c, other)
    n = now()
    a, _ = assessment(db, c, t, due_at=n - timedelta(days=1))
    b, bv = assessment(db, c, t, due_at=n + timedelta(days=5))
    add_override(db, a, enr, due_at=n + timedelta(days=2))  # extended: no longer overdue
    add_override(db, b, enr, due_at=n + timedelta(days=4))
    add_override(db, b, other_enr, due_at=n + timedelta(days=6))
    make_attempt(db, b, bv, s, enrollment=enr)
    rows = (await home(api, s))["todo"]
    assert [x["assessment_id"] for x in rows] == [str(b.id), str(a.id)]
    assert rows[0]["due_at"][:16] == (n + timedelta(days=4)).isoformat()[:16]  # the running attempt's own date
    assert rows[1]["due_at"][:16] == (n + timedelta(days=2)).isoformat()[:16] and rows[1]["overdue"] is False
    rows = (await home(api, other))["todo"]
    assert [x["assessment_id"] for x in rows] == [str(a.id), str(b.id)] and rows[0]["overdue"] is True


async def test_todo_is_limited_in_progress_kept_and_next_up_is_its_head(db, api):
    t = teacher(db)
    s = make_user(db)
    c = course(db, t)
    enr = enroll(db, c, s)
    n = now()
    a, v = assessment(db, c, t)
    make_attempt(db, a, v, s, enrollment=enr)
    for i in range(TODO_MAX + 2):
        hand_in_assignment(db, c, t, "text", due_at=n + timedelta(days=i + 1))
    body = await home(api, s)
    rows = body["todo"]
    assert len(rows) == TODO_MAX
    assert rows[0]["attempt_id"] is not None
    assert all(x["attempt_id"] is None for x in rows[1:])
    assert [x["assignment_id"] for x in body["next_up"]] == [x["assignment_id"] for x in rows[1:4]]


# ------------------------------------------------------------------ step 3a S1 (STUDENT_IA_DESIGN 6.2.2): hub cards

def _card(body, c):
    return {x["id"]: x for x in body["courses"]}[str(c.id)]


def _open_module(db, enr, m, state="unlocked"):
    from app.lms.core.models import utcnow
    from app.lms.modules.models import ModuleProgress

    db.add(ModuleProgress(enrollment_id=enr.id, module_id=m.id, state=state, evaluated_rules_version=1,
                          evaluated_at=utcnow()))
    db.commit()


async def test_card_next_step_order(db, api):
    """Open attempt, else the course's `modules_next` row, else its first startable assignment, else the course."""
    from app.lms.home.schemas import NEXT_STEP_KEYS
    from tests.lms.modules_support import make_item, make_module, structure_world

    w = structure_world(db)

    async def step():
        body = await home(api, w.S)
        page = (await api.call(w.S, "GET", "/me/home/courses")).json()["items"]
        assert {x["id"]: x["next_step"] for x in page}[w.cid] == _card(body, w.course)["next_step"]
        return _card(body, w.course)["next_step"]

    first = await step()
    assert set(first) == NEXT_STEP_KEYS and first["kind"] == "open" and first["title"] is None
    a, _ = assessment(db, w.course, w.O, title={"en": "Mock 1"})
    s = await step()
    assert (s["kind"], s["assignment_id"], s["assessment_id"], s["assignment_kind"], s["title"]) == (
        "start", str(assignment_id_for(a.id)), str(a.id), "quiz", {"en": "Mock 1"})
    m = make_module(db, w.course, w.O)
    lesson = make_item(db, m, "https://example.com/lesson")
    assert (await step())["kind"] == "start"  # no stored module state yet: the strip never evaluates
    _open_module(db, w.enr, m)
    s = await step()
    assert (s["kind"], s["module_id"], s["item_id"], s["item_kind"]) == ("continue_lesson", str(m.id), str(lesson.id),
                                                                         "url")
    assert s["link"]["url"] == "https://example.com/lesson" and s["attempt_id"] is None
    p, pv = assessment(db, w.course, w.O, is_practice=True)
    make_attempt(db, p, pv, w.S, enrollment=w.enr, is_practice=True)  # practice is never resumed from the card
    assert (await step())["kind"] == "continue_lesson"
    b, bv = assessment(db, w.course, w.O, title={"en": "Mock 2"})
    att = make_attempt(db, b, bv, w.S, enrollment=w.enr)
    s = await step()
    assert (s["kind"], s["attempt_id"], s["assessment_id"], s["title"]) == (
        "resume_test", str(att.id), str(b.id), {"en": "Mock 2"})
    # the other student of the course sees their own step
    assert _card(await home(api, w.S2), w.course)["next_step"]["kind"] == "start"


async def test_card_last_result_is_the_newest_released_one_per_course(db, api):
    from app.lms.home.schemas import LAST_RESULT_KEYS

    t = teacher(db)
    s = make_user(db)
    c = course(db, t, title="Main")
    enr = enroll(db, c, s)
    other = course(db, t, title="Other")
    other_enr = enroll(db, other, s)
    assert _card(await home(api, s), c)["last_result"] is None
    a1, v1 = assessment(db, c, t)
    grade_row(db, a1, v1, enr, s, 4)
    a2, v2 = assessment(db, c, t)
    grade_row(db, a2, v2, enr, s, 7)
    a3, v3 = assessment(db, c, t)
    grade_row(db, a3, v3, enr, s, 9, released=False)  # not released: not shown
    b, bv = assessment(db, other, t)
    grade_row(db, b, bv, other_enr, s, 2)
    body = await home(api, s)
    last = _card(body, c)["last_result"]
    assert set(last) == LAST_RESULT_KEYS
    same = next(r for r in body["latest_results"] if r["assessment_id"] == str(a2.id))
    assert (Decimal(last["value"]), last["max_value"], last["label"], last["scheme_type"], last["at"]) == (
        Decimal(same["display_value"]), same["max_value"], same["label"], same["scheme_type"], same["released_at"])
    assert Decimal(last["value"]) == Decimal("70.00")
    assert Decimal(_card(body, other)["last_result"]["value"]) == Decimal("20.00")
    assert not (set(walk_keys(body)) & FORBIDDEN)
    # a manual grade released later is the newest result
    essay = hand_in_assignment(db, c, t, "text")
    manual_grade(db, essay, enr, s)
    assert _card(await home(api, s), c)["last_result"]["at"] > last["at"]


async def test_card_exam_fields(db, api):
    from datetime import date

    from app.lms.exam_prep.layout import apply_exam_date

    ensure_platform_org(db.connection())
    db.commit()
    t = teacher(db)
    s = make_user(db)
    ort = course(db, t, organization_id=platform_org_id(), template_key="ort", template_version=1,
                 template_locked=True, exam_family="ort")
    apply_exam_date(ort, date(2027, 5, 20))
    math = course(db, t, organization_id=platform_org_id(), exam_family="ort", subject="math")
    own = course(db, t)
    db.commit()
    for c in (ort, math, own):
        enroll(db, c, s)
    body = await home(api, s)
    got = {k: (_card(body, c)["exam_family"], _card(body, c)["subject"], _card(body, c)["exam_date"])
           for k, c in (("ort", ort), ("math", math), ("own", own))}
    assert got == {"ort": ("ort", None, "2027-05-20"), "math": ("ort", "math", None), "own": (None, None, None)}
    page = (await api.call(s, "GET", "/me/home/courses")).json()["items"]
    assert [x for x in page if x["id"] == str(ort.id)][0]["exam_date"] == "2027-05-20"


def _fill_cards(db, n_courses):
    """Every course with an open module and a lesson, a running attempt and a released grade."""
    from tests.lms.modules_support import make_item, make_module, structure_world

    w = structure_world(db)
    for i in range(n_courses):
        c = w.course if i == 0 else course(db, w.O, title=f"C{i}")
        enr = w.enr if i == 0 else enroll(db, c, w.S)
        m = make_module(db, c, w.O)
        make_item(db, m, f"https://example.com/{i}")
        _open_module(db, enr, m, "started")
        a, v = assessment(db, c, w.O)
        grade_row(db, a, v, enr, w.S, 5)
        b, bv = assessment(db, c, w.O)
        make_attempt(db, b, bv, w.S, enrollment=enr)
    return w.S


async def test_card_additions_cost_no_statement_per_course(db, api):
    """Next step, last result and features are read for the whole page at once: the same count for 1 and 8 courses,
    on `/me/home` and `/me/home/courses`."""
    small = _fill_cards(db, 1)
    big = _fill_cards(db, 8)
    counts = {}
    for name, user in (("small", small), ("big", big)):
        for path in ("/me/home", "/me/home/courses"):
            await api.call(user, "GET", path)
            with Counter() as c:
                r = await api.call(user, "GET", path)
            assert r.status_code == 200, r.text
            counts[(name, path)] = len(c.statements)
        body = await home(api, user)
        assert all(x["next_step"]["kind"] == "resume_test" and x["last_result"] for x in body["courses"])
    # /me/home: the 17 of `test_statement_count_is_fixed` + the open modules' items; the page: user, rows, next due and
    # first assignment, progress, card extras, module scan + items, last results; E4: + the flag's allow-list read
    assert counts[("small", "/me/home")] == counts[("big", "/me/home")] <= 19, counts
    assert counts[("small", "/me/home/courses")] == counts[("big", "/me/home/courses")] <= 9, counts
