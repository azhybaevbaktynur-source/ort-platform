"use client";

// Exam space E3 (docs/phases/EXAM_SPACE_DESIGN.md B.4, B.5; owner answers Q4, Q5, Q9; MOBILE_REVIEW_2026-12 §3):
// «Прогресс», the exam's fourth tab, from one read (`GET /courses/{exam}/progress`) plus the Повторение lists.
//
// - Оценка: the forecast (Q4 label, its basis, «Как считается оценка» with the server's parameters) and the goal editor;
//   the score history chart with the target line (after the parts on phones, B.5 order).
// - По частям: one row per `parts[]` entry in the server's order, named by `partLabel` (no part list here). The left
//   half is «Сегодня»'s row (accuracy only, «Мало данных» under the server's threshold, lessons as a plain line); the
//   right half the part's values in the last usable mocks, its topics (rated first, weakest first; hidden while the
//   plan's «Темы» card is drawn, D5 polish) and two actions:
//   «Повторить ошибки» (the Повторение block below, mistakes of that section; only when the part has open ones) and
//   «Тренировать» (the section's practice set, only when one exists).
// - Повторение (`#review`): Отмеченные · Ошибки over all the exam's courses (`ReviewTabs` with the exam scope).
// Phones: one column, one surface level (rows divided, no card inside a card); from 1024 px the two halves of a row
// and the forecast and chart sit side by side.
import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Dumbbell, RotateCcw, Target } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { wholeNumber, type ExamGoalOut } from "@/lib/lms/examPrep";
import { useExamProgress, type ExamProgressOut, type PartTopicOut, type ProgressPartOut } from "@/lib/lms/examSpace";
import { partLabel, useProfile, type ExamProfileOut } from "@/lib/lms/profile";
import { useCourse } from "@/components/lms/CourseContext";
import { useErrorText } from "@/components/lms/home/useErrorText";
import { GoalEditor } from "@/components/lms/examPrep/GoalStrip";
import { ScoreHistory } from "@/components/lms/examPrep/ScoreHistory";
import { ReviewTabs } from "@/components/lms/progress/SavedPage";
import { Button, ErrorState, LinkButton, LoadingState, accuracyBand, cn } from "@/components/ui";
import { ForecastHelp, ForecastSummary } from "./ExamForecast";
import { PartAccuracy } from "./ExamToday";
import { PlanTopicsSection } from "@/components/lms/plan/PlanTopics"; // D5a
import { usePlan } from "@/lib/lms/plan";

type T = (key: string, params?: Record<string, string | number>) => string;

const CARD = "rounded-card border border-slate-200 bg-white p-card";
const TEXT = { low: "text-acc-low-text", mid: "text-acc-mid-text", high: "text-acc-high-text" } as const;
const TOPICS_SHOWN = 5;

function Goal({ examId, goal, onChange }: { examId: string; goal: ExamGoalOut; onChange: (g: ExamGoalOut) => void }) {
  const { t } = useTranslation();
  const [editing, setEditing] = useState(false);
  if (editing) {
    return (
      <GoalEditor courseId={examId} goal={goal} className="mt-3 rounded-none border-0 p-0 shadow-none"
        onDone={(g) => { onChange(g); setEditing(false); }} onCancel={() => setEditing(false)} />
    );
  }
  return (
    <div className="mt-3 flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
      <p className="flex items-center gap-2 text-sm leading-5 text-slate-700">
        <Target aria-hidden="true" className="h-4 w-4 shrink-0 text-gold-600" />
        {goal.target_score !== null
          ? <span><span className="font-medium text-slate-900">{t("examPrep.goal.targetLabel")}:</span> <span className="tabular-nums">{goal.target_score}</span></span>
          : <span>{t("examPrep.goal.noTarget")}</span>}
      </p>
      <Button variant="link" size="sm" className="px-0" onClick={() => setEditing(true)}>
        {goal.target_score !== null ? t("examPrep.goal.edit") : t("examPrep.goal.setTarget")}
      </Button>
    </div>
  );
}

/** Phones (B.5 order): Оценка, По частям, the chart; from 1024 px Оценка and the chart side by side above the parts.
 * D5b: with the plan's «Темы» it goes above «Мои баллы»: phones Оценка, По частям, Темы, the chart; from 1024 px Оценка
 * and the chart in the left column, Темы in the right one, the parts below. */
