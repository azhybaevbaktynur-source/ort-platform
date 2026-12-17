"""The locked ORT subject test template (docs/designs/ort-subject-tests.md 3.1, slice S2).

One course per subject per language (`template_settings = {language, subject_key}`): only free tests and the
`ort_subject` preset, only the `subject` import profile, the subject's section key. The profile is per course
(`profile_of`: the subject's profile). ORT exam rules stay in `assessments/rules.py`."""
from __future__ import annotations

from app.lms.assessments.rules import ORT_SUBJECT_KEYS
from app.lms.content.types.structured import STRUCTURED_TYPES
from app.lms.grading.seeds import PRESET_SCHEME_VERSIONS
from app.lms.taxonomy.profiles.ort_subject import ORT_SUBJECT_PRESET, profile_of_course
from app.lms.templates.base import ALL_LOCK_FIELDS, CourseTemplate

ORT_SUBJECT_KEY = "ort_subject"
SUBJECT_IMPORT_PROFILE = "subject"
E_SUBJECT_KEY_REQUIRED = "subject_key_required"

# design 3.4 / audit row 13: the course subject (`courses.subject`, `exam_families.SUBJECTS`) of a subject test key in
# a course language; the native language test is the language of the course (ru: Русский язык, ky: Кыргыз тили)
_COURSE_SUBJECT = {"advanced_math": "math", "physics": "physics", "chemistry": "chemistry", "biology": "biology",
                   "history": "history", "english": "english"}
_NATIVE_SUBJECT = {"ru": "russian", "ky": "kyrgyz"}


def course_subject_for(subject_key: str, language: str):
    """`courses.subject` of an `ort_subject` course (None when the language has no native language test)."""
    if subject_key == "native_language":
        return _NATIVE_SUBJECT.get(language)
    return _COURSE_SUBJECT.get(subject_key)


def _seed(db, **kwargs):
    """`ensure_ort_subject_courses` (app/lms/ort/seed.py), imported late like the ORT template's seed."""
    from app.lms.ort.seed import ensure_ort_subject_courses

    return ensure_ort_subject_courses(db, **kwargs)


ORT_SUBJECT = CourseTemplate(
    key=ORT_SUBJECT_KEY,
    version=1,
    title_key="templates.ort_subject.title",
    assessment_presets=("none", ORT_SUBJECT_PRESET),
    importer_profiles=(SUBJECT_IMPORT_PROFILE,),
    section_keys=tuple(ORT_SUBJECT_KEYS),
    scheme_version_by_preset={ORT_SUBJECT_PRESET: PRESET_SCHEME_VERSIONS[ORT_SUBJECT_PRESET]},
    result_view="ort",
    passage_display="numbered",
    lock_scope=ALL_LOCK_FIELDS,
    default_settings={},
    seed=_seed,
    default_home_kind="assignments",
    default_structure=None,
    refused_question_types=STRUCTURED_TYPES,
    student_layout="exam_prep",
    exam_prep_preset=ORT_SUBJECT_PRESET,
    exam_prep_sections=(),  # per course: the profile's one part (`profile_of(course).part_keys`)
    profile=None,
    exam_family="ort",
    profile_resolver=profile_of_course,
)

__all__ = ["ORT_SUBJECT", "ORT_SUBJECT_KEY", "SUBJECT_IMPORT_PROFILE"]
