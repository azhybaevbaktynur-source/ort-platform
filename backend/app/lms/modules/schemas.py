"""Modules API shapes (PHASE_8A_DESIGN 7.1, 6.5). S1 defines the shapes and basic field limits; S2 adds the service
validation (same-course targets, caps, prerequisites, `url_invalid`, `requirement_kind_mismatch`, min_percent <= 100
against the item kind) and builds the outputs.

Student models are explicit allow-lists (design 7.3, invariant 9): no `rules_version`, no warnings, no unpublished
modules or items, no `created_by_id`, no other enrollment's rows. Staff and student outputs are distinct classes.

Titles: module titles and `title_override` are LocalizedText (`{lang: str}`). Targets with a plain-string title
(pages, course files) are wrapped as `{language: title}` (a page's own language; a file: the course default language),
so every `title` in these outputs is a LocalizedText dict the client resolves with its usual fallback."""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_validator

from app.lms.assignments.schemas import AssignmentStaffOut
from app.lms.core.types import localized_text
from app.lms.modules import ids

ModuleTitle = localized_text(ids.MODULE_TITLE_MAX)
ItemKind = Literal["page", "file", "assignment", "url", "header", "video"]  # video: LESSON_VIDEOS V1
RequirementType = Literal["view", "mark_done", "submit", "min_score", "min_percent"]
ModuleState = Literal["locked", "unlocked", "started", "completed"]
CompletionMode = Literal["all", "any"]
WarningCode = Literal[
    "target_unpublished", "target_deleted", "prerequisite_unpublished", "prerequisite_deleted",
    "requirement_on_unpublished_target", "unlock_in_past_with_locked_students",
    "first_module_pro",  # §12.3.2
]
LockReasonKind = Literal["unlock_at", "prerequisite", "sequential"]
AccessTier = Literal["free", "paid"]                      # F5a: Pro module
ItemLockedReason = Literal["module", "access_required"]   # F5a
DurationS = Optional[Annotated[int, Field(ge=ids.DURATION_S_MIN, le=ids.DURATION_S_MAX)]]  # F5a: seconds
Subject = Literal[ids.MODULE_SUBJECTS]  # STUDENT_STEP1: course_modules.subject (G1: the exam profiles' subject keys)
StageTitle = localized_text(ids.STAGE_TITLE_MAX)

_TARGET_FIELDS = {"page": "page_id", "file": "file_id", "assignment": "assignment_id", "url": "url",
                  "video": "video_id"}


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --------------------------------------------------------------------------- inputs

class TopicLinkIn(_In):
    """D1 (DIAGNOSTIC_ONBOARDING_DESIGN C.3): one topic of a module or a lesson with its role: `primary` = teaches it,
    `secondary` = mentions or uses it (the service refuses another role: 422 `topic_invalid`)."""
    topic_id: uuid.UUID
    role: str = Field("primary", max_length=16)


def _one_topic_field(model):
    if "topics" in model.model_fields_set and "topic_ids" in model.model_fields_set:
        raise ValueError("send either topics or topic_ids")
    return model


class ModuleIn(_In):
    """`POST _C/modules`."""
    title: ModuleTitle
    published: bool = False
    unlock_at: Optional[datetime] = None
    sequential: bool = False
    completion_mode: CompletionMode = "all"
    access_tier: AccessTier = "free"  # F5a: `paid` only in platform courses (service, 422)
    subject: Optional[Subject] = None     # STUDENT_STEP1
    stage_id: Optional[uuid.UUID] = None  # STUDENT_STEP1: a stage of this course (404 / 422 `stage_other_course`)
    # G2: <= 10 live topics of the course's exam profile (422 `topic_invalid`; a course without one: none)
    topic_ids: Optional[list[uuid.UUID]] = Field(None, max_length=50)
    topics: Optional[list[TopicLinkIn]] = Field(None, max_length=50)  # D1: with roles; or `topic_ids` (all primary)

    @model_validator(mode="after")
    def _topics(self):
        return _one_topic_field(self)


