"""The exam profile (docs/designs/course-generality.md 4.2, slice G1): a code-defined, locked description of one
exam's scored parts and lesson subjects. Pure data: no DB.

A course resolves its profile at read time (`taxonomy.profile_for`); a course without one has no parts and no lesson
subjects (a teacher course). Labels are i18n keys (the dictionaries hold en/ky/ru); icons are names the frontend maps
to its icon components (one name -> icon map, never keyed by a part or subject key)."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class Part:
    """A scored part of the exam (ORT: the five main sections), in display and practice order."""
    key: str           # == assessment section key / bank_questions.section ("math_1")
    label_key: str     # i18n, the full name ("sections.math_1")
    short_key: str     # i18n, the short name of the exam space ("exam.parts.math_1")
    icon: str          # icon name
    # session A4: the full name per language for server-written titles (a copy of the `label_key` texts), pairs
    titles: tuple = ()

    def title(self, lang: str) -> str | None:
        return dict(self.titles).get(lang)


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
class DiagnosticSpec:
    """The profile's diagnostic (DIAGNOSTIC_ONBOARDING_DESIGN C.1, C.4): one block per part, `items_per_topic` items per
    topic unless the topic says otherwise (`taxonomy_topics.diag_items`), and the estimated seconds per item of each
    part (the exam's own pace) for the honest per-block minutes. `preset`: the assessment preset of every block."""
    items_per_topic: int
    seconds_per_item: dict = field(default_factory=dict, hash=False)  # {part key: seconds}
    preset: str = "none"

    def seconds(self, part: Optional[str]) -> Optional[int]:
        return self.seconds_per_item.get(part) if part else None

    def minutes(self, part: Optional[str], items: int) -> Optional[int]:
        """`ceil(items x seconds / 60)` (C.4 estimate); None for a part without a pace."""
        s = self.seconds(part)
        return math.ceil(items * s / 60) if s is not None and items > 0 else (0 if s is not None else None)


@dataclass(frozen=True)
class ExamProfile:
    key: str                                   # == template key == exam family (owner Q4)
    parts: tuple[Part, ...]                    # display + practice order
    subjects: tuple[Subject, ...]              # every valid stored subject, in chip order; the neutral one included
    neutral_subject: Optional[str]             # intro / strategy lessons: no chip, counts for no part
    mock_preset: Optional[str]                 # the full mock (== template.exam_prep_preset)
    scale_preset: Optional[str]                # the preset whose grading scheme gives the score scale (forecast)
    # DIAGNOSTIC_ONBOARDING_DESIGN D1: the profile's diagnostic; None = no diagnostic (plan from checks and mocks only)
    diagnostic: Optional[DiagnosticSpec] = None
    # Session A2 (docs/rules/UI_CONTRACT.md 1.6): how the exam prints its reading passages ("plain" / "numbered"); the
    # attempt display resolver falls back to it for a course without a template linked to the exam (a lesson course)
    passage_display: Optional[str] = None
    # ORT subject tests S2: the i18n key of the mock's name («Предметный тест»); None = the frontend's default
    # (`exam.mock.title`, the main ORT profile)
    mock_label_key: Optional[str] = None

    @property
    def part_keys(self) -> tuple[str, ...]:
        return tuple(p.key for p in self.parts)

    @property
    def diagnostic_preset(self) -> Optional[str]:
        """The preset of the diagnostic blocks (None without a diagnostic)."""
        return self.diagnostic.preset if self.diagnostic is not None else None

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


__all__ = ["Part", "Subject", "DiagnosticSpec", "ExamProfile"]
