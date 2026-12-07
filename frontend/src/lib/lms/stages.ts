// STUDENT_STEP1 S5: staff client for course stages and the lesson-plan fields (subject, stage, lesson part).
import { useCallback } from "react";
import { useTranslation } from "@/lib/i18n/context";
import { lmsFetch } from "./client";
import { templateUi } from "./templates";
import type { CourseOut, LocalizedText } from "./types";
import type { ItemStaffOut, ModuleStaffOut } from "./modulesTypes";

export const SUBJECTS = ["math", "analogies", "reading", "grammar", "general"] as const;
export type Subject = (typeof SUBJECTS)[number];

export interface StageOut {
  id: string;
  position: number;
  title: LocalizedText;
  modules_count: number;
}

/** Fields S1 adds to the staff module / item payloads (absent on an older backend). */
export type ModulePlanFields = { subject?: Subject | null; stage_id?: string | null };
export type ItemLessonFields = { lesson_item_id?: string | null };

/**
 * G0 (COURSE_GENERALITY_AUDIT §4.2, §6): module subjects exist only in a course with an exam profile: an exam-prep
 * template course (ORT) or a lesson course linked to an exam. The server's rule is `modules/plan.subject_profile` (it
 * refuses a subject elsewhere with 422 `subject_not_available`); G1's `course.profile` replaces this check.
 */
export function courseHasSubjects(course: Pick<CourseOut, "template" | "exam_course_id">): boolean {
  return templateUi(course).studentLayout === "exam_prep" || course.exam_course_id != null;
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
    return fallback(error);
  }, [t, fallback]);
}
