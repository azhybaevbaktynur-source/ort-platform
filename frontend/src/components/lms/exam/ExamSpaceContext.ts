"use client";

// Exam space E2 (docs/phases/EXAM_SPACE_DESIGN.md B.1, C.3): whether a student's course page is part of an exam space.
// An exam-prep course is one for a student with `features.exam_space`; a linked lesson course is part of its exam's
// space when that student is in the exam (the exam is among the shell's courses). Everything else: null (today's
// course space, `CourseFrame`). The server decides every read; this only picks the frame and the redirects.
import { createContext, useContext } from "react";
import type { HomeCourseOut } from "@/lib/lms/homeTypes";
import { templateUi } from "@/lib/lms/templates";
import type { CourseOut } from "@/lib/lms/types";
import type { StudentShellData } from "@/components/lms/student/useStudentShellData";
import type { ExamFrameExam } from "./ExamFrame";

export interface ExamSpaceValue {
  exam: ExamFrameExam;
  /** the lesson course being viewed inside the exam's space; null on the exam's own pages */
  lessonCourseId: string | null;
}

export const ExamSpaceContext = createContext<ExamSpaceValue | null>(null);

export function useExamSpaceContext(): ExamSpaceValue | null {
  return useContext(ExamSpaceContext);
}

export function isExamPrepCourse(course: Pick<CourseOut, "template">): boolean {
  return templateUi(course).studentLayout === "exam_prep";
}

/** The exam a student's lesson course belongs to (from the shell's courses), or null. */
export function examOfLessonCourse(courses: HomeCourseOut[], examCourseId: string | null | undefined): HomeCourseOut | null {
  if (!examCourseId) return null;
  return courses.find((c) => c.id === examCourseId && c.student_layout === "exam_prep") ?? null;
}

/** `pending`: an exam or a linked lesson course while the shell's bootstrap is not known yet (draw a skeleton, so a
 * flag-on student never sees the old frame first). */
export function examSpaceFor(course: CourseOut, shell: StudentShellData | null): ExamSpaceValue | null | "pending" {
  const exam = isExamPrepCourse(course);
  if (!shell || (!exam && !course.exam_course_id)) return null;
  if (!shell.loaded) return "pending";
  if (!shell.examSpace) return null;
  if (exam) {
    return { exam: { id: course.id, title: course.title, default_language: course.default_language, exam_family: course.exam_family }, lessonCourseId: null };
  }
  const own = examOfLessonCourse(shell.courses, course.exam_course_id);
  return own ? { exam: { id: own.id, title: own.title, default_language: own.default_language, exam_family: own.exam_family }, lessonCourseId: course.id } : null;
}
