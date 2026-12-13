"use client";

// Redesign S1 (UI_CONTRACT §4, §6; docs/designs/student-khan-layout.md §8.5): «Повторение», the exam's own tab
// (`/courses/{exam}/review`). It holds what was the `#review` block of «Прогресс» (exam space E3, B.5, Q9): Отмеченные ·
// Ошибки over all the exam's courses (`ReviewTabs` with the exam scope; `?tab=mistakes`, `?section=` filter).
import React, { Suspense } from "react";
import { useTranslation } from "@/lib/i18n/context";
import { useCourse } from "@/components/lms/CourseContext";
import { ReviewTabs } from "@/components/lms/progress/SavedPage";

function Review() {
  const { t } = useTranslation();
  const { course } = useCourse();
  return (
    <div className="w-full">
      {/* the tab names the page (as on the other tabs); outside the tab stack so it adds no gap */}
      <h1 className="sr-only">{t("exam.tabs.review")}</h1>
      <ReviewTabs courseId={course.id} exam header={null} />
    </div>
  );
}

export function ExamReview() {
  return (
    <Suspense fallback={null}>
      <Review />
    </Suspense>
  );
}
