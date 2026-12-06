/**
 * Dependency-free check of the inline-check helpers (STUDENT_STEP1_DESIGN §6.3).
 * Run: cd frontend && npx tsx src/lib/lms/inlineTypes.check.ts
 */
import {
  choiceOptions, dotStates, inlineEligible, keyValues, optionResponse, optionTone, ownRows, responseValue, resultCounts,
  toStudentQuestion, wholeCount, type InlineQuestion,
} from "./inlineTypes";
import type { ModuleStudentOut } from "./modulesTypes";

let failed = 0;
function ok(cond: boolean, msg: string) {
  if (!cond) { failed++; console.error("FAIL", msg); } else console.log("ok  ", msg);
}

// ownRows: attached rows and headers out, legacy rows in, indexes dense
const item = (id: string, kind: string, extra: Record<string, unknown> = {}) =>
  ({ id, kind, title: { ru: id }, indent: 0, locked: false, requirement: null, link: null, ...extra });
const mod = (id: string, items: unknown[]) => ({
  id, title: { ru: id }, state: "unlocked", unlock_at: null, sequential: false, completion_mode: "all",
  current_position: null, lock_reasons: [], items,
}) as unknown as ModuleStudentOut;
const mods = [
  mod("m1", [item("h", "header"), item("p1", "page"), item("v1", "video", { lesson_item_id: "p1" }),
    item("q1", "assignment", { lesson_item_id: "p1" }), item("p2", "page")]),
  mod("m2", [item("v2", "video"), item("q2", "assignment")]),
];
const rows = ownRows(mods);
ok(rows.map((r) => r.item.id).join(",") === "p1,p2,v2,q2", "own rows skip headers and attached rows, keep legacy rows");
ok(rows.map((r) => r.index).join(",") === "0,1,2,3", "own rows are indexed densely");

ok(inlineEligible({ questions: 5 }) && inlineEligible({ questions: 10 }), "≤ 10 questions play inline");
ok(!inlineEligible({ questions: 11 }) && !inlineEligible(null), "> 10 questions or no check: the card");

// the student view: whole question or type data only
const whole: InlineQuestion = {
  position: 1, qv: "qv1", type: "single_choice", choice_order: ["c", "a", "b"],
  data: { id: "qv1", type: "single_choice", language: "ru", stem: "Сколько?", image_url: null,
    data: { choices: [{ id: "a", text: "1" }, { id: "b", text: "2" }, { id: "c", text: "3" }] } },
};
const sq = toStudentQuestion(whole, "ru");
ok(sq.stem === "Сколько?" && sq.data.choices?.length === 3, "the whole student view is used as is");
const bare = toStudentQuestion({ position: 1, qv: "qv2", type: "comparison", choice_order: null, data: { column_a: "1", column_b: "2" } }, "ky");
ok(bare.id === "qv2" && bare.type === "comparison" && bare.language === "ky" && bare.data.column_a === "1", "type data only: wrapped");
ok(!("key" in sq) && !("explanation" in sq), "no key or explanation in the question");
const withPassage = toStudentQuestion({ ...whole, passage: { id: "p1", title: null, body: "Текст", image_url: null } }, "ru");
ok(withPassage.passage?.body === "Текст", "the item's passage rides along");

const opts = choiceOptions(sq, whole.choice_order)!;
ok(opts.map((o) => o.value).join("") === "cab" && opts[0].letter === 0, "choice order is the display order");
ok(choiceOptions(bare, null)!.map((o) => o.value).join("") === "ABCD", "comparison: A–D");
ok(choiceOptions({ ...sq, type: "true_false" }, null)!.length === 2, "true / false: two options");
ok(choiceOptions({ ...sq, type: "numeric" }, null) === null, "other types: the player's ItemView");

ok(JSON.stringify(optionResponse("single_choice", "a")) === '{"choice_id":"a"}', "single choice response");
ok(JSON.stringify(optionResponse("comparison", "B")) === '{"choice":"B"}', "comparison response");
ok(JSON.stringify(optionResponse("true_false", "false")) === '{"value":false}', "true / false response");
ok(responseValue("true_false", { value: false }) === "false" && responseValue("comparison", { choice: "C" }) === "C", "response back to a value");
ok(responseValue("single_choice", null) === null, "no response");

ok(keyValues({ correct: "b" }).join() === "b" && keyValues({ correct: ["a", "b"] }).join() === "a,b" && keyValues({ correct: true }).join() === "true", "key values");
ok(keyValues({}).length === 0, "no key");

ok(optionTone("a", "a", null) === "selected" && optionTone("b", "a", null) === "idle", "before the answer: selection only");
const fb = { key: { correct: "b" }, correctness: "incorrect" as const };
ok(optionTone("a", "a", fb) === "chosen-wrong", "chosen and wrong: red");
ok(optionTone("b", "a", fb) === "correct", "the correct one: green");
ok(optionTone("b", "b", fb) === "chosen-correct", "chosen and right: green with a tick");
ok(optionTone("c", "b", fb) === "idle", "the rest stays idle");
const hidden = { key: null, correctness: "incorrect" as const };
ok(optionTone("a", "a", hidden) === "chosen-wrong" && optionTone("b", "a", hidden) === "idle", "key hidden: verdict on the chosen one only");
ok(optionTone("a", "a", { key: null, correctness: "correct" as const }) === "chosen-correct", "key hidden, right answer: green");

ok(dotStates(5, [], true).join() === "current,todo,todo,todo,todo", "dots at the start");
ok(dotStates(5, [{ position: 2, correctness: "incorrect" }, { position: 1, correctness: "correct" }], true).join()
  === "correct,wrong,current,todo,todo", "dots in answer order");
ok(dotStates(2, [{ position: 1, correctness: "correct" }, { position: 2, correctness: "partial" }], false).join() === "correct,wrong", "finished: no current");

ok(JSON.stringify(resultCounts({ correct: 4, total: 5, points: "4", points_possible: "5", percent: 80 }, [], 5)) === '{"correct":4,"total":5}', "result from the summary");
ok(JSON.stringify(resultCounts(null, [{ correctness: "correct" }, { correctness: "incorrect" }], 2)) === '{"correct":1,"total":2}', "result from the feedback");

ok(JSON.stringify(wholeCount("4", "5")) === '{"n":4,"of":5}', "whole count 4/5");
ok(wholeCount("4.5", "5") === null && wholeCount(null, 5) === null && wholeCount(1, 0) === null, "not a whole count");

if (failed) { console.error(`${failed} failed`); process.exit(1); }
console.log("all ok");
