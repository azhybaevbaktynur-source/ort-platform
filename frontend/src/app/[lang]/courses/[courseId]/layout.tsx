"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useParams } from "next/navigation";
import { useStaffDictionary, useTranslation } from "@/lib/i18n/context";
import { getCourse } from "@/lib/lms/courses";
import { pickLocalized } from "@/lib/lms/localized";
import { courseNavRole, hiddenAreaFor } from "@/lib/lms/nav";
import { isStaffCourse, type CourseOut } from "@/lib/lms/types";
import { CourseContext } from "@/components/lms/CourseContext";
import { StatusBadge } from "@/components/lms/course/CourseCard";
import { ErrorMessage } from "@/components/lms/ErrorMessage";
import { StaffCourseBar } from "@/components/lms/course/StaffCourseUi"; // Phase 6b S5c
import { useDeclareArea, useDeclareStudentCourse } from "@/components/lms/LmsShell"; // Phase 6b integration; Student UI U2
import { courseTabs } from "@/lib/lms/courseTabs"; // step 3a S2
import { templateUi } from "@/lib/lms/templates"; // step 3a S2
import { useRememberPlace } from "@/lib/lms/useLastPlace"; // step 3a S2
import { CourseFrame } from "@/components/lms/course/CourseFrame"; // step 3a S2
import { ParentTabContext, type ParentTabDecl } from "@/components/lms/course/ParentTab"; // lesson course requests C3
import { useLessonCourseRows } from "@/components/lms/home/LessonCourses"; // step 3a S2
import { invalidate, put, useCached, type SwrOptions } from "@/lib/lms/swr"; // PERFORMANCE_AUDIT S2
import { useLmsMe } from "@/lib/lms/useLmsMe"; // fix round 1b
import { hidesLearning } from "@/lib/lms/shellKind"; // fix round 1b
import { LinkButton } from "@/components/ui"; // fix round 1b
// --- Phase 8c S1 begin --- (course sidebar, Student view, hidden areas: PHASE_8C_DESIGN §2, §6)
import { CourseSidebar } from "@/components/lms/course/CourseSidebar";
import { AreaUnavailable } from "@/components/lms/course/AreaUnavailable";
// --- Phase 8c S1 end ---
// --- Phase 6 S6b begin --- (student course frame, skeleton)
import { CourseLoadingSkeleton, StudentCourseHeader } from "@/components/lms/home/StudentCourseFrame";
// --- Phase 6 S6b end ---
// --- Exam space E2 begin --- (EXAM_SPACE_DESIGN B.1, C.3: the exam frame and the old addresses of a lesson course)
import { ExamFrame } from "@/components/lms/exam/ExamFrame";
import { ExamSpaceContext, examSpaceFor, type ExamSpaceValue } from "@/components/lms/exam/ExamSpaceContext";
import { examTabs } from "@/lib/lms/examTabs";
import { useStudentShellDataContext } from "@/components/lms/student/StudentShellDataContext";
import { ToCourseTab } from "@/components/lms/course/ToCourseTab";
// --- Exam space E2 end ---

const COURSE_CACHE: SwrOptions = { ttl: 60_000, storage: "session" };

