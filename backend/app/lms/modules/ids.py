"""Stable names shared by every Phase 8a slice (PHASE_8A_DESIGN 2.3-2.9, 5.2, 5.6, 6). Pure constants: no DB, no app
imports. The pages, course files and announcements packages keep their own `ids.py`; the error codes every 8a package
shares are defined here once and re-exported there."""
from __future__ import annotations

# ------------------------------------------------------------------ caps (5.2, 2.3; service, 422 `limit_reached`)
MODULES_PER_COURSE_MAX = 100   # live modules per course
ITEMS_PER_MODULE_MAX = 200     # live items per module
PREREQUISITES_PER_MODULE_MAX = 99  # bounded by MODULES_PER_COURSE_MAX (earlier modules only)
INDENT_MAX = 3
URL_MAX = 2000
MODULE_TITLE_MAX = 200         # per language value (LocalizedText)
REQUIREMENT_THRESHOLD_MAX = 999_999.99  # NUMERIC(8,2)
MIN_PERCENT_MAX = 100
REAPPLY_RATE_PER_HOUR = 10     # per user (7.1)
PROGRESS_RATE_PER_HOUR = 600   # per user, shared `progress_limit` for view + done (6.6)

# ------------------------------------------------------------------ enumerations (CHECKs in models.py / 0012)
ITEM_KINDS = ("page", "file", "assignment", "url", "header", "video")  # video: LESSON_VIDEOS V1 (0036)
TARGET_KINDS = ("page", "file", "assignment", "video")  # items whose target has its own published/deleted state
REQUIREMENT_TYPES = ("view", "mark_done", "submit", "min_score", "min_percent")
ASSIGNMENT_ONLY_REQUIREMENTS = ("submit", "min_score", "min_percent")  # else 422 `requirement_kind_mismatch`
THRESHOLD_REQUIREMENTS = ("min_score", "min_percent")
PROGRESS_EVENTS = ("viewed", "marked_done", "unmarked_done")
MODULE_STATES = ("locked", "unlocked", "started", "completed")
COMPLETION_MODES = ("all", "any")
HOME_KINDS = ("modules", "page", "assignments")
MODULE_TIERS = ("free", "paid")    # F5a: course_modules.access_tier (CHECK in models.py / 0024)
DURATION_S_MIN = 60                # F5a: module_items.duration_s, seconds (1..600 minutes in the editor)
DURATION_S_MAX = 36000
LESSON_KINDS = ("page", "file", "url", "video")  # F5a L2: a lesson; `assignment` items are tests (steps, not lessons)
# items that take a typed duration (422 on header / assignment / video: a video item's duration is its file's)
DURATION_KINDS = ("page", "file", "url")
DEFAULT_HOME_KIND = "assignments"  # server default of courses.home_kind: today's layout

# Submission states that satisfy `submit` / `min_*` (6.2 step 4)
SUBMIT_MET_STATES = ("pending_review", "graded", "excused")

# ------------------------------------------------------------------ lock reasons (6.5, `details.reasons[].kind`)
REASON_UNLOCK_AT = "unlock_at"
REASON_PREREQUISITE = "prerequisite"
REASON_SEQUENTIAL = "sequential"
LOCK_REASON_KINDS = (REASON_UNLOCK_AT, REASON_PREREQUISITE, REASON_SEQUENTIAL)
# F5a: `ItemStudentOut.locked_reason` (a module rule vs a Pro module without a pass)
REASON_MODULE = "module"
REASON_ACCESS = "access_required"

# ------------------------------------------------------------------ staff outline warnings (5.2; computed)
W_TARGET_UNPUBLISHED = "target_unpublished"
W_TARGET_DELETED = "target_deleted"
W_PREREQUISITE_UNPUBLISHED = "prerequisite_unpublished"
W_PREREQUISITE_DELETED = "prerequisite_deleted"
W_REQUIREMENT_ON_UNPUBLISHED_TARGET = "requirement_on_unpublished_target"
W_UNLOCK_IN_PAST_WITH_LOCKED_STUDENTS = "unlock_in_past_with_locked_students"  # placeholder, none in 8a
W_FIRST_MODULE_PRO = "first_module_pro"  # SUBSCRIPTION_DESIGN §12.3.2: no free preview
WARNING_CODES = (
    W_TARGET_UNPUBLISHED, W_TARGET_DELETED, W_PREREQUISITE_UNPUBLISHED, W_PREREQUISITE_DELETED,
    W_REQUIREMENT_ON_UNPUBLISHED_TARGET, W_UNLOCK_IN_PAST_WITH_LOCKED_STUDENTS, W_FIRST_MODULE_PRO,
)

# ------------------------------------------------------------------ prerequisite_invalid reasons (2.4)
PREREQ_NOT_SAME_COURSE = "not_same_course"
PREREQ_NOT_EARLIER = "not_earlier"
PREREQ_DELETED = "deleted"
PREREQ_INVALID_REASONS = (PREREQ_NOT_SAME_COURSE, PREREQ_NOT_EARLIER, PREREQ_DELETED)

