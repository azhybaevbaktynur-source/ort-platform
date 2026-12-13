"use client";

// Diagnostic onboarding D5a (DIAGNOSTIC_ONBOARDING_DESIGN C.4 «Honesty», C.5, C.6; UX research
// docs/research/DIAGNOSTIC_UX_RESEARCH.md §4): «Мой план» at `/courses/{exam}/plan`.
// - Top: ONE sentence and ONE button (start here: «Начни с модуля «…»» → «Открыть урок N»; else the next block; else
//   «Открыть Уроки»).
// - По частям: «6 из 14» + the band word for a finished block, «не измерено» otherwise (the next block's row links to the
//   runner); the honesty line once; never a percent or a score.
// - Time: fits / needed / available, the assumption note when weekly hours are unset, the < 2 weeks message.
// - Lists (native <details>, a count in the summary): С чего начать (open; title, ≤ 3 weak-topic chips, first lesson),
//   Скорее знаешь (open; «Проверить: обзор» and «Я это знаю» = PUT override `known`), Уже знаешь (folded; «Вернуть в
//   план» = override `normal`). Разбор ответов: one link per finished block (its result page with the review).
// - «Pro открывает N модулей твоего плана» once, «Открыть Уроки». Module and lesson titles come from «Уроки»
//   (`GET /courses/{exam}/path`); without it the lists hide.
// Phones: one column; from 1024 px two columns.
import React, { useMemo, useState } from "react";
import Link from "next/link";
import { ArrowRight, ChevronDown, Lock } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { useExamPath, type PathCourseOut } from "@/lib/lms/examSpace";
import { ownerOf } from "@/lib/lms/inlineTypes";
import { pickLocalized } from "@/lib/lms/localized";
import { bandKey, planOff, putPlan, putPlanCache, usePlan, type PlanModuleOut, type PlanOut } from "@/lib/lms/plan";
import { partLabel, useProfile } from "@/lib/lms/profile";
import type { ItemStudentOut, ModuleStudentOut } from "@/lib/lms/modulesTypes";
import type { Lang } from "@/lib/lms/types";
import { useCourse } from "@/components/lms/CourseContext";
import { useErrorText } from "@/components/lms/home/useErrorText";
import { ToCourseTab } from "@/components/lms/course/ToCourseTab";
import { withReturn } from "@/components/lms/player/returnPath";
import { Button, ErrorState, GoldPill, LinkButton, LoadingState, cn, focusRing } from "@/components/ui";

type T = (key: string, params?: Record<string, string | number>) => string;

const CARD = "rounded-card border border-slate-200 bg-white p-card";
const WEAK_CHIPS = 3;

/** «6» or «6,5» (a partial answer counts half). */
export function countText(n: number, lang: string): string {
  return Number.isInteger(n) ? String(n) : n.toLocaleString(lang === "en" ? "en" : "ru", { maximumFractionDigits: 1 });
}

const hoursOf = (minutes: number | null | undefined) => Math.max(0, Math.round((minutes ?? 0) / 60));

interface ModuleRef { course: PathCourseOut; mod: ModuleStudentOut }

function useModuleIndex(examId: string) {
  const { data } = useExamPath(examId);
  return useMemo(() => {
    const map = new Map<string, ModuleRef>();
    for (const c of data?.courses ?? []) for (const m of c.modules) map.set(m.id, { course: c, mod: m });
    return data ? map : null;
  }, [data]);
}

/** The module's own lesson rows (no headers, no rows attached to a lesson). */
const lessonRows = (mod: ModuleStudentOut) => mod.items.filter((i) => i.kind !== "header" && !ownerOf(i));