class ModuleUpdateIn(_In):
    """`PATCH _C/modules/{mid}`: only the fields sent change; `unlock_at: null` clears the date."""
    title: Optional[ModuleTitle] = None
    published: Optional[bool] = None
    unlock_at: Optional[datetime] = None
    sequential: Optional[bool] = None
    completion_mode: Optional[CompletionMode] = None
    access_tier: Optional[AccessTier] = None  # F5a: never null; `paid` only in platform courses (service, 422)
    subject: Optional[Subject] = None     # STUDENT_STEP1: `null` clears (the title fallback applies again)
    stage_id: Optional[uuid.UUID] = None  # STUDENT_STEP1: `null` detaches (ungrouped)
    # G2: replaces the module's topics; `null` or `[]` clears (422 `topic_invalid`); an archived one already linked stays
    topic_ids: Optional[list[uuid.UUID]] = Field(None, max_length=50)
    # D1: the same with roles `[{topic_id, role}]` (`topic_ids` stays the all-primary shorthand; never both)
    topics: Optional[list[TopicLinkIn]] = Field(None, max_length=50)

    @model_validator(mode="after")
    def _not_null(self):
        for f in ("title", "published", "sequential", "completion_mode", "access_tier"):
            if f in self.model_fields_set and getattr(self, f) is None:
                raise ValueError(f"{f} cannot be null")
        return _one_topic_field(self)


class OrderIn(_In):
    """`PUT _C/modules/order` and `PUT _C/modules/{mid}/items/order`: every live id exactly once (422
    `order_incomplete` otherwise)."""
    ids: list[uuid.UUID] = Field(max_length=ids.ITEMS_PER_MODULE_MAX)


class PrerequisitesIn(_In):
    """`PUT _C/modules/{mid}/prerequisites`: replaces the set."""
    module_ids: list[uuid.UUID] = Field(default_factory=list, max_length=ids.PREREQUISITES_PER_MODULE_MAX)


class RequirementIn(_In):
    """`PUT .../items/{iid}/requirement` (and `ItemIn.requirement`). `threshold` iff `min_score|min_percent`."""
    type: RequirementType
    threshold: Optional[Decimal] = Field(default=None, ge=0, le=Decimal("999999.99"), decimal_places=2)

    @model_validator(mode="after")
    def _threshold(self):
        needs = self.type in ids.THRESHOLD_REQUIREMENTS
        if needs and self.threshold is None:
            raise ValueError(f"threshold is required for {self.type}")
        if not needs and self.threshold is not None:
            raise ValueError(f"threshold is not allowed for {self.type}")
        if self.type == "min_percent" and self.threshold is not None and self.threshold > ids.MIN_PERCENT_MAX:
            raise ValueError("min_percent threshold must be at most 100")
        return self


class ItemIn(_In):
    """`POST _C/modules/{mid}/items`. Exactly the target field of `kind` is set (`header`: none). The service checks
    that the target belongs to the course (404), the `http(s)` scheme of `url` (422 `url_invalid`) and that
    `submit|min_*` sit on an assignment item (422 `requirement_kind_mismatch`); a header takes no requirement."""
    kind: ItemKind
    page_id: Optional[uuid.UUID] = None
    file_id: Optional[uuid.UUID] = None
    assignment_id: Optional[uuid.UUID] = None
    url: Optional[str] = Field(default=None, min_length=1, max_length=ids.URL_MAX)
    video_id: Optional[uuid.UUID] = None  # LESSON_VIDEOS V2: a live video of this course (404 `video_not_found`)
    title_override: Optional[ModuleTitle] = None
    indent: int = Field(default=0, ge=0, le=ids.INDENT_MAX)
    published: bool = False
    position: Optional[int] = Field(default=None, ge=1)  # None = append at the end
    requirement: Optional[RequirementIn] = None
    duration_s: DurationS = None  # F5a: page / file / url only (service, 422 `loc=["duration_s"]`)
    lesson_item_id: Optional[uuid.UUID] = None  # STUDENT_STEP1: attach to a page item of this module (422 reasons)

    @model_validator(mode="after")
    def _target(self):
        want = _TARGET_FIELDS.get(self.kind)
        for f in _TARGET_FIELDS.values():
            value = getattr(self, f)
            if f == want and value is None:
                raise ValueError(f"{f} is required for kind {self.kind}")
            if f != want and value is not None:
                raise ValueError(f"{f} is not allowed for kind {self.kind}")
        if self.kind == "header" and self.requirement is not None:
            raise ValueError("a header has no completion requirement")
        return self


