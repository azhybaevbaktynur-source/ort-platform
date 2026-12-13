"use client";

// Redesign S1 (UI_CONTRACT §4, §6; docs/designs/student-khan-layout.md §8.5): `/courses/{exam}/review` is the exam's
// Повторение tab: the flagged questions and the mistakes over the exam (`ExamReview`; formerly the `#review` block of
// Прогресс). Anywhere else (a course that is not an exam, staff) it leads to the course's Повторение (`/saved`, the
// query kept).
import React from "react";
import { useCourse } from "@/components/lms/CourseContext";
import { ExamReview } from "@/components/lms/exam/ExamReview";
import { useExamSpaceContext } from "@/components/lms/exam/ExamSpaceContext";
import { ToCourseTab } from "@/components/lms/course/ToCourseTab";

export default function ExamReviewRoute() {
  const { course } = useCourse();
  const space = useExamSpaceContext();
  if (space) return <ExamReview />;
  return <ToCourseTab courseId={course.id} path="/saved" />;
}
