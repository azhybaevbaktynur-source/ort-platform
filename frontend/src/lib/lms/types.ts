import type { StorageLevel } from "./storage";
import type { HomeTeacherApplicationOut } from "./homeTypes";
import type { ExamProfileOut } from "./profile";
// TypeScript mirrors of the Phase 1 API schemas (docs/archive/2026-10-22_PHASE_1_DESIGN.md section 5).
// Single source of truth for S4 and S5.

export type Lang = "en" | "ru" | "ky";
export const LMS_LANGS: Lang[] = ["en", "ru", "ky"];

export type LocalizedText = Partial<Record<Lang, string>>;

export type TeacherStatus = "none" | "pending" | "approved" | "revoked";
export type CourseStatus = "draft" | "published" | "concluded";
export type CourseRole = "teacher" | "assistant" | "student";
export type EnrollmentState = "active" | "removed" | "invited" | "completed" | string;
export type EnrollmentMode = "invite_code" | "closed" | "open" | "form_auto" | "form_review";
export type Visibility = "private" | "catalog";
export type TeacherRequestStatus = "pending" | "approved" | "rejected" | "cancelled";

export interface PageOut<T> {
  items: T[];
  next_cursor: string | null;
}

// 5.1 Me and teacher requests
export interface MeOut {
  id: string;
  email: string;
  display_name: string | null;
  locale: Lang;
  is_platform_admin: boolean;
  teacher_status: TeacherStatus;
  can_create_courses: boolean;
  /** Phase 6 S8: teaches somewhere (approved, org teacher/admin, or course staff); shows the Teaching area. */
  is_teacher: boolean;
  /** UX rework 2: the header's areas come from this one answer. */
  admin_organizations: { id: string; name: string }[];
  is_guardian: boolean;
  has_student_enrollments?: boolean; // Owner feedback 2026-11-08 (item 2): shows Learning to people who also teach
  /** Item 2: the home's "application approved" line, for an approved teacher without Learning (null otherwise). */
  teacher_application?: HomeTeacherApplicationOut | null;
}
export interface MePatchIn {
  locale: Lang;
}
/** The application form (docs/archive/2026-11-03_ACCOUNTS.md B). */
export interface TeacherRequestIn {
  applicant_name: string;
  school: string;
  subject: string;
  phone: string;
  message?: string;
  /** Only an account with no age band sends these two. */
  age_confirmed?: boolean;
  policy_version_ids?: string[];
}
export interface MyTeacherRequestOut {
  id: string;
  message: string | null;
  status: TeacherRequestStatus;
  reason: string | null;
  created_at: string;
  decided_at: string | null;
  applicant_name: string | null;
  school: string | null;
  subject: string | null;
  phone: string | null;
  /** Rejected rows only: when the person may apply again. */
  reapply_available_at: string | null;
}

// 5.2 Courses
export interface UserBrief {
  id: string;
  display_name: string | null;
  email: string;
}

export interface CourseCard {
  id: string;
  title: LocalizedText;
  description?: LocalizedText | null;
  /** root organization; null for a personal one */
  organization_display_name?: string | null;
  languages: Lang[];
  default_language: Lang;
  status: CourseStatus;
  my_role: CourseRole | null;
  owner_display_name: string | null;
  starts_at: string | null;
  ends_at: string | null;
  deleted_at?: string | null;
  /** F7a: public WebP cover (16:9, at most 1280 x 720); null: draw the generated default cover. Absent: older backend. */
  cover_url?: string | null;
  /** F7a: published exams with a published version, as the Tests page lists them (no practice quizzes) */
  tests_count?: number;
  /** F7a: lessons (page, file, link) of published modules */
  lessons_count?: number;
  /** F7a: the platform organization's course: no teacher or organization line */
  is_platform_course?: boolean;
  /** S9: the card's subject / family mark (absent: older backend) */
  exam_family?: ExamFamily | null;
  subject?: ExamSubject | null;
}

