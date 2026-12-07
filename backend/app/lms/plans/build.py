"""The plan builder (DIAGNOSTIC_ONBOARDING_DESIGN C.5): pure functions, no database.

Marks, for each published module of the exam and its lesson courses, from its PRIMARY topics only (a module with
secondary links alone is topic-less; strategy / intro modules carry no primary topic, so they are always `normal`):
- `start_here`: any topic weak, or >= half of its topics «скорее нет»; ordered first in its stage by the summed weight
  (exam language) of those topics; `reason.first_item_id` = its first lesson with a primary link to one of them;
- `known`: every topic strong AND every topic has >= 2 answers outside lesson checks (owner Q5: never from the module's
  own lesson checks alone) AND >= 1 answer outside the diagnostic (C.9: never from the diagnostic alone);
- `review_first`: every topic strong or «скорее знаешь» and the module has a review quiz; without one: `normal`;
- `normal`: everything else (unknown topics, no topics).
Prerequisites: a module never comes before an in-stage prerequisite; a prerequisite of a `start_here` module is never
`known` (it gets `review_first`, or `normal` without a review quiz). A module the student restored or folded by hand
(`overridden`) keeps its stored mark. Time budget (exam date known): `optional` («если останется время») for `normal`
modules whose topics are all «скорее знаешь» or mixed with p >= 0.5, lightest first, until the plan fits; never a
`start_here`, an unknown-topic or a topic-less module. Fewer than 14 days left: every topical module that is not
`start_here` (or `known`) becomes `optional` and the plan says to focus on mocks and mistakes."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

from app.lms.plans import ids
from app.lms.plans.estimate import Estimate


@dataclass
class ModuleIn:
    id: object
    course_id: object
    group: tuple                 # stage key: (course rank, stage position, stage id) — modules of one group form a stage
    index: int                   # the course order (course rank, stage, module position) as one integer
    topics: list                 # live primary topic ids
    minutes: int = 0             # lessons' length
    has_review: bool = False     # a published review quiz (`placement = tests`, not practice, not a mock)
    paid: bool = False           # access_tier = paid
    first_items: dict = field(default_factory=dict)  # {topic id: first lesson item id with a primary link}
    prereqs: set = field(default_factory=set)
    override: Optional[str] = None  # the student's own mark (overridden rows)


@dataclass
class ModulePlan:
    module_id: object
    course_id: object
    mark: str
    position: int
    reason: dict
    overridden: bool = False


@dataclass
class PlanResult:
    modules: list
    needed_minutes: int
    available_minutes: Optional[int]
    fits: Optional[bool]
    weeks_left: Optional[int]
    days_left: Optional[int]
    focus_mocks: bool = False
    weekly_minutes_assumed: bool = False


_UNKNOWN = Estimate()


def _est(estimates: dict, tid) -> Estimate:
    return estimates.get(tid) or _UNKNOWN


def is_weak(e: Estimate) -> bool:
    return e.band == "weak" or (e.band == "mixed" and e.lean == "no")


def is_likely_known(e: Estimate) -> bool:
    return e.band == "strong" or (e.band == "mixed" and e.lean == "yes")


def known_evidence(e: Estimate) -> bool:
    """Strong, with >= 2 answers outside lesson checks (owner Q5) and >= 1 outside the diagnostic (C.9)."""
    return (e.band == "strong" and e.n_ext >= ids.KNOWN_MIN_EXT
            and e.n_answers - e.n_diag >= ids.KNOWN_MIN_NON_DIAG)


def mark_of(m: ModuleIn, estimates: dict) -> str:
    """The evidence mark of one module (before prerequisites, overrides and the time budget)."""
    if not m.topics:
        return "normal"
    es = [_est(estimates, t) for t in m.topics]
    no = sum(1 for e in es if e.band == "mixed" and e.lean == "no")
    if any(e.band == "weak" for e in es) or no >= ids.START_HERE_NO_SHARE * len(es):
        return "start_here"
    if all(known_evidence(e) for e in es):
        return "known"
    if all(is_likely_known(e) for e in es):
        return "review_first" if m.has_review else "normal"
    return "normal"


def _reason(m: ModuleIn, estimates: dict, mark: str) -> dict:
    weak = [t for t in m.topics if is_weak(_est(estimates, t))]
    out = {"weak": [str(t) for t in weak],
           "strong": [str(t) for t in m.topics if is_likely_known(_est(estimates, t))],
           "unknown": [str(t) for t in m.topics if _est(estimates, t).band == "unknown"]}
    if m.paid:
        out["paid"] = True
    if mark == "start_here":
        firsts = [m.first_items[t] for t in weak if t in m.first_items]
        if firsts:
            # first_items values are (item position, item id): the module's first lesson on a weak topic
            out["first_item_id"] = str(min(firsts)[1])
    return out


def _cut_candidate(m: ModuleIn, estimates: dict) -> bool:
    if not m.topics:
        return False
    for t in m.topics:
        e = _est(estimates, t)
        if e.band not in ("mixed", "strong") or e.p < ids.OPTIONAL_MIXED_P or is_weak(e):
            return False
    return True


def _cost(mark: str, m: ModuleIn) -> int:
    if mark in ("start_here", "normal"):
        return int(m.minutes)
    if mark == "review_first":
        return ids.REVIEW_FIRST_MINUTES
    return 0


def _order(modules: list, marks: dict, weak_weight: dict) -> list:
    """Plan order: groups (stages) in course order; inside a group start_here (heaviest first), then the rest in course
    order, optional and known last; then an in-group prerequisite always before its dependant (stable)."""
    groups: dict = {}
    for m in sorted(modules, key=lambda x: x.index):
        groups.setdefault(m.group, []).append(m)
    out = []
    for key in sorted(groups):
        ms = groups[key]
        desired = sorted(ms, key=lambda x: (ids.MARK_ORDER.get(marks[x.id], 1),
                                            -weak_weight.get(x.id, 0.0) if marks[x.id] == "start_here" else 0.0,
                                            x.index))
        in_group = {x.id for x in ms}
        placed: set = set()
        left = list(desired)
        while left:
            pick = next((x for x in left if all(p in placed or p not in in_group for p in x.prereqs)), left[0])
            left.remove(pick)
            placed.add(pick.id)
            out.append(pick)
    return out


def build_plan(modules: list, estimates: dict, weights: dict, *, today: date, exam_date: Optional[date],
               weekly_minutes: Optional[int], mock_minutes: int) -> PlanResult:
    """`estimates`: {topic id: Estimate} (missing = unknown); `weights`: {topic id: weight in the exam language}."""
    by_id = {m.id: m for m in modules}
    marks = {m.id: mark_of(m, estimates) for m in modules}
    # a prerequisite of a start_here module is never folded away
    for m in modules:
        if marks[m.id] != "start_here":
            continue
        for p in m.prereqs:
            if p in marks and marks[p] == "known":
                marks[p] = "review_first" if by_id[p].has_review else "normal"
    overridden = {m.id for m in modules if m.override in ids.OVERRIDE_MARKS}
    for mid in overridden:
        marks[mid] = by_id[mid].override

    needed = sum(_cost(marks[m.id], m) for m in modules) + ids.MOCKS_PLANNED * max(0, int(mock_minutes))
    available = fits = weeks_left = days_left = None
    focus = assumed = False
    if exam_date is not None:
        weekly = weekly_minutes
        if weekly is None:
            weekly, assumed = ids.WEEKLY_MINUTES_DEFAULT, True
        days_left = max(0, (exam_date - today).days)
        weeks_left = days_left // 7
        available = int(round(days_left * weekly / 7))
        if days_left < ids.FOCUS_DAYS:
            focus = True
            for m in modules:
                if m.id not in overridden and m.topics and marks[m.id] not in ("start_here", "known"):
                    needed -= _cost(marks[m.id], m)
                    marks[m.id] = "optional"
        elif needed > available:
            cands = [m for m in modules if m.id not in overridden and marks[m.id] == "normal"
                     and _cut_candidate(m, estimates)]
            cands.sort(key=lambda m: (sum(weights.get(t, 1.0) for t in m.topics), m.index))
            for m in cands:
                if needed <= available:
                    break
                needed -= _cost("normal", m)
                marks[m.id] = "optional"
        fits = needed <= available

    weak_weight = {m.id: sum(weights.get(t, 1.0) for t in m.topics if is_weak(_est(estimates, t))) for m in modules}
    ordered = _order(modules, marks, weak_weight)
    out = [ModulePlan(module_id=m.id, course_id=m.course_id, mark=marks[m.id], position=i + 1,
                      reason=_reason(m, estimates, marks[m.id]), overridden=m.id in overridden)
           for i, m in enumerate(ordered)]
    return PlanResult(modules=out, needed_minutes=max(0, int(needed)), available_minutes=available, fits=fits,
                      weeks_left=weeks_left, days_left=days_left, focus_mocks=focus, weekly_minutes_assumed=assumed)


def minutes_of(duration_s: Optional[int]) -> int:
    return int(math.ceil(duration_s / 60)) if duration_s else 0


__all__ = ["ModuleIn", "ModulePlan", "PlanResult", "build_plan", "mark_of", "known_evidence", "is_weak",
           "is_likely_known", "minutes_of"]
