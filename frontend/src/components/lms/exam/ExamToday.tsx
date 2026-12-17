"use client";

// Exam space E2 (docs/designs/exam-space.md B.2; owner answers Q3, Q5; mock_exam_space_{1440,375}): «Сегодня»,
// the exam's first tab, from one read (`GET /courses/{exam}/space`).
//
// - «Далее»: one card with one primary button for `next` (resume an open attempt, the next lesson, the mock, or «Откройте
//   Уроки»); a Pro-locked lesson shows the Pro mark and «Открыть Pro», and `free_next` as a secondary action under it (Q3).
// - «Пробный тест»: the mock that applies (continue, start, retake with the last result); none published: «Пробные тесты
//   появятся здесь», no button.
// - Parts strip (Q5): one row per `parts[]` entry in the server's order, named by `partLabel`; the bar and the number
//   are accuracy only (bands < 60 / 60-84 / ≥ 85 plus the number); fewer than 10 graded answers: a grey dotted bar and
//   «Мало данных: N ответов из 10» (none: «Ещё нет ответов»); lessons are a separate plain line, hidden without lessons.
//   Above the rows the forecast (Q4 wording, `ForecastSummary`) or, without one, what the accuracy is (D5 polish).
// Phones: Далее, mock, parts in one column (B.2); from 1024 px Далее full width, then mock and parts side by side.
import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { ArrowRight, Clock3, FileText, ListChecks, Lock, PlayCircle, RotateCcw, X } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { formatDateIntl, parseApiDate } from "@/lib/format";
import { PART_RATED_MIN, examStepHref as stepHref, useExamSpace, type ExamSpaceOut, type MockCardOut, type SpacePartOut, type SpacePlanOut, type SpaceStepOut } from "@/lib/lms/examSpace";
import { pickLocalized } from "@/lib/lms/localized";
import { hideNudge, nudgeHidden, onboardingDismissed } from "@/lib/lms/plan"; // D5a, D5b
import { mockTitleKey, partLabel, subjectLabel, useProfile, type ExamProfileOut } from "@/lib/lms/profile";
import { templateUi } from "@/lib/lms/templates";
import type { Lang } from "@/lib/lms/types";
import { useCourse } from "@/components/lms/CourseContext";
import { fmtDuration } from "@/components/lms/home/format";
import { useErrorText } from "@/components/lms/home/useErrorText";
import { LeaveCourseLink } from "@/components/lms/home/LeaveCourseLink";
import { PartBadge, SubjectBadge } from "@/components/lms/modules/plan/SubjectChips";
import { ForecastSummary } from "./ExamForecast";
import { useExamSpaceContext } from "./ExamSpaceContext";
import { ProChip } from "@/components/lms/modules/ProLockCard";
import { ErrorState, GoldPill, IconButton, LinkButton, LoadingState, accuracyBand, cn, focusRing } from "@/components/ui";

type T = (key: string, params?: Record<string, string | number>) => string;

const CARD = "rounded-card border border-slate-200 bg-white p-card";

function dayMonth(value: string | null | undefined, lang: string): string {
  const d = parseApiDate(value);
  return d ? formatDateIntl(d, lang, { day: "numeric", month: "short" }) : "";
}


/** «Аналогии · Урок · 10 мин», with the subject's mark (lessons) or the part's name (practice). */
function StepMeta({ step, t, profile }: { step: SpaceStepOut; t: T; profile: ExamProfileOut | null }) {
  const parts: string[] = [];
  let icon: React.ReactNode = null;
  if ((step.kind === "lesson" || step.kind === "pro") && step.subject) {
    // the neutral subject (ORT «Общее») is not named, only marked
    const name = step.subject !== profile?.neutral_subject ? subjectLabel(t, profile, step.subject) : "";
    if (name && name !== step.subject) parts.push(name);
    icon = <SubjectBadge subject={step.subject} size="sm" />;
  }
  if (step.kind === "practice" && step.subject) parts.push(partLabel(t, profile, step.subject));
  // ORT subject tests §3.6: a subject course names its mock by the profile («Предметный тест»)
  parts.push(step.kind === "mock" && profile?.mock_label_key ? t(profile.mock_label_key) : t(`exam.next.kindLabel.${step.kind}`));
  if (step.minutes) parts.push(fmtDuration(step.minutes * 60, t));
  return (
    <p className="mt-1.5 flex min-w-0 items-center gap-2 text-meta text-slate-600">
      {icon}<span className="min-w-0 break-words">{parts.filter(Boolean).join(" · ")}</span>
    </p>
  );
}

