"use client";

// Exam space E2 (docs/phases/EXAM_SPACE_DESIGN.md B.1 URLs, B.3): `/courses/{exam}/path` is «Путь» inside the exam
// space; anywhere else (the flag off, a course that is not an exam, staff) it leads to the course's Уроки.
import React from "react";
import { useCourse } from "@/components/lms/CourseContext";
import { ExamPath } from "@/components/lms/exam/ExamPath";
import { useExamSpaceContext } from "@/components/lms/exam/ExamSpaceContext";
import { ToCourseTab } from "@/components/lms/course/ToCourseTab";

export default function ExamPathRoute() {
  const { course } = useCourse();
  const space = useExamSpaceContext();
  if (space && !space.lessonCourseId) return <ExamPath />;
  return <ToCourseTab courseId={course.id} path="/lessons" />;
}
