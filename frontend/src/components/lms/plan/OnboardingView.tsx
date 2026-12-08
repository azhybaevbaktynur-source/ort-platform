"use client";

// Diagnostic onboarding D5a (DIAGNOSTIC_ONBOARDING_DESIGN C.4, C.6; owner 2026-12-07 follow-up (a), (b)): the first
// screen of an exam at `/courses/{exam}/start`. Three cards (stacked on phones, side by side from 1024 px): the exam date,
// the weekly hours (chips), and the diagnostic with one row per block (part, questions, honest minutes: the estimate or
// the measured median, C.4), the total «≈ N мин, можно частями», and ONE primary «Начать диагностику» (subline: the first
// block's minutes) that runs the blocks one after another (`DiagnosticStarter` and the one player); «Пропустить» is a text link with its cost.
// UX research (docs/research/DIAGNOSTIC_UX_RESEARCH.md §1): one screen, two inputs, the date pre-filled from the course's
// exam date, hour ranges as chips with «≈ N мин в день». The date and hours are saved with whichever choice the student
// makes (`PUT /plan`); «Позже» goes back to «Сегодня» without choosing (this tab only). Without a diagnostic form the
// third card says so and the date step is saved with «Сохранить».
import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { CalendarDays, Clock3, ListChecks } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import {
  WEEKLY_HOURS_CHIPS, dismissOnboarding, perDayMinutes, getDiagnostic, invalidatePlan, planOff, putPlan, putPlanCache, skipDiagnostic,
  usePlan, type DiagnosticSetOut, type PlanIn,
} from "@/lib/lms/plan";
import { partLabel, useProfile } from "@/lib/lms/profile";
import { useCourse } from "@/components/lms/CourseContext";
import { useErrorText } from "@/components/lms/home/useErrorText";
import { ToCourseTab } from "@/components/lms/course/ToCourseTab";
import { Button, ErrorState, Input, LinkButton, LoadingState, cn, focusRing } from "@/components/ui";
import { minutesLine } from "./PlanBits";

const CARD = "rounded-card border border-slate-200 bg-white p-card";