function stepTitle(step: SpaceStepOut, lang: Lang, fallbackLang: Lang, t: T): string {
  const own = step.title ? pickLocalized(step.title, lang, fallbackLang) : "";
  if (own) return own;
  return t(`exam.next.title.${step.kind}`);
}

/** D5 polish: why «Далее» names a step of the study plan, one plain line under its title: the weak topics behind the
 * module's mark, else the mark with the module («Начните здесь: модуль «…»»); nothing without `step.plan`. */
function planReason(step: SpaceStepOut, lang: Lang, fallbackLang: Lang, t: T): string | null {
  const p = step.plan;
  if (!p) return null;
  const topics = p.weak_topics.map((x) => pickLocalized(x, lang, fallbackLang)).filter(Boolean);
  if (topics.length === 1) return t("exam.next.reason.weakOne", { topic: topics[0] });
  if (topics.length > 1) return t("exam.next.reason.weakMany", { topics: topics.join(", ") });
  const name = p.module_title ? pickLocalized(p.module_title, lang, fallbackLang) : "";
  if (!name) return null;
  if (p.mark === "start_here") return t("exam.next.reason.startHere", { module: name });
  if (p.mark === "review_first") return t("exam.next.reason.reviewFirst", { module: name });
  return t("exam.next.reason.plan", { module: name });
}

/** «Далее»: one card, one primary button; a Pro lesson adds the free step as a secondary action (Q3). */
function NextCard({ data, examId }: { data: ExamSpaceOut; examId: string }) {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const profile = useProfile();
  const step = data.next;
  const href = stepHref(step, lang, examId);
  const title = stepTitle(step, lang, course.default_language, t);
  const locked = step.kind === "pro" || step.locked;
  const free = locked || step.kind === "open_path" ? data.free_next : null;
  const freeHref = free ? stepHref(free, lang, examId) : null;
  // ORT subject tests §3.6: a subject test course's mock is «Начать предметный тест»
  const actionKey = (kind: string) => (kind === "mock" && templateUi(course).subjectKey !== null ? "exam.mock.subjectStart" : `exam.next.action.${kind}`);
  const primaryLabel = t(actionKey(step.kind));
  const reason = planReason(step, lang, course.default_language, t);
  let action: React.ReactNode = null;
  if (locked) {
    action = <GoldPill href={`/${lang}/pro`} icon={<Lock />} className="w-full justify-center sm:w-auto sm:shrink-0">{t("access.unlockPro")}</GoldPill>;
  } else if (href) {
    action = (
      <LinkButton href={href} rightIcon={<ArrowRight aria-hidden="true" className="h-4 w-4" />} className="w-full shrink-0 sm:w-auto">
        {primaryLabel}
      </LinkButton>
    );
  }
  return (
    <section aria-labelledby="exam-next-title" className={cn(CARD, "bg-gradient-to-br from-white to-brand-50/60")}>
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{t("exam.next.eyebrow")}</p>
          <h2 id="exam-next-title" className="mt-1 break-words text-heading font-semibold text-slate-900">
            {title}
            {locked && <span className="ml-2 inline-flex align-middle"><ProChip /></span>}
          </h2>
          {reason && <p data-testid="next-reason" className="mt-1 break-words text-sm leading-5 text-slate-700">{reason}</p>}
          {step.kind === "open_path" ? <p className="mt-1 text-sm leading-5 text-slate-600">{t("exam.next.openPathLine")}</p> : <StepMeta step={step} t={t} profile={profile} />}
        </div>
        {action}
      </div>
      {free && freeHref && (
        <div className="mt-4 flex flex-col gap-2 border-t border-slate-100 pt-3 sm:flex-row sm:items-center sm:justify-between">
          <p className="min-w-0 text-sm leading-5 text-slate-700">
            <span className="font-medium text-slate-900">{t("exam.next.freeLabel")}</span>{" "}
            <span className="break-words">{stepTitle(free, lang, course.default_language, t)}</span>
          </p>
          <LinkButton href={freeHref} variant="secondary" className="w-full shrink-0 sm:w-auto">{t(actionKey(free.kind))}</LinkButton>
        </div>
      )}
    </section>
  );
}

