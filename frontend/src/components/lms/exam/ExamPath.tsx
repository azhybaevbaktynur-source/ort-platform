"use client";

// Exam space E2 (docs/designs/exam-space.md B.3; owner answers Q2, Q7): «Уроки», the exam's lesson courses as
// step 1's plan (stages, modules, lessons with their checks), from one read (`GET /courses/{exam}/path`).
//
// - One block per lesson course in path order, `id="c-{course}"` (the old lesson course addresses land here); with
//   exactly one course the block header is dropped. Stage numbering restarts per course (each block is its own plan).
// - The subject chips sit above every block and filter across the courses (`?subject=` keeps the choice); a course
//   without that subject is left out while the chip is on.
// - The Pro bar once at the top when any course has a module locked for the caller.
// - A lesson opens the lesson course's own page (one lesson = one page) inside the exam frame.
// - Student view (Q7): the test student has no lesson course rows, so the courses are listed by title only.
// - D5b (DIAGNOSTIC_ONBOARDING_DESIGN C.6; UX research §6): with a study plan each marked module carries a text chip
//   («Начните здесь», «Повторить», «Скорее знаете», «Знаете», «По желанию»); tapping it opens a sheet with the reason in
//   words (topic titles from `GET /plan`, read only when a sheet opens) and «Вернуть в план» for a known module. Known
//   modules fold per stage, optional ones sit muted at the end of their stage. On open the plan's «Начните здесь»
//   module (else the current one) is opened and scrolled into view; «К текущему» floats back to it when it is away.
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowDown, ArrowUp, BookOpen } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { putExamPath, useExamPath, type PathCourseOut, type PathModuleOut, type PathOut } from "@/lib/lms/examSpace";
import { putPlan, putPlanCache, usePlan } from "@/lib/lms/plan";
import { pickLocalized } from "@/lib/lms/localized";
import type { ModuleStudentOut } from "@/lib/lms/modulesTypes";
import { chipSubjects, useProfile } from "@/lib/lms/profile";
import type { CourseOut } from "@/lib/lms/types";
import { CourseContext, useCourse } from "@/components/lms/CourseContext";
import { ProCallout } from "@/components/lms/access/ProCallout";
import { useErrorText } from "@/components/lms/home/useErrorText";
import { isDone, nextOpen } from "@/components/lms/modules/lessons";
import type { PlanCtx } from "@/components/lms/modules/plan/LessonRow";
import { chipMarkOf, type ModuleMarkInfo } from "@/components/lms/modules/plan/PlanMarkChip";
import { PlanView } from "@/components/lms/modules/plan/PlanView";
import { SubjectChips } from "@/components/lms/modules/plan/SubjectChips";
import { moduleFinished, parseSubject, planRows, presentSubjects, bySubject } from "@/components/lms/modules/plan/plan";
import { Button, EmptyState, ErrorState, LoadingState, Sheet, Skeleton, cn, focusRing } from "@/components/ui";

/** a chip subject of the exam's profile (G1) */
type ChipSubject = string;

/** One lesson course's plan with the course's own context (its language, its links). */
function CourseBlock({ exam, block, heading, subject, onModule, focus, markOf, onMark }: {
  exam: CourseOut;
  block: PathCourseOut;
  heading: boolean;
  subject: ChipSubject | null;
  onModule: (courseId: string, mod: ModuleStudentOut) => void;
  focus: string | null;
  markOf?: PlanCtx["markOf"];
  onMark?: PlanCtx["onMark"];
}) {
  const { lang } = useTranslation();
  const parent = useCourse();
  const [rowError, setRowError] = useState<unknown>(null);
  const errorText = useErrorText();
  // one course per exam: the exam's own block is the exam course itself (not a lesson course of it)
  const course = useMemo<CourseOut>(() => (block.id === exam.id ? exam : {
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
        <PlanView data={block} rows={rows} next={next} subject={subject} focus={focus}
          ctx={{
            base, courseId: block.id, student: true, nextId: next?.item.id ?? null, onError: setRowError,
            onFact: (_moduleId, mod) => { setRowError(null); onModule(block.id, mod); },
            markOf, onMark,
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

  // D5b: the study plan's marks (absent without a plan: the page is as before)
  const hasMarks = useMemo(() => plans.some((c) => c.modules.some((m) => !!m.plan)), [plans]);
  const marks = useMemo(() => {
    const map = new Map<string, ModuleMarkInfo>();
    for (const c of plans) for (const m of c.modules as PathModuleOut[]) { const x = chipMarkOf(m.plan); if (x) map.set(m.id, x); }
    return map;
  }, [plans]);
  const markOf = useCallback((m: ModuleStudentOut) => marks.get(m.id) ?? null, [marks]);
  const [sheet, setSheet] = useState<{ mod: ModuleStudentOut; info: ModuleMarkInfo } | null>(null);
  // the module to land on: the first «Начните здесь» not finished, else the first course's current module
  const focus = useMemo(() => {
    if (!hasMarks) return null;
    for (const c of plans) for (const m of c.modules as PathModuleOut[]) {
      if (m.plan?.mark === "start_here" && !moduleFinished(m, isDone)) return m.id;
    }
    const first = plans.find((c) => c.up_next);
    return first?.up_next?.module_id ?? null;
  }, [hasMarks, plans]);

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
          <CourseBlock key={c.id} exam={exam} block={c} heading={plans.length > 1} subject={subject} onModule={onModule}
            focus={focus && c.modules.some((m) => m.id === focus) ? focus : null}
            markOf={hasMarks ? markOf : undefined} onMark={hasMarks ? (mod, info) => setSheet({ mod, info }) : undefined} />
        ))}
        {listed.length > 0 && <Listing courses={listed} />}
      </>
    );
  }
  return (
    <div className={cn("flex w-full flex-col gap-4 lg:gap-5")}>
      <h1 className="sr-only">{t("exam.tabs.lessons")}</h1>
      {body}
      {focus && !subject && <ToCurrent moduleId={focus} />}
      <MarkSheet examId={exam.id} open={sheet} onClose={() => setSheet(null)} onChanged={() => void refresh()} />
    </div>
  );
}

