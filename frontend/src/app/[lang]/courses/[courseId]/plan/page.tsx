"use client";

// Diagnostic onboarding D5a (DIAGNOSTIC_ONBOARDING_DESIGN C.6): `/courses/{exam}/plan`, the student's study plan.
import React from "react";
import { useCourse } from "@/components/lms/CourseContext";
import { isExamPrepCourse } from "@/components/lms/exam/ExamSpaceContext";
import { ToCourseTab } from "@/components/lms/course/ToCourseTab";
import { PlanResult } from "@/components/lms/plan/PlanResult";

export default function PlanRoute() {
  const { course } = useCourse();
  if (isExamPrepCourse(course) && course.my_enrollment.role === "student") return <PlanResult />;
  return <ToCourseTab courseId={course.id} path="" />;
}