class ItemUpdateIn(_In):
    """`PATCH _C/modules/{mid}/items/{iid}`: the kind never changes (delete and add instead); `url` only on a `url`
    item, `video_id` only on a `video` item (replaces the file; same item, progress facts kept) (service).
    `title_override: null` clears the override."""
    title_override: Optional[ModuleTitle] = None
    indent: Optional[int] = Field(default=None, ge=0, le=ids.INDENT_MAX)
    published: Optional[bool] = None
    url: Optional[str] = Field(default=None, min_length=1, max_length=ids.URL_MAX)
    duration_s: DurationS = None  # F5a: `null` clears; page / file / url only (service)
    video_id: Optional[uuid.UUID] = None  # LESSON_VIDEOS V2
    lesson_item_id: Optional[uuid.UUID] = None  # STUDENT_STEP1: `null` detaches (an own row again)
    # D1: the lesson's topics (page items only: 422 `item_kind_invalid`; <= 10, 422 `topic_invalid`); `null` or `[]`
    # clears; `topic_ids` is the all-primary shorthand (never both)
    topics: Optional[list[TopicLinkIn]] = Field(None, max_length=50)
    topic_ids: Optional[list[uuid.UUID]] = Field(None, max_length=50)

    @model_validator(mode="after")
    def _not_null(self):
        for f in ("indent", "published", "url", "video_id"):
            if f in self.model_fields_set and getattr(self, f) is None:
                raise ValueError(f"{f} cannot be null")
        return _one_topic_field(self)


class ItemMoveIn(_In):
    """`PUT .../items/{iid}/move`: within or across modules of the same course; positions are re-densed."""
    module_id: uuid.UUID
    position: int = Field(ge=1)


class DoneIn(_In):
    """`POST .../items/{iid}/done`: the student's own checkbox (`marked_done` / `unmarked_done`)."""
    done: bool


# --------------------------------------------------------------------------- shared small outputs

class WarningOut(BaseModel):
    """A computed staff-outline warning (5.2); never stored, never in a student payload."""
    code: WarningCode
    module_id: Optional[uuid.UUID] = None
    item_id: Optional[uuid.UUID] = None


class LockReasonOut(BaseModel):
    """One reason a module or item is locked (6.5): `unlock_at` {at}, `prerequisite` {module_id, title},
    `sequential` {item_id, title}. Titles of published modules/items only."""
    kind: LockReasonKind
    at: Optional[datetime] = None
    module_id: Optional[uuid.UUID] = None
    item_id: Optional[uuid.UUID] = None
    title: Optional[dict] = None


class ModuleLockedDetails(BaseModel):
    """`details` of 423 `module_locked` (6.5)."""
    module_id: uuid.UUID
    module_title: dict
    reasons: list[LockReasonOut] = []


# --------------------------------------------------------------------------- staff outputs

class RequirementStaffOut(BaseModel):
    type: RequirementType
    threshold: Optional[float] = None


class ItemTargetOut(BaseModel):
    """What a staff item points to (kind detail): page language, assignment kind and quiz assessment id."""
    title: Optional[dict] = None
    published: bool = True
    deleted: bool = False
    language: Optional[str] = None            # page
    assignment_kind: Optional[str] = None     # assignment: none | text | file | quiz
    assessment_id: Optional[uuid.UUID] = None  # quiz assignment: opens /assessments/{id}/edit
    placement: Optional[str] = None            # quiz assignment: tests | lesson (LESSON_COURSE_REQUESTS C1)


