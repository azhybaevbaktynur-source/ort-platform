// Phase 8a S4a: modules API shapes (docs/archive/2026-10-28_PHASE_8A_DESIGN.md 7.1; backend app/lms/modules/schemas.py).
// Every `title` is a LocalizedText dict (page and file titles are wrapped as `{language: title}` by the server).
import type { AssignmentKind, AssignmentStaffOut } from "./assignmentTypes";
import type { LocalizedText } from "./types";

/** `video`: an MP4 hosted on the platform (LESSON_VIDEOS V1); YouTube / Vimeo stay `url`. */
export type ItemKind = "page" | "file" | "assignment" | "url" | "header" | "video";
export type RequirementType = "view" | "mark_done" | "submit" | "min_score" | "min_percent";
export type ModuleState = "locked" | "unlocked" | "started" | "completed";
export type CompletionMode = "all" | "any";
export type ModuleWarningCode =
  | "target_unpublished" | "target_deleted" | "prerequisite_unpublished" | "prerequisite_deleted"
  | "requirement_on_unpublished_target" | "unlock_in_past_with_locked_students" | "first_module_pro";
export type LockReasonKind = "unlock_at" | "prerequisite" | "sequential";
/** F5a (COURSE_LESSONS_DESIGN 2, 3): Pro module tier; why a student row is locked. */
export type AccessTier = "free" | "paid";
export type ItemLockedReason = "module" | "access_required";
/** Student step 1 (STUDENT_STEP1_DESIGN §2, §4): a module's subject (stored, else the server's fallback from the title).
 * G1: a subject key of the course's exam profile (`course.profile.subjects`, lib/lms/profile.ts). */
export type Subject = string;
/** F5a: `duration_s` range (the editor sends minutes x 60, 1..600 minutes). */
export const DURATION_S_MIN = 60;
export const DURATION_S_MAX = 36000;

export const ITEM_KINDS: ItemKind[] = ["page", "file", "assignment", "url", "header", "video"];
export const THRESHOLD_REQUIREMENTS: RequirementType[] = ["min_score", "min_percent"];

/** Requirement types allowed for an item kind (service rule `requirement_kind_mismatch`; a header has none). */
export function requirementTypesFor(kind: ItemKind): RequirementType[] {
  if (kind === "header") return [];
  if (kind === "assignment") return ["view", "mark_done", "submit", "min_score", "min_percent"];
  return ["view", "mark_done"];
}

// ---- inputs ----
export interface ModuleIn {
  title: LocalizedText;
  published?: boolean;
  unlock_at?: string | null;
  sequential?: boolean;
  completion_mode?: CompletionMode;
  /** F5a: `paid` only in platform courses (422 otherwise) */
  access_tier?: AccessTier;
}
export type ModuleUpdateIn = Partial<ModuleIn>;

export interface RequirementIn {
  type: RequirementType;
  threshold?: number | null;
}

export interface ItemIn {
  kind: ItemKind;
  page_id?: string;
  file_id?: string;
  assignment_id?: string;
  url?: string;
  /** LESSON_VIDEOS V2: a `video` item's course video */
  video_id?: string;
  title_override?: LocalizedText | null;
  indent?: number;
  published?: boolean;
  position?: number;
  requirement?: RequirementIn | null;
  /** F5a: page / file / url only, 60..36000 seconds */
  duration_s?: number | null;
  /** STUDENT_STEP1: attach a video or lesson check to a page item of the module (teacher lesson editor) */
  lesson_item_id?: string | null;
}

export interface ItemUpdateIn {
  /** STUDENT_STEP1: attach to a page item of the module, `null` detaches */
  lesson_item_id?: string | null;
  title_override?: LocalizedText | null;
  indent?: number;
  published?: boolean;
  url?: string;
  /** LESSON_VIDEOS V2: replace a video item's file (same item, progress kept) */
  video_id?: string;
  /** F5a: `null` clears; page / file / url only */
  duration_s?: number | null;
}

// ---- shared ----
export interface ModuleWarningOut {
  code: ModuleWarningCode;
  module_id?: string | null;
  item_id?: string | null;
}

export interface LockReasonOut {
  kind: LockReasonKind;
  at?: string | null;
  module_id?: string | null;
  item_id?: string | null;
  title?: LocalizedText | null;
}

