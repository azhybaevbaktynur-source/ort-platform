"use client";

// Exam space E2 (docs/designs/exam-space.md B.1, C.3; mock_exam_space_{1440,375}; MOBILE_REVIEW_2026-12 §3.4):
// the frame of one exam space, above every page of the exam (for a student; one course
// per exam: the lessons are the exam's own). It replaces `CourseFrame` there; every other course keeps `CourseFrame`.
//
// - `full` (the five tab pages): the exam's mark, its title and the family line («Общереспубликанское тестирование ·
//   основной тест», from the dictionary by `exam_family`, none for a family without one), then the tabs.
// - `compact` (object pages: a lesson, a lobby, a result): the title as a link to Сегодня, then the tabs with the
//   parent tab current.
// - Redesign slice 3: the student top bar no longer names the exam, so the title line shows at every width.
// - Tabs: links in `<nav aria-label>` with `aria-current="page"`, 44 px targets. Redesign S1 (UI_CONTRACT §4): five
//   tabs; text tabs from 640 px (the strip scrolls inside itself if it ever runs out of room, never the page). Slice 3
//   (owner Q6, 2026-12-13): below 640 px the five tabs are a fixed bottom icon row, 56 px, icons 20 px over 12 px
//   labels in five equal cells (`ExamTabBar`, rendered after the page so its spacer keeps the end of the page clear);
//   it replaces the global phone bottom bar, and there is no bottom bar outside a course.
import React, { useEffect, useRef } from "react";
import Link from "next/link";
import type { Icon } from "@phosphor-icons/react";
import { ArrowCounterClockwiseIcon } from "@phosphor-icons/react/dist/csr/ArrowCounterClockwise";
import { BookOpenIcon } from "@phosphor-icons/react/dist/csr/BookOpen";
import { ChartLineUpIcon } from "@phosphor-icons/react/dist/csr/ChartLineUp";
import { ExamIcon } from "@phosphor-icons/react/dist/csr/Exam";
import { SunHorizonIcon } from "@phosphor-icons/react/dist/csr/SunHorizon";
import { CourseMark } from "@/lib/lms/courseIcon";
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
  /** ORT subject tests §3.6: a subject test course (the family line says «предметный тест») */
  subject_course?: boolean;
}

/** Below 640 px: one equal cell per tab (five; three in a subject test course without lessons). */
const BAR_COLS: Record<number, string> = { 3: "grid-cols-3", 4: "grid-cols-4", 5: "grid-cols-5" };

/** Brand rework Phase 2: Phosphor; the current tab's glyph is duotone. */
const TAB_ICON: Record<ExamTabKey, Icon> = {
  today: SunHorizonIcon, lessons: BookOpenIcon, tests: ExamIcon, review: ArrowCounterClockwiseIcon, progress: ChartLineUpIcon,
};

function useKeepActiveInView(activeKey: string | null) {
  const navRef = useRef<HTMLElement>(null);
  useEffect(() => {
    const nav = navRef.current;
    const el = nav?.querySelector<HTMLElement>('[aria-current="page"]');
    if (!nav || !el) return;
    if (el.offsetLeft < nav.scrollLeft) nav.scrollLeft = Math.max(0, el.offsetLeft - 16);
    else if (el.offsetLeft + el.offsetWidth > nav.scrollLeft + nav.clientWidth) nav.scrollLeft = el.offsetLeft + el.offsetWidth - nav.clientWidth + 16;
  }, [activeKey]);
  return navRef;
}

