"""The exam profile (docs/phases/COURSE_GENERALITY_AUDIT.md 4.2, slice G1): a code-defined, locked description of one
exam's scored parts and lesson subjects. Pure data: no DB.

A course resolves its profile at read time (`taxonomy.profile_for`); a course without one has no parts and no lesson
subjects (a teacher course). Labels are i18n keys (the dictionaries hold en/ky/ru); icons are names the frontend maps
to its icon components (one name -> icon map, never keyed by a part or subject key)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass(frozen=True)
class Part:
    """A scored part of the exam (ORT: the five main sections), in display and practice order."""
    key: str           # == assessment section key / bank_questions.section ("math_1")
    label_key: str     # i18n, the full name ("sections.math_1")
    short_key: str     # i18n, the short name of the exam space ("exam.parts.math_1")
    icon: str          # icon name


@dataclass(frozen=True)
class Subject:
    """A lesson grouping of modules (`course_modules.subject`). `parts`: the parts its lessons and checks count for
    (empty for the neutral subject); `split_by_type`: question type -> part for an answer of a subject with several
    parts (any other type counts for the last part)."""
    key: str
    label_key: str     # i18n ("modules.plan.subject.math")
    icon: str
    parts: tuple[str, ...] = ()
    split_by_type: dict = field(default_factory=dict, hash=False)


@dataclass(frozen=True)
class ExamProfile:
    key: str                                   # == template key == exam family (owner Q4)
    parts: tuple[Part, ...]                    # display + practice order
    subjects: tuple[Subject, ...]              # every valid stored subject, in chip order; the neutral one included
    neutral_subject: Optional[str]             # intro / strategy lessons: no chip, counts for no part
    mock_preset: Optional[str]                 # the full mock (== template.exam_prep_preset)
    scale_preset: Optional[str]                # the preset whose grading scheme gives the score scale (forecast)
    # today's title fallback (a module without a stored subject takes it from the first title word); removed after
    # the stored subjects are backfilled (audit Q3)
    legacy_title_words: dict = field(default_factory=dict, hash=False)
    # DIAGNOSTIC_ONBOARDING_DESIGN D1 adds `DiagnosticSpec` here; None until then
    diagnostic: Optional[Any] = None

    @property
    def part_keys(self) -> tuple[str, ...]:
        return tuple(p.key for p in self.parts)

    @property
    def subject_keys(self) -> tuple[str, ...]:
        return tuple(s.key for s in self.subjects)

    def subject(self, key: Optional[str]) -> Optional[Subject]:
        return next((s for s in self.subjects if s.key == key), None) if key else None

    def parts_of_subject(self, subject: Optional[str]) -> tuple[str, ...]:
        """The parts a subject's lessons count for (`math` -> М1 + М2; the neutral subject or an unknown one: none)."""
        s = self.subject(subject)
        return s.parts if s is not None else ()

    def part_of_answer(self, section: Optional[str], module_subject: Optional[str],
                       qtype: Optional[str]) -> Optional[str]:
        """The part of one answer: the question's section when it is a part key; else the subject of the module of
        the check's lesson (a subject with several parts is split by the question type, `split_by_type`, else its
        last part); the neutral subject or none -> None."""
        if section in self.part_keys:
            return section
        parts = self.parts_of_subject(module_subject)
        if not parts:
            return None
        if len(parts) == 1:
            return parts[0]
        return self.subject(module_subject).split_by_type.get(qtype, parts[-1])


__all__ = ["Part", "Subject", "ExamProfile"]
