"use client";

// Phase 6b S5c: shared pieces of the staff course screens on the design system (badges, crumbs). R5: the course bar
// is gone (the course is named in `CourseSidebar`).
import React from "react";
import { EyeOff, Lock } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { templateTitle, templateUi } from "@/lib/lms/templates";
import type { CourseOut } from "@/lib/lms/types";
import { Badge, type BadgeTone, type Breadcrumb } from "@/components/ui";

const COURSE_TONE: Record<string, BadgeTone> = { draft: "warning", published: "success", concluded: "neutral" };

export function CourseStatusBadge({ status }: { status: string }) {
  const { t } = useTranslation();
  return <Badge tone={COURSE_TONE[status] ?? "neutral"}>{t(`courses.status.${status}`)}</Badge>;
}

const ASSESSMENT_TONE: Record<string, BadgeTone> = { draft: "neutral", published: "success" };

export function AssessmentStatusBadge({ status }: { status: string }) {
  const { t } = useTranslation();
  return <Badge tone={ASSESSMENT_TONE[status] ?? "neutral"}>{t(`assessments.status.${status}`)}</Badge>;
}

/** "Fixed by the template" badge of a locked course template (ORT), so staff do not look for missing buttons. */
export function TemplateLockBadge({ course }: { course: Pick<CourseOut, "template"> }) {
  const { t } = useTranslation();
  const ui = templateUi(course);
  if (!ui.locked || !ui.key) return null;
  const name = templateTitle(t, ui.key);
  return (
    <Badge tone="neutral" icon={<Lock aria-hidden="true" />} title={t("templates.lockedHint")}>
      {t("teaching.templateBadge", { name })}
    </Badge>
  );
}

/**
 * FB8-5 S1 (STAFF_UX_AUDIT §2, D-FB8-5-2): "Hidden" on the page header of a course area students do not see yet
 * (Announcements, Files, Practice with nothing published), for staff only; `hidden` is the area's `features` flag
 * negated. The tooltip says why.
 */
export function HiddenAreaBadge({ course, area }: { course: CourseOut; area: "announcements" | "files" | "practice" }) {
  const { t } = useTranslation();
  const role = course.my_enrollment.role;
  if ((role !== "teacher" && role !== "assistant") || course.my_enrollment.read_only) return null;
  if (!course.features || course.features[area]) return null;
  return (
    <Badge tone="neutral" icon={<EyeOff aria-hidden="true" />} title={t("courseNav.hiddenFromStudents")}>{t("ui.hidden")}</Badge>
  );
}

/** Breadcrumbs of a page under a course tab: the tab root, then the given crumbs (the last one is the current page).
 * Phase 8c S1 (§4.2): the Tests list is gone, so "assessments" pages (quiz builder, ORT builder, results) start with
 * the Assignments crumb. */
export function useTabCrumbs(tab: "assessments" | "bank" | "people" | "grades", rest: Breadcrumb[], courseId: string): Breadcrumb[] {
  const { lang, t } = useTranslation();
  const labels = { assessments: t("assignments.tab"), bank: t("bank.tab"), people: t("courses.people.tab"), grades: t("gradebook.tab") };
  const path = tab === "assessments" ? "assignments" : tab;
  return [{ label: labels[tab], href: `/${lang}/courses/${courseId}/${path}` }, ...rest];
}

/** Count line of a cursor-paginated list: "Found: N" when complete, "Shown: N" while more pages exist. */
export function useListCount() {
  const { t } = useTranslation();
  return (n: number, hasMore: boolean) => (hasMore ? t("teaching.shown", { n }) : t("ui.table.count", { count: n }));
}
