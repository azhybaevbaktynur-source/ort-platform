"""legal-l1: the separate consent (processing and storage abroad), re-consent to changed documents, and withdrawal by a
person of 14 or more (docs/legal/REVIEW_2026-12.md, PRODUCT_DECISIONS «Legal L1»)."""
from __future__ import annotations

import re
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.security import hash_password
from app.lms.core.models import utcnow
from app.lms.privacy import seed as seed_mod
from app.lms.privacy.models import ConsentRecord, DataRequest, PolicyVersion
from app.lms.privacy.service import OWN_KINDS, current_policies
from app.models.user import User
from tests.auth_helpers import capture_email_codes, signup_fields
from tests.lms.factories import make_user
from tests.lms.s3_support import api, auth, clean_rate_limits, db  # noqa: F401

PASSWORD = "secret-pass-123"
ME = "/me/privacy"
WITHDRAW = f"{ME}/consents/withdraw"
LINKS = "/guardian/links"


def code(res) -> str:
    body = res.json()
    return (body.get("error") or body.get("detail") or {}).get("code")


def fresh(db, user_id) -> User:
    db.expire_all()
    return db.get(User, user_id)


def records(db, user_id) -> list[ConsentRecord]:
    db.expire_all()
    return db.scalars(select(ConsentRecord).where(ConsentRecord.user_id == user_id)
                      .order_by(ConsentRecord.created_at, ConsentRecord.id)).all()


def open_deletes(db, user_id) -> list[DataRequest]:
    db.expire_all()
    return db.scalars(select(DataRequest).where(DataRequest.user_id == user_id, DataRequest.kind == "delete",
                                                DataRequest.status == "pending")).all()


def current_ids(db, kinds=OWN_KINDS) -> list[str]:
    current = current_policies(db)
    ids = [str(current[k].id) for k in kinds]
    db.rollback()
    return ids


async def consenting(api, db, band="18_plus") -> User:
    """An account of 14 or more that accepted all three current documents."""
    user = make_user(db)
    user.password_hash = hash_password(PASSWORD)
    db.commit()
    res = await api.call(user, "POST", f"{ME}/age-band", json={"age_band": band, "policy_version_ids": current_ids(db)})
    assert res.status_code == 200, res.text
    assert res.json()["needs"] == []
    return fresh(db, user.id)


# ------------------------------------------------------------------ sign-up: two boxes, three records

async def test_signup_without_the_separate_consent_is_refused(db, api):
    with capture_email_codes():
        res = await api.call(None, "POST", "/auth/register", json={
            "email": "no-consent@example.com", "password": PASSWORD, "displayName": "N", "lang": "ru",
            "ageBand": "18_plus", "policyVersionIds": current_ids(db, ("privacy", "terms"))})
    assert res.status_code == 422 and code(res) == "policy_not_accepted"
    db.expire_all()
    assert db.execute(select(User.id).where(User.email == "no-consent@example.com")).first() is None


async def test_signup_records_each_document_separately_with_its_version(db, api):
    with capture_email_codes():
        res = await api.call(None, "POST", "/auth/register", json={
            "email": "three@example.com", "password": PASSWORD, "displayName": "T", "lang": "ky",
            **signup_fields("14_17")})
    assert res.status_code == 200, res.text
    user = db.execute(select(User).where(User.email == "three@example.com")).scalar_one()
    rows = records(db, user.id)
    current = current_policies(db)
    assert sorted((r.kind, r.policy_version_id) for r in rows) == sorted((k, current[k].id) for k in OWN_KINDS)
    assert all(r.action == "granted" and r.source == "signup" and r.locale == "ky" for r in rows)


# ------------------------------------------------------------------ re-consent

async def test_an_existing_account_must_accept_the_new_documents_and_the_consent(db, api):
    """An account holding the old privacy v2 and terms v1 (no separate consent yet) is asked for all three."""
    user = make_user(db)
    user.age_band, user.consent_state = "18_plus", "ok"
    now = utcnow() - timedelta(days=30)
    old = {}
    for kind, version in (("privacy", 1), ("terms", 0)):  # below every current version, never colliding
        old[kind] = PolicyVersion(kind=kind, version=version, status="draft_legal_review", body_en="x", body_ky="x",
                                  body_ru="x", sha256=kind[0] * 64, requires_reconsent=False, effective_at=now,
                                  created_at=now)
        db.add(old[kind])
    db.flush()
    for kind in ("privacy", "terms"):
        db.add(ConsentRecord(user_id=user.id, granted_by_id=user.id, policy_version_id=old[kind].id, kind=kind,
                             action="granted", locale="ru", source="signup", created_at=now))
    db.commit()

    body = (await api.call(user, "GET", ME)).json()
    assert {n["kind"] for n in body["needs"]} == {"privacy", "terms", "consent"}
    boot = (await api.call(user, "GET", "/me/bootstrap")).json()
    assert {n["kind"] for n in boot["privacy"]["needs"]} == {"privacy", "terms", "consent"}

    # the terms box alone is not enough: the consent is still asked
    res = await api.call(user, "POST", f"{ME}/consents", json={"policy_version_ids": current_ids(db, ("privacy", "terms"))})
    assert res.status_code == 200, res.text
    assert [n["kind"] for n in res.json()["needs"]] == ["consent"]
    res = await api.call(user, "POST", f"{ME}/consents", json={"policy_version_ids": current_ids(db, ("consent",))})
    assert res.status_code == 200, res.text
    assert res.json()["needs"] == [] and res.json()["consent_state"] == "ok"
    assert {r.kind for r in records(db, user.id) if r.source == "prompt"} == {"privacy", "terms", "consent"}


