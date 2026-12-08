"use client";

// Diagnostic onboarding D5a (DIAGNOSTIC_ONBOARDING_DESIGN C.6); Session A3: `/courses/{exam}/start/run` starts (or
// resumes) the next diagnostic block and replaces itself with the one player (`DiagnosticStarter`).
import React from "react";
import { useCourse } from "@/components/lms/CourseContext";
import { isExamPrepCourse } from "@/components/lms/exam/ExamSpaceContext";
import { ToCourseTab } from "@/components/lms/course/ToCourseTab";
import { DiagnosticStarter } from "@/components/lms/plan/DiagnosticStarter";

export default function DiagnosticRunRoute() {
  const { course } = useCourse();
  if (isExamPrepCourse(course) && course.my_enrollment.role === "student") return <DiagnosticStarter />;
  return <ToCourseTab courseId={course.id} path="" />;
}