/** F7a: `POST /courses/{id}/cover` (multipart `file`, optional `focus_x` / `focus_y` 0..1); `DELETE` clears it. */
export interface CourseCoverOut {
  cover_url: string;
  asset_id: string;
  width: number;
  height: number;
  deduplicated: boolean;
}

export interface MyEnrollmentOut {
  id: string;
  course_id: string;
  role: CourseRole;
  state: EnrollmentState;
  activated_at: string | null;
  /** Phase 6b: set by getCourse when the viewer has no enrollment (org/platform admin reading the course). */
  read_only?: boolean;
}

export interface CourseStudentOut {
  id: string;
  title: LocalizedText;
  description: LocalizedText | null;
  languages: Lang[];
  default_language: Lang;
  status: CourseStatus;
  starts_at: string | null;
  ends_at: string | null;
  owner_display_name: string | null;
  my_enrollment: MyEnrollmentOut;
  /** F7a: the course page banner; null: generated default cover (absent: older backend) */
  cover_url?: string | null;
  /** F7: the platform organization's course (cover: platform admins only; default cover: the platform mark) */
  is_platform_course?: boolean;
}

export interface CourseStaffOut extends CourseStudentOut {
  join_code: string;
  enrollment_mode: EnrollmentMode;
  enrollment_limit: number | null;
  visibility: Visibility;
  /** Step 3b S1: the course's place in the platform catalog list (staff only; absent: older backend). */
  listing?: CourseListingOut | null;
  active_student_count: number;
  owner: UserBrief;
  is_owner: boolean;
  created_at: string;
  updated_at: string;
  published_at: string | null;
  concluded_at: string | null;
  /** Phase 8b S5: set when the course is an exam template's hidden sandbox (sample quiz + previews). */
  sandbox_for_template_id?: string | null;
  /** Accounts: the People page offers the organization's roster import for this course (decided by the server). */
  can_import_roster?: boolean;
}

/** Either serializer; discriminate with `isStaffCourse`. */
export type CourseOut = CourseStaffOut | CourseStudentOut;

export function isStaffCourse(c: CourseOut): c is CourseStaffOut {
  return "join_code" in c;
}

export interface CourseCreateIn {
  title: LocalizedText;
  description?: LocalizedText | null;
  languages: Lang[];
  default_language: Lang;
  enrollment_mode?: EnrollmentMode; // Phase 9 S1: five modes (form modes: 422 form_required at create)
  enrollment_limit?: number | null;
  starts_at?: string | null;
  ends_at?: string | null;
}

export interface CourseUpdateIn {
  title?: LocalizedText;
  description?: LocalizedText | null;
  languages?: Lang[];
  default_language?: Lang;
  enrollment_mode?: EnrollmentMode; // Phase 9 S1 (form modes need an active form and visibility catalog)
  enrollment_limit?: number | null;
  starts_at?: string | null;
  ends_at?: string | null;
  visibility?: Visibility;
}

export interface JoinIn {
  code: string;
}
export interface JoinOut {
  course: CourseCard;
  enrollment: MyEnrollmentOut;
  already_enrolled: boolean;
}
export interface TransferIn {
  new_owner_user_id: string;
}
export interface JoinCodeOut {
  join_code: string;
}

export interface RosterEntryOut {
  enrollment_id: string;
  user: UserBrief;
  role: CourseRole;
  state: EnrollmentState;
  source: string;
  activated_at: string | null;
  removed_at: string | null;
  is_owner: boolean;
}
export interface StaffPublicOut {
  display_name: string;
  role: CourseRole;
}
export interface AddStaffIn {
  email: string;
  role: "teacher" | "assistant";
}
export interface RoleChangeIn {
  role: CourseRole;
}

