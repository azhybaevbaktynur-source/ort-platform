/**
 * Dependency-free check of `passageLines` (Session A2, UI_CONTRACT §1.6, audit 12_passage_numbers §6).
 * Run: cd frontend && npx tsx src/lib/lms/passageLines.check.ts
 */
import { looksPrinted, passageLines } from "./passageLines";

let failed = 0;
function ok(cond: boolean, msg: string) {
  if (!cond) { failed++; console.error("FAIL", msg); } else console.log("ok  ", msg);
}

const printed = Array.from({ length: 12 }, (_, i) => `Строка ${i + 1} напечатанного текста`);
const marked = printed.map((l, i) => ((i + 1) % 5 === 0 ? `[${i + 1}] ${l}` : l)).join("\n");
const numbers = (r: ReturnType<typeof passageLines>) => r.lines.filter((l) => l.n !== null).map((l) => l.n).join(",");

for (const display of ["plain", "numbered", null] as const) {
  const r = passageLines(marked, display);
  ok(r.numbered && numbers(r) === "5,10", `markers → numbers 5 and 10 (display ${display})`);
  ok(r.lines.every((l) => !l.text.includes("[")), `markers stripped, no «[» left (display ${display})`);
}
ok(passageLines("[5] a\nb\n[10] c", "plain").lines[2].text === "c", "the marker and its space are removed");

const p = passageLines(printed.join("\n"), "numbered");
ok(p.numbered && numbers(p) === "5,10", "printed text without markers, numbered: every 5th stored line");
ok(!passageLines(printed.join("\n"), "plain").numbered, "printed text without markers, plain: no numbers");

const paragraphs = Array.from({ length: 6 }, (_, i) => `Абзац ${i + 1}. ${"Длинное предложение абзаца без переносов. ".repeat(4)}`);
const para = passageLines(paragraphs.join("\n"), "numbered");
ok(!para.numbered && numbers(para) === "", "paragraphs (few long lines): no numbers even when numbered");
ok(!looksPrinted(Array.from({ length: 12 }, () => "x".repeat(90))), "long lines are not printed text");
ok(looksPrinted(printed), "short lines, ≥ 10: printed text");
ok(passageLines("", "numbered").lines.length === 1, "empty text: one empty line");

if (failed) { console.error(`${failed} failed`); process.exit(1); }
console.log("all ok");
