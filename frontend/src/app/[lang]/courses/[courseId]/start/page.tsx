"use client";

// Diagnostic onboarding D5a (DIAGNOSTIC_ONBOARDING_DESIGN C.6): `/courses/{exam}/start`, the exam date, weekly hours and
// the diagnostic of an exam course for its student; anyone else (staff, a course that is not an exam) goes to the course.
import React from "react";
import { useCourse } from "@/components/lms/CourseContext";
import { isExamPrepCourse } from "@/components/lms/exam/ExamSpaceContext";
import { ToCourseTab } from "@/components/lms/course/ToCourseTab";
import { OnboardingView } from "@/components/lms/plan/OnboardingView";

export default function PlanStartRoute() {
  const { course } = useCourse();
  if (isExamPrepCourse(course) && course.my_enrollment.role === "student") return <OnboardingView />;
  return <ToCourseTab courseId={course.id} path="" />;
}