// 5.3 Platform admin (used by S5)
export interface TeacherRequestAdminOut {
  id: string;
  user: UserBrief;
  user_teacher_status: TeacherStatus;
  message: string | null;
  status: TeacherRequestStatus;
  reason: string | null;
  created_at: string;
  decided_at: string | null;
  decided_by: UserBrief | null;
  applicant_name: string | null;
  school: string | null;
  subject: string | null;
  phone: string | null;
  /** Active schools (or the platform) where the applicant is a member, at most 5. */
  teaches_at: string[];
}
export interface AdminUserOut {
  id: string;
  email: string;
  display_name: string | null;
  created_at: string;
  email_verified: boolean;
  is_platform_admin: boolean;
  teacher_status: TeacherStatus;
  disabled_at: string | null;
  disabled_reason: string | null;
  /** S1: two-step login is on. */
  mfa_enabled?: boolean;
  /** S4: the last full sign-in (password or email code, and the two-step login step); never a token refresh. */
  last_login_at?: string | null;
}
/** S4 person page: the other side of an active parent link (display name only). */
export interface LinkedAccountOut { id: string; display_name: string | null }
export interface AdminUserDetailOut extends AdminUserOut {
  owned_courses: CourseCard[];
  active_enrollment_count: number;
  teacher_requests: TeacherRequestAdminOut[];
  /** Who a revoke freezes: the user's personal organization. */
  revoke_impact: { students: number; courses: number };
  // --- S4 person page ---
  age_band?: "under_14" | "14_17" | "18_plus" | null;
  consent_state?: "legacy" | "ok" | "pending_guardian" | "exempt" | "withdrawn";
  consent_due_at?: string | null;
  deleted?: boolean;
  parent_links?: { parents_count: number; parents: LinkedAccountOut[]; children_count: number; children: LinkedAccountOut[] } | null;
  pending_email_change?: { new_email: string; expires_at: string; by_admin: boolean } | null;
  /** Item 3: the password (if usable) and the linked Google / Apple accounts. */
  sign_in_methods?: { method: "password" | "google" | "apple"; linked_at?: string | null }[];
  /** Step 3b S3: the «Преподавание» card; null when the person does not teach. */
  teaching?: TeacherRowOut | null;
}
/** Step 3b S3 (CATALOG_AND_TEACHERS_DESIGN 3.2): a row of Admin → Преподаватели (`GET /platform/teachers`). */
export interface TeacherRowOut {
  user: UserBrief;
  /** independent: no school membership; school: school memberships only; both: an independent teacher in a school too. */
  kind: "independent" | "school" | "both";
  teacher_status: TeacherStatus;
  /** At most 3 school names; `school_count` is how many there are. */
  schools: string[];
  school_count: number;
  courses: number;
  students: number;
  listed_courses: number;
  last_login_at: string | null;
  since: string | null;
  disabled: boolean;
  /** Admin review #20: a school admin with no teacher status and no `teacher` membership. */
  org_admin_only?: boolean;
}
/** S4 attempt lookup: where an attempt stands. Never answers, scores or grades. */
export interface AdminAttemptOut {
  id: string;
  course_id: string;
  course_title: LocalizedText;
  course_default_language: Lang;
  assessment_id: string;
  assessment_title: LocalizedText;
  status: "in_progress" | "submitted" | "needs_review" | "graded" | "void";
  is_practice: boolean;
  language: string;
  started_at: string;
  submitted_at: string | null;
  submit_reason: "manual" | "timeout" | "sweep" | "closed" | null;
  item_count: number;
  saved_answers: number;
}
/** Step 3b S1 (CATALOG_AND_TEACHERS_DESIGN 2.3): defined in the dependency-free `listing.ts`. */
import type { ListingMissing, ListingState } from "./listing";
export type { ListingMissing, ListingState };
export interface CourseListingOut {
  state: ListingState;
  requested_at: string | null;
  decided_at: string | null;
  /** The platform admin's note (decline: required); course staff and the admin only. */
  note: string | null;
  /** Title, description, cover or mode edited after the last approval. */
  content_changed: boolean;
}
/** Step 3b S1: one row of `GET /platform/catalog?state=` (Admin → Каталог). */
export interface AdminCatalogRowOut {
  id: string;
  title: LocalizedText;
  default_language: Lang;
  cover_url: string | null;
  owner: UserBrief;
  teacher_kind: "platform" | "independent" | "school";
  /** The root organization's name, schools only. */
  school_name: string | null;
  status: CourseStatus;
  visibility: Visibility;
  enrollment_mode: EnrollmentMode;
  student_count: number;
  tests_count: number;
  lessons_count: number;
  listing: CourseListingOut;
  published_at: string | null;
}
export interface AdminCourseOut {
  id: string;
  /** admin review #13 */
  organization?: { id: string; name: string } | null;
  /** detail only: the normal course page is readable by this admin */
  can_open?: boolean | null;
  title: LocalizedText;
  owner: UserBrief;
  status: CourseStatus;
  visibility: Visibility;
  enrollment_mode: EnrollmentMode;
  /** Step 3b: the catalog listing (replaces `unlisted_by_admin_at`; blocked = «Снят администратором»). */
  listing?: CourseListingOut | null;
  active_student_count: number;
  created_at: string;
  deleted_at: string | null;
  deleted_by_id: string | null;
  /** F7b: the detail only (absent or null in the list) */
  cover_url?: string | null;
  is_platform_course?: boolean | null;
  /** Step 3a S1: the exam group and subject (absent: older backend) */
  exam_family?: string | null;
  subject?: string | null;
}
export interface AuditEntryOut {
  id: string;
  created_at: string;
  actor: UserBrief;
  action: string;
  target_type: string;
  target_id: string;
  reason: string | null;
  details: Record<string, unknown>;
  /** Step 3b S3: an organization target's kind (`personal` is labelled as a teacher's own space). */
  target_kind?: string | null;
  /** Admin review #2: the target, named, with its admin page. */
  target_ref?: AuditRefOut | null;
  /** Admin review #2: ids inside `details` (organization_id, course_id, user_id, ...), named. */
  detail_refs?: Record<string, AuditRefOut>;
}
/** Admin review #2: an object an audit entry mentions. `missing`: it no longer exists. */
export interface AuditRefOut {
  kind: string;
  id: string;
  name?: string | null;
  title?: LocalizedText | null;
  missing: boolean;
  /** user | course | organization | access_batch: the admin page the viewer links to. */
  link_kind?: string | null;
  link_id?: string | null;
}
export interface PlatformSummaryOut {
  pending_teacher_requests: number;
  storage_level: StorageLevel;
}