// ---- staff ----
export interface RequirementStaffOut {
  type: RequirementType;
  threshold: number | null;
}

export interface ItemTargetOut {
  title: LocalizedText | null;
  published: boolean;
  deleted: boolean;
  language?: string | null;
  assignment_kind?: AssignmentKind | null;
  assessment_id?: string | null;
  /** Lesson course requests C1: a quiz target's placement */
  placement?: "tests" | "lesson" | null;
}

export interface ItemStaffOut {
  id: string;
  module_id: string;
  kind: ItemKind;
  position: number;
  indent: number;
  title_override: LocalizedText | null;
  published: boolean;
  page_id: string | null;
  file_id: string | null;
  assignment_id: string | null;
  url: string | null;
  /** LESSON_VIDEOS V1 (absent on an older backend) */
  video_id?: string | null;
  requirement: RequirementStaffOut | null;
  target: ItemTargetOut | null;
  warnings: ModuleWarningOut[];
  /** F5a */
  duration_s?: number | null;
}

export interface ModuleStaffOut {
  id: string;
  title: LocalizedText;
  position: number;
  published: boolean;
  unlock_at: string | null;
  sequential: boolean;
  completion_mode: CompletionMode;
  rules_version: number;
  prerequisites: string[];
  items: ItemStaffOut[];
  warnings: ModuleWarningOut[];
  deleted_at: string | null;
  /** F5a: tier, sum of the published items' durations, number of published lessons (page / file / url) */
  access_tier?: AccessTier;
  duration_s?: number;
  lessons_count?: number;
}

export interface ModulesStaffOut {
  modules: ModuleStaffOut[];
  /** F5c: the server accepts `access_tier = paid` here (platform course); the editor shows the Pro switch only then */
  is_platform_course?: boolean;
}

export interface QuizItemOut {
  item: ItemStaffOut;
  assignment: AssignmentStaffOut;
  assessment_id: string;
}

export interface ReapplyOut {
  cleared_students: number;
}

// ---- student (allow-lists) ----
export interface RequirementStudentOut {
  type: RequirementType;
  threshold: number | null;
  met: boolean;
  best_score_percent: number | null;
}

export interface ItemLinkOut {
  page_id?: string | null;
  file_id?: string | null;
  assignment_id?: string | null;
  assessment_id?: string | null;
  assignment_kind?: AssignmentKind | null;
  url?: string | null;
  /** Lesson course requests C1/C3: a quiz with `lesson` opens inside the lesson page, never the lobby */
  placement?: "tests" | "lesson" | null;
}

/** Student UI U7 (§4.4): an allowlisted YouTube / Vimeo url item; the player URL is built from `id` only. */
export interface VideoOut {
  provider: "youtube" | "vimeo";
  id: string;
}

/** LESSON_VIDEOS V3: what a student row says about its hosted video. */
export interface VideoFileOut {
  duration_s: number;
  has_captions: boolean;
}

/** LESSON_VIDEOS V2: a course video (`POST/GET /courses/{c}/videos`). Not the U7 `VideoOut` above. */
export interface CourseVideoOut {
  id: string;
  title: string;
  size_bytes: number;
  sha256: string;
  duration_s: number;
  width: number;
  height: number;
  has_captions: boolean;
  created_at: string;
}

/** LESSON_VIDEOS V3: `GET …/items/{i}/play`, a short-lived address (R2 presigned or the dev stream with a token). */
export interface VideoPlayOut {
  url: string;
  expires_at: string;
  duration_s: number;
  width: number;
  height: number;
  captions_url: string | null;
}

export interface ItemStudentOut {
  id: string;
  kind: ItemKind;
  title: LocalizedText;
  indent: number;
  locked: boolean;
  requirement: RequirementStudentOut | null;
  link: ItemLinkOut | null;
  /** UX rework: assignment rows, the student's own due date (absent on an older backend) */
  due_at?: string | null;
  /** U7: set on unlocked url items that are YouTube / Vimeo videos (absent on an older backend) */
  video?: VideoOut | null;
  /** LESSON_VIDEOS V3: a platform-hosted video, on unlocked `video` rows only (play it through `/play`) */
  video_file?: VideoFileOut | null;
  /** F5a: lesson length; done decided by the server (also on locked rows); why the row is locked */
  duration_s?: number | null;
  done?: boolean;
  locked_reason?: ItemLockedReason | null;
  /** Student step 1 §4: set on a video / check attached to a lesson page (its owner item); absent on an older backend */
  lesson_item_id?: string | null;
  /** Student step 1 §4: on an owner page only (never on a locked row) */
  lesson?: LessonPartsOut | null;
  /** Redesign S4 (§7 Q4): viewed (or a part of the lesson touched) but not done; absent while false on «Уроки» */
  started?: boolean;
  /** Redesign S4: a module review quiz («Обзор модуля», `plans.review`); also on a locked row */
  review?: boolean;
}