/** «Пробный тест»: the mock that applies, or the empty state. */
function MockCard({ mock, examId, className }: { mock: MockCardOut; examId: string; className?: string }) {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const profile = useProfile();
  // ORT subject tests §3.6: a subject course's mock is one subject test (its own name, body, empty and start lines)
  const subject = templateUi(course).subjectKey !== null;
  const lobby = mock.assessment_id ? `/${lang}/courses/${examId}/assessments/${mock.assessment_id}` : null;
  const name = mock.title ? pickLocalized(mock.title, lang, course.default_language) : "";
  let action: React.ReactNode = null;
  let note: string | null = null;
  if (mock.status === "none") {
    note = t(subject ? "exam.mock.subjectEmpty" : "exam.mock.empty");
  } else if (mock.status === "in_progress" && mock.attempt_id) {
    // D5b review (research §9): «Далее» already resumes this attempt with the one filled button; here a secondary one
    action = <LinkButton href={`/${lang}/courses/${examId}/attempts/${mock.attempt_id}`} variant="secondary" leftIcon={<PlayCircle aria-hidden="true" className="h-4 w-4" />} className="w-full sm:w-auto">{t("exam.mock.continue")}</LinkButton>;
  } else if (mock.locked) {
    action = <GoldPill href={`/${lang}/pro`} icon={<Lock />} className="w-full justify-center sm:w-auto">{t("access.unlockPro")}</GoldPill>;
  } else if (lobby && mock.available) {
    action = mock.status === "done"
      ? <LinkButton href={lobby} variant="secondary" leftIcon={<RotateCcw aria-hidden="true" className="h-4 w-4" />} className="w-full sm:w-auto">{t("exam.mock.retake")}</LinkButton>
      : <LinkButton href={lobby} variant="secondary" className="w-full sm:w-auto">{t(subject ? "exam.mock.subjectStart" : "exam.mock.start")}</LinkButton>;
  } else if (lobby) {
    note = t("exam.mock.unavailable");
  }
  const last = mock.status === "done" && mock.last && mock.last.value !== null
    ? t("exam.mock.last", { value: Math.round(Number(mock.last.value)), date: dayMonth(mock.last.at, lang) })
    : null;
  return (
    <section aria-labelledby="exam-mock-title" className={cn(CARD, "flex flex-col", className)}>
      <h2 id="exam-mock-title" className="break-words text-heading font-semibold text-slate-900">{t(mockTitleKey(profile))}</h2>
      {name && <p className="mt-1 break-words text-sm font-medium leading-5 text-slate-800">{name}</p>}
      {mock.status !== "none" && <p className="mt-1 text-sm leading-6 text-slate-600">{t(subject ? "exam.mock.subjectBody" : "exam.mock.body")}</p>}
      {(mock.minutes || mock.items) && (
        <p className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm leading-5 text-slate-700">
          {mock.minutes ? <span className="inline-flex items-center gap-1.5"><Clock3 aria-hidden="true" className="h-4 w-4 text-brand-600" />{fmtDuration(mock.minutes * 60, t)}</span> : null}
          {mock.items ? <span className="inline-flex items-center gap-1.5"><FileText aria-hidden="true" className="h-4 w-4 text-brand-600" />{t("exam.mock.items", { count: mock.items })}</span> : null}
        </p>
      )}
      {last && <p className="mt-2 text-sm leading-5 text-slate-700">{last}</p>}
      {note && <p className="mt-2 text-sm leading-6 text-slate-600">{note}</p>}
      {action && <div className="mt-auto pt-4">{action}</div>}
    </section>
  );
}

const FILL = { low: "bg-acc-low", mid: "bg-acc-mid", high: "bg-acc-high" } as const;
const TEXT = { low: "text-acc-low-text", mid: "text-acc-mid-text", high: "text-acc-high-text" } as const;

