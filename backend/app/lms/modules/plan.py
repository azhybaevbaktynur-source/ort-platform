"""Student plan helpers (docs/phases/STUDENT_STEP1_DESIGN.md 1.2, 4.2). Pure: no DB, no writes.

The fallback is computed at read time and never stored: a module without a stored `subject` (pre-step-1 content) takes
its subject from the first word of its title, and its student-facing title loses a leading «NN. » (the UI prints the
module number itself). A module with a stored subject is shown exactly as stored."""
from __future__ import annotations

import re
from typing import Optional

from app.lms.modules import ids

_NUMBER = re.compile(r"^\d{1,3}\.\s*")
_WORD = re.compile(r"[^\W_]+(?:-[^\W_]+)*")


def strip_number(value: str) -> str:
    """`"03. Математика"` -> `"Математика"`; anything else unchanged."""
    return _NUMBER.sub("", value, count=1) if isinstance(value, str) else value


def _title_for_subject(title: Optional[dict], default_language: Optional[str]) -> str:
    title = title or {}
    value = title.get(default_language) if default_language else None
    if isinstance(value, str) and value.strip():
        return value
    for v in title.values():
        if isinstance(v, str) and v.strip():
            return v
    return ""


def fallback_subject(title: Optional[dict], default_language: Optional[str]) -> str:
    """4.2: the first word of the title (course default language, then any language) after a stripped «NN. »,
    lower-cased and mapped; anything else is `general`. Only the first token counts, so «Стратегия: математика»
    stays `general`."""
    text = strip_number(_title_for_subject(title, default_language)).strip()
    m = _WORD.match(text)
    if m is None:
        return ids.SUBJECT_GENERAL
    return ids.SUBJECT_FALLBACK_WORDS.get(m.group(0).lower(), ids.SUBJECT_GENERAL)


def subject_of(subject: Optional[str], title: Optional[dict], default_language: Optional[str]) -> tuple[str, str]:
    """(`subject`, `subject_source`): the stored subject, else the title fallback."""
    if subject:
        return subject, "stored"
    return fallback_subject(title, default_language), "title"


def display_title_of(title: Optional[dict], subject: Optional[str]) -> dict:
    """The student-facing module title: stored as is when the module has a subject, else without a leading «NN. »
    in every language value."""
    title = dict(title or {})
    if subject:
        return title
    return {lang: strip_number(v) for lang, v in title.items()}


def display_title(module) -> dict:
    """`display_title_of` for a `CourseModule` (or any object with `title` and `subject`)."""
    return display_title_of(getattr(module, "title", None), getattr(module, "subject", None))


__all__ = ["strip_number", "fallback_subject", "subject_of", "display_title_of", "display_title"]
