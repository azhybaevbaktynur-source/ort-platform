"""Rescore submitted attempts after a key / points fix (R6a, docs/designs/test-rescore.md).

A key fix is a new question version; a publish pins it in a new immutable snapshot. Rescore moves submitted
attempts of compatible older versions to the target version (D1: `attempts.assessment_version_id` and
`attempt_items.question_version_id` are re-pointed; the version the attempt was taken on stays in the grade event
and the audit row) and scores the stored answers with the target plan, through the same writes a fresh submit
takes (`grade_items`, `aggregate`, `upsert_attempt_grades`, `recompute_submission`). Snapshots stay immutable.

Targets (D3, idempotent, no new column): `assessment_id = :aid AND status IN ('graded','needs_review') AND NOT
is_preview AND NOT is_practice AND assessment_version_id <> :to`, restricted to versions whose structure equals the
target's (D2 `compatible`). Manual item scores, submission overrides, excused state and feedback survive (D5).
One `grade_events` row per rescored attempt (`regraded`, reason `rescore`); a diagnostic block writes no grade.

Lock order per chunk (= `grading.manual_score`): attempts FOR NO KEY UPDATE (id order) -> attempt_items FOR UPDATE
-> submissions (upsert, in submission id order) -> attempt_grades -> submissions UPDATE -> grade_events ->
assessment_version_stats. Never locks assessments or courses. Each chunk is one transaction that commits: a crash
leaves the committed chunks done and the rest still targeted; the next run finishes.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from types import SimpleNamespace
from typing import Any, Iterable, Optional

from sqlalchemy import and_, func, select, update
from sqlalchemy.orm import Session

from app.core.authz import A, AuthzContext
from app.core.config import settings
from app.lms.assessments import repository as repo
from app.lms.assessments import schemas as sch
from app.lms.assessments.cache import get_plan
from app.lms.assessments.models import Assessment, AssessmentVersion
from app.lms.attempts.grading import (
    _expire_attempt, _q2, aggregate, correctness_for_points, grade_items, result_json, write_rescored_items,
)
from app.lms.attempts.models import Attempt, AttemptItem
from app.lms.content.models import QuestionVersion
from app.lms.content.types import get_type
from app.lms.core import clock
from app.lms.core.errors import Conflict
from app.lms.courses.models import Course
from app.lms.enrollments.models import not_test_enrollment
from app.lms.grading import submissions as subs
from app.lms.grading.schemes import get_version_data

RESCORE_REASON = "rescore"
AT = Attempt.__table__
IT = AttemptItem.__table__
_CHUNK_IDS = 500


def _uuid(v: Any) -> uuid.UUID:
    return v if isinstance(v, uuid.UUID) else uuid.UUID(str(v))


# ------------------------------------------------------------------ targets and compatibility (D2, D3)

def target_predicate(assessment_id, to_version_id=None):
    """D3: counted, non-preview, non-practice attempts of the assessment not on `to_version_id` (all when None)."""
    cond = [AT.c.assessment_id == assessment_id, AT.c.status.in_(subs.COUNTED), AT.c.is_preview.is_(False),
            AT.c.is_practice.is_(False)]
    if to_version_id is not None:
        cond.append(AT.c.assessment_version_id != to_version_id)
    return and_(*cond)


def _structure(snapshot: dict) -> dict:
    return {
        lang: [(int(s["slot"]), int(s["section_pos"]), str(s["item_id"]), s.get("kind"), s.get("count"),
                s.get("block")) for s in slots]
        for lang, slots in (snapshot.get("slots") or {}).items()
    }


def _sections(snapshot: dict) -> list:
    return [(int(s["pos"]), s.get("key")) for s in snapshot.get("sections") or []]


def compatible(from_snap: dict, to_snap: dict) -> bool:
    """D2: same sections (position, key) and, for every language of `from_snap`, the same ordered list of
    (slot, section_pos, item_id, kind, count, block). Only qv, pv and points may differ."""
    if _sections(from_snap) != _sections(to_snap):
        return False
    a, b = _structure(from_snap), _structure(to_snap)
    return bool(a) and all(lang in b and a[lang] == b[lang] for lang in a)


def _target_counts(db: Session, assessment_id, to_version_id, *, real_only: bool) -> dict:
    """version id -> number of target attempts (test students excluded when `real_only`)."""
    stmt = select(AT.c.assessment_version_id, func.count()).where(target_predicate(assessment_id, to_version_id))
    if real_only:
        stmt = stmt.where(not_test_enrollment(AT.c.enrollment_id))
    return {vid: int(n) for vid, n in db.execute(stmt.group_by(AT.c.assessment_version_id)).all()}


def _versions(db: Session, ids: Iterable) -> dict:
    ids = list(dict.fromkeys(ids))
    out = {}
    for i in range(0, len(ids), _CHUNK_IDS):
        for v in db.execute(select(AssessmentVersion).where(AssessmentVersion.id.in_(ids[i:i + _CHUNK_IDS]))).scalars():
            out[v.id] = v
    return out


# ------------------------------------------------------------------ preview

def _qv_info(db: Session, ids: Iterable) -> dict:
    """qv id -> (question_id, type, data) for the given question versions."""
    ids = list(dict.fromkeys(_uuid(x) for x in ids))
    out = {}
    for i in range(0, len(ids), _CHUNK_IDS):
        for qid, question_id, typ, data in db.execute(
            select(QuestionVersion.id, QuestionVersion.question_id, QuestionVersion.type, QuestionVersion.data)
            .where(QuestionVersion.id.in_(ids[i:i + _CHUNK_IDS]))
        ):
            out[qid] = (question_id, typ, data)
    return out


def _key(info: Optional[tuple]) -> Any:
    if info is None:
        return None
    _qid, typ, data = info
    try:
        return typ, get_type(typ).key_view(data)
    except Exception:  # unknown type or odd data: the whole payload decides
        return typ, data


def _pts(v) -> Decimal:
    return Decimal(str(v)) if v is not None else Decimal("0")


def _changed_items(db: Session, from_snaps: list[dict], to_snap: dict) -> list[sch.RescoreItemOut]:
    """Items whose key (qv differs AND the key fields differ) or points differ in any compatible from-snapshot."""
    pairs = []
    need: set = set()
    for fs in from_snaps:
        for lang, slots in (fs.get("slots") or {}).items():
            for f, t in zip(slots, (to_snap.get("slots") or {}).get(lang) or []):
                pairs.append((f, t))
                if f.get("kind") == "pick":
                    fp = {e["qv"] for e in f.get("pool") or []}
                    tp = {e["qv"] for e in t.get("pool") or []}
                    if fp != tp:
                        need |= fp | tp
                elif f.get("qv") != t.get("qv"):
                    need |= {f["qv"], t["qv"]}
    info = _qv_info(db, need) if need else {}
    out: dict[str, dict] = {}
    for f, t in pairs:
        key_changed = False
        if f.get("kind") == "pick":
            fp = {e["qv"] for e in f.get("pool") or []}
            tp = {e["qv"] for e in t.get("pool") or []}
            if fp != tp:
                by_q = {}
                for q in tp:
                    i = info.get(_uuid(q))
                    if i is not None:
                        by_q[i[0]] = q
                for q in fp - tp:
                    i = info.get(_uuid(q))
                    nq = by_q.get(i[0]) if i is not None else None
                    if nq is not None and _key(i) != _key(info.get(_uuid(nq))):
                        key_changed = True
                        break
        elif f.get("qv") != t.get("qv"):
            key_changed = _key(info.get(_uuid(f["qv"]))) != _key(info.get(_uuid(t["qv"])))
        points_changed = _pts(f.get("points")) != _pts(t.get("points"))
        if not (key_changed or points_changed):
            continue
        row = out.setdefault(str(t["item_id"]), {"item_id": str(t["item_id"]), "section_pos": int(t["section_pos"]),
                                                 "slot": int(t["slot"]), "key_changed": False,
                                                 "points_changed": False})
        row["key_changed"] |= key_changed
        row["points_changed"] |= points_changed
    return [sch.RescoreItemOut(**r) for r in sorted(out.values(), key=lambda r: r["slot"])]


def preview(db: Session, assessment: Assessment, to_snapshot: dict, *, to_version_id=None,
            baseline_version_id=None) -> sch.RescorePreviewOut:
    """What a rescore onto `to_snapshot` would do. Counts exclude test students. `baseline_version_id` (the
    published version at a 409 publish) is also compared for changed items even when none of its attempts is
    submitted yet."""
    counts = _target_counts(db, assessment.id, to_version_id, real_only=True)
    vids = list(counts)
    if baseline_version_id is not None and baseline_version_id not in counts and baseline_version_id != to_version_id:
        vids.append(baseline_version_id)
    versions = _versions(db, vids)
    eligible = structure_changed = 0
    from_snaps, from_rows = [], []
    for vid in vids:
        v = versions.get(vid)
        if v is None:
            continue
        ok = compatible(v.snapshot, to_snapshot)
        n = counts.get(vid, 0)
        if ok:
            eligible += n
            from_snaps.append(v.snapshot)
        else:
            structure_changed += n
        if n:
            from_rows.append(sch.RescoreFromVersionOut(version_id=vid, version_no=v.version_no, attempts=n,
                                                       compatible=ok))
    items = _changed_items(db, from_snaps, to_snapshot) if from_snaps else []
    from_rows.sort(key=lambda r: (r.version_no is None, r.version_no or 0))
    return sch.RescorePreviewOut(
        eligible=eligible, structure_changed=structure_changed,
        key_changes=sum(1 for i in items if i.key_changed), points_changes=sum(1 for i in items if i.points_changed),
        changed_items=items, from_versions=from_rows)


# ------------------------------------------------------------------ one chunk

@dataclass
class ChunkResult:
    scanned: int = 0
    last_id: Any = None
    rescored: list = field(default_factory=list)      # attempt ids moved to the target version
    changed: list = field(default_factory=list)       # ... whose raw score or points possible changed
    skipped: list = field(default_factory=list)       # compatible version, but a pick draw has no target entry
    from_versions: set = field(default_factory=set)


def _pick_maps(plan_to, lang: str) -> dict:
    """slot -> {question_id: qv} of the target's pick pools in `lang`."""
    out = {}
    for s in plan_to.slots.get(lang) or []:
        if s.get("kind") == "pick":
            m = {}
            for e in s.get("pool") or []:
                q = plan_to.qid_of.get(e["qv"])
                if q is not None:
                    m[q] = _uuid(e["qv"])
            out[int(s["slot"])] = m
    return out


