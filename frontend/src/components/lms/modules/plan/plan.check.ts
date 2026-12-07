/**
 * Dependency-free check of the plan helpers (STUDENT_STEP1_DESIGN §6.2, §7).
 * Run: cd frontend && npx tsx src/components/lms/modules/plan/plan.check.ts
 */
import type { ItemStudentOut, ModuleStudentOut, StageStudentOut } from "@/lib/lms/modulesTypes";
import {
  bySubject, checkCounts, checkLabel, currentModuleId, currentStage, lessonUnits, parseSubject, planGroups, planRows,
  presentSubjects, shownCounts, stageStatus,
} from "./plan";

let failed = 0;
function ok(cond: boolean, msg: string) {
  if (!cond) { failed++; console.error("FAIL", msg); } else console.log("ok  ", msg);
}

const item = (id: string, extra: Partial<ItemStudentOut> = {}): ItemStudentOut => ({
  id, kind: "page", title: { ru: id }, indent: 0, locked: false, requirement: null, link: null, done: false, ...extra,
});
const check = (id: string, owner: string | null, done = false): ItemStudentOut => item(id, {
  kind: "assignment", link: { assignment_kind: "quiz", placement: "lesson", assessment_id: `a-${id}` }, lesson_item_id: owner, done,
});
const mod = (id: string, items: ItemStudentOut[], extra: Partial<ModuleStudentOut> = {}): ModuleStudentOut => ({
  id, title: { ru: id }, state: "unlocked", unlock_at: null, sequential: false, completion_mode: "all", current_position: null,
  lock_reasons: [], items, ...extra,
});
const isDone = (i: ItemStudentOut) => !!i.done;

const m1 = mod("m1", [
  item("p1", { done: true }), item("v1", { kind: "video", lesson_item_id: "p1" }), check("c1", "p1", true),
  item("h", { kind: "header" }), item("p2"), check("c2", null),
  item("review", { kind: "assignment", link: { assignment_kind: "quiz", placement: "tests" } }),
], { subject: "math", stage_id: "s1", done: 1, total: 3 });
const m2 = mod("m2", [item("p3")], { subject: "analogies", stage_id: "s2", done: 0, total: 1 });
const m3 = mod("m3", [item("p4")], { subject: "general", stage_id: null, done: 0, total: 1 });
const m4 = mod("m4", [item("p5")], { subject: "math", stage_id: "gone", done: 1, total: 1 });
const modules = [m1, m2, m3, m4];

// rows
ok(planRows(modules).map((r) => r.item.id).join() === "p1,p2,c2,review,p3,p4,p5", "plan rows: own rows (no header, no attached)");
ok(lessonUnits(modules).map((r) => r.item.id).join() === "p1,p2,review,p3,p4,p5", "lesson units: own rows minus lesson checks");

// subjects
// G1: the chip subjects come from the course's exam profile (`chipSubjects(profile)`); here the ORT profile's
const CHIPS = ["math", "analogies", "reading", "grammar"];
ok(presentSubjects(modules, CHIPS).join() === "math,analogies", "chips: subjects present, chip order, no general");
ok(presentSubjects([mod("x", [])], CHIPS).length === 0, "an older backend (no subject): no chips");
ok(presentSubjects(modules, []).length === 0, "a course without a profile: no chips");
ok(bySubject(modules, "math").map((m) => m.id).join() === "m1,m4", "by subject: course order");
ok(parseSubject("reading", CHIPS) === "reading" && parseSubject("general", CHIPS) === null && parseSubject(null, CHIPS) === null && parseSubject("x", CHIPS) === null, "?subject= parsing");
ok(parseSubject("reading", []) === null, "?subject= without a profile: «Мой план»");

// stages
const stages: StageStudentOut[] = [
  { id: "s2", position: 2, title: { ru: "B" }, modules_total: 1, modules_done: 0 },
  { id: "s1", position: 1, title: { ru: "A" }, modules_total: 1, modules_done: 0 },
];
const { groups, ungrouped } = planGroups(modules, stages);
ok(groups.map((g) => g.stage.id).join() === "s1,s2", "stages by position");
ok(ungrouped.map((m) => m.id).join() === "m3,m4", "no stage or an unknown stage: ungrouped");
ok(planGroups(modules, undefined).groups.length === 0, "an older backend: no stages");

// current module and stage
ok(currentModuleId(modules, { mod: { id: "m2" } }, null, isDone) === "m2", "current module: the one holding «Далее»");
ok(currentModuleId(modules, null, null, isDone) === "m1", "no next: the first module not finished");
ok(currentStage(groups, "m2") === "s2", "current stage holds the current module");
ok(currentStage(groups, "m3") === "s1", "current module ungrouped: the first unfinished stage");
const doneStages = planGroups(modules, stages.map((s) => ({ ...s, modules_done: 1 })));
ok(currentStage(doneStages.groups, null) === null, "every stage done: none current");

// stage status
ok(stageStatus({ stage: { ...stages[1], modules_done: 1 }, modules: [m1] }, false, null).kind === "done", "finished stage: «Пройден»");
const four = { stage: { id: "s", position: 2, title: { ru: "x" }, modules_total: 4, modules_done: 1 }, modules: [m1, m2, m3, m4] };
const cur = stageStatus(four, true, "m2");
ok(cur.kind === "current" && cur.k === 2 && cur.n === 4, "current stage: «Модуль 2 из 4»");
const cnt = stageStatus(four, false, null);
ok(cnt.kind === "count" && cnt.n === 4, "other stage: «4 модуля»");

// check chip
ok(checkLabel(null) === null, "no check: no chip");
ok(checkLabel({ assessment_id: "a", questions: 5, state: "none", points: null, points_possible: null })?.kind === "open", "not done: «Проверка ›»");
const s45 = checkLabel({ assessment_id: "a", questions: 5, state: "done", points: 4, points_possible: 5 });
ok(s45?.kind === "score" && s45.points === 4 && s45.total === 5 && !s45.full, "4 of 5 questions: «Проверка 4/5»");
const s55 = checkLabel({ assessment_id: "a", questions: 5, state: "done", points: 5, points_possible: 5 });
ok(s55?.kind === "score" && s55.full, "full marks: success chip");
const pct = checkLabel({ assessment_id: "a", questions: 5, state: "done", points: 7.5, points_possible: 10 });
ok(pct?.kind === "percent" && pct.percent === 75, "weighted points: a percent");
ok(checkLabel({ assessment_id: "a", questions: 5, state: "done", points: null, points_possible: null })?.kind === "done", "done without points: ✓");

// checks figure
const cc = checkCounts(modules, undefined, isDone);
ok(cc.done === 1 && cc.total === 2, "checks figure fallback: every lesson check");
const sc = checkCounts(modules, { checks_done: 3, checks_total: 9 }, isDone);
ok(sc.done === 3 && sc.total === 9, "checks figure: the server's");

// sux-fix1: «k из n» counts the rows the open module shows (an unattached check is a row too)
const m1rows = planRows([m1]);
const sh = shownCounts(m1, m1rows, isDone);
ok(sh.total === m1rows.length && sh.done === m1rows.filter((r) => isDone(r.item)).length, "module figure: the rows shown");
const srv = shownCounts({ ...m1, done: 0, total: 1 }, m1rows, isDone);
ok(srv.total === m1rows.length, "module figure: the rows win over the server's lesson count");
ok(shownCounts({ ...m1, done: 0, total: 1 }, [], isDone).total === 1, "module figure without rows: the server's");

if (failed) {
  console.error(`${failed} check(s) failed`);
  process.exit(1);
}
console.log("all plan checks passed");
