"""Topics of an exam profile (docs/phases/COURSE_GENERALITY_AUDIT.md 4.3-4.4, slice G2).

- Admin writes (`/admin/taxonomy/{profile}/topics`, platform admin, audited by the router): create, patch, archive,
  import of the approved list (JSON, upsert by key). Topics are never deleted.
- Staff read (`GET /taxonomy/{profile}/topics`): platform admins and the teachers and assistants of a course that
  resolves to the profile (an ORT course or a lesson course linked to it).
- Matching (`TopicMatcher`, `link_topic`): a question's free-text `topic` names a topic when, case-folded, with runs
  of whitespace collapsed and «ё» read as «е» (D1), it equals the topic's key, a title value or an alias. Exact only,
  no fuzzy matching.
  One string names at most one live topic of a profile (writes refuse a clash: 409 `topic_alias_conflict`).
- Module and lesson links (`check_links`, `set_links`, `links_of`): <= 10 live topics of the course's profile, each
  with a role `primary` | `secondary` (D1; 422 `topic_invalid`); an archived topic already linked may stay linked
  (archive keeps references). Lesson links sit on page items only (`module_item_topics`). G2's `topic_ids` is the
  all-primary shorthand (`check_module_topics`, `set_module_topics`).
- D1 (DIAGNOSTIC_ONBOARDING_DESIGN C.1, C.3): `weight` ({lang: expected items per exam}; `weight_for` reads a missing
  language as 1) and `diag_items` (1..4, default `profile.diagnostic.items_per_topic`) on create / patch / import, and
  the set-based backfill of `bank_questions.topic_id` from the topic text (`backfill`; the admin route, audited)."""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from typing import Iterable, Optional

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.lms.core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from app.lms.core.models import utcnow
from app.lms.core.pagination import Page, paginate
from app.lms.core.types import SUPPORTED_LANGUAGES
from app.lms.taxonomy import profiles as profile_registry
from app.lms.taxonomy.base import ExamProfile
from app.lms.taxonomy.models import ROLES, ModuleItemTopic, ModuleTopic, TaxonomyTopic

TOPICS_PER_PROFILE_MAX = 300
TOPICS_PER_MODULE_MAX = 10
ALIASES_MAX = 50
TEXT_MAX = 200
DIAG_ITEMS_MIN, DIAG_ITEMS_MAX = 1, 4   # owner 2026-12-07: 1..4 diagnostic items per topic
WEIGHT_MAX = 1000                       # expected items of one topic per exam
KEY_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")

E_PROFILE_NOT_FOUND = "profile_not_found"      # 404
E_TOPIC_NOT_FOUND = "topic_not_found"          # 404
E_PART_INVALID = "part_invalid"                # 422: not a part of the profile
E_TOPIC_KEY_TAKEN = "topic_key_taken"          # 409
E_TOPIC_ALIAS_CONFLICT = "topic_alias_conflict"  # 409: a string already names another live topic
E_TOPIC_INVALID = "topic_invalid"              # 422: module topic_ids
E_LIMIT_REACHED = "limit_reached"              # 422
E_PROFILE_MISMATCH = "profile_mismatch"        # 422: an import file of another profile
E_ITEM_KIND_INVALID = "item_kind_invalid"      # 422 (D1): lesson topics on an item that is not a page
STAFF_ROLES = ("teacher", "assistant")


# ------------------------------------------------------------------ normalisation and validation

def norm(text: Optional[str]) -> str:
    """The matching form of a string: whitespace runs collapsed, case-folded, «ё» read as «е» (D1)."""
    return " ".join(str(text or "").split()).casefold().replace("ё", "е")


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