function todayIso(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function CardTitle({ icon, id, children }: { icon: React.ReactNode; id: string; children: React.ReactNode }) {
  return (
    <h2 id={id} className="flex items-center gap-2 break-words text-heading font-semibold text-slate-900">
      <span aria-hidden="true" className="flex h-8 w-8 shrink-0 items-center justify-center rounded-control bg-brand-50 text-brand-700">{icon}</span>
      {children}
    </h2>
  );
}

export function OnboardingView() {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const profile = useProfile();
  const router = useRouter();
  const errorText = useErrorText();
  const base = `/${lang}/courses/${course.id}`;
  const { data: plan, error: planError, refresh } = usePlan(course.id, lang);
  const [set, setSet] = useState<DiagnosticSetOut | null>(null);
  const [setLoadError, setSetLoadError] = useState<unknown>(null);
  const [date, setDate] = useState<string | null>(null);
  const [hours, setHours] = useState<number | null | undefined>(undefined);
  const [busy, setBusy] = useState<"start" | "skip" | "save" | null>(null);
  const [error, setError] = useState<unknown>(null);

  // the set (blocks with their block numbers); its first read records that the onboarding was offered (C.10)
  useEffect(() => {
    let alive = true;
    getDiagnostic(course.id).then((s) => { if (alive) setSet(s); }, (e) => { if (alive) setSetLoadError(e); });
    return () => { alive = false; };
  }, [course.id]);

  // the course's exam date (in the future) pre-fills the field when the student has none yet
  const courseDate = course.exam_date && course.exam_date >= todayIso() ? course.exam_date : "";
  const shownDate = date ?? plan?.exam_date ?? courseDate;
  const shownHours = hours === undefined ? (plan?.weekly_minutes ?? null) : hours;
  const changes = useMemo<PlanIn>(() => {
    const body: PlanIn = {};
    if (shownDate !== (plan?.exam_date ?? "")) body.exam_date = shownDate || null;
    if (hours !== undefined && hours !== (plan?.weekly_minutes ?? null)) body.weekly_minutes = hours;
    return body;
  }, [shownDate, hours, plan]);

  if (planOff(planError)) return <ToCourseTab courseId={course.id} path="" />;
  if (planError && !plan) return <ErrorState message={errorText(planError)} onRetry={() => void refresh()} />;
  if (!plan || (!set && !setLoadError)) return <LoadingState rows={4} label={t("lms.common.loading")} />;

  const saveChanges = async () => {
    if (Object.keys(changes).length === 0) return;
    putPlanCache(course.id, lang, await putPlan(course.id, changes, lang));
  };

  const run = async (kind: "start" | "skip" | "save") => {
    setBusy(kind);
    setError(null);
    try {
      await saveChanges();
      if (kind === "skip") {
        await skipDiagnostic(course.id);
        invalidatePlan(course.id);
        router.push(base);
      } else if (kind === "start") {
        router.push(`${base}/start/run`);
      } else {
        invalidatePlan(course.id);
        router.push(`${base}/plan`);
      }
    } catch (e) {
      setError(e);
      setBusy(null);
    }
  };

  const blocks = set?.available ? set.blocks : [];
  const open = blocks.find((b) => b.status !== "done") ?? null;
  const started = blocks.some((b) => b.status !== "not_started");
  const done = blocks.length > 0 && !open;
  const total = blocks.reduce((n, b) => n + (b.minutes ?? 0), 0);
  const startLabel = started ? t("plan.onboarding.continue") : t("plan.onboarding.start");
  const startSub = open?.minutes
    ? t(started ? "plan.onboarding.nextBlockMinutes" : "plan.onboarding.firstBlockMinutes", { n: open.block_no, minutes: open.minutes })
    : "";

  return (
    <div className="flex w-full flex-col gap-section">
      <div>
        <h1 className="break-words text-title font-bold text-slate-900">{t("plan.onboarding.title")}</h1>
        <p className="mt-1 max-w-2xl text-body text-slate-600">{t("plan.onboarding.lead")}</p>
      </div>

      <div className="grid gap-section lg:grid-cols-3 lg:items-start">
        <section aria-labelledby="onb-when" className={CARD}>
          <CardTitle id="onb-when" icon={<CalendarDays className="h-4 w-4" />}>{t("plan.onboarding.when")}</CardTitle>
          <Input type="date" containerClassName="mt-4" label={t("plan.onboarding.dateLabel")} hint={t("plan.onboarding.whenHint")}
            min={todayIso()} value={shownDate} onChange={(e) => setDate(e.target.value)} className="text-base" />
        </section>

        <section aria-labelledby="onb-hours" className={CARD}>
          <CardTitle id="onb-hours" icon={<Clock3 className="h-4 w-4" />}>{t("plan.onboarding.hours")}</CardTitle>
          <div role="radiogroup" aria-labelledby="onb-hours" className="mt-4 grid grid-cols-2 gap-2">
            {WEEKLY_HOURS_CHIPS.map((h) => {
              const on = shownHours === h.minutes;
              return (
                <button key={h.key} type="button" role="radio" aria-checked={on} onClick={() => setHours(on ? null : h.minutes)}
                  className={cn("flex min-h-12 flex-col items-start justify-center rounded-control border px-3 py-2 text-left transition-colors", focusRing,
                    on ? "border-brand-600 bg-brand-50 ring-1 ring-brand-600" : "border-slate-200 bg-white hover:border-brand-300")}>
                  <span className="text-ui font-semibold text-slate-900">{t(`plan.onboarding.hoursChips.${h.key}`)}</span>
                  <span className="text-meta text-slate-600">{t("plan.onboarding.perDay", { minutes: perDayMinutes(h.minutes) })}</span>
                </button>
              );
            })}
          </div>
        </section>

        <section aria-labelledby="onb-diag" className={CARD}>
          <CardTitle id="onb-diag" icon={<ListChecks className="h-4 w-4" />}>{t("plan.onboarding.diagTitle")}</CardTitle>
          {blocks.length === 0 ? (
            <>
              <p className="mt-2 text-body text-slate-600">{t("plan.onboarding.noDiag")}</p>
              <Button className="mt-4 w-full sm:w-auto" loading={busy === "save"} onClick={() => void run("save")}>{t("plan.onboarding.save")}</Button>
            </>
          ) : (
            <>
              <p className="mt-2 text-body text-slate-600">{t("plan.onboarding.diagLine")}</p>
              <ol aria-label={t("plan.onboarding.blocksLabel")} className="mt-3 divide-y divide-slate-100">
                {blocks.map((b) => (
                  <li key={b.assessment_id} className="flex items-baseline justify-between gap-3 py-2">
                    <span className="min-w-0 break-words text-ui text-slate-900">
                      <span className="tabular-nums text-slate-500">{b.block_no}.</span> {partLabel(t, profile, b.part)}
                      {b.status === "done" && <span className="ml-2 text-meta text-brand-700">{t("plan.onboarding.blockDone")}</span>}
                    </span>
                    <span className="shrink-0 text-meta tabular-nums text-slate-600">
                      {t("plan.onboarding.blockRow", { items: b.items })} · {minutesLine(t, b.minutes, b.minutes_source)}
                    </span>
                  </li>
                ))}
              </ol>
              {total > 0 && <p className="mt-2 text-meta font-medium text-slate-700">{t("plan.onboarding.totalLine", { minutes: total })}</p>}
              <div className="mt-4 flex flex-col gap-1">
                {done ? (
                  <LinkButton href={`${base}/plan`} className="w-full">{t("plan.diag.seePlan")}</LinkButton>
                ) : (
                  <>
                    <Button className="w-full" loading={busy === "start"} onClick={() => void run("start")}>{startLabel}</Button>
                    {startSub && <p className="text-center text-meta text-slate-600">{startSub}</p>}
                  </>
                )}
                {!started && (
                  <div className="mt-2 text-center">
                    <Button variant="link" loading={busy === "skip"} onClick={() => void run("skip")}>{t("plan.onboarding.skip")}</Button>
                    <p className="text-meta text-slate-500">{t("plan.onboarding.skipCost")}</p>
                  </div>
                )}
              </div>
            </>
          )}
          {error ? <p role="alert" className="mt-3 text-meta text-danger-700">{errorText(error)}</p> : null}
        </section>
      </div>

      <p className="text-ui">
        <Link href={base} onClick={() => dismissOnboarding(course.id)}
          className={cn("inline-flex min-h-11 items-center rounded font-medium text-brand-700 hover:underline", focusRing)}>
          {t("plan.onboarding.later")}
        </Link>
      </p>
    </div>
  );
}