def _new_rows(plan_from, plan_to, lang: str, items, pick_maps: dict) -> Optional[list]:
    """Items with the target's question version per slot; None when a slot cannot be mapped."""
    to_slots = {int(s["slot"]): s for s in plan_to.slots.get(lang) or []}
    rows = []
    for it in items:
        s = to_slots.get(int(it.slot))
        if s is None:
            return None
        if s.get("kind") == "pick":
            qid = plan_from.qid_of.get(it.question_version_id)
            nqv = pick_maps.get(int(it.slot), {}).get(qid) if qid is not None else None
            if nqv is None:
                return None
        else:
            nqv = _uuid(s["qv"])
        rows.append(SimpleNamespace(position=it.position, slot=it.slot, question_version_id=nqv,
                                    response=it.response, manual_score=it.manual_score))
    return rows


def _lock_targets(db: Session, assessment_id, to_version_id, version_ids: list, *, limit: int, after):
    stmt = select(AT).where(target_predicate(assessment_id, to_version_id),
                            AT.c.assessment_version_id.in_(version_ids))
    if after is not None:
        stmt = stmt.where(AT.c.id > after)
    # FOR NO KEY UPDATE OF attempts (as manual_score / void): PG re-evaluates the predicate after the lock wait,
    # so an attempt voided or moved meanwhile drops out; FK checks of grade writers (KEY SHARE) still pass.
    return [dict(m) for m in db.execute(stmt.order_by(AT.c.id).limit(limit).with_for_update(key_share=True))
            .mappings()]


