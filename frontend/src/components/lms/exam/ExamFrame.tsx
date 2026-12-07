"use client";

// Exam space E2 (docs/phases/EXAM_SPACE_DESIGN.md B.1, C.3; mock_exam_space_{1440,375}; MOBILE_REVIEW_2026-12 §3.4):
// the frame of one exam space, above every page of the exam and of its lesson courses' object pages (for a student
// with `features.exam_space`). It replaces `CourseFrame` there; every other course keeps `CourseFrame`.
//
// - `full` (the four tab pages): the exam's mark, its title and the family line («Общереспубликанское тестирование ·
//   основной тест», from the dictionary by `exam_family`, none for a family without one), then the tabs.
// - `compact` (object pages: a lesson, a lobby, a result): the title as a link to Сегодня, then the tabs with the
//   parent tab current.
// - Below 1024 px the shell's top bar names the exam, so the tabs follow directly (the title appears once on phones).
// - Tabs: links in `<nav aria-label>` with `aria-current="page"`, 44 px targets, the strip scrolls sideways inside
//   itself on a narrow phone (never the page) and keeps the current tab in view.
import React, { useEffect, useRef } from "react";
import Link from "next/link";
import { Award } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import type { ExamTab, ExamTabsResult } from "@/lib/lms/examTabs";
import { pickLocalized } from "@/lib/lms/localized";
import type { LocalizedText } from "@/lib/lms/types";
import { cn, focusRing } from "@/components/ui";

export interface ExamFrameExam {
  id: string;
  title: LocalizedText;
  default_language: "en" | "ky" | "ru";
  exam_family?: string | null;
}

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
      className={cn("-mx-1 overflow-x-auto overscroll-x-contain [scrollbar-width:none]", className)}>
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
      <header className="mb-4 border-b border-slate-200 sm:mb-6">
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
    <header className="mb-4 border-b border-slate-200 sm:mb-6">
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
