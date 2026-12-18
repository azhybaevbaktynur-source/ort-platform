"use client";

// Brand rework Phase 1 (owner 2026-12-17/18, docs/rules/PRODUCT_DECISIONS.md; icon option B «Редакционный»): Phosphor
// icons (MIT), no hand-drawn paths.
// - `SubjectBadge`: a white rounded tile with a hairline and the subject's duotone glyph in the subject's ink
//   (tailwind.config.ts `subject`). The lightbulb of «Общее» (no subject) has yellow glass (globals.css
//   `[data-subject="neutral"]`). Colour is never the only cue: every subject has its own drawing. A locked subject is
//   a grey glyph.
// - `ContentTypeIcon`: a bare 16–24 px glyph in the content type's own colour (text, video, check, mock, module review,
//   Повторение); a locked row passes `muted`. Icon rule (owner 2026-12-18): use it where the rows look alike (a
//   module's part list), not in meta lines that already name the part.
// Both are decorative (`aria-hidden`): the subject or kind is always written next to them or read by the row's text.
// Imports are per icon (`dist/csr/<Name>`) so only these glyphs reach the bundle.
import React from "react";
import type { Icon } from "@phosphor-icons/react";
import { ArrowsClockwiseIcon } from "@phosphor-icons/react/dist/csr/ArrowsClockwise";
import { ArrowsLeftRightIcon } from "@phosphor-icons/react/dist/csr/ArrowsLeftRight";
import { BookOpenTextIcon } from "@phosphor-icons/react/dist/csr/BookOpenText";
import { FileTextIcon } from "@phosphor-icons/react/dist/csr/FileText";
import { FlaskIcon } from "@phosphor-icons/react/dist/csr/Flask";
import { LightbulbIcon } from "@phosphor-icons/react/dist/csr/Lightbulb";
import { MathOperationsIcon } from "@phosphor-icons/react/dist/csr/MathOperations";
import { PencilSimpleLineIcon } from "@phosphor-icons/react/dist/csr/PencilSimpleLine";
import { PlayCircleIcon } from "@phosphor-icons/react/dist/csr/PlayCircle";
import { ScalesIcon } from "@phosphor-icons/react/dist/csr/Scales";
import { StarIcon } from "@phosphor-icons/react/dist/csr/Star";
import { TextAaIcon } from "@phosphor-icons/react/dist/csr/TextAa";
import { TimerIcon } from "@phosphor-icons/react/dist/csr/Timer";
import { TranslateIcon } from "@phosphor-icons/react/dist/csr/Translate";
import { cn } from "@/components/ui/utils";

/* ---- subjects: glyph and ink ---- */
const SUBJECT_GLYPH = {
  cmp: ScalesIcon, // Математика 1: сравнение
  ops: MathOperationsIcon, // Математика 2
  ana: ArrowsLeftRightIcon, // Аналогии
  read: BookOpenTextIcon, // Чтение
  gram: TextAaIcon, // Грамматика
  lang: TranslateIcon, // языки
  sci: FlaskIcon, // естественные науки
  neutral: LightbulbIcon, // no subject (ORT «Общее»), unknown icon names
} satisfies Record<string, Icon>;

export type SubjectTone = keyof typeof SUBJECT_GLYPH;

/** Glyph colour of each subject (tailwind.config.ts `subject`). */
const TONE: Record<SubjectTone, string> = {
  cmp: "text-subject-cmp",
  ops: "text-subject-ops",
  ana: "text-subject-ana",
  read: "text-subject-read",
  gram: "text-subject-gram",
  lang: "text-subject-lang",
  sci: "text-subject-sci",
  neutral: "text-subject-neutral",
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

const SIZE = {
  xs: "h-5 w-5 rounded-[6px]",
  sm: "h-6 w-6 rounded-[7px]",
  md: "h-7 w-7 rounded-lg",
  lg: "h-10 w-10 rounded-[11px]",
  xl: "h-12 w-12 rounded-xl",
} as const;
export type BadgeSize = keyof typeof SIZE;

export function SubjectBadge({ tone, size = "md", locked = false, className, children }: {
  tone: SubjectTone;
  size?: BadgeSize;
  /** a locked subject: grey glyph */
  locked?: boolean;
  className?: string;
  /** another glyph in the tile (a catalog course keeps its own subject drawing: atom, flask, …) */
  children?: React.ReactNode;
}) {
  const Glyph = SUBJECT_GLYPH[tone];
  return (
    <span aria-hidden="true" data-subject={tone}
      className={cn("inline-flex shrink-0 items-center justify-center bg-white ring-1 ring-inset ring-slate-200",
        "[&>svg]:h-[62%] [&>svg]:w-[62%]", SIZE[size], locked ? "text-slate-400" : TONE[tone], className)}>
      {children ?? <Glyph weight="duotone" />}
    </span>
  );
}

/** The subject's 8 px colour dot: where a tile would repeat the one beside it (the course menu next to the list,
 * the continue card's subject). The lightbulb's yellow for «Общее». */
const DOT: Record<SubjectTone, string> = {
  cmp: "bg-subject-cmp",
  ops: "bg-subject-ops",
  ana: "bg-subject-ana",
  read: "bg-subject-read",
  gram: "bg-subject-gram",
  lang: "bg-subject-lang",
  sci: "bg-subject-sci",
  neutral: "bg-subject-bulb",
};

export function SubjectDot({ tone, locked = false, className }: { tone: SubjectTone; locked?: boolean; className?: string }) {
  return <span aria-hidden="true" data-subject-dot={tone} className={cn("inline-block h-2 w-2 shrink-0 rounded-full", locked ? "bg-slate-300" : DOT[tone], className)} />;
}

/* ---- content types ---- */
const TYPE_GLYPH = {
  page: FileTextIcon,
  video: PlayCircleIcon,
  check: PencilSimpleLineIcon,
  mock: TimerIcon,
  review: StarIcon,
  repeat: ArrowsClockwiseIcon,
} satisfies Record<string, Icon>;

export type ContentType = keyof typeof TYPE_GLYPH;

/** Each type's colour (the text beside it stays grey). */
const TYPE_TONE: Record<ContentType, string> = {
  page: "text-subject-ops",
  video: "text-[#c6375c]",
  check: "text-subject-read",
  mock: "text-subject-gram",
  review: "text-square-gold",
  repeat: "text-subject-ana",
};

const TYPE_SIZE = { sm: "h-4 w-4", md: "h-5 w-5", lg: "h-6 w-6" } as const;

/** A bare content-type glyph; `children` draws another glyph (a lucide icon) in the same slot. */
export function ContentTypeIcon({ type, size = "md", muted = false, className, children }: {
  type?: ContentType;
  size?: keyof typeof TYPE_SIZE;
  /** a locked or inactive row: grey */
  muted?: boolean;
  className?: string;
  children?: React.ReactNode;
}) {
  const Glyph = type ? TYPE_GLYPH[type] : null;
  return (
    <span aria-hidden="true" data-content-type={type ?? "other"}
      className={cn("inline-flex shrink-0 items-center justify-center [&>svg]:h-full [&>svg]:w-full", TYPE_SIZE[size],
        className, type && !muted ? TYPE_TONE[type] : muted ? "text-slate-400" : null)}>
      {Glyph ? <Glyph weight={type === "review" ? "fill" : "regular"} /> : children}
    </span>
  );
}
