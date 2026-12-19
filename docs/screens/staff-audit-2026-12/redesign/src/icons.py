#!/usr/bin/env python3
"""Writes staff_symbols.svg: Phosphor (MIT) regular/duotone paths as <symbol id="r-name"> / "d-name", read from
frontend/node_modules/@phosphor-icons/react/dist/defs/<Name>.es.js. Run from anywhere."""
import re
from pathlib import Path
DEFS = Path(__file__).resolve().parents[5] / "frontend/node_modules/@phosphor-icons/react/dist/defs"
REG = ["House", "Users", "UserPlus", "Gear", "Eye", "EyeSlash", "DotsThree", "DotsSixVertical", "Plus", "MagnifyingGlass",
       "ChartBar", "Folder", "Megaphone", "Buildings", "ShieldCheck", "FileText", "ListChecks", "UploadSimple", "PencilSimple",
       "Exam", "Columns", "Question", "CaretDown", "CaretRight", "List", "BookOpen", "Copy", "Clock", "Tray", "Books",
       "GraduationCap", "SignOut", "Barbell", "CheckCircle", "WarningCircle", "Calendar", "ArrowsClockwise", "Key", "Crown",
       "Database", "ClipboardText", "Notebook", "Stack", "TreeStructure",
       # v2 (2026-12-20)
       "ArrowCounterClockwise", "Image", "DownloadSimple", "Function", "TrendDown", "TrendUp", "Lock", "Timer", "Check", "X",
       "Play", "CaretLeft", "DotsThreeVertical"]
DUO = ["MathOperations", "TextAa", "Exam", "BookOpenText", "Atom", "Flask"]
def paths(name, variant):
    s = (DEFS / f"{name}.es.js").read_text()
    m = re.search(r'\[\s*"%s",(.*?)\]\s*(?:,|\])' % variant, s, re.S)
    out = []
    for attrs in re.findall(r'createElement\("path", \{(.*?)\}\)', m.group(1)):
        d = re.search(r'd: "([^"]+)"', attrs).group(1)
        style = ' style="opacity:var(--du,.22);fill:var(--duc,currentColor)"' if "opacity" in attrs else ""
        out.append(f'<path d="{d}"{style}/>')
    return "".join(out)
kebab = lambda n: re.sub(r"(?<!^)([A-Z])", r"-\1", n).lower()
syms = [f'<symbol id="r-{kebab(n)}" viewBox="0 0 256 256">{paths(n, "regular")}</symbol>' for n in REG]
syms += [f'<symbol id="d-{kebab(n)}" viewBox="0 0 256 256">{paths(n, "duotone")}</symbol>' for n in DUO]
out = Path(__file__).with_name("staff_symbols.svg")
out.write_text('<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>' + "".join(syms) + "</defs></svg>")
print(out, len(syms))
