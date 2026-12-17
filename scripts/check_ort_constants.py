#!/usr/bin/env python3
"""G0 constant leak guard, frontend (docs/designs/course-generality.md 5 test 5, 7).

ORT part, subject and preset keys belong to the ORT exam rules. In `frontend/src/**/*.ts(x)` a string literal
"math_1", "math_2", "analogies", "grammar" or "ort_main" outside `ALLOWED` is a leak: a general course would inherit
ORT behaviour. Read the keys from the course template (`templateUi`) or, from G1, the exam profile.

`PENDING` are today's known leaks with the slice that removes them: a file may leave `PENDING` (the script then asks to
drop it), never join it. Exit 1 on a leak or a stale `PENDING` entry. Run: python scripts/check_ort_constants.py

ORT subject tests §3.7 (docs/designs/ort-subject-tests.md): a template key compared with "ort" (`ui.key === "ort"`,
`template?.key === "ort"`, `template_key === "ort"`) silently misses the `ort_subject` template; read the family
(`isOrtFamily(templateUi(course))`, `lib/lms/templates.ts`, the one file that may compare the key).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "frontend" / "src"
KEYS = ("math_1", "math_2", "analogies", "grammar", "ort_main")
LITERAL = re.compile(r"""(["'`])(%s)\1""" % "|".join(KEYS))
TEMPLATE_KEY = re.compile(r"""(?:\bkey|template_key|templateKey)\s*[!=]==?\s*["'`]ort["'`]|["'`]ort["'`]\s*[!=]==?\s*[\w.?]*(?:\bkey|template_key|templateKey)\b""")
TEMPLATE_KEY_ALLOWED = ("lib/lms/templates.ts",)

ALLOWED = (
    "lib/lms/contentTypes.ts",      # ORT_SECTIONS: the LEGACY_UI fallback and preset rules
    "lib/lms/assessmentTypes.ts",   # ORT presets and subject keys
    "lib/lms/gradingTypes.ts",      # ORT grading schemes
    "app/[lang]/dev/",              # dev-only pages
)

PENDING = {
    # G1 moved the part and subject lists to `useProfile()`; left: the analytics math / language topic groups (they
    # also hold the ORT subject-test keys, which are not profile parts), regrouped with the topics of G2
    "components/lms/progress/analyticsData.ts": "G2",
}


def _allowed(rel: str) -> bool:
    return rel.endswith(".check.ts") or any(rel == a or (a.endswith("/") and rel.startswith(a)) for a in ALLOWED)


def main() -> int:
    leaks: list[str] = []
    used: set[str] = set()
    pending_hits: dict[str, int] = {}
    key_checks: list[str] = []
    for path in sorted(SRC.rglob("*.ts*")):
        if path.suffix not in (".ts", ".tsx"):
            continue
        rel = path.relative_to(SRC).as_posix()
        if _allowed(rel):
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            stripped = line.lstrip()
            if stripped.startswith("//") or stripped.startswith("*"):
                continue
            if rel not in TEMPLATE_KEY_ALLOWED and TEMPLATE_KEY.search(line):
                key_checks.append(f"frontend/src/{rel}:{n} {line.strip()}")
            for m in LITERAL.finditer(line):
                if rel in PENDING:
                    used.add(rel)
                    pending_hits[rel] = pending_hits.get(rel, 0) + 1
                else:
                    leaks.append(f"frontend/src/{rel}:{n} {m.group(0)}")
    if key_checks:
        print('Template key compared with "ort" (use isOrtFamily(templateUi(course)), ORT subject tests 3.7):')
        print("\n".join(key_checks))
        return 1
    if leaks:
        print("ORT keys outside the ORT rules (read them from templateUi / the exam profile, "
              "COURSE_GENERALITY_AUDIT 7):")
        print("\n".join(leaks))
        return 1
    stale = sorted(set(PENDING) - used)
    if stale:
        print(f"no ORT keys left in {stale}: remove them from PENDING")
        return 1
    print(f"ORT constants OK ({sum(pending_hits.values())} pending in {len(used)} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
