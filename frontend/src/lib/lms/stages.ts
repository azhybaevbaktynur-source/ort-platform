// STUDENT_STEP1 S5: staff client for course stages and the lesson-plan fields (subject, stage, lesson part).
import { useCallback } from "react";
import { useTranslation } from "@/lib/i18n/context";
import { lmsFetch } from "./client";
import type { CourseOut, LocalizedText } from "./types";
import type { ItemStaffOut, ModuleStaffOut } from "./modulesTypes";

/** G1: a subject key of the course's exam profile (`course.profile.subjects`, lib/lms/profile.ts). */
export type Subject = string;

export interface StageOut {
  id: string;
  position: number;
  title: LocalizedText;
  modules_count: number;
}

/** Fields S1 adds to the staff module / item payloads (absent on an older backend). */
/** D1: a topic link with its role (`primary` = the module teaches it, `secondary` = uses it). */
export type TopicLink = { topic_id: string; role: "primary" | "secondary" | string };
export type ModulePlanFields = { subject?: Subject | null; stage_id?: string | null; topic_ids?: string[]; topics?: TopicLink[] };
export type ItemLessonFields = { lesson_item_id?: string | null };

/**
 * G0/G1 (COURSE_GENERALITY_AUDIT §4.2, §6): module subjects exist only in a course with an exam profile
 * (`course.profile`: an exam-prep template course, or a lesson course linked to an exam). The server's rule is
 * `taxonomy.profile_for`; it refuses a subject elsewhere with 422 `subject_not_available`.
 */
export function courseHasSubjects(course: Pick<CourseOut, "profile">): boolean {
  return !!course.profile && course.profile.subjects.length > 0;
}

export const modulePlan = (m: ModuleStaffOut): ModulePlanFields => m as ModuleStaffOut & ModulePlanFields;
export const itemLesson = (i: ItemStaffOut): ItemLessonFields => i as ItemStaffOut & ItemLessonFields;

const e = encodeURIComponent;
const base = (c: string) => `/courses/${e(c)}/stages`;

export const listStages = (courseId: string) =>
  lmsFetch<{ stages: StageOut[] }>(base(courseId)).then((r) => r.stages);
export const createStage = (courseId: string, title: LocalizedText) =>
  lmsFetch<StageOut>(base(courseId), { method: "POST", body: { title } });
export const renameStage = (courseId: string, stageId: string, title: LocalizedText) =>
  lmsFetch<StageOut>(`${base(courseId)}/${e(stageId)}`, { method: "PATCH", body: { title } });
export const reorderStages = (courseId: string, ids: string[]) =>
  lmsFetch<void>(`${base(courseId)}/order`, { method: "PUT", body: { ids } });
export const deleteStage = (courseId: string, stageId: string) =>
  lmsFetch<void>(`${base(courseId)}/${e(stageId)}`, { method: "DELETE" });

/** Error text for the lesson_* and stage codes; anything else goes to `fallback`. */
export function useLessonErrorText(fallback: (error: unknown) => string) {
  const { t } = useTranslation();
  return useCallback((error: unknown): string => {
    const err = error as { code?: string; details?: { reason?: string } } | null;
    if (err?.code === "lesson_linked") return t("modules.errors.lesson_linked");
    if (err?.code === "lesson_link_invalid") {
      const reason = err.details?.reason;
      return reason ? t(`modules.errors.lesson_link_invalid.${reason}`) : t("modules.errors.lesson_link_invalid.generic");
    }
    if (err?.code === "stage_not_found") return t("modules.errors.stage_not_found");
    if (err?.code === "stage_other_course") return t("modules.errors.stage_other_course");
    if (err?.code === "order_incomplete") return t("modules.errors.order_incomplete");
    if (err?.code === "subject_not_available") return t("modules.errors.subject_not_available");
    if (err?.code === "topic_invalid") return t("modules.errors.topic_invalid");
    return fallback(error);
  }, [t, fallback]);
}