/** One part (Q5): label and number (or «Ещё нет ответов»), the bar, then the answers line and the lessons line.
 * E3: «Прогресс» draws the same lines (`PartAccuracy`) with the part's details beside them. */
function PartRow({ part, t, profile }: { part: SpacePartOut; t: T; profile: ExamProfileOut | null }) {
  return <li className="py-2.5 first:pt-0 last:pb-0"><PartAccuracy part={part} t={t} profile={profile} /></li>;
}

export function PartAccuracy({ part, t, profile, as: Label = "span" }: {
  part: SpacePartOut; t: T; profile: ExamProfileOut | null; as?: "span" | "h3";
}) {
  const label = partLabel(t, profile, part.key);
  const a = part.accuracy;
  const rated = a.rated && a.value !== null;
  const pct = rated ? Math.max(0, Math.min(100, Math.round((a.value ?? 0) * 100))) : null;
  const band = pct !== null ? accuracyBand(pct) : null;
  const answers = a.graded;
  const meta = rated
    ? t("exam.strip.accuracyLine", { count: answers })
    : answers > 0 ? t("exam.strip.fewData", { n: answers, min: PART_RATED_MIN }) : null;
  return (
    <>
      <div className="flex items-baseline justify-between gap-3">
        {/* slice 2: the part's circle before its name (М1 Сравнение, М2 Задачи, …) */}
        <span className="flex min-w-0 items-center gap-2">
          <PartBadge part={part.key} size="xs" />
          <Label className="min-w-0 break-words text-ui font-medium text-slate-900">{label}</Label>
        </span>
        {pct !== null && band
          ? <span className={cn("shrink-0 text-ui font-semibold tabular-nums", TEXT[band])}>{pct} %</span>
          : answers === 0 ? <span className="shrink-0 text-meta text-slate-500">{t("exam.strip.noAnswers")}</span> : null}
      </div>
      {pct !== null && band ? (
        <div role="meter" aria-label={t("exam.strip.meterLabel", { part: label })} aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct}
          aria-valuetext={`${pct} %`} className="mt-1.5 h-2 overflow-hidden rounded-full bg-slate-100">
          <div className={cn("h-full rounded-full", FILL[band])} style={{ width: `${pct}%` }} />
        </div>
      ) : (
        <div aria-hidden="true" className="mt-1.5 h-2 rounded-full border border-dashed border-slate-300 bg-slate-50" />
      )}
      {meta && <p className="mt-1 text-meta text-slate-600">{meta}</p>}
      {part.lessons.total > 0 && (
        <p className={cn("text-meta text-slate-600", !meta && "mt-1")}>{t("exam.strip.lessonsLine", { done: part.lessons.done, total: part.lessons.total })}</p>
      )}
    </>
  );
}

function PartsCard({ data, examId, className }: { data: ExamSpaceOut; examId: string; className?: string }) {
  const { lang, t } = useTranslation();
  const profile = useProfile();
  return (
    <section aria-labelledby="exam-parts-title" className={cn(CARD, className)}>
      <h2 id="exam-parts-title" className="break-words text-heading font-semibold text-slate-900">{t("exam.strip.title")}</h2>
      {/* D5 polish: the forecast's own hint («Пройдите пробный тест…») is not a subtitle of accuracy */}
      {data.forecast
        ? <ForecastSummary forecast={data.forecast} stale={data.forecast_stale} className="mt-3" />
        : <p className="mt-1 text-sm leading-5 text-slate-600">{t("exam.strip.subtitle")}</p>}
      {data.parts.length > 0 && <ul className="mt-4 divide-y divide-slate-100">{data.parts.map((p) => <PartRow key={p.key} part={p} t={t} profile={profile} />)}</ul>}
      <p className="mt-4 text-sm leading-5 text-slate-600">
        {t("exam.strip.moreIn")}{" "}
        <Link href={`/${lang}/courses/${examId}/progress`} className={cn("rounded font-medium text-brand-700 hover:underline", focusRing)}>{t("exam.tabs.progress")}</Link>
      </p>
    </section>
  );
}