class TopicLinkOut(BaseModel):
    topic_id: uuid.UUID
    role: str  # primary | secondary


class ItemStaffOut(BaseModel):
    id: uuid.UUID
    module_id: uuid.UUID
    kind: ItemKind
    position: int
    indent: int
    title_override: Optional[dict] = None
    published: bool
    page_id: Optional[uuid.UUID] = None
    file_id: Optional[uuid.UUID] = None
    assignment_id: Optional[uuid.UUID] = None
    url: Optional[str] = None
    video_id: Optional[uuid.UUID] = None      # LESSON_VIDEOS V1
    requirement: Optional[RequirementStaffOut] = None
    target: Optional[ItemTargetOut] = None    # None for url and header
    warnings: list[WarningOut] = []
    duration_s: Optional[int] = None          # F5a
    lesson_item_id: Optional[uuid.UUID] = None  # STUDENT_STEP1: the owner page item (stored)
    topics: list[TopicLinkOut] = []           # D1: the lesson's topics (page items), in topic list order


class ModuleStaffOut(BaseModel):
    id: uuid.UUID
    title: dict
    position: int
    published: bool
    unlock_at: Optional[datetime] = None
    sequential: bool
    completion_mode: CompletionMode
    rules_version: int
    prerequisites: list[uuid.UUID] = []
    items: list[ItemStaffOut] = []
    warnings: list[WarningOut] = []
    deleted_at: Optional[datetime] = None
    access_tier: AccessTier = "free"          # F5a
    duration_s: int = 0                       # F5a: sum over the published (visible) items
    lessons_count: int = 0                    # F5a: published (visible) page / file / url items
    subject: Optional[Subject] = None         # STUDENT_STEP1: stored (no fallback in the staff shape)
    stage_id: Optional[uuid.UUID] = None      # STUDENT_STEP1
    topic_ids: list[uuid.UUID] = []           # G2: the module's exam-profile topics, in topic list order (every role)
    topics: list[TopicLinkOut] = []           # D1: the same with roles


class ModulesStaffOut(BaseModel):
    """`GET _C/modules` for teachers and assistants (no evaluation; `?deleted` may include deleted modules)."""
    modules: list[ModuleStaffOut] = []
    # F5c: the editor shows the Pro switch only where the server accepts `access_tier = paid` (platform courses)
    is_platform_course: bool = False


class QuizItemOut(BaseModel):
    """`POST _C/modules/{mid}/quiz`: the new item, its quiz assignment and the assessment the 7c editor opens."""
    item: ItemStaffOut
    assignment: AssignmentStaffOut
    assessment_id: uuid.UUID


class ReapplyOut(BaseModel):
    cleared_students: int


# --- STUDENT_STEP1 S1 begin --- (STUDENT_STEP1_DESIGN 3: stages)
class StageIn(_In):
    """`POST _C/stages`: `position` None = append at the end."""
    title: StageTitle
    position: Optional[int] = Field(default=None, ge=1)


class StageUpdateIn(_In):
    """`PATCH _C/stages/{sid}`."""
    title: Optional[StageTitle] = None

    @model_validator(mode="after")
    def _not_null(self):
        if "title" in self.model_fields_set and self.title is None:
            raise ValueError("title cannot be null")
        return self


class StageOrderIn(_In):
    """`PUT _C/stages/order`: every stage id exactly once (422 `order_incomplete`)."""
    ids: list[uuid.UUID] = Field(max_length=ids.STAGES_PER_COURSE_MAX)


class StageOut(BaseModel):
    id: uuid.UUID
    position: int
    title: dict
    modules_count: int = 0  # live modules of the stage


class StagesOut(BaseModel):
    stages: list[StageOut] = []
# --- STUDENT_STEP1 S1 end ---


# --------------------------------------------------------------------------- student outputs (allow-lists)

