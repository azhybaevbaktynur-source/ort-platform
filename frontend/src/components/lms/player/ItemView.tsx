"use client";

import React from "react";
import { Bookmark, Check } from "lucide-react";
import { cn, focusRing } from "@/components/ui";
import { useTranslation } from "@/lib/i18n/context";
import { MathRenderer } from "@/components/math/MathRenderer";
import type { StudentQuestion } from "@/lib/lms/attemptTypes";
import { orderedChoices, type ResponseObj } from "./playerUtils";
import { optionLabel } from "@/lib/lms/optionLabel"; // R5: А Б В Г Д for ru/ky content
import { FillBlankAnswer, MatchingAnswer, OrderingAnswer } from "./StructuredAnswers"; // Phase 10 S1

// S7b: one type family (sans) for stem, choices and comparison labels (P7); every option is at least 44 px tall.
// Mobile (P6): on phones a full-width row of at least 48 px with 12 px padding, so most answers keep to one line.
const OPTION_BASE = `flex min-h-12 w-full items-center gap-3 rounded-xl border p-3 text-left text-base transition-all sm:min-h-11 sm:px-4 sm:py-3 ${focusRing}`;
const OPTION_ON = "border-brand-600 bg-brand-50/40 ring-1 ring-brand-600 font-medium text-slate-900";
const OPTION_OFF = "border-slate-200 bg-white text-slate-800 hover:border-brand-300 hover:bg-slate-50/50";

/** The option letter badge; also used by the review card (R5) so both show the same label. */
export function OptionBadge({ on, children, square }: { on: boolean; children: React.ReactNode; square?: boolean }) {
  return (
    <span
      className={`flex h-7 w-7 shrink-0 items-center justify-center text-sm font-semibold ${square ? "rounded-md" : "rounded-full"} ${
        on ? "bg-brand-600 text-white" : "border border-slate-200 bg-slate-100 text-slate-700"
      }`}
    >
      {children}
    </span>
  );
}

/** Visible length of a comparison column: LaTeX commands, braces and `$` do not count (P6 heuristic). */
function visibleLength(s: string | null | undefined): number {
  return (s ?? "").replace(/\\[a-zA-Z]+/g, "").replace(/[{}$\\^_]/g, "").replace(/\s+/g, " ").trim().length;
}