def rescore_chunk(db: Session, assessment_id, to_version_id, *, version_ids: list, actor_id: Optional[str],
                  limit: int, after=None, plans: Optional[dict] = None) -> ChunkResult:
    """Rescore up to `limit` target attempts (id > `after`) on `version_ids` in ONE transaction (committed here)."""
    out = ChunkResult()
    rows = _lock_targets(db, assessment_id, to_version_id, version_ids, limit=limit, after=after) if version_ids else []
    if not rows:
        db.rollback()
        return out
    out.scanned, out.last_id = len(rows), rows[-1]["id"]
    now = clock.now()
    plans = plans if plans is not None else {}
    plan_to = get_plan(db, to_version_id)
    picks: dict = {}

    def plan(vid):
        if vid not in plans:
            plans[vid] = get_plan(db, vid)
        return plans[vid]

    # grade-side writes in submission id order (regrade locks submissions in id order: no cycle with it)
    S = subs.S
    sub_of = dict(db.execute(select(S.c.enrollment_id, S.c.id).where(
        S.c.assessment_id == assessment_id, S.c.enrollment_id.in_({r["enrollment_id"] for r in rows}))).all())
    rows.sort(key=lambda r: (sub_of.get(r["enrollment_id"]) is None, sub_of.get(r["enrollment_id"]) or r["id"],
                             r["id"]))
    ctx_cache: dict = {}
    for a in rows:
        aid, lang, from_vid = a["id"], a["language"], a["assessment_version_id"]
        plan_from = plan(from_vid)
        if not compatible(plan_from.snapshot, plan_to.snapshot):
            out.skipped.append(aid)
            continue
        items = db.execute(
            select(IT.c.position, IT.c.slot, IT.c.question_version_id, IT.c.response, IT.c.manual_score)
            .where(IT.c.attempt_id == aid).order_by(IT.c.position).with_for_update()
        ).all()
        if lang not in picks:
            picks[lang] = _pick_maps(plan_to, lang)
        new = _new_rows(plan_from, plan_to, lang, items, picks[lang])
        if new is None:
            out.skipped.append(aid)
            continue
        outcome = grade_items(plan_to, lang, new)
        writes, entries, over = [], [], []
        for g, r in zip(outcome.items, new):
            if r.manual_score is not None:  # D5: manual work is kept; only its label follows the new maximum
                manual = Decimal(r.manual_score)
                corr, eff = correctness_for_points(manual, g.max_points), manual
                if manual > g.max_points:
                    over.append(g.position)
            else:
                corr, eff = g.correctness, g.score
            writes.append((g.position, r.question_version_id, corr, g.score))
            entries.append((g.section_pos, g.max_points, corr, eff))
        sections, raw, possible, pending = aggregate(plan_to, entries)
        write_rescored_items(db, aid, writes)
        old_raw, old_possible = a["raw_score"], a["points_possible"]
        new_raw, new_possible = _q2(raw), _q2(possible)
        db.execute(update(AT).where(AT.c.id == aid).values(
            assessment_version_id=to_version_id, raw_score=new_raw, points_possible=new_possible,
            result=result_json(sections, pending), status="needs_review" if pending else "graded"))
        out.rescored.append(aid)
        out.from_versions.add(from_vid)
        if old_raw is None or _q2(old_raw) != new_raw or _q2(old_possible) != new_possible:
            out.changed.append(aid)
        if a["is_practice"] or a["is_preview"]:
            continue
        key = a["enrollment_id"]
        ctx = ctx_cache.get(key)
        if ctx is None:
            ctx = ctx_cache[key] = subs.load_context(db, assessment_id, a["enrollment_id"])
        if ctx.placement == "diagnostic":  # a diagnostic block writes no grade (audit only)
            continue
        sub = subs.lock_or_create_submission(db, course_id=a["course_id"], assessment_id=assessment_id,
                                             enrollment_id=a["enrollment_id"], user_id=a["user_id"],
                                             kept_policy=ctx.score_policy, now=now)
        attempts = subs.counted_attempts(db, assessment_id, a["enrollment_id"])
        if ctx.grading_scheme_version_id is not None:
            own = next((x for x in attempts if x.id == aid), None)
            if own is not None:
                subs.upsert_attempt_grades(db, get_version_data(db, ctx.grading_scheme_version_id), [own], now)
        else:
            subs.clear_attempt_grades(db, [aid], now)
        fields = {"assessment_version_id": (from_vid, to_version_id),
                  "attempt_raw_score": (old_raw, new_raw), "attempt_points_possible": (old_possible, new_possible)}
        if over:
            fields["manual_over_max"] = (None, over)
        subs.recompute_submission(db, sub, ctx, ctx, attempts, now=now, actor_id=actor_id, reason=RESCORE_REASON,
                                  event="regraded", event_attempt_id=aid, event_fields=fields)
    if out.rescored:
        from app.lms.statistics.models import AssessmentVersionStats

        st = AssessmentVersionStats.__table__
        db.execute(update(st).where(st.c.assessment_version_id.in_(list(out.from_versions | {to_version_id})))
                   .values(computed_at=None, fingerprint=None))
    for aid in out.rescored:
        _expire_attempt(db, aid)
    db.commit()
    return out