class RequirementStudentOut(BaseModel):
    type: RequirementType
    threshold: Optional[float] = None
    met: bool = False
    best_score_percent: Optional[float] = None


class ItemLinkOut(BaseModel):
    """Where tapping the item goes; exactly the fields of the item's kind are set (header: no link)."""
    page_id: Optional[uuid.UUID] = None
    file_id: Optional[uuid.UUID] = None
    assignment_id: Optional[uuid.UUID] = None
    assessment_id: Optional[uuid.UUID] = None
    assignment_kind: Optional[str] = None
    url: Optional[str] = None
    placement: Optional[str] = None  # quiz assignment: tests | lesson (LESSON_COURSE_REQUESTS C1)


class VideoOut(BaseModel):
    """Student UI U7 (4.4): an allowlisted YouTube / Vimeo `url` item (`modules/video.py`); the client embeds only the
    provider's own player URL built from `id`, never the stored address."""
    provider: Literal["youtube", "vimeo"]
    id: str


class VideoFileOut(BaseModel):
    """LESSON_VIDEOS V3: a platform-hosted video item (unlocked rows only); the client asks `.../play` for the URL."""
    duration_s: int
    has_captions: bool = False


# --- STUDENT_STEP1 S1 begin --- (STUDENT_STEP1_DESIGN 4: the lesson unit on its owner page row)
class LessonCheckOut(BaseModel):
    """The attached lesson check: `points/points_possible` of the latest submission in `SUBMIT_MET_STATES` once its
    grade is released (else null); `questions` = the published version's item count."""
    assessment_id: Optional[uuid.UUID] = None
    questions: Optional[int] = None
    state: Literal["none", "done"] = "none"
    points: Optional[float] = None
    points_possible: Optional[float] = None
    # redesign S4 (docs/designs/student-khan-layout.md §7 Q4): the best released percent of the check (the requirement's
    # best and the latest released submission, both already loaded); the grid's «Проверка на 85%+» band reads it
    best_percent: Optional[float] = None


class LessonOut(BaseModel):
    video_item_id: Optional[uuid.UUID] = None
    video_done: bool = False
    check_item_id: Optional[uuid.UUID] = None
    check: Optional[LessonCheckOut] = None


class StageStudentOut(BaseModel):
    """A stage with at least one visible module; `modules_done` = its modules whose rows are all done."""
    id: uuid.UUID
    position: int
    title: dict
    modules_total: int = 0
    modules_done: int = 0
# --- STUDENT_STEP1 S1 end ---


class ItemStudentOut(BaseModel):
    id: uuid.UUID
    kind: ItemKind
    title: dict
    indent: int
    locked: bool
    requirement: Optional[RequirementStudentOut] = None
    link: Optional[ItemLinkOut] = None
    due_at: Optional[datetime] = None  # UX rework: assignment rows, the student's effective date (never on a locked row)
    video: Optional[VideoOut] = None  # U7: url items only, never on a locked row
    duration_s: Optional[int] = None  # F5a
    done: bool = False                # F5a: decided on the server (design 4); also on a locked row
    locked_reason: Optional[ItemLockedReason] = None  # F5a: why `locked` (a module rule wins over the Pro tier)
    video_file: Optional[VideoFileOut] = None  # LESSON_VIDEOS V3: `video` items only, never on a locked row
    lesson_item_id: Optional[uuid.UUID] = None  # STUDENT_STEP1: an attached row carries its (visible) owner
    lesson: Optional[LessonOut] = None        # STUDENT_STEP1: an unlocked owner page only
    # redesign S4 (§7 Q4, derived, no stored field): not done, but viewed; an owner page also when an attached part
    # was viewed, its video watched or its check has a submission
    started: bool = False
    # redesign S4: a module review quiz («Обзор модуля», the one rule `plans.review.is_review`); also on a locked row
    review: bool = False


