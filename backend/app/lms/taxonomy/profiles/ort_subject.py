"""The ORT subject test profiles (docs/designs/ort-subject-tests.md 3.2, slice S2): one profile per subject key of
`ORT_SUBJECT_KEYS`, used by the `ort_subject` template's courses (one subject per course, `template_settings.
subject_key`). One part (the subject section), no lesson subjects (`MODULE_SUBJECTS` unchanged), no diagnostic; the
mock and the score scale are the `ort_subject` preset (60-150). ORT exam rules stay where they are (`assessments/rules`).
"""
from __future__ import annotations

from app.lms.assessments.rules import ORT_SUBJECT_KEYS
from app.lms.taxonomy.base import ExamProfile, Part

ORT_SUBJECT_PRESET = "ort_subject"
MOCK_LABEL_KEY = "exam.mock.subjectTitle"

# icon names of the frontend's `SubjectBadge` (`ICON_TONE`)
_ICONS = {"advanced_math": "calculator", "physics": "science", "chemistry": "science", "biology": "science",
          "history": "book", "english": "language", "native_language": "language"}


def profile_key(subject_key: str) -> str:
    return f"{ORT_SUBJECT_PRESET}:{subject_key}"


ORT_SUBJECT_PROFILES: dict[str, ExamProfile] = {
    k: ExamProfile(
        key=profile_key(k),
        parts=(Part(key=k, label_key=f"sections.{k}", short_key=f"sections.{k}", icon=_ICONS[k]),),
        subjects=(),
        neutral_subject=None,
        mock_preset=ORT_SUBJECT_PRESET,
        scale_preset=ORT_SUBJECT_PRESET,
        diagnostic=None,
        passage_display="numbered",
        mock_label_key=MOCK_LABEL_KEY,
    )
    for k in ORT_SUBJECT_KEYS
}


def profile_of_course(course):
    """The subject profile of an `ort_subject` course (`template_settings.subject_key`); None without a valid key."""
    key = (getattr(course, "template_settings", None) or {}).get("subject_key")
    return ORT_SUBJECT_PROFILES.get(key) if isinstance(key, str) else None


__all__ = ["ORT_SUBJECT_PROFILES", "ORT_SUBJECT_PRESET", "profile_key", "profile_of_course"]