// Error codes (5.4); frontend keys are lms.errors.<code>
export const LMS_ERROR_CODES = [
  "not_found", "course_not_found", "forbidden", "owner_only", "owner_immutable", "owner_cannot_leave",
  "use_leave", "not_active", "teacher_not_approved", "not_approved_teacher", "invalid_new_owner",
  "join_code_invalid", "join_code_exhausted", "rate_limited", "already_enrolled", "user_not_found",
  "limit_below_current", "invalid_transition", "has_students", "not_deleted",
  "already_deleted", "title_required", "already_teacher", "request_pending", "not_pending",
  "cannot_disable_self", "cannot_disable_admin", "platform_admin_required", "validation_failed",
  "invalid_cursor", "account_disabled", "network", "server_starting", "unknown",
  "bank_not_found", "question_not_found", "passage_not_found", "version_not_found",
  "asset_not_found", "version_conflict", "invalid_question_data", "unsupported_type",
  "asset_not_usable", "image_invalid", "image_too_large", "image_too_many_pixels",
  "storage_quota_exceeded", "storage_full", "language_not_in_course", "translation_language_taken",
  "translation_scope_mismatch", "translation_type_mismatch", "source_conflict", "bank_deleted",
  "passage_in_use", "invalid_move", "import_busy", "length_required",
  "private_storage_unavailable", "passage_deleted", "file_too_large", "assessment_not_found",
  "section_not_found", "item_not_found", "attempt_not_found", "draft_conflict",
  "languages_not_in_course", "too_many_sections", "too_many_items", "section_not_empty",
  "order_mismatch", "preset_rule_locked", "item_type_not_allowed", "item_language_mismatch",
  "item_duplicate", "passage_mismatch", "publish_invalid", "confirm_required", "not_published",
  "attempts_in_progress", "assessment_not_available", "attempts_exhausted",
  "language_not_available", "attempt_closed", "section_closed", "section_not_current",
  "use_submit", "invalid_response", "payload_too_large", "results_not_available",
  "attempt_not_submitted", "points_out_of_range", "after_close_needs_until",
  // Phase 8a S4a: module gating and course home (text in lms.errors.*)
  "module_locked", "prerequisite_invalid", "prerequisite_order", "home_page_invalid",
  // Phase 8a S5: pages, course files and announcements (S3 codes; also in pages/courseFiles/announcements.errors)
  "page_not_found", "page_variant_exists", "course_file_not_found", "announcement_not_found", "folder_invalid",
  "course_files_quota", "page_conflict", "already_published",
  // Phase 8c S1: a write sent in the read-only Student view
  "test_student_forbidden",
  // Accounts: the teacher application and personal organizations
  "reapply_wait", "teacher_age_required", "age_confirmation_required", "personal_org_no_members",
  // Exam prep S2: the exam date (course settings) and the student's target score
  "exam_date_invalid", "exam_date_not_supported", "goal_out_of_range", "exam_prep_not_available",
  // Diagnostic onboarding D5a: the diagnostic set and the study plan
  "diagnostic_missing", "diagnostic_done", "exam_date_past", "module_not_in_plan",
  // S1 admin security: two-step login, platform admins
  "mfa_enrollment_required", "mfa_invalid_code", "mfa_already_enabled", "mfa_setup_missing", "last_platform_admin",
  "already_platform_admin", "not_platform_admin", "target_email_not_verified", "target_disabled", "wrong_password",
  // S3 access: paid exams, activation codes, passes
  "access_required", "code_invalid", "code_no_benefit", "grant_no_benefit", "grant_too_long", "grant_date_passed",
  "grant_length_required", "batch_length_required", "batch_date_passed", "batch_already_revoked", "batch_not_found",
  "activation_code_not_found", "code_not_available", "pass_not_found", "pass_already_revoked",
  // F6 Pro: plans, cancel, settings
  "season_not_set", "season_ended", "pro_not_active", "settings_invalid", "plan_invalid",
  // Finik payments
  "payment_unavailable", "payment_provider_error", "payment_not_found", "plan_unavailable", "plan_price_not_set",
  "pro_too_long",
  // S4 person page: email change, password reset
  "password_incorrect", "email_taken", "email_mailbox_limit", "email_same", "email_change_invalid", "email_change_expired",
  "email_change_conflict", "email_send_failed", "user_deleted", "target_is_platform_admin", "reset_cooldown",
  "email_change_not_found",
  // TEACHER_TO_STUDENT_MAP §2.2: the exam link of a lesson course
  "exam_link_forbidden", "exam_link_not_allowed", "exam_link_target_invalid",
  // fix round 2026-11-12 1b: people who teach cannot join a course as a student
  "teacher_cannot_enroll",
  // step 3b: the catalog listing (courses/ids.py)
  "listing_incomplete", "listing_state", "listing_blocked", "listing_rate_limited", "listing_note_required",
  "listing_not_allowed",
] as const;
export type LmsErrorCode = (typeof LMS_ERROR_CODES)[number];

