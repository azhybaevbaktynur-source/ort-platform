// Session A2 (docs/rules/UI_CONTRACT.md §1.1): the one choice-order helper of the question card. It replaces the
// player's `orderedChoices` and the inline check's `choiceOptions` (now a thin alias in inlineTypes.ts). Pure: checked
// by questionOptions.check.ts.
import type { StudentChoiceOut } from "./contentTypes";
import type { StudentQuestion } from "./attemptTypes";

/** One answer option of a choice-like question, in display order. */
export interface QuestionOption {
  /** the stored value: a choice id, a comparison key A–D, or "true" / "false" */
  value: string;
  /** zero-based display index (the letter) or a stored comparison key; render with `optionLabel` */
  letter: number | string;
  text: string | null;
  imageUrl: string | null;
  /** an i18n key for the text (comparison, true / false) */
  labelKey: string | null;
}

/** The choice-like types: the card draws them as option rows. */
export const CHOICE_TYPES = ["single_choice", "multiple_answers", "comparison", "true_false"] as const;

/** Choices in the attempt's display order (`choice_order`); choices missing from the order follow in payload order. */
export function orderChoices(choices: StudentChoiceOut[], order: string[] | null | undefined): StudentChoiceOut[] {
  if (!order || order.length === 0) return choices;
  const byId = new Map(choices.map((c) => [c.id, c]));
  const out: StudentChoiceOut[] = [];
  for (const id of order) {
    const c = byId.get(id);
    if (c) { out.push(c); byId.delete(id); }
  }
  for (const c of byId.values()) out.push(c);
  return out;
}

/** The options of a choice-like question in display order; null for the other types (inputs, not rows). */
export function questionOptions(q: Pick<StudentQuestion, "type" | "data">, order: string[] | null | undefined): QuestionOption[] | null {
  if (q.type === "single_choice" || q.type === "multiple_answers") {
    return orderChoices(q.data.choices ?? [], order)
      .map((c, i) => ({ value: c.id, letter: i, text: c.text, imageUrl: c.image_url ?? null, labelKey: null }));
  }
  if (q.type === "comparison") {
    return (["A", "B", "C", "D"] as const).map((k) => ({ value: k, letter: k, text: null, imageUrl: null, labelKey: `bank.types.comparison.labels.${k}` }));
  }
  if (q.type === "true_false") {
    return [
      { value: "true", letter: 0, text: null, imageUrl: null, labelKey: "player.true" },
      { value: "false", letter: 1, text: null, imageUrl: null, labelKey: "player.false" },
    ];
  }
  return null;
}

/** The option values of a stored response (single: one, multiple: several, none: []). */
export function chosenValues(type: string, response: Record<string, unknown> | null | undefined): string[] {
  const r = response ?? {};
  if (type === "comparison") return typeof r.choice === "string" && r.choice ? [r.choice] : [];
  if (type === "true_false") return typeof r.value === "boolean" ? [String(r.value)] : [];
  if (type === "multiple_answers") return Array.isArray(r.choice_ids) ? r.choice_ids.map(String) : [];
  return typeof r.choice_id === "string" && r.choice_id ? [r.choice_id] : [];
}

/** The response after a click on an option (a second click on the chosen option clears it, as in the player). */
export function toggleResponse(type: string, response: Record<string, unknown> | null | undefined, value: string): Record<string, unknown> {
  const on = chosenValues(type, response).includes(value);
  if (type === "comparison") return { choice: on ? null : value };
  if (type === "true_false") return { value: on ? null : value === "true" };
  if (type === "multiple_answers") {
    const ids = chosenValues(type, response);
    return { choice_ids: on ? ids.filter((x) => x !== value) : [...ids, value] };
  }
  return { choice_id: on ? null : value };
}

/** The option values a key marks correct (choice ids, A–D, or "true" / "false"). */
export function keyValues(key: Record<string, unknown> | null | undefined): string[] {
  const c = key?.correct;
  if (c === undefined || c === null) return [];
  if (Array.isArray(c)) return c.map(String);
  return [String(c)];
}

/** How an option row looks. */
export type OptionTone = "idle" | "selected" | "chosen-correct" | "chosen-wrong" | "correct" | "picked" | "readonly";

/** A verdict as the card needs it: the item's correctness and the key (null when the teacher hides answers). */
export interface OptionVerdict {
  correctness: string | null;
  key: Record<string, unknown> | null;
}

/**
 * The tone of an option. Without a verdict: the selection only (`selected` / `idle`; `readonly` when the rows cannot
 * be pressed). With one: the chosen option green or red, a correct one green; without a key only the chosen option
 * shows the item's verdict (a correct answer is never red); a chosen option of an item still pending is `picked`.
 */
export function optionToneOf(value: string, chosen: string[], verdict: OptionVerdict | null | undefined, interactive = true): OptionTone {
  const on = chosen.includes(value);
  if (!verdict) return on ? "selected" : interactive ? "idle" : "readonly";
  if (!verdict.key) {
    if (!on) return "readonly";
    if (verdict.correctness === "correct") return "chosen-correct";
    if (verdict.correctness === "incorrect") return "chosen-wrong";
    return "picked";
  }
  const right = keyValues(verdict.key).includes(value);
  if (on) return right ? "chosen-correct" : "chosen-wrong";
  return right ? "correct" : "readonly";
}
