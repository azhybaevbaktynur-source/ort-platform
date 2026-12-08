"""CP-1 (docs/designs/content-protection.md): practice check and start limits (H1, M2), the content read limit (M2),
the accounts-per-mailbox cap (H2), shared-bank content readers (M4), unplaced content of platform courses (M5), the video
URL lifetime (M3). The locked exam-space step (M1) is in test_exam_space / test_exam_hub, the default no-store (L5)
and the day's register rule in test_security_11, the social sign-up alias in test_oauth_google."""
import importlib.util
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.lms.core.errors import Conflict
from app.lms.organizations.defaults import ensure_platform_org
from app.lms.organizations.ids import platform_org_id
from app.models.user import User, canonical_email
from tests.auth_helpers import capture_email_codes, signup_fields
from tests.lms.assessment_support import bank_of
from tests.lms.content_support import world as content_world
from tests.lms.factories import enroll, make_course, make_question, make_user
from tests.lms.modules_support import make_course_file, make_item, make_module, make_page
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401
from tests.lms.test_practice import check, mk_set, right, save, start
from tests.lms.test_shared_banks_s2 import world as banks_world


def code(res) -> str:
    return (res.json().get("error") or {}).get("code")


def retry_after(res) -> int:
    return res.json()["error"]["details"]["retry_after_seconds"]


# ------------------------------------------------------------------ H2: canonical e-mail

@pytest.mark.parametrize("raw,canon", [
    ("John.Doe@Gmail.com", "johndoe@gmail.com"),
    ("j.o.h.n.doe+ort@googlemail.com", "johndoe@gmail.com"),
    (" jdoe+a+b@School.KG ", "jdoe@school.kg"),
    ("first.last@mail.ru", "first.last@mail.ru"),  # dots matter outside Gmail
    ("+tag@example.com", "+tag@example.com"),  # nothing left before the tag: unchanged
    ("no-at-sign", "no-at-sign"),
])
def test_canonical_email(raw, canon):
    assert canonical_email(raw) == canon