// --- Phase 6 S4 begin ---
// Phase 6a fields (docs/archive/2026-10-25_PHASE_6_DESIGN.md §2.1, §5.3), merged into the interfaces above
// (declaration merging). Optional so that an older backend without them still works.

/** `CourseOut.template` (null = general course). Read it only through `templateUi()` in templates.ts. */
export interface CourseTemplateOut {
  key: string;
  version: number;
  locked: boolean;
  result_view: "general" | "ort";
  passage_display: "plain" | "numbered";
  section_keys: string[];
  assessment_presets: string[];
  importer_profiles: string[];
  title_key: string;
  /** Exam prep S2: `exam_prep` opens the students' course page on the exam-prep page (optional: older backend). */
  student_layout?: "standard" | "exam_prep";
  /** ORT subject tests S2 (docs/designs/ort-subject-tests.md §3.7): the template's exam family (`ort` for both ORT
   * templates); the frontend checks the family, never the key (optional: older backend). */
  family?: string | null;
  /** ORT subject tests S2: an `ort_subject` course's one subject section key (read-only); null elsewhere. */
  subject_key?: string | null;
}

export interface CourseStudentOut {
  organization_id?: string | null;
  organization_name?: string | null;
  /** `undefined` = backend without templates (today's behaviour); `null` = general course. */
  template?: CourseTemplateOut | null;
}

