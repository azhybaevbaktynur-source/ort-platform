"""G0 constant leak guard (docs/phases/COURSE_GENERALITY_AUDIT.md 5 test 4, 7).

ORT part, subject and preset keys are exam rules: they live in the ORT template, rules, importers, seeds and (from
G1) the ORT profile. Anywhere else a string literal `"math_1"`, `"math_2"`, `"analogies"`, `"grammar"` or
`"ort_main"` is a leak: a general course would inherit ORT behaviour. Only exact string constants count (comments
and docstrings that mention the keys inside a longer text do not).

`ALLOWED` are the homes of the ORT rules. `PENDING` are today's known leaks with the slice that removes them: a file
may leave `PENDING` (the test then asks to drop it), never join it."""
from __future__ import annotations

import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
KEYS = frozenset({"math_1", "math_2", "analogies", "grammar", "ort_main"})

ALLOWED = (
    "lms/taxonomy/profiles/ort.py",     # G1: the ORT exam profile
    "lms/assessments/rules.py",         # ORT section order, timers, type rules
    "lms/assessments/schemas.py",       # the `Preset` literal
    "lms/content/importers/",           # the ORT import format
    "lms/content/types/choices.py",     # the М1 comparison rule
    "lms/ort/",                         # the two platform ORT courses
    "lms/grading/seeds.py",             # ORT scoring schemes
    "lms/templates/ort.py",             # the ORT template
)

PENDING = {
    "lms/modules/ids.py": "G1",            # MODULE_SUBJECTS, SUBJECT_FALLBACK_WORDS -> ORT profile subjects
    "lms/modules/schemas.py": "G1",        # `Subject` literal -> validated against the profile
    "lms/exam_prep/space.py": "G1",        # MOCK_PRESET, part_of -> profile (exam space E2 owns this file)
    "lms/exam_prep/space_schemas.py": "G1",  # PART_KEYS -> profile parts
    "lms/assessments/builder.py": "G1",    # the ORT preset's section specs -> the profile / preset rules
    "lms/access/service.py": "G4",         # Pro exemption of the ORT preset -> a template capability
}


def _rel(path: Path) -> str:
    return path.relative_to(APP).as_posix()


def _hits(path: Path) -> list[tuple[int, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return [(n.lineno, n.value) for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value in KEYS]


def _allowed(rel: str) -> bool:
    return any(rel == a or (a.endswith("/") and rel.startswith(a)) for a in ALLOWED)


def test_no_ort_constants_outside_the_ort_rules():
    leaks, used = [], set()
    for path in sorted(APP.rglob("*.py")):
        rel = _rel(path)
        hits = _hits(path)
        if not hits or _allowed(rel):
            continue
        if rel in PENDING:
            used.add(rel)
            continue
        leaks += [f"app/{rel}:{line} {value!r}" for line, value in hits]
    assert not leaks, ("ORT keys outside the ORT rules (read them from the course template / exam profile, "
                       "COURSE_GENERALITY_AUDIT 7):\n" + "\n".join(leaks))
    stale = sorted(set(PENDING) - used)
    assert not stale, f"no ORT keys left in {stale}: remove them from PENDING"
