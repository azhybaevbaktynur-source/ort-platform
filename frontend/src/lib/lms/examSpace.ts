"use client";

/*
 * Exam space E2 (docs/designs/exam-space.md B.1-B.3, C.3; COURSE_GENERALITY_AUDIT §7): the reads of «Сегодня»
 * (`GET /courses/{exam}/space`) and «Уроки» (`GET /courses/{exam}/path`).
 *
 * No part list here or anywhere in the frontend: the parts come from the API (`parts[]`, in the server's order) and
 * their names from the exam's profile (G1: `partLabel` in lib/lms/profile.ts; the raw key when a dictionary has none). The exam space
 * flag was removed (one course per exam): the routes answer every reader of the exam.
 */
import { useEffect } from "react";
import { lmsFetch, onLmsWrite } from "./client";
import type { ExamGoalOut, ScorePoint } from "./examPrep";
import type { ItemLinkOut, ItemRefOut, ModuleStudentOut, ModulesStudentOut } from "./modulesTypes";
import { peekBootstrap } from "./bootstrap";
import { cached, peek, put, revalidate, useCached, type SwrOptions } from "./swr";
import type { LocalizedText } from "./types";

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
  /** D5 polish: `next` from a module of the study plan (absent otherwise): why «Далее» names it */
  plan?: SpaceStepPlanOut;
}

export interface SpaceStepPlanOut {
  mark: "start_here" | "normal" | "review_first" | "known" | "optional";
  module_title: LocalizedText | null;
  /** the weak topics behind the mark (at most 3), titles to pick the reader's language from */
  weak_topics: LocalizedText[];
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
  /** D4: present only with the diagnostic flag on for the caller and a built study plan */
  plan?: SpacePlanOut;
}

/** D4: the study plan on «Сегодня» (the nudge while diagnostic blocks remain; a skipped diagnostic keeps it). */
export interface SpacePlanOut {
  state: "none" | "skipped" | "partial" | "done";
  nudge: boolean;
  next_part: string | null;
  remaining_blocks: number;
  remaining_minutes: number | null;
}

export type PlanMark = "start_here" | "normal" | "review_first" | "known" | "optional";

/** D4: a module of «Уроки» with its mark in the caller's study plan (absent without a plan). */
export interface PathModuleOut extends ModuleStudentOut {
  plan?: { mark: PlanMark; reason: Record<string, unknown> };
}

/** One lesson course of «Уроки»: step 1's student plan for the caller's own enrolment, plus the block header. */
export interface PathCourseOut extends ModulesStudentOut {
  id: string;
  title: LocalizedText;
  default_language: "en" | "ky" | "ru";
  /** a Pro module is locked for the caller here */
  pro: boolean;
  /** Student view (Q7): the course by title only */
  listing: boolean;
  /** D4: inside a stage in plan order when the caller has a plan */
  modules: PathModuleOut[];
  /** Redesign S4 (§7 Q5): the lesson «Далее» highlights (Сегодня's rule, never locked); absent on an older backend */
  next?: ItemRefOut | null;
}

export interface PathOut {
  courses: PathCourseOut[];
}

// --- Exam space E3 begin --- (B.5, Q4, Q5, Q9: «Прогресс», `GET /courses/{exam}/progress`)
export interface MockSectionOut { attempt_id: string; at: string | null; value: string | number | null }
/** A topic of the part (rated from 5 graded answers; `accuracy` 0..1). */
export interface PartTopicOut { topic: string; topic_id: string | null; correct: number; graded: number; accuracy: number | null; rated: boolean }
export interface ProgressPartOut extends SpacePartOut {
  /** the part's value in the newest usable full mocks, oldest first */
  mocks: MockSectionOut[];
  /** rated first (weakest first), then the rest */
  topics: PartTopicOut[];
  /** the practice set «Тренировать» opens, or null */
  practice_assessment_id: string | null;
  /** open mistakes of questions of this part's section (what «Повторить ошибки» lists) */
  open_mistakes: number;
}
/** The forecast's own parameters, for the help text (no copies in the frontend). */
export interface ForecastRulesOut { window_days: number; max_mocks: number; single_half_width: number; min_half_width: number }
export interface ExamProgressOut {
  exam_course_id: string;
  parts: ProgressPartOut[];
  forecast: ForecastOut | null;
  forecast_stale: boolean;
  forecast_rules: ForecastRulesOut;
  history: ScorePoint[];
  goal: ExamGoalOut;
  open_mistakes: number;
}
// --- Exam space E3 end ---

/** The fewest graded answers that give a part a number (`progress.service.SECTION_MIN_GRADED`, the server's rule). */
export const PART_RATED_MIN = 10;

