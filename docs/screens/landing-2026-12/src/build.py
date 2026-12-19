#!/usr/bin/env python3
"""Builds a landing preview page from a template in this folder (one self-contained HTML file, images inlined).

    python3 docs/screens/landing-2026-12/src/build.py v4 /tmp/bilimspace-landing-v4.html

The output is an Artifact page body (no <html>/<head>); open it in a browser through a small wrapper or publish it
with the Artifact tool. Templates: src/tpl_v2.html … tpl_v6.html (v6: staff screens st_*.webp from ../../staff-audit-2026-12/redesign). Images: assets/*.webp."""
import base64, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ver, out = sys.argv[1], Path(sys.argv[2])
t = (HERE / f"tpl_{ver}.html").read_text()
uri = lambda name: "data:image/webp;base64," + base64.b64encode((ROOT / "assets" / f"{name}.webp").read_bytes()).decode()
t = t.replace("{{SYMBOLS}}", (HERE / "symbols.svg").read_text()).replace("{{CREST}}", (HERE / "crest_path.txt").read_text().strip())
t = t.replace("{{IMG_HERO}}", uri("hero_leopard")).replace("{{POSTER}}", uri("poster"))
# v2 audience images were whole <img> tags; v3 uses src values
for key, name in {"STUDENT": "student", "TEACHER": "teacher", "SCHOOL": "school"}.items():
    t = t.replace(f'<div class="ill">{{{{IMG_{key}}}}}</div>', f'<div class="ill"><img src="{uri(name)}" alt=""></div>')
t = t.replace("{{IMG_STUDENT}}", uri("aud_student")).replace("{{IMG_TEACHER}}", uri("teacher")).replace("{{IMG_SCHOOL}}", uri("school"))
for k in ["STUDENT", "SCHOOL", "MOUNTAINS"]:
    t = t.replace(f"{{{{PH_{k}}}}}", uri("ph_" + k.lower()))
for k in ["ort", "olympiad", "math", "physics", "chemistry", "history", "kyrgyz", "russian", "english"]:
    t = t.replace(f"{{{{COV_{k}}}}}", uri("cov_" + k))
for k in ["home", "course", "grades", "org", "orgfull"]:
    t = t.replace(f"{{{{ST_{k}}}}}", uri("st_" + k))
t = t.replace("{{COV_biology}}", "").replace("{{HELLO}}", "")
assert "{{" not in t, t[t.index("{{"):t.index("{{") + 40]
out.write_text(t)
print(out, len(t))
