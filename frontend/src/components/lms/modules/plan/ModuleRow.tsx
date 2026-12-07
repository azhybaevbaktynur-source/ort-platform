"use client";

// Student step 1 S3 (STUDENT_STEP1_DESIGN §6.2): a module in the plan: status, subject mark, the display title (the
// server strips a legacy «NN.»), duration when closed, «k из n» when open, the Pro chip of a locked tier, why a module
// waits; opening it lists its lessons (own rows) on a guide line. `#module-{id}` stays the anchor of the lesson page's
// breadcrumb. G1: a course without an exam profile shows the module's number in the mark's place (no subject mark).
import React, { useId } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { pickLocalized } from "@/lib/lms/localized";
import type { ModuleStudentOut } from "@/lib/lms/modulesTypes";
import { useProfile } from "@/lib/lms/profile";
import { useCourse } from "@/components/lms/CourseContext";
import { cn, focusRing } from "@/components/ui";
import { ModuleStateBadge, useLockReasonText } from "../moduleUi";
import { formatDuration, isDone } from "../lessons";
import { ProChip } from "../ProLockCard";
import { moduleFinished, moduleSubject, shownCounts, type PlanRef } from "./plan";
import { LessonRow, PlanStatus, type PlanCtx } from "./LessonRow";
import { ModuleNumberBadge, SubjectBadge } from "./SubjectChips";
import { PlanMarkChip } from "./PlanMarkChip";

export function ModuleRow({ mod, number, rows, open, current, onToggle, ctx, muted = false }: {
  mod: ModuleStudentOut;
  /** the module's number in the course (1-based), shown when the course has no exam profile */
  number: number;
  /** the module's own rows (lessons, unattached checks, tests) */
  rows: PlanRef[];
  open: boolean;
  /** holds «Далее» */
  current: boolean;
  onToggle: () => void;
  ctx: PlanCtx;
  /** D5b: an optional or folded-known module of the study plan (grey title) */
  muted?: boolean;
}) {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const profile = useProfile();
  const reasonText = useLockReasonText();
  const listId = useId();
  const titleId = `module-${mod.id}-title`;
  const metaId = `module-${mod.id}-meta`;
  const title = pickLocalized(mod.title, lang, course.default_language) || t("modules.untitledModule");
  const subject = moduleSubject(mod);
  const { done, total } = shownCounts(mod, rows, isDone); // sux-fix1: the same units as the rows shown
  const finished = moduleFinished(mod, isDone);
  const locked = mod.state === "locked" || !!mod.access_locked;
  const duration = formatDuration(mod.duration_s ?? rows.reduce((a, r) => a + (r.item.duration_s ?? 0), 0), t);
  const status = finished ? "done" : locked ? "locked" : current ? "current" : "open";
  const reasons = mod.state === "locked" ? mod.lock_reasons.map((r) => reasonText(r, course.default_language)).filter(Boolean) : [];
  const Chevron = open ? ChevronDown : ChevronRight;
  const mark = ctx.markOf?.(mod) ?? null; // D5b: the study plan's chip, a button of its own under the title
  return (
    <section id={`module-${mod.id}`} aria-labelledby={titleId} className="scroll-mt-20">
      <h3>
        <button type="button" onClick={onToggle} aria-expanded={open} aria-controls={listId} aria-labelledby={titleId} aria-describedby={metaId}
          className={cn(
            "flex min-h-11 w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left max-sm:gap-2 max-sm:px-2",
            focusRing, "focus-visible:ring-offset-0",
            open && current ? "bg-brand-50" : "hover:bg-slate-50",
          )}>
          <PlanStatus kind={status} />
          {profile
            ? <SubjectBadge subject={subject} muted={locked && !finished} />
            : <ModuleNumberBadge number={number} muted={locked && !finished} />}
          {/* sux-fix1: on phones the title takes the row and the chips go under it (no mid-word breaks) */}
          <span className="flex min-w-0 flex-1 flex-col gap-1 sm:flex-row sm:items-center sm:gap-3">
            <span id={titleId} className={cn("min-w-0 break-words text-[15px] font-medium leading-5 sm:flex-1", (locked && !finished) || muted ? "text-slate-600" : "text-slate-900")}>
              {title}
            </span>
            <span id={metaId} className="flex flex-wrap items-center gap-2 text-sm leading-5 tabular-nums text-slate-500 empty:hidden sm:shrink-0 sm:flex-nowrap">
              {mod.access_locked && <ProChip />}
              {/* teacher courses: the module state where a rule decides it (as the old list) */}
              {mod.state && !mod.access_locked && (mod.state === "locked" || mod.items.some((i) => i.requirement)) && <ModuleStateBadge state={mod.state} />}
              {open && total > 0
                ? <span>{t("modules.plan.figureValue", { done, total })}</span>
                : duration ? <span className="hidden sm:inline">{duration}</span> : null}
              {!open && duration && <span className="sr-only sm:hidden">{duration}</span>}
            </span>
          </span>
          <Chevron aria-hidden="true" className="h-4 w-4 shrink-0 text-slate-400" />
        </button>
      </h3>
      {mark && ctx.onMark && (
        <div className="-mt-1 pb-1.5 pl-[4.75rem] pr-3 max-sm:pl-[4.5rem]">
          <PlanMarkChip mark={mark.mark} onClick={() => ctx.onMark?.(mod, mark)} />
        </div>
      )}
      {reasons.length > 0 && (
        <p className="pb-1 pl-[4.75rem] pr-3 text-sm leading-5 text-slate-600 max-sm:pl-[4.5rem]">{reasons.join(" · ")}</p>
      )}
      <div id={listId} hidden={!open}>
        {rows.length === 0 ? (
          <p className="py-2 pl-[4.75rem] pr-3 text-sm leading-5 text-slate-600 max-sm:pl-[4.5rem]">{t("modules.noItemsStudent")}</p>
        ) : (
          <ul className="ml-[1.375rem] space-y-1 border-l border-slate-200 py-1 pl-1 max-sm:ml-[1.125rem] sm:pl-4">
            {rows.map((r) => <LessonRow key={r.item.id} row={r} subject={subject} ctx={ctx} />)}
          </ul>
        )}
      </div>
    </section>
  );
}
