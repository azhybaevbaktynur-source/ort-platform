"""Admin review #13: organization on the admin course list/detail, status and catalog filters."""
from app.lms.organizations.models import Organization
from tests.lms.s3_support import api, auth, clean_rate_limits, db, make_course, make_user, teacher  # noqa: F401


async def ids(api, admin, **params):
    out, cur = set(), None
    while True:
        r = await api.call(admin, "GET", "/platform/courses", params={"limit": 2, **params, **({"cursor": cur} if cur else {})})
        assert r.status_code == 200, r.text
        out |= {i["id"] for i in r.json()["items"]}
        cur = r.json()["next_cursor"]
        if not cur:
            return out


async def test_status_catalog_filters_and_organization(db, api):
    admin = make_user(db, platform_admin=True)
    t = teacher(db)
    draft = make_course(db, t, status="draft")
    pub = make_course(db, t, status="published", listing="listed")
    pub2 = make_course(db, t, status="published")
    mine = {str(draft.id), str(pub.id), str(pub2.id)}
    assert await ids(api, admin, owner_id=t.id, status="draft") == {str(draft.id)}
    assert await ids(api, admin, owner_id=t.id, status="published") == {str(pub.id), str(pub2.id)}
    assert await ids(api, admin, owner_id=t.id, catalog="true") == {str(pub.id)}
    assert await ids(api, admin, owner_id=t.id, catalog="false") == {str(draft.id), str(pub2.id)}
    assert await ids(api, admin, owner_id=t.id, status="published", catalog="false") == {str(pub2.id)}
    assert await ids(api, admin, owner_id=t.id) == mine
    r = await api.call(admin, "GET", "/platform/courses", params={"owner_id": t.id})
    org = db.get(Organization, pub.organization_id)
    row = next(i for i in r.json()["items"] if i["id"] == str(pub.id))
    assert row["organization"] == {"id": str(org.id), "name": org.name}
    d = await api.call(admin, "GET", f"/platform/courses/{pub.id}")
    assert d.json()["organization"]["id"] == str(org.id)


async def test_can_open_follows_course_read(db, api):
    from tests.lms.org_support import add_member, make_org

    t = teacher(db)
    org = make_org(db)
    c = make_course(db, t, status="published", organization_id=org.id)
    unrelated = make_user(db, platform_admin=True)
    org_admin = make_user(db, platform_admin=True)
    add_member(db, org, org_admin, role="org_admin")
    assert (await api.call(unrelated, "GET", f"/platform/courses/{c.id}")).json()["can_open"] is False
    assert (await api.call(org_admin, "GET", f"/platform/courses/{c.id}")).json()["can_open"] is True
