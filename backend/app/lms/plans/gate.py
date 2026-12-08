"""The diagnostic go-live gate (DIAGNOSTIC_ONBOARDING_DESIGN C.11), per exam course (= per exam language).

`GET /admin/diagnostic-gate` (platform admin): one row per live exam course whose profile has a diagnostic, with the
five checks and the counts behind them, the block funnel of its lowest form (C.10) and the flag state. Built from
`coverage.plan_coverage` (about 13 statements per course), run only when Admin -> Services is opened.

1. coverage: every live topic has >= 1 published primary module (exam + lesson courses); 0 published modules without
   a primary topic (except the neutral subject); 0 published neutral modules marked primary; form 1 complete (every
   part has a published block), every topic has `diag_items` items, 0 diagnostic questions without `topic_id`;
2. no_leak (C.8): 0 published diagnostic items whose text also sits in a published, reachable non-diagnostic assessment
   of the exam or its lesson courses (`leaked_items`; the offenders by id and title in `leaked_assessments`);
3. videos: the lesson courses have published lessons and none lacks a published video;
4. mock: >= 1 published full mock (`profile.mock_preset`);
5. owner_phone: the owner completed the journey on a phone: a dated check the platform admin sets with
   `PUT /admin/diagnostic-gate/{course_id} {owner_phone_ok}` (`platform_settings` key
   `diag_gate.<course_id>.owner_phone_ok` = `{"date": "YYYY-MM-DD"}`; false removes it; audited
   `diagnostic.gate_update`).

The gate never switches the flag by itself. E5 (docs/designs/e5-rollout.md): the platform admin sets the mode and the
allow-list (`GET/PUT /admin/features/diagnostic`, `access.rollout` feature `DIAGNOSTIC`); a PUT of `mode=on` answers
409 `diagnostic_gate_not_green` unless every exam course with a published diagnostic block passes this gate
(`failing`), or the body says `force: true` (audited with the failing checks)."""
from __future__ import annotations

import uuid
from typing import Optional

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.lms.access import rollout
from app.lms.access.models import PlatformSetting
from app.lms.audit import service as audit
from app.lms.core import clock
from app.lms.core.errors import Conflict, NotFound
from app.lms.courses.models import Course
from app.lms.plans import coverage
from app.lms.plans import schemas as sch
from app.lms.templates import registry
from app.models.user import User

FEATURE = rollout.DIAGNOSTIC
MODES = rollout.MODES
ALLOWLIST_KEY = FEATURE.allowlist_key
MODE_KEY = FEATURE.mode_key
GATE_FORM = 1
AUDIT_UPDATE = "diagnostic.gate_update"
AUDIT_FLAG = "features.diagnostic_update"  # E5: the rollout mode and allow-list


def env_mode() -> str:
    """The deploy's `LMS_DIAGNOSTIC`; `off` is the hard kill switch (no statement)."""
    return rollout.env_mode(FEATURE)


def mode(db: Session) -> str:
    """The effective mode (env `off` beats everything; else the stored mode, else the env)."""
    return rollout.mode(db, FEATURE)


def enabled(db: Session, user_id: Optional[str]) -> bool:
    """D3: the diagnostic and the study plan are on for this user (`on`; `allowlist`: the user id is on the list).
    No statement when the env says `off`, else one primary-key read (mode + allow-list rows)."""
    return rollout.enabled(db, FEATURE, user_id)


def owner_key(course_id) -> str:
    return f"diag_gate.{course_id}.owner_phone_ok"


def flag(db: Session) -> sch.GateFlagOut:
    st = rollout.read_state(db, FEATURE)
    return sch.GateFlagOut(mode=st.mode, allowlist=len(st.user_ids))


def exam_courses(db: Session) -> list[Course]:
    """Live exam courses whose template's profile has a diagnostic (ORT: the ru and ky courses)."""
    keys = [t.key for t in registry.all() if t.profile is not None and t.profile.diagnostic is not None]
    if not keys:
        return []
    return list(db.execute(select(Course).where(Course.template_key.in_(keys), Course.deleted_at.is_(None))
                           .order_by(Course.default_language, Course.created_at, Course.id)).scalars())


def _owner_dates(db: Session, course_ids: list) -> dict:
    if not course_ids:
        return {}
    keys = {owner_key(c): c for c in course_ids}
    out = {}
    for key, value in db.execute(select(PlatformSetting.key, PlatformSetting.value)
                                 .where(PlatformSetting.key.in_(list(keys)))):
        d = value.get("date") if isinstance(value, dict) else None
        if isinstance(d, str):
            out[keys[key]] = d
    return out


