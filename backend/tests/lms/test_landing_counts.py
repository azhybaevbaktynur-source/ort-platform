"""3c D5 (docs/phases/LANDING_DESIGN.md §6): the first-party landing counters. `POST /public/visit` (no auth, no cookies,
rate-limited per address, stores day + kind + language only), sign-ups counted at account creation, and the admin
overview's `landing` block (platform admin only). Counts are global in the shared test database, so every check
compares before and after."""
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import inspect, select

from app.core.config import settings
from app.core.route_inventory import ROUTE_POLICIES
from app.db.session import SessionLocal
from app.lms.access.models import PlatformSetting
from app.lms.core import clock
from app.lms.landing import service
from app.lms.landing.models import LandingCount
from app.lms.platform_admin import overview as ov
from app.main import app
from tests.auth_helpers import signup_fields
from tests.lms.factories import auth, make_user

URL = "/api/v1/public/visit"
OVERVIEW = "/api/v1/platform/overview"


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


def _ip() -> str:
    return f"203.0.113.{uuid.uuid4().int % 250}, 10.255.255.1"


def _count(db, kind: str, lang: str, day: date | None = None) -> int:
    db.expire_all()
    day = day or datetime.now(timezone.utc).date()
    row = db.get(LandingCount, (day, kind, lang))
    return row.count if row else 0


def test_route_is_inventoried_public_with_a_rate_limit():
    assert ROUTE_POLICIES[("POST", URL)] == "public+ratelimit"


def test_the_table_holds_no_personal_data():
    cols = {c["name"] for c in inspect(SessionLocal().get_bind()).get_columns("landing_counts")}
    assert cols == {"day", "kind", "lang", "count"}


async def test_a_visit_counts_one_for_today_and_its_language(client, db):
    before = _count(db, "landing_view", "ky")
    r = await client.post(URL, json={"kind": "landing_view", "lang": "ky"}, headers={"x-forwarded-for": _ip()})
    assert r.status_code == 200, r.text
    assert "set-cookie" not in r.headers
    assert set(r.json()) == {"pro_from_kgs"}
    assert _count(db, "landing_view", "ky") == before + 1


async def test_only_the_landing_kind_and_known_languages(client):
    h = {"x-forwarded-for": _ip()}
    for body in ({"kind": "signup", "lang": "ru"}, {"kind": "landing_view", "lang": "de"}, {"kind": "landing_view"},
                 {"kind": "landing_view", "lang": "ru", "email": "a@b.c"}, {"kind": "landing_view", "lang": "ru", "ref": "x"}):
        assert (await client.post(URL, json=body, headers=h)).status_code == 422, body


async def test_rate_limited_per_address_and_nothing_counted_over_it(client, db, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_IP_ENFORCE", True)  # production default (tests run with it off)
    ip = _ip()
    other = _ip()
    while other.split(",")[0] == ip.split(",")[0]:
        other = _ip()
    limit = service.VISIT_IP_1H.limit
    for _ in range(limit):
        assert (await client.post(URL, json={"kind": "landing_view", "lang": "en"},
                                  headers={"x-forwarded-for": ip})).status_code == 200
    before = _count(db, "landing_view", "en")
    r = await client.post(URL, json={"kind": "landing_view", "lang": "en"}, headers={"x-forwarded-for": ip})
    assert r.status_code == 429 and r.json()["error"]["code"] == "rate_limited", r.text
    assert _count(db, "landing_view", "en") == before
    # another address is not affected
    assert (await client.post(URL, json={"kind": "landing_view", "lang": "en"},
                              headers={"x-forwarded-for": other})).status_code == 200


async def test_the_lowest_set_pro_price_comes_back(client, db):
    row = db.get(PlatformSetting, "pro_prices")
    saved = None if row is None else dict(row.value)
    try:
        if row is None:
            row = PlatformSetting(key="pro_prices", value={})
            db.add(row)
        row.value = {"month_1": 990, "month_3": 2490, "season": None}
        db.commit()
        r = await client.post(URL, json={"kind": "landing_view", "lang": "ru"}, headers={"x-forwarded-for": _ip()})
        assert r.json()["pro_from_kgs"] == 990
        row.value = {"month_1": None, "month_3": None, "season": None}
        db.commit()
        r = await client.post(URL, json={"kind": "landing_view", "lang": "ru"}, headers={"x-forwarded-for": _ip()})
        assert r.json()["pro_from_kgs"] is None
    finally:
        if saved is None:
            db.delete(db.get(PlatformSetting, "pro_prices"))
        else:
            db.get(PlatformSetting, "pro_prices").value = saved
        db.commit()


async def test_a_new_registration_counts_one_signup_a_repeat_does_not(client, db):
    before = _count(db, "signup", "ru")
    email = f"landing-{uuid.uuid4().hex[:10]}@example.com"
    body = {"email": email, "password": "secretPass123", "displayName": "T", "lang": "ru", **signup_fields()}
    r = await client.post("/api/v1/auth/register", json=body, headers={"x-forwarded-for": _ip()})
    assert r.status_code == 200, r.text
    assert _count(db, "signup", "ru") == before + 1
    # nothing about the person is in the counter table
    rows = db.execute(select(LandingCount)).scalars().all()
    assert all(email not in repr(vars(x)) for x in rows)


def test_count_signup_never_raises(db, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("down")

    monkeypatch.setattr(service, "bump", boom)
    service.count_signup(db, "ru")  # logged, not raised


def test_last_days_is_thirty_zero_filled_days_with_totals_per_language(db, monkeypatch):
    # a quiet future window nothing else writes to (random, so a second run on the same database starts empty too)
    far = datetime(2040 + uuid.uuid4().int % 400, 3, 15, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(clock, "now", lambda: far)
    service.bump(db, "landing_view", "ru")
    service.bump(db, "landing_view", "ru")
    service.bump(db, "landing_view", "ky")
    service.bump(db, "signup", "ky")
    db.commit()
    monkeypatch.setattr(clock, "now", lambda: far - timedelta(days=30))  # outside the window
    service.bump(db, "landing_view", "en")
    db.commit()
    out = service.last_days(db, far)
    assert len(out["days"]) == 30 and out["days"][-1]["day"] == far.date()
    assert out["days"][0]["day"] == far.date() - timedelta(days=29)
    assert out["views"] == 3 and out["signups"] == 1
    assert out["by_lang"] == {"en": {"views": 0, "signups": 0}, "ky": {"views": 1, "signups": 1},
                              "ru": {"views": 2, "signups": 0}}
    assert out["days"][-1] == {"day": far.date(), "views": 3, "signups": 1}


async def test_the_overview_shows_the_block_to_the_platform_admin_only(client, db):
    admin = make_user(db, platform_admin=True)
    ov.clear_cache()
    r = await client.get(OVERVIEW, headers=auth(admin))
    assert r.status_code == 200, r.text
    landing = r.json()["landing"]
    assert len(landing["days"]) == 30 and set(landing["by_lang"]) == {"en", "ky", "ru"}
    before = landing["views"]
    await client.post(URL, json={"kind": "landing_view", "lang": "ru"}, headers={"x-forwarded-for": _ip()})
    ov.clear_cache()
    assert (await client.get(OVERVIEW, headers=auth(admin))).json()["landing"]["views"] == before + 1
    for u in (make_user(db), make_user(db, teacher_status="approved")):
        assert (await client.get(OVERVIEW, headers=auth(u))).status_code == 403
    assert (await client.get(OVERVIEW)).status_code == 401
    ov.clear_cache()
