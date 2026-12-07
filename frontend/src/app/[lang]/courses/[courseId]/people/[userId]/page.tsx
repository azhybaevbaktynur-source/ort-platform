"use client";

// Diagnostic onboarding D5a (DIAGNOSTIC_ONBOARDING_DESIGN C.6 «Teacher», Q6): `/courses/{c}/people/{user}`, one
// student of an exam course for its staff: the plan summary (`StaffPlanSummary`, hidden when the server answers 404).
// The name comes with the roster link (`?name=`, display only); the server decides every read.
import React from "react";
import { useParams, useSearchParams } from "next/navigation";
import { useTranslation } from "@/lib/i18n/context";
import { isStaffCourse } from "@/lib/lms/types";
import { useCourse } from "@/components/lms/CourseContext";
import { ToCourseTab } from "@/components/lms/course/ToCourseTab";
import { StaffPlanSummary } from "@/components/lms/plan/StaffPlanSummary";
import { PageHeader, STAFF_WIDTH, cn } from "@/components/ui";

export default function CoursePersonPage() {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const params = useParams<{ userId: string }>();
  const search = useSearchParams();
  if (!isStaffCourse(course)) return <ToCourseTab courseId={course.id} path="" query={false} />;
  const name = search.get("name") || t("plan.staff.student");
  return (
    <div className={cn("w-full space-y-section", STAFF_WIDTH.form)}>
      <PageHeader title={name}
        breadcrumbs={[{ label: t("courseNav.students"), href: `/${lang}/courses/${course.id}/people` }, { label: name }]} />
      <StaffPlanSummary courseId={course.id} userId={params.userId} />
    </div>
  );
}
