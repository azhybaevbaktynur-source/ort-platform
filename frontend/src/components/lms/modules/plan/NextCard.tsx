"use client";

// Student step 1 S3 (STUDENT_STEP1_DESIGN §6.2, 3B): the «Далее» card at the top of «Уроки»: the next lesson, its kind
// and length and one primary action («Продолжить» / «Начать»), or the course's one state (only Pro left: the
// ProCallout under the card carries the action; opens later; finished: «Повторить с начала»; nothing yet); then two
// figures «Уроки N из M» and «Проверки N из M» (the checks figure only when the course has checks).
import React from "react";
import { ArrowRight, RotateCcw } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { pickLocalized } from "@/lib/lms/localized";
import type { ModulesStudentOut } from "@/lib/lms/modulesTypes";
import { useCourse } from "@/components/lms/CourseContext";
import { LinkButton, cn } from "@/components/ui";
import { useItemKindText } from "../moduleUi";
import { courseProgress, formatDuration, isDone, lessonHref, overviewState } from "../lessons";
import { checkCounts, isLessonCheck, moduleSubject, type PlanRef } from "./plan";
import { SubjectBadge } from "./SubjectChips";

function Figure({ label, done, total }: { label: string; done: number; total: number }) {
  const { t } = useTranslation();
  const value = t("modules.plan.figureValue", { done, total });
  const pct = total > 0 ? Math.round((Math.min(done, total) / total) * 100) : 0;
  return (
    <div className="min-w-0">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 text-sm leading-5 max-sm:text-meta">
        <span className="text-slate-700">{label}</span>
        <span className="font-semibold tabular-nums text-slate-900">{value}</span>
      </div>
      <div role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={total} aria-valuenow={Math.min(done, total)} aria-valuetext={value}
        className="mt-2 h-1.5 overflow-hidden rounded-full bg-brand-50 max-sm:mt-1.5">
        <div className="h-full rounded-full bg-brand-600 transition-[width]" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function NextCard({ rows, units, data, base, onOpen }: {
  /** own rows (planRows): «Далее» and the states */
  rows: PlanRef[];
  /** lesson units: the fallback of «Уроки N из M» on an older backend */
  units: PlanRef[];
  data: ModulesStudentOut;
  base: string;
  /** a test's view fact when «Далее» opens its lobby */
  onOpen?: (ref: PlanRef) => (() => void) | undefined;
}) {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const kindText = useItemKindText();
  const lessons = courseProgress(data, units);
  const checks = checkCounts(data.modules, data.progress, isDone);
  const st = overviewState(rows, data.up_next);

  let eyebrow: string | null = null;
  let title: string;
  let line: React.ReactNode = null;
  let action: React.ReactNode = null;
  if (st.kind === "next") {
    const { item, mod } = st.next;
    eyebrow = t("modules.plan.next");
    title = pickLocalized(item.title, lang, course.default_language) || t("modules.untitledItem");
    const video = item.kind === "video" || (item.kind === "url" && !!item.video);
    const kind = item.kind === "page" ? t("modules.plan.lesson")
      : video ? t("modules.syllabus.video")
        : isLessonCheck(item) ? t("modules.plan.check")
          : kindText(item.kind, item.link?.assignment_kind ?? null);
    const duration = formatDuration(item.duration_s, t);
    line = (
      <span className="flex items-center gap-2">
        <SubjectBadge subject={moduleSubject(mod)} size="sm" />
        <span>{duration ? `${kind} · ${duration}` : kind}</span>
      </span>
    );
    action = (
      <LinkButton href={lessonHref(base, st.next)} onClick={onOpen?.(st.next)} size="lg"
        rightIcon={<ArrowRight aria-hidden="true" className="h-4 w-4" />} className="w-full shrink-0 max-sm:min-h-11 sm:w-auto">
        {lessons.done > 0 ? t("modules.plan.continue") : t("modules.plan.start")}
      </LinkButton>
    );
  } else if (st.kind === "pro") {
    title = t("modules.overview.proLeft");
  } else if (st.kind === "later") {
    title = t("modules.overview.later");
  } else if (st.kind === "finished") {
    title = t("modules.overview.completed");
    line = t("modules.syllabus.doneBody");
    action = (
      <LinkButton href={lessonHref(base, rows[0])} variant="secondary" leftIcon={<RotateCcw aria-hidden="true" className="h-4 w-4" />} className="w-full shrink-0 sm:w-auto">
        {t("modules.overview.restart")}
      </LinkButton>
    );
  } else {
    title = t("modules.overview.emptyTitle");
    line = t("modules.overview.emptyBody");
  }

  return (
    <section aria-labelledby="course-overview-title" className="overflow-hidden rounded-card border border-slate-200 bg-white">
      <div className="flex flex-col gap-4 bg-gradient-to-br from-white to-brand-50/60 p-4 max-sm:gap-3 max-sm:p-3 sm:flex-row sm:items-center sm:justify-between sm:p-5">
        <div className="min-w-0">
          {eyebrow && <p className="text-xs font-semibold uppercase leading-4 tracking-wider text-slate-500">{eyebrow}</p>}
          <h2 id="course-overview-title" className={cn("break-words text-lg font-semibold leading-7 text-slate-900 max-sm:text-heading", eyebrow && "mt-1")}>{title}</h2>
          {line && <p className="mt-1 break-words text-sm leading-5 text-slate-600">{line}</p>}
        </div>
        {action}
      </div>
      {lessons.total > 0 && (
        // phones: the two figures side by side in a tighter block (mobile fix)
        <div className={cn("grid gap-4 border-t border-slate-100 px-4 py-4 max-sm:px-3 max-sm:py-3 sm:px-5", checks.total > 0 && "grid-cols-2 max-sm:gap-3 sm:gap-6")}>
          <Figure label={t("modules.plan.lessonsFigure")} done={lessons.done} total={lessons.total} />
          {checks.total > 0 && <Figure label={t("modules.plan.checksFigure")} done={checks.done} total={checks.total} />}
        </div>
      )}
    </section>
  );
}