/** D5b (research §6.3): «К текущему» floats above the phone tab bar while the plan's module is scrolled away. */
function ToCurrent({ moduleId }: { moduleId: string }) {
  const { t } = useTranslation();
  const [away, setAway] = useState<"up" | "down" | null>(null);
  useEffect(() => {
    let io: IntersectionObserver | null = null;
    let tries = 0;
    let timer = 0;
    const attach = () => {
      const el = document.getElementById(`module-${moduleId}`);
      if (!el) {
        if (tries++ < 20) timer = window.setTimeout(attach, 150);
        return;
      }
      io = new IntersectionObserver(([e]) => {
        // a module inside a closed stage has no box: nothing to go back to
        if (e.isIntersecting || el.getClientRects().length === 0) setAway(null);
        else setAway(e.boundingClientRect.top < 0 ? "up" : "down");
      });
      io.observe(el);
    };
    attach();
    return () => { window.clearTimeout(timer); io?.disconnect(); };
  }, [moduleId]);
  if (!away) return null;
  const Icon = away === "up" ? ArrowUp : ArrowDown;
  return (
    <button type="button" data-testid="to-current"
      onClick={() => document.getElementById(`module-${moduleId}`)?.scrollIntoView({ block: "center", behavior: "smooth" })}
      className={cn("fixed right-4 z-20 inline-flex min-h-11 items-center gap-1.5 rounded-full border border-brand-200 bg-white px-4 text-ui font-semibold text-brand-700 shadow-md hover:bg-brand-50",
        "bottom-[calc(4.5rem+env(safe-area-inset-bottom))] sm:bottom-6", focusRing)}>
      <Icon aria-hidden="true" className="h-4 w-4" />{t("plan.path.toCurrent")}
    </button>
  );
}

/** D5b (research §6.5): the reason of a mark in words; «Вернуть в план» for a known module (`PUT /plan` override normal).
 * The topic titles and «отмечено вами» come from `GET /plan`, asked only while a sheet is open. */
function MarkSheet({ examId, open, onClose, onChanged }: {
  examId: string;
  open: { mod: ModuleStudentOut; info: ModuleMarkInfo } | null;
  onClose: () => void;
  onChanged: () => void;
}) {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const errorText = useErrorText();
  const { data: plan, error } = usePlan(open ? examId : null, lang);
  const [busy, setBusy] = useState(false);
  const [writeError, setWriteError] = useState<unknown>(null);
  const last = useRef(open);
  if (open) last.current = open;
  const cur = open ?? last.current;
  if (!cur) return null;
  const { mod, info } = cur;
  const entry = plan?.modules.find((m) => m.module_id === mod.id) ?? null;
  const byYou = info.mark === "known" && !!entry?.overridden;
  const ids = info.mark === "start_here" ? info.reason.weak ?? [] : info.mark === "optional" ? [] : info.reason.strong ?? [];
  const titles = new Map((plan?.topics ?? []).map((x) => [x.topic_id, x.title]));
  const names = ids.map((id) => titles.get(id)).filter((x): x is string => !!x);
  const why = byYou ? t("plan.path.why.knownByYou") : t(`plan.path.why.${info.mark}`);
  const restore = async () => {
    setBusy(true);
    setWriteError(null);
    try {
      putPlanCache(examId, lang, await putPlan(examId, { overrides: [{ module_id: mod.id, mark: "normal" }] }, lang));
      onChanged();
      onClose();
    } catch (e) {
      setWriteError(e);
    } finally {
      setBusy(false);
    }
  };
  const title = pickLocalized(mod.title, lang, course.default_language);
  return (
    <Sheet open={!!open} onClose={onClose} title={t("plan.path.whyTitle", { mark: t(`plan.mark.${info.mark}`) })}
      footer={info.mark === "known" ? (
        <Button fullWidth loading={busy} onClick={() => void restore()}>{t("plan.result.restore")}</Button>
      ) : undefined}>
      <div className="space-y-2 text-body text-slate-700">
        {title && <p className="break-words font-medium text-slate-900">{title}</p>}
        <p>{why}</p>
        {!byYou && ids.length > 0 && (
          !plan && !error
            ? <Skeleton className="h-5 w-2/3" />
            : names.length > 0 ? <p className="text-ui text-slate-600">{t("plan.path.why.topics", { topics: names.join(", ") })}</p> : null
        )}
        {writeError ? <p role="alert" className="text-meta text-danger-700">{errorText(writeError)}</p> : null}
      </div>
    </Sheet>
  );
}
