"""Student plan helpers (docs/designs/student-lessons.md 1.2, 4.2). No writes, no reads.

A module without a stored `subject` has no subject (no title guessing since 2026-12-08). Every module's
student-facing title loses a leading «NN. » (the UI prints the module number itself), subject or not: owner D3
2026-12-08 replaces "only while the module has no subject". Staff screens keep the stored title.

G0/G1 (docs/designs/course-generality.md 4.2, 6): subjects exist only in a course that resolves to an exam
profile (`taxonomy.profile_for`; today ORT: the ORT template course, or a lesson course linked to it). Any other course
has no subject at all: no stored value is shown. A stored value outside the profile reads as
null."""
from __future__ import annotations

import re
from typing import Optional

from app.lms.taxonomy.base import ExamProfile

_NUMBER = re.compile(r"^\d{1,3}\.\s*")


def strip_number(value: str) -> str:
    """`"03. Математика"` -> `"Математика"`; anything else unchanged."""
    return _NUMBER.sub("", value, count=1) if isinstance(value, str) else value


def subject_of(subject: Optional[str], title: Optional[dict], default_language: Optional[str],
               *, profile: Optional[ExamProfile]) -> tuple[Optional[str], Optional[str]]:
    """(`subject`, `subject_source`): the stored subject when the profile has it, else `(None, None)` (no title
    guessing since 2026-12-08: the studio stores every subject)."""
    if profile is None or not subject:
        return None, None
    return (subject, "stored") if profile.subject(subject) is not None else (None, None)


def display_title_of(title: Optional[dict], subject: Optional[str] = None) -> dict:
    """The student-facing module title: without a leading «NN. » in every language value, for every module (owner
    D3 2026-12-08: a safety net while stored titles still carry numbers). `subject` no longer changes the result;
    it stays in the signature for the callers."""
    return {lang: strip_number(v) for lang, v in dict(title or {}).items()}


def display_title(module) -> dict:
    """`display_title_of` for a `CourseModule` (or any object with `title` and `subject`)."""
    return display_title_of(getattr(module, "title", None), getattr(module, "subject", None))


__all__ = ["strip_number", "subject_of", "display_title_of", "display_title"]
