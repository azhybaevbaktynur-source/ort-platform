/**
 * Dependency-free check of the «Уроки» grouping and module names (owner 2026-12-18: numbers jumped 1, 28 / 2, 4, 6).
 *   cd frontend && npx tsc --outDir /tmp/agy_pg --module commonjs --target es2020 --skipLibCheck --rootDir src \
 *     src/components/lms/exam/grid/partGroups.check.ts && node /tmp/agy_pg/components/lms/exam/grid/partGroups.check.js
 */
import { moduleRefs, partGroups } from "./grid";

let failed = 0;
function ok(cond: boolean, msg: string) {
  if (!cond) { failed++; console.error("FAIL", msg); } else console.log("ok  ", msg);
}

type M = { id: string; s: string | null };
const mods = (spec: string): M[] => spec.split(" ").map((s, k) => ({ id: `m${k + 1}`, s: s === "-" ? null : s }));
const keys = (ms: M[]) => partGroups(ms, (m) => m.s, "general").map((p) => `${p.key}:${p.modules.map((m) => m.id).join(",")}`).join(" | ");

// ru ORT course shape: general first, subjects interleaved, general «Стратегия» last
const ru = mods("general math analogies math grammar math reading general");
ok(keys(ru) === "general:m1 | math:m2,m4,m6 | analogies:m3 | grammar:m5 | reading:m7 | general-end:m8",
  "a closing run of an earlier subject is its own last group");
const refs = moduleRefs(partGroups(ru, (m) => m.s, "general"), (m) => m.id);
ok(refs.get("m6")?.n === 3 && refs.get("m6")?.subject === "math", "math modules count 1, 2, 3 inside their subject");
ok(refs.get("m8")?.n === 2 && refs.get("m8")?.subject === "general", "the closing run continues its subject's count");
ok(refs.get("m7")?.n === 1, "a single reading module is reading 1");

ok(keys(mods("math math math")) === "math:m1,m2,m3", "one subject: no split");
ok(keys(mods("math analogies math")) === "math:m1,m3 | analogies:m2", "a last exam-subject module joins its subject");
ok(keys(mods("general general")) === "general:m1,m2", "only general: no split");
ok(keys(mods("math reading reading")) === "math:m1 | reading:m2,m3", "a closing run of a new subject is just its group");
ok(keys(mods("math - math -")) === "math:m1,m3 | none:m2 | none-end:m4", "no-subject modules split the same way");
ok(keys([]) === "", "empty course");
const nos = moduleRefs(partGroups(mods("- - -"), (m) => m.s), (m) => m.id);
ok(nos.get("m3")?.n === 3 && nos.get("m3")?.subject === null, "without subjects: 1…N straight down");

if (failed) { console.error(`${failed} failed`); process.exit(1); }
console.log("all ok");
