"""Topics of an exam profile (docs/phases/COURSE_GENERALITY_AUDIT.md 4.3-4.4, slice G2).

- Admin writes (`/admin/taxonomy/{profile}/topics`, platform admin, audited by the router): create, patch, archive,
  import of the approved list (JSON, upsert by key). Topics are never deleted.
- Staff read (`GET /taxonomy/{profile}/topics`): platform admins and the teachers and assistants of a course that
  resolves to the profile (an ORT course or a lesson course linked to it).
- Matching (`TopicMatcher`, `link_topic`): a question's free-text `topic` names a topic when, case-folded and with
  runs of whitespace collapsed, it equals the topic's key, a title value or an alias. Exact only, no fuzzy matching.
  One string names at most one live topic of a profile (writes refuse a clash: 409 `topic_alias_conflict`).
- Module links (`set_module_topics`, `module_topic_ids`): <= 10 live topics of the course's profile (422
  `topic_invalid`); an archived topic already linked may stay linked (archive keeps references).

DIAGNOSTIC_ONBOARDING_DESIGN D1 adds `weight`, `diag_items` and link roles on top of this; nothing here assumes they
are absent."""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from typing import Iterable, Optional

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.lms.core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from app.lms.core.models import utcnow
from app.lms.core.pagination import Page, paginate
from app.lms.core.types import SUPPORTED_LANGUAGES
from app.lms.taxonomy import profiles as profile_registry
from app.lms.taxonomy.base import ExamProfile
from app.lms.taxonomy.models import ModuleTopic, TaxonomyTopic

TOPICS_PER_PROFILE_MAX = 300
TOPICS_PER_MODULE_MAX = 10
ALIASES_MAX = 50
TEXT_MAX = 200
KEY_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")

E_PROFILE_NOT_FOUND = "profile_not_found"      # 404
E_TOPIC_NOT_FOUND = "topic_not_found"          # 404
E_PART_INVALID = "part_invalid"                # 422: not a part of the profile
E_TOPIC_KEY_TAKEN = "topic_key_taken"          # 409
E_TOPIC_ALIAS_CONFLICT = "topic_alias_conflict"  # 409: a string already names another live topic
E_TOPIC_INVALID = "topic_invalid"              # 422: module topic_ids
E_LIMIT_REACHED = "limit_reached"              # 422
E_PROFILE_MISMATCH = "profile_mismatch"        # 422: an import file of another profile
STAFF_ROLES = ("teacher", "assistant")


# ------------------------------------------------------------------ normalisation and validation

def norm(text: Optional[str]) -> str:
    """The matching form of a string: whitespace runs collapsed, case-folded."""
    return " ".join(str(text or "").split()).casefold()


def _invalid(msg: str, code: str, loc: list, details_extra: Optional[dict] = None) -> ValidationFailed:
    d = {"loc": loc, "msg": msg}
    if details_extra:
        d.update(details_extra)
    return ValidationFailed(msg, code=code, details=[d])


def clean_title(value, loc: list) -> dict:
    if not isinstance(value, dict):
        raise _invalid("title must be an object {en, ky, ru}", "validation_failed", loc)
    out = {}
    for k, v in value.items():
        if k not in SUPPORTED_LANGUAGES or not isinstance(v, str):
            raise _invalid(f"unsupported title key {k!r}", "validation_failed", loc + [k])
        v = " ".join(v.split())
        if len(v) > TEXT_MAX:
            raise _invalid(f"title {k!r} exceeds {TEXT_MAX} characters", "validation_failed", loc + [k])
        if v:
            out[k] = v
    if not out:
        raise _invalid("at least one non-empty title is required", "validation_failed", loc)
    return out


def clean_aliases(value, loc: list) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise _invalid("aliases must be a list of strings", "validation_failed", loc)
    out: list[str] = []
    seen: set[str] = set()
    for i, a in enumerate(value):
        if not isinstance(a, str):
            raise _invalid("aliases must be strings", "validation_failed", loc + [i])
        a = " ".join(a.split())
        if len(a) > TEXT_MAX:
            raise _invalid(f"alias exceeds {TEXT_MAX} characters", "validation_failed", loc + [i])
        if a and norm(a) not in seen:
            seen.add(norm(a))
            out.append(a)
    if len(out) > ALIASES_MAX:
        raise _invalid(f"at most {ALIASES_MAX} aliases", E_LIMIT_REACHED, loc)
    return out


def clean_key(value, loc: list) -> str:
    if not isinstance(value, str) or not KEY_RE.match(value):
        raise _invalid("key: lower-case letters, digits, '_', '.', '-' (max 64)", "validation_failed", loc)
    return value