/** The link of a step, built from its ids (`SpaceStepOut` doc); «Сегодня» and the hub (E4). */
export function examStepHref(step: SpaceStepOut, lang: string, examId: string): string | null {
  const c = step.course_id ? `/${lang}/courses/${step.course_id}` : null;
  switch (step.kind) {
    case "resume":
      return c && step.attempt_id ? `${c}/attempts/${step.attempt_id}` : null;
    case "lesson":
    case "pro":
      return c && step.module_id && step.item_id ? `${c}/modules/${step.module_id}/items/${step.item_id}` : null;
    case "mock":
    case "practice":
      return c && step.assessment_id ? `${c}/assessments/${step.assessment_id}` : null;
    case "mistakes":
      return `/${lang}/courses/${examId}/review?tab=mistakes`; // redesign S1: Повторение is its own tab
    case "open_path":
      return `/${lang}/courses/${examId}/lessons`; // redesign S1: Уроки (formerly «Путь», `/path`)
  }
}

const enc = encodeURIComponent;
export const getExamSpace = (examId: string) => lmsFetch<ExamSpaceOut>(`/courses/${enc(examId)}/space`);
export const getExamPath = (examId: string) => lmsFetch<PathOut>(`/courses/${enc(examId)}/path`);
/** `lang`: the reader's language for the topic titles (G2). */
export const getExamProgress = (examId: string, lang?: string) =>
  lmsFetch<ExamProgressOut>(`/courses/${enc(examId)}/progress`, { params: { lang } });

const SPACE_CACHE: SwrOptions = { ttl: 15_000, storage: "session" };
const spaceKey = (id: string) => `exam-space:${id}`;
const pathKey = (id: string) => `exam-path:${id}`;
const progressKey = (id: string, lang: string) => `exam-progress:${id}:${lang}`;

/*
 * perf 2026-12-13: a page asks again on mount only when its cached answer may be out of date. Stale (older than the
 * 15 s TTL, or from an earlier page load) -> `useCached` asks. Fresh -> asked again only when a write reached the
 * server after that answer's request started (a finished lesson, a submitted attempt, a plan change: every such change
 * goes through `lmsFetch`), so switching between the tabs reuses the answer and a lesson finished elsewhere still shows.
 * `readAt`: when each key's answer was asked (or put locally); a handful of keys, one per exam tab.
 */
let lastWriteAt = 0;
const readAt = new Map<string, number>();
onLmsWrite(() => { lastWriteAt = Date.now(); });

function timed<V>(key: string, fetcher: () => Promise<V>): () => Promise<V> {
  return () => {
    readAt.set(key, Date.now());
    return fetcher();
  };
}

/** A page that draws it: the cached answer at once; asked again on mount when stale or older than the last write. */
function usePageRead<V>(key: string | null, fetcher: () => Promise<V>) {
  const read = key ? timed(key, fetcher) : fetcher;
  const state = useCached<V>(key, read, SPACE_CACHE);
  useEffect(() => {
    if (!key || !peek(key)) return; // missing: `useCached` asks (a stale one too; both share one request)
    const at = readAt.get(key);
    if (at === undefined || at > lastWriteAt) return;
    revalidate(key, read, SPACE_CACHE).catch(() => { /* `useCached` reports a missing answer */ });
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

export function useExamProgress(examId: string | null, lang: string) {
  return usePageRead<ExamProgressOut>(examId ? progressKey(examId, lang) : null, () => getExamProgress(examId ?? "", lang));
}

/**
 * perf 2026-12-13 (no waterfall): «Сегодня» (`/courses/{id}`) and «Уроки» (`/courses/{id}/lessons`) of an exam course start
 * their read together with the course read, from the course id in the URL, instead of after the course arrives. Only
 * on a cold page (the course not cached: a cached course draws the page, which asks at once) and only when the course
 * may be an exam of the caller: the cached bootstrap lists it among the caller's exams, or no bootstrap is known yet
 * (a new tab). A course that is not an exam answers 404 (403 when not a member): nothing is stored, nothing is shown,
 * and no page reads that key; the server still decides every read.
 */
export function prefetchExamPage(courseId: string, pathname: string, lang: string): void {
  const base = `/${lang}/courses/${courseId}`;
  const path = pathname.replace(/\/+$/, "");
  const key = path === base ? spaceKey(courseId) : path === `${base}/lessons` ? pathKey(courseId) : null;
  if (!key || peek(`course:${courseId}`) || peek(key)) return;
  const boot = peekBootstrap();
  if (boot && !(boot.student?.exams ?? []).some((e) => e.id === courseId)) return;
  const fetcher = key === spaceKey(courseId) ? () => getExamSpace(courseId) : () => getExamPath(courseId);
  cached<unknown>(key, timed<unknown>(key, fetcher), SPACE_CACHE).catch(() => { /* not an exam course (or refused): silent */ });
}

/** Redesign S4: the cached «Уроки» answer, if any (the lesson page's course menu reads the plan marks from it). */
export function peekExamPath(examId: string): PathOut | null {
  return peek<PathOut>(pathKey(examId))?.value ?? null;
}

/** A local change of «Уроки» (a lesson fact recorded from the list): every reader sees it, no request. */
export function putExamPath(examId: string, data: PathOut): void {
  readAt.set(pathKey(examId), Date.now());
  put(pathKey(examId), data, SPACE_CACHE);
}
