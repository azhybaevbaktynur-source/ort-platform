"""Topic estimates (DIAGNOSTIC_ONBOARDING_DESIGN C.5): pure functions, no database.

Evidence per graded answer (the answer definition of `progress.service`: final, non-preview attempts on assessments
whose results the student may see; blank and pending never count): value v = 1 / 0.5 / 0 (correct / partial / wrong),
source weight s (`ids.SOURCE_WEIGHTS`), age weight a = 0.5 ** (days / 90) (answers older than 270 days dropped);
w = s x a; w_correct = sum w*v; w_total = n_eff = sum w. Posterior Beta(1.5 + w_correct, 1.5 + w_total - w_correct):
p = mean, lo / hi = 10th / 90th percentiles. Bands: unknown (n_eff < 1.5), weak (hi <= 0.60), strong (lo >= 0.60 and
n_eff >= 4), else mixed with a lean (`yes` p >= 0.65, `no` p <= 0.40)."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Iterable, Optional

from app.lms.plans import ids


# ------------------------------------------------------------------ sources and weights

def source_of(*, placement: Optional[str], preset: Optional[str], is_practice: bool,
              mock_preset: Optional[str], review: bool = False) -> str:
    """The evidence source of an assessment (ids module docstring). `review`: a module review quiz in the lesson
    placement (`plans.review`, one course per exam): it keeps the `test` source it had in `tests`, so the data move
    does not change topic estimates."""
    if placement == "diagnostic":
        return "diagnostic"
    if placement == "lesson" and not review:
        return "lesson"
    if is_practice:
        return "practice"
    if mock_preset and preset == mock_preset:
        return "mock"
    return "test"


def age_weight(days: float) -> float:
    """0.5 ** (days / half-life); 0 beyond `MAX_AGE_DAYS` (dropped); a future date counts as today."""
    days = max(0.0, float(days))
    if days > ids.MAX_AGE_DAYS:
        return 0.0
    return 0.5 ** (days / ids.HALF_LIFE_DAYS)


# ------------------------------------------------------------------ Beta quantiles (no scipy)

def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction of the incomplete beta function (modified Lentz)."""
    tiny, eps = 1e-300, 1e-12
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def beta_cdf(x: float, a: float, b: float) -> float:
    """The regularized incomplete beta I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    ln = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1.0 - x)
    front = math.exp(ln)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def beta_ppf(q: float, a: float, b: float) -> float:
    """The q-quantile of Beta(a, b) by bisection (60 steps: well below the 4 stored decimals)."""
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2.0
        if beta_cdf(mid, a, b) < q:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


# ------------------------------------------------------------------ one topic

@dataclass
class Estimate:
    w_correct: float = 0.0
    w_total: float = 0.0
    n_answers: int = 0
    n_diag: int = 0
    n_ext: int = 0
    last_answer_at: Optional[datetime] = None
    p: float = 0.5
    lo: float = 0.0
    hi: float = 1.0
    band: str = "unknown"
    lean: Optional[str] = None  # mixed only: "yes" («скорее знаешь») | "no" («скорее нет»)
    part: Optional[str] = None
    extra: dict = field(default_factory=dict)

    @property
    def n_eff(self) -> float:
        return self.w_total


def posterior(w_correct: float, w_total: float) -> tuple[float, float, float]:
    """(p, lo, hi) of Beta(alpha0 + w_correct, beta0 + w_total - w_correct)."""
    a = ids.PRIOR_ALPHA + max(0.0, w_correct)
    b = ids.PRIOR_BETA + max(0.0, w_total - w_correct)
    return a / (a + b), beta_ppf(ids.LO_QUANTILE, a, b), beta_ppf(ids.HI_QUANTILE, a, b)


def band_of(n_eff: float, p: float, lo: float, hi: float) -> tuple[str, Optional[str]]:
    """(band, lean)."""
    if n_eff < ids.UNKNOWN_BELOW_N:
        return "unknown", None
    if hi <= ids.WEAK_HI_MAX:
        return "weak", None
    if lo >= ids.STRONG_LO_MIN and n_eff >= ids.STRONG_N_MIN:
        return "strong", None
    lean = "yes" if p >= ids.LEAN_YES_P else ("no" if p <= ids.LEAN_NO_P else None)
    return "mixed", lean


def finish(e: Estimate) -> Estimate:
    """Fill p, lo, hi, band and lean from the sums."""
    e.p, e.lo, e.hi = posterior(e.w_correct, e.w_total)
    e.band, e.lean = band_of(e.w_total, e.p, e.lo, e.hi)
    return e


def lean_of(band: Optional[str], p: Optional[float]) -> Optional[str]:
    """The lean of a stored estimate (band + p)."""
    if band != "mixed" or p is None:
        return None
    return "yes" if p >= ids.LEAN_YES_P else ("no" if p <= ids.LEAN_NO_P else None)


# ------------------------------------------------------------------ aggregation

@dataclass(frozen=True)
class Evidence:
    """One GROUP BY row: `n` answers of one topic from one source on one day, `value` = their summed v."""
    topic_id: object
    source: str
    day: date
    value: float
    n: int
    last_at: Optional[datetime] = None


def aggregate(rows: Iterable[Evidence], today: date) -> dict:
    """{topic id: Estimate} over the evidence rows (rows older than `MAX_AGE_DAYS` dropped)."""
    out: dict = {}
    for r in rows:
        if r.n <= 0:
            continue
        a = age_weight((today - r.day).days)
        if a <= 0.0:
            continue
        w = ids.SOURCE_WEIGHTS.get(r.source, 0.0) * a
        e = out.setdefault(r.topic_id, Estimate())
        e.w_correct += w * float(r.value)
        e.w_total += w * r.n
        e.n_answers += r.n
        if r.source == "diagnostic":
            e.n_diag += r.n
        if r.source in ids.EXTERNAL_SOURCES:
            e.n_ext += r.n
        if r.last_at is not None and (e.last_answer_at is None or r.last_at > e.last_answer_at):
            e.last_answer_at = r.last_at
    for e in out.values():
        finish(e)
    return out


def combine(estimates: Iterable[Estimate]) -> Estimate:
    """One estimate over several topics' sums (a part's band)."""
    e = Estimate()
    for x in estimates:
        e.w_correct += x.w_correct
        e.w_total += x.w_total
        e.n_answers += x.n_answers
        e.n_diag += x.n_diag
        e.n_ext += x.n_ext
    return finish(e)


def dots(n_answers: int) -> int:
    return min(int(n_answers or 0), ids.DOTS_MAX)


__all__ = ["source_of", "age_weight", "beta_cdf", "beta_ppf", "Estimate", "Evidence", "posterior", "band_of",
           "finish", "lean_of", "aggregate", "combine", "dots"]