def clean_weight(value, loc: list) -> dict:
    """`{lang: number}`: expected items of the topic per exam in that language (D1); platform languages only."""
    if not isinstance(value, dict):
        raise _invalid("weight must be an object {ru: number, ky: number}", "validation_failed", loc)
    out = {}
    for k, v in value.items():
        if k not in SUPPORTED_LANGUAGES:
            raise _invalid(f"unsupported weight language {k!r}", "validation_failed", loc + [k])
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= WEIGHT_MAX:
            raise _invalid(f"weight must be a number 0..{WEIGHT_MAX}", "validation_failed", loc + [k])
        out[k] = round(float(v), 3)
    return out


def clean_diag_items(value, loc: list) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not DIAG_ITEMS_MIN <= value <= DIAG_ITEMS_MAX:
        raise _invalid(f"diag_items must be an integer {DIAG_ITEMS_MIN}..{DIAG_ITEMS_MAX}", "validation_failed", loc)
    return value


def default_diag_items(profile: ExamProfile) -> int:
    spec = profile.diagnostic
    return spec.items_per_topic if spec is not None else 2


def weight_for(weight: Optional[dict], language: Optional[str]) -> float:
    """The topic's weight in an exam language (the exam course's language); a missing language counts 1 (C.1)."""
    v = (weight or {}).get(language) if language else None
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 1.0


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
    weight = clean_weight(data["weight"], ["body", "weight"]) if data.get("weight") is not None else {}
    diag_items = (clean_diag_items(data["diag_items"], ["body", "diag_items"]) if data.get("diag_items") is not None
                  else default_diag_items(profile))
    _lock_profile(db, profile)
    if db.scalar(select(TaxonomyTopic.id).where(TaxonomyTopic.profile_key == profile.key,
                                                TaxonomyTopic.key == key)) is not None:
        raise Conflict("A topic with this key exists", code=E_TOPIC_KEY_TAKEN, details={"key": key})
    if _count(db, profile) >= TOPICS_PER_PROFILE_MAX:
        raise _invalid("Too many topics", E_LIMIT_REACHED, ["body"], {"max": TOPICS_PER_PROFILE_MAX})
    _check_strings(_live_index(db, profile), key, title, aliases)
    position = data.get("position")
    t = TaxonomyTopic(profile_key=profile.key, part_key=part, key=key, title=title, aliases=aliases,
                      weight=weight, diag_items=diag_items, position=clean_position(position, ["body", "position"]) if position is not None
                      else _next_position(db, profile))
    db.add(t)
    db.flush()
    clear_matchers(db)
    return t


