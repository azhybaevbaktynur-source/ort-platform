// Student step 1 S3 (docs/phases/STUDENT_STEP1_DESIGN.md §6.2): pure helpers of the plan on the «Уроки» tab: which rows
// are lessons (own rows; attached videos and checks live inside their lesson), the subjects present, the stage and the
// module that are current, the check chip of a lesson and the stage status. Dependency-free (type imports only), so
// `plan.check.ts` runs under node: `cd frontend && npx tsx src/components/lms/modules/plan/plan.check.ts`.
import type {
  ItemRefOut, ItemStudentOut, LessonCheckOut, ModuleStudentOut, StageStudentOut, Subject,
} from "@/lib/lms/modulesTypes";

/** The same shape as `lessons.ts` `LessonRef` (structural, so both modules stay importable on their own). */
export interface PlanRef {
  mod: ModuleStudentOut;
  item: ItemStudentOut;
  index: number;
}

/** The subjects with a chip, in chip order («Мой план» comes first; `general` has no chip). */
export const CHIP_SUBJECTS: Exclude<Subject, "general">[] = ["math", "analogies", "reading", "grammar"];

/** A video or check attached to a lesson page (§1.3): shown inside its lesson, never as a row of its own. */
export function isAttached(item: Pick<ItemStudentOut, "lesson_item_id">): boolean {
  return !!item.lesson_item_id;
}

/** A quiz placed in the lesson (`placement = lesson`), attached or not. */
export function isLessonCheck(item: Pick<ItemStudentOut, "kind" | "link">): boolean {
  return item.kind === "assignment" && item.link?.placement === "lesson";
}

function rows(modules: ModuleStudentOut[], keep: (item: ItemStudentOut) => boolean): PlanRef[] {
  const out: PlanRef[] = [];
  for (const mod of modules) {
    for (const item of mod.items) {
      if (item.kind !== "header" && keep(item)) out.push({ mod, item, index: out.length });
    }
  }
  return out;
}

/** Own rows: every non-header row that is not attached (legacy lessons, module reviews, unattached checks). The plan
 * lists these. */
export function planRows(modules: ModuleStudentOut[]): PlanRef[] {
  return rows(modules, (i) => !isAttached(i));
}

/** Lesson units (§1.6): own rows that are not lesson checks; what «Уроки N из M» counts. */
export function lessonUnits(modules: ModuleStudentOut[]): PlanRef[] {
  return rows(modules, (i) => !isAttached(i) && !isLessonCheck(i));
}

/** The module's subject (an older backend sends none: `general`). */
export function moduleSubject(mod: Pick<ModuleStudentOut, "subject">): Subject {
  return mod.subject ?? "general";
}

/** The chip subjects that have at least one module, in chip order. */
export function presentSubjects(modules: Pick<ModuleStudentOut, "subject">[]): Exclude<Subject, "general">[] {
  const have = new Set(modules.map(moduleSubject));
  return CHIP_SUBJECTS.filter((s) => have.has(s));
}

/** The modules of one subject, in course order. */
export function bySubject<M extends Pick<ModuleStudentOut, "subject">>(modules: M[], subject: Subject): M[] {
  return modules.filter((m) => moduleSubject(m) === subject);
}

/** `?subject=` read back: a chip subject, else null (= «Мой план»). */
export function parseSubject(value: string | null | undefined): Exclude<Subject, "general"> | null {
  return (CHIP_SUBJECTS as string[]).includes(value ?? "") ? (value as Exclude<Subject, "general">) : null;
}

/** Done / total of a module: the server's (§4.1), else counted over its lesson units. */
export function moduleCounts(mod: ModuleStudentOut, done: (item: ItemStudentOut) => boolean): { done: number; total: number } {
  if (typeof mod.done === "number" && typeof mod.total === "number") return { done: mod.done, total: mod.total };
  const units = mod.items.filter((i) => i.kind !== "header" && !isAttached(i) && !isLessonCheck(i));
  return { done: units.filter(done).length, total: units.length };
}

/** sux-fix1: «k из n» of an open module in the plan: the rows the module shows (its own rows: lessons, unattached
 * checks, tests), so the number and the rows agree. Without rows: `moduleCounts`. */
export function shownCounts(mod: ModuleStudentOut, shown: PlanRef[], done: (item: ItemStudentOut) => boolean): { done: number; total: number } {
  if (shown.length === 0) return moduleCounts(mod, done);
  return { done: shown.filter((r) => done(r.item)).length, total: shown.length };
}