function Overview({ data, examId, onGoal, topics }: {
  data: ExamProgressOut; examId: string; onGoal: (g: ExamGoalOut) => void; topics: React.ReactNode;
}) {
  const { t } = useTranslation();
  const estimate = (
    <section aria-labelledby="exam-estimate-title" className={cn(CARD, "order-1")}>
      <h2 id="exam-estimate-title" className="break-words text-heading font-semibold text-slate-900">{t("exam.forecast.title")}</h2>
      <ForecastSummary forecast={data.forecast} stale={data.forecast_stale} detail className="mt-3" />
      <ForecastHelp rules={data.forecast_rules} className="mt-2" />
      <Goal examId={examId} goal={data.goal} onChange={onGoal} />
    </section>
  );
  if (topics) {
    // phones: the left column is `contents`, so its two cards take their own order in the one column
    return (
      <div className="grid gap-section lg:grid-cols-2 lg:items-start">
        <div className="contents lg:col-start-1 lg:row-start-1 lg:flex lg:min-w-0 lg:flex-col lg:gap-section">
          {estimate}
          <ScoreHistory data={{ history: data.history, goal: data.goal }} className="order-4 rounded-card p-card shadow-none"
            headingClassName="text-heading" />
        </div>
        <div className="order-3 min-w-0 lg:col-start-2 lg:row-start-1">{topics}</div>
        <PartsSection data={data} examId={examId} planTopics className="order-2 lg:col-span-2 lg:row-start-2" />
      </div>
    );
  }
  return (
    <div className="grid gap-section lg:grid-cols-2 lg:items-start">
      {estimate}
      <PartsSection data={data} examId={examId} className="order-2 lg:order-3 lg:col-span-2" />
      <ScoreHistory data={{ history: data.history, goal: data.goal }} className="order-3 rounded-card p-card shadow-none lg:order-2"
        headingClassName="text-heading" />
    </div>
  );
}

function TopicRow({ topic, t }: { topic: PartTopicOut; t: T }) {
  const pct = topic.rated && topic.accuracy !== null ? Math.round(topic.accuracy * 100) : null;
  return (
    <li className="flex items-baseline justify-between gap-3 py-1.5 text-sm leading-5">
      <span className="min-w-0 break-words text-slate-800">{topic.topic}</span>
      {pct !== null
        ? <span className={cn("shrink-0 font-semibold tabular-nums", TEXT[accuracyBand(pct)])}>{pct} %</span>
        : <span className="shrink-0 text-meta text-slate-500">{t("exam.progress.topicFew", { n: topic.graded })}</span>}
    </li>
  );
}

function PartRow({ part, examId, t, profile, lang, showTopics }: {
  part: ProgressPartOut; examId: string; t: T; profile: ExamProfileOut | null; lang: string; showTopics: boolean;
}) {
  const openMistakes = part.open_mistakes > 0;
  const label = partLabel(t, profile, part.key);
  const mocks = part.mocks.map((m) => wholeNumber(m.value)).filter((v): v is number => v !== null);
  const base = `/${lang}/courses/${examId}`;
  const mistakesHref = `${base}/progress?tab=mistakes&section=${encodeURIComponent(part.key)}#review`;
  const topics = showTopics ? part.topics : [];
  const details = mocks.length > 0 || topics.length > 0 || openMistakes || !!part.practice_assessment_id;
  const [allTopics, setAllTopics] = useState(false);
  return (
    <li className="py-4 first:pt-0 last:pb-0 lg:grid lg:grid-cols-2 lg:gap-8">
      <div className="min-w-0">
        <PartAccuracy part={part} t={t} profile={profile} as="h3" />
      </div>
      {details && <div className="mt-3 min-w-0 space-y-3 lg:mt-0">
        {mocks.length > 0 && (
          <p className="text-sm leading-5 text-slate-700">
            <span className="text-slate-600">{t("exam.progress.mocksLabel")}</span>{" "}
            <span className="font-medium tabular-nums text-slate-900">{mocks.join(" → ")}</span>
          </p>
        )}
        {topics.length > 0 && (
          <div>
            <p className="text-meta font-semibold uppercase tracking-wide text-slate-500">{t("exam.progress.topicsTitle")}</p>
            <ul aria-label={t("exam.progress.topicsOf", { part: label })} className="mt-1 divide-y divide-slate-100">
              {(allTopics ? topics : topics.slice(0, TOPICS_SHOWN)).map((tp) => <TopicRow key={tp.topic_id ?? `text:${tp.topic}`} topic={tp} t={t} />)}
            </ul>
            {/* D5b review (research §9): a list over 5 rows shows 5 and its count */}
            {topics.length > TOPICS_SHOWN && (
              <Button variant="link" size="sm" aria-expanded={allTopics} onClick={() => setAllTopics((v) => !v)}>
                {allTopics ? t("plan.path.hide") : t("plan.topics.showAll", { count: topics.length })}
              </Button>
            )}
          </div>
        )}
        {(openMistakes || part.practice_assessment_id) && (
          <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
            {openMistakes && (
              <LinkButton href={mistakesHref} variant="secondary" size="sm" scroll={false}
                leftIcon={<RotateCcw aria-hidden="true" className="h-4 w-4" />} className="w-full sm:w-auto">
                {t("exam.progress.repeatMistakes")}<span className="sr-only">: {label}</span>
              </LinkButton>
            )}
            {part.practice_assessment_id && (
              <LinkButton href={`${base}/assessments/${part.practice_assessment_id}`} variant="secondary" size="sm"
                leftIcon={<Dumbbell aria-hidden="true" className="h-4 w-4" />} className="w-full sm:w-auto">
                {t("exam.progress.train")}<span className="sr-only">: {label}</span>
              </LinkButton>
            )}
          </div>
        )}
      </div>}
    </li>
  );
}

