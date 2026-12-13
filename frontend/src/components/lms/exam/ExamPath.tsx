"use client";

// «Уроки» of an exam course (one read: `GET /courses/{exam}/path`). Redesign S4 (docs/designs/student-khan-layout.md
// §2.3, §3; mockup #course): the course menu and the lesson-square grid.
//
// - ≥ 1024 px: two columns, the course menu (312 px, scrolls with the page, not sticky) and the main column: «Пройдено
//   N%» + bar + «X из M уроков · Y из Z модулей», the legend, then per part a heading and one row per module.
//   640–1023 px: the menu is a «Модули» button + sheet. < 640 px: the same button names the current module; squares 18 px.
// - Modules keep studio order (UI_CONTRACT §2.1) and group by part (the module subject; ORT modules carry one `math`
//   for both math parts). The old part chips are gone: `?subject=` is an anchor to its part (old links keep working).
// - «Далее» (§7 Q5: the name of Сегодня's card) is the server's `next` (Сегодня's lesson rule, never locked): its module
//   is highlighted in place with a footer, its square ringed. A study plan only adds marks: the one «Начните здесь»
//   (UI_CONTRACT §2.2), «Слабая тема» on other weak modules, the other marks as before; known and optional modules stay
//   in place, muted. Tapping a mark opens the reason sheet («Вернуть в план» for a known module).
// - Pro: lock squares, and one gold line above the first locked module only (UI_CONTRACT §2.3).
// - `#module-{id}` (lesson breadcrumb, menu) opens and scrolls to that module; `#c-{course}` stays the block's id.
// - Student view (Q7): the test student has no lesson rows; the course is listed by title.
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { BookOpen, Lock, ListTree } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { putExamPath, useExamPath, type PathCourseOut, type PathOut } from "@/lib/lms/examSpace";
import { putPlan, putPlanCache, usePlan } from "@/lib/lms/plan";
import { pickLocalized } from "@/lib/lms/localized";
import type { ModuleStudentOut } from "@/lib/lms/modulesTypes";
import { subjectLabel, useProfile } from "@/lib/lms/profile";
import type { CourseOut } from "@/lib/lms/types";
import { CourseContext, useCourse } from "@/components/lms/CourseContext";
import { useErrorText } from "@/components/lms/home/useErrorText";
import type { PlanCtx } from "@/components/lms/modules/plan/LessonRow";
import { chipMarkOf, type ModuleMarkInfo } from "@/components/lms/modules/plan/PlanMarkChip";
import { planRows, type PlanRef } from "@/components/lms/modules/plan/plan";
import { SubjectBadge } from "@/components/lms/modules/plan/SubjectChips";
import { Button, EmptyState, ErrorState, GoldPill, LoadingState, Sheet, Skeleton, cn, focusRing } from "@/components/ui";
import { CourseMenu, CourseMenuSheet, type MenuJump } from "./grid/CourseMenu";
import { ModuleGridRow, type RowChip } from "./grid/ModuleGridRow";
import { SquareGlyph, SquareTipProvider, squareClasses } from "./grid/LessonSquare";
import { useGridModel, type GridModel } from "./grid/useGridModel";
import type { ModuleGrid, SquareState } from "./grid/grid";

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

/** «Пройдено N%», the bar and «X из M уроков · Y из Z модулей». */
function Summary({ model }: { model: GridModel }) {
  const { t } = useTranslation();
  const s = model.stats;
  const line = `${t("exam.grid.lessonsOf", { done: s.lessonsDone, count: s.lessonsTotal })} · ${t("exam.grid.modulesOf", { done: s.modulesDone, count: s.modulesTotal })}`;
  return (
    <div data-testid="grid-summary" className="min-w-0">
      <p className="text-[18px] font-bold leading-6 text-slate-900 sm:text-[20px] sm:leading-7">{t("exam.grid.done", { percent: s.percent })}</p>
      <div role="progressbar" aria-label={t("exam.grid.progressLabel")} aria-valuemin={0} aria-valuemax={s.lessonsTotal}
        aria-valuenow={s.lessonsDone} aria-valuetext={line} className="mt-2 h-2 overflow-hidden rounded-full bg-brand-100">
        <div className="h-full rounded-full bg-brand-500 transition-[width]" style={{ width: `${s.percent}%` }} />
      </div>
      <p className="mt-1.5 text-[12.5px] leading-5 tabular-nums text-slate-600 sm:text-[13px]">{line}</p>
    </div>
  );
}

