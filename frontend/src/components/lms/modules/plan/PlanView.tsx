"use client";

// Student step 1 S3 (STUDENT_STEP1_DESIGN §6.2, mock_lessons_*): the plan on the «Уроки» tab. «Мой план»: the stages
// (only the current one open; finished ones one line), the modules without a stage after them with no heading; a course
// without stages lists its modules. A subject chip shows that subject's modules in course order, no stages. The current
// module (the one holding «Далее») starts open; `#module-{id}` (the lesson breadcrumb) opens its module and stage and
// scrolls to it. The chip lives in `?subject=` so a reload keeps it.
import React, { useEffect, useMemo, useState } from "react";
import { useTranslation } from "@/lib/i18n/context";
import type { ModulesStudentOut } from "@/lib/lms/modulesTypes";
import { chipSubjects, subjectLabel, useProfile } from "@/lib/lms/profile";
import { isDone } from "../lessons";
import {
  bySubject, currentModuleId, currentStage, moduleFinished, parseSubject, planGroups, presentSubjects, type PlanRef,
} from "./plan";
import { ModuleRow } from "./ModuleRow";
import { StageCard } from "./StageCard";
import { SubjectChips } from "./SubjectChips";
import { cn, focusRing } from "@/components/ui";
import type { PlanCtx } from "./LessonRow";

/** a chip subject of the course's exam profile (G1) */
type ChipSubject = string;

function toggle(set: Set<string>, id: string): Set<string> {
  const n = new Set(set);
  if (n.has(id)) n.delete(id); else n.add(id);
  return n;
}

