"use client";

// Session A2: the answer inputs of the types without option rows (numeric, short text, essay, matching, fill in the
// blank, ordering), moved unchanged from the player's ItemView. A preview renders them disabled.
import React from "react";
import { useTranslation } from "@/lib/i18n/context";
import type { StudentQuestion } from "@/lib/lms/attemptTypes";
import type { ResponseObj } from "@/components/lms/player/playerUtils";
import { FillBlankAnswer, MatchingAnswer, OrderingAnswer } from "@/components/lms/player/StructuredAnswers"; // Phase 10 S1

export function AnswerInput({ question, response, disabled, onChange }: {
  question: StudentQuestion;
  response: ResponseObj;
  disabled?: boolean;
  onChange: (response: ResponseObj) => void;
}) {
  const { t } = useTranslation();
  const r = (response ?? {}) as Record<string, unknown>;
  return (
    <>
      {question.type === "numeric" ? (
        <label className="block max-w-xs space-y-1">
          <span className="text-xs font-medium text-slate-500">{t("player.numeric.label")}</span>
          <input
            type="text"
            inputMode="decimal"
            autoComplete="off"
            maxLength={100}
            disabled={disabled}
            value={typeof r.value === "string" ? r.value : ""}
            onChange={(e) => onChange({ value: e.target.value })}
            className="w-full rounded-xl border border-slate-300 px-3 py-2 font-mono text-base focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-200"
          />
        </label>
      ) : null}

      {question.type === "short_text" ? (
        <label className="block space-y-1">
          <span className="text-xs font-medium text-slate-500">{t("player.shortText.label")}</span>
          <input
            type="text"
            autoComplete="off"
            maxLength={500}
            disabled={disabled}
            value={typeof r.text === "string" ? r.text : ""}
            onChange={(e) => onChange({ text: e.target.value })}
            className="w-full rounded-xl border border-slate-300 px-3 py-2 text-base focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-200"
          />
        </label>
      ) : null}

      {question.type === "matching" ? <MatchingAnswer question={question} response={response} disabled={disabled} onChange={onChange} /> : null}
      {question.type === "fill_blank" ? <FillBlankAnswer question={question} response={response} disabled={disabled} onChange={onChange} /> : null}
      {question.type === "ordering" ? <OrderingAnswer question={question} response={response} disabled={disabled} onChange={onChange} /> : null}

      {question.type === "essay" ? <EssayInput question={question} value={typeof r.text === "string" ? r.text : ""} disabled={disabled} onChange={(text) => onChange({ text })} /> : null}
    </>
  );
}

function EssayInput({
  question,
  value,
  disabled,
  onChange,
}: {
  question: StudentQuestion;
  value: string;
  disabled?: boolean;
  onChange: (v: string) => void;
}) {
  const { t } = useTranslation();
  const limit = question.data.word_limit ?? null;
  const words = value.trim() ? value.trim().split(/\s+/).length : 0;
  return (
    <label className="block space-y-1">
      <span className="text-xs font-medium text-slate-500">{t("player.essay.label")}</span>
      <textarea
        rows={10}
        maxLength={20000}
        disabled={disabled}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-xl border border-slate-300 px-3 py-2 text-base leading-relaxed focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-200"
      />
      <span className={`block text-xs ${limit !== null && words > limit ? "text-red-600" : "text-slate-500"}`}>
        {limit !== null ? t("player.essay.wordsLimit", { n: words, limit }) : t("player.essay.words", { n: words })}
      </span>
    </label>
  );
}
