"use client";

// Redesign S1 (UI_CONTRACT §4, docs/designs/student-khan-layout.md §5.1): the old address of the exam's lessons tab.
// `/courses/{c}/path` leads to Уроки (`/lessons`, the query kept: `?subject=`); inside an exam space the course layout
// sends it there before this page draws.
import React from "react";
import { useCourse } from "@/components/lms/CourseContext";
import { ToCourseTab } from "@/components/lms/course/ToCourseTab";

export default function ExamPathRoute() {
  const { course } = useCourse();
  return <ToCourseTab courseId={course.id} path="/lessons" />;
}
