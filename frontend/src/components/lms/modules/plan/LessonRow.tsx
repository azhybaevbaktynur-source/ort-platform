"use client";

// Student step 1 S3 (STUDENT_STEP1_DESIGN §6.2, mock_lessons_*): one row per lesson in the plan: status, the subject
// (or the kind of a test / video / file / link row), the title, the duration and the check chip of the lesson
// («Проверка ›», «Проверка 4/5», ✓ «Проверка 5/5»). A Pro-locked row is muted with a lock and still opens the lesson page
// (§1.10: it says why; no per-row buttons); a row a module rule closes stays a plain line, as before. A plain link opens
// its address in a new tab (the click is its view fact). Teacher courses keep their requirement line and «Отметить как
// выполненное».
import React, { useState } from "react";
import Link from "next/link";
import { Check, ChevronRight, Lock } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { pickLocalized } from "@/lib/lms/localized";
import { recordView, setDone } from "@/lib/lms/modules";
import type { ModuleStudentOut, Subject } from "@/lib/lms/modulesTypes";
import { useCourse } from "@/components/lms/CourseContext";
import { fmtDayMonthTime } from "@/components/lms/home/format";
import { Checkbox, cn, focusRing } from "@/components/ui";
import { ExternalIcon, ItemKindIcon, useItemKindText, useRequirementText } from "../moduleUi";
import { formatDuration, isAccessLocked, isDone, isExempt, isLocked, lessonHref, lessonRoute } from "../lessons";
import { checkLabel, type PlanRef } from "./plan";
import { ContentTypeIcon } from "@/components/lms/SubjectBadge";
import type { ModuleMarkInfo } from "./PlanMarkChip";

export interface PlanCtx {
  base: string;
  courseId: string;
  /** facts may be recorded (not read-only) */
  student: boolean;
  /** the row «Далее» opens */
  nextId: string | null;
  onFact: (moduleId: string, next: ModuleStudentOut) => void;
  onError: (e: unknown) => void;
  /** D5b («Уроки» with a study plan): the module's mark chip, and what tapping it does */
  markOf?: (mod: ModuleStudentOut) => ModuleMarkInfo | null;
  onMark?: (mod: ModuleStudentOut, info: ModuleMarkInfo) => void;
}

export type PlanStatusKind = "done" | "current" | "open" | "locked";

/** ✓ done (filled), ● current, ○ open, 🔒 locked; `word` is read by screen readers only. */
export function PlanStatus({ kind, word }: { kind: PlanStatusKind; word?: string }) {
  const icon = kind === "done"
    ? <span className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-state-done text-white"><Check className="h-3.5 w-3.5" strokeWidth={3} /></span>
    : kind === "current"
      ? <span className="inline-flex h-5 w-5 items-center justify-center rounded-full border-2 border-brand-600"><span className="h-2 w-2 rounded-full bg-brand-600" /></span>
      : kind === "locked"
        ? <span className="inline-flex h-5 w-5 items-center justify-center text-slate-400"><Lock className="h-4 w-4" /></span>
        : <span className="inline-flex h-5 w-5 rounded-full border-2 border-slate-300" />;
  return (
    <span className="inline-flex shrink-0">
      <span aria-hidden="true" className="inline-flex">{icon}</span>
      {word ? <span className="sr-only">{word}</span> : null}
    </span>
  );
}

/** The check chip of a lesson (a span: the row itself is the link). */
function CheckChip({ row, current }: { row: PlanRef; current: boolean }) {
  const { t } = useTranslation();
  const label = checkLabel(row.item.lesson?.check);
  if (!label) return null;
  const base = "inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-[13px] font-medium leading-5";
  if (label.kind === "open") {
    return (
      <span className={cn(base, current ? "bg-brand-50 text-brand-700" : "bg-slate-100 text-slate-700")}>
        {t("modules.plan.check")}<ChevronRight aria-hidden="true" className="h-3.5 w-3.5" />
      </span>
    );
  }
  const text = label.kind === "score" ? t("modules.plan.checkScore", { points: label.points, total: label.total })
    : label.kind === "percent" ? t("modules.plan.checkPercent", { percent: label.percent })
      : t("modules.plan.checkDone");
  const full = label.kind === "done" || label.full;
  return (
    <span className={cn(base, full ? "bg-success-50 text-success-800" : "bg-slate-100 text-slate-700")}>
      {full && <Check aria-hidden="true" className="h-3.5 w-3.5" />}{text}
    </span>
  );
}