def course_row(db: Session, course: Course, owner_date: Optional[str]) -> sch.GateCourseOut:
    cov = coverage.plan_coverage(db, course)
    form1 = next((f for f in cov.forms if f.form == GATE_FORM), None)
    counts1 = {
        "topics": len(cov.topics),
        "topics_without_primary_module": cov.topics_without_primary_module,
        "modules_without_primary_topic": cov.modules_without_primary_published,
        "neutral_modules_with_primary": cov.neutral_modules_with_primary_published,
        "parts_missing": len(form1.parts_missing) if form1 else len(coverage.exam_profile(course).part_keys),
        "topics_under_covered": form1.topics_under_covered if form1 else len(cov.topics),
        "items_without_topic": form1.items_without_topic if form1 else 0,
    }
    ok1 = bool(cov.topics) and form1 is not None and all(v == 0 for k, v in counts1.items() if k != "topics")
    checks = [
        sch.GateCheckOut(key="coverage", ok=ok1, counts=counts1),
        sch.GateCheckOut(key="no_leak", ok=cov.leaked_items == 0,
                         counts={"leaked_items": cov.leaked_items, "assessments": len(cov.leaked_assessments)}),
        sch.GateCheckOut(key="videos", ok=cov.lessons_total > 0 and cov.lessons_without_video == 0,
                         counts={"lessons": cov.lessons_total, "without_video": cov.lessons_without_video}),
        sch.GateCheckOut(key="mock", ok=cov.mocks_published >= 1, counts={"published": cov.mocks_published}),
        sch.GateCheckOut(key="owner_phone", ok=owner_date is not None, counts={}),
    ]
    first = cov.forms[0] if cov.forms else None
    return sch.GateCourseOut(course_id=course.id, title=course.title or {}, language=course.default_language,
                             ready=all(c.ok for c in checks), checks=checks, owner_phone_ok_on=owner_date,
                             form=first.form if first else None, funnel=cov.funnel,
                             blocks=first.blocks if first else [], leaked_assessments=cov.leaked_assessments,
                             content_links=cov.content_links)


def read(db: Session) -> sch.DiagnosticGateOut:
    courses = exam_courses(db)
    dates = _owner_dates(db, [c.id for c in courses])
    return sch.DiagnosticGateOut(flag=flag(db), courses=[course_row(db, c, dates.get(c.id)) for c in courses])


def write(db: Session, admin: User, course_id: uuid.UUID, data: sch.DiagnosticGateIn, *,
          request: Optional[Request] = None) -> sch.GateCourseOut:
    course = next((c for c in exam_courses(db) if c.id == course_id), None)
    if course is None:
        raise NotFound("Not an exam course with a diagnostic", code="not_found")
    key = owner_key(course.id)
    row = db.get(PlatformSetting, key)
    now = clock.now()
    changed = False
    if data.owner_phone_ok and row is None:
        db.add(PlatformSetting(key=key, value={"date": now.date().isoformat()}, updated_at=now,
                               updated_by_id=admin.id))
        changed = True
    elif not data.owner_phone_ok and row is not None:
        db.delete(row)
        changed = True
    if changed:
        audit.record(db, actor=admin, action=AUDIT_UPDATE, target_type="platform_setting", target_id=key,
                     details={"course_id": str(course.id), "owner_phone_ok": data.owner_phone_ok}, request=request)
        db.commit()
    return course_row(db, course, _owner_dates(db, [course.id]).get(course.id))


def failing(db: Session) -> list[dict]:
    """E5: the exam courses with a published diagnostic block whose gate is not green, with the failing check keys.
    No such course at all is itself a failure (`no_diagnostic`): there is nothing to go live with."""
    rows = [c for c in read(db).courses if any(b.published for b in c.blocks)]
    if not rows:
        return [{"course_id": None, "language": None, "checks": ["no_diagnostic"]}]
    return [{"course_id": str(c.course_id), "language": c.language, "checks": [k.key for k in c.checks if not k.ok]}
            for c in rows if not c.ready]


def read_flag(db: Session) -> rollout.FlagOut:
    return rollout.flag_out(db, FEATURE)


def write_flag(db: Session, admin: User, data: rollout.FlagIn, *, request: Optional[Request] = None) -> rollout.FlagOut:
    """E5: the stored mode and/or the allow-list. `mode=on` (from another stored mode) needs a green gate or `force`."""
    extra = None
    if data.mode == "on" and rollout.read_state(db, FEATURE).stored != "on":
        bad = failing(db)
        if bad and not data.force:
            raise Conflict("The diagnostic go-live gate is not green", code="diagnostic_gate_not_green",
                           details={"failing": bad})
        if bad:
            extra = {"force": True, "failing": bad}
    return rollout.write(db, admin, FEATURE, data, audit_action=AUDIT_FLAG, request=request, extra_audit=extra)


__all__ = ["read", "write", "flag", "exam_courses", "owner_key", "ALLOWLIST_KEY", "MODE_KEY", "mode", "env_mode",
           "enabled", "failing", "read_flag", "write_flag"]