def clean_position(value, loc: list) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100_000:
        raise _invalid("position must be an integer 0..100000", "validation_failed", loc)
    return value


def get_profile(key: str) -> ExamProfile:
    profile = profile_registry.get(key)
    if profile is None:
        raise NotFound("Unknown exam profile", code=E_PROFILE_NOT_FOUND)
    return profile


def _check_part(profile: ExamProfile, part_key, loc: list) -> str:
    if part_key not in profile.part_keys:
        raise _invalid("not a part of this exam profile", E_PART_INVALID, loc, {"parts": list(profile.part_keys)})
    return part_key


def strings_of(key: str, title: dict, aliases: Iterable[str]) -> set[str]:
    """Every matching string of a topic (normalised)."""
    out = {norm(key)} | {norm(v) for v in (title or {}).values()} | {norm(a) for a in (aliases or [])}
    out.discard("")
    return out


# ------------------------------------------------------------------ matching

@dataclass
class TopicMatcher:
    """Normalised string -> topic id of the live topics of one profile (<= 300 rows, loaded once per session)."""
    profile_key: str
    index: dict = field(default_factory=dict)

    def match(self, text: Optional[str]) -> Optional[uuid.UUID]:
        if not text:
            return None
        return self.index.get(norm(text))


_CACHE = "_taxonomy_topic_matchers"


def matcher_for(db: Session, profile: Optional[ExamProfile]) -> Optional[TopicMatcher]:
    """The matcher of a profile (None without one). Cached on the session; topic writes clear it."""
    if profile is None:
        return None
    cache = db.info.setdefault(_CACHE, {})
    m = cache.get(profile.key)
    if m is None:
        m = TopicMatcher(profile.key)
        rows = db.execute(select(TaxonomyTopic.id, TaxonomyTopic.key, TaxonomyTopic.title, TaxonomyTopic.aliases)
                          .where(TaxonomyTopic.profile_key == profile.key, TaxonomyTopic.archived_at.is_(None))
                          .order_by(TaxonomyTopic.position, TaxonomyTopic.id)).all()
        for tid, key, title, aliases in rows:
            for s in strings_of(key, title, aliases):
                m.index.setdefault(s, tid)  # first by position wins (writes keep strings unique anyway)
        cache[profile.key] = m
    return m


def clear_matchers(db: Session) -> None:
    db.info.pop(_CACHE, None)


def matcher_for_course(db: Session, course) -> Optional[TopicMatcher]:
    from app.lms.taxonomy.resolver import profile_for

    return matcher_for(db, profile_for(db, course))


def link_topic(db: Session, course, q, matcher: Optional[TopicMatcher] = None) -> None:
    """Set `q.topic_id` from `q.topic` in a course with an exam profile; a course without one leaves it as it is
    (null: such a course never links). Call after every write of `q.topic`."""
    m = matcher if matcher is not None else matcher_for_course(db, course)
    if m is None:
        return
    tid = m.match(q.topic)
    if q.topic_id != tid:
        q.topic_id = tid


# ------------------------------------------------------------------ read

def can_read(db: Session, user, profile: ExamProfile) -> bool:
    """Platform admins, and teachers / assistants (active) of a course resolving to the profile."""
    if user.is_platform_admin:
        return True
    from app.lms.courses.models import Course
    from app.lms.enrollments.models import Enrollment
    from app.lms.templates import registry

    keys = [t.key for t in registry.all() if t.profile is not None and t.profile.key == profile.key]
    if not keys:
        return False
    exam_ids = select(Course.id).where(Course.template_key.in_(keys))
    stmt = (select(Enrollment.id).join(Course, Course.id == Enrollment.course_id)
            .where(Enrollment.user_id == user.id, Enrollment.role.in_(STAFF_ROLES), Enrollment.state == "active",
                   Course.deleted_at.is_(None),
                   or_(Course.template_key.in_(keys),
                       Course.template_key.is_(None) & Course.exam_course_id.in_(exam_ids)))
            .limit(1))
    return db.execute(stmt).first() is not None


def assert_can_read(db: Session, user, profile: ExamProfile) -> None:
    if not can_read(db, user, profile):
        raise Forbidden("Only the staff of an exam course read its topics", code="forbidden")


def list_topics(db: Session, profile: ExamProfile, *, part: Optional[str], include_archived: bool,
                cursor: Optional[str], limit: Optional[int]) -> Page:
    stmt = select(TaxonomyTopic).where(TaxonomyTopic.profile_key == profile.key)
    if part is not None:
        stmt = stmt.where(TaxonomyTopic.part_key == _check_part(profile, part, ["query", "part"]))
    if not include_archived:
        stmt = stmt.where(TaxonomyTopic.archived_at.is_(None))
    return paginate(stmt, db, sort_col=TaxonomyTopic.position, id_col=TaxonomyTopic.id, cursor=cursor, limit=limit,
                    descending=False)


