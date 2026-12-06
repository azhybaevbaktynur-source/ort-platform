// Student step 1 S4 (docs/phases/STUDENT_STEP1_DESIGN.md §5.1): the inline check of a lesson page. Only these three
// routes are used; the question comes without its key, the key and the explanation only with the answer's verdict.
import { lmsFetch } from "./client";
import type { InlineAnswerOut, InlineStateOut } from "./inlineTypes";
import type { Lang } from "./types";

const e = encodeURIComponent;

/** Start a new inline attempt or resume the open one (a new one counts against the daily limit: 429). */
export const startInline = (courseId: string, assessmentId: string, language?: Lang) =>
  lmsFetch<InlineStateOut>(`/courses/${e(courseId)}/assessments/${e(assessmentId)}/inline-attempt`, {
    method: "POST", body: language ? { language } : {},
  });

/** The attempt's state after a reload: the current question and the feedback of the answered items. */
export const getInline = (attemptId: string, signal?: AbortSignal) =>
  lmsFetch<InlineStateOut>(`/attempts/${e(attemptId)}/inline`, { signal });

/** Answer one item: the verdict, the key and the explanation; the last answer finalizes (`summary`). */
export const answerInline = (attemptId: string, position: number, response: Record<string, unknown>) =>
  lmsFetch<InlineAnswerOut>(`/attempts/${e(attemptId)}/inline/answer`, {
    method: "POST", body: { position, response, client_ts: Date.now() },
  });