/** The first lesson the plan names (`reason.first_item_id`), else the module's first lesson; with its number. */
function firstLesson(refd: ModuleRef, m: PlanModuleOut): { item: ItemStudentOut; n: number } | null {
  const rows = lessonRows(refd.mod);
  const at = rows.findIndex((i) => i.id === m.reason.first_item_id);
  const k = at >= 0 ? at : rows.findIndex((i) => i.kind === "page");
  return k >= 0 ? { item: rows[k], n: k + 1 } : null;
}

const itemHref = (lang: string, refd: ModuleRef, item: ItemStudentOut) =>
  `/${lang}/courses/${refd.course.id}/modules/${refd.mod.id}/items/${item.id}`;

const titleOf = (refd: ModuleRef, lang: string) => pickLocalized(refd.mod.title, lang as Lang, refd.course.default_language);

/** A list section on native <details> with the count in its summary (≥ 44 px row). */
function Fold({ title, count, open, children, className }: {
  title: string; count: number; open: boolean; children: React.ReactNode; className?: string;
}) {
  return (
    <details open={open} className={cn(CARD, "group", className)}>
      <summary className={cn("flex min-h-11 cursor-pointer list-none items-center justify-between gap-3 rounded text-heading font-semibold text-slate-900 [&::-webkit-details-marker]:hidden", focusRing)}>
        <span className="min-w-0 break-words">{title} <span className="ml-1 text-meta font-medium tabular-nums text-slate-500">{count}</span></span>
        <ChevronDown aria-hidden="true" className="h-5 w-5 shrink-0 text-slate-500 transition-transform group-open:rotate-180" />
      </summary>
      <div className="mt-3">{children}</div>
    </details>
  );
}

function PartsCard({ plan, t, lang, base, className }: { plan: PlanOut; t: T; lang: string; base: string; className?: string }) {
  const profile = useProfile();
  const blocks = new Map(plan.diagnostic.blocks.map((b) => [b.part, b]));
  return (
    <section aria-labelledby="plan-parts-h" className={cn(CARD, className)}>
      <h2 id="plan-parts-h" className="text-heading font-semibold text-slate-900">{t("plan.result.partsTitle")}</h2>
      <ul className="mt-3 divide-y divide-slate-100">
        {plan.parts.map((p) => {
          const b = blocks.get(p.key);
          const measured = !!b && b.status === "done" && !!p.diag;
          const next = plan.diagnostic.next_part === p.key && b ? b : null;
          return (
            <li key={p.key} data-part={p.key} className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 py-2.5">
              <span className="min-w-0 break-words text-ui font-medium text-slate-900">{partLabel(t, profile, p.key)}</span>
              {measured && p.diag ? (
                <span className="text-ui text-slate-800">
                  <span className="tabular-nums">{t("plan.result.ofCount", { n: countText(p.diag.correct, lang), total: p.diag.planned })}</span>
                  {/* D5b: always a band word next to the count (an unknown band with answers: «пока мало ответов») */}
                  <span className="text-slate-600"> · {t(bandKey(p.band, p.lean, p.diag.answered))}</span>
                </span>
              ) : (
                <span className="text-meta text-slate-500">
                  {t("plan.band.unknown")}
                  {next && (
                    <>
                      {" · "}
                      <Link href={`${base}/start/run`} className={cn("rounded font-medium text-brand-700 hover:underline", focusRing)}>
                        {t("plan.diag.takeBlock", { minutes: next.minutes ?? 0 })}
                      </Link>
                    </>
                  )}
                </span>
              )}
            </li>
          );
        })}
      </ul>
      <p className="mt-3 text-meta text-slate-600">{t("plan.result.honesty")}</p>
    </section>
  );
}

