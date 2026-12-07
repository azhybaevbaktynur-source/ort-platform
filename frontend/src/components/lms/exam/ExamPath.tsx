"use client";

// Exam space E2 (docs/phases/EXAM_SPACE_DESIGN.md B.3; owner answers Q2, Q7): «Путь», the exam's lesson courses as
// step 1's plan (stages, modules, lessons with their checks), from one read (`GET /courses/{exam}/path`).
//
// - One block per lesson course in path order, `id="c-{course}"` (the old lesson course addresses land here); with
//   exactly one course the block header is dropped. Stage numbering restarts per course (each block is its own plan).
// - The subject chips sit above every block and filter across the courses (`?subject=` keeps the choice); a course
//   without that subject is left out while the chip is on.
// - The Pro bar once at the top when any course has a module locked for the caller.
// - A lesson opens the lesson course's own page (one lesson = one page) inside the exam frame.
// - Student view (Q7): the test student has no lesson course rows, so the courses are listed by title only.
import React, { useEffect, useMemo, useRef, useState } from "react";
import { BookOpen } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { putExamPath, useExamPath, type PathCourseOut, type PathOut } from "@/lib/lms/examSpace";
import { pickLocalized } from "@/lib/lms/localized";
import type { ModuleStudentOut } from "@/lib/lms/modulesTypes";
import { chipSubjects, useProfile } from "@/lib/lms/profile";
import type { CourseOut } from "@/lib/lms/types";
import { CourseContext, useCourse } from "@/components/lms/CourseContext";
import { ProCallout } from "@/components/lms/access/ProCallout";
import { useErrorText } from "@/components/lms/home/useErrorText";
import { nextOpen } from "@/components/lms/modules/lessons";
import { PlanView } from "@/components/lms/modules/plan/PlanView";
import { SubjectChips } from "@/components/lms/modules/plan/SubjectChips";
import { parseSubject, planRows, presentSubjects, bySubject } from "@/components/lms/modules/plan/plan";
import { EmptyState, ErrorState, LoadingState, cn } from "@/components/ui";

/** a chip subject of the exam's profile (G1) */
type ChipSubject = string;

/** One lesson course's plan with the course's own context (its language, its links). */
function CourseBlock({ exam, block, heading, subject, onModule }: {
  exam: CourseOut;
  block: PathCourseOut;
  heading: boolean;
  subject: ChipSubject | null;
  onModule: (courseId: string, mod: ModuleStudentOut) => void;
}) {
  const { lang } = useTranslation();
  const parent = useCourse();
  const [rowError, setRowError] = useState<unknown>(null);
  const errorText = useErrorText();
  const course = useMemo<CourseOut>(() => ({
    ...exam, id: block.id, title: block.title, default_language: block.default_language, exam_course_id: exam.id,
  }), [exam, block.id, block.title, block.default_language]);
  const rows = useMemo(() => planRows(block.modules), [block.modules]);
  const next = useMemo(() => nextOpen(rows, block.up_next), [rows, block.up_next]);
  const title = pickLocalized(block.title, lang, block.default_language);
  const base = `/${lang}/courses/${block.id}`;
  return (
    <section id={`c-${block.id}`} aria-label={heading ? undefined : title} aria-labelledby={heading ? `c-${block.id}-title` : undefined}
      className="scroll-mt-20">
      {heading && <h2 id={`c-${block.id}-title`} className="mb-3 break-words text-heading font-semibold text-slate-900">{title}</h2>}
      {rowError ? <div className="mb-3"><ErrorState variant="inline" message={errorText(rowError)} /></div> : null}
      <CourseContext.Provider value={{ course, reload: parent.reload, setCourse: parent.setCourse }}>
        <PlanView data={block} rows={rows} next={next} subject={subject}
          ctx={{
            base, courseId: block.id, student: true, nextId: next?.item.id ?? null, onError: setRowError,
            onFact: (_moduleId, mod) => { setRowError(null); onModule(block.id, mod); },
          }} />
      </CourseContext.Provider>
    </section>
  );
}

