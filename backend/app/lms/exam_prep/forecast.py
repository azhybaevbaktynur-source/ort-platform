"""Прогноз: the score band of the exam space (docs/phases/EXAM_SPACE_DESIGN.md B.4; owner answer Q4 of 2026-12-07).

Pure: no DB. The caller passes the student's USABLE full mocks (the definition of B.4: `ort_main`, tests placement, not
practice, graded, five closed sections each with at least `SECTION_MIN_GRADED` answers, released and visible; void
never) as `(scaled score, submitted_at)`.

Rules: the usable mocks of the last `WINDOW_DAYS` days, newest first, at most `MAX_MOCKS`; centre = weights 3/2/1;
half-width: one mock ±`SINGLE_HALF_WIDTH`; two or three max(`MIN_HALF_WIDTH`, (max − min) / 2), capped at
`MAX_HALF_WIDTH`; ends rounded to the nearest 5 (half up) and clipped to the exam's scale (G1: passed in, read from
the profile's scale preset scheme; ORT 60..245); equal ends are moved 5 apart. No percentile, no trend. The UI
labels it "estimate from BilimSpace mock tests, not a prediction of the official ORT"."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable, Optional

WINDOW_DAYS = 60
MAX_MOCKS = 3
WEIGHTS = (3, 2, 1)
SINGLE_HALF_WIDTH = Decimal(15)
MIN_HALF_WIDTH = Decimal(10)
MAX_HALF_WIDTH = Decimal(25)
STEP = Decimal(5)


@dataclass(frozen=True)
class Forecast:
    low: int
    high: int
    based_on: int
    newest_at: datetime


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _round5(x: Decimal) -> int:
    return int((x / STEP).quantize(Decimal(1), rounding=ROUND_HALF_UP) * STEP)


def _clip(x: int, scale: tuple[int, int]) -> int:
    return max(scale[0], min(scale[1], x))


def recent(mocks: Iterable[tuple], now: datetime) -> list[tuple[Decimal, datetime]]:
    """The mocks inside the window, newest first, at most `MAX_MOCKS`."""
    since = _utc(now) - timedelta(days=WINDOW_DAYS)
    rows = [(Decimal(str(score)), _utc(at)) for score, at in mocks if score is not None and at is not None]
    rows = [r for r in rows if r[1] >= since]
    rows.sort(key=lambda r: r[1], reverse=True)
    return rows[:MAX_MOCKS]


def forecast(mocks: Iterable[tuple], now: datetime, *, scale: tuple[int, int]) -> Optional[Forecast]:
    """`mocks`: usable full mocks as (scaled score, submitted_at), any order; `scale`: (min, max) of the exam score.
    None without one in the window."""
    rows = recent(mocks, now)
    if not rows:
        return None
    scores = [s for s, _ in rows]
    weights = WEIGHTS[:len(scores)]
    centre = sum(Decimal(w) * s for w, s in zip(weights, scores)) / Decimal(sum(weights))
    if len(scores) == 1:
        half = SINGLE_HALF_WIDTH
    else:
        half = min(MAX_HALF_WIDTH, max(MIN_HALF_WIDTH, (max(scores) - min(scores)) / 2))
    low, high = _clip(_round5(centre - half), scale), _clip(_round5(centre + half), scale)
    if low == high:  # only after clipping: keep a band, never one number
        if high + int(STEP) <= scale[1]:
            high += int(STEP)
        else:
            low -= int(STEP)
    return Forecast(low=low, high=high, based_on=len(scores), newest_at=rows[0][1])


def stale(mocks: Iterable[tuple], now: datetime) -> bool:
    """A usable mock exists, but none inside the window («Прогноз устарел: пройдите новый пробный тест»)."""
    rows = [m for m in mocks if m[0] is not None and m[1] is not None]
    return bool(rows) and not recent(rows, now)


__all__ = ["Forecast", "forecast", "stale", "recent", "WINDOW_DAYS", "MAX_MOCKS"]
