"""The ORT exam profile (docs/designs/course-generality.md 4.2, slice G1). ORT exam rules are fixed (AGENTS 6.9):
the parts are `ORT_MAIN_SECTIONS` in their order, so the profile adds no second copy of them. The lesson subjects and
the legacy title words moved here from `modules/ids.py` unchanged (the `course_modules.subject` CHECK reads them back
through `ids.MODULE_SUBJECTS`)."""
from __future__ import annotations

from app.lms.assessments.rules import ORT_MAIN_SECTIONS
from app.lms.taxonomy.base import DiagnosticSpec, ExamProfile, Part, Subject

ORT_KEY = "ort"
ORT_MOCK_PRESET = "ort_main"

# student redesign slice 2: math_1 is drawn as «Сравнение» (frontend `SubjectBadge`: compare = Macaw, calculator = the
# «Задачи» circle, also the math subject's)
_PART_ICONS = {"math_1": "compare", "math_2": "calculator", "analogies": "link", "reading": "book",
               "grammar": "pencil"}

# session A4: the frontend's `sections.*` names, for titles the server writes (the diagnostic blocks)
_PART_TITLES = {
    "math_1": {"ru": "Математика I (Сравнение)", "ky": "Математика I (Салыштыруу)", "en": "Math I (Comparison)"},
    "math_2": {"ru": "Математика II", "ky": "Математика II", "en": "Math II"},
    "analogies": {"ru": "Аналогии и дополнения", "ky": "Аналогиялар жана сүйлөмдөр", "en": "Analogies and completions"},
    "reading": {"ru": "Чтение и понимание", "ky": "Окуу жана түшүнүү", "en": "Reading comprehension"},
    "grammar": {"ru": "Практическая грамматика", "ky": "Практикалык грамматика", "en": "Practical grammar"},
}

ORT_PARTS = tuple(Part(key=k, label_key=f"sections.{k}", short_key=f"exam.parts.{k}", icon=_PART_ICONS[k],
                       titles=tuple(_PART_TITLES[k].items()))
                  for k, _minutes in ORT_MAIN_SECTIONS)

# STUDENT_STEP1 4.2: the module subjects (chip order, then the neutral `general`); `math` covers М1 and М2, an
# answer of a `comparison` question counts for М1, any other for М2.
ORT_SUBJECTS = (
    Subject(key="math", label_key="modules.plan.subject.math", icon="calculator", parts=("math_1", "math_2"),
            split_by_type={"comparison": "math_1"}),
    Subject(key="analogies", label_key="modules.plan.subject.analogies", icon="link", parts=("analogies",)),
    Subject(key="reading", label_key="modules.plan.subject.reading", icon="book", parts=("reading",)),
    Subject(key="grammar", label_key="modules.plan.subject.grammar", icon="pencil", parts=("grammar",)),
    Subject(key="general", label_key="modules.plan.subject.general", icon="lightbulb"),
)

# DIAGNOSTIC_ONBOARDING_DESIGN C.4: the estimated pace of a diagnostic item = the exam's own pace, the section's minutes
# (`ORT_MAIN_SECTIONS`) over its 30 items: М1 90 s, М2 90 s, Аналогии 60 s, Чтение 120 s, Грамматика 70 s.
ORT_SECTION_ITEMS = 30
ORT_DIAGNOSTIC = DiagnosticSpec(
    items_per_topic=2,
    seconds_per_item={k: minutes * 60 // ORT_SECTION_ITEMS for k, minutes in ORT_MAIN_SECTIONS},
    preset="none",
)

ORT_PROFILE = ExamProfile(
    key=ORT_KEY,
    parts=ORT_PARTS,
    subjects=ORT_SUBJECTS,
    neutral_subject="general",
    mock_preset=ORT_MOCK_PRESET,
    scale_preset=ORT_MOCK_PRESET,
    diagnostic=ORT_DIAGNOSTIC,
    passage_display="numbered",  # == the ORT template's; pinned by tests/lms/test_attempt_display_resolver.py
)

__all__ = ["ORT_PROFILE", "ORT_KEY"]
