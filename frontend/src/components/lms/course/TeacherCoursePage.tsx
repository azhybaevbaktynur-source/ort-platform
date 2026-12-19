"use client";

// Phase 8c S2 (PHASE_8C_DESIGN §3): the teacher Course page. General courses: the module outline (`ModuleOutlineEditor`)
// with one collapsed "Not in modules" row last. R5: the page `<h1>` is «Содержание» (the course is named in its menu); no dashboard
// cards, no About card.
// UX rework D (UR-4): what waits for grading is all that sits beside the outline: a right column from `xl`, one line link
// above it below `xl`, nothing when nothing waits. The join code moved to People.
// Teacher outline 2026-12-13 (owner, PRODUCT_DECISIONS «Owner 2026-12-13»): no tab row any more (FB8-5's Exams /
// Structure / Assignments). Content is the module outline for every course, ORT included; tests and assignments are
// their own sidebar link («Тесты», `/assignments`). Old links keep working: `?tab=structure` is dropped (the outline
// is here), `?tab=exams` and the ORT exam list's `?new=1` go to the Tests page.
import React, { useCallback, useEffect, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { AlertTriangle } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { contentLinksLine, getContentLinks, type ContentLinks } from "@/lib/lms/contentLinks";
import type { ModuleStaffOut } from "@/lib/lms/modulesTypes";
import type { CourseStaffOut } from "@/lib/lms/types";
import { ModuleOutlineEditor } from "@/components/lms/modules/ModuleOutlineEditor";
import { LoadingState, PageHeader, cn } from "@/components/ui";
import { ToGradeColumn, ToGradeLine, useToGrade } from "./ToGrade";
import { UnsortedGroup } from "./UnsortedGroup";

/** Where an old Course page URL now lives (null: here). */
export function oldCourseUrlTarget(base: string, search: URLSearchParams, hash: string): string | null {
  const tab = search.get("tab");
  if (tab === "exams" || search.get("new") === "1") {
    const qs = new URLSearchParams(search);
    qs.delete("tab");
    const rest = qs.toString();
    return `${base}/assignments${rest ? `?${rest}` : ""}`;
  }
  if (tab === "structure") {
    const qs = new URLSearchParams(search);
    qs.delete("tab");
    const rest = qs.toString();
    return `${base}${rest ? `?${rest}` : ""}${hash}`;
  }
  return null;
}

export function TeacherCoursePage({ course }: { course: CourseStaffOut }) {
  const { lang, t } = useTranslation();
  const router = useRouter();
  const pathname = usePathname() || "";
  const search = useSearchParams();
  const canEdit = course.status !== "concluded";
  const [modules, setModules] = useState<ModuleStaffOut[]>([]);
  const [outlineKey, setOutlineKey] = useState(0);
  const [sideKey, setSideKey] = useState(0);
  const toGrade = useToGrade(course.id, sideKey);
  const waiting = toGrade && toGrade.to_grade_total > 0 ? toGrade : null;
  const base = `/${lang}/courses/${course.id}`;
  const moved = oldCourseUrlTarget(base, new URLSearchParams(search?.toString() ?? ""), "");
  // Audit 2026-12 §1 (UI_CONTRACT §7.2): a lesson course's checks not attached to lessons and reviews left in the lesson
  // placement, one warning line; nothing when both are 0 or the read fails (counts only, refreshed with the outline)
  const [links, setLinks] = useState<ContentLinks | null>(null);
  useEffect(() => {
    let live = true;
    getContentLinks(course.id).then((c) => { if (live) setLinks(c); }).catch(() => undefined);
    return () => { live = false; };
  }, [course.id, sideKey]);
  const linksLine = contentLinksLine(links, t);

  useEffect(() => {
    if (!pathname) return;
    const target = oldCourseUrlTarget(base, new URLSearchParams(window.location.search), window.location.hash);
    if (target) router.replace(target, { scroll: false });
  }, [search, base, pathname, router]);

  const onOutlineChanged = useCallback(() => setSideKey((k) => k + 1), []);
  const onPlaced = useCallback(() => { setOutlineKey((k) => k + 1); setSideKey((k) => k + 1); }, []);

  if (moved) return <LoadingState label={t("lms.common.loading")} />;

  // Staff redesign R5 (S6): the course is named once, in the course menu; the page title is the section, «Содержание»
  return (
    <div className="space-y-4">
      <PageHeader title={t("courseNav.content")} className="mb-0" />
      {course.status === "draft" && (
        <p role="status" className="rounded-xl border border-warning-200 bg-warning-50 px-4 py-3 text-sm text-warning-900">{t("courses.home.draftNotice")}</p>
      )}
      {course.status === "concluded" && (
        <p role="status" className="rounded-xl border border-slate-200 bg-slate-100 px-4 py-3 text-sm text-slate-700">{t("courses.home.concludedNotice")}</p>
      )}
      {linksLine && (
        <p role="status" data-testid="content-links-warning"
          className="flex gap-2 rounded-xl border border-warning-200 bg-warning-50 px-4 py-3 text-sm leading-6 text-warning-900">
          <AlertTriangle aria-hidden="true" className="mt-1 h-4 w-4 shrink-0" />
          <span className="min-w-0 break-words">{linksLine}</span>
        </p>
      )}
      {waiting && <ToGradeLine courseId={course.id} data={waiting} className="xl:hidden" />}
      <div className={cn("min-w-0", waiting && "xl:grid xl:grid-cols-[minmax(0,1fr)_300px] xl:items-start xl:gap-8")}>
        <div className="min-w-0 space-y-section">
          <ModuleOutlineEditor refreshKey={outlineKey} onChanged={onOutlineChanged} onModules={setModules}
            afterModules={(
              <UnsortedGroup courseId={course.id} defaultLang={course.default_language} modules={modules} canEdit={canEdit}
                refreshKey={sideKey} onPlaced={onPlaced} onChanged={onOutlineChanged} />
            )} />
          {/* Phase 8c UX m9: no "Leave course" on the teacher Course page */}
        </div>
        {waiting && <ToGradeColumn course={course} data={waiting} className="hidden xl:sticky xl:top-6 xl:block" />}
      </div>
    </div>
  );
}
