"""The study plan's constants in ONE file (DIAGNOSTIC_ONBOARDING_DESIGN C.5; owner Q11: the source weights live here
and are reviewed after the first 200 students). Nothing else in `app/lms/plans/` hard-codes a weight or a threshold.

Sources of a graded answer (`estimate.source_of`):
- `diagnostic`: a block of the diagnostic (`placement = diagnostic`);
- `mock`: a full mock (`preset = profile.mock_preset`);
- `test`: any other test (`placement = tests`, not practice: a module review quiz «Обзор модуля», a topic test), and a
  module review in the lesson placement (`plans.review`, one course per exam: the same source before and after the move);
- `practice`: a practice set (section practice, `is_practice`);
- `lesson`: a lesson check (`placement = lesson`, not a review).
Every source but `lesson` counts towards `n_ext` (owner Q5: `known` needs evidence beyond the module's own checks)."""
from __future__ import annotations

# --- evidence (C.5) ---------------------------------------------------------------------------------------------
SOURCE_WEIGHTS: dict[str, float] = {
    "diagnostic": 1.0,
    "mock": 1.0,
    "test": 0.8,       # a review quiz or another test: self-chosen, teacher-made; weighed as practice
    "practice": 0.8,
    "lesson": 0.5,
}
EXTERNAL_SOURCES = frozenset(s for s in SOURCE_WEIGHTS if s != "lesson")  # n_ext
HALF_LIFE_DAYS = 90.0
MAX_AGE_DAYS = 270  # answers older than this are dropped
VALUE = {"correct": 1.0, "partial": 0.5, "incorrect": 0.0}  # blank (`unanswered`) and `pending` never count

# --- Beta posterior and bands -----------------------------------------------------------------------------------
PRIOR_ALPHA = 1.5
PRIOR_BETA = 1.5
LO_QUANTILE = 0.10
HI_QUANTILE = 0.90
UNKNOWN_BELOW_N = 1.5     # n_eff < 1.5 -> unknown
WEAK_HI_MAX = 0.60        # hi <= 0.60 -> weak
STRONG_LO_MIN = 0.60      # lo >= 0.60 and n_eff >= 4 -> strong
STRONG_N_MIN = 4.0
LEAN_YES_P = 0.65         # mixed: «скорее знаешь»
LEAN_NO_P = 0.40          # mixed: «скорее нет»
OPTIONAL_MIXED_P = 0.50   # a mixed topic with p >= 0.5 may be cut to `optional` by the time budget
BANDS = ("unknown", "weak", "mixed", "strong")
DOTS_MAX = 4              # `topics[].dots` = evidence answers, capped

# --- marks (C.5) ------------------------------------------------------------------------------------------------
KNOWN_MIN_EXT = 2          # every topic of a `known` module has >= 2 answers outside lesson checks (owner Q5)
KNOWN_MIN_NON_DIAG = 1     # ... and >= 1 answer outside the diagnostic (C.9: never `known` from the diagnostic alone)
START_HERE_NO_SHARE = 0.5  # >= half of the module's topics «скорее нет» -> start_here
REVIEW_PASS = 0.80         # (D4) a review quiz >= 80 % correct

# --- time budget ------------------------------------------------------------------------------------------------
WEEKLY_MINUTES_DEFAULT = 240
WEEKLY_MINUTES_MIN = 30
WEEKLY_MINUTES_MAX = 2400
LESSON_MINUTES_DEFAULT = 10  # a page lesson without a stored length
REVIEW_FIRST_MINUTES = 20    # a `review_first` module costs its review quiz only
MOCKS_PLANNED = 3
FOCUS_DAYS = 14              # weeks left < 2: focus on mocks; only `start_here` modules stay marked

# --- refresh (C.5, C.9) -----------------------------------------------------------------------------------------
DEBOUNCE_S = 60              # an event within 60 s of the last build marks the plan stale instead of rebuilding
PLAN_WRITE_PER_10M = 30      # PUT /plan per user (each one forces a build)
MODULES_MAX = 400            # bound of one build (exam + lesson courses)
FIRST_ITEMS_MAX = 2000

# --- diagnostic retakes (C.4, owner Q9) -------------------------------------------------------------------------
DIAG_RETAKE_DAYS = 30
DIAG_RETAKE_PLAN_DONE = 0.5
DIAG_MEASURED_MIN_ATTEMPTS = 50

MARK_ORDER = {"start_here": 0, "review_first": 1, "normal": 1, "optional": 2, "known": 3}
OVERRIDE_MARKS = ("normal", "known")  # PUT /plan overrides: restore (normal) or fold (known) by hand