export interface CourseCreateIn {
  organization_id?: string;
  owner_id?: string;
  template_key?: string | null;
}
// --- Phase 6 S4 end ---

// --- Phase 8a S4a begin --- (course home and student tabs, docs/archive/2026-10-28_PHASE_8A_DESIGN.md 5.5, 8.2; optional so an
// older backend keeps today's layout)
export type HomeKind = "modules" | "page" | "assignments";

/** Which student tabs have published content (three EXISTS on the server). */
export interface CourseFeaturesOut {
  modules: boolean;
  files: boolean;
  announcements: boolean;
  /** Phase 10: a live, published practice quiz exists (optional: older backend). */
  practice?: boolean;
  /** Step 3a S1 (STUDENT_IA_DESIGN §6.2.1): «Тесты» (a published test of an exam course, a visible quiz otherwise) and
   * «Задания» (a visible non-quiz assignment), for every course (optional: older backend). */
  tests?: boolean;
  hand_ins?: boolean;
  /** Lesson course requests C2: a published lesson quiz in a published module (optional: older backend). */
  lesson_quizzes?: boolean;
}

export interface CourseStudentOut {
  /** `undefined` (older backend) behaves as `assignments`: today's course home. */
  home_kind?: HomeKind;
  home_page_id?: string | null;
  features?: CourseFeaturesOut;
}

export interface CourseUpdateIn {
  home_kind?: HomeKind;
  home_page_id?: string | null;
  /** Exam prep S2: exam-prep courses only; null clears it. */
  exam_date?: string | null;
}

/** Exam prep S2: the course's exam date (ISO date), only on exam-prep courses. */
export interface CourseStudentOut {
  exam_date?: string | null;
}

// G1 (COURSE_GENERALITY_AUDIT §4.4): the course's exam profile (a lesson course linked to an exam gets the exam's);
// null = a teacher course. Read it through `useProfile()` (lib/lms/profile.ts).
export interface CourseStudentOut {
  profile?: ExamProfileOut | null;
}

// Step 3a S1 (STUDENT_IA_DESIGN §6.1): the exam group of a course (null = «Другие курсы») and its subject (null = the
// family's main course). Set by a platform admin on a platform course only; labels `exam.family.*`, `exam.subject.*`.
export type ExamFamily = "ort" | "nct";
export const EXAM_FAMILIES: readonly ExamFamily[] = ["ort", "nct"];
export type ExamSubject =
  | "math" | "physics" | "chemistry" | "biology" | "history" | "geography" | "kyrgyz" | "russian" | "english"
  | "literature";
export const EXAM_SUBJECTS: readonly ExamSubject[] = [
  "math", "physics", "chemistry", "biology", "history", "geography", "kyrgyz", "russian", "english", "literature",
];
export interface CourseStudentOut {
  exam_family?: ExamFamily | null;
  subject?: ExamSubject | null;
}
export interface CourseUpdateIn {
  exam_family?: ExamFamily | null;
  subject?: ExamSubject | null;
}
// --- Phase 8a S4a end ---

// --- Phase 8c S1 begin --- (PHASE_8C_DESIGN §7: Course page reads; S2 builds the UI on these shapes)
export type UnsortedKind = "assignment" | "page" | "file";

export interface UnsortedVariantOut {
  id: string;
  language: Lang;
}

/** A live assignment, page group or course file that no live item of a live module references. */
export interface UnsortedItemOut {
  kind: UnsortedKind;
  id: string;
  /** LocalizedText for assignments; a plain string for pages (the listed variant's title) and files. */
  title: LocalizedText | string;
  published: boolean;
  assignment_kind?: "none" | "text" | "file" | "quiz" | null;
  assessment_id?: string | null;
  language?: Lang | null;
  translation_group_id?: string | null;
  variants?: UnsortedVariantOut[] | null;
  folder?: string | null;
  updated_at?: string | null;
}

