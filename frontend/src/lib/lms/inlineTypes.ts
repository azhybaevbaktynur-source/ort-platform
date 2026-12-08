// Student step 1 S4 (docs/designs/student-lessons.md §5.1, §6.3): the inline «Проверь себя» on a lesson page and
// the lesson-unit fields of the outline it reads (§4). Pure: types and helpers only, checked by inlineTypes.check.ts.
// The browser never holds a key or an explanation before the student answered: the question comes from the student
// payload (no key), the key and the explanation only in the answer's feedback.
import type { Correctness, StudentPassage, StudentQuestion } from "./attemptTypes";
import type { ItemStudentOut, ModuleStudentOut } from "./modulesTypes";
import type { Lang } from "./types";
import { keyValues as keyValuesOf, optionToneOf, questionOptions, type QuestionOption } from "./questionOptions";

/** A lesson check above this many questions opens in the full player (the server answers `inline_too_long`). */
export const INLINE_MAX_QUESTIONS = 10;

// ---- §5.1 endpoint shapes

/** `PracticeFeedbackOut`: the verdict of one answered item, with the key and the explanation. */
export interface InlineFeedback {
  position: number;
  correctness: Correctness;
  score: string;
  points: string;
  /** null when the check hides correct answers (teacher setting): the verdict alone */
  key: Record<string, unknown> | null;
  explanation: string | null;
}

/** The current question: the stripped student view (no key, no explanation). */
export interface InlineQuestion {
  position: number;
  qv: string;
  type: string;
  data: Record<string, unknown>;
  /** the student passage of a reading item */
  passage?: StudentPassage | null;
  choice_order: string[] | null;
}

export interface InlineSummary {
  correct: number;
  total: number;
  points: number | string;
  points_possible: number | string;
  percent: number | string | null;
}

export interface InlineStateOut {
  attempt_id: string;
  status: "in_progress" | "submitted";
  total: number;
  answered: number;
  /** the first unanswered item; null once every item is answered */
  question: InlineQuestion | null;
  /** answered items only */
  feedback: InlineFeedback[];
  summary: InlineSummary | null;
  /** Session A2: the attempt's resolved passage display (a lesson course linked to ORT: numbered) */
  passage_display?: "plain" | "numbered";
}

export interface InlineAnswerOut {
  feedback: InlineFeedback;
  next_position: number | null;
  summary: InlineSummary | null;
}

// ---- §4 outline fields (S1), read locally until `modulesTypes.ts` carries them (S3)

/** G1: a subject key of the course's exam profile (`course.profile.subjects`, lib/lms/profile.ts). */
export type Subject = string;

export interface LessonCheckOut {
  assessment_id: string | null;
  /** the published version's item count */
  questions: number | null;
  state: "none" | "done";
  points: number | string | null;
  points_possible: number | string | null;
}

/** On an owner page only: its attached video and check. */
export interface LessonBlockOut {
  video_item_id: string | null;
  video_done: boolean;
  check_item_id: string | null;
  check: LessonCheckOut | null;
}

export type UnitItem = ItemStudentOut & { lesson_item_id?: string | null; lesson?: LessonBlockOut | null };
export type UnitModule = ModuleStudentOut & { subject?: Subject | null; number?: number | null };

/** The owner page of an attached row (a video or a check that belongs to a lesson); null for an own row. */
export function ownerOf(item: ItemStudentOut): string | null {
  return (item as UnitItem).lesson_item_id ?? null;
}

/** The lesson block of an owner page (null on any other row and on a locked owner). */
export function lessonOf(item: ItemStudentOut): LessonBlockOut | null {
  return (item as UnitItem).lesson ?? null;
}

/** The module's subject as the server sends it (null in a course without an exam profile; the server never sends a
 * value outside the profile). */
export function subjectOf(mod: ModuleStudentOut): Subject | null {
  return (mod as UnitModule).subject || null;
}

/** The lesson rows of the lesson page (pager and outline): every non-header row that is not attached to a lesson,
 * module by module, in order. Legacy rows (a video item, an unattached check) stay rows of their own. */
export function ownRows<M extends ModuleStudentOut>(modules: M[]): { mod: M; item: M["items"][number]; index: number }[] {
  const out: { mod: M; item: M["items"][number]; index: number }[] = [];
  for (const mod of modules) {
    for (const item of mod.items) {
      if (item.kind !== "header" && !ownerOf(item)) out.push({ mod, item, index: out.length });
    }
  }
  return out;
}