/** The legend replaces explanations (UI_CONTRACT §5); only the states this course can show. */
function Legend({ model }: { model: GridModel }) {
  const { t } = useTranslation();
  const hasReview = model.grids.some((g) => g.reviews.length > 0);
  const hasCheck = model.grids.some((g) => g.lessons.some((s) => s.check));
  const hasLock = model.grids.some((g) => g.lessons.some((s) => s.state === "locked"));
  const items: [SquareState, boolean, string][] = [
    ["none", false, t("exam.grid.legend.none")],
    ["started", false, t("exam.grid.legend.started")],
    ["done", false, t("exam.grid.legend.done")],
    ...(hasCheck ? [["high", false, t("exam.grid.legend.high")] as [SquareState, boolean, string]] : []),
    ...(hasLock ? [["locked", false, t("exam.grid.legend.locked")] as [SquareState, boolean, string]] : []),
    ...(hasReview ? [["none", true, t("exam.grid.legend.review")] as [SquareState, boolean, string]] : []),
  ];
  return (
    <ul aria-label={t("exam.grid.legend.label")} data-testid="grid-legend" className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[11.5px] leading-4 text-slate-600 sm:text-[12.5px]">
      {items.map(([state, review, label]) => (
        <li key={`${state}-${review}`} className="inline-flex items-center gap-1.5">
          <span aria-hidden="true" className={cn("inline-flex h-4 w-4 items-center justify-center rounded-[4px] border-[1.5px]", squareClasses(state, review))}>
            <SquareGlyph state={state} review={review} />
          </span>
          {label}
        </li>
      ))}
    </ul>
  );
}

/** The one Pro line (UI_CONTRACT §2.3), above the first locked module. */
function ProLine({ count }: { count: number }) {
  const { lang, t } = useTranslation();
  return (
    <div data-testid="pro-line" className="flex flex-col gap-2 rounded-2xl border border-gold-300 bg-gold-50 px-3.5 py-2.5 sm:flex-row sm:items-center sm:justify-between">
      <p className="inline-flex min-w-0 items-center gap-2 text-[13.5px] font-semibold leading-5 text-gold-900">
        <Lock aria-hidden="true" className="h-4 w-4 shrink-0" />{t("exam.grid.proLine", { count })}
      </p>
      <GoldPill href={`/${lang}/pro`} className="w-full justify-center sm:w-auto sm:shrink-0">{t("exam.grid.proAction")}</GoldPill>
    </div>
  );
}

/** Below 1024 px: «Модули» (on phones naming the current module) opens the menu sheet. */
function MenuButton({ model, onOpen }: { model: GridModel; onOpen: () => void }) {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const cur = model.grids.find((g) => g.mod.id === model.menu.currentModuleId)?.mod ?? null;
  const name = cur ? pickLocalized(cur.title, lang, course.default_language) : "";
  return (
    <button type="button" onClick={onOpen} aria-haspopup="dialog" data-testid="menu-button"
      className={cn("flex min-h-11 w-full min-w-0 items-center gap-2.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-left hover:bg-slate-50 sm:w-auto sm:max-w-full", focusRing)}>
      <ListTree aria-hidden="true" className="h-5 w-5 shrink-0 text-brand-700" />
      <span className="min-w-0 flex-1">
        <span className="block text-[13.5px] font-semibold leading-5 text-slate-900">{t("exam.grid.menu.button")}</span>
        {cur && <span className="block truncate text-[12px] leading-4 text-slate-600">{t("modules.lesson.moduleEyebrow", { n: cur.number || 1 })} · {name}</span>}
      </span>
    </button>
  );
}

function scrollToId(id: string, block: ScrollLogicalPosition = "start") {
  document.getElementById(id)?.scrollIntoView({ block });
}

