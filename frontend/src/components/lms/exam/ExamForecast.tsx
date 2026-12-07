"use client";

// Exam space E3 (docs/phases/EXAM_SPACE_DESIGN.md B.4; owner answer Q4): the score estimate of «Сегодня» and «Прогресс».
// - The label is the owner's wording: «Оценка по пробным тестам BilimSpace: примерно 150–180 баллов.» and on its own line
//   «Это не прогноз официального результата ОРТ.» (the exam's name from its family, else its title); the whole sentence
//   is the block's accessible name. No band: «Пройдите пробный тест полностью…» or, when the newest usable mock is too
//   old, «Оценка устарела…».
// - `ForecastHelp` («Как считается оценка») explains the calculation with the server's own parameters
//   (`forecast_rules`: window, number of mocks, the widths): no number is written in the frontend
//   (COURSE_GENERALITY_AUDIT §7.4).
import React, { useId, useState } from "react";
import { ChevronDown, Star } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { formatDateIntl, parseApiDate } from "@/lib/format";
import type { ForecastOut, ForecastRulesOut } from "@/lib/lms/examSpace";
import { pickLocalized } from "@/lib/lms/localized";
import { useCourse } from "@/components/lms/CourseContext";
import { cn, focusRing } from "@/components/ui";

/** The exam's name for the disclaimer: its family («ОРТ») when the dictionary has one, else the course title. */
function useExamName(): string {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const family = course.exam_family;
  if (family) {
    const key = `exam.family.${family}`;
    const s = t(key);
    if (s && s !== key) return s;
  }
  return pickLocalized(course.title, lang, course.default_language);
}

export function ForecastSummary({ forecast, stale, className, detail = false }: {
  forecast: ForecastOut | null; stale: boolean; className?: string; detail?: boolean;
}) {
  const { lang, t } = useTranslation();
  const exam = useExamName();
  if (!forecast) {
    return <p className={cn("text-sm leading-5 text-slate-600", className)}>{stale ? t("exam.forecast.stale") : t("exam.forecast.none")}</p>;
  }
  const label = t("exam.forecast.label", { low: forecast.low, high: forecast.high });
  const disclaimer = t("exam.forecast.disclaimer", { exam });
  const newest = parseApiDate(forecast.newest_at);
  const date = newest ? formatDateIntl(newest, lang, { day: "numeric", month: "long" }) : "";
  return (
    <div role="group" aria-label={`${label} ${disclaimer}`}
      className={cn("rounded-xl border border-gold-300 bg-gold-50 px-3 py-2.5 text-gold-900", className)}>
      <p className="flex items-start gap-2 text-sm font-semibold leading-5">
        <Star aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" /><span className="min-w-0 break-words">{label}</span>
      </p>
      <p className="mt-1 pl-6 text-meta">{disclaimer}</p>
      {detail && date && <p className="mt-1 pl-6 text-meta">{t("exam.forecast.basedOn", { n: forecast.based_on, date })}</p>}
    </div>
  );
}

/** «Как считается оценка»: a disclosure with the calculation in one paragraph (Q4 limits included). */
export function ForecastHelp({ rules, className }: { rules: ForecastRulesOut; className?: string }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <div className={className}>
      <button type="button" aria-expanded={open} aria-controls={id} onClick={() => setOpen((v) => !v)}
        className={cn("inline-flex min-h-11 items-center gap-1 rounded text-sm font-medium text-brand-700 hover:underline sm:min-h-9", focusRing)}>
        {t("exam.forecast.howTitle")}
        <ChevronDown aria-hidden="true" className={cn("h-4 w-4 transition-transform", open && "rotate-180")} />
      </button>
      <p id={id} hidden={!open} className="mt-1 text-sm leading-6 text-slate-700">
        {t("exam.forecast.help", {
          mocks: rules.max_mocks, days: rules.window_days, one: rules.single_half_width, min: rules.min_half_width,
        })}
      </p>
    </div>
  );
}
