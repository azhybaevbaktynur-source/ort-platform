"use client";

// Phase 7a S5: Assignments tab. Staff get the table, students (and read-only org admins) the cards.
// Teacher outline 2026-12-13 (owner): for staff this is its own sidebar link (no tab row under Content any more). The
// locked ORT course calls it «Тесты» and shows its test list (`StaffAssessmentList`: published tests first, drafts,
// lesson checks and the diagnostic behind filter chips); other courses keep the assignment table (hand-ins too).
import React from "react";
import { useCourse } from "@/components/lms/CourseContext";
import { StaffAssessmentList } from "@/components/lms/assessments/StaffAssessmentList";
import { StaffAssignmentList } from "@/components/lms/assignments/StaffAssignmentList";
import { StudentAssignmentList } from "@/components/lms/assignments/StudentAssignmentList";
import { ToCourseTab } from "@/components/lms/course/ToCourseTab"; // step 3a S2
import { inCourseSpace, isLockedOrt } from "@/lib/lms/templates"; // step 3a S2

export default function AssignmentsPage() {
  const { course } = useCourse();
  const role = course.my_enrollment.role;
  if (role === "teacher" || role === "assistant") {
    return isLockedOrt(course) ? <StaffAssessmentList /> : <StaffAssignmentList />;
  }
  // step 3a S2 (§3.7, D4): a student's assignments are the Тесты / Задания tab
  if (inCourseSpace(course)) return <ToCourseTab courseId={course.id} path="/tests" />;
  return <StudentAssignmentList />;
}
