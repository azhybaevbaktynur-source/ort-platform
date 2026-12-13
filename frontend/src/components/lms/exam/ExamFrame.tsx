"use client";

// Exam space E2 (docs/designs/exam-space.md B.1, C.3; mock_exam_space_{1440,375}; MOBILE_REVIEW_2026-12 §3.4):
// the frame of one exam space, above every page of the exam (for a student; one course
// per exam: the lessons are the exam's own). It replaces `CourseFrame` there; every other course keeps `CourseFrame`.
//
// - `full` (the five tab pages): the exam's mark, its title and the family line («Общереспубликанское тестирование ·
//   основной тест», from the dictionary by `exam_family`, none for a family without one), then the tabs.
// - `compact` (object pages: a lesson, a lobby, a result): the title as a link to Сегодня, then the tabs with the
//   parent tab current.
// - Below 1024 px the shell's top bar names the exam, so the tabs follow directly (the title appears once on phones).
// - Tabs: links in `<nav aria-label>` with `aria-current="page"`, 44 px targets. Redesign S1 (UI_CONTRACT §4): five
//   tabs; below 640 px an icon row with 12 px labels in five equal cells across the full screen width (the header
//   bleeds over the page gutter; nothing scrolls sideways at 360 px in ru and ky), text tabs from 640 px (the strip
//   scrolls inside itself if it ever runs out of room, never the page). Lucide icons until the redesign's icon slice.
import React, { useEffect, useRef } from "react";
import Link from "next/link";
import { Award, BookOpen, ChartLine, ClipboardList, House, RotateCcw, type LucideIcon } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import type { ExamTab, ExamTabKey, ExamTabsResult } from "@/lib/lms/examTabs";
import { pickLocalized } from "@/lib/lms/localized";
import type { LocalizedText } from "@/lib/lms/types";
import { cn, focusRing } from "@/components/ui";

export interface ExamFrameExam {
  id: string;
  title: LocalizedText;
  default_language: "en" | "ky" | "ru";
  exam_family?: string | null;
}

const TAB_ICON: Record<ExamTabKey, LucideIcon> = {
  today: House, lessons: BookOpen, tests: ClipboardList, review: RotateCcw, progress: ChartLine,
};

function ExamTabsNav({ tabs, className }: { tabs: ExamTab[]; className?: string }) {
  const { t } = useTranslation();
  const navRef = useRef<HTMLElement>(null);
  const activeKey = tabs.find((x) => x.active)?.key ?? null;
  useEffect(() => {
    const nav = navRef.current;
    const el = nav?.querySelector<HTMLElement>('[aria-current="page"]');
    if (!nav || !el) return;
    if (el.offsetLeft < nav.scrollLeft) nav.scrollLeft = Math.max(0, el.offsetLeft - 16);
    else if (el.offsetLeft + el.offsetWidth > nav.scrollLeft + nav.clientWidth) nav.scrollLeft = el.offsetLeft + el.offsetWidth - nav.clientWidth + 16;
  }, [activeKey]);
  return (
    <nav ref={navRef} aria-label={t("exam.tabs.label")}
      className={cn("sm:-mx-1 sm:overflow-x-auto sm:overscroll-x-contain sm:[scrollbar-width:none]", className)}>
      <ul className="grid auto-cols-fr grid-flow-col sm:flex sm:min-w-max sm:gap-1 sm:px-1">
        {tabs.map((tab) => {
          const Icon = TAB_ICON[tab.key];
          return (
            <li key={tab.key} className="min-w-0">
              <Link href={tab.href} aria-current={tab.active ? "page" : undefined}
                className={cn("relative flex min-h-14 flex-col items-center justify-center gap-0.5 rounded-t-lg px-0 pb-1.5 pt-1 text-[12px] font-medium leading-4 tracking-[-0.025em] transition-colors",
                  "sm:inline-flex sm:min-h-11 sm:flex-row sm:whitespace-nowrap sm:px-3 sm:py-0 sm:text-ui sm:font-semibold sm:tracking-normal",
                  focusRing, "focus-visible:ring-offset-0",
                  tab.active
                    ? "text-brand-800 after:absolute after:inset-x-2 after:bottom-0 after:h-[3px] after:rounded-full after:bg-brand-600"
                    : "text-slate-600 hover:bg-slate-50 hover:text-slate-900")}>
                <Icon aria-hidden="true" className="h-5 w-5 shrink-0 sm:hidden" />
                <span className="max-w-full truncate sm:overflow-visible">{tab.label}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

/** The family line of the exam («Общереспубликанское тестирование · основной тест»), or "" without one. */
function useFamilyLine(family: string | null | undefined): string {
  const { t } = useTranslation();
  if (!family) return "";
  const key = `exam.frame.subtitle.${family}`;
  const s = t(key);
  return s && s !== key ? s : "";
}

export function ExamFrame({ exam, tabs }: { exam: ExamFrameExam; tabs: ExamTabsResult }) {
  const { lang, t } = useTranslation();
  const title = pickLocalized(exam.title, lang, exam.default_language) || t("courses.list.untitled");
  const line = useFamilyLine(exam.exam_family);
  if (tabs.variant === "compact") {
    return (
      <header className="mb-4 border-b border-slate-200 max-sm:-mx-page sm:mb-6">
        <p className="hidden min-w-0 lg:block">
          <Link href={`/${lang}/courses/${exam.id}`}
            className={cn("inline-block max-w-full truncate rounded text-base font-semibold leading-6 text-slate-900 hover:text-brand-700 sm:text-lg sm:leading-7", focusRing)}>
            {title}
          </Link>
        </p>
        <ExamTabsNav tabs={tabs.tabs} className="lg:mt-1" />
      </header>
    );
  }
  return (
    <header className="mb-4 border-b border-slate-200 max-sm:-mx-page sm:mb-6">
      {/* not a heading: each tab page has its own h1 */}
      <div className="mb-3 hidden items-center gap-3 lg:flex">
        <span aria-hidden="true" className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-100 text-brand-700">
          <Award className="h-5 w-5" />
        </span>
        <div className="min-w-0">
          <p className="break-words text-title font-bold text-slate-900">{title}</p>
          {line && <p className="mt-0.5 break-words text-meta text-slate-600">{line}</p>}
        </div>
      </div>
      <ExamTabsNav tabs={tabs.tabs} />
    </header>
  );
}
