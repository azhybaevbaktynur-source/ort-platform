"use client";

// Redesign S4 (docs/designs/student-khan-layout.md §2.3, §3 `CourseMenu`, §8.5 feature map; mockup `.cm`): the course
// menu. «Мой план» when the student has a plan, then each part with its subject colour dot and module count and its
// modules as links with a done tick, the current dot or a lock; at the bottom «Материалы курса» (announcements, files,
// teachers, leave the course: gaps of the feature map closed here).
// Brand rework Phase 2 (docs/designs/brand-rework.md, preview v4): no course title and counts on top (the page header
// and the progress card say them: one place per fact), a colour dot instead of the subject tile (the list beside it
// has the tile), no course-order numbers (they jumped inside subject groups), sentence-case «Материалы курса».
// - On «Уроки» a module link scrolls to its grid row (`#module-{id}`) and a part heading to its part (`#part-{subject}`,
//   the old `?subject=` filter as an anchor). On a lesson page the links go to «Уроки» and the current module is
//   expanded to its lessons (the current lesson marked) and its review.
// - Inline from 1024 px (scrolls with the page, not sticky); in a sheet below (`CourseMenuSheet`).
import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Check, ChevronRight, Lock, LogOut, Megaphone, FolderOpen, Users, Map as MapIcon } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { useAuth } from "@/lib/auth-context";
import { listPeople } from "@/lib/lms/courses";
import { pickLocalized } from "@/lib/lms/localized";
import { subjectLabel, useProfile } from "@/lib/lms/profile";
import type { StaffPublicOut } from "@/lib/lms/types";
import { useCourse } from "@/components/lms/CourseContext";
import { LeaveCourseDialog } from "@/components/lms/home/LeaveCourseLink";
import { SubjectDot } from "@/components/lms/modules/plan/SubjectChips";
import { lessonHref } from "@/components/lms/modules/lessons";
import { Sheet, Skeleton, cn, focusRing } from "@/components/ui";
import type { ModuleGrid, ModuleRef, PartGroup } from "./grid";
import { moduleRefLabel } from "./moduleLabel";
import { SquareGlyph, squareClasses } from "./LessonSquare";

export interface CourseMenuData {
  /** parts in studio order, each with its module grids */
  parts: PartGroup<ModuleGrid>[];
  modulesTotal: number;
  lessonsTotal: number;
  /** the module holding «Далее» (the current dot) */
  currentModuleId: string | null;
  /** «Мой план»: the plan's «Начните здесь» module (subject and number inside it; `n` 0 with a plan and no such
   * module); null without a plan */
  planStart: ModuleRef | null;
}

/** On «Уроки»: where a menu link jumps (the page scrolls there and keeps `?subject=` in the address). */
export type MenuJump = { kind: "module"; id: string } | { kind: "part"; subject: string };

