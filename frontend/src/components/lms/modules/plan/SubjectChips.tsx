"use client";

// Student step 1 S3 (STUDENT_STEP1_DESIGN §6.2): «Мой план» · Математика · Аналогии · Чтение · Грамматика, a toggle
// group above the plan (only the subjects the course has; the neutral subject has no chip). The choice lives in
// `?subject=` (PlanView); on a phone the row scrolls sideways inside itself, never the page.
// G1: the subjects, their names and marks come from the course's exam profile (`useProfile`).
import React from "react";
import { ListChecks } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { profilePart, subjectIcon, subjectLabel, useProfile } from "@/lib/lms/profile";
import { SubjectBadge as Badge, SubjectDot as Dot, toneOfIcon, type BadgeSize } from "@/components/lms/SubjectBadge";
import { cn, focusRing } from "@/components/ui";

/** Slice 2: the subject's solid circle (`components/lms/SubjectBadge.tsx`), its colour and glyph from the profile's
 * icon name (ORT: Задачи for math, Аналогии, Чтение, Грамматика; a neutral light bulb for general lessons and for a
 * subject the profile does not know). `muted`: a locked module or lesson (grey outline). */
export function SubjectBadge({ subject, muted = false, size = "md", className }: {
  subject: string | null; muted?: boolean; size?: BadgeSize; className?: string;
}) {
  const profile = useProfile();
  return <Badge tone={toneOfIcon(subjectIcon(profile, subject))} locked={muted} size={size} className={className} />;
}

/** A subject's colour dot (the course menu: the list beside it carries the tile). */
export function SubjectDot({ subject, muted = false, className }: { subject: string | null; muted?: boolean; className?: string }) {
  const profile = useProfile();
  return <Dot tone={toneOfIcon(subjectIcon(profile, subject))} locked={muted} className={className} />;
}

/** An exam part's circle (М1 Сравнение, М2 Задачи, …) from the profile's part icon. */
export function PartBadge({ part, size = "sm", className }: { part: string; size?: BadgeSize; className?: string }) {
  const profile = useProfile();
  return <Badge tone={toneOfIcon(profilePart(profile, part)?.icon)} size={size} className={className} />;
}

/** G0/G1: a module row of a course without an exam profile shows the module's number (1-based course order) in the
 * same square instead of a neutral subject mark. */
export function ModuleNumberBadge({ number, muted = false }: { number: number; muted?: boolean }) {
  return (
    <span aria-hidden="true" data-module-number className={cn(
      "inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-sm font-semibold tabular-nums",
      muted ? "bg-slate-100 text-slate-400" : "bg-brand-50 text-brand-700",
    )}>
      {number}
    </span>
  );
}

export function SubjectChips({ subjects, value, onChange }: {
  /** chip subject keys, in chip order */
  subjects: string[];
  /** null = «Мой план» */
  value: string | null;
  onChange: (next: string | null) => void;
}) {
  const { t } = useTranslation();
  const profile = useProfile();
  const chip = (key: string, label: string, icon: React.ReactNode, pressed: boolean, next: string | null) => (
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
      {subjects.map((s) => chip(s, subjectLabel(t, profile, s), <SubjectBadge subject={s} size="xs" />, value === s, s))}
    </div>
  );
}
