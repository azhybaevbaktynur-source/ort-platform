"use client";

// Session A2 (UI_CONTRACT §1.1): the one option row of every question screen (player, inline check, review, mistakes,
// previews) and the one letter badge. Tones: idle / selected (answering), chosen-correct / chosen-wrong / correct
// (a verdict), picked (chosen, verdict unknown) and readonly (a row that cannot be pressed).
import React from "react";
import { Check, X } from "lucide-react";
import { focusRing } from "@/components/ui";
import { useTranslation } from "@/lib/i18n/context";
import { MathRenderer } from "@/components/math/MathRenderer";
import { optionLabel } from "@/lib/lms/optionLabel"; // R5: А Б В Г Д for ru/ky content
import type { OptionTone, QuestionOption } from "@/lib/lms/questionOptions";

// S7b: one type family (sans) for stem, choices and comparison labels (P7); every option is at least 44 px tall.
// Mobile (P6): on phones a full-width row of at least 48 px with 12 px padding, so most answers keep to one line.
const OPTION_BASE = `flex min-h-12 w-full items-center gap-3 rounded-xl border p-3 text-left text-base transition-all sm:min-h-11 sm:px-4 sm:py-3 ${focusRing}`;
const TONE: Record<OptionTone, string> = {
  idle: "border-slate-200 bg-white text-slate-800 hover:border-brand-300 hover:bg-slate-50/50",
  selected: "border-brand-600 bg-brand-50/40 ring-1 ring-brand-600 font-medium text-slate-900",
  "chosen-correct": "border-success-300 bg-success-50 font-medium text-slate-900",
  "chosen-wrong": "border-danger-300 bg-danger-50 text-slate-900",
  correct: "border-success-300 bg-white text-slate-900",
  picked: "border-slate-400 bg-slate-50 font-medium text-slate-900",
  readonly: "border-slate-200 bg-white text-slate-700",
};
const BADGE: Partial<Record<OptionTone, string>> = {
  selected: "bg-brand-600 text-white",
  "chosen-correct": "bg-success-700 text-white",
  "chosen-wrong": "bg-danger-600 text-white",
  picked: "bg-slate-600 text-white",
};

/** The option letter badge (one for every screen). `tone` colours it; without one `on` picks brand or neutral. */
export function OptionBadge({ on, children, square, tone }: { on: boolean; children: React.ReactNode; square?: boolean; tone?: OptionTone }) {
  const coloured = tone ? BADGE[tone] : on ? BADGE.selected : undefined;
  return (
    <span
      className={`flex h-7 w-7 shrink-0 items-center justify-center text-sm font-semibold ${square ? "rounded-md" : "rounded-full"} ${
        coloured ?? "border border-slate-200 bg-slate-100 text-slate-700"
      }`}
    >
      {children}
    </span>
  );
}

const isOn = (tone: OptionTone) => tone === "selected" || tone === "chosen-correct" || tone === "chosen-wrong" || tone === "picked";

/** The text (and image) of an option. */
function OptionBody({ option }: { option: QuestionOption }) {
  const { t } = useTranslation();
  if (option.labelKey) return <span className="min-w-0 flex-1 leading-6 text-slate-900 sm:leading-relaxed">{t(option.labelKey)}</span>;
  return (
    <span className="flex min-w-0 flex-1 flex-col gap-2">
      {option.text ? <MathRenderer content={option.text} className="text-base leading-6 text-slate-900 sm:leading-relaxed" /> : null}
      {option.imageUrl ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={option.imageUrl} alt="" className="max-h-40 w-auto rounded-md" />
      ) : null}
    </span>
  );
}

/**
 * One option row: a button (radio, or checkbox with `multi`) when `onPick` is given, else a read-only list item.
 * `note`: a short label at the end of the row (the review's «Ваш ответ · Правильный ответ»). `centered`: true / false
 * (the label only, centred, no letter).
 */
export function OptionRow({ option, tone, language, multi, centered, disabled, onPick, note }: {
  option: QuestionOption;
  tone: OptionTone;
  language: string | null | undefined;
  multi?: boolean;
  centered?: boolean;
  disabled?: boolean;
  onPick?: (value: string) => void;
  note?: string | null;
}) {
  const { t } = useTranslation();
  const on = isOn(tone);
  const verdict = tone === "chosen-correct" || tone === "correct" ? t("modules.inline.optionCorrect")
    : tone === "chosen-wrong" ? t("modules.inline.optionWrong") : null;
  const inner = (
    <>
      {centered ? null : <OptionBadge on={on} square={multi} tone={tone}>{optionLabel(option.letter, language)}</OptionBadge>}
      {centered ? t(option.labelKey ?? "") : <OptionBody option={option} />}
      {/* S7b, P12: the letter stays when selected; the filled badge and the check mark show the choice. */}
      {multi && onPick && (tone === "selected" || tone === "idle")
        ? <Check className={`h-5 w-5 shrink-0 text-brand-700 ${on ? "" : "invisible"}`} aria-hidden="true" /> : null}
      {note ? <span className="min-w-0 max-w-[45%] text-right text-xs font-medium text-slate-600">{note}</span> : null}
      {tone === "chosen-correct" || tone === "correct" ? <Check aria-hidden="true" className="h-5 w-5 shrink-0 text-success-700" /> : null}
      {tone === "chosen-wrong" ? <X aria-hidden="true" className="h-5 w-5 shrink-0 text-danger-600" /> : null}
      {verdict ? <span className="sr-only">{`, ${verdict}`}</span> : null}
    </>
  );
  const cls = `${OPTION_BASE}${centered ? " justify-center" : ""} ${TONE[tone]}${onPick && disabled && tone !== "idle" && tone !== "selected" ? " disabled:cursor-default" : ""}`;
  if (!onPick) return <li className={cls}>{inner}</li>;
  return (
    <button type="button" role={multi ? "checkbox" : "radio"} aria-checked={on} disabled={disabled}
      onClick={() => onPick(option.value)} className={cls}>
      {inner}
    </button>
  );
}

/** The answer options of a choice-like question; `tones[i]` is the tone of `options[i]`, `note(i)` its end label. */
export function ChoiceList({ options, tones, language, multi, centered, disabled, onPick, note, label }: {
  options: QuestionOption[];
  tones: OptionTone[];
  language: string | null | undefined;
  multi?: boolean;
  centered?: boolean;
  disabled?: boolean;
  onPick?: (value: string) => void;
  note?: (index: number) => string | null;
  label: string;
}) {
  const { t } = useTranslation();
  const rows = options.map((o, i) => (
    <OptionRow key={o.value} option={o} tone={tones[i] ?? "idle"} language={language} multi={multi} centered={centered}
      disabled={disabled} onPick={onPick} note={note?.(i) ?? null} />
  ));
  if (!onPick) return <ul aria-label={label} className={centered ? "grid grid-cols-2 gap-3" : "space-y-2"}>{rows}</ul>;
  return (
    <div role={multi ? "group" : "radiogroup"} aria-label={label} className={centered ? "grid grid-cols-2 gap-3" : "space-y-2"}>
      {multi ? <p className="text-xs font-medium text-slate-500">{t("player.multipleHint")}</p> : null}
      {rows}
    </div>
  );
}

