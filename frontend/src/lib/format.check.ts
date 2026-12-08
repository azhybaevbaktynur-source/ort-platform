/**
 * Dependency-free check that API dates are shown in Bishkek time whatever the machine's zone (UI_CONTRACT §8.4).
 * Run with a far-east zone so a local-time formatter would roll over to the next day:
 *   cd frontend && npx tsc --outDir /tmp/agy_fmt --module commonjs --target es2020 --skipLibCheck \
 *     src/lib/format.ts src/lib/format.check.ts && TZ=Asia/Seoul node /tmp/agy_fmt/format.check.js
 */
import { fmtApiDate, fmtApiDateTime, fmtApiDateTimeShort, formatDateIntl, parseApiDate } from "./format";

let failed = 0;
function ok(cond: boolean, msg: string) {
  if (!cond) { failed++; console.error("FAIL", msg); } else console.log("ok  ", msg);
}

// 17:06 UTC = 23:06 Bishkek on 1 November; 02:06 on 2 November in Seoul.
const SUBMITTED = "2026-11-01T17:06:00Z";
const NAIVE = "2026-11-01T17:06:00"; // no zone: read as UTC

ok(fmtApiDateTimeShort(SUBMITTED, "ru").startsWith("01.11.2026"), `ru short: ${fmtApiDateTimeShort(SUBMITTED, "ru")}`);
ok(fmtApiDateTimeShort(SUBMITTED, "ru").includes("23:06"), "ru short shows 23:06");
ok(fmtApiDateTimeShort(NAIVE, "ru").includes("01.11.2026"), "a timestamp without a zone is UTC, shown in Bishkek");
ok(fmtApiDateTimeShort(SUBMITTED, "en").startsWith("01/11/2026"), `en short: ${fmtApiDateTimeShort(SUBMITTED, "en")}`);
// ky numeric order depends on the ICU data (01.11.2026 or 2026-01-11); the day must be the 1st either way
ok(/\b01\b/.test(fmtApiDate(SUBMITTED, "ky")) && !/\b02\b/.test(fmtApiDate(SUBMITTED, "ky")),`ky date: ${fmtApiDate(SUBMITTED, "ky")}`);
ok(fmtApiDate(SUBMITTED, "ru") === "01.11.2026", `ru date: ${fmtApiDate(SUBMITTED, "ru")}`);
ok(fmtApiDateTime(SUBMITTED, "ru").includes("01.11.2026"), `ru full: ${fmtApiDateTime(SUBMITTED, "ru")}`);

const d = parseApiDate(SUBMITTED) as Date;
const ru = formatDateIntl(d, "ru", { day: "numeric", month: "long" });
ok(ru.startsWith("1 ") && ru.includes("ноя"), `ru text month: ${ru}`);
const ky = formatDateIntl(d, "ky", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });
ok(ky.includes("1") && !ky.includes("2-") && ky.includes("23:06") && /ноябрь/i.test(ky), `ky text month: ${ky}`);
const en = formatDateIntl(d, "en", { day: "numeric", month: "short" });
ok(en.startsWith("1 "), `en text month: ${en}`);
// an explicit zone still wins (calendar days are formatted in UTC)
const utc = formatDateIntl(new Date("2026-11-01T23:30:00Z"), "en", { day: "numeric", month: "short", timeZone: "UTC" });
ok(utc.startsWith("1 "), `explicit UTC zone kept: ${utc}`);

if (failed) { console.error(`${failed} failed`); process.exit(1); }
console.log("all ok");
