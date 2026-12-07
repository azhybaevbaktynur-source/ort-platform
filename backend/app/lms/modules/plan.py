"""Student plan helpers (docs/phases/STUDENT_STEP1_DESIGN.md 1.2, 4.2). No writes; only `subject_profile` reads.

The fallback is computed at read time and never stored: a module without a stored `subject` (pre-step-1 content) takes
its subject from the first word of its title, and its student-facing title loses a leading «NN. » (the UI prints the
module number itself). A module with a stored subject is shown exactly as stored.

G0 (docs/phases/COURSE_GENERALITY_AUDIT.md 4.2, 6): subjects exist only in a course that resolves to an exam profile
with lesson subjects (today ORT: the ORT template course, or a lesson course linked to it). Any other course has no
subject at all: no stored value is shown and no title is guessed."""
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


def subject_of(subject: Optional[str], title: Optional[dict], default_language: Optional[str],
               *, profile: Optional[str] = ids.SUBJECT_PROFILE_ORT) -> tuple[Optional[str], Optional[str]]:
    """(`subject`, `subject_source`): the stored subject, else the title fallback; `(None, None)` when the course has
    no subject profile (`subject_profile` is None). Callers that only serve profile courses (the exam space) keep the
    default."""
    if profile is None:
        return None, None
    if subject:
        return subject, "stored"
    return fallback_subject(title, default_language), "title"


def subject_profile(db, course) -> Optional[str]:
    """G0 inline resolver (COURSE_GENERALITY_AUDIT 4.2; G1's `taxonomy.profile_for` replaces it): the key of the exam
    profile whose lesson subjects the course uses, else None. 1. the course's own template (an exam-prep template);
    2. else, for a course without a template linked to an exam (`exam_course_id`), that exam course's template;
    3. else None. At most one `db.get` (identity map)."""
    from app.lms.exam_prep.layout import is_exam_prep

    if course is None:
        return None
    if getattr(course, "template_key", None) is not None:
        return _profile_key(course) if is_exam_prep(course) else None
    exam_id = getattr(course, "exam_course_id", None)
    if exam_id is None or db is None:
        return None
    from app.lms.courses.models import Course

    exam = db.get(Course, exam_id)
    if exam is None or not is_exam_prep(exam):
        return None
    return _profile_key(exam)


def _profile_key(course) -> Optional[str]:
    key = getattr(course, "template_key", None)
    return key if key in ids.SUBJECT_PROFILES else None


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


__all__ = ["strip_number", "fallback_subject", "subject_of", "subject_profile", "display_title_of",
           "display_title"]