export function CourseMenu({ data, mode, expandModuleId = null, currentItemId = null, onNavigate, onJump, className }: {
  data: CourseMenuData;
  /** `lessons`: links scroll inside «Уроки» (`onJump`); `lesson`: links go to «Уроки», the current module expanded */
  mode: "lessons" | "lesson";
  expandModuleId?: string | null;
  currentItemId?: string | null;
  /** a link was followed (the sheet closes) */
  onNavigate?: () => void;
  onJump?: (to: MenuJump) => void;
  className?: string;
}) {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const profile = useProfile();
  const base = `/${lang}/courses/${course.id}`;
  const lessonsUrl = `${base}/lessons`;
  /** a link inside «Уроки» scrolls in place; elsewhere it opens «Уроки» at that place */
  const jump = (to: MenuJump) => (e: React.MouseEvent) => {
    onNavigate?.();
    if (mode !== "lessons" || !onJump) return;
    e.preventDefault();
    onJump(to);
  };
  const link = cn("flex min-h-10 items-center gap-2.5 rounded-[10px] px-2.5 py-1.5 text-left text-[13.5px] leading-5 text-slate-700 hover:bg-slate-100", focusRing, "focus-visible:ring-offset-0");
  return (
    <nav aria-label={t("exam.grid.menu.label")} data-testid="course-menu" className={cn("min-w-0", className)}>
      {data.planStart !== null && (
        <Link href={`${base}/plan`} onClick={onNavigate} className={cn(link, "mb-1 bg-brand-50 font-semibold text-brand-800")}>
          <MapIcon aria-hidden="true" className="h-5 w-5 shrink-0 text-brand-700" />
          <span className="min-w-0 flex-1">
            <span className="block">{t("modules.plan.myPlan")}</span>
            {data.planStart.n > 0 && <span className="block text-[11.5px] font-medium leading-4 text-slate-500">{t("exam.grid.menu.planStart", { module: moduleRefLabel(t, profile, data.planStart) })}</span>}
          </span>
        </Link>
      )}
      {data.parts.map((part) => {
        const key = part.key;
        const heading = part.subject ? subjectLabel(t, profile, part.subject) : null;
        return (
          <div key={key} className="mt-1 first:mt-0">
            {heading && (
              <Link href={`${lessonsUrl}?subject=${encodeURIComponent(key)}#part-${key}`} onClick={jump({ kind: "part", subject: key })}
                className={cn("flex min-h-10 items-center gap-2.5 rounded-[10px] px-2.5 pb-1 pt-2 font-semibold text-slate-900 hover:bg-slate-100", focusRing, "focus-visible:ring-offset-0")}>
                <SubjectDot subject={part.subject} />
                <span className="min-w-0 flex-1 break-words text-[14px] leading-5">{heading}</span>
                <span className="shrink-0 text-[12px] font-semibold tabular-nums text-slate-500">{part.modules.length}</span>
              </Link>
            )}
            <ol className="flex flex-col gap-px">
              {part.modules.map((g) => {
                const m = g.mod;
                const current = m.id === data.currentModuleId;
                const locked = m.state === "locked" || !!m.access_locked;
                const expanded = mode === "lesson" && m.id === expandModuleId;
                const name = pickLocalized(m.title, lang, course.default_language) || t("modules.untitledModule");
                const status = g.finished
                  ? <span className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-state-done text-white"><Check aria-hidden="true" className="h-3 w-3" strokeWidth={3.2} /></span>
                  : locked
                    ? <Lock aria-hidden="true" className="h-4 w-4 shrink-0 text-slate-400" />
                    : current
                      ? <span aria-hidden="true" className="mx-1 h-2 w-2 shrink-0 rounded-full bg-brand-600" />
                      : <span aria-hidden="true" className="h-4 w-4 shrink-0" />;
                const word = g.finished ? t("exam.grid.chip.done") : locked ? t("exam.grid.state.locked") : null;
                return (
                  <li key={m.id}>
                    <Link href={`${lessonsUrl}#module-${m.id}`} onClick={jump({ kind: "module", id: m.id })} aria-current={current ? "true" : undefined}
                      className={cn(link, "pl-[26px]", current && "bg-brand-50 font-semibold text-brand-800 hover:bg-brand-50", expanded && "font-semibold")}>
                      <span className={cn("min-w-0 flex-1 break-words", locked && !g.finished && "text-slate-600")}>{name}</span>
                      {status}
                      {word && <span className="sr-only">{word}</span>}
                    </Link>
                    {expanded && <ModuleLessons grid={g} currentItemId={currentItemId} base={base} onNavigate={onNavigate} />}
                  </li>
                );
              })}
            </ol>
          </div>
        );
      })}
      <Materials onNavigate={onNavigate} />
    </nav>
  );
}

/** A lesson page: the current module's lessons and its review, the current one marked. */
function ModuleLessons({ grid, currentItemId, base, onNavigate }: {
  grid: ModuleGrid; currentItemId: string | null; base: string; onNavigate?: () => void;
}) {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const rows = [...grid.lessons, ...grid.reviews];
  if (rows.length === 0) return null;
  return (
    <ol data-testid="menu-lessons" className="mb-1.5 ml-[30px] mt-0.5 flex flex-col gap-px border-l-2 border-slate-200 pl-1">
      {rows.map((sq) => {
        const here = sq.item.id === currentItemId;
        const name = pickLocalized(sq.item.title, lang, course.default_language) || t("modules.untitledItem");
        const label = sq.kind === "review" ? t("exam.grid.review") : name;
        return (
          <li key={sq.item.id}>
            <Link href={lessonHref(base, { mod: sq.mod, item: sq.item, index: 0 })} onClick={onNavigate} aria-current={here ? "page" : undefined}
              className={cn("flex min-h-9 items-center gap-2 rounded-lg px-2.5 py-1 text-[12.5px] leading-5", focusRing, "focus-visible:ring-offset-0",
                here ? "bg-brand-50 font-semibold text-brand-800" : "text-slate-700 hover:bg-slate-100")}>
              <span className="min-w-0 flex-1 break-words">{label}</span>
              <span aria-hidden="true" className={cn("inline-flex h-3 w-3 shrink-0 items-center justify-center rounded-[3px] border-[1.5px]", squareClasses(sq.state, sq.kind === "review"))}>
                {sq.kind === "review" && <SquareGlyph state={sq.state} review className="h-full w-full" />}
              </span>
            </Link>
          </li>
        );
      })}
    </ol>
  );
}