def test_migration_backfill_uses_the_same_rule():
    path = Path(__file__).resolve().parents[2] / "alembic" / "versions" / "0044_email_canonical.py"
    spec = importlib.util.spec_from_file_location("m0044", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for raw in ("John.Doe@Gmail.com", "j.o.h.n+x@googlemail.com", "a+b@x.kg", "+t@x.kg", "x", None, "A.B@MAIL.RU"):
        assert mod._canonical(raw) == canonical_email(raw), raw


def test_every_email_write_keeps_the_canonical_in_step(db):
    u = make_user(db, email=f"Ann.Lee+{uuid.uuid4().hex[:6]}@gmail.com")
    assert u.email_canonical == "annlee@gmail.com" and u.email.startswith("Ann.Lee+")  # the original is stored
    u.email = "ann@school.kg"
    db.commit()
    db.expire_all()
    assert db.get(User, u.id).email_canonical == "ann@school.kg"


async def _register(api, email):
    return await api.call(None, "POST", "/auth/register", json={
        "email": email, "password": "secretPass123", "displayName": "T", "lang": "ru", **signup_fields()},
        ip=f"198.51.100.{uuid.uuid4().int % 250}")


async def test_registration_mailbox_cap_and_exact_duplicate(db, api):
    """CP-1 (H2): a mailbox holds up to MAX_ACCOUNTS_PER_MAILBOX (3) live verified accounts: the 2nd and 3rd alias
    register, the 4th is refused with `email_mailbox_limit`; the exact same address keeps «email taken»."""
    assert type(settings).model_fields["MAX_ACCOUNTS_PER_MAILBOX"].default == 3
    tag = uuid.uuid4().hex[:10]
    make_user(db, email=f"x.{tag}@gmail.com")
    res = await _register(api, f"x.{tag}@gmail.com")  # exact duplicate
    assert res.status_code == 400 and "уже существует" in res.json()["detail"], res.text
    with capture_email_codes() as codes:
        for alias in (f"x{tag}@gmail.com", f"X.{tag}+teacher@googlemail.com"):  # 2nd and 3rd
            assert (await _register(api, alias)).status_code == 200
            ok = await api.call(None, "POST", "/auth/verify-email",
                                json={"email": alias, "password": "secretPass123", "code": codes[alias.lower()]})
            assert ok.status_code == 200, ok.text
        res = await _register(api, f"x.{tag}+4@gmail.com")  # 4th
    assert res.status_code == 400 and res.json()["detail"]["code"] == "email_mailbox_limit", res.text
    assert db.execute(select(User.id).where(User.email == f"x.{tag}+4@gmail.com")).first() is None
    # unverified pending registrations do not fill it
    with capture_email_codes():
        assert (await _register(api, f"y{tag}@gmail.com")).status_code == 200
        assert (await _register(api, f"y.{tag}@gmail.com")).status_code == 200
        assert (await _register(api, f"y.{tag}+a@gmail.com")).status_code == 200
        assert (await _register(api, f"y.{tag}+b@gmail.com")).status_code == 200


async def test_verification_refuses_an_alias_once_the_mailbox_is_full(db, api, monkeypatch):
    monkeypatch.setattr(settings, "MAX_ACCOUNTS_PER_MAILBOX", 1)
    tag = uuid.uuid4().hex[:10]
    first, second = f"z{tag}@gmail.com", f"z.{tag}@gmail.com"
    with capture_email_codes() as codes:
        assert (await _register(api, first)).status_code == 200
        assert (await _register(api, second)).status_code == 200
    ok = await api.call(None, "POST", "/auth/verify-email",
                        json={"email": first, "password": "secretPass123", "code": codes[first]})
    assert ok.status_code == 200, ok.text
    res = await api.call(None, "POST", "/auth/verify-email",
                         json={"email": second, "password": "secretPass123", "code": codes[second]})
    assert res.status_code == 400 and res.json()["detail"]["code"] == "email_mailbox_limit", res.text
    db.expire_all()
    assert db.execute(select(User.email_verified).where(User.email == second)).scalar_one() is False


def test_email_change_mailbox_cap_and_exact_duplicate(db):
    from app.lms.email_change import service as ec

    tag = uuid.uuid4().hex[:10]
    make_user(db, email=f"p.{tag}@gmail.com")
    me = make_user(db, email=f"me{tag}@school.kg")
    with pytest.raises(Conflict) as e:
        ec._check_free(db, me, f"p.{tag}@gmail.com")
    assert e.value.code == "email_taken"
    ec._check_free(db, me, f"p{tag}+x@gmail.com")  # 2nd account of that mailbox: fine
    make_user(db, email=f"p{tag}@gmail.com")
    make_user(db, email=f"p{tag}+t@gmail.com")
    with pytest.raises(Conflict) as e:
        ec._check_free(db, me, f"p{tag}+x@gmail.com")  # it would be the 4th
    assert e.value.code == "email_mailbox_limit"
    ec._check_free(db, me, f"me{tag}+new@school.kg")  # an alias of the caller's own mailbox is fine


# ------------------------------------------------------------------ H1 / M2: practice checks and starts

async def _practice(db, api, n=4):
    w = content_world(db)
    bank, _ = bank_of(db, w.course, w.O, n)
    return w, bank


async def test_practice_checks_are_limited_per_minute_and_per_day(db, api, monkeypatch):
    w, bank = await _practice(db, api)
    pset = await mk_set(api, w, bank, 4)
    state = await start(api, w.S, w, pset)
    for pos, item in enumerate(state["items"], start=1):
        await save(api, w.S, state["id"], pos, right(db, item))
    monkeypatch.setattr(settings, "PRACTICE_CHECK_RATE_PER_MIN", 2)
    assert (await check(api, w.S, state["id"], 1)).status_code == 200
    assert (await check(api, w.S, state["id"], 2)).status_code == 200
    res = await check(api, w.S, state["id"], 3)
    assert res.status_code == 429 and code(res) == "rate_limited" and 1 <= retry_after(res) <= 60
    # the day's cap counts the same checks (2 so far; the refusal above stopped at the minute rule)
    monkeypatch.setattr(settings, "PRACTICE_CHECK_RATE_PER_MIN", 1000)
    monkeypatch.setattr(settings, "PRACTICE_CHECK_RATE_PER_DAY", 3)
    assert (await check(api, w.S, state["id"], 3)).status_code == 200
    res = await check(api, w.S, state["id"], 4)
    assert res.status_code == 429 and 0 < retry_after(res) <= 86400  # until the day boundary
    # per user: another student is not affected
    other = make_user(db)
    enroll(db, w.course, other)
    s2 = await start(api, other, w, pset)
    await save(api, other, s2["id"], 1, right(db, s2["items"][0]))
    assert (await check(api, other, s2["id"], 1)).status_code == 200


def test_cp1_limit_values():
    fields = type(settings).model_fields
    assert fields["PRACTICE_CHECK_RATE_PER_MIN"].default == 30
    assert fields["PRACTICE_CHECK_RATE_PER_DAY"].default == 600
    assert fields["ATTEMPT_START_RATE_PER_DAY"].default == 150
    assert fields["CONTENT_READ_RATE_PER_MIN"].default == 300
    assert fields["LMS_VIDEO_URL_TTL_S"].default == 300  # M3


async def test_daily_start_cap_across_assessments_students_only(db, api, monkeypatch):
    w, bank = await _practice(db, api)
    sets = [await mk_set(api, w, bank, 2) for _ in range(3)]
    monkeypatch.setattr(settings, "ATTEMPT_START_RATE_PER_DAY", 2)
    await start(api, w.S, w, sets[0])
    await start(api, w.S, w, sets[1])
    await start(api, w.S, w, sets[1])  # a resume is free
    res = await api.call(w.S, "POST", f"/courses/{w.cid}/assessments/{sets[2]['id']}/attempts", json={})
    # the day window ends at the next day boundary: anything from seconds (late in the day) up to a day
    assert res.status_code == 429 and code(res) == "rate_limited" and 0 < retry_after(res) <= 86400
    # staff previews are the author's own content: not counted against the day
    for s in sets:
        res = await api.call(w.O, "POST", f"/courses/{w.cid}/assessments/{s['id']}/attempts", json={})
        assert res.status_code in (200, 201), res.text


# ------------------------------------------------------------------ M2: content reads

async def test_content_reads_share_one_light_limit(db, api, monkeypatch):
    w = content_world(db)
    page = make_page(db, w.course, w.O)
    make_item(db, make_module(db, w.course, w.O), page)
    monkeypatch.setattr(settings, "CONTENT_READ_RATE_PER_MIN", 3)
    assert (await api.call(w.S, "GET", f"/courses/{w.cid}/modules")).status_code == 200
    assert (await api.call(w.S, "GET", f"/courses/{w.cid}/pages/{page.id}")).status_code == 200
    assert (await api.call(w.S, "GET", f"/courses/{w.cid}/modules")).status_code == 200
    res = await api.call(w.S, "GET", f"/courses/{w.cid}/pages/{page.id}")
    assert res.status_code == 429 and code(res) == "rate_limited" and 1 <= retry_after(res) <= 60
    assert (await api.call(w.O, "GET", f"/courses/{w.cid}/pages/{page.id}")).status_code == 200  # per user


# ------------------------------------------------------------------ M4: shared-bank content

async def test_shared_bank_content_for_course_staff_and_tree_teachers_only(db, api):
    w = banks_world(db)
    make_question(db, w.B, w.T)
    assert (await api.call(w.T, "POST", f"/courses/{w.C.id}/banks/{w.B.id}/share")).status_code == 200
    base = f"/org/{w.R.id}/shared-banks/{w.B.id}"
    for reader in (w.T, w.T2):  # the bank's course teacher, a teacher of another department of the tree
        for path in (f"{base}/questions", f"{base}/passages"):
            assert (await api.call(reader, "GET", path)).status_code == 200, (reader.id, path)
    for admin in (w.aR, w.aD, w.aD2):  # org admins only: the list and counts, never stems or keys
        assert (await api.call(admin, "GET", f"/org/{w.R.id}/shared-banks")).json()["items"][0]["question_count"] == 1
        assert (await api.call(admin, "GET", base)).status_code == 200
        for path in (f"{base}/questions", f"{base}/passages"):
            res = await api.call(admin, "GET", path)
            assert res.status_code == 403 and code(res) == "shared_bank_content_forbidden", (admin.id, path)
    # an org admin who also teaches a course of the bank reads it
    enroll(db, w.C, w.aD2, role="assistant")
    assert (await api.call(w.aD2, "GET", f"{base}/questions")).status_code == 200
    # outside the tree: unchanged 404
    assert (await api.call(w.TX, "GET", f"{base}/questions")).status_code == 404


# ------------------------------------------------------------------ M5: unplaced content of platform courses

def _platform_course(db):
    ensure_platform_org(db.connection())
    db.commit()
    admin = make_user(db, platform_admin=True, teacher_status="approved")
    course = make_course(db, admin, organization_id=platform_org_id(), status="published")
    student = make_user(db)
    enroll(db, course, student)
    return admin, course, student


async def test_platform_course_pages_and_files_outside_published_modules_are_404(db, api):
    admin, course, student = _platform_course(db)
    C = f"/courses/{course.id}"
    placed, loose, hidden, home = (make_page(db, course, admin, title=t) for t in ("Placed", "Loose", "Hidden", "Home"))
    shown = make_module(db, course, admin)
    make_item(db, shown, placed)
    make_item(db, shown, hidden, published=False)  # an unpublished item
    off = make_module(db, course, admin, published=False)  # an unpublished (e.g. Pro) module
    pdf_off, pdf_loose, pdf_placed = (make_course_file(db, course, admin, title=f"{t}.pdf")
                                      for t in ("off", "loose", "placed"))
    make_item(db, off, pdf_off)
    make_item(db, shown, pdf_placed)
    assert (await api.call(student, "GET", f"{C}/pages/{placed.id}")).status_code == 200
    for page in (loose, hidden, home):
        res = await api.call(student, "GET", f"{C}/pages/{page.id}")
        assert res.status_code == 404 and code(res) == "page_not_found", page.title
    for f in (pdf_off, pdf_loose):
        res = await api.call(student, "GET", f"{C}/course-files/{f.id}/download")
        assert res.status_code == 404 and code(res) == "course_file_not_found", f.title
    assert (await api.call(student, "GET", f"{C}/course-files/{pdf_placed.id}/download")).status_code == 200
    # the course home page stays readable
    course.home_kind, course.home_page_id = "page", home.id
    db.commit()
    assert (await api.call(student, "GET", f"{C}/pages/{home.id}")).status_code == 200
    # staff read everything as before
    assert (await api.call(admin, "GET", f"{C}/pages/{loose.id}")).status_code == 200


async def test_teacher_course_content_outside_modules_is_unchanged(db, api):
    w = content_world(db)
    page = make_page(db, w.course, w.O)
    pdf = make_course_file(db, w.course, w.O)
    assert (await api.call(w.S, "GET", f"/courses/{w.cid}/pages/{page.id}")).status_code == 200
    assert (await api.call(w.S, "GET", f"/courses/{w.cid}/course-files/{pdf.id}/download")).status_code == 200
