// A module as the student names it (owner 2026-12-18): «Математика · модуль 3», the number inside its subject as the
// grouped «Уроки» list shows it (`moduleRefs`); without a subject «Модуль 3». Never the course-wide position.
import { subjectLabel, type ExamProfileOut } from "@/lib/lms/profile";
import type { ModuleRef } from "./grid";

type T = (key: string, vars?: Record<string, string | number>) => string;

export function moduleRefLabel(t: T, profile: ExamProfileOut | null | undefined, ref: ModuleRef): string {
  return ref.subject
    ? t("exam.grid.moduleIn", { subject: subjectLabel(t, profile, ref.subject), n: ref.n })
    : t("modules.lesson.moduleEyebrow", { n: ref.n });
}