function Grid({ exam, block, onModule, onMark }: {
  exam: CourseOut;
  block: PathCourseOut;
  onModule: (courseId: string, mod: ModuleStudentOut) => void;
  onMark: (mod: ModuleStudentOut, info: ModuleMarkInfo, weak: boolean) => void;
}) {
  const { lang, t } = useTranslation();
  const parent = useCourse();
  const profile = useProfile();
  const [rowError, setRowError] = useState<unknown>(null);
  const errorText = useErrorText();
  const course = useMemo<CourseOut>(() => (block.id === exam.id ? exam : {
    ...exam, id: block.id, title: block.title, default_language: block.default_language, exam_course_id: exam.id,
  }), [exam, block.id, block.title, block.default_language]);
  const model = useGridModel(block.modules, block.next, block.up_next);
  const rows = useMemo(() => {
    const map = new Map<string, PlanRef[]>();
    for (const r of planRows(block.modules)) map.set(r.mod.id, [...(map.get(r.mod.id) ?? []), r]);
    return map;
  }, [block.modules]);
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [sheet, setSheet] = useState(false);
  const landed = useRef(false);

  // once: `#module-{id}` opens and scrolls to its module, `?subject=` / `#part-{x}` scrolls to its part; a plan's
  // «Далее» module lands mid-screen (as D5b did)
  useEffect(() => {
    if (landed.current) return;
    landed.current = true;
    const hash = window.location.hash;
    const mod = /^#module-([0-9a-f-]{36})$/.exec(hash)?.[1] ?? null;
    const subject = /^#part-(.+)$/.exec(hash)?.[1] ?? new URLSearchParams(window.location.search).get("subject");
    if (mod && model.grids.some((g) => g.mod.id === mod)) {
      setOpen(new Set([mod]));
      requestAnimationFrame(() => scrollToId(`module-${mod}`));
    } else if (subject && model.parts.some((p) => (p.subject ?? "none") === subject)) {
      requestAnimationFrame(() => scrollToId(`part-${subject}`));
    } else if (model.hasPlan && model.next) {
      const id = model.next.mod.id;
      requestAnimationFrame(() => scrollToId(`module-${id}`, "center"));
    }
  }, [model]);

  const jump = useCallback((to: MenuJump) => {
    setSheet(false);
    try {
      const url = new URL(window.location.href);
      if (to.kind === "part") url.searchParams.set("subject", to.subject); else url.searchParams.delete("subject");
      url.hash = to.kind === "part" ? `part-${to.subject}` : `module-${to.id}`;
      window.history.replaceState(window.history.state, "", url.pathname + url.search + url.hash);
    } catch {
      // the address is a convenience
    }
    // after the sheet has closed and given the focus back
    window.setTimeout(() => scrollToId(to.kind === "part" ? `part-${to.subject}` : `module-${to.id}`), 60);
  }, []);

  const ctx: PlanCtx = {
    base: `/${lang}/courses/${block.id}`, courseId: block.id, student: true, nextId: model.next?.item.id ?? null,
    onError: setRowError, onFact: (_m, mod) => { setRowError(null); onModule(block.id, mod); },
  };
  const proModules = model.grids.filter((g) => g.mod.access_locked);
  const firstPro = proModules[0]?.mod.id ?? null;
  const chipOf = (g: ModuleGrid): RowChip => {
    if (g.finished) return { kind: "done" };
    const info = chipMarkOf((g.mod as PathCourseOut["modules"][number]).plan);
    if (!info) return null;
    if (info.mark === "start_here") return g.mod.id === model.startId ? { kind: "mark", info } : { kind: "weak", info };
    return { kind: "mark", info };
  };
  const muted = (g: ModuleGrid) => {
    const mark = (g.mod as PathCourseOut["modules"][number]).plan?.mark;
    return mark === "known" || mark === "optional";
  };

  return (
    <SquareTipProvider>
      <CourseContext.Provider value={{ course, reload: parent.reload, setCourse: parent.setCourse }}>
        <div className="flex w-full flex-col gap-4 lg:grid lg:grid-cols-[312px_minmax(0,1fr)] lg:items-start lg:gap-8">
          <aside className="hidden min-w-0 rounded-card border border-slate-200 bg-white px-3 py-4 lg:block">
            <CourseMenu data={model.menu} mode="lessons" onJump={jump} />
          </aside>
          <section id={`c-${block.id}`} aria-label={pickLocalized(block.title, lang, block.default_language)} className="flex min-w-0 flex-col gap-4 lg:gap-5">
            <div className="flex flex-col gap-3 rounded-card border border-slate-200 bg-white p-3.5 sm:p-4 lg:p-5">
              <Summary model={model} />
              <div className="lg:hidden"><MenuButton model={model} onOpen={() => setSheet(true)} /></div>
              <Legend model={model} />
            </div>
            {rowError ? <ErrorState variant="inline" message={errorText(rowError)} /> : null}
            {model.parts.map((part) => {
              const key = part.subject ?? "none";
              return (
                <section key={key} id={`part-${key}`} aria-labelledby={part.subject ? `part-${key}-title` : undefined}
                  className="flex scroll-mt-[calc(var(--bar-h,0px)+1rem)] flex-col gap-2.5">
                  {part.subject && (
                    <div className="flex items-center gap-2.5 px-0.5">
                      <SubjectBadge subject={part.subject} size="md" className="max-sm:h-6 max-sm:w-6" />
                      <h2 id={`part-${key}-title`} className="min-w-0 break-words text-[15px] font-bold leading-6 text-slate-900 sm:text-[19px]">
                        {subjectLabel(t, profile, part.subject)}
                      </h2>
                      <span className="shrink-0 text-[12.5px] text-slate-500 sm:text-[13px]">{t("modules.plan.stageModules", { count: part.modules.length })}</span>
                    </div>
                  )}
                  {part.modules.map((g) => (
                    <React.Fragment key={g.mod.id}>
                      {g.mod.id === firstPro && <ProLine count={proModules.length} />}
                      <ModuleGridRow grid={g} rows={rows.get(g.mod.id) ?? []} ctx={ctx} chip={chipOf(g)} muted={muted(g)}
                        onMark={(info) => onMark(g.mod, info, info.mark === "start_here" && g.mod.id !== model.startId)}
                        next={model.next && model.next.mod.id === g.mod.id ? model.next : null}
                        open={open.has(g.mod.id)}
                        onToggle={() => setOpen((s) => { const n = new Set(s); if (n.has(g.mod.id)) n.delete(g.mod.id); else n.add(g.mod.id); return n; })} />
                    </React.Fragment>
                  ))}
                </section>
              );
            })}
          </section>
        </div>
        <CourseMenuSheet open={sheet} onClose={() => setSheet(false)}>
          <CourseMenu data={model.menu} mode="lessons" onJump={jump} />
        </CourseMenuSheet>
      </CourseContext.Provider>
    </SquareTipProvider>
  );
}