export function LessonRow({ row, ctx }: { row: PlanRef; subject: Subject | null; ctx: PlanCtx }) {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const kindText = useItemKindText();
  const reqText = useRequirementText();
  const [busy, setBusy] = useState(false);
  const { mod, item } = row;
  const title = pickLocalized(item.title, lang, course.default_language) || t("modules.untitledItem");
  const locked = isLocked(mod, item);
  const pro = locked && isAccessLocked(item);
  const done = isDone(item);
  const current = !locked && !done && item.id === ctx.nextId;
  const status: PlanStatusKind = done ? "done" : locked ? "locked" : current ? "current" : "open";
  const statusWord = t(`modules.syllabus.status.${done ? "done" : locked ? "locked" : "open"}`);
  const video = (item.kind === "url" && !!item.video) || item.kind === "video";
  const duration = formatDuration(item.duration_s, t);
  // a Pro row (and a locked url row) carries no destination details: never a guessed kind
  const unknownKind = isAccessLocked(item) || (locked && item.kind === "url");
  const req = item.requirement;
  const met = !!req?.met;

  // slice 2 (Khan-style content types): one outlined square in the text colour per kind; a lesson (or a Pro / unknown
  // row) is a page, a video the play triangle, a quiz the pencil; other kinds keep their lucide glyph in the same frame
  const typeTone = locked ? "text-slate-400" : "text-slate-700";
  const mark = video
    ? <ContentTypeIcon type="video" size="lg" className={typeTone} />
    : item.kind === "assignment" && item.link?.assignment_kind === "quiz"
      ? <ContentTypeIcon type="check" size="lg" className={typeTone} />
      : item.kind === "assignment" || (!unknownKind && item.kind !== "page")
        ? <ContentTypeIcon size="lg" className={typeTone}><ItemKindIcon kind={item.kind} assignmentKind={item.link?.assignment_kind ?? null} /></ContentTypeIcon>
        : <ContentTypeIcon type="page" size="lg" className={typeTone} />;

  const meta: React.ReactNode[] = [];
  if (duration) meta.push(<span key="dur" className="tabular-nums">{duration}</span>);
  else if (item.kind === "assignment" && !unknownKind) meta.push(<span key="kind">{kindText(item.kind, item.link?.assignment_kind ?? null)}</span>);

  // the line under the title only when it says something beyond the kind (dates, requirements, why it waits)
  const notes: React.ReactNode[] = [];
  if (item.due_at) notes.push(<span key="due">{t("home.todo.due", { date: fmtDayMonthTime(item.due_at, lang) })}</span>);
  if (req && req.type !== "mark_done") notes.push(<span key="req" className={cn(met && "text-success-800")}>{reqText(req.type, req.threshold)}</span>);
  if (req && req.best_score_percent !== null && req.best_score_percent !== undefined && !met) {
    notes.push(<span key="best">{t("modules.req.best", { percent: Math.round(req.best_score_percent) })}</span>);
  }
  if (locked && mod.state !== "locked" && !isAccessLocked(item)) notes.push(<span key="seq" className="text-slate-700">{t("modules.reason.sequentialItem")}</span>);
  if (isExempt(mod, item)) notes.push(<span key="ex">{t("modules.availableInAssignments")}</span>);

  const external = !locked && item.kind === "url" && !item.video && !!item.link?.url;
  const inner = (
    <>
      <PlanStatus kind={status} word={statusWord} />
      {mark}
      <span className="flex min-w-0 flex-1 flex-col gap-1 sm:flex-row sm:items-center sm:gap-3">
        <span className="min-w-0 sm:flex-1">
          <span className={cn("flex min-w-0 items-center gap-1.5 break-words text-[15px] leading-5",
            current ? "font-semibold text-brand-700" : locked ? "text-slate-500" : "text-slate-900")}>
            <span className="min-w-0">{title}</span>
            {external && <><ExternalIcon /><span className="sr-only">{t("modules.opensNewTab")}</span></>}
          </span>
          {notes.length > 0 && <span className="mt-0.5 flex flex-wrap gap-x-3 gap-y-0.5 text-sm leading-5 text-slate-600">{notes}</span>}
        </span>
        {(meta.length > 0 || item.lesson?.check) && (
          <span className="flex items-center justify-between gap-3 text-sm leading-5 text-slate-500 sm:shrink-0 sm:justify-end">
            <span className="flex items-center gap-3">{meta}</span>
            <CheckChip row={row} current={current} />
          </span>
        )}
      </span>
    </>
  );
  const cls = cn(
    "flex min-h-11 w-full items-center gap-2.5 rounded-xl border px-2 py-2 text-left max-sm:gap-2 sm:gap-3 sm:px-3",
    focusRing, "focus-visible:ring-offset-0",
    // phones (mobile fix, one surface level): the current row is tinted, not a bordered box inside the stage card
    current ? "border-brand-300 bg-white max-sm:border-transparent max-sm:bg-brand-50" : "border-transparent",
  );
  const hover = "hover:bg-slate-50";

  const record = () => {
    if (!ctx.student || locked) return;
    recordView(ctx.courseId, mod.id, item.id).then((m) => ctx.onFact(mod.id, m)).catch(() => undefined);
  };
  const toggleDone = async (value: boolean) => {
    setBusy(true);
    try {
      ctx.onFact(mod.id, await setDone(ctx.courseId, mod.id, item.id, value));
    } catch (e) {
      ctx.onError(e);
    } finally {
      setBusy(false);
    }
  };

  let body: React.ReactNode;
  if (external) {
    body = <a href={item.link!.url!} target="_blank" rel="noopener noreferrer" onClick={record} className={cn(cls, hover)}>{inner}</a>;
  } else if (pro) {
    // §1.10: a Pro lesson still opens its lesson page (the Pro card there); never its target
    body = <Link href={lessonRoute(ctx.base, mod.id, item.id)} className={cn(cls, hover)}>{inner}</Link>;
  } else if (locked || (item.kind === "assignment" && !item.link) || item.kind === "header") {
    body = <div className={cls} aria-disabled={locked ? "true" : undefined}>{inner}</div>;
  } else {
    // a test opens its lobby (and records its view, as the old list did); a lesson and a lesson check the lesson page
    const onClick = ctx.student && item.kind === "assignment" ? record : undefined;
    body = <Link href={lessonHref(ctx.base, row)} onClick={onClick} aria-current={current ? "step" : undefined} className={cn(cls, hover)}>{inner}</Link>;
  }

  if (req?.type !== "mark_done") return <li>{body}</li>;
  return (
    <li className="sm:flex sm:items-center">
      <div className="min-w-0 sm:flex-1">{body}</div>
      <div className="shrink-0 pb-2 pl-12 pr-3 sm:pb-0 sm:pl-2">
        {ctx.student && !locked ? (
          <Checkbox label={t("modules.markDone")} checked={met} disabled={busy} onChange={(e) => void toggleDone(e.target.checked)} />
        ) : (
          <span className={cn("inline-flex min-h-8 items-center gap-1 text-sm", met ? "text-success-800" : "text-slate-600")}>
            {met ? t("modules.req.markedDone") : t("modules.req.mark_done")}
          </span>
        )}
      </div>
    </li>
  );
}