export function moduleFinished(mod: ModuleStudentOut, done: (item: ItemStudentOut) => boolean): boolean {
  const c = moduleCounts(mod, done);
  return c.total > 0 ? c.done >= c.total : mod.state === "completed";
}

/** The current module: the one holding «Далее» (the server's `up_next`, else the next open row), else the first
 * module not finished, else the first. */
export function currentModuleId(
  modules: ModuleStudentOut[], next: { mod: { id: string } } | null, upNext: ItemRefOut | null,
  done: (item: ItemStudentOut) => boolean,
): string | null {
  if (next) return next.mod.id;
  if (upNext && modules.some((m) => m.id === upNext.module_id)) return upNext.module_id;
  return modules.find((m) => !moduleFinished(m, done))?.id ?? modules[0]?.id ?? null;
}

export interface StageGroup {
  stage: StageStudentOut;
  modules: ModuleStudentOut[];
}

/** Stages in position order with their modules (course order); modules without a (known) stage are ungrouped. */
export function planGroups(modules: ModuleStudentOut[], stages: StageStudentOut[] | undefined): { groups: StageGroup[]; ungrouped: ModuleStudentOut[] } {
  const sorted = [...(stages ?? [])].sort((a, b) => a.position - b.position);
  const known = new Set(sorted.map((s) => s.id));
  const groups = sorted.map((stage) => ({ stage, modules: modules.filter((m) => m.stage_id === stage.id) }));
  const ungrouped = modules.filter((m) => !m.stage_id || !known.has(m.stage_id));
  return { groups, ungrouped };
}

export function stageFinished(stage: Pick<StageStudentOut, "modules_done" | "modules_total">): boolean {
  return stage.modules_total > 0 && stage.modules_done >= stage.modules_total;
}

/** The current stage: the one holding the current module, else the first unfinished one; null without stages. */
export function currentStage(groups: StageGroup[], currentModule: string | null): string | null {
  const holding = currentModule ? groups.find((g) => g.modules.some((m) => m.id === currentModule)) : undefined;
  if (holding) return holding.stage.id;
  return groups.find((g) => !stageFinished(g.stage))?.stage.id ?? null;
}

export type StageStatus = { kind: "done" } | { kind: "current"; k: number; n: number } | { kind: "count"; n: number };

/** «Пройден» / «Модуль k из n» (the current stage: the place of its current module, else the next one) / «n модулей». */
export function stageStatus(group: StageGroup, current: boolean, currentModule: string | null): StageStatus {
  const n = group.stage.modules_total || group.modules.length;
  if (stageFinished(group.stage)) return { kind: "done" };
  if (!current) return { kind: "count", n };
  const at = group.modules.findIndex((m) => m.id === currentModule);
  const k = at >= 0 ? at + 1 : Math.min(n, group.stage.modules_done + 1);
  return { kind: "current", k: Math.max(1, k), n };
}

/** «Проверки N из M»: the server's `progress.checks_*`, else counted over every lesson check (attached or not). */
export function checkCounts(
  modules: ModuleStudentOut[], progress: { checks_done?: number; checks_total?: number } | undefined,
  done: (item: ItemStudentOut) => boolean,
): { done: number; total: number } {
  if (progress && typeof progress.checks_done === "number" && typeof progress.checks_total === "number") {
    return { done: progress.checks_done, total: progress.checks_total };
  }
  const checks = modules.flatMap((m) => m.items.filter(isLessonCheck));
  return { done: checks.filter(done).length, total: checks.length };
}

export type CheckLabel =
  | { kind: "open" }
  | { kind: "score"; points: number; total: number; full: boolean }
  | { kind: "percent"; percent: number; full: boolean }
  | { kind: "done" };

/** The check chip of a lesson (§4): «Проверка ›» until it is done; then «Проверка 4/5» when the points are a count of
 * questions, else a percent; full marks are the success chip. */
export function checkLabel(check: LessonCheckOut | null | undefined): CheckLabel | null {
  if (!check) return null;
  if (check.state !== "done") return { kind: "open" };
  const { points, points_possible: possible } = check;
  if (points === null || possible === null || !Number.isFinite(points) || !Number.isFinite(possible) || possible <= 0) {
    return { kind: "done" };
  }
  const full = points >= possible;
  if (Number.isInteger(possible) && Number.isInteger(points) && possible === check.questions) {
    return { kind: "score", points, total: possible, full };
  }
  return { kind: "percent", percent: Math.round((points / possible) * 100), full };
}
