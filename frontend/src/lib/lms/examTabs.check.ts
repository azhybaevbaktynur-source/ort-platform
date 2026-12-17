/**
 * Dependency-free check of the exam space tabs (redesign S1, UI_CONTRACT §4; ORT subject tests Owner Q4).
 * Run: cd frontend && npx tsc --outDir /tmp/agy_examtabs --module commonjs --target es2020 --skipLibCheck \
 *   src/lib/lms/examTabs.ts src/lib/lms/examTabs.check.ts && node /tmp/agy_examtabs/examTabs.check.js
 */
import { EXAM_TAB_ORDER, examTabOfPath, examTabs, hiddenExamTabs, type ExamTabKey } from "./examTabs";

let failed = 0;
function ok(cond: boolean, msg: string) {
  if (!cond) { failed++; console.error("FAIL", msg); } else console.log("ok  ", msg);
}

const t = (k: string) => k;
const base = "/ru/courses/e1";
const keys = (path: string, hidden: readonly ExamTabKey[] = [], parent: ExamTabKey | null = null) =>
  examTabs("e1", path, t, parent, hidden).tabs.map((x) => x.key).join(",");

// every exam page -> its tab
const ROUTES: [string, ExamTabKey][] = [
  ["", "today"], ["/lessons", "lessons"], ["/path", "lessons"], ["/modules/m1/items/i1", "lessons"], ["/pages/p1", "lessons"],
  ["/tests", "tests"], ["/assessments/a1", "tests"], ["/attempts/t1/result", "tests"], ["/assignments", "tests"],
  ["/practice", "tests"], ["/review", "review"], ["/saved", "review"], ["/progress", "progress"], ["/analytics", "progress"],
  ["/grades", "progress"], ["/announcements", "today"], ["/files", "today"],
];
for (const [suffix, key] of ROUTES) ok(examTabOfPath(base + suffix, base) === key, `${suffix || "/"} -> ${key}`);
ok(examTabOfPath("/ru/courses/other", base) === null, "another course: no tab");

// the main exam: five tabs in the fixed order, one active, full header on tab pages, compact on object pages
ok(keys(base) === EXAM_TAB_ORDER.join(","), "five tabs: today,lessons,tests,review,progress");
ok(examTabs("e1", `${base}/tests`, t).tabs.filter((x) => x.active).map((x) => x.key).join(",") === "tests", "one active tab");
ok(examTabs("e1", base, t).variant === "full" && examTabs("e1", `${base}/assessments/a1`, t).variant === "compact", "full / compact");
ok(examTabs("e1", `${base}/assessments/a1`, t, "lessons").active === "lessons", "a lesson quiz declares Уроки");
ok(examTabs("e1", "/ky/courses/e1/tests", t).tabs[2].href === "/ky/courses/e1/tests", "hrefs keep the language");

// Owner Q4: a subject test course without lessons hides Уроки and Повторение; nothing else ever hides a tab
ok(hiddenExamTabs({ subjectCourse: true, hasLessons: false }).join(",") === "lessons,review", "subject course, no lessons: hide two");
ok(hiddenExamTabs({ subjectCourse: true, hasLessons: true }).length === 0, "subject course with lessons: five tabs");
ok(hiddenExamTabs({ subjectCourse: false, hasLessons: false }).length === 0, "main exam without lessons: five tabs");
ok(hiddenExamTabs({ subjectCourse: false, hasLessons: true }).length === 0, "main exam: five tabs");
const subject = hiddenExamTabs({ subjectCourse: true, hasLessons: false });
ok(keys(base, subject) === "today,tests,progress", "subject course: Сегодня · Тесты · Прогресс");
ok(keys(`${base}/progress`, subject) === "today,tests,progress", "the order is kept");
// a hidden tab's page still opens by its address (no active tab shown, the page is not taken away)
const lessons = examTabs("e1", `${base}/lessons`, t, null, subject);
ok(lessons.active === "lessons" && lessons.tabs.every((x) => !x.active), "a hidden tab's page: no tab marked");

if (failed) {
  console.error(`${failed} check(s) failed`);
  process.exit(1);
}
console.log("examTabs: all checks passed");