export interface UnsortedPageOut {
  items: UnsortedItemOut[];
  next_cursor: string | null;
  total: number;
}

/** `GET /courses/{id}/modules/unsorted`; with `kind` only that page is set. */
export interface UnsortedOut {
  assignments: UnsortedPageOut | null;
  pages: UnsortedPageOut | null;
  files: UnsortedPageOut | null;
}

export interface TodoGradeOut {
  assignment_id: string;
  title: LocalizedText;
  kind: "none" | "text" | "file" | "quiz";
  needs_grading: number;
  oldest_submitted_at: string | null;
}

export interface TodoDraftOut {
  assignment_id: string;
  title: LocalizedText;
  kind: "none" | "text" | "file" | "quiz";
  assessment_id: string | null;
  updated_at: string | null;
}

/** `GET /courses/{id}/todo` (teacher, assistant): at most 10 rows per group plus the totals. */
export interface TodoOut {
  to_grade: TodoGradeOut[];
  to_grade_total: number;
  drafts: TodoDraftOut[];
  drafts_total: number;
  unpublished_modules: number;
  first_unpublished_module_id: string | null;
  active_students: number;
  /** Teachers only (assistants: null). */
  join_code: string | null;
  join_code_active: boolean;
}
// --- Phase 8c S1 end ---

// --- Phase 9 S1 begin --- (docs/archive/2026-10-31_PHASE_9_DESIGN.md §2, §4, §10 "Interfaces fixed by S1"; S2-S4 build on these)

/** Organization kinds; departments sit under a root (depth <= 2), personal organizations are always roots. */
export type OrgKind = "platform" | "school" | "personal" | "department";

/** Fields `OrganizationOut` gains in Phase 9 (merge into `lib/lms/organizations.ts` OrganizationOut in S2). */
export interface OrganizationTreeFields {
  kind: OrgKind;
  /** "<root hex>/<dept hex>/<self hex>": 32 lowercase hex characters per segment. */
  path: string;
  depth: number;
  parent_id: string | null;
}

export interface CatalogDefaults {
  visibility: Visibility;
  enrollment_mode: "invite_code" | "open" | "closed" | "form_review";
}

/** Effective settings of a tree (stored on the root; departments read the root's). */
export interface OrganizationSettings {
  teachers_can_create_courses: boolean;
  bank_sharing_enabled: boolean;
  catalog_defaults: CatalogDefaults;
  /** 30-90 days (D7). */
  application_retention_days: number;
  student_invitations_enabled: boolean;
}
export type OrganizationSettingsIn = Partial<Omit<OrganizationSettings, "catalog_defaults">> & {
  catalog_defaults?: CatalogDefaults;
};

export interface DepartmentOut {
  id: string;
  slug: string;
  name: string;
  parent_id: string | null;
  depth: number;
  path: string;
  courses: number;
  members: number;
  created_at: string;
}

/** Fields `BankOut` (`lib/lms/contentTypes.ts`) gains in Phase 9. */
export type BankVisibility = "private" | "organization";
export interface BankSharingFields {
  visibility: BankVisibility;
  shared_at: string | null;
  copied_from_bank_id: string | null;
  /** `content.permissions.can_edit_bank` for the caller (course staff, or an org admin on a shared bank). */
  can_edit: boolean;
}

export interface SharedBankRowOut {
  id: string;
  title: string;
  description: string | null;
  organization_id: string;
  organization_name: string;
  course_id: string;
  course_title: LocalizedText;
  default_language: Lang | null;
  question_count: number;
  passage_count: number;
  shared_at: string | null;
  shared_by: UserBrief | null;
}

export type RosterKind = "student" | "teacher";
export type RosterStatus = "dry_run" | "applied" | "partial" | "failed";
export type RosterRowResult =
  | "invited" | "added" | "existing_member" | "already_enrolled" | "skipped_open_invitation"
  | "invalid_email" | "duplicate_in_file" | "failed" | "valid";

