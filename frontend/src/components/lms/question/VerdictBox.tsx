"use client";

// Session A2 (UI_CONTRACT §1.1): the one verdict of an answered question (inline check, practice «Проверить»):
// right / partly / wrong, the key as option letters (as the explanations write it: «Правильный ответ: В») or as the
// accepted answers, and the explanation through MathRenderer (never raw LaTeX).
import React from "react";
import { Check, Circle, X } from "lucide-react";
import { cn } from "@/components/ui";
import { useTranslation } from "@/lib/i18n/context";
import { MathRenderer } from "@/components/math/MathRenderer";
import type { StudentQuestion } from "@/lib/lms/attemptTypes";
import { optionLabel } from "@/lib/lms/optionLabel";
import { keyValues, questionOptions } from "@/lib/lms/questionOptions";

export interface Verdict {
  correctness: string;
  /** null when the teacher hides correct answers: the verdict alone */
  key: Record<string, unknown> | null;
  explanation: string | null;
}

/** A key entry of a numeric / short answer in words. */
export function keyEntryText(a: unknown): string {
  if (a === null || a === undefined) return "";
  if (typeof a === "string" || typeof a === "number" || typeof a === "boolean") return String(a);
  if (typeof a === "object") {
    const o = a as Record<string, unknown>;
    if (o.kind === "range" || ("min" in o && "max" in o)) return `${o.min ?? o.low ?? ""} – ${o.max ?? o.high ?? ""}`;
    if ("value" in o) return o.tolerance ? `${String(o.value)} ± ${String(o.tolerance)}` : String(o.value);
    return "";
  }
  return String(a);
}

/** The key in the card's words: option letters for choice-like types (true / false: the word, those rows have no
 * letter), the accepted answers otherwise ("" = none). */
export function keyText(q: StudentQuestion, key: Record<string, unknown> | null, choiceOrder: string[] | null, t: (k: string) => string): string {
  if (!key) return "";
  const options = questionOptions(q, choiceOrder);
  if (options) {
    const right = options.filter((o) => keyValues(key).includes(o.value));
    return right.map((o) => (q.type === "true_false" ? t(o.labelKey ?? "") : optionLabel(o.letter, q.language))).join(", ");
  }
  if (Array.isArray(key.answers)) return key.answers.map(keyEntryText).filter(Boolean).join(" ; ");
  return "";
}

export const VerdictBox = React.forwardRef<HTMLDivElement, {
  question: StudentQuestion;
  choiceOrder: string[] | null;
  verdict: Verdict;
  testId?: string;
}>(function VerdictBox({ question, choiceOrder, verdict, testId }, ref) {
  const { t } = useTranslation();
  const c = verdict.correctness;
  const key = c !== "correct" ? keyText(question, verdict.key, choiceOrder, t) : "";
  const title = c === "correct" ? t("modules.inline.correct") : c === "partial" ? `${t("results.correctness.partial")}.` : t("modules.inline.wrong");
  return (
    <div ref={ref} tabIndex={-1} role="status" data-testid={testId} data-correctness={c}
      className={cn("flex items-start gap-2 rounded-xl px-4 py-3 text-sm leading-6 outline-none max-sm:px-3 max-sm:py-2.5",
        c === "correct" ? "bg-success-50 text-success-900" : c === "partial" ? "bg-amber-50 text-amber-900" : "bg-danger-50 text-danger-900")}>
      {c === "correct" ? <Check aria-hidden="true" className="mt-1 h-4 w-4 shrink-0 text-success-700" />
        : c === "partial" ? <Circle aria-hidden="true" className="mt-1 h-4 w-4 shrink-0 text-amber-700" />
          : <X aria-hidden="true" className="mt-1 h-4 w-4 shrink-0 text-danger-600" />}
      <div className="min-w-0 flex-1 space-y-1">
        <p>
          <span className="font-semibold">{title}</span>
          {key ? <> {t("results.correctAnswer")}: {key}{questionOptions(question, choiceOrder) ? "." : ""}</> : null}
        </p>
        {verdict.explanation ? <MathRenderer content={verdict.explanation} className="whitespace-pre-line" /> : null}
      </div>
    </div>
  );
});
