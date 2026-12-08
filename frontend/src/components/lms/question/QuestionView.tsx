"use client";

// Session A2 (docs/rules/UI_CONTRACT.md §1.1; audit 02_question_uis §5.1): the one question card. Every screen that
// shows a student a question draws it here: the player (answer), the inline lesson check and practice (feedback),
// the result review, mistakes and the staff attempt detail (review), the bank's student preview (preview). The parts
// (QuestionStem, ComparisonColumns, ChoiceList, VerdictBox, PassageView) are the only drawings of those pieces.
import React from "react";
import { Bookmark } from "lucide-react";
import { cn } from "@/components/ui";
import { focusRing } from "@/components/ui";
import { useTranslation } from "@/lib/i18n/context";
import type { StudentQuestion } from "@/lib/lms/attemptTypes";
import { chosenValues, optionToneOf, questionOptions, toggleResponse, type OptionVerdict } from "@/lib/lms/questionOptions";
import type { ResponseObj } from "@/components/lms/player/playerUtils";
import { QuestionStem } from "./QuestionStem";
import { ComparisonColumns } from "./ComparisonColumns";
import { ChoiceList } from "./ChoiceList";
import { AnswerInput } from "./AnswerInput";
import { ReviewAnswer } from "./ReviewAnswer";
import { VerdictBox, type Verdict } from "./VerdictBox";

/** answer: the student answers (player); feedback: answers, then a verdict on the rows and a VerdictBox (inline
 * check, practice); review: read-only rows with the answer and the key (result, mistakes, staff); preview: the student
 * view read-only (bank). */
export type QuestionMode = "answer" | "feedback" | "review" | "preview";

export interface QuestionHeader {
  number: number;
  total: number;
  /** absent: no flag button (practice, inline) */
  flag?: { on: boolean; toggle: () => void } | null;
}

export function QuestionView({
  question,
  choiceOrder,
  mode,
  response,
  onChange,
  verdict,
  header,
  disabled,
  headingId,
  density = "exam",
  answerLabel,
  verdictRef,
  verdictTestId,
  showVerdictBox = true,
}: {
  question: StudentQuestion;
  choiceOrder: string[] | null;
  mode: QuestionMode;
  response: ResponseObj;
  onChange?: (response: ResponseObj) => void;
  /** feedback: the verdict once answered; review: the item's correctness and key (explanation shown by the frame) */
  verdict?: (OptionVerdict & { explanation?: string | null }) | null;
  /** the player's card with «Вопрос n из N» and the flag; null: the bare body (inline, review, preview frames) */
  header?: QuestionHeader | null;
  disabled?: boolean;
  /** Phase 8b S3: id of the "Question n of N" heading (scrolling list: `item-<pos>-h`); default `q-<question id>-h`. */
  headingId?: string;
  /** exam: the player's sizes; compact: the inline and review sizes */
  density?: "exam" | "compact";
  /** review: the label of the student's answer («Ваш ответ» / «Ответ ученика») */
  answerLabel?: string;
  verdictRef?: React.Ref<HTMLDivElement>;
  verdictTestId?: string;
  /** feedback: false when the screen draws the verdict itself */
  showVerdictBox?: boolean;
}) {
  const { t } = useTranslation();
  const r = (response ?? {}) as Record<string, unknown>;
  const hId = headingId ?? `q-${question.id}-h`;
  const options = questionOptions(question, choiceOrder);
  const chosen = chosenValues(question.type, r);
  const judged = mode === "review" || (mode === "feedback" && !!verdict);
  const interactive = (mode === "answer" || mode === "feedback") && !!onChange;
  const tones = options ? options.map((o) => optionToneOf(o.value, chosen, judged ? verdict ?? { correctness: null, key: null } : null, interactive && !judged)) : [];
  const yours = answerLabel ?? t("results.yourAnswer");
  const note = mode === "review" && options
    ? (i: number) => {
      const tone = tones[i];
      const picked = tone === "chosen-correct" || tone === "chosen-wrong" || tone === "picked";
      const right = tone === "chosen-correct" || tone === "correct";
      return [picked ? yours : "", right ? t("results.correctAnswer") : ""].filter(Boolean).join(" · ") || null;
    }
    : undefined;

  const body = (
    <>
      <QuestionStem question={question} density={density} />
      {question.type === "comparison" ? <ComparisonColumns columnA={question.data.column_a} columnB={question.data.column_b} /> : null}
      {options ? (
        <ChoiceList
          options={options}
          tones={tones}
          language={question.language}
          multi={question.type === "multiple_answers"}
          centered={question.type === "true_false"}
          disabled={disabled || judged}
          onPick={interactive ? (v) => onChange?.(toggleResponse(question.type, r, v)) : undefined}
          note={note}
          label={t("player.answers")}
        />
      ) : mode === "review" ? (
        <ReviewAnswer question={question} response={response} keyData={verdict?.key ?? null} answerLabel={yours} />
      ) : (
        <AnswerInput question={question} response={response} disabled={disabled || judged || mode === "preview"}
          onChange={onChange ?? (() => undefined)} />
      )}
      {mode === "feedback" && verdict && showVerdictBox ? (
        <VerdictBox ref={verdictRef} question={question} choiceOrder={choiceOrder} testId={verdictTestId}
          verdict={{ correctness: verdict.correctness ?? "unanswered", key: verdict.key, explanation: verdict.explanation ?? null } as Verdict} />
      ) : null}
    </>
  );

  if (!header) return <div className="space-y-4">{body}</div>;
  const flag = header.flag;
  return (
    // Mobile (P1, P6): below `sm` the question is not a card; it sits on the page (the player's phone background is white).
    <article className="space-y-4 sm:space-y-5 sm:rounded-2xl sm:border sm:border-slate-200 sm:bg-white sm:p-5 sm:shadow-xs md:p-7" aria-labelledby={hId}>
      <header className="flex flex-wrap items-center justify-between gap-2 sm:border-b sm:border-slate-100 sm:pb-4">
        <h2 id={hId} className="rounded-lg bg-brand-50 px-2 py-1 text-xs font-bold uppercase tracking-normal text-brand-700 sm:px-3 sm:tracking-wide">
          {t("player.questionOf", { n: header.number, total: header.total })}
        </h2>
        {flag ? <button
          type="button"
          onClick={flag.toggle}
          aria-pressed={flag.on}
          className={cn(
            "inline-flex min-h-11 items-center gap-1.5 rounded-xl border px-2.5 text-meta font-semibold transition-all sm:min-h-9 sm:px-3 sm:text-xs",
            focusRing,
            flag.on ? "border-amber-400 bg-amber-100 text-amber-900" : "border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100",
          )}
        >
          <Bookmark className={`h-3.5 w-3.5 ${flag.on ? "fill-amber-600 text-amber-600" : ""}`} aria-hidden="true" />
          {flag.on ? t("player.unflag") : t("player.flag")}
        </button> : null}
      </header>
      {body}
    </article>
  );
}
