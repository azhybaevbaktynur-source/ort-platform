/**
 * Exam space E2 (docs/designs/exam-space.md B.1 URLs, C.3; owner answer Q10), redesign S1 (UI_CONTRACT §4,
 * docs/designs/student-khan-layout.md §5.1): the five tabs of an exam space, Сегодня · Уроки · Тесты · Повторение ·
 * Прогресс, and which one a path belongs to. Dependency-free (structural types only).
 *
 * - The exam's own pages: `""` Сегодня; `/lessons`, `/path` (old address), `/modules`, `/pages` Уроки; `/tests`,
 *   `/assessments`, `/attempts`, `/assignments`, `/practice` Тесты; `/review`, `/saved` (old address) Повторение;
 *   `/progress`, `/analytics`, `/grades` Прогресс; anything else of the exam (announcements, files) Сегодня.
 * - `variant`: `full` on the five tab pages of the exam (and their old addresses), `compact` on object pages.
 * - ORT subject tests Owner Q4 (docs/designs/ort-subject-tests.md §6, UI_CONTRACT §4, §5.2): a subject test course
 *   without lessons hides Уроки and Повторение (`hiddenExamTabs`); their pages still open by address. Every other
 *   exam keeps the five tabs.
 */

export type ExamTabKey = "today" | "lessons" | "tests" | "review" | "progress";

export interface ExamTab {
  key: ExamTabKey;
  href: string;
  label: string;
  active: boolean;
}

export interface ExamTabsResult {
  tabs: ExamTab[];
  active: ExamTabKey | null;
  variant: "full" | "compact";
}

type T = (key: string, vars?: Record<string, string | number>) => string;

const LANG_RE = /^\/(en|ky|ru)(?=\/|$)/;
export const EXAM_TAB_ORDER: readonly ExamTabKey[] = ["today", "lessons", "tests", "review", "progress"];
/** The URL of each tab relative to the exam. */
export const EXAM_TAB_PATH: Record<ExamTabKey, string> = {
  today: "", lessons: "/lessons", tests: "/tests", review: "/review", progress: "/progress",
};

function under(pathname: string, prefix: string): boolean {
  return pathname === prefix || pathname.startsWith(`${prefix}/`);
}

const PROGRESS = ["/progress", "/analytics", "/grades"];
const REVIEW = ["/review", "/saved"];
const TESTS = ["/tests", "/assessments", "/attempts", "/assignments", "/practice"];
const LESSONS = ["/lessons", "/path", "/modules", "/pages"];

/** Owner Q4: the tabs a subject test course leaves out while it has no lessons (none for any other exam). */
export function hiddenExamTabs(course: { subjectCourse: boolean; hasLessons: boolean }): ExamTabKey[] {
  return course.subjectCourse && !course.hasLessons ? ["lessons", "review"] : [];
}

/** The tab of a path of the exam (`examBase`); null: elsewhere. */
export function examTabOfPath(pathname: string, examBase: string): ExamTabKey | null {
  if (!under(pathname, examBase)) return null;
  if (pathname === examBase) return "today";
  if (LESSONS.some((p) => under(pathname, examBase + p))) return "lessons";
  if (TESTS.some((p) => under(pathname, examBase + p))) return "tests";
  if (REVIEW.some((p) => under(pathname, examBase + p))) return "review";
  if (PROGRESS.some((p) => under(pathname, examBase + p))) return "progress";
  return "today";
}

/** The tab pages themselves (the full header): Сегодня, Уроки, Тесты, Повторение, Прогресс and their old addresses. */
function isTabPage(pathname: string, examBase: string): boolean {
  return pathname === examBase || ["/lessons", "/path", "/tests", ...REVIEW, ...PROGRESS].some((p) => pathname === examBase + p);
}

/**
 * `parent` (lesson course requests C3, one course per exam): the tab an object page declared for itself, used when the
 * path alone cannot tell. A lesson quiz's lobby and result live under the exam's `/assessments` and `/attempts` (Тесты
 * by path) yet belong to the lessons tab once the lessons sit inside the exam course.
 */
export function examTabs(examId: string, pathname: string, t: T, parent: ExamTabKey | null = null,
  hidden: readonly ExamTabKey[] = []): ExamTabsResult {
  const lang = (pathname.match(LANG_RE) || [])[1] || "ru";
  const examBase = `/${lang}/courses/${examId}`;
  const byPath = examTabOfPath(pathname, examBase);
  const active = byPath !== null && parent ? parent : byPath;
  const tabs = EXAM_TAB_ORDER.filter((k) => !hidden.includes(k)).map((k) => ({
    key: k, href: examBase + EXAM_TAB_PATH[k], label: t(`exam.tabs.${k}`), active: active === k,
  }));
  return { tabs, active, variant: isTabPage(pathname, examBase) ? "full" : "compact" };
}