export default function CourseLayout({ children }: { children: React.ReactNode }) {
  const { lang, t } = useTranslation();
  const params = useParams<{ courseId: string }>();
  const pathname = usePathname() || "";
  const courseId = params.courseId;
  // PERFORMANCE_AUDIT S2 (§5.2): the course through the SWR cache, so switching pages inside a course does not ask it
  // again, and a repeat visit draws the frame at once (refreshed in the background once older than a minute)
  const key = `course:${courseId}`;
  const { data, error, refresh: reload } = useCached<CourseOut>(key, () => getCourse(courseId), COURSE_CACHE);
  const course = data;
  const { me } = useLmsMe(); // fix round 1b: people who teach never study a course here
  const teaches = hidesLearning(me);
  const setCourse = useCallback((c: CourseOut) => put(key, c, COURSE_CACHE), [key]);
  // refused or gone now (left, removed, deleted): the cached course must not keep drawing the frame
  const status = (error as { status?: number } | null)?.status;
  useEffect(() => {
    if (status === 403 || status === 404) invalidate(key);
  }, [status, key]);

  // Phase 6b integration: course pages are Teaching for staff and Learning for students (header area switcher).
  // Phase 8c S1 (§2.5): inside a course the Teaching sub-menu is hidden; the sidebar is the course's navigation.
  // Phase 9 UX: the server's staff serializer decides (org admins reading a course of their organization get it too).
  const staffRole = !!course && isStaffCourse(course);
  const staffReady = useStaffDictionary(staffRole); // performance audit S4: the staff part of the dictionary, preloaded
  useDeclareArea(course ? (staffRole ? "teaching" : "learning") : null, { hideSections: true });
  useDeclareStudentCourse(course); // Student UI U2: the student shell's links for this course

  // Phase 11 S3 (invariant 1): the gate refuses the course but never an open attempt; the player needs no course frame
  if ((error as { code?: string } | null)?.code === "consent_required" && /\/attempts\/[^/]+$/.test(pathname)) return <>{children}</>;
  // SF-1 (STUDENT_UI_FIX_PLAN §2.1): the player route has no frame (LmsShell gives it no chrome); its loading and error
  // states get a plain padded column
  const playerPage = /^\/[^/]+\/courses\/[^/]+\/attempts\/[^/]+$/.test(pathname);
  const bare = (node: React.ReactNode) => (playerPage ? <div className="mx-auto w-full max-w-3xl px-4 py-6">{node}</div> : node);

  const missing = (error as { status?: number } | null)?.status === 404;
  if (missing && !course) {
    return bare(
      <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center">
        <h1 className="text-xl font-bold text-slate-900">{t("courses.notFound.title")}</h1>
        <p className="mt-2 text-sm text-slate-600">{t("courses.notFound.body")}</p>
        <div className="mt-5 flex flex-wrap justify-center gap-3 text-sm font-medium">
          {/* step 3a S7 (V1, V5): people who learn go back to the hub (no «Мои курсы» page); «Войти по коду» lives only in
              the catalog, so the second way on is «В каталог» */}
          <Link href={`/${lang}/${teaches ? "courses" : "home"}`} className="rounded-xl bg-brand-600 px-4 py-2 text-white hover:bg-brand-700">{t("courses.home.backToList")}</Link>
          <Link href={`/${lang}/courses/catalog`} className="rounded-xl border border-slate-200 px-4 py-2 text-slate-700 hover:bg-slate-50">{t("courses.notFound.catalog")}</Link>
        </div>
      </div>
    );
  }
  if (error && !course) {
    return bare(
      <div className="space-y-4">
        <ErrorMessage error={error} onRetry={reload} />
        <Link href={`/${lang}/${teaches ? "courses" : "home"}`} className="text-sm font-medium text-brand-700 hover:underline">{t("courses.home.backToList")}</Link>
      </div>
    );
  }
  // --- Phase 6 S6b begin --- (UX S16: skeleton in the page layout instead of a loading line)
  if (!course) return bare(<CourseLoadingSkeleton />);
  // --- Phase 6 S6b end ---

  const base = `/${lang}/courses/${course.id}`;
  const ctx = { course, reload, setCourse };
  const role = course.my_enrollment.role;
  const staff = isStaffCourse(course);
  // --- Phase 8b S5: an exam template's sandbox (template preview result pages) has no course frame: its course
  // pages are not part of the product (every course-level write answers 409 `sandbox_course`); the page's own
  // "Back" link (`?return=`) leads to the constructor ---
  if (staff && course.sandbox_for_template_id) {
    return <CourseContext.Provider value={ctx}>{children}</CourseContext.Provider>;
  }
  // SF-1: the player has no course frame for anyone (it is a full-screen overlay)
  if (playerPage) return <CourseContext.Provider value={ctx}>{children}</CourseContext.Provider>;
  // Fix round 1b (owner decision 2026-11-12: teachers and students are separate accounts): a person who teaches opening a
  // course they are enrolled in as a student (a leftover enrolment) gets a plain page in the app frame, never the student
  // course; their own courses open as staff (Student view shows them as a student). Read-only viewers without an
  // enrolment (an org or platform admin reading a course) keep the read-only course view, in the app frame too
  if (teaches && !staff && role === "student" && !course.my_enrollment.read_only) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center">
        <h1 className="text-xl font-bold text-slate-900">{t("courses.notYours.title")}</h1>
        <p className="mx-auto mt-2 max-w-xl text-sm leading-6 text-slate-600">{t("courses.notYours.body")}</p>
        <div className="mt-5 flex justify-center">
          <LinkButton href={`/${lang}/courses`}>{t("courses.home.backToList")}</LinkButton>
        </div>
      </div>
    );
  }
  // --- Phase 8c S1 begin --- (PHASE_8C_DESIGN §2.1, P8C-8: result and review pages under /attempts/** keep
  // today's full-width column without the sidebar, except for exam-prep students, SF-1 below) ---
  const attemptsPage = pathname === `${base}/attempts` || pathname.startsWith(`${base}/attempts/`);
  const staffFrame = staff && (role === "teacher" || role === "assistant") && !course.my_enrollment.read_only;
  // students (and org admins reading the course) opening an area whose link is hidden get the "not available" page
  const hidden = hiddenAreaFor(course, courseNavRole(course), pathname);
  // --- Step 3a S2 (STUDENT_IA_DESIGN §3): every course is one course space for its students (Student view's test
  // student too): `CourseFrame` (full header on Обзор, compact on the other tabs and object pages, tabs with the parent
  // tab current), never the course sidebar. Exam courses and lesson courses are no special case any more. A tab whose
  // content is not published opened by URL shows `AreaUnavailable` inside the frame, as announcements and files do.
  // Read-only viewers (an org or platform admin reading a course) keep the frame below. ---
  if (!staffFrame && role === "student" && !course.my_enrollment.read_only) {
    return (
      <CourseContext.Provider value={ctx}>
        <StudentCourseSpace course={course} pathname={pathname} hiddenArea={!!hidden}>{children}</StudentCourseSpace>
      </CourseContext.Provider>
    );
  }
  if (staffFrame && !staffReady) return <CourseLoadingSkeleton />;
  const header = staffFrame
    ? <StaffCourseBar course={course} titleAsHeading={pathname === base} studentViewButton />
    : role === "student"
      ? <StudentCourseHeader course={course} />
      : (
        // Fallback frame (any other role), unchanged.
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <Link href={`/${lang}/courses`} className="text-sm font-medium text-brand-700 hover:underline">{t("courses.home.backToList")}</Link>
          <h1 className="text-2xl font-bold text-slate-900">{pickLocalized(course.title, lang, course.default_language)}</h1>
          <StatusBadge status={course.status} />
        </div>
      );
  if (attemptsPage) {
    return (
      <CourseContext.Provider value={ctx}>
        {header}
        {children}
      </CourseContext.Provider>
    );
  }
  return (
    <CourseContext.Provider value={ctx}>
      {header}
      <CourseSidebar course={course}>
        {hidden ? <AreaUnavailable courseId={course.id} /> : children}
      </CourseSidebar>
    </CourseContext.Provider>
  );
  // --- Phase 8c S1 end ---
}

