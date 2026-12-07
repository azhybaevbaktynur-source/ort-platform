"use client";

/*
 * Diagnostic onboarding D5a (docs/phases/DIAGNOSTIC_ONBOARDING_DESIGN.md C.4, C.6): the student's study plan
 * (`GET/PUT /courses/{exam}/plan`), the diagnostic set (`GET /courses/{exam}/plan/diagnostic`, `POST …/start`, `…/skip`)
 * and the staff read of one student's plan (`GET /courses/{c}/people/{u}/plan`).
 *
 * Behind the per-user flag `LMS_DIAGNOSTIC` (allow-list): every route answers 404 while it is off for the caller (and for
 * a course without an exam profile), 403 when the caller is not enrolled. `planOff(error)` says «render nothing new».
 * No part list here: parts come from the API in the server's order; their names from the exam's profile (`partLabel`).
 */
import { lmsFetch, isLmsApiError } from "./client";
import type { AttemptState } from "./attemptTypes";
import { invalidate, put, useCached, type SwrOptions } from "./swr";

export type BlockStatus = "not_started" | "in_progress" | "done";
export type MinutesSource = "estimate" | "measured";
export type DiagnosticState = "none" | "skipped" | "partial" | "done";
export type Band = "unknown" | "weak" | "mixed" | "strong";
export type Lean = "yes" | "no" | null;
export type PlanMark = "start_here" | "review_first" | "normal" | "optional" | "known";

export interface PlanBlockOut {
  part: string;
  assessment_id: string;
  attempt_id: string | null;
  items: number;
  minutes: number | null;
  minutes_source: MinutesSource;
  status: BlockStatus;
  answered: number;
  /** done blocks only (correct + 0.5 × partial) */
  correct: number | null;
}

export interface PlanDiagnosticOut {
  state: DiagnosticState;
  form: number | null;
  blocks: PlanBlockOut[];
  next_part: string | null;
  remaining_minutes: number;
  retake_allowed: boolean;
}

export interface PlanPartOut {
  key: string;
  /** null: no block of this part in the form */
  diag: { correct: number; answered: number; planned: number } | null;
  band: Band;
  lean: Lean;
}

export interface PlanTopicOut {
  topic_id: string;
  part: string;
  title: string;
  band: Band;
  lean: Lean;
  n_answers: number;
  /** evidence answers, capped at 4 */
  dots: number;
}

export interface PlanModuleReason {
  weak?: string[];
  strong?: string[];
  unknown?: string[];
  first_item_id?: string | null;
  paid?: boolean;
}

export interface PlanModuleOut {
  module_id: string;
  course_id: string;
  mark: PlanMark;
  position: number;
  reason: PlanModuleReason;
  overridden: boolean;
}

export interface PlanOut {
  course_id: string;
  diagnostic: PlanDiagnosticOut;
  exam_date: string | null;
  weekly_minutes: number | null;
  weekly_minutes_assumed: boolean;
  weeks_left: number | null;
  focus_mocks: boolean;
  fits: boolean | null;
  needed_minutes: number | null;
  available_minutes: number | null;
  built_at: string | null;
  parts: PlanPartOut[];
  topics: PlanTopicOut[];
  modules: PlanModuleOut[];
  pro_locked_in_plan: number;
}

export interface PlanIn {
  exam_date?: string | null;
  weekly_minutes?: number | null;
  overrides?: { module_id: string; mark: "normal" | "known" }[];
}

export interface DiagnosticBlockOut {
  part: string;
  block_no: number;
  assessment_id: string;
  attempt_id: string | null;
  items: number;
  minutes: number | null;
  minutes_source: MinutesSource;
  status: BlockStatus;
  answered: number | null;
  correct: number | null;
}

export interface DiagnosticSetOut {
  available: boolean;
  state: DiagnosticState;
  form: number | null;
  forms: number;
  blocks: DiagnosticBlockOut[];
  next_part: string | null;
  remaining_blocks: number;
  remaining_minutes: number;
}

export interface DiagnosticStartOut {
  attempt: AttemptState;
  created: boolean;
  form: number;
  part: string;
  block_no: number;
  blocks_total: number;
  items: number;
  minutes: number | null;
  minutes_source: MinutesSource;
  next: DiagnosticBlockOut | null;
  remaining_blocks: number;
  remaining_minutes: number;
}

/** The weekly-hours chips of the onboarding: a range shown as «1–2 ч», the middle stored (minutes per week; the server
 * accepts 30..2400), and «≈ N мин в день» (a week of 7 days, rounded to 5 min). */
export const WEEKLY_HOURS_CHIPS = [
  { key: "h1", minutes: 90 },
  { key: "h3", minutes: 210 },
  { key: "h5", minutes: 360 },
  { key: "h8", minutes: 540 },
] as const;
export const perDayMinutes = (weekly: number) => Math.max(5, Math.round(weekly / 7 / 5) * 5);

const enc = encodeURIComponent;
export const getPlan = (examId: string, lang?: string) =>
  lmsFetch<PlanOut>(`/courses/${enc(examId)}/plan`, { params: { lang } });
export const putPlan = (examId: string, body: PlanIn, lang?: string) =>
  lmsFetch<PlanOut>(`/courses/${enc(examId)}/plan`, { method: "PUT", body, params: { lang } });