def load_topic(db: Session, profile: ExamProfile, topic_id: uuid.UUID, *, lock: bool = False) -> TaxonomyTopic:
    stmt = select(TaxonomyTopic).where(TaxonomyTopic.id == topic_id, TaxonomyTopic.profile_key == profile.key)
    if lock:
        stmt = stmt.with_for_update()
    t = db.execute(stmt).scalar_one_or_none()
    if t is None:
        raise NotFound("Topic not found", code=E_TOPIC_NOT_FOUND)
    return t


# ------------------------------------------------------------------ admin writes

def _live_index(db: Session, profile: ExamProfile, *, exclude: Iterable[uuid.UUID] = ()) -> dict[str, str]:
    """Normalised string -> key of the live topics of the profile (minus `exclude`)."""
    skip = set(exclude)
    out: dict[str, str] = {}
    for tid, key, title, aliases in db.execute(
            select(TaxonomyTopic.id, TaxonomyTopic.key, TaxonomyTopic.title, TaxonomyTopic.aliases)
            .where(TaxonomyTopic.profile_key == profile.key, TaxonomyTopic.archived_at.is_(None))):
        if tid in skip:
            continue
        for s in strings_of(key, title, aliases):
            out.setdefault(s, key)
    return out


def _check_strings(index: dict[str, str], key: str, title: dict, aliases: list[str]) -> None:
    for s in sorted(strings_of(key, title, aliases)):
        other = index.get(s)
        if other is not None and other != key:
            raise Conflict("A string of this topic already names another topic", code=E_TOPIC_ALIAS_CONFLICT,
                           details={"text": s, "topic_key": other})


