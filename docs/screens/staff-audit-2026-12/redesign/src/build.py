#!/usr/bin/env python3
"""Builds the staff redesign preview (one self-contained Artifact page body) from tpl_vN.html.

    python3 docs/screens/staff-audit-2026-12/redesign/src/build.py v1 /tmp/staff-v1.html

Icons: staff_symbols.svg (make it with icons.py); crest: the landing's crest_path.txt."""
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
LANDING = HERE.parents[2] / "landing-2026-12" / "src"
ver, out = sys.argv[1], Path(sys.argv[2])
t = (HERE / f"tpl_{ver}.html").read_text()
t = t.replace("{{SYMBOLS}}", (HERE / "staff_symbols.svg").read_text()).replace("{{CREST}}", (LANDING / "crest_path.txt").read_text().strip())
assert "{{" not in t
out.write_text(t)
print(out, len(t))