def update_topic(db: Session, profile: ExamProfile, topic_id: uuid.UUID, data: dict) -> tuple[TaxonomyTopic, list]:
    """PATCH: `part_key`, `title`, `aliases`, `position`, `weight` (replaces the object; null clears), `diag_items`
    (D1), `archived` (false restores). The key never changes."""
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
    if "weight" in data:
        new["weight"] = clean_weight(data["weight"], ["body", "weight"]) if data["weight"] is not None else {}
    if "diag_items" in data and data["diag_items"] is not None:
        new["diag_items"] = clean_diag_items(data["diag_items"], ["body", "diag_items"])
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
    A topic is `{key | id, title, aliases?, part_key?, weight?, diag_items?}`; other fields (courses, ...) are
    ignored."""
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
    """Upsert by key, in file order (positions 1..n follow the file); topics missing from the file are kept. A row
    without `weight` / `diag_items` keeps the stored values (a new topic: `{}` / the profile default). All rows are
    validated, and the strings checked across the final list, before anything is written."""
    rows = _import_items(profile, payload)
    clean: list[tuple[str, str, dict, list]] = []
    extra: dict[str, dict] = {}  # D1: key -> the weight / diag_items the row carries
    keys: set[str] = set()
    for r in rows:
        loc = r["_loc"]
        key = clean_key(r.get("key", r.get("id")), loc + ["key"])
        if key in keys:
            raise _invalid("duplicate key in the file", E_TOPIC_KEY_TAKEN, loc + ["key"])
        keys.add(key)
        clean.append((key, _check_part(profile, r.get("part_key"), loc + ["part_key"]),
                      clean_title(r.get("title"), loc + ["title"]), clean_aliases(r.get("aliases"), loc + ["aliases"])))
        extra[key] = {}
        if r.get("weight") is not None:
            extra[key]["weight"] = clean_weight(r["weight"], loc + ["weight"])
        if r.get("diag_items") is not None:
            extra[key]["diag_items"] = clean_diag_items(r["diag_items"], loc + ["diag_items"])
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
        x = extra[key]
        if t is None:
            out.created.append(key)
            if not dry_run:
                db.add(TaxonomyTopic(profile_key=profile.key, part_key=part, key=key, title=title, aliases=aliases,
                                     position=pos, weight=x.get("weight", {}),
                                     diag_items=x.get("diag_items", default_diag_items(profile))))
            continue
        weight = x.get("weight", dict(t.weight or {}))
        diag_items = x.get("diag_items", t.diag_items)
        if ((t.part_key, t.title, list(t.aliases or []), t.position, dict(t.weight or {}), t.diag_items)
                == (part, title, aliases, pos, weight, diag_items)):
            out.unchanged += 1
            continue
        out.updated.append(key)
        if not dry_run:
            t.part_key, t.title, t.aliases, t.position = part, title, aliases, pos
            t.weight, t.diag_items = weight, diag_items
    if not dry_run:
        db.flush()
        clear_matchers(db)
    return out


# ------------------------------------------------------------------ module and lesson links (G2; D1 roles)

# (link model, owner column): a module's topics and a lesson's (page item's) topics
MODULE_LINKS = (ModuleTopic, ModuleTopic.module_id)
ITEM_LINKS = (ModuleItemTopic, ModuleItemTopic.item_id)


def links_of(db: Session, links, owner_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, list[tuple[uuid.UUID, str]]]:
    """{owner id: [(topic id, role), ...]} in topic list order (one query)."""
    model, owner = links
    ids = list(owner_ids)
    out: dict[uuid.UUID, list[tuple[uuid.UUID, str]]] = {}
    if not ids:
        return out
    for oid, tid, role in db.execute(select(owner, model.topic_id, model.role)
                                     .join(TaxonomyTopic, TaxonomyTopic.id == model.topic_id)
                                     .where(owner.in_(ids))
                                     .order_by(owner, TaxonomyTopic.position, TaxonomyTopic.id)):
        out.setdefault(oid, []).append((tid, role))
    return out


def module_topic_ids(db: Session, module_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, list[uuid.UUID]]:
    """{module id: [topic id, ...]} in topic list order, every role (one query)."""
    return {mid: [tid for tid, _ in rows] for mid, rows in links_of(db, MODULE_LINKS, module_ids).items()}


def current_links(db: Session, links, owner_id: uuid.UUID) -> dict[uuid.UUID, str]:
    model, owner = links
    return dict(db.execute(select(model.topic_id, model.role).where(owner == owner_id)).all())


def _topic_invalid(msg: str, extra: Optional[dict] = None, field_name: str = "topic_ids") -> ValidationFailed:
    return _invalid(msg, E_TOPIC_INVALID, ["body", field_name], extra)


def check_links(db: Session, course, links: Optional[list], *, current: Iterable[uuid.UUID] = (),
                field_name: str = "topics") -> list[tuple[uuid.UUID, str]]:
    """The validated `[(topic id, role)]` (deduplicated, order kept): <= 10 topics of the course's profile, live
    unless already linked, role `primary` | `secondary`; one topic twice with two roles is refused. A course without
    a profile accepts only an empty list. Every refusal is 422 `topic_invalid`."""
    from app.lms.taxonomy.resolver import profile_for

    wanted: dict[uuid.UUID, str] = {}
    for tid, role in links or []:
        if role not in ROLES:
            raise _topic_invalid("role must be primary or secondary", {"topic_id": str(tid), "role": str(role)[:20]},
                                 field_name)
        if wanted.get(tid, role) != role:
            raise _topic_invalid("A topic is listed twice with two roles", {"topic_id": str(tid)}, field_name)
        wanted[tid] = role
    if not wanted:
        return []
    if len(wanted) > TOPICS_PER_MODULE_MAX:
        raise _topic_invalid(f"At most {TOPICS_PER_MODULE_MAX} topics", {"max": TOPICS_PER_MODULE_MAX}, field_name)
    profile = profile_for(db, course)
    if profile is None:
        raise _topic_invalid("Topics are not available in this course", None, field_name)
    linked = set(current)
    rows = {tid: (pk, arch) for tid, pk, arch in db.execute(
        select(TaxonomyTopic.id, TaxonomyTopic.profile_key, TaxonomyTopic.archived_at)
        .where(TaxonomyTopic.id.in_(list(wanted))))}
    for tid in wanted:
        r = rows.get(tid)
        if r is None or r[0] != profile.key or (r[1] is not None and tid not in linked):
            raise _topic_invalid("Unknown, archived or other-exam topic", {"topic_id": str(tid)}, field_name)
    return list(wanted.items())


def set_links(db: Session, links, owner_id: uuid.UUID, wanted: list[tuple[uuid.UUID, str]]) -> bool:
    """Replace the owner's links with `wanted` (validated by `check_links`), roles included. True when they changed."""
    model, owner = links
    current = current_links(db, links, owner_id)
    want = dict(wanted)
    if current == want:
        return False
    gone = set(current) - set(want)
    if gone:
        db.execute(delete(model).where(owner == owner_id, model.topic_id.in_(gone)))
    for tid, role in wanted:
        if tid not in current:
            db.add(model(**{owner.key: owner_id, "topic_id": tid, "role": role}))
        elif current[tid] != role:
            db.execute(update(model).where(owner == owner_id, model.topic_id == tid).values(role=role))
    db.flush()
    return True


