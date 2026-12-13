"use client";

// Step 3a S3 (STUDENT_IA_DESIGN §2.2, §7.1-§7.3): the student's courses grouped ОРТ · НЦТ · Другие курсы on the hub
// (4 cards per group; S7 v3 V7: «Все курсы … (N)» expands the group in place, «Свернуть» collapses it; the «Мои курсы»
// page and its `/courses#family` anchors are gone). Redesign slice 5: each card is the home's own card
// (`GeneralHomeCard`: subject circle or mark, title, provider, progress, countdown, the last result line and one
// next-step button from the server's `next_step`; no client-side visibility rule: the server sends only what the
// student may open).
import React, { useState } from "react";
import { ChevronDown, ChevronUp } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { groupCourses } from "@/lib/lms/examFamilies";
import type { HomeCourseOut } from "@/lib/lms/homeTypes";
import { Spinner, cn, focusRing } from "@/components/ui";
import { GeneralHomeCard, HOME_GRID } from "./HomeCourseCard";

/**
 * The grouped cards. `cap`: cards per group, then «Все курсы … (N)», a button that shows the rest in place (client
 * state only); none: every card. `level`: the heading level of the group titles (cards one below). `complete` false:
 * the list holds fewer courses than the student has (the bootstrap holds up to 50), so the first expand asks
 * `onNeedAll` once (`loadingAll` while it runs).
 */
export function CourseGroups({ courses, cap, level, complete = true, onNeedAll, loadingAll = false }: {
  courses: HomeCourseOut[]; cap?: number; level: 2 | 3; complete?: boolean; onNeedAll?: () => void; loadingAll?: boolean;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());
  const toggle = (key: string) => {
    const next = new Set(open);
    if (next.has(key)) next.delete(key);
    else {
      next.add(key);
      if (!complete) onNeedAll?.();
    }
    setOpen(next);
  };
  const groups = groupCourses(courses);
  const H = level === 2 ? "h2" : "h3";
  return (
    <div className="space-y-6">
      {groups.map((g) => {
        const expanded = open.has(g.key);
        const capped = !!cap && g.courses.length > cap;
        const shown = cap && !expanded ? g.courses.slice(0, cap) : g.courses;
        const id = `group-${g.key}`;
        const listId = `group-${g.key}-list`;
        return (
          <section key={g.key} aria-labelledby={id} className="min-w-0">
            <H id={id} className="mb-2 text-base font-semibold leading-6 text-slate-800 max-sm:text-[14px] max-sm:leading-5">
              {t(`home.hub.groups.${g.key}`)}
              {" "}<span className="font-medium text-slate-500">({g.courses.length})</span>
            </H>
            <ul id={listId} className={HOME_GRID} aria-busy={(expanded && loadingAll) || undefined}>
              {shown.map((c) => <GeneralHomeCard key={c.id} course={c} headingLevel={level === 2 ? 3 : 4} />)}
            </ul>
            {(capped || (expanded && !!cap)) && (
              <button type="button" aria-expanded={expanded} aria-controls={listId} onClick={() => toggle(g.key)}
                className={cn("mt-2 inline-flex min-h-11 items-center gap-1 rounded text-sm font-medium text-brand-700 hover:underline", focusRing)}>
                {expanded ? t("home.hub.collapseGroup") : t(`home.hub.allInGroup.${g.key}`, { n: g.courses.length })}
                {expanded && loadingAll ? <Spinner className="h-4 w-4" />
                  : expanded ? <ChevronUp aria-hidden="true" className="h-4 w-4" /> : <ChevronDown aria-hidden="true" className="h-4 w-4" />}
              </button>
            )}
          </section>
        );
      })}
    </div>
  );
}
