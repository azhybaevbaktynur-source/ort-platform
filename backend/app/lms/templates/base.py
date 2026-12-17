"""Course template data type (PHASE_6_DESIGN 5.1). Pure data: no DB, no logic beyond two helpers."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable, Literal, Optional

if TYPE_CHECKING:
    from app.lms.taxonomy.base import ExamProfile

# Names used in `lock_scope` (PHASE_6_DESIGN 5.4, left column). Builder and importer guards pass these.
LOCK_SECTION_KEY = "section_key"
LOCK_SECTION_ORDER = "section_order"
LOCK_SECTION_ADD_REMOVE = "section_add_remove"
LOCK_SECTION_TIME_LIMIT = "section_time_limit_s"
LOCK_SECTION_RULES = "section_rules"
LOCK_NAVIGATION = "navigation"
LOCK_PRESET = "preset"
LOCK_SCHEME_VERSION = "grading_scheme_version_id"
LOCK_RESULT_VIEW = "result_view"
LOCK_IMPORTER_PROFILE = "importer_profile"

ALL_LOCK_FIELDS = frozenset({
    LOCK_SECTION_KEY, LOCK_SECTION_ORDER, LOCK_SECTION_ADD_REMOVE, LOCK_SECTION_TIME_LIMIT, LOCK_SECTION_RULES,
    LOCK_NAVIGATION, LOCK_PRESET, LOCK_SCHEME_VERSION, LOCK_RESULT_VIEW, LOCK_IMPORTER_PROFILE,
})
# --- Phase 7b S1 begin --- (PHASE_7B_DESIGN 5.4: exam templates can lock the display mode; ORT locks it too)
LOCK_DISPLAY_MODE = "display_mode"
ALL_LOCK_FIELDS = ALL_LOCK_FIELDS | {LOCK_DISPLAY_MODE}
# --- Phase 7b S1 end ---
# --- Phase 8a S1 begin --- (PHASE_8A_DESIGN 5.5, 6.5, 13: the ORT template (lock_scope = ALL_LOCK_FIELDS) fixes the
# course home kind and its preset exams are never module-gated)
LOCK_HOME_KIND = "home_kind"
LOCK_GATING = "gating"
ALL_LOCK_FIELDS = ALL_LOCK_FIELDS | {LOCK_HOME_KIND, LOCK_GATING}
# Course-level locks: not assessment fields, so exam-template `lock_scope` keys never cover them.
COURSE_LEVEL_LOCK_FIELDS = frozenset({LOCK_HOME_KIND, LOCK_GATING})
# --- Phase 8a S1 end ---


@dataclass(frozen=True)
class CourseTemplate:
    key: Optional[str]
    version: Optional[int]
    title_key: str
    assessment_presets: tuple[str, ...]
    importer_profiles: tuple[str, ...]
    section_keys: tuple[str, ...]
    scheme_version_by_preset: dict = field(default_factory=dict, hash=False)
    result_view: Literal["general", "ort"] = "general"
    passage_display: Literal["plain", "numbered"] = "plain"
    lock_scope: frozenset = frozenset()
    default_settings: dict = field(default_factory=dict, hash=False)
    seed: Optional[Callable[..., Any]] = None
    # Reserved for exam templates (Phase 7b, EXAM_TEMPLATES_DESIGN 2); empty in 6a.
    exam_template_keys: tuple[str, ...] = ()
    # --- Phase 8a S1 begin --- (PHASE_8A_DESIGN 5.5)
    # `courses.home_kind` written by create_course; existing rows keep the server default 'assignments'.
    default_home_kind: Literal["modules", "page", "assignments"] = "assignments"
    # Optional seeding of modules on course creation (`(db, course) -> None`); None for both templates in 8a.
    default_structure: Optional[Callable[..., None]] = None
    # --- Phase 8a S1 end ---
    # --- Phase 10 S1 --- (PHASE_10_DESIGN 2: question types this template refuses; ORT refuses the structured ones)
    refused_question_types: tuple[str, ...] = ()
    # --- Exam prep S2 begin --- (docs/state/ROADMAP.md S2: the students' course page layout)
    # `exam_prep`: students open the course on the exam-prep page (goal, history, section bars, next, library).
    student_layout: Literal["standard", "exam_prep"] = "standard"
    # The preset whose scaled result is "the exam score" (history, latest score, the target's range) and the section
    # keys of its bars, in display order. Only read when `student_layout == "exam_prep"`.
    exam_prep_preset: Optional[str] = None
    exam_prep_sections: tuple[str, ...] = ()
    # --- Exam prep S2 end ---
    # G1 (COURSE_GENERALITY_AUDIT 4.2): the exam profile (parts, lesson subjects, mock preset); None = no profile
    profile: Optional["ExamProfile"] = None
    # ORT subject tests S2 (docs/designs/ort-subject-tests.md 3.1): the exam family the template belongs to (ORT and
    # ort_subject: "ort"); `courses.exam_family` of a new course and `registry.is_ort_course` read it
    exam_family: Optional[str] = None
    # a template whose profile depends on the course (ort_subject: one profile per subject); `(course) -> profile`
    profile_resolver: Optional[Callable[..., Optional["ExamProfile"]]] = None

    def profile_of(self, course) -> Optional["ExamProfile"]:
        """The course's exam profile: the template's own unless it resolves one per course."""
        if self.profile_resolver is not None:
            return self.profile_resolver(course)
        return self.profile

    def locks(self, field_name: str) -> bool:
        return field_name in self.lock_scope

    def allows_preset(self, preset: str) -> bool:
        return preset in self.assessment_presets