/**
 * Step 3a S2: a student's course space. Exam courses learn whether lesson courses are attached (the Уроки tab); the
 * lobby, the result and the review keep their 880 px reading column; every navigation writes the last place (§2.5).
 */
function StudentCourseSpace({ course, pathname, hiddenArea, children }: {
  course: CourseOut; pathname: string; hiddenArea: boolean; children: React.ReactNode;
}) {
  // Exam space E2: an exam (and a lesson course of an exam the student is in) is one exam space when the flag is on
  const space = examSpaceFor(course, useStudentShellDataContext());
  if (space === "pending") return <CourseLoadingSkeleton />;
  if (space) return <ExamSpace pathname={pathname} space={space}>{children}</ExamSpace>;
  return <CourseSpace course={course} pathname={pathname} hiddenArea={hiddenArea}>{children}</CourseSpace>;
}

/**
 * Exam space E2 (EXAM_SPACE_DESIGN B.1 URLs, C.3): `ExamFrame` (Сегодня · Путь · Тесты · Прогресс) above the exam's
 * pages and a linked lesson course's object pages; the old Уроки addresses lead to Путь (query kept): the exam's
 * `/lessons` → `/path`, a lesson course's Обзор and `/lessons` → `/courses/{exam}/path#c-{lc}`; E3 `examSpaceRedirect`. The lobby, the result
 * and the review keep their 880 px reading column; every navigation writes the last place.
 */