function TimeCard({ plan, t, base, className }: { plan: PlanOut; t: T; base: string; className?: string }) {
  return (
    <section aria-labelledby="plan-time-h" className={cn(CARD, className)}>
      <h2 id="plan-time-h" className="text-heading font-semibold text-slate-900">{t("plan.result.timeTitle")}</h2>
      {plan.exam_date === null ? (
        <p className="mt-2 text-body text-slate-600">
          {t("plan.result.noDate")}{" "}
          <Link href={`${base}/start`} className={cn("rounded font-medium text-brand-700 hover:underline", focusRing)}>{t("plan.result.setDate")}</Link>
        </p>
      ) : (
        <div className="mt-2 space-y-1.5 text-body text-slate-700">
          <p>{t("plan.result.weeksLeft", { count: plan.weeks_left ?? 0 })}</p>
          {plan.focus_mocks ? (
            <p className="font-medium text-slate-900">{t("plan.result.focusMocks")}</p>
          ) : plan.fits !== null && (
            <p className={cn("font-medium", plan.fits ? "text-brand-800" : "text-amber-800")}>
              {plan.fits
                ? t("plan.result.timeFits", { needed: hoursOf(plan.needed_minutes), available: hoursOf(plan.available_minutes) })
                : t("plan.result.timeNoFit", { short: Math.max(1, hoursOf((plan.needed_minutes ?? 0) - (plan.available_minutes ?? 0))) })}
            </p>
          )}
          {plan.weekly_minutes_assumed && <p className="text-meta text-slate-500">{t("plan.result.assumedHours", { h: 4 })}</p>}
          <p className="text-meta">
            <Link href={`${base}/start`} className={cn("inline-flex min-h-11 items-center rounded font-medium text-brand-700 hover:underline", focusRing)}>{t("plan.result.editTime")}</Link>
          </p>
        </div>
      )}
    </section>
  );
}

function StartHere({ mods, index, plan, t, lang }: { mods: PlanModuleOut[]; index: Map<string, ModuleRef>; plan: PlanOut; t: T; lang: string }) {
  const topics = new Map(plan.topics.map((x) => [x.topic_id, x.title]));
  return (
    <ol className="space-y-3">
      {mods.map((m) => {
        const refd = index.get(m.module_id);
        if (!refd) return null;
        const first = firstLesson(refd, m);
        const weak = (m.reason.weak ?? []).map((id) => topics.get(id)).filter((x): x is string => !!x);
        return (
          <li key={m.module_id} className="rounded-control bg-slate-50 p-3">
            <p className="break-words text-ui font-semibold text-slate-900">{titleOf(refd, lang)}</p>
            {weak.length > 0 && (
              <ul aria-label={t("plan.result.weakTopics")} className="mt-2 flex flex-wrap gap-1.5">
                {weak.slice(0, WEAK_CHIPS).map((w) => <li key={w} className="rounded-full bg-white px-2.5 py-0.5 text-meta text-amber-900 ring-1 ring-amber-200">{w}</li>)}
                {weak.length > WEAK_CHIPS && <li className="px-1 py-0.5 text-meta text-slate-500">+{weak.length - WEAK_CHIPS}</li>}
              </ul>
            )}
            {first && (
              <Link href={itemHref(lang, refd, first.item)}
                className={cn("mt-1 inline-flex min-h-11 items-center gap-1 rounded text-ui font-medium text-brand-700 hover:underline", focusRing)}>
                <span className="min-w-0 break-words">{t("plan.result.firstLesson", { n: first.n, title: pickLocalized(first.item.title, lang as Lang, refd.course.default_language) })}</span>
                <ArrowRight aria-hidden="true" className="h-4 w-4 shrink-0" />
              </Link>
            )}
          </li>
        );
      })}
    </ol>
  );
}

