"use client";

// Student redesign slice 5 (docs/designs/student-khan-layout.md §2.2, mockup #explore «Экзамены в каталоге»): one tile per
// exam family with listed courses (`GET /catalog/exams`, the cache «Обзор» uses), each to the catalog filtered by that
// family; «Весь каталог» in the heading. Families without courses never come back (UI_CONTRACT §5.2); with none, or when
// the read fails, the section is left out (no empty section). The read starts only when the section comes near the
// screen (it sits below the courses), so the home's first content stays one API round (PERFORMANCE_AUDIT P2).
import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { CATALOG_EXAMS_KEY, CATALOG_EXAMS_OPTIONS, listExams, type ExamFamilyOut } from "@/lib/lms/catalog";
import { CourseMark } from "@/lib/lms/courseIcon";
import { peek, useCached } from "@/lib/lms/swr";
import { cn, focusRing } from "@/components/ui";
import { HOME_GRID } from "./HomeCourseCard";

function familyName(t: (k: string, v?: Record<string, string | number>) => string, family: string): string {
  const k = `exam.family.${family}`;
  const s = t(k);
  return s && s !== k ? s : family.toUpperCase();
}

export function ExamTiles() {
  const { lang, t } = useTranslation();
  const ref = useRef<HTMLDivElement>(null);
  // already known (the top bar's «Обзор» read it): draw at once; else wait until the section is near the screen
  const [near, setNear] = useState(false);
  useEffect(() => {
    if (near) return;
    if (peek<ExamFamilyOut[]>(CATALOG_EXAMS_KEY)) { setNear(true); return; }
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") { setNear(true); return; }
    const io = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) { setNear(true); io.disconnect(); }
    }, { rootMargin: "200px 0px" });
    io.observe(el);
    return () => io.disconnect();
  }, [near]);
  const families = useCached<ExamFamilyOut[]>(near ? CATALOG_EXAMS_KEY : null, listExams, CATALOG_EXAMS_OPTIONS);
  const shown = (families.data ?? []).filter((f) => f.courses.length > 0);
  if (families.data && shown.length === 0) return null;
  if (!families.data && families.error) return null;
  if (!families.data) return <div ref={ref} aria-hidden="true" className="min-h-px" />;
  return (
    <section aria-labelledby="hub-catalog" className="min-w-0 space-y-3 max-sm:space-y-2">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id="hub-catalog" className="text-lg font-semibold leading-7 text-slate-900 max-sm:text-[15px] max-sm:leading-5">{t("home.hub.catalog.title")}</h2>
        <Link href={`/${lang}/courses/catalog`}
          className={cn("inline-flex min-h-11 items-center gap-1 rounded text-sm font-semibold text-brand-700 hover:underline max-sm:text-[13px] sm:min-h-0", focusRing)}>
          {t("student.top.allCatalog")}<ArrowRight aria-hidden="true" className="h-4 w-4" />
        </Link>
      </div>
      <ul className={HOME_GRID}>
        {shown.map((f) => (
          <li key={f.family} className="min-w-0">
            <Link href={`/${lang}/courses/catalog?exam=${f.family}`}
              className={cn("flex min-h-11 items-center gap-3 rounded-card border border-slate-200 bg-white p-4 shadow-sm transition-shadow hover:shadow-md max-sm:rounded-[14px] max-sm:p-3", focusRing)}>
              <span aria-hidden="true" className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-700 max-sm:h-8 max-sm:w-8 [&>svg]:h-5 [&>svg]:w-5">
                <CourseMark course={{ exam_family: f.family, subject: null }} />
              </span>
              <span className="min-w-0">
                <span className="block truncate text-[15px] font-bold leading-5 text-slate-900 max-sm:text-[14px]">{familyName(t, f.family)}</span>
                <span className="block text-[13px] leading-5 text-slate-600 max-sm:text-[12px] max-sm:leading-4">{t("home.hub.catalog.courses", { count: f.courses.length })}</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
