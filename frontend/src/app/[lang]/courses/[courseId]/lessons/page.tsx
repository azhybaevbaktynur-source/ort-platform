"use client";

// Step 3a S2 (STUDENT_IA_DESIGN §3.2): `/courses/{c}/lessons` is the Уроки tab of the course space: the syllabus
// (`StudentSyllabus`). Redesign S1 (UI_CONTRACT §4): inside an exam space it is the exam's Уроки tab (the plan,
// `ExamPath`; formerly `/path`). One course per exam (docs/designs/one-course-per-exam.md): lessons live in the course
// itself, so anyone else (staff, read-only viewers) is sent to the course's modules.
import React from "react";
import { inCourseSpace } from "@/lib/lms/templates";
import { useCourse } from "@/components/lms/CourseContext";
import { ExamPath } from "@/components/lms/exam/ExamPath";
import { useExamSpaceContext } from "@/components/lms/exam/ExamSpaceContext";
import { StudentSyllabus } from "@/components/lms/modules/StudentSyllabus";
import { ToCourseTab } from "@/components/lms/course/ToCourseTab";

export default function LessonsRoute() {
  const { course } = useCourse();
  const space = useExamSpaceContext();
  if (space) return <ExamPath />;
  return inCourseSpace(course) ? <StudentSyllabus /> : <ToCourseTab courseId={course.id} path="/modules" />;
}
