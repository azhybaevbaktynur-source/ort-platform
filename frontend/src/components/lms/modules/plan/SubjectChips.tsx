"use client";

// Student step 1 S3 (STUDENT_STEP1_DESIGN §6.2): «Мой план» · Математика · Аналогии · Чтение · Грамматика, a toggle
// group above the plan (only the subjects the course has; `general` has no chip). The choice lives in `?subject=`
// (PlanView); on a phone the row scrolls sideways inside itself, never the page.
import React from "react";
import { BookOpen, Calculator, Lightbulb, Link2, ListChecks, PenLine } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import type { Subject } from "@/lib/lms/modulesTypes";
import { cn, focusRing } from "@/components/ui";

const ICONS: Record<Subject, React.ComponentType<{ className?: string; "aria-hidden"?: boolean | "true" }>> = {
  math: Calculator,
  analogies: Link2,
  reading: BookOpen,
  grammar: PenLine,
  general: Lightbulb,
};

/** The subject's mark (calculator, link, book, pencil; a light bulb for general lessons). */
export function SubjectIcon({ subject, className = "h-4 w-4" }: { subject: Subject; className?: string }) {
  const Icon = ICONS[subject] ?? Lightbulb;
  return <Icon aria-hidden="true" className={cn("shrink-0", className)} />;
}

/** The tinted square that carries the subject mark in module and lesson rows. */
export function SubjectBadge({ subject, muted = false, size = "md" }: { subject: Subject; muted?: boolean; size?: "sm" | "md" }) {
  return (
    <span aria-hidden="true" className={cn(
      "inline-flex shrink-0 items-center justify-center rounded-lg",
      size === "sm" ? "h-6 w-6" : "h-7 w-7",
      muted ? "bg-slate-100 text-slate-400" : "bg-brand-50 text-brand-700",
    )}>
      <SubjectIcon subject={subject} className={size === "sm" ? "h-3.5 w-3.5" : "h-4 w-4"} />
    </span>
  );
}

export function SubjectChips({ subjects, value, onChange }: {
  subjects: Exclude<Subject, "general">[];
  /** null = «Мой план» */
  value: Exclude<Subject, "general"> | null;
  onChange: (next: Exclude<Subject, "general"> | null) => void;
}) {
  const { t } = useTranslation();
  const chip = (key: string, label: string, icon: React.ReactNode, pressed: boolean, next: Exclude<Subject, "general"> | null) => (
    <button key={key} type="button" aria-pressed={pressed} onClick={() => onChange(next)}
      className={cn(
        "inline-flex min-h-11 shrink-0 items-center gap-2 whitespace-nowrap rounded-full border px-4 text-[15px] font-medium leading-5 transition-colors max-sm:min-h-10 max-sm:px-3.5",
        focusRing,
        pressed ? "border-navy-800 bg-navy-800 text-white" : "border-slate-200 bg-white text-slate-700 hover:border-brand-200 hover:bg-brand-50",
      )}>
      {icon}{label}
    </button>
  );
  return (
    <div role="group" aria-label={t("modules.plan.chipsLabel")}
      className="-mx-4 flex gap-2 overflow-x-auto overscroll-x-contain px-4 pb-0.5 [scrollbar-width:none] sm:mx-0 sm:flex-wrap sm:overflow-visible sm:px-0">
      {chip("plan", t("modules.plan.myPlan"), <ListChecks aria-hidden="true" className="h-4 w-4 shrink-0" />, value === null, null)}
      {subjects.map((s) => chip(s, t(`modules.plan.subject.${s}`), <SubjectIcon subject={s} />, value === s, s))}
    </div>
  );
}
