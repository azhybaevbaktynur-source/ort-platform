"use client";

// Diagnostic onboarding D5a (DIAGNOSTIC_ONBOARDING_DESIGN C.4, C.7; UX research §7): small shared pieces of the plan
// screens. The band is always a word (the dots only show how much evidence there is: 0–5 answers, not mastery; C.7
// accessibility), never a percent below 10 answers (E1 rule). «не измерено» is its own state: grey word, no dots.
import React from "react";
import { bandKey, type Band, type Lean, type MinutesSource } from "@/lib/lms/plan";
import { cn } from "@/components/ui";

type T = (key: string, params?: Record<string, string | number>) => string;

export const EVIDENCE_DOTS = 5;

const DOT_TONE: Record<string, string> = {
  weak: "bg-amber-500",
  mixed: "bg-brand-400",
  strong: "bg-brand-700",
  unknown: "bg-slate-400",
};

/** «●●○○○ слабо»: the filled dots are the topic's answers (capped at 5), the word is the band. */
export function BandMark({ band, lean, answers, t, className }: {
  band: Band | string; lean: Lean | string | null | undefined; answers: number; t: T; className?: string;
}) {
  const filled = Math.min(EVIDENCE_DOTS, Math.max(0, answers));
  const word = <span className={cn("text-meta font-medium", band === "unknown" ? "text-slate-500" : "text-slate-700")}>{t(bandKey(band, lean, answers))}</span>;
  if (band === "unknown" && filled === 0) return <span className={cn("inline-flex shrink-0", className)}>{word}</span>;
  return (
    <span className={cn("inline-flex shrink-0 items-center gap-2", className)}>
      <span aria-hidden="true" className="flex items-center gap-1">
        {Array.from({ length: EVIDENCE_DOTS }, (_, i) => (
          <span key={i} className={cn("h-2 w-2 rounded-full", i < filled ? DOT_TONE[band] ?? DOT_TONE.unknown : "bg-slate-200")} />
        ))}
      </span>
      {word}
      <span className="sr-only">{t("plan.topics.answers", { count: answers })}</span>
    </span>
  );
}

/** «≈ 21 мин» with its source («оценка» / «по данным учеников»). */
export function minutesLine(t: T, minutes: number | null | undefined, source: MinutesSource): string {
  if (!minutes) return "";
  return t(source === "measured" ? "plan.diag.minutesMeasured" : "plan.diag.minutesEstimate", { minutes });
}

/** Topic order of «Прогресс» and the teacher summary: weak, mixed, unknown, strong. */
const ORDER: Record<string, number> = { weak: 0, mixed: 1, unknown: 2, strong: 3 };
export const byBand = <X extends { band: string }>(a: X, b: X) => (ORDER[a.band] ?? 2) - (ORDER[b.band] ?? 2);