def check_module_topics(db: Session, course, topic_ids: Optional[list], *,
                        current: Iterable[uuid.UUID] = ()) -> list[uuid.UUID]:
    """G2's `topic_ids` (the all-primary shorthand): the validated ids."""
    return [tid for tid, _ in check_links(db, course, [(t, "primary") for t in topic_ids or []], current=current,
                                          field_name="topic_ids")]


def set_module_topics(db: Session, module_id: uuid.UUID, topic_ids: list) -> bool:
    """Replace the module's links: `topic_ids` = ids (all primary) or `(id, role)` pairs."""
    wanted = [t if isinstance(t, tuple) else (t, "primary") for t in topic_ids]
    return set_links(db, MODULE_LINKS, module_id, wanted)


def current_module_topics(db: Session, module_id: uuid.UUID) -> list[uuid.UUID]:
    return list(current_links(db, MODULE_LINKS, module_id))


# ------------------------------------------------------------------ backfill of bank_questions.topic_id (D1)

BACKFILL_UNMATCHED_MAX = 100   # unmatched strings listed (by count); the totals count all of them
BACKFILL_TEXTS_PER_UPDATE = 500


def profile_courses(db: Session, profile: ExamProfile) -> list[tuple[uuid.UUID, str]]:
    """[(course id, 'exam' | 'lesson')]: the live courses resolving to `profile` (its template courses, then the lesson
    courses linked to them). A teacher course is never among them."""
    from app.lms.courses.models import Course
    from app.lms.templates import registry

    keys = [t.key for t in registry.all() if t.profile is not None and t.profile.key == profile.key]
    if not keys:
        return []
    exams = list(db.execute(select(Course.id).where(Course.template_key.in_(keys), Course.deleted_at.is_(None))
                            .order_by(Course.created_at, Course.id)).scalars())
    lessons = list(db.execute(select(Course.id).where(Course.template_key.is_(None), Course.exam_course_id.in_(exams),
                                                      Course.deleted_at.is_(None))
                              .order_by(Course.created_at, Course.id)).scalars()) if exams else []
    return [(c, "exam") for c in exams] + [(c, "lesson") for c in lessons]


