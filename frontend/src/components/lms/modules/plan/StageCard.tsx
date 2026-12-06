"use client";

// Student step 1 S3 (STUDENT_STEP1_DESIGN §6.2): one card per stage: status, «Этап N», the stage title and «Пройден» /
// «Модуль k из n» / «n модулей». Only the current stage starts open; a finished stage is one line. Opening a stage lists
// its modules (ModuleRow).
import React, { useId } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { pickLocalized } from "@/lib/lms/localized";
import { useCourse } from "@/components/lms/CourseContext";
import { cn, focusRing } from "@/components/ui";
import { stageStatus, type StageGroup } from "./plan";
import { PlanStatus } from "./LessonRow";

export function StageCard({ group, current, currentModule, open, onToggle, children }: {
  group: StageGroup;
  current: boolean;
  currentModule: string | null;
  open: boolean;
  onToggle: () => void;
  children: React.ReactNode;
}) {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const bodyId = useId();
  const { stage } = group;
  const labelId = `stage-${stage.id}-label`;
  const titleId = `stage-${stage.id}-title`;
  const title = pickLocalized(stage.title, lang, course.default_language);
  const st = stageStatus(group, current, currentModule);
  const statusText = st.kind === "done" ? t("modules.plan.stageDone")
    : st.kind === "current" ? t("modules.plan.stageModuleOf", { k: st.k, n: st.n })
      : t("modules.plan.stageModules", { count: st.n });
  const Chevron = open ? ChevronDown : ChevronRight;
  return (
    <div id={`stage-${stage.id}`} data-stage=""
      className={cn("overflow-hidden rounded-card border bg-white", open ? "border-brand-200" : "border-slate-200")}>
      <h2>
        <button type="button" onClick={onToggle} aria-expanded={open} aria-controls={bodyId} aria-labelledby={`${labelId} ${titleId}`}
          aria-describedby={`stage-${stage.id}-status`}
          className={cn("flex min-h-[3.25rem] w-full items-center gap-3 px-4 py-3 text-left sm:px-5", focusRing, "focus-visible:ring-inset focus-visible:ring-offset-0")}>
          <PlanStatus kind={st.kind === "done" ? "done" : current ? "current" : "open"} />
          <span className="flex min-w-0 flex-1 flex-col gap-0.5 sm:flex-row sm:items-center sm:gap-6">
            <span id={labelId} className={cn("shrink-0 text-[13px] font-medium leading-5 sm:w-14", current ? "text-brand-700" : "text-slate-500")}>
              {t("modules.plan.stage", { n: stage.position })}
            </span>
            <span id={titleId} className="min-w-0 break-words text-base font-semibold leading-6 text-slate-900">{title}</span>
          </span>
          <span id={`stage-${stage.id}-status`} className="sr-only shrink-0 text-sm leading-5 text-slate-500 sm:not-sr-only">{statusText}</span>
          <Chevron aria-hidden="true" className="h-4 w-4 shrink-0 text-slate-400" />
        </button>
      </h2>
      {/* phones (mobile fix): the module rows take the card's width (no inner inset) */}
      <div id={bodyId} hidden={!open} className="border-t border-slate-100 px-2 py-2 max-sm:px-1 max-sm:py-1 sm:px-3">
        {children}
      </div>
    </div>
  );
}
