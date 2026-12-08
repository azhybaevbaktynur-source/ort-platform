/**
 * Date helpers for API timestamps (H2 guard, docs/archive/2026-10-25_PHASE_6_DESIGN.md §8.2).
 * The API stores UTC. Some columns serialize without a timezone suffix ("2026-10-25T08:00:00");
 * `new Date()` would read those as local time. A datetime string without `Z` or an offset is
 * therefore treated as UTC. Date-only strings ("2026-10-25") are left as they are.
 */
const HAS_TIME = /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}/;
const HAS_ZONE = /(?:Z|[+-]\d{2}(?::?\d{2})?)$/i;

export function parseApiDate(value: string | null | undefined): Date | null {
  if (!value) return null;
  let s = value.trim();
  if (HAS_TIME.test(s) && !HAS_ZONE.test(s)) s = `${s.replace(" ", "T")}Z`;
  const d = new Date(s);
  return Number.isNaN(d.getTime()) ? null : d;
}

/**
 * UI_CONTRACT §8.4: dates and times are shown in Bishkek time, whatever the browser's zone (a test submitted at
 * 23:06 Bishkek on 01.11 reads 01.11 on a device set to Seoul time too). A caller may still pass its own `timeZone`
 * (calendar days formatted as "UTC").
 */
export const DISPLAY_TIME_ZONE = "Asia/Bishkek";

// Phase 6 S8 (UX S3): day first in every UI language; English uses the en-GB order (25/10/2026), not en-US.
const DATE_OPTS: Intl.DateTimeFormatOptions = { day: "2-digit", month: "2-digit", year: "numeric", timeZone: DISPLAY_TIME_ZONE };
const dayFirst = (locale?: string) => (locale === "en" ? "en-GB" : locale);

/** Date and time in Bishkek, or "" for an empty/invalid value. */
export function fmtApiDateTime(value: string | null | undefined, locale?: string): string {
  const d = parseApiDate(value);
  return d ? d.toLocaleString(dayFirst(locale), { timeZone: DISPLAY_TIME_ZONE }) : "";
}

/** Date and time in Bishkek without seconds (tables, lists), or "" for an empty/invalid value. Phase 6b S11b. */
export function fmtApiDateTimeShort(value: string | null | undefined, locale?: string): string {
  const d = parseApiDate(value);
  return d ? d.toLocaleString(dayFirst(locale), { ...DATE_OPTS, hour: "2-digit", minute: "2-digit" }) : "";
}

/** Date only in Bishkek (dd.mm.yyyy / dd/mm/yyyy when a UI language is given), or "" for an empty/invalid value. */
export function fmtApiDate(value: string | null | undefined, locale?: string): string {
  const d = parseApiDate(value);
  if (!d) return "";
  return locale
    ? d.toLocaleDateString(dayFirst(locale), DATE_OPTS)
    : d.toLocaleDateString(undefined, { timeZone: DISPLAY_TIME_ZONE });
}

// Kyrgyz locale data (CLDR), not UI strings. Chrome's ICU has no Kyrgyz month names and falls back to English
// ("6 March 2027"), so for lang "ky" with a text month we build the date ourselves when the browser lacks the data.
const KY_MONTH_LONG = ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь"];
const KY_MONTH_SHORT = ["янв.", "фев.", "мар.", "апр.", "май", "июн.", "июл.", "авг.", "сен.", "окт.", "ноя.", "дек."];
const KY_WEEKDAY: Record<string, string> = {
  Sun: "жекшемби", Mon: "дүйшөмбү", Tue: "шейшемби", Wed: "шаршемби", Thu: "бейшемби", Fri: "жума", Sat: "ишемби",
};
let kyNative: boolean | null = null;
function browserHasKyMonths(): boolean {
  if (kyNative === null) {
    try {
      kyNative = /[Ѐ-ӿ]/.test(new Intl.DateTimeFormat("ky", { month: "long" }).format(new Date(2027, 2, 6)));
    } catch {
      kyNative = false;
    }
  }
  return kyNative;
}

/**
 * `date.toLocaleString(locale, options)` with the UI language mapped to a locale (en -> en-GB), except that Kyrgyz
 * text months ("long"/"short") are built from CLDR data when the browser (Chrome) has none. The zone is Bishkek
 * unless `opts.timeZone` names another one.
 */
export function formatDateIntl(date: Date, lang: string, opts: Intl.DateTimeFormatOptions): string {
  const options: Intl.DateTimeFormatOptions = { timeZone: DISPLAY_TIME_ZONE, ...opts };
  const locale = lang === "en" ? "en-GB" : lang;
  if (lang !== "ky" || (options.month !== "long" && options.month !== "short") || browserHasKyMonths()) {
    return date.toLocaleString(locale, options);
  }
  const parts = new Intl.DateTimeFormat("en-GB", { ...options, month: "numeric", hour12: false }).formatToParts(date);
  const get = (t: string) => parts.find((p) => p.type === t)?.value;
  const m = Number(get("month")) - 1;
  const name = (options.month === "long" ? KY_MONTH_LONG : KY_MONTH_SHORT)[m] ?? "";
  const day = get("day")?.replace(/^0(?=\d)/, options.day === "2-digit" ? "0" : "");
  const year = get("year");
  const wd = get("weekday");
  const hour = get("hour");
  const minute = get("minute");
  let out: string;
  if (day) out = `${year ? `${year}-ж., ` : ""}${day}-${name}`;
  else out = year ? `${name}, ${year}-ж.` : name;
  if (wd) out += `, ${KY_WEEKDAY[wd.slice(0, 3)] ?? wd}`;
  if (hour && minute) out += `, ${hour === "24" ? "00" : hour}:${minute}`;
  return out;
}
