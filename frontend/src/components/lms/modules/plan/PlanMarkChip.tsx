"use client";

// Diagnostic onboarding D5b (DIAGNOSTIC_ONBOARDING_DESIGN C.6 «Уроки»; UX research §6): the study-plan mark of a module
// on «Уроки» as a small text chip (text first, colour second; gold stays for achievements). Tapping it opens the reason
// sheet (ExamPath). `likely` is a `normal` module whose topics all lean «known» (no review quiz to point at).
import React from "react";
import { useTranslation } from "@/lib/i18n/context";
import type { PlanMark } from "@/lib/lms/examSpace";
import { cn, focusRing } from "@/components/ui";

export type ChipMark = "start_here" | "review_first" | "likely" | "known" | "optional";

export interface ModuleMarkInfo {
  mark: ChipMark;
  reason: { weak?: string[]; strong?: string[]; unknown?: string[] };
}

/** The chip of a module's plan entry, or null (a plain `normal` module has none). */
export function chipMarkOf(plan: { mark: PlanMark; reason: Record<string, unknown> } | undefined | null): ModuleMarkInfo | null {
  if (!plan) return null;
  const list = (k: string) => (Array.isArray(plan.reason[k]) ? (plan.reason[k] as unknown[]).map(String) : []);
  const reason = { weak: list("weak"), strong: list("strong"), unknown: list("unknown") };
  if (plan.mark === "normal") {
    const likely = reason.strong.length > 0 && reason.weak.length === 0 && reason.unknown.length === 0;
    return likely ? { mark: "likely", reason } : null;
  }
  return { mark: plan.mark, reason };
}

const TONE: Record<ChipMark, string> = {
  start_here: "bg-brand-50 text-brand-800 ring-brand-300",
  review_first: "bg-amber-50 text-amber-900 ring-amber-300",
  likely: "bg-white text-slate-700 ring-slate-300",
  known: "bg-slate-100 text-slate-700 ring-slate-200",
  optional: "bg-white text-slate-500 ring-slate-200",
};

export function PlanMarkChip({ mark, onClick }: { mark: ChipMark; onClick: () => void }) {
  const { t } = useTranslation();
  return (
    <button type="button" onClick={onClick} aria-haspopup="dialog" data-mark={mark}
      className={cn("inline-flex min-h-8 items-center rounded-full px-2.5 text-meta font-medium ring-1 ring-inset hover:brightness-95",
        TONE[mark], focusRing)}>
      {t(`plan.mark.${mark}`)}
    </button>
  );
}