/** Student step 1 §4: the check of a lesson; `points` from the latest met submission (`state = "done"`). */
export interface LessonCheckOut {
  assessment_id: string | null;
  questions: number | null;
  state: "none" | "done";
  points: number | null;
  points_possible: number | null;
  /** Redesign S4: the best released percent (0-100), the grid's «Проверка на 85%+» band; absent on an older backend */
  best_percent?: number | null;
}

/** Student step 1 §4: what an owner page says about its attached video and check. */
export interface LessonPartsOut {
  video_item_id: string | null;
  video_done: boolean;
  check_item_id: string | null;
  check: LessonCheckOut | null;
}

export interface ModuleStudentOut {
  id: string;
  title: LocalizedText;
  /** null for an org admin (student shape, never evaluated) */
  state: ModuleState | null;
  unlock_at: string | null;
  sequential: boolean;
  completion_mode: CompletionMode;
  current_position: number | null;
  lock_reasons: LockReasonOut[];
  items: ItemStudentOut[];
  /** F5a: Pro tier and whether it locks this module for the caller; done / total non-header rows; total duration */
  access_tier?: AccessTier;
  access_locked?: boolean;
  done?: number;
  total?: number;
  duration_s?: number;
  /** Student step 1 §4 (absent on an older backend): stored subject or the title fallback; null stage = ungrouped;
   * `number` = position (the UI prints it, the display title carries no «NN.»). G0: both null in a course without
   * lesson subjects (not ORT, not linked to an exam) */
  subject?: Subject | null;
  subject_source?: "stored" | null;
  stage_id?: string | null;
  number?: number;
}

/** Student step 1 §4: a stage of the plan, by position. */
export interface StageStudentOut {
  id: string;
  position: number;
  title: LocalizedText;
  modules_total: number;
  modules_done: number;
}

/** F5a: the course bar. Student step 1 §1.6: `done/total` = own rows that are not lesson checks; `checks_*` = lesson
 * checks (absent on an older backend). */
export interface ProgressOut {
  done: number;
  total: number;
  duration_s: number;
  checks_done?: number;
  checks_total?: number;
}

export interface ItemRefOut {
  module_id: string;
  module_title: LocalizedText;
  item_id: string;
  kind: ItemKind;
  title: LocalizedText;
  link: ItemLinkOut | null;
}

export interface ModulesStudentOut {
  modules: ModuleStudentOut[];
  /** F5a: the first visible non-header item, in course order, that is neither locked nor done */
  up_next: ItemRefOut | null;
  progress?: ProgressOut;
  /** Student step 1 §4: by position; [] when none (absent on an older backend) */
  stages?: StageStudentOut[];
}

/** `GET _C/modules` answers with the staff or the student shape; staff modules carry `rules_version`. */
export type ModulesOut = ModulesStaffOut | ModulesStudentOut;
export function isStaffModules(m: ModulesOut): m is ModulesStaffOut {
  return m.modules.length > 0 ? "rules_version" in m.modules[0] : !("up_next" in m);
}

// ---- pickers (minimal shapes of the pages / course files lists, read by the add-item dialog only) ----
export interface PagePickOut {
  id: string;
  language: string;
  title: string;
  published: boolean;
  deleted_at?: string | null;
}
export interface CourseFilePickOut {
  id: string;
  folder: string;
  title: string;
  published: boolean;
  deleted_at?: string | null;
}

/** Error codes of the modules routes (text in `modules.errors.<code>`). */
export const MODULE_ERROR_CODES = [
  "module_locked", "prerequisite_invalid", "prerequisite_order", "requirement_kind_mismatch", "url_invalid",
  "limit_reached", "order_incomplete", "home_page_invalid", "template_locked",
  "video_invalid", "video_in_use", "captions_invalid", "item_locked",
] as const;
