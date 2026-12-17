"""The locked ORT course template (PHASE_6_DESIGN 5.2, rule A: wrap, never rewrite).

Built only from the existing ORT constants; the ORT code itself stays where it is."""
from __future__ import annotations

from app.lms.assessments.rules import ORT_MAIN_SECTIONS
from app.lms.content.types.structured import STRUCTURED_TYPES
from app.lms.grading.seeds import PRESET_SCHEME_VERSIONS
from app.lms.taxonomy.profiles.ort import ORT_PROFILE
from app.lms.templates.base import ALL_LOCK_FIELDS, CourseTemplate


def _seed(db, **kwargs):
    """`ensure_ort_courses` (app/lms/ort/seed.py), imported late: the seed itself uses the builder."""
    from app.lms.ort.seed import ensure_ort_courses

    return ensure_ort_courses(db, **kwargs)


ORT = CourseTemplate(
    key="ort",
    version=1,
    title_key="templates.ort.title",
    # Owner Q2 2026-12-17 (docs/designs/ort-subject-tests.md 6): subject tests live in the `ort_subject` template's
    # courses; the main ORT course keeps the full mock and the practice bank only (existing rows untouched, A15)
    assessment_presets=("none", ORT_PROFILE.mock_preset),
    importer_profiles=("full_main", "practice_bank"),
    section_keys=tuple(k for k, _ in ORT_MAIN_SECTIONS),
    scheme_version_by_preset={ORT_PROFILE.mock_preset: PRESET_SCHEME_VERSIONS[ORT_PROFILE.mock_preset]},
    result_view="ort",
    passage_display="numbered",
    lock_scope=ALL_LOCK_FIELDS,
    default_settings={},
    seed=_seed,
    # --- Phase 8a S1 begin --- (today's layout; LOCK_HOME_KIND and LOCK_GATING come with ALL_LOCK_FIELDS)
    default_home_kind="assignments",
    default_structure=None,
    # --- Phase 8a S1 end ---
    refused_question_types=STRUCTURED_TYPES,  # Phase 10 S1
    # --- Exam prep S2 --- (owner 2026-11-06: students open ORT courses on the exam-prep page)
    student_layout="exam_prep",
    exam_prep_preset=ORT_PROFILE.mock_preset,
    exam_prep_sections=ORT_PROFILE.part_keys,  # == the ORT_MAIN_SECTIONS keys
    profile=ORT_PROFILE,  # G1
    exam_family="ort",  # ORT subject tests S2
)
