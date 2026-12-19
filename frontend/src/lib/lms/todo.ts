// Phase 8c S1 (PHASE_8C_DESIGN §3.5, §7): the teacher Course page's "To grade" list (`course/ToGrade.tsx`).
import { lmsFetch } from "./client";
import type { Lang, LocalizedText, TodoOut } from "./types";

/** Teachers and assistants: assignments waiting for grading (oldest first, at most 10), drafts (at most 10), the
 * unpublished module count, active students and (teachers only) the join code. */
export const getTodo = (courseId: string, opts: { signal?: AbortSignal } = {}) =>
  lmsFetch<TodoOut>(`/courses/${encodeURIComponent(courseId)}/todo`, { signal: opts.signal });

// --- Staff redesign R5 begin --- (staff-ui-redesign.md §6: the teacher's «На проверке» page, `GET /me/to-grade`)
export interface MyToGradeItem {
  course_id: string;
  course_title: LocalizedText;
  course_default_language: Lang;
  assignment_id: string;
  title: LocalizedText;
  kind: "none" | "text" | "file" | "quiz";
  assessment_id: string | null;
  needs_grading: number;
  oldest_submitted_at: string | null;
}

export interface MyToGradeOut {
  items: MyToGradeItem[];
  next_cursor: string | null;
  /** Hand-ins waiting in all the caller's courses (the side menu count). */
  total: number;
}

/** Work waiting for grading in every course the caller teaches (teacher or assistant), oldest first. */
export const getMyToGrade = (opts: { cursor?: string | null; limit?: number; signal?: AbortSignal } = {}) =>
  lmsFetch<MyToGradeOut>("/me/to-grade", { params: { cursor: opts.cursor || undefined, limit: opts.limit }, signal: opts.signal });
// --- Staff redesign R5 end ---
