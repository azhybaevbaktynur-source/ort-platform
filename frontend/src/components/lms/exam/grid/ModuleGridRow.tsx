"use client";

// Redesign S4 (docs/designs/student-khan-layout.md §2.3 «Module row», §3 `ModuleGridRow`; mockup `.mc`): one module of
// the grid. «Модуль N» (the UI prints the number, UI_CONTRACT §3.3) and at most one chip («Пройден», a study-plan mark
// such as «Начните здесь», or «Слабая тема»), the title, «d из t уроков · duration», then one square per lesson in
// studio order, a thin divider and a star per module review. The module holding «Далее» is highlighted in place
// (border, light fill) with a footer: «Урок N · title», the content types with minutes and «Продолжить урок»; the next
// square carries a ring. Nothing is reordered (UI_CONTRACT §2.1). The chevron expands the row into today's lesson rows
// (`LessonRow`: chips, minutes, «Отметить как выполненное»). `#module-{id}` stays the anchor (lesson breadcrumb, menu).
import React, { useId } from "react";
import { ChevronDown } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { pickLocalized } from "@/lib/lms/localized";
import { useCourse } from "@/components/lms/CourseContext";
import { ContentTypeIcon } from "@/components/lms/SubjectBadge";
import { formatDuration, lessonHref } from "@/components/lms/modules/lessons";
import { LessonRow, type PlanCtx } from "@/components/lms/modules/plan/LessonRow";
import { PlanMarkChip, type ModuleMarkInfo } from "@/components/lms/modules/plan/PlanMarkChip";
import type { PlanRef } from "@/components/lms/modules/plan/plan";
import { useLockReasonText } from "@/components/lms/modules/moduleUi";
import { LinkButton, cn, focusRing } from "@/components/ui";
import type { GridSquare, ModuleGrid } from "./grid";
import { LessonSquare } from "./LessonSquare";

export type RowChip =
  | { kind: "done" }
  | { kind: "weak"; info: ModuleMarkInfo }
  | { kind: "mark"; info: ModuleMarkInfo }
  | null;

export function ModuleGridRow({ grid, rows, ctx, chip, onMark, next, open, onToggle, muted = false }: {
  grid: ModuleGrid;
  /** the module's own rows for the expanded list (lessons, unattached checks, tests) */
  rows: PlanRef[];
  ctx: PlanCtx;
  chip: RowChip;
  onMark?: (info: ModuleMarkInfo) => void;
  /** the square «Далее» names, when it is in this module */
  next: GridSquare | null;
  open: boolean;
  onToggle: () => void;
  /** a known or optional module of the study plan (grey title, in place) */
  muted?: boolean;
}) {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const reasonText = useLockReasonText();
  const listId = useId();
  const mod = grid.mod;
  const titleId = `module-${mod.id}-title`;
  const title = pickLocalized(mod.title, lang, course.default_language) || t("modules.untitledModule");
  const locked = mod.state === "locked" || !!mod.access_locked;
  const duration = formatDuration(mod.duration_s, t);
  const meta = [
    mod.access_locked ? t("modules.overview.pro") : grid.total > 0 ? t("exam.grid.lessonsOf", { done: grid.done, count: grid.total }) : "",
    duration,
  ].filter(Boolean).join(" · ");
  const reasons = mod.state === "locked" ? mod.lock_reasons.map((r) => reasonText(r, course.default_language)).filter(Boolean) : [];
  const href = (sq: GridSquare) => lessonHref(ctx.base, { mod: sq.mod, item: sq.item, index: 0 });
  const isNext = !!next;
  const chipNode = chip?.kind === "done"
    ? <span className="inline-flex items-center rounded-full bg-state-done/10 px-2 py-0.5 text-[11px] font-semibold normal-case tracking-normal text-state-done">{t("exam.grid.chip.done")}</span>
    : chip?.kind === "weak"
      ? <button type="button" data-mark="weak" aria-haspopup="dialog" onClick={() => onMark?.(chip.info)}
          className={cn("inline-flex min-h-6 items-center rounded-full bg-danger-50 px-2 text-[11px] font-semibold normal-case tracking-normal text-danger-700 ring-1 ring-inset ring-danger-200 hover:brightness-95", focusRing)}>
          {t("exam.grid.chip.weak")}
        </button>
      : chip?.kind === "mark" && onMark
        ? <PlanMarkChip mark={chip.info.mark} onClick={() => onMark(chip.info)} />
        : null;
  return (
    <article id={`module-${mod.id}`} aria-labelledby={titleId} data-testid="module-row" data-next={isNext ? "true" : undefined}
      className={cn("scroll-mt-[calc(var(--bar-h,0px)+1rem)] rounded-card border bg-white",
        isNext ? "border-2 border-brand-500 bg-gradient-to-b from-brand-50 to-white to-70% shadow-[0_10px_30px_-18px_rgba(0,129,211,0.7)]" : "border-slate-200")}>
      <div className={cn("grid gap-x-6 gap-y-2.5 p-3.5 sm:p-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,22rem)] lg:items-center lg:px-5")}>
        <div className="flex min-w-0 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2 text-[11px] font-semibold uppercase leading-5 tracking-[0.05em] text-slate-500 sm:text-[12px]">
            <span>{t("modules.lesson.moduleEyebrow", { n: mod.number || 1 })}</span>
            {chipNode && <span className="inline-flex normal-case tracking-normal">{chipNode}</span>}
          </div>
          <h3 id={titleId} className={cn("break-words text-[14px] font-semibold leading-5 sm:text-[15.5px]", locked || muted ? "text-slate-600" : "text-slate-900")}>
            {title}
          </h3>
          {meta && <p className="text-[11.5px] leading-4 tabular-nums text-slate-500 sm:text-[12.5px]">{meta}</p>}
          {reasons.length > 0 && <p className="text-[12.5px] leading-4 text-slate-600">{reasons.join(" · ")}</p>}
        </div>
        <div className="flex min-w-0 items-start gap-2">
          <div role="list" aria-label={t("exam.grid.squaresLabel", { n: mod.number || 1 })} className="flex min-w-0 flex-1 flex-wrap items-center gap-[5px] sm:gap-1.5">
            {grid.lessons.map((sq) => (
              <span role="listitem" key={sq.item.id} className="inline-flex">
                <LessonSquare sq={sq} href={href(sq)} isNext={next?.item.id === sq.item.id} />
              </span>
            ))}
            {grid.reviews.length > 0 && grid.lessons.length > 0 && <span aria-hidden="true" className="mx-0.5 h-[18px] w-px bg-slate-200" />}
            {grid.reviews.map((sq) => (
              <span role="listitem" key={sq.item.id} className="inline-flex">
                <LessonSquare sq={sq} href={href(sq)} isNext={next?.item.id === sq.item.id} />
              </span>
            ))}
          </div>
          <button type="button" onClick={onToggle} aria-expanded={open} aria-controls={listId}
            aria-label={`${open ? t("exam.grid.hideLessons") : t("exam.grid.showLessons")}: ${title}`}
            className={cn("-my-1 -mr-1 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-100", focusRing, "focus-visible:ring-offset-0")}>
            <ChevronDown aria-hidden="true" className={cn("h-4 w-4 transition-transform", open && "rotate-180")} />
          </button>
        </div>
        {next && <NextFooter sq={next} href={href(next)} />}
      </div>
      <div id={listId} hidden={!open} className="border-t border-slate-100 px-1.5 py-1.5 sm:px-3">
        {open && (rows.length === 0
          ? <p className="px-2 py-2 text-sm leading-5 text-slate-600">{t("modules.noItemsStudent")}</p>
          : <ul className="space-y-0.5">{rows.map((r) => <LessonRow key={r.item.id} row={r} subject={mod.subject ?? null} ctx={ctx} />)}</ul>)}
      </div>
    </article>
  );
}

