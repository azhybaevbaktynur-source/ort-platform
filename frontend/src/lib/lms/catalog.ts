// Phase 5 S3: course catalog and one-click open join (docs/archive/2026-10-23_PHASE_5_DESIGN.md section 5).
// Phase 9 S4: search and filters, card extras, the course landing (docs/archive/2026-10-31_PHASE_9_DESIGN.md §4.6).
import { lmsFetch } from "./client";
import { thenMeStale } from "./meStale";
import type {
  ApplicationStatus, CourseRole, EnrollmentMode, EnrollmentState, ExamFamily, ExamSubject, JoinOut, Lang, LocalizedText,
  PageOut, PublicFormOut,
} from "./types";

export interface CatalogEnrollmentOut {
  role: CourseRole;
  state: EnrollmentState;
}

export interface CatalogCourseOut {
  id: string;
  title: LocalizedText;
  description: LocalizedText | null;
  languages: Lang[];
  default_language: Lang;
  enrollment_mode: EnrollmentMode;
  student_count: number;
  my_enrollment: CatalogEnrollmentOut | null;
  /** F7a: public WebP cover (16:9, at most 1280 x 720); null: draw the generated default cover. Absent: older backend. */
  cover_url?: string | null;
  /** F7a: published exams with a published version, as the Tests page lists them (no practice quizzes) */
  tests_count?: number;
  /** F7a: lessons (page, file, link) of published modules */
  lessons_count?: number;
  /** F7: a platform course with a published paid test (the card's "Pro" mark) */
  has_paid_tests?: boolean;
  // --- Phase 9 S4 ---
  /** Root organization of the course's tree. */
  organization_id: string;
  organization_name: string;
  /** what a card shows: null for a personal organization, whose name means nothing to students */
  organization_display_name: string | null;
  owner_display_name: string;
  is_platform_course: boolean;
  has_active_form: boolean;
  my_application: { id: string; status: ApplicationStatus } | null;
  /** Step 3a S1: the family chips and subject sections (absent: older backend) */
  exam_family?: ExamFamily | null;
  subject?: ExamSubject | null;
  /** ORT subject tests S3b: the course template (`ort_subject`: the catalog's «Предметные тесты» group) */
  template_key?: string | null;
}

/** `GET /catalog/courses/{id}`: the same allow-list plus teachers' public names, dates and the active form. */
export interface CourseLandingOut extends CatalogCourseOut {
  teachers: string[];
  starts_at: string | null;
  ends_at: string | null;
  form: PublicFormOut | null;
}

export interface CatalogFilters {
  q?: string;
  language?: Lang | "";
  mode?: EnrollmentMode | "";
  organization_id?: string;
  /** Step 3a S1: one family, or `other` (no family); main courses first, then subject courses */
  exam?: ExamFamily | "other" | "";
}

const enc = encodeURIComponent;

export const listCatalog = (cursor?: string | null, limit = 12, filters: CatalogFilters = {}) =>
  lmsFetch<PageOut<CatalogCourseOut>>("/catalog/courses", {
    params: {
      cursor, limit, q: filters.q?.trim() || undefined, language: filters.language || undefined,
      mode: filters.mode || undefined, organization_id: filters.organization_id || undefined,
      exam: filters.exam || undefined,
    },
  });

// --- Step 3a S1 (STUDENT_IA_DESIGN §4, §6.3): the choose step's reads and its one write ---
export interface ExamCourseOut {
  id: string;
  title: LocalizedText;
  description: LocalizedText | null;
  default_language: Lang;
  /** null = the family's main course */
  subject: ExamSubject | null;
  /** ORT subject tests S2: the course template (absent: older backend) */
  template_key?: string | null;
  lessons_count: number;
  tests_count: number;
  has_paid_tests: boolean;
  /** the caller is already in it */
  enrolled: boolean;
}

/** `GET /catalog/exams`: families with at least one listed, open platform course (main courses first). */
export interface ExamFamilyOut {
  family: ExamFamily;
  courses: ExamCourseOut[];
}

export const listExams = () => lmsFetch<ExamFamilyOut[]>("/catalog/exams");
/** The one cache of `GET /catalog/exams` (5 min, per tab): the top bar's «Обзор» and the home's exam tiles share it. */
export const CATALOG_EXAMS_KEY = "catalog-exams";
export const CATALOG_EXAMS_OPTIONS = { ttl: 300_000, storage: "session" as const };

export const getCourseLanding = (courseId: string) => lmsFetch<CourseLandingOut>(`/catalog/courses/${enc(courseId)}`);

/** Open-mode courses only; any other course answers the same 404 as a bad join code. */
export const joinOpenCourse = (courseId: string) =>
  thenMeStale(lmsFetch<JoinOut>(`/courses/${enc(courseId)}/join`, { method: "POST" }));

export const isActiveMember = (c: Pick<CatalogCourseOut, "my_enrollment">) => c.my_enrollment?.state === "active";

export const isFormMode = (mode: EnrollmentMode) => mode === "form_auto" || mode === "form_review";
