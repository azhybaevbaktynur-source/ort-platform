// Student redesign slice 2 (docs/designs/student-khan-layout.md §8.10, the icons section; mockup symbols g-cmp … g-sci,
// g-text … g-repeat): the subject circle and the Khan-style content-type square, inline SVG on a 24 px grid.
// - `SubjectBadge`: a solid circle in the subject's colour with its glyph (white, or dark ink on Beetle / Bee / Fox,
//   where white would be under 3:1). Colour is never the only cue: every subject has its own drawing. A locked
//   subject is a grey outline.
// - `ContentTypeIcon`: a monochrome outlined rounded square in the text colour (`currentColor`), the same in every row:
//   page (lesson or text), play (video), pencil (check or exercise), stopwatch (mock), star (module review), repeat
//   (Повторение). Content types get no colour; colour is for subjects and states only.
// Both are decorative (`aria-hidden`): the subject or kind is always written next to them or read by the row's text.
import React from "react";
import { cn } from "@/components/ui/utils";

const SVG_BASE = { viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeLinecap: "round", strokeLinejoin: "round" } as const;

/* ---- subject glyphs (mockup g-cmp, g-ops, g-ana, g-book, g-gram, g-lang, g-sci; a light bulb for no subject) ---- */
const SUBJECT_GLYPH = {
  cmp: <><path d="M12 4v16M8.5 20h7M5 7h14" /><path d="M5 7 2.6 13M5 7l2.4 6M19 7l-2.4 6M19 7l2.4 6" /><path d="M2 13h6a3 3 0 0 1-6 0zM16 13h6a3 3 0 0 1-6 0z" /></>,
  ops: <path d="M7 4v6M4 7h6M14 7h6M4.9 14.9l4.2 4.2M9.1 14.9l-4.2 4.2M14 15.5h6M14 19h6" />,
  ana: <><circle cx="4.5" cy="7" r="2" /><circle cx="4.5" cy="17" r="2" /><path d="M7.5 7H19M16.5 4.5 19 7l-2.5 2.5M7.5 17H19M16.5 14.5 19 17l-2.5 2.5" /></>,
  read: <path d="M2 5h6a4 4 0 0 1 4 4v11a3 3 0 0 0-3-3H2zM22 5h-6a4 4 0 0 0-4 4v11a3 3 0 0 1 3-3h7z" />,
  gram: <><path d="M2.5 19 7.5 5.5l5 13.5M4.4 14h6.2" /><circle cx="17.5" cy="15.5" r="3.5" /><path d="M21 11.5V19" /></>,
  lang: <><path d="M4 5h16v11H10l-5 4v-4H4z" /><path d="M8 9.5h8M8 12.5h5" /></>,
  sci: <path d="M9 3h6M10 3v6l-5.4 9.4A1.7 1.7 0 0 0 6.1 21h11.8a1.7 1.7 0 0 0 1.5-2.6L14 9V3M7.2 15h9.6" />,
  neutral: <path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.6 10.8c.7.6 1.1 1.3 1.1 2.2h5c0-.9.4-1.6 1.1-2.2A6 6 0 0 0 12 3z" />,
} satisfies Record<string, React.ReactNode>;

export type SubjectTone = keyof typeof SUBJECT_GLYPH;

/** Fill and glyph colour of each subject (tailwind.config.ts `subject`). */
const TONE: Record<SubjectTone, string> = {
  cmp: "bg-subject-cmp text-white",
  ops: "bg-subject-ops text-white",
  ana: "bg-subject-ana text-subject-ink",
  read: "bg-subject-read text-subject-ink",
  gram: "bg-subject-gram text-subject-ink",
  lang: "bg-subject-lang text-white",
  sci: "bg-subject-sci text-white",
  neutral: "bg-subject-neutral text-white",
};

/** The exam profile's icon names (backend `app/lms/taxonomy/profiles/*`) onto the subject tones. `calculator` is the
 * math subject (and any part that does not say which math). Unknown names: neutral. */