/** The check plays inline (≤ 10 questions); a longer one keeps the card and the full player. */
export function inlineEligible(check: Pick<LessonCheckOut, "questions"> | null | undefined): boolean {
  return !!check && !((check.questions ?? 0) > INLINE_MAX_QUESTIONS);
}

/** The payload's student view as the player's `StudentQuestion` (the cached view is the whole question; an older
 * shape carries only the type data). */
export function toStudentQuestion(q: InlineQuestion, language: Lang): StudentQuestion {
  const d = q.data ?? {};
  if (typeof d.stem === "string" || typeof d.id === "string") {
    const sq = d as unknown as StudentQuestion;
    return {
      ...sq, id: sq.id ?? q.qv, type: (sq.type ?? q.type) as StudentQuestion["type"], language: sq.language ?? language,
      data: sq.data ?? {}, passage: q.passage ?? sq.passage ?? null,
    };
  }
  return { id: q.qv, type: q.type as StudentQuestion["type"], language, stem: "", image_url: null, data: d as StudentQuestion["data"], passage: q.passage ?? null };
}

/** One answer option of a choice-like question (the question card's `QuestionOption`). */
export type InlineOption = QuestionOption;

/** The options of a single-choice, comparison or true / false question in display order; null for other types.
 * Session A2: a thin alias of the one choice-order helper `questionOptions` (kept for the diagnostic runner, which
 * slice A3 removes). */
export function choiceOptions(q: StudentQuestion, choiceOrder: string[] | null): InlineOption[] | null {
  return q.type === "multiple_answers" ? null : questionOptions(q, choiceOrder);
}

/** The response the server stores for a chosen option. */
export function optionResponse(type: string, value: string): Record<string, unknown> {
  if (type === "comparison") return { choice: value };
  if (type === "true_false") return { value: value === "true" };
  return { choice_id: value };
}

/** The chosen option value of a stored response (null when none). */
export function responseValue(type: string, response: Record<string, unknown> | null | undefined): string | null {
  const r = response ?? {};
  if (type === "comparison") return typeof r.choice === "string" ? r.choice : null;
  if (type === "true_false") return typeof r.value === "boolean" ? String(r.value) : null;
  return typeof r.choice_id === "string" ? r.choice_id : null;
}

/** The option values the key marks correct (single choice: choice ids; comparison: A–D; true / false). */
export const keyValues = keyValuesOf;

export type OptionTone = "chosen-correct" | "chosen-wrong" | "correct" | "idle" | "selected";

/** How an option looks: before the answer only the selection; after it the chosen one green or red and the correct
 * one green (the question card's `optionToneOf`; a read-only row counts as idle here). */
export function optionTone(value: string, chosen: string | null,
  feedback: Pick<InlineFeedback, "key" | "correctness"> | null): OptionTone {
  const tone = optionToneOf(value, chosen ? [chosen] : [], feedback);
  return tone === "readonly" ? "idle" : tone === "picked" ? "chosen-wrong" : tone;
}

export type DotState = "correct" | "wrong" | "current" | "todo";

/** The progress dots: answered items by verdict (in answer order), then the current one, then the rest. */
export function dotStates(total: number, feedback: Pick<InlineFeedback, "position" | "correctness">[], current: boolean): DotState[] {
  const done = [...feedback].sort((a, b) => a.position - b.position);
  const out: DotState[] = [];
  for (let i = 0; i < Math.max(total, done.length); i += 1) {
    if (i < done.length) out.push(done[i].correctness === "correct" ? "correct" : "wrong");
    else if (i === done.length && current) out.push("current");
    else out.push("todo");
  }
  return out;
}

/** «N из M» of a finished check: correct answers of the summary (else of the feedback) over the total. */
export function resultCounts(summary: InlineSummary | null, feedback: Pick<InlineFeedback, "correctness">[], total: number): { correct: number; total: number } {
  if (summary) return { correct: Number(summary.correct) || 0, total: Number(summary.total) || total };
  return { correct: feedback.filter((f) => f.correctness === "correct").length, total };
}

/** A whole count of points (the check's «4/5») or null (a percent is shown instead). */
export function wholeCount(points: number | string | null | undefined, possible: number | string | null | undefined): { n: number; of: number } | null {
  if (points === null || points === undefined || possible === null || possible === undefined) return null;
  const n = Number(points);
  const of = Number(possible);
  if (!Number.isFinite(n) || !Number.isFinite(of) || of <= 0) return null;
  if (!Number.isInteger(n) || !Number.isInteger(of)) return null;
  return { n, of };
}