/** From 640 px: the text tabs under the title. */
function ExamTabsNav({ tabs, className }: { tabs: ExamTab[]; className?: string }) {
  const { t } = useTranslation();
  const navRef = useKeepActiveInView(tabs.find((x) => x.active)?.key ?? null);
  return (
    <nav ref={navRef} aria-label={t("exam.tabs.label")}
      className={cn("-mx-1 hidden overflow-x-auto overscroll-x-contain [scrollbar-width:none] sm:block", className)}>
      <ul className="flex min-w-max gap-1 px-1">
        {tabs.map((tab) => (
          <li key={tab.key}>
            <Link href={tab.href} aria-current={tab.active ? "page" : undefined}
              className={cn("relative inline-flex min-h-11 items-center whitespace-nowrap rounded-t-lg px-3 text-ui font-semibold transition-colors",
                focusRing, "focus-visible:ring-offset-0",
                tab.active
                  ? "text-brand-800 after:absolute after:inset-x-2 after:bottom-0 after:h-[3px] after:rounded-full after:bg-brand-600"
                  : "text-slate-600 hover:bg-slate-50 hover:text-slate-900")}>
              {tab.label}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}

/**
 * Below 640 px: the five tabs as a fixed bottom icon row (56 px plus the safe area; icons 20 px, labels 12 px, §8.3),
 * and a spacer of the same height so the row never covers the end of the page. Render it after the page's content.
 */
export function ExamTabBar({ tabs }: { tabs: ExamTabsResult }) {
  const { t } = useTranslation();
  return (
    <>
      <div aria-hidden="true" className="h-[calc(56px+env(safe-area-inset-bottom))] sm:hidden" />
      <nav aria-label={t("exam.tabs.label")} data-course-tabbar
        className="fixed inset-x-0 bottom-0 z-30 border-t border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] sm:hidden">
        <ul className={cn("mx-auto grid h-14 max-w-xl", BAR_COLS[tabs.tabs.length] ?? "grid-cols-5")}>
          {tabs.tabs.map((tab) => {
            const Icon = TAB_ICON[tab.key];
            return (
              <li key={tab.key} className="min-w-0">
                <Link href={tab.href} aria-current={tab.active ? "page" : undefined}
                  className={cn("relative flex h-14 flex-col items-center justify-center gap-0.5 px-0 text-[12px] font-medium leading-4 tracking-[-0.05em]",
                    focusRing, "focus-visible:ring-offset-0",
                    tab.active
                      ? "text-brand-800 before:absolute before:inset-x-3 before:top-0 before:h-[3px] before:rounded-b-full before:bg-brand-600"
                      : "text-slate-600 hover:text-slate-900")}>
                  <Icon aria-hidden="true" weight={tab.active ? "duotone" : "regular"} className={cn("h-[22px] w-[22px] shrink-0", tab.active ? "text-brand-600" : "text-slate-500")} />
                  <span className="max-w-full truncate">{tab.label}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
    </>
  );
}

/** The family line of the exam («Общереспубликанское тестирование · основной тест»), or "" without one. */
function useFamilyLine(family: string | null | undefined, subject = false): string {
  const { t } = useTranslation();
  if (!family) return "";
  const key = `exam.frame.subtitle.${family}${subject ? "Subject" : ""}`;
  const s = t(key);
  return s && s !== key ? s : "";
}

export function ExamFrame({ exam, tabs }: { exam: ExamFrameExam; tabs: ExamTabsResult }) {
  const { lang, t } = useTranslation();
  const title = pickLocalized(exam.title, lang, exam.default_language) || t("courses.list.untitled");
  const line = useFamilyLine(exam.exam_family, !!exam.subject_course);
  if (tabs.variant === "compact") {
    return (
      <header className="mb-4 border-b border-slate-200 pb-2 sm:mb-6 sm:pb-0">
        <p className="min-w-0">
          <Link href={`/${lang}/courses/${exam.id}`}
            className={cn("inline-block max-w-full truncate rounded text-base font-semibold leading-6 text-slate-900 hover:text-brand-700 sm:text-lg sm:leading-7", focusRing)}>
            {title}
          </Link>
        </p>
        <ExamTabsNav tabs={tabs.tabs} className="sm:mt-1" />
      </header>
    );
  }
  return (
    <header className="mb-4 border-b border-slate-200 pb-3 sm:mb-6 sm:pb-0">
      {/* not a heading: each tab page has its own h1 */}
      <div className="flex items-center gap-2.5 sm:mb-3 sm:gap-3">
        {/* the exam's identity tile (brand rework: the course mark, duotone, on a light Лазурит tint) */}
        <span aria-hidden="true" className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600 sm:h-11 sm:w-11">
          <CourseMark course={{ exam_family: exam.exam_family ?? null, subject: null }} className="h-6 w-6 sm:h-7 sm:w-7" />
        </span>
        <div className="min-w-0">
          <p className="break-words text-[18px] font-bold leading-6 text-slate-900 sm:text-title">{title}</p>
          {line && <p className="mt-0.5 break-words text-[12px] leading-4 text-slate-600 sm:text-meta">{line}</p>}
        </div>
      </div>
      <ExamTabsNav tabs={tabs.tabs} />
    </header>
  );
}
