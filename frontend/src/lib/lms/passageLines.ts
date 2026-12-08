// Session A2 (docs/rules/UI_CONTRACT.md §1.6, audit 12_passage_numbers §5): which stored lines of a reading passage carry
// a margin number. Pure: checked by passageLines.check.ts.
//
// 1. A passage with `[N]` markers (the printed-line contract of the import format, docs/rules/BUNDLE_FORMAT.md) is always
//    numbered from the markers, and the markers are always stripped, on every screen and in every course.
// 2. Without markers the server-resolved `passage_display` decides: `numbered` counts every 5th stored line, but only
//    when the text looks printed (at least 10 lines, median line length at most 70 characters); paragraph text stays
//    plain, so no «5» lands beside paragraph 5.
// Numbers follow stored lines, never wrapped visual lines, so citations stay right at any width.

export type PassageDisplayValue = "plain" | "numbered";

export interface PassageLine {
  /** the margin number, null for none */
  n: number | null;
  /** the line without its marker */
  text: string;
}

/** «[5] » at the start of a printed line. */
export const LINE_MARKER = /^\[(\d+)\]\s?/;
export const PRINTED_MIN_LINES = 10;
export const PRINTED_MAX_MEDIAN = 70;

/** At least 10 non-empty stored lines with a median length of at most 70 characters. */
export function looksPrinted(lines: string[]): boolean {
  const lens = lines.map((l) => l.trim().length).filter((n) => n > 0).sort((a, b) => a - b);
  if (lens.length < PRINTED_MIN_LINES) return false;
  const mid = Math.floor(lens.length / 2);
  const median = lens.length % 2 ? lens[mid] : (lens[mid - 1] + lens[mid]) / 2;
  return median <= PRINTED_MAX_MEDIAN;
}

export function passageLines(text: string, display: PassageDisplayValue | null | undefined): { numbered: boolean; lines: PassageLine[] } {
  const raw = (text ?? "").split("\n");
  if (raw.some((l) => LINE_MARKER.test(l))) {
    return {
      numbered: true,
      lines: raw.map((l) => {
        const m = l.match(LINE_MARKER);
        return m ? { n: Number(m[1]), text: l.slice(m[0].length) } : { n: null, text: l };
      }),
    };
  }
  if (display === "numbered" && looksPrinted(raw)) {
    return { numbered: true, lines: raw.map((l, i) => ({ n: (i + 1) % 5 === 0 ? i + 1 : null, text: l })) };
  }
  return { numbered: false, lines: raw.map((l) => ({ n: null, text: l })) };
}
