// Redesign S4 (docs/designs/student-khan-layout.md §2.3, §3, §7 Q4): pure helpers of the course grid on «Уроки» and of
// the course menu. Dependency-free (type imports only).
// - One square per lesson in studio order: an own row (not a header, not an attached video or check: the one lesson
//   rule, `lesson_where`) that is neither a lesson check nor a module review; one star per module review
//   (`ItemStudentOut.review`, the server's `plans.review` rule).
// - Square states (§7 Q4): Не начат · Начат (`started`) · Пройден · Проверка на 85%+ (done and the check's best percent
//   in the `acc.high` band, `components/ui/Meter.accuracyBand`) · Закрыт (Pro or a module rule).
// - Modules keep studio order (`number`, UI_CONTRACT §2.1) and group by part (the module subject) in the order the
//   parts first appear.
import type { ItemRefOut, ItemStudentOut, ModuleStudentOut } from "@/lib/lms/modulesTypes";

/** The `acc.high` band starts here (`accuracyBand` in components/ui/Meter.tsx). */
export const HIGH_PERCENT = 85;

export type SquareState = "none" | "started" | "done" | "high" | "locked";

export interface GridSquare {
  mod: ModuleStudentOut;
  item: ItemStudentOut;
  kind: "lesson" | "review";
  /** the lesson's number in its module (1-based); 0 for a review */
  n: number;
  state: SquareState;
  /** closed by the Pro tier (not by a module rule) */
  pro: boolean;
  /** an attached check; its question count when known */
  check: boolean;
  questions: number | null;
  /** the lesson's length: its text plus its attached video */
  duration_s: number;
  /** the attached video's length (0 without one) */
  video_s: number;
}

export interface ModuleGrid {
  mod: ModuleStudentOut;
  lessons: GridSquare[];
  reviews: GridSquare[];
  done: number;
  total: number;
  finished: boolean;
}

export function isDoneRow(item: ItemStudentOut): boolean {
  return item.done ?? !!item.requirement?.met;
}

/** The lock rule of `lessons.ts` `isLocked` (a gating-exempt exam opens inside a locked module). */
export function isLockedRow(mod: ModuleStudentOut, item: ItemStudentOut): boolean {
  const exempt = mod.state === "locked" && !item.locked && item.kind === "assignment" && !!item.link?.assignment_id;
  return item.locked || (mod.state === "locked" && !exempt);
}

function isLessonCheckRow(item: ItemStudentOut): boolean {
  return item.kind === "assignment" && item.link?.placement === "lesson";
}

export function squareState(mod: ModuleStudentOut, item: ItemStudentOut): SquareState {
  const done = isDoneRow(item);
  if (isLockedRow(mod, item) && !done) return "locked";
  if (done) {
    const best = item.lesson?.check?.best_percent;
    return typeof best === "number" && best >= HIGH_PERCENT ? "high" : "done";
  }
  return item.started ? "started" : "none";
}

export function moduleGrid(mod: ModuleStudentOut): ModuleGrid {
  const byId = new Map(mod.items.map((i) => [i.id, i]));
  const own = mod.items.filter((i) => i.kind !== "header" && !i.lesson_item_id);
  const lessons: GridSquare[] = [];
  const reviews: GridSquare[] = [];
  for (const item of own) {
    const locked = isLockedRow(mod, item);
    const pro = locked && item.locked_reason === "access_required";
    if (item.review) {
      reviews.push({ mod, item, kind: "review", n: 0, state: squareState(mod, item), pro, check: false, questions: null,
        duration_s: item.duration_s ?? 0, video_s: 0 });
      continue;
    }
    if (isLessonCheckRow(item)) continue; // an unattached check: its row stays in the lesson list, no square
    const video = item.lesson?.video_item_id ? byId.get(item.lesson.video_item_id) : undefined;
    const videoS = video ? (video.duration_s ?? video.video_file?.duration_s ?? 0) : 0;
    lessons.push({ mod, item, kind: "lesson", n: lessons.length + 1, state: squareState(mod, item), pro,
      check: !!item.lesson?.check, questions: item.lesson?.check?.questions ?? null,
      duration_s: (item.duration_s ?? 0) + videoS, video_s: videoS });
  }
  const done = lessons.filter((s) => s.state === "done" || s.state === "high").length;
  return { mod, lessons, reviews, done, total: lessons.length, finished: lessons.length > 0 && done >= lessons.length };
}

/** Studio order (UI_CONTRACT §2.1): by `number`, ties in the order received. */
export function studioOrder<M extends Pick<ModuleStudentOut, "number">>(modules: M[]): M[] {
  return modules.map((m, k) => ({ m, k })).sort((a, b) => (a.m.number || 0) - (b.m.number || 0) || a.k - b.k).map((x) => x.m);
}

