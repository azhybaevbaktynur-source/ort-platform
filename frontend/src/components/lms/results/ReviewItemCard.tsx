"use client";

import React from "react";
import { Check, Circle, Clock, Minus, X } from "lucide-react";
import { Badge, cn, type BadgeTone } from "@/components/ui";
import { useTranslation } from "@/lib/i18n/context";
import { MathRenderer } from "@/components/math/MathRenderer";
import { PassageView } from "@/components/lms/question/PassageView";
import { QuestionView } from "@/components/lms/question/QuestionView";
import type { Correctness, ReviewItemOut, StudentQuestion } from "@/lib/lms/attemptTypes";
import { fmtPoints } from "@/components/lms/assessments/format";
import type { PassageDisplay } from "@/lib/lms/blocks";

// Design-system Badge with an icon, so colour is never the only signal (S7b, cross-cutting).
const TONE: Record<Correctness, BadgeTone> = {
  correct: "success",
  incorrect: "danger",
  partial: "warning",
  unanswered: "neutral",
  pending: "info",
};
const ICON: Record<Correctness, React.ReactNode> = {
  correct: <Check aria-hidden="true" />,
  incorrect: <X aria-hidden="true" />,
  partial: <Circle aria-hidden="true" />,
  unanswered: <Minus aria-hidden="true" />,
  pending: <Clock aria-hidden="true" />,
};

export function CorrectnessBadge({ value }: { value: Correctness | null }) {
  const { t } = useTranslation();
  if (!value) return null;
  return <Badge tone={TONE[value]} icon={ICON[value]}>{t(`results.correctness.${value}`)}</Badge>;
}

/** Read-only question with the student's answer (and the key when present). */
export function ReviewItemCard({
  item,
  number,
  maxPoints,
  children,
  viewer = "student",
  passageDisplay,
  anchorId,
}: {
  /** SF-1 / problem 3: the result page's anchor (`item-{position}`), the target of `#item-n` links. */
  anchorId?: string;
  item: ReviewItemOut;
  number: number;
  maxPoints?: number | string | null;
  children?: React.ReactNode;
  /** Phase 6b S5c (UX T12, T22): "staff" labels the answer "Student's answer". Both viewers use the body font (S7b, P7). */
  viewer?: "student" | "staff";
  /** Phase 8b S3 (PHASE_8B_DESIGN 8.2): renderer from the review payload (`passage_display`); absent = course template. */
  passageDisplay?: PassageDisplay | null;
}) {
  const { t } = useTranslation();
  const answerLabel = viewer === "staff" ? t("teaching.studentAnswer") : t("results.yourAnswer");
  const q: StudentQuestion = item.question;
  const key = item.key ?? null;
  const passage = item.passage ?? q.passage ?? null;
  const max = maxPoints ?? q.points ?? null;

  return (
    <article id={anchorId} className={cn("space-y-4 rounded-2xl border border-slate-200 bg-white p-5", anchorId && "scroll-mt-20")} aria-label={t("results.questionN", { n: number })}>
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
        <h3 className="rounded-lg bg-brand-50 px-3 py-1 text-xs font-bold uppercase tracking-wide text-brand-700">{t("results.questionN", { n: number })}</h3>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <CorrectnessBadge value={item.correctness} />
          {item.score !== null && item.score !== undefined && (
            <span className="font-semibold text-slate-700">
              {max !== null && max !== undefined ? t("results.scoreOf", { score: fmtPoints(item.score), max: fmtPoints(max), count: fmtPoints(max) }) : fmtPoints(item.score)}
            </span>
          )}
        </div>
      </header>

      {passage && (
        <details className="rounded-xl border border-slate-200 bg-slate-50 p-3">
          <summary className="cursor-pointer text-sm font-medium text-slate-700">{passage.title || t("results.passage")}</summary>
          {/* Session A2: the one PassageView (line numbers from the markers or the payload, the image) */}
          <div className="mt-2"><PassageView passage={passage} display={passageDisplay} title={false} /></div>
        </details>
      )}

      {/* Session A2: the one question card, read-only with the answer and the key (comparison: rows A–Г, ✓ / ✗) */}
      <QuestionView question={q} choiceOrder={null} mode="review" density="compact" response={item.response ?? null}
        verdict={{ correctness: item.correctness, key }} answerLabel={answerLabel} />

      {item.explanation ? (
        <div className="rounded-xl border border-brand-100 bg-brand-50 p-3">
          <p className="mb-1 text-xs font-semibold text-brand-800">{t("results.explanation")}</p>
          <MathRenderer content={item.explanation} className="text-sm text-slate-900" />
        </div>
      ) : null}
      {item.feedback ? (
        <div className="rounded-xl border border-brand-200 bg-brand-50 p-3">
          <p className="mb-1 text-xs font-semibold text-brand-800">{t("results.teacherFeedback")}</p>
          <p className="whitespace-pre-wrap text-sm text-slate-900">{item.feedback}</p>
        </div>
      ) : null}
      {children}
    </article>
  );
}
