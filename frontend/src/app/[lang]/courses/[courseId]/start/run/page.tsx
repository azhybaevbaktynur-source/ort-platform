"use client";

// Diagnostic onboarding D5a (DIAGNOSTIC_ONBOARDING_DESIGN C.6): `/courses/{exam}/start/run`, the continuous block runner
// of the diagnostic (the exam frame is not drawn here: one task on the screen).
import React from "react";
import { useCourse } from "@/components/lms/CourseContext";
import { isExamPrepCourse } from "@/components/lms/exam/ExamSpaceContext";
import { ToCourseTab } from "@/components/lms/course/ToCourseTab";
import { DiagnosticRunner } from "@/components/lms/plan/DiagnosticRunner";

export default function DiagnosticRunRoute() {
  const { course } = useCourse();
  if (isExamPrepCourse(course) && course.my_enrollment.role === "student") return <DiagnosticRunner />;
  return <ToCourseTab courseId={course.id} path="" />;
}
