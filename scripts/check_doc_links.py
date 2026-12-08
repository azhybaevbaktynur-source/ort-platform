#!/usr/bin/env python3
"""Check that doc links resolve (docs rule, AGENTS.md rule 12; docs/README.md).

1. Every relative Markdown link (and `src=`/`href=` attribute) in a `.md` file under docs/ and in AGENTS.md points to
   an existing file or folder.
2. Every `docs/...` path written in backend/, frontend/src, frontend/e2e, scripts/, .github/ and .claude/agents points
   to an existing file or folder.

Ignored: URLs, anchor-only links, placeholders and globs (`*`, `<...>`, `{...}`, `PHASE_N`), and the git-excluded
private folders. Exit 1 and a list of the broken links when anything does not resolve.

Usage: python scripts/check_doc_links.py
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED_DOC_DIRS = {"strategy", "oneprep_design"}  # private, git-excluded
# Named on purpose although absent: the CI ORT e2e job records Linux baselines there (ORT_BASELINE/README.md).
KNOWN_ABSENT = {"docs/phases/ORT_BASELINE/linux/", "docs/phases/ORT_BASELINE/linux"}
SKIP_DIRS = {".git", "node_modules", "venv", ".venv", ".next", ".open-next", ".wrangler", "__pycache__", "worktrees",
             ".pytest_cache", "test-results", "playwright-report"}
CODE_DIRS = ["backend", "frontend/src", "frontend/e2e", "scripts", ".github", ".claude/agents"]
CODE_EXT = {".py", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".sh", ".yml", ".yaml", ".json", ".jsonc", ".toml", ".md",
            ".css", ".txt", ".ini", ".cfg", ".example", ".html"}

LINK_RES = [re.compile(r"\]\(<([^>]+)>\)"), re.compile(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)"),
            re.compile(r"(?:src|href)=\"([^\"]+)\"")]
DOCS_PATH_RE = re.compile(r"(?<![A-Za-z0-9_./-])((?:\.\.?/)*docs/[A-Za-z0-9_./-]*)")


def is_placeholder(target: str) -> bool:
    return any(ch in target for ch in "*<>{}$") or "PHASE_N" in target or "YYYY" in target


def walk(base: Path):
    for dirpath, dirnames, filenames in os.walk(base):
        rel = Path(dirpath).relative_to(ROOT)
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS
                       and not (rel == Path("docs") and d in EXCLUDED_DOC_DIRS)
                       and not os.path.islink(os.path.join(dirpath, d))]
        for name in filenames:
            yield Path(dirpath) / name


def strip_fences(text: str) -> list[tuple[int, str]]:
    lines, in_fence = [], False
    for no, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            lines.append((no, line))
    return lines


def check_markdown(path: Path, problems: list[str]) -> None:
    text = path.read_text(encoding="utf-8", errors="replace")
    for no, line in strip_fences(text):
        for rx in LINK_RES:
            for m in rx.finditer(line):
                target = m.group(1).strip()
                if (not target or target.startswith("#") or target.startswith("/")
                        or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target) or is_placeholder(target)):
                    continue
                rel = unquote(target.split("#", 1)[0].split("?", 1)[0])
                if not rel:
                    continue
                if not (path.parent / rel).exists():
                    problems.append(f"{path.relative_to(ROOT)}:{no}: broken link {target}")


def check_code(path: Path, problems: list[str]) -> None:
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return
    for no, line in enumerate(text.splitlines(), 1):
        for m in DOCS_PATH_RE.finditer(line):
            raw = m.group(1)
            after = line[m.end():m.end() + 1]
            if after in ("*", "<", "{", "$") or is_placeholder(raw):
                continue
            p = raw[raw.index("docs/"):].rstrip(".")
            first = p.split("/")[1] if "/" in p else ""
            if first in EXCLUDED_DOC_DIRS or p == "docs/" or p in KNOWN_ABSENT:
                continue
            if not (ROOT / p).exists():
                problems.append(f"{path.relative_to(ROOT)}:{no}: missing {p}")


def main() -> int:
    problems: list[str] = []
    md_files = [p for p in walk(ROOT / "docs") if p.suffix == ".md"] + [ROOT / "AGENTS.md"]
    for p in md_files:
        check_markdown(p, problems)
    seen = 0
    for d in CODE_DIRS:
        base = ROOT / d
        if not base.exists():
            continue
        for p in walk(base):
            if p.suffix in CODE_EXT or p.name.endswith(".env.example"):
                check_code(p, problems)
                seen += 1
    if problems:
        print("\n".join(problems))
        print(f"\n{len(problems)} broken doc link(s).")
        return 1
    print(f"Doc links OK: {len(md_files)} Markdown files, {seen} code files checked.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