/** Both comparison columns are short text without images: they sit side by side even on a phone. */
function compactColumns(a: string | null | undefined, b: string | null | undefined): boolean {
  const img = /!\[|<img/i;
  return !img.test(a ?? "") && !img.test(b ?? "") && visibleLength(a) <= 40 && visibleLength(b) <= 40;
}

/**
 * One question with its answer input. Dispatches on the question type (all 10 types).
 * Mobile (P1, P6): below `sm` the question is not a card; it sits on the page (the player's phone background is white).
 */
export function ItemView({
  question,
  choiceOrder,
  number,
  total,
  response,
  flagged,
  disabled,
  onChange,
  onToggleFlag,
  headingId,
  hideFlag,
}: {
  /** Phase 8b S3: id of the "Question n of N" heading (scrolling list: `item-<pos>-h`); default `q-<question id>-h`. */
  headingId?: string;
  /** Phase 10 S1: no flag button (practice). */
  hideFlag?: boolean;
  question: StudentQuestion;
  choiceOrder: string[] | null;
  number: number;
  total: number;
  response: ResponseObj;
  flagged: boolean;
  disabled?: boolean;
  onChange: (response: ResponseObj) => void;
  onToggleFlag: () => void;
}) {
  const { t } = useTranslation();
  const r = (response ?? {}) as Record<string, unknown>;
  const hId = headingId ?? `q-${question.id}-h`;
  const compact = question.type === "comparison" && compactColumns(question.data.column_a, question.data.column_b);

  return (
    <article className="space-y-4 sm:space-y-5 sm:rounded-2xl sm:border sm:border-slate-200 sm:bg-white sm:p-5 sm:shadow-xs md:p-7" aria-labelledby={hId}>
      <header className="flex flex-wrap items-center justify-between gap-2 sm:border-b sm:border-slate-100 sm:pb-4">
        <h2 id={hId} className="rounded-lg bg-brand-50 px-2 py-1 text-xs font-bold uppercase tracking-normal text-brand-700 sm:px-3 sm:tracking-wide">
          {t("player.questionOf", { n: number, total })}
        </h2>
        {!hideFlag && <button
          type="button"
          onClick={onToggleFlag}
          aria-pressed={flagged}
          className={cn(
            "inline-flex min-h-11 items-center gap-1.5 rounded-xl border px-2.5 text-meta font-semibold transition-all sm:min-h-9 sm:px-3 sm:text-xs",
            focusRing,
            flagged ? "border-amber-400 bg-amber-100 text-amber-900" : "border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100",
          )}
        >
          <Bookmark className={`h-3.5 w-3.5 ${flagged ? "fill-amber-600 text-amber-600" : ""}`} aria-hidden="true" />
          {flagged ? t("player.unflag") : t("player.flag")}
        </button>}
      </header>

      {question.stem ? (
        <div className="min-h-[56px]">
          <MathRenderer content={question.stem} className="text-base leading-relaxed text-slate-900 md:text-lg" />
        </div>
      ) : null}
      {question.image_url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={question.image_url} alt={t("player.imageAlt")} className="max-h-80 w-auto rounded-lg border border-slate-100" />
      ) : null}

      {question.type === "single_choice" ? (
        <div role="radiogroup" aria-label={t("player.answers")} className="space-y-2">
          {orderedChoices(question, choiceOrder).map((c, i) => {
            const on = r.choice_id === c.id;
            return (
              <button
                key={c.id}
                type="button"
                role="radio"
                aria-checked={on}
                disabled={disabled}
                onClick={() => onChange({ choice_id: on ? null : c.id })}
                className={`${OPTION_BASE} ${on ? OPTION_ON : OPTION_OFF}`}
              >
                <OptionBadge on={on}>{optionLabel(i, question.language)}</OptionBadge>
                <ChoiceBody text={c.text} imageUrl={c.image_url} />
              </button>
            );
          })}
        </div>
      ) : null}

      {question.type === "multiple_answers" ? (
        <div role="group" aria-label={t("player.answers")} className="space-y-2">
          <p className="text-xs font-medium text-slate-500">{t("player.multipleHint")}</p>
          {orderedChoices(question, choiceOrder).map((c, i) => {
            const ids = Array.isArray(r.choice_ids) ? (r.choice_ids as string[]) : [];
            const on = ids.includes(c.id);
            return (
              <button
                key={c.id}
                type="button"
                role="checkbox"
                aria-checked={on}
                disabled={disabled}
                onClick={() => onChange({ choice_ids: on ? ids.filter((x) => x !== c.id) : [...ids, c.id] })}
                className={`${OPTION_BASE} ${on ? OPTION_ON : OPTION_OFF}`}
              >
                {/* S7b, P12: the letter stays when selected; the filled badge and the check mark show the choice. */}
                <OptionBadge on={on} square>{optionLabel(i, question.language)}</OptionBadge>
                <ChoiceBody text={c.text} imageUrl={c.image_url} />
                <Check className={`h-5 w-5 shrink-0 text-brand-700 ${on ? "" : "invisible"}`} aria-hidden="true" />
              </button>
            );
          })}
        </div>
      ) : null}

      {question.type === "true_false" ? (
        <div role="radiogroup" aria-label={t("player.answers")} className="grid grid-cols-2 gap-3">
          {([true, false] as const).map((v) => {
            const on = r.value === v;
            return (
              <button
                key={String(v)}
                type="button"
                role="radio"
                aria-checked={on}
                disabled={disabled}
                onClick={() => onChange({ value: on ? null : v })}
                className={`${OPTION_BASE} justify-center ${on ? OPTION_ON : OPTION_OFF}`}
              >
                {v ? t("player.true") : t("player.false")}
              </button>
            );
          })}
        </div>
      ) : null}

      {question.type === "comparison" ? (
        <>
          {/* P6: short columns side by side at every width (compact on phones); long text or images stack below `md`. */}
          <div className={cn("grid gap-2 sm:gap-4 md:grid-cols-2", compact ? "grid-cols-2" : "grid-cols-1")}>
            {(["a", "b"] as const).map((k) => (
              <div key={k} className="flex min-w-0 flex-col items-center rounded-xl border border-slate-200 bg-slate-50/60 p-3 text-center sm:rounded-2xl sm:border-2 sm:p-4 md:p-6">
                <span className="mb-1.5 inline-block rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-bold uppercase leading-4 tracking-wide text-slate-600 sm:mb-3 sm:px-3 sm:py-1 sm:text-xs sm:tracking-widest">
                  {k === "a" ? t("player.comparison.columnA") : t("player.comparison.columnB")}
                </span>
                <div className={cn("flex min-h-11 max-w-full items-center justify-center text-slate-900 sm:min-h-[60px] sm:text-xl sm:font-semibold",
                  compact ? "text-lg font-semibold" : "text-base font-medium")}>
                  <MathRenderer content={(k === "a" ? question.data.column_a : question.data.column_b) || "—"} />
                </div>
              </div>
            ))}
          </div>
          <div role="radiogroup" aria-label={t("player.answers")} className="space-y-2">
            {(["A", "B", "C", "D"] as const).map((id) => {
              const on = r.choice === id;
              return (
                <button
                  key={id}
                  type="button"
                  role="radio"
                  aria-checked={on}
                  disabled={disabled}
                  onClick={() => onChange({ choice: on ? null : id })}
                  className={`${OPTION_BASE} ${on ? OPTION_ON : OPTION_OFF}`}
                >
                  <OptionBadge on={on}>{optionLabel(id, question.language)}</OptionBadge>
                  <span className="flex-1 leading-6 text-slate-900 sm:leading-relaxed">{t(`bank.types.comparison.labels.${id}`)}</span>
                </button>
              );
            })}
          </div>
        </>
      ) : null}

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
    </article>
  );
}

function ChoiceBody({ text, imageUrl }: { text: string; imageUrl?: string | null }) {
  return (
    <span className="flex flex-1 flex-col gap-2">
      {text ? <MathRenderer content={text} className="text-base leading-6 text-slate-900 sm:leading-relaxed" /> : null}
      {imageUrl ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={imageUrl} alt="" className="max-h-40 w-auto rounded-md" />
      ) : null}
    </span>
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