def _lock_profile(db: Session, profile: ExamProfile) -> None:
    """Serialise topic writes of one profile (PostgreSQL: a transaction advisory lock; SQLite: one writer)."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(select(func.pg_advisory_xact_lock(func.hashtext("taxonomy_topics:" + profile.key))))


def _count(db: Session, profile: ExamProfile) -> int:
    return int(db.scalar(select(func.count()).select_from(TaxonomyTopic)
                         .where(TaxonomyTopic.profile_key == profile.key)) or 0)


def _next_position(db: Session, profile: ExamProfile) -> int:
    return int(db.scalar(select(func.max(TaxonomyTopic.position))
                         .where(TaxonomyTopic.profile_key == profile.key)) or 0) + 1


def create_topic(db: Session, profile: ExamProfile, data: dict) -> TaxonomyTopic:
    key = clean_key(data.get("key"), ["body", "key"])
    part = _check_part(profile, data.get("part_key"), ["body", "part_key"])
    title = clean_title(data.get("title"), ["body", "title"])
    aliases = clean_aliases(data.get("aliases"), ["body", "aliases"])
    _lock_profile(db, profile)
    if db.scalar(select(TaxonomyTopic.id).where(TaxonomyTopic.profile_key == profile.key,
                                                TaxonomyTopic.key == key)) is not None:
        raise Conflict("A topic with this key exists", code=E_TOPIC_KEY_TAKEN, details={"key": key})
    if _count(db, profile) >= TOPICS_PER_PROFILE_MAX:
        raise _invalid("Too many topics", E_LIMIT_REACHED, ["body"], {"max": TOPICS_PER_PROFILE_MAX})
    _check_strings(_live_index(db, profile), key, title, aliases)
    position = data.get("position")
    t = TaxonomyTopic(profile_key=profile.key, part_key=part, key=key, title=title, aliases=aliases,
                      position=clean_position(position, ["body", "position"]) if position is not None
                      else _next_position(db, profile))
    db.add(t)
    db.flush()
    clear_matchers(db)
    return t


def update_topic(db: Session, profile: ExamProfile, topic_id: uuid.UUID, data: dict) -> tuple[TaxonomyTopic, list]:
    """PATCH: `part_key`, `title`, `aliases`, `position`, `archived` (false restores). The key never changes."""
    _lock_profile(db, profile)
    t = load_topic(db, profile, topic_id, lock=True)
    new = {}
    if "part_key" in data:
        new["part_key"] = _check_part(profile, data["part_key"], ["body", "part_key"])
    if "title" in data:
        new["title"] = clean_title(data["title"], ["body", "title"])
    if "aliases" in data:
        new["aliases"] = clean_aliases(data["aliases"], ["body", "aliases"])
    if "position" in data and data["position"] is not None:
        new["position"] = clean_position(data["position"], ["body", "position"])
    if "archived" in data and not isinstance(data["archived"], bool):
        raise _invalid("archived must be true or false", "validation_failed", ["body", "archived"])
    changed = [k for k, v in new.items() if getattr(t, k) != v]
    restore = data.get("archived") is False and t.archived_at is not None
    archive = data.get("archived") is True and t.archived_at is None
    live_after = not archive and (t.archived_at is None or restore)
    if live_after and (restore or {"title", "aliases"} & set(changed)):
        _check_strings(_live_index(db, profile, exclude=[t.id]), t.key, new.get("title", t.title),
                       new.get("aliases", t.aliases))
    for k in changed:
        setattr(t, k, new[k])
    if restore:
        t.archived_at = None
        changed.append("archived")
    elif archive:
        t.archived_at = utcnow()
        changed.append("archived")
    if changed:
        db.flush()
        clear_matchers(db)
    return t, changed


def archive_topic(db: Session, profile: ExamProfile, topic_id: uuid.UUID) -> tuple[TaxonomyTopic, bool]:
    """Archive (idempotent): the topic leaves lists and matching; module links and question ids stay."""
    t = load_topic(db, profile, topic_id, lock=True)
    if t.archived_at is not None:
        return t, False
    t.archived_at = utcnow()
    db.flush()
    clear_matchers(db)
    return t, True


@dataclass
class ImportResult:
    created: list = field(default_factory=list)
    updated: list = field(default_factory=list)
    unchanged: int = 0


def _import_items(profile: ExamProfile, payload: dict) -> list[dict]:
    """The rows of an import file: `{"parts": {part: [topic, ...]}}` (the studio's draft) or `{"topics": [...]}`.
    A topic is `{key | id, title, aliases?, part_key?}`; other fields (weight, courses, ...) are ignored until D1."""
    if not isinstance(payload, dict):
        raise _invalid("The import file must be a JSON object", "validation_failed", ["body"])
    other = payload.get("profile")
    if other is not None and other != profile.key:
        raise _invalid("The file is for another exam profile", E_PROFILE_MISMATCH, ["body", "profile"])
    rows: list[dict] = []
    parts = payload.get("parts")
    if isinstance(parts, dict):
        for part, items in parts.items():
            if not isinstance(items, list):
                raise _invalid("parts.<part> must be a list", "validation_failed", ["body", "parts", part])
            for i, it in enumerate(items):
                if not isinstance(it, dict):
                    raise _invalid("a topic must be an object", "validation_failed", ["body", "parts", part, i])
                rows.append({**it, "part_key": it.get("part_key", part), "_loc": ["body", "parts", part, i]})
    topics = payload.get("topics")
    if isinstance(topics, list):
        for i, it in enumerate(topics):
            if not isinstance(it, dict):
                raise _invalid("a topic must be an object", "validation_failed", ["body", "topics", i])
            rows.append({**it, "_loc": ["body", "topics", i]})
    if not rows:
        raise _invalid("The file holds no topics (`parts` or `topics`)", "validation_failed", ["body"])
    return rows


def import_topics(db: Session, profile: ExamProfile, payload: dict, *, dry_run: bool) -> ImportResult:
    """Upsert by key, in file order (positions 1..n follow the file); topics missing from the file are kept. All rows
    are validated, and the strings checked across the final list, before anything is written."""
    rows = _import_items(profile, payload)
    clean: list[tuple[str, str, dict, list]] = []
    keys: set[str] = set()
    for r in rows:
        loc = r["_loc"]
        key = clean_key(r.get("key", r.get("id")), loc + ["key"])
        if key in keys:
            raise _invalid("duplicate key in the file", E_TOPIC_KEY_TAKEN, loc + ["key"])
        keys.add(key)
        clean.append((key, _check_part(profile, r.get("part_key"), loc + ["part_key"]),
                      clean_title(r.get("title"), loc + ["title"]), clean_aliases(r.get("aliases"), loc + ["aliases"])))
    _lock_profile(db, profile)
    existing = {t.key: t for t in db.execute(select(TaxonomyTopic).where(TaxonomyTopic.profile_key == profile.key))
                .scalars()}
    new_keys = [k for k, *_ in clean if k not in existing]
    if len(existing) + len(new_keys) > TOPICS_PER_PROFILE_MAX:
        raise _invalid("Too many topics", E_LIMIT_REACHED, ["body"], {"max": TOPICS_PER_PROFILE_MAX})
    # strings across the final live list: the file's rows replace their stored rows
    index: dict[str, str] = {}
    for t in existing.values():
        if t.archived_at is None and t.key not in keys:
            for s in strings_of(t.key, t.title, t.aliases):
                index.setdefault(s, t.key)
    for key, _part, title, aliases in clean:
        _check_strings(index, key, title, aliases)
        for s in strings_of(key, title, aliases):
            index.setdefault(s, key)
    out = ImportResult()
    for pos, (key, part, title, aliases) in enumerate(clean, start=1):
        t = existing.get(key)
        if t is None:
            out.created.append(key)
            if not dry_run:
                db.add(TaxonomyTopic(profile_key=profile.key, part_key=part, key=key, title=title, aliases=aliases,
                                     position=pos))
            continue
        if (t.part_key, t.title, list(t.aliases or []), t.position) == (part, title, aliases, pos):
            out.unchanged += 1
            continue
        out.updated.append(key)
        if not dry_run:
            t.part_key, t.title, t.aliases, t.position = part, title, aliases, pos
    if not dry_run:
        db.flush()
        clear_matchers(db)
    return out


# ------------------------------------------------------------------ module links

def module_topic_ids(db: Session, module_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, list[uuid.UUID]]:
    """{module id: [topic id, ...]} in topic list order (one query)."""
    ids = list(module_ids)
    out: dict[uuid.UUID, list[uuid.UUID]] = {}
    if not ids:
        return out
    for mid, tid in db.execute(select(ModuleTopic.module_id, ModuleTopic.topic_id)
                               .join(TaxonomyTopic, TaxonomyTopic.id == ModuleTopic.topic_id)
                               .where(ModuleTopic.module_id.in_(ids))
                               .order_by(ModuleTopic.module_id, TaxonomyTopic.position, TaxonomyTopic.id)):
        out.setdefault(mid, []).append(tid)
    return out


def _topic_invalid(msg: str, extra: Optional[dict] = None) -> ValidationFailed:
    return _invalid(msg, E_TOPIC_INVALID, ["body", "topic_ids"], extra)


def check_module_topics(db: Session, course, topic_ids: Optional[list], *,
                        current: Iterable[uuid.UUID] = ()) -> list[uuid.UUID]:
    """The validated list (deduplicated, order kept): <= 10 topics of the course's profile, live unless already
    linked. A course without a profile accepts only an empty list (422 `topic_invalid`)."""
    from app.lms.taxonomy.resolver import profile_for

    wanted = list(dict.fromkeys(topic_ids or []))
    if not wanted:
        return []
    if len(wanted) > TOPICS_PER_MODULE_MAX:
        raise _topic_invalid(f"At most {TOPICS_PER_MODULE_MAX} topics per module", {"max": TOPICS_PER_MODULE_MAX})
    profile = profile_for(db, course)
    if profile is None:
        raise _topic_invalid("Topics are not available in this course")
    linked = set(current)
    rows = {tid: (pk, arch) for tid, pk, arch in db.execute(
        select(TaxonomyTopic.id, TaxonomyTopic.profile_key, TaxonomyTopic.archived_at)
        .where(TaxonomyTopic.id.in_(wanted)))}
    for tid in wanted:
        r = rows.get(tid)
        if r is None or r[0] != profile.key or (r[1] is not None and tid not in linked):
            raise _topic_invalid("Unknown, archived or other-exam topic", {"topic_id": str(tid)})
    return wanted


def set_module_topics(db: Session, module_id: uuid.UUID, topic_ids: list[uuid.UUID]) -> bool:
    """Replace the module's links with `topic_ids` (validated by `check_module_topics`). True when they changed."""
    current = set(db.execute(select(ModuleTopic.topic_id).where(ModuleTopic.module_id == module_id)).scalars())
    want = set(topic_ids)
    if current == want:
        return False
    gone = current - want
    if gone:
        db.execute(delete(ModuleTopic).where(ModuleTopic.module_id == module_id, ModuleTopic.topic_id.in_(gone)))
    for tid in topic_ids:
        if tid not in current:
            db.add(ModuleTopic(module_id=module_id, topic_id=tid))
    db.flush()
    return True


def current_module_topics(db: Session, module_id: uuid.UUID) -> list[uuid.UUID]:
    return list(db.execute(select(ModuleTopic.topic_id).where(ModuleTopic.module_id == module_id)).scalars())


__all__ = [
    "TopicMatcher", "matcher_for", "matcher_for_course", "link_topic", "norm", "get_profile", "can_read",
    "assert_can_read", "list_topics", "create_topic", "update_topic", "archive_topic", "import_topics",
    "module_topic_ids", "check_module_topics", "set_module_topics", "current_module_topics",
]