def backfill(db: Session, profile: ExamProfile, *, dry_run: bool) -> dict:
    """Set `bank_questions.topic_id` from the free text `topic` (the import's matching: key, title or alias;
    case-folded, «ё» = «е») for the live questions of the profile's courses. Set-based: one grouped read, then one
    UPDATE per target topic over the matching texts (batched by `BACKFILL_TEXTS_PER_UPDATE`). Never clears a link and
    never touches a question whose link is already right, so a second run changes nothing. Unmatched texts are
    reported with their counts. The caller commits (or rolls back a dry run)."""
    from app.lms.content.models import BankQuestion, QuestionBank

    courses = profile_courses(db, profile)
    kinds = dict(courses)
    per_course = {cid: {"course_id": str(cid), "kind": kind, "questions": 0, "with_topic": 0, "matched": 0,
                        "unmatched": 0, "already_linked": 0, "changed": 0} for cid, kind in courses}
    matcher = matcher_for(db, profile)
    unmatched: dict[str, int] = {}
    changes: dict[uuid.UUID, set[str]] = {}
    if courses:
        rows = db.execute(select(QuestionBank.course_id, BankQuestion.topic, BankQuestion.topic_id, func.count())
                          .join(QuestionBank, QuestionBank.id == BankQuestion.bank_id)
                          .where(QuestionBank.course_id.in_(list(kinds)), BankQuestion.deleted_at.is_(None))
                          .group_by(QuestionBank.course_id, BankQuestion.topic, BankQuestion.topic_id)).all()
    else:
        rows = []
    for cid, text, tid, n in rows:
        c = per_course[cid]
        c["questions"] += n
        if tid is not None:
            c["already_linked"] += n
        if not text or not text.strip():
            continue
        c["with_topic"] += n
        target = matcher.match(text)
        if target is None:
            c["unmatched"] += n
            unmatched[text] = unmatched.get(text, 0) + n
            continue
        c["matched"] += n
        if tid != target:
            c["changed"] += n
            changes.setdefault(target, set()).add(text)
    if not dry_run and changes:
        banks = select(QuestionBank.id).where(QuestionBank.course_id.in_(list(kinds))).scalar_subquery()
        for target, texts in changes.items():
            ordered = sorted(texts)
            for i in range(0, len(ordered), BACKFILL_TEXTS_PER_UPDATE):
                chunk = ordered[i:i + BACKFILL_TEXTS_PER_UPDATE]
                db.execute(update(BankQuestion)
                           .where(BankQuestion.bank_id.in_(banks), BankQuestion.deleted_at.is_(None),
                                  BankQuestion.topic.in_(chunk),
                                  or_(BankQuestion.topic_id.is_(None), BankQuestion.topic_id != target))
                           .values(topic_id=target).execution_options(synchronize_session=False))
        db.flush()
    keys = ("questions", "with_topic", "matched", "unmatched", "already_linked", "changed")
    totals = {k: sum(c[k] for c in per_course.values()) for k in keys}
    top = sorted(unmatched.items(), key=lambda kv: (-kv[1], kv[0]))[:BACKFILL_UNMATCHED_MAX]
    return {"profile": profile.key, "dry_run": dry_run, "totals": totals, "courses": list(per_course.values()),
            "unmatched_texts": [{"text": t, "questions": n} for t, n in top],
            "unmatched_texts_total": len(unmatched)}


__all__ = [
    "TopicMatcher", "matcher_for", "matcher_for_course", "link_topic", "norm", "get_profile", "can_read",
    "assert_can_read", "list_topics", "create_topic", "update_topic", "archive_topic", "import_topics",
    "module_topic_ids", "check_module_topics", "set_module_topics", "current_module_topics",
    "MODULE_LINKS", "ITEM_LINKS", "links_of", "current_links", "check_links", "set_links", "weight_for",
    "clean_weight", "clean_diag_items", "profile_courses", "backfill",
]