/** «Материалы курса» (feature map §8.5): announcements, files, teachers (a sheet), leaving the course. */
function Materials({ onNavigate }: { onNavigate?: () => void }) {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const { userProfile } = useAuth();
  const [teachers, setTeachers] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const base = `/${lang}/courses/${course.id}`;
  const row = cn("flex min-h-10 w-full items-center gap-2.5 rounded-[10px] px-2.5 py-1.5 text-left text-[13.5px] leading-5 text-slate-700 hover:bg-slate-100", focusRing, "focus-visible:ring-offset-0");
  const title = pickLocalized(course.title, lang, course.default_language);
  return (
    <div className="mt-3 border-t border-slate-200 pt-3">
      <p className="px-2.5 pb-1 text-[12.5px] font-medium text-slate-500">{t("exam.grid.menu.materials")}</p>
      <ul className="flex flex-col gap-px">
        <li><Link href={`${base}/announcements`} onClick={onNavigate} className={row}><Megaphone aria-hidden="true" className="h-4 w-4 shrink-0 text-slate-500" />{t("course.overview.announcements")}</Link></li>
        <li><Link href={`${base}/files`} onClick={onNavigate} className={row}><FolderOpen aria-hidden="true" className="h-4 w-4 shrink-0 text-slate-500" />{t("exam.grid.menu.files")}</Link></li>
        <li>
          <button type="button" onClick={() => setTeachers(true)} aria-haspopup="dialog" className={row}>
            <Users aria-hidden="true" className="h-4 w-4 shrink-0 text-slate-500" />
            <span className="min-w-0 flex-1">{t("course.overview.teachers")}</span>
            <ChevronRight aria-hidden="true" className="h-4 w-4 shrink-0 text-slate-400" />
          </button>
        </li>
        {!userProfile?.is_test_student && (
          <li>
            <button type="button" onClick={() => setLeaving(true)} className={cn(row, "text-slate-600 hover:text-danger-700")}>
              <LogOut aria-hidden="true" className="h-4 w-4 shrink-0" />{t("courses.home.leave")}
            </button>
          </li>
        )}
      </ul>
      <TeachersSheet open={teachers} onClose={() => setTeachers(false)} />
      <LeaveCourseDialog courseId={course.id} courseTitle={title} open={leaving} onCancel={() => setLeaving(false)} />
    </div>
  );
}

function TeachersSheet({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useTranslation();
  const { course } = useCourse();
  const platform = !!course.is_platform_course;
  const [names, setNames] = useState<string[] | null>(null);
  useEffect(() => {
    if (!open || platform || names !== null) return;
    let alive = true;
    listPeople(course.id, { limit: 20 }).then(
      (p) => { if (alive) setNames((p.items as StaffPublicOut[]).filter((r) => r.role === "teacher" && r.display_name).map((r) => r.display_name)); },
      () => { if (alive) setNames([]); },
    );
    return () => { alive = false; };
  }, [open, platform, names, course.id]);
  const list = platform ? null : names;
  return (
    <Sheet open={open} onClose={onClose} title={t("exam.grid.menu.teachersTitle")}>
      <div className="px-1 pb-2 text-body text-slate-800">
        {platform ? (
          <p>{t("courses.home.provider")}: {t("courses.home.providerPlatform")}</p>
        ) : list === null ? (
          <Skeleton className="h-5 w-40" />
        ) : list.length > 0 ? (
          <ul className="space-y-1">{list.map((n, i) => <li key={i} className="break-words">{n}</li>)}</ul>
        ) : (
          <p>{course.owner_display_name || t("exam.grid.menu.noTeachers")}</p>
        )}
      </div>
    </Sheet>
  );
}

/** The menu in a side sheet (below 1024 px). */
export function CourseMenuSheet({ open, onClose, children }: { open: boolean; onClose: () => void; children: React.ReactNode }) {
  const { t } = useTranslation();
  return (
    <Sheet open={open} onClose={onClose} title={t("exam.grid.menu.button")}
      className="m-0 mr-auto h-[100dvh] max-h-[100dvh] w-[min(22rem,calc(100vw-2.5rem))] rounded-none rounded-r-2xl sm:m-0 sm:mr-auto sm:h-[100dvh] sm:max-h-[100dvh] sm:w-[22rem] sm:max-w-[22rem] sm:rounded-none sm:rounded-r-2xl">
      {children}
    </Sheet>
  );
}