# ------------------------------------------------------------------ error codes (5.6; HTTP as noted)
# 422
E_PREREQUISITE_INVALID = "prerequisite_invalid"      # details {module_id, prerequisite_module_id, reason}
E_PREREQUISITE_ORDER = "prerequisite_order"          # details: the pairs an order would break
E_REQUIREMENT_KIND_MISMATCH = "requirement_kind_mismatch"
E_URL_INVALID = "url_invalid"
E_LANGUAGE_NOT_IN_COURSE = "language_not_in_course"
E_HOME_PAGE_INVALID = "home_page_invalid"
E_LIMIT_REACHED = "limit_reached"
E_ORDER_INCOMPLETE = "order_incomplete"
# 409
E_TEMPLATE_LOCKED = "template_locked"
E_ALREADY_PUBLISHED = "already_published"
E_PAGE_CONFLICT = "page_conflict"                    # pages and announcements: stale `rev`
# 413
E_PAYLOAD_TOO_LARGE = "payload_too_large"
E_COURSE_FILES_QUOTA = "course_files_quota"          # details {used, max}
# 423
E_MODULE_LOCKED = "module_locked"                    # details {module_id, module_title, reasons}
# 507
E_STORAGE_FULL = "storage_full"

ERROR_CODES = (
    E_PREREQUISITE_INVALID, E_PREREQUISITE_ORDER, E_REQUIREMENT_KIND_MISMATCH, E_URL_INVALID,
    E_LANGUAGE_NOT_IN_COURSE, E_HOME_PAGE_INVALID, E_LIMIT_REACHED, E_ORDER_INCOMPLETE, E_TEMPLATE_LOCKED,
    E_ALREADY_PUBLISHED, E_PAGE_CONFLICT, E_PAYLOAD_TOO_LARGE, E_COURSE_FILES_QUOTA, E_MODULE_LOCKED, E_STORAGE_FULL,
)
HTTP_STATUS = {
    E_PREREQUISITE_INVALID: 422, E_PREREQUISITE_ORDER: 422, E_REQUIREMENT_KIND_MISMATCH: 422, E_URL_INVALID: 422,
    E_LANGUAGE_NOT_IN_COURSE: 422, E_HOME_PAGE_INVALID: 422, E_LIMIT_REACHED: 422, E_ORDER_INCOMPLETE: 422,
    E_TEMPLATE_LOCKED: 409, E_ALREADY_PUBLISHED: 409, E_PAGE_CONFLICT: 409, E_PAYLOAD_TOO_LARGE: 413,
    E_COURSE_FILES_QUOTA: 413, E_MODULE_LOCKED: 423, E_STORAGE_FULL: 507,
}

# ------------------------------------------------------------------ audit actions
AUDIT_MODULE_REAPPLY = "module.reapply"

# --- STUDENT_STEP1 S1 begin --- (docs/phases/STUDENT_STEP1_DESIGN.md 2, 4.2: stages, subjects, lesson units)
MODULE_SUBJECTS = ("math", "analogies", "reading", "grammar", "general")  # CHECK in models.py / 0039
SUBJECT_GENERAL = "general"
# G0 (COURSE_GENERALITY_AUDIT 4.2, 6): exam profiles with lesson subjects, by template key (G1 moves this into the
# profile). Only a course resolving to one of these has module subjects (`modules/plan.subject_profile`).
SUBJECT_PROFILE_ORT = "ort"
SUBJECT_PROFILES = {SUBJECT_PROFILE_ORT: MODULE_SUBJECTS}
STAGES_PER_COURSE_MAX = 30     # stages per course (422 `limit_reached`)
STAGE_TITLE_MAX = 200          # per language value (LocalizedText)
INLINE_MAX_QUESTIONS = 10      # a lesson check answered inline on the lesson page (S2)
# 4.2: the first word of a module title without a stored subject (pre-step-1 content); anything else -> general
SUBJECT_FALLBACK_WORDS = {
    "математика": "math", "math": "math", "mathematics": "math",
    "аналогии": "analogies", "аналогиялар": "analogies", "analogies": "analogies",
    "чтение": "reading", "окуу": "reading", "reading": "reading",
    "грамматика": "grammar", "grammar": "grammar",
}
# `module_items.lesson_item_id` (422 `lesson_link_invalid`, `details.reason`)
LINK_SELF = "self"
LINK_NOT_SAME_MODULE = "not_same_module"
LINK_OWNER_NOT_PAGE = "owner_not_page"
LINK_OWNER_ATTACHED = "owner_attached"
LINK_KIND_NOT_ATTACHABLE = "kind_not_attachable"
LINK_OWNER_HAS_VIDEO = "owner_has_video"
LINK_OWNER_HAS_CHECK = "owner_has_check"
LINK_INVALID_REASONS = (LINK_SELF, LINK_NOT_SAME_MODULE, LINK_OWNER_NOT_PAGE, LINK_OWNER_ATTACHED,
                        LINK_KIND_NOT_ATTACHABLE, LINK_OWNER_HAS_VIDEO, LINK_OWNER_HAS_CHECK)
E_LESSON_LINK_INVALID = "lesson_link_invalid"  # 422
E_LESSON_LINKED = "lesson_linked"              # 409: a cross-module move, or placement tests of an attached check
E_STAGE_NOT_FOUND = "stage_not_found"          # 404
E_STAGE_OTHER_COURSE = "stage_other_course"    # 422
E_SUBJECT_NOT_AVAILABLE = "subject_not_available"  # 422 (G0): a subject on a course without a subject profile
ERROR_CODES = ERROR_CODES + (E_LESSON_LINK_INVALID, E_LESSON_LINKED, E_STAGE_NOT_FOUND, E_STAGE_OTHER_COURSE,
                             E_SUBJECT_NOT_AVAILABLE)
HTTP_STATUS = {**HTTP_STATUS, E_LESSON_LINK_INVALID: 422, E_LESSON_LINKED: 409, E_STAGE_NOT_FOUND: 404,
               E_STAGE_OTHER_COURSE: 422, E_SUBJECT_NOT_AVAILABLE: 422}
# --- STUDENT_STEP1 S1 end ---