/**
 * D5a/D5b (DIAGNOSTIC_ONBOARDING_DESIGN C.6): a student whose plan says «nothing done or skipped yet» (`space.plan.state
 * = none` with blocks to take; the server sends it also before any plan is built) goes to the onboarding once per tab
 * («Позже» there comes back here). `plan` is absent while the flag is off: nothing happens. No plan read here.
 */
function useOnboardingRedirect(examId: string, data: ExamSpaceOut | null): boolean {
  const { lang } = useTranslation();
  const router = useRouter();
  const sp = data?.plan;
  const go = !!sp && sp.state === "none" && sp.remaining_blocks > 0 && !onboardingDismissed(examId);
  useEffect(() => {
    if (go) router.replace(`/${lang}/courses/${examId}/start`);
  }, [go, router, lang, examId]);
  return go;
}

/** D5b (UX research §5): the diagnostic nudge under «Далее» while blocks remain: one tinted line + one link; «×» hides
 * it for 7 days (this browser). Never a primary button, never a countdown. */
function DiagnosticNudge({ plan, examId }: { plan: SpacePlanOut; examId: string }) {
  const { lang, t } = useTranslation();
  const [hidden, setHidden] = useState(true);
  useEffect(() => { setHidden(nudgeHidden(examId)); }, [examId]);
  if (!plan.nudge || plan.remaining_blocks <= 0 || hidden) return null;
  const line = plan.remaining_minutes
    ? t("plan.today.nudge", { count: plan.remaining_blocks, minutes: plan.remaining_minutes })
    : t("plan.today.nudgeBlocks", { count: plan.remaining_blocks });
  const action = plan.state === "partial" ? t("plan.today.continue") : t("plan.today.start");
  return (
    <section aria-label={t("plan.diag.kicker")} data-testid="diag-nudge"
      className="flex items-start gap-2 rounded-card border border-brand-100 bg-brand-50/70 py-2 pl-card pr-2">
      <ListChecks aria-hidden="true" className="mt-2.5 h-5 w-5 shrink-0 text-brand-700" />
      <div className="flex min-w-0 flex-1 flex-col gap-x-4 sm:flex-row sm:items-center sm:justify-between">
        <p className="min-w-0 break-words pt-2 text-ui text-slate-800 sm:pt-0">{line}</p>
        <Link href={`/${lang}/courses/${examId}/start/run`}
          className={cn("inline-flex min-h-11 shrink-0 items-center gap-1 self-start rounded text-ui font-semibold text-brand-700 hover:underline sm:self-auto", focusRing)}>
          {action}<ArrowRight aria-hidden="true" className="h-4 w-4" />
        </Link>
      </div>
      <IconButton aria-label={t("plan.today.hide")} title={t("plan.today.hide")} icon={<X aria-hidden="true" className="h-4 w-4" />}
        className="shrink-0 text-slate-500" onClick={() => { hideNudge(examId); setHidden(true); }} />
    </section>
  );
}

export function ExamToday() {
  const { t } = useTranslation();
  const { course } = useCourse();
  const errorText = useErrorText();
  const { data, error, refresh } = useExamSpace(course.id);
  const onboarding = useOnboardingRedirect(course.id, data);
  // ORT subject tests Owner Q4: with Уроки hidden (a subject test course without lessons), «Откройте Уроки» would point
  // at a tab that is not there: «Далее» is left out then (UI_CONTRACT §5.2), the mock card says what comes next
  const lessonsHidden = !!useExamSpaceContext()?.hiddenTabs?.includes("lessons");
  if (onboarding) return <LoadingState rows={4} />;
  return (
    <div className="flex w-full flex-col gap-section">
      <h1 className="sr-only">{t("exam.tabs.today")}</h1>
      {error && !data ? (
        <ErrorState message={errorText(error)} onRetry={() => void refresh()} />
      ) : !data ? (
        <LoadingState rows={4} />
      ) : (
        <>
          {!(lessonsHidden && data.next.kind === "open_path") && <NextCard data={data} examId={course.id} />}
          {data.plan && <DiagnosticNudge plan={data.plan} examId={course.id} />}
          <div className="grid gap-section lg:grid-cols-2 lg:items-start">
            <MockCard mock={data.mock} examId={course.id} />
            <PartsCard data={data} examId={course.id} />
          </div>
        </>
      )}
      <LeaveCourseLink />
    </div>
  );
}