function ExamSpace({ pathname, space, children }: {
  pathname: string; space: ExamSpaceValue; children: React.ReactNode;
}) {
  const { t } = useTranslation();
  const base = pathname.replace(/^(\/[^/]+\/courses\/[^/]+).*$/, "$1");
  const redirect = examSpaceRedirect(pathname, base, space);
  // one course per exam: a lesson quiz's lobby or result (placement `lesson`) declares the lessons tab, as in a course
  // space; the declaration holds only for the path it was made on
  const [declared, setDeclared] = useState<ParentTabDecl | null>(null);
  const parent = declared && declared.path === pathname && declared.tab === "lessons" ? "path" : null;
  const tabs = examTabs(space.exam.id, pathname, t, space.lessonCourseId, parent);
  // D5a: the diagnostic runner is one task on the screen (no exam frame, not remembered as the last place)
  const focus = !space.lessonCourseId && pathname === `${base}/start/run`;
  useRememberPlace(pathname, !redirect && !focus);
  if (redirect) return <ToCourseTab courseId={redirect.id} path={redirect.path} />;
  const reading = /^\/[^/]+\/courses\/[^/]+\/(assessments\/[^/]+|attempts\/[^/]+\/result)$/.test(pathname);
  return (
    <ExamSpaceContext.Provider value={space}>
      <ParentTabContext.Provider value={setDeclared}>
        {!focus && <ExamFrame exam={space.exam} tabs={tabs} />}
        {reading ? <div className="mx-auto w-full max-w-[880px]">{children}</div> : children}
      </ParentTabContext.Provider>
    </ExamSpaceContext.Provider>
  );
}

/**
 * The old addresses inside an exam space (query kept by `ToCourseTab`): Уроки → Путь (E2); E3: the exam's (and a lesson
 * course's) `/analytics` → the exam's Прогресс, `/saved` → its Повторение block (`/progress#review`, `?tab=` kept), a
 * lesson course's own `/progress` → the exam's.
 */
function examSpaceRedirect(pathname: string, base: string, space: ExamSpaceValue): { id: string; path: string } | null {
  const exam = space.exam.id;
  if (pathname === `${base}/analytics` || (space.lessonCourseId && pathname === `${base}/progress`)) return { id: exam, path: "/progress" };
  if (pathname === `${base}/saved`) return { id: exam, path: "/progress#review" };
  if (space.lessonCourseId) {
    return pathname === base || pathname === `${base}/lessons` ? { id: exam, path: `/path#c-${space.lessonCourseId}` } : null;
  }
  return pathname === `${base}/lessons` ? { id: exam, path: "/path" } : null;
}

function CourseSpace({ course, pathname, hiddenArea, children }: {
  course: CourseOut; pathname: string; hiddenArea: boolean; children: React.ReactNode;
}) {
  const { t } = useTranslation();
  const exam = templateUi(course).studentLayout === "exam_prep";
  const lessonRows = useLessonCourseRows(exam ? course.id : null);
  const lessonCourses = exam ? (lessonRows === null ? null : lessonRows.length > 0) : false;
  // lesson course requests C3: the parent tab a lesson quiz's lobby or result declares (only for its own path)
  const [declared, setDeclared] = useState<ParentTabDecl | null>(null);
  const parent = declared && declared.path === pathname ? declared.tab : null;
  const tabs = courseTabs(course, pathname, t, { lessonCourses, parent });
  useRememberPlace(pathname, !tabs.hidden && !hiddenArea);
  const reading = /^\/[^/]+\/courses\/[^/]+\/(assessments\/[^/]+|attempts\/[^/]+\/result)$/.test(pathname);
  const body = tabs.hidden || hiddenArea ? <AreaUnavailable courseId={course.id} /> : children;
  return (
    <ParentTabContext.Provider value={setDeclared}>
      <CourseFrame course={course} tabs={tabs} />
      {reading ? <div className="mx-auto w-full max-w-[880px]">{body}</div> : body}
    </ParentTabContext.Provider>
  );
}