export interface PartGroup<M> {
  /** unique per group: the subject (`none` without one); a closing run of an earlier subject gets `{subject}-end` */
  key: string;
  /** the module subject; null for a course without subjects */
  subject: string | null;
  modules: M[];
}

/** Parts in the order they first appear in studio order, each with its modules in studio order. A closing run of the
 * profile's neutral subject (or of modules without a subject) that already has a group above, e.g. ru «Стратегия и
 * пробные тесты» (`general`) after every subject, stays at the end as its own group instead of joining the course's
 * opening group (owner 2026-12-18). A closing run of an exam subject (a last math module) joins its subject as before. */
export function partGroups<M>(ordered: M[], subjectOf: (m: M) => string | null | undefined,
  neutral: string | null = null): PartGroup<M>[] {
  const subj = (m: M) => subjectOf(m) ?? null;
  let tail = ordered.length;
  const last = tail > 0 ? subj(ordered[tail - 1]) : undefined;
  if (last !== undefined && (last === null || last === neutral)) {
    while (tail > 0 && subj(ordered[tail - 1]) === last) tail--;
    if (!ordered.slice(0, tail).some((m) => subj(m) === last)) tail = ordered.length; // no earlier group: no split
  }
  const out: PartGroup<M>[] = [];
  const at = new Map<string, PartGroup<M>>();
  ordered.forEach((m, k) => {
    const subject = subj(m);
    const key = (subject ?? "none") + (k >= tail ? "-end" : "");
    let g = at.get(key);
    if (!g) {
      g = { key, subject, modules: [] };
      at.set(key, g);
      out.push(g);
    }
    g.modules.push(m);
  });
  return out;
}

/** A module as the student sees it: its subject and its number inside that subject, counted down the grouped list
 * (a closing run continues its subject's count). Never the course-wide position: inside subject groups that jumped
 * 1, 28 or 2, 4, 6 (owner 2026-12-18). */
export interface ModuleRef {
  subject: string | null;
  n: number;
}

export function moduleRefs<M>(parts: PartGroup<M>[], idOf: (m: M) => string): Map<string, ModuleRef> {
  const count = new Map<string, number>();
  const out = new Map<string, ModuleRef>();
  for (const part of parts) {
    for (const m of part.modules) {
      const n = (count.get(part.subject ?? "") ?? 0) + 1;
      count.set(part.subject ?? "", n);
      out.set(idOf(m), { subject: part.subject, n });
    }
  }
  return out;
}

export interface CourseStats {
  lessonsDone: number;
  lessonsTotal: number;
  modulesDone: number;
  modulesTotal: number;
  percent: number;
}

export function courseStats(grids: ModuleGrid[]): CourseStats {
  const lessonsDone = grids.reduce((a, g) => a + g.done, 0);
  const lessonsTotal = grids.reduce((a, g) => a + g.total, 0);
  const withLessons = grids.filter((g) => g.total > 0);
  return {
    lessonsDone, lessonsTotal,
    modulesDone: withLessons.filter((g) => g.finished).length,
    modulesTotal: withLessons.length,
    percent: lessonsTotal > 0 ? Math.floor((lessonsDone / lessonsTotal) * 100) : 0,
  };
}

/** Where «Далее» lands: the server's `next` (Сегодня's rule) when it names an open row of these modules, else the
 * outline's `up_next`, else the first open lesson not done. An attached part names its lesson. */
export function nextSquare(grids: ModuleGrid[], next: ItemRefOut | null | undefined, upNext: ItemRefOut | null | undefined): GridSquare | null {
  const find = (ref: ItemRefOut | null | undefined): GridSquare | null => {
    if (!ref) return null;
    const g = grids.find((x) => x.mod.id === ref.module_id);
    if (!g) return null;
    const owner = g.mod.items.find((i) => i.id === ref.item_id)?.lesson_item_id ?? ref.item_id;
    const sq = [...g.lessons, ...g.reviews].find((s) => s.item.id === owner);
    return sq && sq.state !== "locked" ? sq : null;
  };
  if (next !== undefined) return find(next); // the server decided (null: nothing open is left)
  return find(upNext) ?? grids.flatMap((g) => g.lessons).find((s) => s.state !== "locked" && s.state !== "done" && s.state !== "high") ?? null;
}

/** UI_CONTRACT §2.2: the one «Начните здесь»: the earliest module in studio order marked `start_here` that is not
 * finished and openable; other `start_here` modules read «Слабая тема». */
export function startHereId(
  grids: ModuleGrid[], markOf: (mod: ModuleStudentOut) => string | null,
): string | null {
  for (const g of grids) {
    if (markOf(g.mod) !== "start_here") continue;
    if (g.finished || g.mod.state === "locked" || g.mod.access_locked) continue;
    return g.mod.id;
  }
  return null;
}
