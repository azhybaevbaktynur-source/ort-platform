// Staff redesign R8: the student view of a staff question (`QuestionStaffOut`, key included) for read-only screens
// that get no server preview, such as the organization's shared bank page. It mirrors the server's student payload
// (`StudentQuestionOut`): no key, matching lists and ordering items in id order, a fill-in text with its blank count.
import type { StudentQuestion } from "./attemptTypes";
import type {
  ChoiceData, EssayData, FillBlankData, MatchingData, OrderingData, QuestionStaffOut, StudentQuestionOut,
} from "./contentTypes";

const byId = <T extends { id: string }>(a: T, b: T) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

export function staffToStudentQuestion(q: QuestionStaffOut): StudentQuestion {
  const v = q.current_version;
  const raw = (v.data ?? {}) as unknown as Record<string, unknown>;
  const data: StudentQuestionOut["data"] = {};
  if (Array.isArray(raw.choices)) {
    data.choices = (raw.choices as ChoiceData[]).map((c) => ({ id: c.id, text: c.text, image_url: c.image?.url ?? null }));
    data.shuffle = false;
  }
  if (v.type === "comparison") {
    data.column_a = String(raw.column_a ?? "");
    data.column_b = String(raw.column_b ?? "");
  }
  if (v.type === "essay") data.word_limit = (raw as unknown as EssayData).word_limit ?? null;
  if (v.type === "matching") {
    const m = raw as unknown as MatchingData;
    const pairs = m.pairs ?? [];
    data.lefts = pairs.map((p) => ({ id: p.left_id, text: p.left })).sort(byId);
    data.rights = [
      ...pairs.map((p) => ({ id: p.right_id, text: p.right })),
      ...(m.distractors ?? []).map((text, i) => ({ id: m.distractor_ids?.[i] ?? `d${i}`, text })),
    ].sort(byId);
  }
  if (v.type === "fill_blank") {
    const f = raw as unknown as FillBlankData;
    data.text = f.text ?? "";
    data.blank_count = (f.blanks ?? []).length;
  }
  if (v.type === "ordering") data.items = [...((raw as unknown as OrderingData).items ?? [])].sort(byId);
  const out: StudentQuestionOut = {
    id: q.id, type: v.type, language: v.language, stem: v.stem, image_url: v.image?.url ?? null,
    points: v.default_points, data, passage: null,
  };
  return out as unknown as StudentQuestion;
}