const ICON_TONE: Readonly<Record<string, SubjectTone>> = {
  compare: "cmp",
  calculator: "ops",
  ops: "ops",
  link: "ana",
  book: "read",
  pencil: "gram",
  language: "lang",
  science: "sci",
};

export function toneOfIcon(name: string | null | undefined): SubjectTone {
  return (name && ICON_TONE[name]) || "neutral";
}

/** Catalog course subjects (backend `exam_families.SUBJECTS`) that have a subject colour; others keep their mark. */
const COURSE_SUBJECT_TONE: Readonly<Record<string, SubjectTone>> = {
  math: "ops",
  physics: "sci",
  chemistry: "sci",
  biology: "sci",
  kyrgyz: "lang",
  russian: "lang",
  english: "lang",
  literature: "read",
};

export function toneOfCourseSubject(subject: string | null | undefined): SubjectTone | null {
  return (subject && COURSE_SUBJECT_TONE[subject]) || null;
}

const SIZE = { xs: "h-5 w-5", sm: "h-6 w-6", md: "h-7 w-7", lg: "h-10 w-10", xl: "h-12 w-12" } as const;
export type BadgeSize = keyof typeof SIZE;

export function SubjectBadge({ tone, size = "md", locked = false, className, children }: {
  tone: SubjectTone;
  size?: BadgeSize;
  /** a locked subject: grey outline, grey glyph */
  locked?: boolean;
  className?: string;
  /** another glyph in the circle (a catalog course keeps its own subject drawing: atom, flask, …) */
  children?: React.ReactNode;
}) {
  return (
    <span aria-hidden="true" data-subject={tone}
      className={cn("inline-flex shrink-0 items-center justify-center rounded-full [&>svg]:h-[58%] [&>svg]:w-[58%]", SIZE[size],
        locked ? "bg-white text-state-lock ring-[1.5px] ring-inset ring-state-lock" : TONE[tone], className)}>
      {children ?? <svg {...SVG_BASE} strokeWidth={2}>{SUBJECT_GLYPH[tone]}</svg>}
    </span>
  );
}

/* ---- content-type glyphs (mockup g-text, g-play, g-pencil, g-mock, g-star, g-repeat) ---- */
const TYPE_GLYPH = {
  page: <><path d="M6 3h8.5L19 7.5V21H6z" /><path d="M14 3v5h5M9 12.5h7M9 16.5h5" /></>,
  video: <path d="M8.5 5.5v13l10-6.5z" fill="currentColor" />,
  check: <><path d="M4 20l1-4.5L15.5 5a2.1 2.1 0 0 1 3 3L8 18.5z" /><path d="M13.5 7l3 3" /></>,
  mock: <><circle cx="12" cy="14" r="7" /><path d="M10 2.5h4M12 2.5V7M12 14v-3.5M18.2 7.8l1.6-1.6" /></>,
  review: <path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z" />,
  repeat: <path d="M4 12a8 8 0 0 1 13.7-5.6L20 8.5M20 4v4.5h-4.5M20 12a8 8 0 0 1-13.7 5.6L4 15.5M4 20v-4.5h4.5" />,
} satisfies Record<string, React.ReactNode>;

export type ContentType = keyof typeof TYPE_GLYPH;

const TYPE_SIZE = { sm: "h-5 w-5", md: "h-6 w-6", lg: "h-7 w-7" } as const;

/** The outlined square around a content glyph; `children` draws another glyph (a lucide icon) in the same frame. */
export function ContentTypeIcon({ type, size = "md", className, children }: {
  type?: ContentType;
  size?: keyof typeof TYPE_SIZE;
  /** colour comes from the text colour (`text-…`); a locked row passes a grey */
  className?: string;
  children?: React.ReactNode;
}) {
  return (
    <span aria-hidden="true" data-content-type={type ?? "other"}
      className={cn("inline-flex shrink-0 items-center justify-center rounded-[26%] border-[1.5px] border-current", TYPE_SIZE[size],
        "[&>svg]:h-[62%] [&>svg]:w-[62%]", className)}>
      {type ? <svg {...SVG_BASE} strokeWidth={2.2}>{TYPE_GLYPH[type]}</svg> : children}
    </span>
  );
}