function LikelyKnown({ mods, index, t, lang, onMark, busy }: {
  mods: PlanModuleOut[]; index: Map<string, ModuleRef>; t: T; lang: string; onMark: (id: string) => void; busy: string | null;
}) {
  return (
    <ul className="divide-y divide-slate-100">
      {mods.map((m) => {
        const refd = index.get(m.module_id);
        if (!refd) return null;
        // the module review (`plans/review.py`): a quiz in `tests`, or (one course per exam) a lesson quiz on its own
        // row, not attached to a lesson page
        const review = refd.mod.items.find((i) => i.link?.assessment_id
          && (i.link.placement === "tests" || (i.link.placement === "lesson" && !i.lesson_item_id)));
        return (
          <li key={m.module_id} className="py-2.5 first:pt-0">
            <p className="break-words text-ui text-slate-900">{titleOf(refd, lang)}</p>
            <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1">
              {review?.link?.assessment_id && (
                <LinkButton href={`/${lang}/courses/${refd.course.id}/assessments/${review.link.assessment_id}`} variant="secondary" size="sm">
                  {t("plan.result.review15")}
                </LinkButton>
              )}
              <Button variant="link" size="sm" loading={busy === m.module_id} onClick={() => onMark(m.module_id)}>{t("plan.result.iKnow")}</Button>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

function Known({ mods, index, t, lang, onRestore, busy }: {
  mods: PlanModuleOut[]; index: Map<string, ModuleRef>; t: T; lang: string; onRestore: (id: string) => void; busy: string | null;
}) {
  return (
    <ul className="divide-y divide-slate-100">
      {mods.map((m) => {
        const refd = index.get(m.module_id);
        if (!refd) return null;
        return (
          <li key={m.module_id} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 py-2">
            <span className="min-w-0 break-words text-ui text-slate-700">
              {titleOf(refd, lang)}
              {m.overridden && <span className="ml-2 text-meta text-slate-500">{t("plan.result.markedByYou")}</span>}
            </span>
            <Button variant="link" size="sm" loading={busy === m.module_id} onClick={() => onRestore(m.module_id)}>{t("plan.result.restore")}</Button>
          </li>
        );
      })}
    </ul>
  );
}

export function PlanResult() {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const profile = useProfile();
  const errorText = useErrorText();
  const base = `/${lang}/courses/${course.id}`;
  const { data: plan, error, refresh } = usePlan(course.id, lang);
  const index = useModuleIndex(course.id);
  const [busy, setBusy] = useState<string | null>(null);
  const [writeError, setWriteError] = useState<unknown>(null);

  if (planOff(error)) return <ToCourseTab courseId={course.id} path="" />;
  if (error && !plan) return <ErrorState message={errorText(error)} onRetry={() => void refresh()} />;
  if (!plan) return <LoadingState rows={4} label={t("lms.common.loading")} />;

  const override = async (moduleId: string, mark: "normal" | "known") => {
    setBusy(moduleId);
    setWriteError(null);
    try {
      putPlanCache(course.id, lang, await putPlan(course.id, { overrides: [{ module_id: moduleId, mark }] }, lang));
    } catch (e) {
      setWriteError(e);
    } finally {
      setBusy(null);
    }
  };

  const by = (mark: string) => plan.modules.filter((m) => m.mark === mark && (!index || index.has(m.module_id)));
  const startHere = by("start_here");
  const likely = by("review_first");
  const known = by("known");
  const d = plan.diagnostic;
  const doneBlocks = d.blocks.filter((b) => b.status === "done" && b.attempt_id);
  const nextBlock = d.state !== "done" ? d.blocks.find((b) => b.part === d.next_part) ?? null : null;

  // the one sentence and the one button
  const lead = (() => {
    const m = startHere[0];
    const refd = m && index?.get(m.module_id);
    const first = refd ? firstLesson(refd, m) : null;
    if (refd && first) {
      return { text: t("plan.result.leadStart", { module: titleOf(refd, lang) }), href: itemHref(lang, refd, first.item), action: t("plan.result.openLesson", { n: first.n }) };
    }
    if (nextBlock) {
      return {
        text: t("plan.result.leadBlocks", { count: d.blocks.filter((b) => b.status !== "done").length, minutes: d.remaining_minutes }),
        href: `${base}/start/run`, action: t("plan.diag.continueNext", { part: partLabel(t, profile, nextBlock.part), minutes: nextBlock.minutes ?? 0 }),
      };
    }
    return { text: t("plan.result.leadPath"), href: `${base}/lessons`, action: t("plan.result.openPath") };
  })();

  return (
    <div className="flex w-full flex-col gap-section">
      <section aria-labelledby="plan-title" className="rounded-card bg-brand-50 p-card">
        <h1 id="plan-title" className="text-meta font-semibold uppercase tracking-wide text-brand-800">{t("plan.result.title")}</h1>
        <p className="mt-1 break-words text-heading font-semibold text-slate-900">{lead.text}</p>
        <LinkButton href={lead.href} className="mt-3 w-full sm:w-auto" rightIcon={<ArrowRight aria-hidden="true" className="h-4 w-4" />}>
          {lead.action}
        </LinkButton>
      </section>

      {/* phones: one column in the order of action (the column wrappers are `contents` below 1024 px) */}
      <div className="flex flex-col gap-section lg:grid lg:grid-cols-2 lg:items-start">
        <div className="contents lg:flex lg:flex-col lg:gap-section">
          <PartsCard plan={plan} t={t} lang={lang} base={base} className="max-lg:order-1" />
          <TimeCard plan={plan} t={t} base={base} className="max-lg:order-5" />
          {doneBlocks.length > 0 && (
            <Fold title={t("plan.result.reviewTitle")} count={doneBlocks.length} open={false} className="max-lg:order-6">
              <ul className="divide-y divide-slate-100">
                {doneBlocks.map((b) => (
                  <li key={b.assessment_id}>
                    <Link href={withReturn(`${base}/attempts/${b.attempt_id}/result`, `${base}/plan`)}
                      className={cn("flex min-h-11 items-center justify-between gap-3 rounded text-ui text-slate-900 hover:text-brand-700", focusRing)}>
                      <span className="min-w-0 break-words">{t("plan.result.reviewBlock", { part: partLabel(t, profile, b.part) })}</span>
                      <ArrowRight aria-hidden="true" className="h-4 w-4 shrink-0 text-slate-400" />
                    </Link>
                  </li>
                ))}
              </ul>
            </Fold>
          )}
        </div>
        <div className="contents lg:flex lg:flex-col lg:gap-section">
          {index && (
            <Fold title={t("plan.result.startHere")} count={startHere.length} open className="max-lg:order-2">
              {startHere.length > 0
                ? <StartHere mods={startHere} index={index} plan={plan} t={t} lang={lang} />
                : <p className="text-body text-slate-600">{t("plan.result.startHereEmpty")}</p>}
            </Fold>
          )}
          {index && likely.length > 0 && (
            <Fold title={t("plan.result.likelyKnown")} count={likely.length} open className="max-lg:order-3">
              <LikelyKnown mods={likely} index={index} t={t} lang={lang} onMark={(id) => void override(id, "known")} busy={busy} />
            </Fold>
          )}
          {index && known.length > 0 && (
            <Fold title={t("plan.result.known")} count={known.length} open={false} className="max-lg:order-4">
              <Known mods={known} index={index} t={t} lang={lang} onRestore={(id) => void override(id, "normal")} busy={busy} />
            </Fold>
          )}
          {writeError ? <p role="alert" className="text-meta text-danger-700 max-lg:order-4">{errorText(writeError)}</p> : null}
          {plan.pro_locked_in_plan > 0 && (
            <GoldPill href={`/${lang}/pro`} icon={<Lock />} className="self-start max-lg:order-7">{t("plan.result.proOpens", { count: plan.pro_locked_in_plan })}</GoldPill>
          )}
          {lead.href !== `${base}/lessons` && (
            <LinkButton href={`${base}/lessons`} variant="secondary" className="w-full max-lg:order-8 sm:w-auto sm:self-start">{t("plan.result.openPath")}</LinkButton>
          )}
        </div>
      </div>
    </div>
  );
}
