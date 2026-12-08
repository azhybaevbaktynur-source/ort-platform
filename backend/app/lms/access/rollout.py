"""E5 rollout switches (docs/designs/e5-rollout.md): one definition of a staged feature flag, shared by the exam space
(`exam_prep.space_flag`, `LMS_EXAM_SPACE`) and the diagnostic (`plans.gate`, `LMS_DIAGNOSTIC`).

Modes: `off` | `allowlist` | `on`. Two `platform_settings` rows per feature, both edited by the platform admin in
Admin -> Services (`GET/PUT /admin/features/exam-space`, `GET/PUT /admin/features/diagnostic`, audited):
- `features.<name>.mode` = `{"mode": "off" | "allowlist" | "on"}` (absent until the admin first sets a mode);
- `features.<name>.allowlist` = `{"user_ids": [...]}`.

Effective mode: the env value `off` is the hard kill switch (always off, the stored mode is ignored); otherwise the
stored mode when its row exists, else the env value.

Cost per check (`enabled`, `mode`): env `off` -> no statement; any other env value -> ONE statement that reads both
rows by primary key (`key IN (mode, allowlist)`). That one read is also paid when the env says `on` (a stored mode may
override it), so env `on` costs one read more than before E5; the production default (`allowlist`) costs the same
one read as before. `visible_sql` folds the same rule into a correlated SQL expression (no statement of its own)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from fastapi import Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Text, and_, cast, false, or_, select, true
from sqlalchemy.orm import Session

from app.core.config import settings
from app.lms.access.models import PlatformSetting
from app.lms.audit import service as audit
from app.lms.core import clock
from app.lms.core.errors import ValidationFailed
from app.models.user import User

MODES = ("off", "allowlist", "on")
ALLOWLIST_MAX = 500


@dataclass(frozen=True)
class Feature:
    name: str          # exam_space | diagnostic
    env_attr: str      # the settings attribute (Render env var)
    mode_key: str
    allowlist_key: str


EXAM_SPACE = Feature("exam_space", "LMS_EXAM_SPACE", "features.exam_space.mode", "features.exam_space.allowlist")
DIAGNOSTIC = Feature("diagnostic", "LMS_DIAGNOSTIC", "features.diagnostic.mode", "features.diagnostic.allowlist")


def _norm(value) -> Optional[str]:
    v = (value or "").strip().lower() if isinstance(value, str) else None
    return v if v in MODES else None


def env_mode(f: Feature) -> str:
    return _norm(getattr(settings, f.env_attr, "off")) or "off"


def effective(env: str, stored: Optional[str]) -> str:
    return "off" if env == "off" else (stored or env)


@dataclass
class State:
    env: str
    stored: Optional[str] = None
    user_ids: list[str] = field(default_factory=list)

    @property
    def mode(self) -> str:
        return effective(self.env, self.stored)


def read_state(db: Session, f: Feature) -> State:
    """Both rows in one primary-key statement (always read: the admin screen shows them under the kill switch too)."""
    st = State(env=env_mode(f))
    for key, value in db.execute(select(PlatformSetting.key, PlatformSetting.value)
                                 .where(PlatformSetting.key.in_((f.mode_key, f.allowlist_key)))):
        if key == f.mode_key:
            st.stored = _norm(value.get("mode")) if isinstance(value, dict) else None
        else:
            ids = value.get("user_ids") if isinstance(value, dict) else None
            st.user_ids = [str(i) for i in ids] if isinstance(ids, list) else []
    return st


def mode(db: Session, f: Feature) -> str:
    """The effective mode: no statement when the env says `off`, else one."""
    return "off" if env_mode(f) == "off" else read_state(db, f).mode


def enabled(db: Session, f: Feature, user_id: Optional[str]) -> bool:
    """For one user: no statement when the env says `off`, else one primary-key read."""
    if env_mode(f) == "off":
        return False
    st = read_state(db, f)
    m = st.mode
    if m == "on":
        return True
    if m == "off" or not user_id:
        return False
    return str(user_id) in set(st.user_ids)


def visible_sql(f: Feature, user_id):
    """SQL: the feature is on for `user_id` (correlated EXISTS subqueries, no statement of its own)."""
    env = env_mode(f)
    if env == "off":
        return false()

    def row(key: str, pattern: Optional[str] = None):
        q = select(PlatformSetting.key).where(PlatformSetting.key == key)
        if pattern is not None:
            q = q.where(cast(PlatformSetting.value, Text).like(pattern, escape="\\"))
        return q.correlate(None).exists()

    needle = '%"' + str(user_id).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + '"%'
    listed = row(f.allowlist_key, needle)
    stored_on, stored_list, stored_any = row(f.mode_key, '%"on"%'), row(f.mode_key, '%"allowlist"%'), row(f.mode_key)
    env_part = true() if env == "on" else (listed if env == "allowlist" else false())
    return or_(stored_on, and_(stored_list, listed), and_(~stored_any, env_part))


# ------------------------------------------------------------------ the platform admin's switches

class FlagUserOut(BaseModel):
    id: str
    email: str
    display_name: Optional[str] = None


class FlagOut(BaseModel):
    mode: str                          # effective: off | allowlist | on
    env_mode: str                      # the deploy's env value (Render); `off` = kill switch
    stored_mode: Optional[str] = None  # the admin's stored mode (None: follows the env)
    kill_switch: bool = False          # env `off`: the stored mode is ignored
    user_ids: list[str] = []
    users: list[FlagUserOut] = []      # the allow-list's accounts (email + name), list order


class FlagIn(BaseModel):
    """Omitted fields stay as they are."""
    model_config = ConfigDict(extra="forbid")
    mode: Optional[str] = Field(None, pattern="^(off|allowlist|on)$")
    user_ids: Optional[list[str]] = Field(None, max_length=ALLOWLIST_MAX)
    force: bool = False  # diagnostic `on` although the go-live gate is not green (audited with the failing checks)


def flag_out(db: Session, f: Feature, st: Optional[State] = None) -> FlagOut:
    st = st or read_state(db, f)
    users = {}
    if st.user_ids:
        users = {u.id: u for u in db.execute(select(User.id, User.email, User.display_name)
                                             .where(User.id.in_(st.user_ids))).all()}
    return FlagOut(mode=st.mode, env_mode=st.env, stored_mode=st.stored, kill_switch=st.env == "off",
                   user_ids=st.user_ids,
                   users=[FlagUserOut(id=i, email=users[i].email, display_name=users[i].display_name)
                          for i in st.user_ids if i in users])


def _put(db: Session, key: str, value: dict, admin: User, now) -> None:
    row = db.get(PlatformSetting, key)
    if row is None:
        db.add(PlatformSetting(key=key, value=value, updated_at=now, updated_by_id=admin.id))
    else:
        row.value, row.updated_at, row.updated_by_id = value, now, admin.id


def write(db: Session, admin: User, f: Feature, data: FlagIn, *, audit_action: str, request: Optional[Request] = None,
          extra_audit: Optional[dict] = None) -> FlagOut:
    """Set the stored mode and/or replace the allow-list (existing accounts only, duplicates dropped, order kept).
    Audited (`audit_action`, a registered action) with the modes and counts only (no user ids); nothing to change ->
    no write and no audit row."""
    before = read_state(db, f)
    details: dict = {}
    wanted = None
    if data.user_ids is not None:
        wanted = list(dict.fromkeys(i.strip() for i in data.user_ids if i and i.strip()))
        if any(len(i) > 64 for i in wanted):
            raise ValidationFailed("Unknown user id", code="user_not_found")
        found = set(db.execute(select(User.id).where(User.id.in_(wanted))).scalars()) if wanted else set()
        unknown = [i for i in wanted if i not in found]
        if unknown:
            raise ValidationFailed("Unknown user id", code="user_not_found", details={"count": len(unknown)})
    now = clock.now()
    if data.mode is not None:
        _put(db, f.mode_key, {"mode": data.mode}, admin, now)
        details.update(mode_before=before.mode, stored_before=before.stored, stored_after=data.mode,
                       mode_after=effective(before.env, data.mode), env=before.env)
    if wanted is not None:
        _put(db, f.allowlist_key, {"user_ids": wanted}, admin, now)
        details.update({"before": len(before.user_ids), "after": len(wanted),
                        "added": len(set(wanted) - set(before.user_ids)),
                        "removed": len(set(before.user_ids) - set(wanted))})
    if extra_audit:
        details.update(extra_audit)
    if details:
        audit.record(db, actor=admin, action=audit_action, target_type="user", target_id=admin.id,
                     details=details, request=request)
        db.commit()
    after = State(env=before.env, stored=data.mode if data.mode is not None else before.stored,
                  user_ids=wanted if wanted is not None else before.user_ids)
    return flag_out(db, f, after)


__all__ = ["Feature", "EXAM_SPACE", "DIAGNOSTIC", "MODES", "env_mode", "effective", "read_state", "mode", "enabled",
           "visible_sql", "FlagIn", "FlagOut", "flag_out", "write"]
