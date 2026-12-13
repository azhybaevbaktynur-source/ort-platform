"use client";

import type React from "react";
import type { Language } from "@/lib/i18n/context";
import { inter } from "@/lib/fonts";
import { cn } from "@/components/ui/utils";
import type { AppHeaderArea, AppHeaderLink } from "@/components/ui/AppHeader";
import type { StudentShellData } from "./useStudentShellData";

/*
 * Student UI U2, step 3a S3 (docs/designs/student-ia.md §2.1), redesign slice 3 (docs/designs/student-khan-layout.md
 * §2.1, owner Q1 2026-12-13): the global frame of people who learn (and of the test student in Student view). The
 * frame is about the person; a course space (`CourseFrame`, `ExamFrame`) is about one course, so no global link carries
 * a course id. Since slice 3 the frame is one top bar (`StudentTopBar`) at every width: the 264 px sidebar and the phone
 * bottom bar Главная · Продолжить · Каталог · Ещё are gone; inside an exam course the phone gets the course's own
 * bottom icon row (`ExamTabBar`). `LmsShell` keeps one tree for both frames; only the player is full-screen. Inter
 * applies inside `STUDENT_FRAME` only.
 */

/** Classes of the frame's root: Inter (scoped here), the «Ледник» palette (`.student-theme` re-points the `navy`
 * colours, page background `bg-page` #f3fcff). Put it after `bg-slate-50` in `cn()` so the background wins.
 * `--bar-h` is the sticky top bar's height (48 / 56 / 64 px): sticky parts of a page add it to their `top`
 * (`top-[calc(var(--bar-h,0px)+2rem)]`), so the same page sits right under the staff header too (0 there). */
export const STUDENT_FRAME = cn(inter.variable, "student-theme bg-page font-sans [--bar-h:48px] sm:[--bar-h:56px] lg:[--bar-h:64px]");
/** Classes of <main> in the student frame: content up to 1200 px (the course's phone tab row adds its own space). */
export const STUDENT_MAIN = "mx-auto w-full max-w-[1200px] px-4 pb-8 pt-4 sm:px-6 sm:pt-6 lg:px-8 lg:pt-8";

export interface StudentShellProps {
  data: StudentShellData;
  /** Path without the language prefix. */
  rest: string;
  user: { name: string; email: string };
  /** Areas other than Learning the person has (Teaching, Organization, Platform, Parent). */
  otherAreas: AppHeaderArea[];
  accountLinks: (AppHeaderLink & { icon?: React.ReactNode })[];
  onLanguageChange: (lang: Language) => void;
  onLogout: () => void;
  /** The student-view test student: no «Обзор», search, Pro or install. */
  testStudent: boolean;
}

export { StudentTopBar } from "./StudentTopBar";