class ModuleStudentOut(BaseModel):
    """`state` is None for an org admin (student shape, never evaluated). `lock_reasons` explain a `locked` state
    (same shape as the 423 details)."""
    id: uuid.UUID
    title: dict
    state: Optional[ModuleState] = None
    unlock_at: Optional[datetime] = None
    sequential: bool
    completion_mode: CompletionMode
    current_position: Optional[int] = None
    lock_reasons: list[LockReasonOut] = []
    items: list[ItemStudentOut] = []
    access_tier: AccessTier = "free"  # F5a
    access_locked: bool = False       # F5a: the Pro tier locks this module for the caller
    done: int = 0                     # F5a: done own rows that are not lesson checks (STUDENT_STEP1 1.6)
    total: int = 0                    # F5a: own (not attached) non-header rows that are not lesson checks
    duration_s: int = 0               # F5a: sum of the rows' `duration_s`
    # STUDENT_STEP1: stored, else the title fallback. G0: null (both) in a course without a subject profile
    subject: Optional[Subject] = "general"
    subject_source: Optional[Literal["stored", "title"]] = "title"
    stage_id: Optional[uuid.UUID] = None  # null = ungrouped
    number: int = 0                   # = position; the UI prints it (no title prefix)
    _checks_done: int = PrivateAttr(default=0)   # lesson checks (attached or not) for `ProgressOut`
    _checks_total: int = PrivateAttr(default=0)


class ProgressOut(BaseModel):
    """F5a: the course bar, the same rows as the modules' `done/total` (tests inside modules included)."""
    done: int = 0
    total: int = 0
    duration_s: int = 0
    checks_done: int = 0   # STUDENT_STEP1 1.6: lesson checks (placement lesson), attached or not
    checks_total: int = 0


class ItemRefOut(BaseModel):
    """"Up next" (F5a, design 4): the first visible non-header item in course order that is neither locked (module
    rule or Pro tier) nor done."""
    module_id: uuid.UUID
    module_title: dict
    item_id: uuid.UUID
    kind: ItemKind
    title: dict
    link: Optional[ItemLinkOut] = None


class ModulesStudentOut(BaseModel):
    """`GET _C/modules` for a student (evaluates), an org admin (state None) and `GET _C/modules/progress/{eid}`;
    the facts routes return one `ModuleStudentOut`."""
    modules: list[ModuleStudentOut] = []
    up_next: Optional[ItemRefOut] = None
    progress: ProgressOut = Field(default_factory=ProgressOut)  # F5a
    stages: list[StageStudentOut] = []  # STUDENT_STEP1: by position; [] when the course has none


# --- Phase 8c S1 begin --- (PHASE_8C_DESIGN 7: the "Unsorted" group of the teacher Course page)
UnsortedKind = Literal["assignment", "page", "file"]


class UnsortedVariantOut(BaseModel):
    id: uuid.UUID
    language: str


class UnsortedItemOut(BaseModel):
    """A live assignment, page group or course file that no live item of a live module references. `title` is a
    LocalizedText for assignments and a plain string for pages (the listed variant's) and files."""
    kind: UnsortedKind
    id: uuid.UUID
    title: Union[dict, str]
    published: bool
    assignment_kind: Optional[str] = None        # assignment: none | text | file | quiz
    assessment_id: Optional[uuid.UUID] = None    # quiz assignment
    language: Optional[str] = None               # page: the listed variant's language
    translation_group_id: Optional[uuid.UUID] = None
    variants: Optional[list[UnsortedVariantOut]] = None  # page: every live variant of the group
    folder: Optional[str] = None                 # file
    updated_at: Optional[datetime] = None


class UnsortedPageOut(BaseModel):
    items: list[UnsortedItemOut] = []
    next_cursor: Optional[str] = None
    total: int = 0


class UnsortedOut(BaseModel):
    """`GET _C/modules/unsorted`: one page per kind; with `?kind=` only that kind is set (the others are null)."""
    assignments: Optional[UnsortedPageOut] = None
    pages: Optional[UnsortedPageOut] = None
    files: Optional[UnsortedPageOut] = None
# --- Phase 8c S1 end ---
