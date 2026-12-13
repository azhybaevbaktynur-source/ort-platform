"use client";

// Student UI U7 (docs/archive/2026-11-13_STUDENT_UI_DESIGN.md §3.5): the lesson page of a module item (video player, link or file
// card, mark as done, previous / next).
// Teacher outline 2026-12-13 (owner): teachers and assistants get the lesson editor here (Video / Text / Check of a
// lesson page, `LessonEditor`); read-only viewers keep the student lesson view.
import React from "react";
import { useParams } from "next/navigation";
import { useCourse } from "@/components/lms/CourseContext";
import { LessonEditor } from "@/components/lms/modules/LessonEditor";
import { LessonView } from "@/components/lms/modules/LessonView";
import { isStaffCourse } from "@/lib/lms/types";

export default function LessonPage() {
  const { course } = useCourse();
  const { moduleId, itemId } = useParams<{ moduleId: string; itemId: string }>();
  const role = course.my_enrollment.role;
  const staff = isStaffCourse(course) && (role === "teacher" || role === "assistant") && !course.my_enrollment.read_only;

  if (staff) return <LessonEditor key={`${moduleId}/${itemId}`} moduleId={moduleId} itemId={itemId} />;
  return <LessonView key={`${moduleId}/${itemId}`} moduleId={moduleId} itemId={itemId} />;
}