/** D5 polish: `planTopics` (the plan's «Темы» card is drawn) hides each part's own topic list, whose accuracy
 * wording would contradict the plan's bands for the same topic; the part's actions stay. */
function PartsSection({ data, examId, className, planTopics = false }: {
  data: ExamProgressOut; examId: string; className?: string; planTopics?: boolean;
}) {
  const { lang, t } = useTranslation();
  const profile = useProfile();
  if (data.parts.length === 0) return null;
  return (
    <section aria-labelledby="exam-parts-progress" className={cn(CARD, className)}>
      <h2 id="exam-parts-progress" className="break-words text-heading font-semibold text-slate-900">{t("exam.progress.partsTitle")}</h2>
      <p className="mt-1 text-sm leading-5 text-slate-600">{t("exam.progress.partsHint")}</p>
      <ul className="mt-4 divide-y divide-slate-100">
        {data.parts.map((p) => (
          <PartRow key={p.key} part={p} examId={examId} t={t} profile={profile} lang={lang} showTopics={!planTopics} />
        ))}
      </ul>
    </section>
  );
}

/** Повторение (`#review`): the exam's flagged questions and mistakes; scrolled to when the URL asks for it. */
function ReviewSection({ examId }: { examId: string }) {
  const { t } = useTranslation();
  const params = useSearchParams();
  const ref = useRef<HTMLElement>(null);
  const section = params.get("section");
  useEffect(() => {
    if (typeof window === "undefined" || (window.location.hash !== "#review" && !params.get("tab"))) return;
    const id = window.setTimeout(() => ref.current?.scrollIntoView({ block: "start" }), 50);
    return () => window.clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [section]);
  return (
    <section ref={ref} id="review" aria-labelledby="exam-review-title" className="scroll-mt-24">
      <ReviewTabs courseId={examId} exam
        header={<h2 id="exam-review-title" className="break-words text-heading font-semibold text-slate-900">{t("student.saved.title")}</h2>} />
    </section>
  );
}

export function ExamProgress() {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const errorText = useErrorText();
  const { data, error, refresh } = useExamProgress(course.id, lang);
  const { data: plan } = usePlan(course.id, lang); // D5a «Темы» (404 while the flag is off: nothing drawn)
  const [goal, setGoal] = useState<ExamGoalOut | null>(null);
  const shown = data && goal ? { ...data, goal } : data;
  return (
    <div className="flex w-full flex-col gap-section">
      <h1 className="sr-only">{t("exam.tabs.progress")}</h1>
      {error && !data ? (
        <ErrorState message={errorText(error)} onRetry={() => void refresh()} />
      ) : !shown ? (
        <LoadingState rows={4} />
      ) : (
        <>
          <Overview data={shown} examId={course.id} onGoal={setGoal}
            topics={plan && plan.topics.length > 0 ? <PlanTopicsSection examId={course.id} plan={plan} /> : null} />
        </>
      )}
      <ReviewSection examId={course.id} />
    </div>
  );
}