/** «Далее» in place: «Урок N · title», the content types with minutes (video, text, check) and «Продолжить урок». */
function NextFooter({ sq, href }: { sq: GridSquare; href: string }) {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const name = pickLocalized(sq.item.title, lang, course.default_language) || t("modules.untitledItem");
  const heading = sq.kind === "review" ? `${t("exam.grid.review")} · ${name}` : t("exam.grid.tip.lesson", { n: sq.n, title: name });
  const textS = Math.max(0, sq.duration_s - sq.video_s);
  const types: React.ReactNode[] = [];
  if (sq.kind === "review") {
    types.push(<span key="r" className="inline-flex items-center gap-1.5"><ContentTypeIcon type="review" size="sm" className="text-slate-600" />{t("exam.grid.next.review")}</span>);
  } else {
    if (sq.video_s > 0) types.push(<span key="v" className="inline-flex items-center gap-1.5"><ContentTypeIcon type="video" size="sm" className="text-slate-600" />{t("exam.grid.next.video", { duration: formatDuration(sq.video_s, t) })}</span>);
    if (textS > 0 || sq.video_s === 0) {
      const d = formatDuration(textS, t);
      types.push(<span key="t" className="inline-flex items-center gap-1.5"><ContentTypeIcon type="page" size="sm" className="text-slate-600" />{d ? t("exam.grid.next.text", { duration: d }) : t("modules.plan.lesson")}</span>);
    }
    if (sq.check) {
      types.push(<span key="c" className="inline-flex items-center gap-1.5"><ContentTypeIcon type="check" size="sm" className="text-slate-600" />
        {sq.questions ? t("exam.grid.next.check", { count: sq.questions }) : t("exam.grid.next.checkPlain")}</span>);
    }
  }
  return (
    <div data-testid="next-footer" className="flex flex-col gap-3 border-t border-slate-200 pt-3 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between lg:col-span-2">
      <div className="min-w-0">
        <span className="block text-[11.5px] font-bold uppercase tracking-[0.07em] text-brand-700">{t("exam.next.eyebrow")}</span>
        <p className="mt-0.5 break-words text-[15px] font-semibold leading-5 text-slate-900 sm:text-[16px]">{heading}</p>
        {types.length > 0 && <p className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12.5px] leading-5 text-slate-600">{types}</p>}
      </div>
      <LinkButton href={href} className="w-full shrink-0 sm:w-auto">
        {t("course.overview.continueLesson")}
      </LinkButton>
    </div>
  );
}