export const getDiagnostic = (examId: string) => lmsFetch<DiagnosticSetOut>(`/courses/${enc(examId)}/plan/diagnostic`);
export const startDiagnostic = (examId: string) =>
  lmsFetch<DiagnosticStartOut>(`/courses/${enc(examId)}/plan/diagnostic/start`, { method: "POST" });
export const skipDiagnostic = (examId: string) =>
  lmsFetch<DiagnosticSetOut>(`/courses/${enc(examId)}/plan/diagnostic/skip`, { method: "POST" });
export const getStaffPlan = (courseId: string, userId: string, lang?: string) =>
  lmsFetch<PlanOut>(`/courses/${enc(courseId)}/people/${enc(userId)}/plan`, { params: { lang } });

/** The flag is off for the caller, the course has no plan, or the caller is not its student: nothing new is drawn. */
export function planOff(error: unknown): boolean {
  return isLmsApiError(error) && (error.status === 404 || error.status === 403);
}

const PLAN_CACHE: SwrOptions = { ttl: 15_000, storage: "session" };
const planKey = (id: string, lang: string) => `plan:${id}:${lang}`;

export function usePlan(examId: string | null, lang: string) {
  return useCached<PlanOut>(examId ? planKey(examId, lang) : null, () => getPlan(examId ?? "", lang), PLAN_CACHE);
}

/** A plan the page just received (PUT, skip): every reader sees it at once. */
export function putPlanCache(examId: string, lang: string, plan: PlanOut): void {
  put(planKey(examId, lang), plan, PLAN_CACHE);
}

/** After a block or a skip: the next read asks the server again. */
export function invalidatePlan(examId: string): void {
  invalidate(`plan:${examId}:`);
  // D5b: «Сегодня» (`plan` state, nudge), «Путь» (marks) and «Прогресс» read the plan too
  invalidate(`exam-space:${examId}`);
  invalidate(`exam-path:${examId}`);
  invalidate(`exam-progress:${examId}:`);
}

/** The i18n key of a band, with the lean of a mixed one («скорее знаете» / «скорее нет»). D5b: an unknown band with
 * answers is «пока мало ответов» (never a bare count; «не измерено» only without any answer). */
export function bandKey(band: Band | string, lean: Lean | string | null | undefined, answers?: number): string {
  if (band === "mixed" && lean === "yes") return "plan.band.likelyYes";
  if (band === "mixed" && lean === "no") return "plan.band.likelyNo";
  if (band === "weak" || band === "mixed" || band === "strong") return `plan.band.${band}`;
  return answers && answers > 0 ? "plan.band.fewAnswers" : "plan.band.unknown";
}

/** The onboarding is dismissed for this tab (the student went back to «Сегодня» without choosing). */
const DISMISS_KEY = (examId: string) => `plan-onboarding-later:${examId}`;
export function onboardingDismissed(examId: string): boolean {
  try {
    return window.sessionStorage.getItem(DISMISS_KEY(examId)) === "1";
  } catch {
    return false;
  }
}
export function dismissOnboarding(examId: string): void {
  try {
    window.sessionStorage.setItem(DISMISS_KEY(examId), "1");
  } catch { /* private mode: the redirect may show again */ }
}

/** «Сегодня» sends a new student to the onboarding: a form exists and no block was finished or the diagnostic skipped
 * (an open first block counts as «none»: the onboarding then offers to continue it). */
export function wantsOnboarding(plan: PlanOut | null): boolean {
  const d = plan?.diagnostic;
  return !!d && d.state === "none" && d.form !== null && d.blocks.length > 0;
}

/** D5b: «Сегодня» reads the plan from `GET /space` (`plan`); only a student who joined in the last days and has no built
 * plan yet (`plan` absent: the flag may be off, or nothing built it) asks `GET /plan` once per tab, which builds it. */
export const ONBOARDING_PROBE_DAYS = 14;
const PROBE_KEY = (examId: string) => `plan-probe:${examId}`;
export function probedThisTab(examId: string): boolean {
  try {
    return window.sessionStorage.getItem(PROBE_KEY(examId)) === "1";
  } catch {
    return true; // no storage: never probe (no request on every visit)
  }
}
export function markProbed(examId: string): void {
  try {
    window.sessionStorage.setItem(PROBE_KEY(examId), "1");
  } catch { /* see probedThisTab */ }
}

/** D5b (UX research §5.4): «×» on the «Сегодня» diagnostic nudge hides it for 7 days (this browser). */
export const NUDGE_HIDE_DAYS = 7;
const NUDGE_KEY = (examId: string) => `plan-nudge-hidden:${examId}`;
export function nudgeHidden(examId: string, now = Date.now()): boolean {
  try {
    const until = Number(window.localStorage.getItem(NUDGE_KEY(examId)) ?? "0");
    return Number.isFinite(until) && until > now;
  } catch {
    return false;
  }
}
export function hideNudge(examId: string, now = Date.now()): void {
  try {
    window.localStorage.setItem(NUDGE_KEY(examId), String(now + NUDGE_HIDE_DAYS * 86_400_000));
  } catch { /* private mode: hidden until the page reloads */ }
}
