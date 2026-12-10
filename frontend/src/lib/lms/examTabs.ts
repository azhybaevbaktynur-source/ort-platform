/**
 * Exam space E2 (docs/designs/exam-space.md B.1 URLs, C.3; owner answer Q10): the four tabs of an exam space,
 * Сегодня · Путь · Тесты · Прогресс, and which one a path belongs to. Dependency-free (structural types only).
 *
 * - The exam's own pages: `""` Сегодня; `/path`, `/lessons`, `/modules`, `/pages` Путь; `/tests`, `/assessments`,
 *   `/attempts`, `/assignments`, `/practice` Тесты; `/progress`, `/analytics`, `/saved`, `/grades` Прогресс; anything
 *   else of the exam (announcements, files) Сегодня.
 * - A linked lesson course's pages (one lesson = one page, rendered inside the exam frame): Путь, except its own
 *   `/analytics`, `/progress`, `/saved` (Прогресс).
 * - `variant`: `full` on the four tab pages of the exam (and their old addresses), `compact` on object pages.
 */

export type ExamTabKey = "today" | "path" | "tests" | "progress";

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
export const EXAM_TAB_ORDER: readonly ExamTabKey[] = ["today", "path", "tests", "progress"];
/** The URL of each tab relative to the exam (Прогресс: today's route; E3 builds the tab). */
export const EXAM_TAB_PATH: Record<ExamTabKey, string> = { today: "", path: "/path", tests: "/tests", progress: "/progress" };

function under(pathname: string, prefix: string): boolean {
  return pathname === prefix || pathname.startsWith(`${prefix}/`);
}

const PROGRESS = ["/progress", "/analytics", "/saved", "/grades"];
const TESTS = ["/tests", "/assessments", "/attempts", "/assignments", "/practice"];
const PATH = ["/path", "/lessons", "/modules", "/pages"];

/** The tab of a path of the exam (`examBase`) or of one of its lesson courses (`lessonBase`); null: elsewhere. */
export function examTabOfPath(pathname: string, examBase: string, lessonBase: string | null = null): ExamTabKey | null {
  if (lessonBase && under(pathname, lessonBase)) {
    return PROGRESS.some((p) => under(pathname, lessonBase + p)) ? "progress" : "path";
  }
  if (!under(pathname, examBase)) return null;
  if (pathname === examBase) return "today";
  if (PATH.some((p) => under(pathname, examBase + p))) return "path";
  if (TESTS.some((p) => under(pathname, examBase + p))) return "tests";
  if (PROGRESS.some((p) => under(pathname, examBase + p))) return "progress";
  return "today";
}

/** The tab pages themselves (the full header): Сегодня, Путь, Тесты, Прогресс and their old addresses. */
function isTabPage(pathname: string, examBase: string): boolean {
  return pathname === examBase || ["/path", "/tests", ...PROGRESS].some((p) => pathname === examBase + p);
}

/**
 * `parent` (lesson course requests C3, one course per exam): the tab an object page declared for itself, used when the
 * path alone cannot tell. A lesson quiz's lobby and result live under the exam's `/assessments` and `/attempts` (Тесты
 * by path) yet belong to the lessons tab once the lessons sit inside the exam course.
 */
export function examTabs(examId: string, pathname: string, t: T, lessonCourseId: string | null = null,
  parent: ExamTabKey | null = null): ExamTabsResult {
  const lang = (pathname.match(LANG_RE) || [])[1] || "ru";
  const examBase = `/${lang}/courses/${examId}`;
  const lessonBase = lessonCourseId ? `/${lang}/courses/${lessonCourseId}` : null;
  const byPath = examTabOfPath(pathname, examBase, lessonBase);
  const active = byPath !== null && parent ? parent : byPath;
  const tabs = EXAM_TAB_ORDER.map((k) => ({
    key: k, href: examBase + EXAM_TAB_PATH[k], label: t(`exam.tabs.${k}`), active: active === k,
  }));
  return { tabs, active, variant: !lessonBase && isTabPage(pathname, examBase) ? "full" : "compact" };
}