export interface RosterCounts {
  valid: number;
  invalid: number;
  existing_member: number;
  invited: number;
  skipped_open_invitation: number;
  failed: number;
}

export interface RosterReportRow {
  line: number;
  /** Masked email; the raw address is never stored. */
  email_masked: string;
  result: RosterRowResult;
  error_code: string | null;
}

export interface RosterImportOut {
  id: string;
  organization_id: string;
  kind: RosterKind;
  course_id: string | null;
  department_id: string | null;
  status: RosterStatus;
  file_name: string;
  row_count: number;
  counts: RosterCounts;
  report: RosterReportRow[];
  ignored_columns: string[];
  created_by: UserBrief | null;
  created_at: string;
  applied_at: string | null;
}

export type FormFieldType =
  | "short_text" | "long_text" | "single_choice" | "multi_choice" | "number" | "date" | "email" | "phone";
export type PiiCategory = "none" | "contact" | "personal";
export type FormStatus = "draft" | "active" | "retired";

export interface FormFieldOption {
  key: string;
  label: LocalizedText;
}

export interface FieldIn {
  key: string;
  type: FormFieldType;
  label: LocalizedText;
  help?: LocalizedText | null;
  options?: FormFieldOption[] | null;
  bounds?: { min?: number | null; max?: number | null } | null;
  required?: boolean;
  pii_category: PiiCategory;
  max_len?: number | null;
}

export interface FieldOut {
  id: string;
  key: string;
  type: FormFieldType;
  label: LocalizedText;
  help: LocalizedText | null;
  options: FormFieldOption[] | null;
  bounds: { min?: number | null; max?: number | null } | null;
  required: boolean;
  position: number;
  pii_category: PiiCategory;
  max_len: number | null;
}

export interface EnrollmentFormOut {
  id: string;
  course_id: string;
  version: number;
  status: FormStatus;
  title: LocalizedText | null;
  intro: LocalizedText | null;
  answered: boolean;
  fields: FieldOut[];
  created_at: string;
  activated_at: string | null;
  retired_at: string | null;
}

export interface EnrollmentFormIn {
  title?: LocalizedText | null;
  intro?: LocalizedText | null;
  fields?: FieldIn[];
}

/** The active form as the catalog landing and the apply page show it. */
export interface PublicFormOut {
  id: string;
  version: number;
  title: LocalizedText | null;
  intro: LocalizedText | null;
  fields: FieldOut[];
}

export type ApplicationStatus = "pending" | "approved" | "rejected" | "withdrawn";
export type AnswerValue = string | number | string[] | null;

export interface MyApplicationBrief {
  id: string;
  status: ApplicationStatus;
}

/** Lists and every non-staff payload: statuses and counts, never answers. */
export interface ApplicationOut {
  id: string;
  course_id: string;
  form_id: string;
  form_version: number;
  applicant: UserBrief;
  status: ApplicationStatus;
  has_answers: boolean;
  submitted_at: string;
  decided_at: string | null;
  decided_by: UserBrief | null;
  enrollment_id: string | null;
  purged_at: string | null;
}

/** One application for course staff (teacher, assistant): answers rendered with the form's fields. */
export interface ApplicationStaffOut extends ApplicationOut {
  answers: Record<string, AnswerValue> | null;
  fields: FieldOut[];
  decision_note: string | null;
}

/** The applicant's own view (`/me/applications`, submit response). */
export interface ApplicationOwnOut {
  id: string;
  course_id: string;
  course_title: LocalizedText;
  status: ApplicationStatus;
  submitted_at: string;
  decided_at: string | null;
  answers: Record<string, AnswerValue> | null;
  decision_note: string | null;
}

export interface ApplicationSubmitIn {
  form_id: string;
  answers: Record<string, AnswerValue>;
}

export interface DecisionIn {
  note?: string | null;
  send_note?: boolean;
}
// --- Phase 9 S1 end ---