export function ExamPath() {
  const { t } = useTranslation();
  const { course: exam } = useCourse();
  const errorText = useErrorText();
  const { data, error, refresh } = useExamPath(exam.id);
  const dataRef = useRef<PathOut | null>(data);
  dataRef.current = data;

  const plans = useMemo(() => (data?.courses ?? []).filter((c) => !c.listing), [data]);
  const listed = useMemo(() => (data?.courses ?? []).filter((c) => c.listing), [data]);

  // a fact recorded from a row: that module at once, then the server's plan quietly (a module may open later ones)
  const onModule = (courseId: string, mod: ModuleStudentOut) => {
    const cur = dataRef.current;
    if (cur) {
      putExamPath(exam.id, { courses: cur.courses.map((c) => (c.id === courseId
        ? { ...c, modules: c.modules.map((m) => (m.id === mod.id ? { ...mod, plan: m.plan } : m)) } : c)) });
    }
    void refresh();
  };
  const [sheet, setSheet] = useState<{ mod: ModuleStudentOut; info: ModuleMarkInfo; weak: boolean } | null>(null);

  let body: React.ReactNode;
  if (error && !data) body = <ErrorState message={errorText(error)} onRetry={() => void refresh()} />;
  else if (!data) body = <LoadingState rows={4} />;
  else if (plans.length === 0 && listed.length === 0) {
    body = <EmptyState mascot="reading" title={t("exam.path.emptyTitle")} description={t("exam.path.emptyBody")} />;
  } else {
    body = (
      <>
        {plans.map((c) => (
          <Grid key={c.id} exam={exam} block={c} onModule={onModule} onMark={(mod, info, weak) => setSheet({ mod, info, weak })} />
        ))}
        {listed.length > 0 && <Listing courses={listed} />}
      </>
    );
  }
  return (
    <div className="flex w-full flex-col gap-4 lg:gap-5">
      <h1 className="sr-only">{t("exam.tabs.lessons")}</h1>
      {body}
      <MarkSheet examId={exam.id} open={sheet} onClose={() => setSheet(null)} onChanged={() => void refresh()} />
    </div>
  );
}

/** D5b (research §6.5): the reason of a mark in words; «Вернуть в план» for a known module (`PUT /plan` override normal).
 * The topic titles and «отмечено вами» come from `GET /plan`, asked only while a sheet is open. */
function MarkSheet({ examId, open, onClose, onChanged }: {
  examId: string;
  open: { mod: ModuleStudentOut; info: ModuleMarkInfo; weak: boolean } | null;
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
  const { mod, info, weak } = cur;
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
    <Sheet open={!!open} onClose={onClose} title={t("plan.path.whyTitle", { mark: weak ? t("exam.grid.chip.weak") : t(`plan.mark.${info.mark}`) })}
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
