"use client";

/*
 * G1 (docs/designs/course-generality.md §4.4, §4.5, §7): the course's exam profile, `course.profile` of the API.
 * It replaces every frontend copy of the exam's part and subject lists: the plan chips, the module subject select,
 * the subject marks and the exam space's part names all read it. Null = a teacher course: no parts, no lesson
 * subjects (no chips, no subject select; module rows show their number).
 *
 * Labels are dictionary keys (`label_key`, `short_key`); a key a dictionary does not have shows the raw part or
 * subject key. Icons are names (`toneOfIcon` in components/lms/SubjectBadge.tsx maps a name to its subject circle).
 */
import { useContext } from "react";
import { CourseContext } from "@/components/lms/CourseContext";

type T = (key: string, params?: Record<string, string | number>) => string;

export interface ProfilePartOut {
  key: string;
  /** dictionary key of the full name («Математика I (Сравнение)») */
  label_key: string;
  /** dictionary key of the short name of the exam space («Математика 1») */
  short_key: string;
  icon: string;
}

export interface ProfileSubjectOut {
  key: string;
  label_key: string;
  icon: string;
  /** the parts the subject's lessons count for (none for the neutral subject) */
  parts: string[];
}

export interface ExamProfileOut {
  key: string;
  /** in the exam's order */
  parts: ProfilePartOut[];
  /** every subject a module may store, in chip order; the neutral one included */
  subjects: ProfileSubjectOut[];
  /** intro / strategy lessons: no chip, counts for no part */
  neutral_subject: string | null;
  /** ORT subject tests S2: the mock's name key («Предметный тест»); null / absent = `exam.mock.title` */
  mock_label_key?: string | null;
}

/** ORT subject tests §3.6: the dictionary key of the mock's name (the profile's own, else «Пробный тест»). */
export function mockTitleKey(profile: ExamProfileOut | null | undefined): string {
  return profile?.mock_label_key || "exam.mock.title";
}

/** The profile of the course in context (null outside a course page or for a teacher course). */
export function useProfile(): ExamProfileOut | null {
  return useContext(CourseContext)?.course.profile ?? null;
}

function label(t: T, key: string | undefined, fallback: string): string {
  if (!key) return fallback;
  const s = t(key);
  return s && s !== key ? s : fallback;
}

export function profileSubject(profile: ExamProfileOut | null | undefined, key: string | null | undefined): ProfileSubjectOut | null {
  return (key && profile?.subjects.find((s) => s.key === key)) || null;
}

export function profilePart(profile: ExamProfileOut | null | undefined, key: string | null | undefined): ProfilePartOut | null {
  return (key && profile?.parts.find((p) => p.key === key)) || null;
}

/** The subjects with a chip, in chip order (all but the neutral one). */
export function chipSubjects(profile: ExamProfileOut | null | undefined): string[] {
  return (profile?.subjects ?? []).filter((s) => s.key !== profile?.neutral_subject).map((s) => s.key);
}

/** A subject's name (its dictionary label, else the key). */
export function subjectLabel(t: T, profile: ExamProfileOut | null | undefined, key: string): string {
  return label(t, profileSubject(profile, key)?.label_key, key);
}

/** The short name of an exam part (`short_key`, else the key itself: a part the dictionaries lack still shows). The
 * only place that turns a part key into words on the exam space. */
export function partLabel(t: T, profile: ExamProfileOut | null | undefined, key: string): string {
  return label(t, profilePart(profile, key)?.short_key, key);
}

/** The icon name of a module subject (null without a profile entry: the caller's neutral mark). */
export function subjectIcon(profile: ExamProfileOut | null | undefined, key: string | null | undefined): string | null {
  return profileSubject(profile, key)?.icon ?? null;
}
