"""Teacher outline 2026-12-13 (PRODUCT_DECISIONS «Owner 2026-12-13»): the teacher «Тесты» list.

`GET /courses/{c}/assessments?view=` filters the staff list (published tests by default in the UI; drafts, lesson
checks and diagnostic blocks behind chips; `all` and no `view` list every row as before), and every staff row carries
`display_title` (UI_CONTRACT §3): «NN. » stripped as students read it, and a diagnostic block still titled with the
importer's old default («Диагностика · math_1») named by its part."""
from __future__ import annotations

from app.lms.assessments.models import Assessment
from tests.lms.factories import make_assessment, make_assessment_version
from tests.lms.s3_support import api, clean_rate_limits, db  # noqa: F401
from tests.lms.test_exam_space import world


def _rows(world_db, w):
    db = world_db
    published = make_assessment(db, w.exam, w.admin, title={"ru": "03. Пробный тест", "en": "03. Mock"})
    make_assessment_version(db, published, w.admin)
    draft = make_assessment(db, w.exam, w.admin, title={"ru": "Черновик"})
    check = make_assessment(db, w.exam, w.admin, placement="lesson", title={"ru": "Проверь себя: Дроби"})
    old = make_assessment(db, w.exam, w.admin, placement="diagnostic", diagnostic_form=1, diagnostic_part="math_1",
                          title={"ru": "Диагностика · math_1", "en": "Diagnostic · math_1"})
    named = make_assessment(db, w.exam, w.admin, placement="diagnostic", diagnostic_form=1, diagnostic_part="reading",
                            title={"ru": "Чтение: входной блок"})
    return published, draft, check, old, named


async def _list(api, w, **params):
    r = await api.call(w.admin, "GET", f"/courses/{w.exam.id}/assessments", params={"limit": 50, **params})
    assert r.status_code == 200, r.text
    return r.json()["items"]


async def test_view_chips_filter_the_staff_list(db, api):
    w = world(db)
    published, draft, check, old, named = _rows(db, w)
    ids = lambda items: [x["id"] for x in items]  # noqa: E731
    assert ids(await _list(api, w, view="published")) == [str(published.id)]
    assert ids(await _list(api, w, view="drafts")) == [str(draft.id)]
    assert ids(await _list(api, w, view="lesson")) == [str(check.id)]
    assert ids(await _list(api, w, view="diagnostic")) == [str(old.id), str(named.id)]
    every = [str(a.id) for a in (published, draft, check, old, named)]
    assert ids(await _list(api, w, view="all")) == every
    assert ids(await _list(api, w)) == every  # no view: as before (pickers)
    r = await api.call(w.admin, "GET", f"/courses/{w.exam.id}/assessments", params={"view": "nope"})
    assert r.status_code == 422


async def test_rows_carry_the_display_title(db, api):
    w = world(db)
    published, draft, check, old, named = _rows(db, w)
    by_id = {x["id"]: x for x in await _list(api, w)}
    assert by_id[str(published.id)]["display_title"] == {"ru": "Пробный тест", "en": "Mock"}
    assert by_id[str(published.id)]["title"] == {"ru": "03. Пробный тест", "en": "03. Mock"}  # stored title kept
    assert by_id[str(check.id)]["display_title"] == {"ru": "Проверь себя: Дроби"}
    old_title = by_id[str(old.id)]["display_title"]
    assert set(old_title) == {"ru", "en"} and "math_1" not in old_title["ru"] and "math_1" not in old_title["en"]
    assert old_title["ru"].startswith("Диагностика: ") and old_title["en"].startswith("Diagnostic: ")
    assert by_id[str(named.id)]["display_title"] == {"ru": "Чтение: входной блок"}  # a real title stays
    # the stored title is untouched
    db.expire_all()
    assert db.get(Assessment, old.id).title == {"ru": "Диагностика · math_1", "en": "Diagnostic · math_1"}
