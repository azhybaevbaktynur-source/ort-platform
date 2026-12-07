"use client";

/*
 * Exam space E2 (docs/phases/EXAM_SPACE_DESIGN.md B.1-B.3, C.3; COURSE_GENERALITY_AUDIT §7): the reads of «Сегодня»
 * (`GET /courses/{exam}/space`) and «Путь» (`GET /courses/{exam}/path`), and the one label helper of the exam's parts.
 *
 * No part list here or anywhere in the frontend: the parts come from the API (`parts[]`, in the server's order) and
 * their names from the dictionaries (`exam.parts.<key>`, the raw key when a dictionary has none). Behind the per-user
 * flag `features.exam_space` of `GET /me/bootstrap`; the routes answer 404 while it is off for the caller.
 */
import { useEffect } from "react";
import { lmsFetch } from "./client";
import type { ItemLinkOut, ModulesStudentOut } from "./modulesTypes";
import { put, revalidate, useCached, type SwrOptions } from "./swr";
import type { LocalizedText } from "./types";

type T = (key: string, params?: Record<string, string | number>) => string;

export type SpaceStepKind = "resume" | "lesson" | "pro" | "mock" | "open_path" | "practice" | "mistakes";

/** One step of «Далее» (`next`) or the free alternative (`free_next`); the frontend builds the link from the ids. */
export interface SpaceStepOut {
  kind: SpaceStepKind;
  course_id: string | null;
  module_id: string | null;
  item_id: string | null;
  link: ItemLinkOut | null;
  is_video: boolean;
  attempt_id: string | null;
  assessment_id: string | null;
  title: LocalizedText | null;
  /** lesson / pro: the module subject; practice: the section key */
  subject: string | null;
  minutes: number | null;
  locked: boolean;
  last_at: string | null;
}

export interface MockCardOut {
  status: "none" | "not_started" | "in_progress" | "done";
  assessment_id: string | null;
  title: LocalizedText | null;
  minutes: number | null;
  items: number | null;
  attempt_id: string | null;
  last: { value: string | number | null; at: string | null } | null;
  locked: boolean;
  available: boolean;
}

export interface SpacePartOut {
  key: string;
  /** correct and partial answers over graded ones in the last 90 days; `rated` = enough answers to show a number */
  accuracy: { graded: number; correct: number; value: number | null; rated: boolean };
  lessons: { done: number; total: number };
}

export interface ForecastOut {
  low: number;
  high: number;
  based_on: number;
  newest_at: string;
}

export interface ExamSpaceOut {
  exam_course_id: string;
  next: SpaceStepOut;
  free_next: SpaceStepOut | null;
  mock: MockCardOut;
  parts: SpacePartOut[];
  forecast: ForecastOut | null;
  forecast_stale: boolean;
}

/** One lesson course of «Путь»: step 1's student plan for the caller's own enrolment, plus the block header. */
export interface PathCourseOut extends ModulesStudentOut {
  id: string;
  title: LocalizedText;
  default_language: "en" | "ky" | "ru";
  /** a Pro module is locked for the caller here */
  pro: boolean;
  /** Student view (Q7): the course by title only */
  listing: boolean;
}

export interface PathOut {
  courses: PathCourseOut[];
}

/** The fewest graded answers that give a part a number (`progress.service.SECTION_MIN_GRADED`, the server's rule). */
export const PART_RATED_MIN = 10;

const enc = encodeURIComponent;
export const getExamSpace = (examId: string) => lmsFetch<ExamSpaceOut>(`/courses/${enc(examId)}/space`);
export const getExamPath = (examId: string) => lmsFetch<PathOut>(`/courses/${enc(examId)}/path`);

const SPACE_CACHE: SwrOptions = { ttl: 15_000, storage: "session" };
const spaceKey = (id: string) => `exam-space:${id}`;
const pathKey = (id: string) => `exam-path:${id}`;

/** A page that draws it: the cached answer at once, asked again on every mount (a finished lesson changes it). */
function usePageRead<V>(key: string | null, fetcher: () => Promise<V>) {
  const state = useCached<V>(key, fetcher, SPACE_CACHE);
  useEffect(() => {
    if (!key) return;
    revalidate(key, fetcher, SPACE_CACHE).catch(() => { /* `useCached` reports a missing answer */ });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return state;
}

export function useExamSpace(examId: string | null) {
  return usePageRead<ExamSpaceOut>(examId ? spaceKey(examId) : null, () => getExamSpace(examId ?? ""));
}

export function useExamPath(examId: string | null) {
  return usePageRead<PathOut>(examId ? pathKey(examId) : null, () => getExamPath(examId ?? ""));
}

/** A local change of «Путь» (a lesson fact recorded from the list): every reader sees it, no request. */
export function putExamPath(examId: string, data: PathOut): void {
  put(pathKey(examId), data, SPACE_CACHE);
}

/** The name of an exam part: `exam.parts.<key>` of the dictionaries, else the key itself (a part the UI does not
 * know yet still shows). The only place that turns a part key into words. */
export function partLabel(key: string, t: T): string {
  const k = `exam.parts.${key}`;
  const s = t(k);
  return s && s !== k ? s : key;
}
