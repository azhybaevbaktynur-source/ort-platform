"use client";

// Exam space E2 (docs/designs/exam-space.md B.1, C.3): whether a student's course page is part of an exam space.
// An exam-prep course is one (one course per exam, docs/designs/one-course-per-exam.md: its lessons live in it).
// Everything else: null (the course space, `CourseFrame`). The server decides every read; this only picks the frame
// and the redirects.
import { createContext, useContext } from "react";
import { templateUi } from "@/lib/lms/templates";
import type { CourseOut } from "@/lib/lms/types";
import { hiddenExamTabs, type ExamTabKey } from "@/lib/lms/examTabs";
import type { ExamFrameExam } from "./ExamFrame";

export interface ExamSpaceValue {
  exam: ExamFrameExam;
  /** ORT subject tests Owner Q4: tabs this exam leaves out (a subject test course without lessons) */
  hiddenTabs?: readonly ExamTabKey[];
}

export const ExamSpaceContext = createContext<ExamSpaceValue | null>(null);

export function useExamSpaceContext(): ExamSpaceValue | null {
  return useContext(ExamSpaceContext);
}

export function isExamPrepCourse(course: Pick<CourseOut, "template">): boolean {
  return templateUi(course).studentLayout === "exam_prep";
}

/** The exam space of a student's course page: an exam-prep course, else null. */
export function examSpaceFor(course: CourseOut): ExamSpaceValue | null {
  if (!isExamPrepCourse(course)) return null;
  const subjectCourse = templateUi(course).subjectKey !== null;
  // features unknown (older backend): the lessons are assumed, the five tabs stay
  const hasLessons = course.features ? !!course.features.modules : true;
  return {
    exam: { id: course.id, title: course.title, default_language: course.default_language, exam_family: course.exam_family, subject_course: subjectCourse },
    hiddenTabs: hiddenExamTabs({ subjectCourse, hasLessons }),
  };
}