export function PlanView({ data, rows, next, ctx, subject: controlled, focus }: {
  data: ModulesStudentOut;
  /** own rows of the course (planRows) */
  rows: PlanRef[];
  /** the row «Далее» opens */
  next: PlanRef | null;
  ctx: PlanCtx;
  /** Exam space E2 (Уроки): the subject chosen by the page's own chips across several courses; given (null = «Мой
   * план»), this plan draws no chips of its own and never touches the URL. */
  subject?: ChipSubject | null;
  /** D5b («Уроки» with a study plan): the module to open and scroll to on the first draw (the plan's «Начните здесь»
   * or the current module), as `#module-{id}` does */
  focus?: string | null;
}) {
  const { t } = useTranslation();
  const modules = data.modules;
  const profile = useProfile();
  const chips = useMemo(() => chipSubjects(profile), [profile]);
  const subjects = useMemo(() => presentSubjects(modules, chips), [modules, chips]);
  const { groups, ungrouped } = useMemo(() => planGroups(modules, data.stages), [modules, data.stages]);
  const currentModule = useMemo(() => currentModuleId(modules, next, data.up_next, isDone), [modules, next, data.up_next]);
  const stageNow = useMemo(() => currentStage(groups, currentModule), [groups, currentModule]);
  const byModule = useMemo(() => {
    const map = new Map<string, PlanRef[]>();
    for (const r of rows) map.set(r.mod.id, [...(map.get(r.mod.id) ?? []), r]);
    return map;
  }, [rows]);

  const [ownSubject, setSubject] = useState<ChipSubject | null>(null);
  const subject = controlled !== undefined ? controlled : ownSubject;
  const [openStages, setOpenStages] = useState<Set<string> | null>(null);
  const [openModules, setOpenModules] = useState<Set<string>>(new Set());
  const [openFolds, setOpenFolds] = useState<Set<string>>(new Set()); // D5b: «Уже знаете» rows shown

  // once: the chip from the URL, the current stage and module open (or the module of `#module-{id}`)
  useEffect(() => {
    if (openStages) return;
    const fromUrl = parseSubject(new URLSearchParams(window.location.search).get("subject"), chips);
    const hash = window.location.hash;
    const fromHash = /^#module-[0-9a-f-]{36}$/.test(hash) ? hash.slice("#module-".length) : null;
    const wanted = fromHash ?? (fromUrl ? null : focus ?? null);
    const target = wanted && modules.some((m) => m.id === wanted) ? wanted : null;
    const mod = target ?? (fromUrl ? firstOfSubject(fromUrl) : currentModule);
    const stageOfTarget = target ? groups.find((g) => g.modules.some((m) => m.id === target))?.stage.id ?? null : null;
    if (controlled === undefined && fromUrl && subjects.includes(fromUrl) && !target) setSubject(fromUrl);
    setOpenStages(new Set([stageOfTarget ?? stageNow].filter((x): x is string => !!x)));
    setOpenModules(new Set(mod ? [mod] : []));
    if (target) {
      const center = !fromHash; // D5b: the plan's module lands mid-screen, a breadcrumb's at the top
      requestAnimationFrame(() => document.getElementById(`module-${target}`)?.scrollIntoView(center ? { block: "center" } : undefined));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [openStages, modules, groups, stageNow, currentModule, subjects]);

  /** The module a subject view opens first: the current one when it is of that subject, else its first unfinished. */
  function firstOfSubject(s: ChipSubject): string | null {
    const list = bySubject(modules, s);
    if (currentModule && list.some((m) => m.id === currentModule)) return currentModule;
    return list.find((m) => !moduleFinished(m, isDone))?.id ?? list[0]?.id ?? null;
  }

  // Exam space E2: a subject chosen above the plan opens its first module here too
  useEffect(() => {
    if (!controlled) return;
    const first = firstOfSubject(controlled);
    if (first) setOpenModules((cur) => new Set(cur).add(first));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [controlled]);

  const choose = (s: ChipSubject | null) => {
    setSubject(s);
    if (s) {
      const first = firstOfSubject(s);
      if (first) setOpenModules((cur) => new Set(cur).add(first));
    }
    try {
      const url = new URL(window.location.href);
      if (s) url.searchParams.set("subject", s); else url.searchParams.delete("subject");
      url.hash = "";
      window.history.replaceState(window.history.state, "", url.pathname + url.search);
    } catch {
      // the address is a convenience; the view already changed
    }
  };

  const moduleRow = (m: (typeof modules)[number], muted = false) => (
    <ModuleRow key={m.id} mod={m} number={m.number || modules.indexOf(m) + 1} rows={byModule.get(m.id) ?? []} ctx={ctx} current={m.id === currentModule}
      open={openModules.has(m.id)} onToggle={() => setOpenModules((s) => toggle(s, m.id))} muted={muted} />
  );
  /** D5b (research §6.2, §6.4): with plan marks, `optional` modules go muted to the end of their group and `known`
   * ones fold into one row «Уже знаете: N модулей · Показать» (nothing is hidden for good). Without marks: as before. */
  const groupRows = (key: string, mods: typeof modules) => {
    const markOf = ctx.markOf;
    if (!markOf) return mods.map((m) => moduleRow(m));
    const kind = (m: (typeof modules)[number]) => markOf(m)?.mark ?? null;
    const main = mods.filter((m) => kind(m) !== "known" && kind(m) !== "optional");
    const optional = mods.filter((m) => kind(m) === "optional");
    const known = mods.filter((m) => kind(m) === "known");
    const shown = openFolds.has(key);
    const foldId = `fold-${key}`;
    return (
      <>
        {main.map((m) => moduleRow(m))}
        {optional.map((m) => moduleRow(m, true))}
        {known.length > 0 && (
          <button type="button" aria-expanded={shown} aria-controls={foldId} data-testid="known-fold"
            onClick={() => setOpenFolds((s) => toggle(s, key))}
            className={cn("flex min-h-11 w-full items-center gap-2 rounded-xl px-3 py-2 text-left text-ui text-slate-600 hover:bg-slate-50 max-sm:px-2", focusRing, "focus-visible:ring-offset-0")}>
            <span className="min-w-0 flex-1 break-words">{t("plan.path.knownFold", { count: known.length })}</span>
            <span className="shrink-0 font-medium text-brand-700">{shown ? t("plan.path.hide") : t("plan.path.show")}</span>
          </button>
        )}
        {known.length > 0 && <div id={foldId} hidden={!shown} className="space-y-0.5">{known.map((m) => moduleRow(m, true))}</div>}
      </>
    );
  };
  const list = (title: string, mods: typeof modules, key: string) => (
    // a plain block (not a section): each module is the section (tests and the lesson breadcrumb read them by id)
    <div className="rounded-card border border-slate-200 bg-white px-2 py-2 max-sm:px-1 max-sm:py-1 sm:px-3">
      <h2 className="sr-only">{title}</h2>
      <div className="space-y-0.5">{groupRows(key, mods)}</div>
    </div>
  );

  let body: React.ReactNode;
  if (subject) {
    body = list(subjectLabel(t, profile, subject), bySubject(modules, subject), `subject-${subject}`);
  } else if (groups.length === 0) {
    body = list(t("modules.overview.syllabusTitle"), modules, "all");
  } else {
    body = (
      <>
        {groups.map((g) => (
          <StageCard key={g.stage.id} group={g} current={g.stage.id === stageNow} currentModule={currentModule}
            open={openStages?.has(g.stage.id) ?? false} onToggle={() => setOpenStages((s) => toggle(s ?? new Set(), g.stage.id))}>
            <div className="space-y-0.5">{groupRows(g.stage.id, g.modules)}</div>
          </StageCard>
        ))}
        {ungrouped.length > 0 && list(t("modules.plan.ungrouped"), ungrouped, "ungrouped")}
      </>
    );
  }

  return (
    <div className="flex min-w-0 flex-col gap-3">
      {controlled === undefined && subjects.length > 0 && <SubjectChips subjects={subjects} value={subject} onChange={choose} />}
      <div className="flex flex-col gap-3">{body}</div>
    </div>
  );
}