# ------------------------------------------------------------------ a run (capped, resumable)

def _real(db: Session, ids: list) -> int:
    """Test students are rescored with the class; the numbers staff read do not count them."""
    n = 0
    for i in range(0, len(ids), _CHUNK_IDS):
        n += int(db.execute(select(func.count()).select_from(AT).where(
            AT.c.id.in_(ids[i:i + _CHUNK_IDS]), not_test_enrollment(AT.c.enrollment_id))).scalar_one())
    return n


def _split_versions(db: Session, assessment_id, to_snapshot: dict, to_version_id) -> tuple[list, list]:
    """(compatible, incompatible) version ids among every target attempt (test students included)."""
    vids = list(_target_counts(db, assessment_id, to_version_id, real_only=False))
    versions = _versions(db, vids)
    ok, bad = [], []
    for vid in vids:
        v = versions.get(vid)
        (ok if v is not None and compatible(v.snapshot, to_snapshot) else bad).append(vid)
    return ok, bad


def run(db: Session, *, assessment_id, course_id, to_version_id, actor_id: Optional[str],
        cap: Optional[int] = None, chunk: Optional[int] = None, trigger: str = "manual") -> sch.RescoreOut:
    """Rescore chunks until nothing is left or `cap` attempts were scanned; then the counts and one audit row
    (when anything was rescored or skipped). `pending` = compatible targets left (call again)."""
    from app.lms.audit import service as audit

    cap = max(0, int(settings.ATTEMPT_RESCORE_MAX if cap is None else cap))
    chunk = max(1, int(settings.ATTEMPT_RESCORE_CHUNK if chunk is None else chunk))
    to_version_id = _uuid(to_version_id)
    plan_to = get_plan(db, to_version_id)
    ok, bad = _split_versions(db, assessment_id, plan_to.snapshot, to_version_id)
    db.rollback()
    done, after = 0, None
    rescored, changed, skipped, froms = [], [], [], set()
    plans: dict = {}
    while ok and done < cap:
        res = rescore_chunk(db, assessment_id, to_version_id, version_ids=ok, actor_id=actor_id,
                            limit=min(chunk, cap - done), after=after, plans=plans)
        if not res.scanned:
            break
        done += res.scanned
        after = res.last_id
        rescored += res.rescored
        changed += res.changed
        skipped += res.skipped
        froms |= res.from_versions
    real_skipped = _real(db, skipped)
    left = _target_counts(db, assessment_id, to_version_id, real_only=True)
    structure_changed = sum(left.get(v, 0) for v in bad) + real_skipped
    pending = max(0, sum(left.get(v, 0) for v in ok) - real_skipped)
    out = sch.RescoreOut(rescored=_real(db, rescored), changed=_real(db, changed),
                         structure_changed=structure_changed, pending=pending, to_version_id=to_version_id)
    if rescored or skipped or structure_changed:
        audit.record(db, actor=SimpleNamespace(id=actor_id), action="assessment.rescore",
                     target_type="assessment", target_id=str(assessment_id),
                     details={"course_id": str(course_id), "to_version_id": str(to_version_id),
                              "from_version_ids": sorted(str(v) for v in froms), "rescored": out.rescored,
                              "changed": out.changed, "structure_changed": out.structure_changed,
                              "pending": out.pending, "trigger": trigger})
        db.commit()
    else:
        db.rollback()
    return out


