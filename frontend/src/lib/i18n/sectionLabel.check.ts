/**
 * Dependency-free check of `sectionLabel` (G0, COURSE_GENERALITY_AUDIT §4.5) and of the study-time series of
 * teacher-named sections (`analyticsData.timeSeries`).
 * Run: cd frontend && npx tsx src/lib/i18n/sectionLabel.check.ts
 */
import { sectionLabel } from "./sectionLabel";
import { OTHER_KEY, timeSeries } from "../../components/lms/progress/analyticsData";

let failed = 0;
function ok(cond: boolean, msg: string) {
  if (!cond) { failed++; console.error("FAIL", msg); } else console.log("ok  ", msg);
}

const dict: Record<string, string> = { "sections.math_1": "Математика I", "sections.reading": "Чтение" };
const t = (k: string) => dict[k] ?? k;

ok(sectionLabel(t, "math_1") === "Математика I", "a known key reads its translation");
ok(sectionLabel(t, "Органика") === "Органика", "a teacher's own section shows as written");
ok(sectionLabel(t, "") === "" && sectionLabel(t, null) === "" && sectionLabel(t, undefined) === "", "no key: empty");
ok(sectionLabel(() => "", "math_1") === "math_1", "a dictionary still loading falls back to the key");

// study time: ORT keys keep their order and colours; own sections get their own series (first-seen order), at most
// five, the rest under «Другое»
const ort = timeSeries(["reading", "math_1"]);
ok(ort.map((s) => s.key).join() === "math_1,reading", "ORT sections in ORT order");
const own = timeSeries(["Органика", "Неорганика", ""]);
ok(own.map((s) => s.key).join() === `Органика,Неорганика,${OTHER_KEY}`, "own sections first-seen, then Другое");
ok(new Set(own.map((s) => s.fill)).size === own.length, "every series has its own colour");
const many = timeSeries(["a", "b", "c", "d", "e", "f", "g"]);
ok(many.length === 6 && many[5].key === OTHER_KEY, "at most five own sections, the rest under Другое");
ok(many.slice(0, 5).every((s, i) => s.key === "abcde"[i] && s.members.length === 1), "own series are one key each");
ok(many[5].members.join() === "f,g", "Другое collects the overflow keys");

if (failed) {
  console.error(`${failed} check(s) failed`);
  process.exit(1);
}
console.log("all sectionLabel checks passed");
