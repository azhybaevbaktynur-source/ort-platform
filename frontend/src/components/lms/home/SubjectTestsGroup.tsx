"use client";

// ORT subject tests S3b (owner 2026-12-17, docs/designs/ort-subject-tests.md §2b, §7): the subject test courses
// (`template_key = ort_subject`) fold into one «Предметные тесты» card on the hub («Мои курсы»: the student's own) and
// in the catalog (the ОРТ family: every listed one). The card names how many courses and which subjects; its one
// button opens the list in place (`aria-expanded`, client state only), as a capped hub group does. The main ORT
// course keeps its own card.
import React from "react";
import { ChevronDown, ChevronUp, Layers } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { Button, cn } from "@/components/ui";
import { SubjectBadge, toneOfCourseSubject, type SubjectTone } from "@/components/lms/SubjectBadge";

/** The subjects of the courses in first-seen order (one name and one circle per subject). */
function subjectsOf(courses: readonly { subject?: string | null }[]): string[] {
  const out: string[] = [];
  for (const c of courses) if (c.subject && !out.includes(c.subject)) out.push(c.subject);
  return out;
}

/**
 * The group card (an `li` of the caller's grid). `controls`: the id of the list it opens; `headingLevel`: the card's
 * heading (one below the section's).
 */
export function SubjectTestsCard({ courses, expanded, onToggle, controls, headingLevel = 3, className }: {
  courses: readonly { id: string; subject?: string | null }[];
  expanded: boolean;
  onToggle: () => void;
  controls: string;
  headingLevel?: 2 | 3 | 4;
  className?: string;
}) {
  const { t } = useTranslation();
  const H = `h${headingLevel}` as "h2" | "h3" | "h4";
  const subjects = subjectsOf(courses);
  const tones = subjects.map(toneOfCourseSubject).filter((x): x is SubjectTone => !!x)
    .filter((x, i, all) => all.indexOf(x) === i);
  const names = subjects.map((s) => {
    const k = `exam.subject.${s}`;
    const v = t(k);
    return v !== k ? v : s;
  });
  return (
    <li data-testid="subject-tests-card"
      className={cn("flex min-w-0 flex-col gap-3 rounded-card border border-slate-200 bg-white p-4 shadow-sm max-sm:gap-2 max-sm:rounded-[14px] max-sm:p-3", className)}>
      <div className="flex min-w-0 flex-wrap items-center gap-1.5 max-sm:gap-1">
        {tones.length > 0
          ? tones.map((tone) => <SubjectBadge key={tone} tone={tone} size="md" className="max-sm:h-6 max-sm:w-6" />)
          : (
            <span aria-hidden="true" className="flex h-7 w-7 items-center justify-center rounded-lg bg-brand-50 text-brand-700 max-sm:h-6 max-sm:w-6">
              <Layers className="h-4 w-4" />
            </span>
          )}
      </div>
      <div className="min-w-0 space-y-0.5">
        <H className="break-words text-[17px] font-semibold leading-6 text-slate-900 max-sm:text-[15px] max-sm:leading-5">
          {t("home.hub.subjectTests.title")}
        </H>
        <p className="text-sm leading-5 text-slate-600 max-sm:text-[12px] max-sm:leading-4">
          {t("home.hub.subjectTests.courses", { count: courses.length })}
        </p>
        {names.length > 0 && (
          <p className="line-clamp-2 break-words text-sm leading-5 text-slate-700 max-sm:text-[13px] max-sm:leading-[18px]">{names.join(" · ")}</p>
        )}
      </div>
      <div className="mt-auto pt-0.5">
        <Button type="button" variant="secondary" size="sm" aria-expanded={expanded} aria-controls={controls} onClick={onToggle}
          className="max-sm:text-[14px]"
          rightIcon={expanded ? <ChevronUp aria-hidden="true" className="h-4 w-4" /> : <ChevronDown aria-hidden="true" className="h-4 w-4" />}>
          {expanded ? t("home.hub.subjectTests.hide") : t("home.hub.subjectTests.show")}
        </Button>
      </div>
    </li>
  );
}