async def test_a_guardian_consent_id_is_not_accepted_as_ones_own(db, api):
    user = await consenting(api, db)
    res = await api.call(user, "POST", f"{ME}/consents", json={"policy_version_ids": current_ids(db, ("guardian_consent",))})
    assert res.status_code == 422 and code(res) == "policy_not_current"


# ------------------------------------------------------------------ withdrawal

@pytest.mark.parametrize("band", ["14_17", "18_plus"])
async def test_withdrawal_restricts_the_account_and_opens_a_deletion(db, api, band):
    user = await consenting(api, db, band)
    res = await api.call(user, "POST", WITHDRAW, json={"kind": "consent"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["consent_state"] == "withdrawn"
    assert [n["kind"] for n in body["needs"]] == ["consent"]
    last = records(db, user.id)[-1]
    assert (last.kind, last.action, last.granted_by_id) == ("consent", "withdrawn", user.id)
    assert last.policy_version_id == current_policies(db)["consent"].id
    deletes = open_deletes(db, user.id)
    assert len(deletes) == 1
    assert deletes[0].due_at - deletes[0].requested_at == timedelta(days=settings.DATA_REQUEST_DUE_DAYS)
    assert [r["kind"] for r in body["requests"]] == ["delete"]

    # everything but the privacy screens is refused
    for path in ("/me/home", "/me/bootstrap", "/courses"):
        res = await api.call(user, "GET", path)
        assert res.status_code == 403 and code(res) == "consent_required", path
    assert (await api.call(user, "GET", ME)).status_code == 200
    assert (await api.call(user, "GET", "/auth/me")).status_code == 200
    assert (await api.call(user, "GET", "/privacy/policies/current")).status_code == 200
    res = await api.call(user, "POST", f"{ME}/requests", json={"kind": "export"})  # the data can still be taken
    assert res.status_code == 201, res.text
    # keeping the account is giving the consent again, not cancelling the deletion
    res = await api.call(user, "DELETE", f"{ME}/requests/{deletes[0].id}")
    assert res.status_code == 409 and code(res) == "consent_withdrawn"
    assert len(open_deletes(db, user.id)) == 1


async def test_giving_the_consent_again_lifts_the_restriction_and_cancels_the_deletion(db, api):
    user = await consenting(api, db)
    assert (await api.call(user, "POST", WITHDRAW, json={"kind": "consent"})).status_code == 200
    res = await api.call(user, "POST", f"{ME}/consents", json={"policy_version_ids": current_ids(db, ("consent",))})
    assert res.status_code == 200, res.text
    assert res.json()["consent_state"] == "ok" and res.json()["needs"] == []
    assert open_deletes(db, user.id) == []
    assert (await api.call(user, "GET", "/me/home")).status_code == 200
    actions = [(r.kind, r.action) for r in records(db, user.id) if r.kind == "consent"]
    assert actions == [("consent", "granted"), ("consent", "withdrawn"), ("consent", "granted")]
    # and it can be withdrawn again
    assert (await api.call(user, "POST", WITHDRAW, json={"kind": "consent"})).status_code == 200


async def test_withdrawal_keeps_an_open_deletion_request_single(db, api):
    user = await consenting(api, db)
    res = await api.call(user, "POST", f"{ME}/requests", json={"kind": "delete", "password": PASSWORD})
    assert res.status_code == 201, res.text
    assert (await api.call(user, "POST", WITHDRAW, json={"kind": "consent"})).status_code == 200
    assert [str(r.id) for r in open_deletes(db, user.id)] == [res.json()["id"]]


async def test_withdrawal_refusals(db, api):
    user = await consenting(api, db)
    for kind in ("privacy", "terms", "guardian_consent", "nope"):
        res = await api.call(user, "POST", WITHDRAW, json={"kind": kind})
        assert res.status_code == 422 and code(res) == "consent_kind_invalid", kind
    assert (await api.call(user, "POST", WITHDRAW, json={"kind": "consent"})).status_code == 200
    res = await api.call(user, "POST", WITHDRAW, json={"kind": "consent"})
    assert res.status_code == 409 and code(res) == "consent_not_held"

    child = make_user(db)
    child.age_band, child.consent_state = "under_14", "ok"
    db.commit()
    res = await api.call(child, "POST", WITHDRAW, json={"kind": "consent"})
    assert res.status_code == 403 and code(res) == "guardian_consent_required"

    legacy = make_user(db)  # no band yet
    res = await api.call(legacy, "POST", WITHDRAW, json={"kind": "consent"})
    assert res.status_code == 409 and code(res) == "age_band_required"

    never = make_user(db)
    never.age_band, never.consent_state = "18_plus", "ok"
    db.commit()
    res = await api.call(never, "POST", WITHDRAW, json={"kind": "consent"})
    assert res.status_code == 409 and code(res) == "consent_not_held"

    exempt = make_user(db)
    exempt.age_band, exempt.consent_state = "18_plus", "exempt"
    db.commit()
    res = await api.call(exempt, "POST", WITHDRAW, json={"kind": "consent"})
    assert res.status_code == 403 and code(res) == "consent_withdraw_forbidden"


async def test_withdrawal_needs_a_signed_in_person_and_touches_only_them(db, api):
    assert (await api.call(None, "POST", WITHDRAW, json={"kind": "consent"})).status_code == 401
    one = await consenting(api, db)
    other = await consenting(api, db)
    assert (await api.call(one, "POST", WITHDRAW, json={"kind": "consent"})).status_code == 200
    assert fresh(db, other.id).consent_state == "ok"
    assert open_deletes(db, other.id) == []
    assert {r.action for r in records(db, other.id)} == {"granted"}


async def test_a_parent_no_longer_reads_a_student_who_withdrew(db, api):
    student = await consenting(api, db, "14_17")
    parent = make_user(db)
    parent.age_band, parent.consent_state = "18_plus", "ok"
    db.commit()
    pairing = await api.call(student, "POST", "/me/guardians/pairing-code")
    assert pairing.status_code == 201, pairing.text
    res = await api.call(parent, "POST", LINKS, json={"code": pairing.json()["code"]})
    assert res.status_code == 201, res.text
    link_id = res.json()["id"]
    assert (await api.call(parent, "GET", f"{LINKS}/{link_id}/courses")).status_code == 200

    assert (await api.call(student, "POST", WITHDRAW, json={"kind": "consent"})).status_code == 200
    for path in (f"{LINKS}/{link_id}/courses", f"{LINKS}/{link_id}/due"):
        res = await api.call(parent, "GET", path)
        assert res.status_code == 403 and code(res) == "student_consent_withdrawn", path
    # the student's own parent screen stays open (unlinking is allowed while restricted)
    assert (await api.call(student, "GET", "/me/guardians")).status_code == 200


# ------------------------------------------------------------------ operator details (one public file)

def test_every_operator_token_is_a_known_key():
    keys = set()
    for path in seed_mod.POLICY_DIR.glob("*.md"):
        keys |= set(re.findall(r"\{\{operator\.([a-z_]+)\}\}", path.read_text(encoding="utf-8")))
    assert keys and keys <= set(seed_mod.OPERATOR_KEYS)
    assert set(seed_mod.operator()) == set(seed_mod.OPERATOR_KEYS)


@pytest.mark.parametrize("locale", ["ru", "ky", "en"])
async def test_empty_operator_details_show_the_fallback(db, api, locale):
    res = await api.call(None, "GET", "/privacy/policies/current", params={"locale": locale})
    assert res.status_code == 200, res.text
    bodies = {r["kind"]: r["body"] for r in res.json()}
    assert all("{{" not in b for b in bodies.values())
    for kind in ("privacy", "terms", "consent", "guardian_consent"):
        assert seed_mod.OPERATOR_MISSING[locale] in bodies[kind], kind


async def test_filled_operator_details_are_shown_without_a_new_version(db, api, monkeypatch):
    filled = {"legal_name": "ОсОО «Пример»", "inn": "01234567890123", "address": "Бишкек, ул. Примерная, 1",
              "data_email": "data@example.org", "support_email": "help@example.org", "phone": "+996 000 000 000"}
    monkeypatch.setattr(seed_mod, "operator", lambda: filled)
    before = {(r.kind, r.version) for r in db.scalars(select(PolicyVersion))}
    db.rollback()
    res = await api.call(None, "GET", "/privacy/policies/current", params={"locale": "ru"})
    bodies = {r["kind"]: r["body"] for r in res.json()}
    assert "ОсОО «Пример», ИНН 01234567890123, адрес: Бишкек, ул. Примерная, 1" in bodies["privacy"]
    assert "data@example.org" in bodies["privacy"] and "help@example.org" in bodies["terms"]
    assert "+996 000 000 000" in bodies["terms"] and "ОсОО «Пример»" in bodies["consent"]
    assert all(seed_mod.OPERATOR_MISSING["ru"] not in b for b in bodies.values())
    db.expire_all()
    assert {(r.kind, r.version) for r in db.scalars(select(PolicyVersion))} == before