# ------------------------------------------------------------------ routes

def _published(db: Session, course: Course, assessment_id) -> tuple[Assessment, Optional[AssessmentVersion]]:
    a = repo.load_assessment(db, course.id, assessment_id)
    v = db.get(AssessmentVersion, a.published_version_id) if a.published_version_id else None
    return a, v


def preview_published(db: Session, ctx: AuthzContext, course: Course, assessment_id) -> sch.RescorePreviewOut:
    """CONTENT_MANAGE. Submitted attempts graded on older versions of the published one (the Результаты banner)."""
    from app.lms.courses.service import require_course

    require_course(ctx, A.CONTENT_MANAGE, course)
    a, v = _published(db, course, assessment_id)
    if v is None:  # never published: nothing was taken
        return sch.RescorePreviewOut(eligible=0, structure_changed=0, key_changes=0, points_changes=0,
                                     changed_items=[], from_versions=[])
    out = preview(db, a, v.snapshot, to_version_id=v.id)
    db.rollback()
    return out


def rescore_published(db: Session, ctx: AuthzContext, course: Course, assessment_id) -> sch.RescoreOut:
    """GRADES_MANAGE + `grades_regrade_1h` (shared bucket). Continuation and stragglers; 409 `not_published`."""
    from app.lms.grading.actions import _gate
    from app.lms.core import ratelimit

    _gate(ctx, course, ratelimit.grades_regrade_limit())
    a, v = _published(db, course, assessment_id)
    if v is None:
        raise Conflict("Assessment is not published", code="not_published")
    aid, vid, cid, actor_id = a.id, v.id, course.id, ctx.user.id  # plain values: rows expire at chunk commits
    db.rollback()
    return run(db, assessment_id=aid, course_id=cid, to_version_id=vid, actor_id=actor_id, trigger="manual")
