import { lmsFetch } from "./client";
import type { ContentLinks } from "./contentLinks";
import type { LocalizedText } from "./types";

/** The diagnostic go-live gate (DIAGNOSTIC_ONBOARDING_DESIGN C.11): GET /admin/diagnostic-gate and
 *  PUT /admin/diagnostic-gate/{course_id} {owner_phone_ok} (platform admin). One row per exam course (= language). */
export type GateCheckKey = "coverage" | "no_leak" | "videos" | "mock" | "owner_phone";

export interface GateCheck {
  key: GateCheckKey | string;
  ok: boolean;
  counts: Record<string, number>;
}

export interface GateBlock {
  assessment_id: string;
  form: number;
  part: string;
  published: boolean;
  items: number;
  started: number;
  finished: number;
  abandoned: number;
  median_minutes: number | null;
  attempts_counted: number;
}

export interface GateCourse {
  course_id: string;
  title: LocalizedText;
  language: string;
  ready: boolean;
  checks: GateCheck[];
  owner_phone_ok_on: string | null;
  form: number | null;
  funnel: { offered: number; skipped: number };
  blocks: GateBlock[];
  /** C.8: published assessments that show diagnostic items with keys (ids and titles only; the first 20). */
  leaked_assessments: { assessment_id: string; title: LocalizedText; count: number }[];
  /** Audit 2026-12 §1: content links of the lesson courses; a warning row, not a gate check. */
  content_links?: ContentLinks;
}

export interface DiagnosticGate {
  flag: { mode: "off" | "allowlist" | "on" | string; allowlist: number };
  courses: GateCourse[];
}

export const getDiagnosticGate = () => lmsFetch<DiagnosticGate>("/admin/diagnostic-gate");
export const setOwnerPhoneOk = (courseId: string, ok: boolean) =>
  lmsFetch<GateCourse>(`/admin/diagnostic-gate/${courseId}`, { method: "PUT", body: { owner_phone_ok: ok } });