function Listing({ courses }: { courses: PathCourseOut[] }) {
  const { lang, t } = useTranslation();
  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm leading-6 text-slate-600">{t("exam.path.listingNote")}</p>
      <ul className="divide-y divide-slate-100 rounded-card border border-slate-200 bg-white">
        {courses.map((c) => (
          <li key={c.id} id={`c-${c.id}`} className="flex min-h-12 items-center gap-3 px-4 py-3">
            <BookOpen aria-hidden="true" className="h-5 w-5 shrink-0 text-brand-600" />
            <span className="min-w-0 break-words text-ui font-medium text-slate-900">{pickLocalized(c.title, lang, c.default_language)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function ExamPath() {
  const { t } = useTranslation();
  const { course: exam } = useCourse();
  const errorText = useErrorText();
  const { data, error, refresh } = useExamPath(exam.id);
  const [subject, setSubject] = useState<ChipSubject | null>(null);
  const scrolled = useRef(false);
  const dataRef = useRef<PathOut | null>(data);
  dataRef.current = data;

  const plans = useMemo(() => (data?.courses ?? []).filter((c) => !c.listing), [data]);
  const listed = useMemo(() => (data?.courses ?? []).filter((c) => c.listing), [data]);
  const profile = useProfile();
  const chips = useMemo(() => chipSubjects(profile), [profile]);
  const subjects = useMemo(() => presentSubjects(plans.flatMap((c) => c.modules), chips), [plans, chips]);

  // once the plan is known: the chip of `?subject=`, and the block of `#c-{course}` scrolled into view
  useEffect(() => {
    if (!data || scrolled.current) return;
    scrolled.current = true;
    const fromUrl = parseSubject(new URLSearchParams(window.location.search).get("subject"), chips);
    if (fromUrl && subjects.includes(fromUrl)) setSubject(fromUrl);
    const m = /^#c-([0-9a-f-]{36})$/.exec(window.location.hash);
    if (m) requestAnimationFrame(() => document.getElementById(`c-${m[1]}`)?.scrollIntoView());
  }, [data, subjects, chips]);

  const choose = (s: ChipSubject | null) => {
    setSubject(s);
    try {
      const url = new URL(window.location.href);
      if (s) url.searchParams.set("subject", s); else url.searchParams.delete("subject");
      url.hash = "";
      window.history.replaceState(window.history.state, "", url.pathname + url.search);
    } catch {
      // the address is a convenience; the view already changed
    }
  };

  // a fact recorded from a row: that module at once, then the server's plan quietly (a module may open later ones)
  const onModule = (courseId: string, mod: ModuleStudentOut) => {
    const cur = dataRef.current;
    if (cur) {
      putExamPath(exam.id, { courses: cur.courses.map((c) => (c.id === courseId
        ? { ...c, modules: c.modules.map((m) => (m.id === mod.id ? mod : m)) } : c)) });
    }
    void refresh();
  };

  const shown = subject ? plans.filter((c) => bySubject(c.modules, subject).length > 0) : plans;
  let body: React.ReactNode;
  if (error && !data) body = <ErrorState message={errorText(error)} onRetry={() => void refresh()} />;
  else if (!data) body = <LoadingState rows={4} />;
  else if (plans.length === 0 && listed.length === 0) {
    body = <EmptyState mascot="reading" title={t("exam.path.emptyTitle")} description={t("exam.path.emptyBody")} />;
  } else {
    body = (
      <>
        {plans.some((c) => c.pro) && <ProCallout variant="course" />}
        {subjects.length > 0 && <SubjectChips subjects={subjects} value={subject} onChange={choose} />}
        {shown.map((c) => (
          <CourseBlock key={c.id} exam={exam} block={c} heading={plans.length > 1} subject={subject} onModule={onModule} />
        ))}
        {listed.length > 0 && <Listing courses={listed} />}
      </>
    );
  }
  return (
    <div className={cn("flex w-full flex-col gap-4 lg:gap-5")}>
      <h1 className="sr-only">{t("exam.tabs.path")}</h1>
      {body}
    </div>
  );
}
