"use client";

// Exam space E4 (docs/phases/EXAM_SPACE_DESIGN.md B.1 «Sidebar and hub»): with `features.exam_space` on, the hub shows
// «Мои экзамены», one card per exam in enrolment order (the bootstrap's `student.exams`, then `/me/home`'s `exams`):
// the exam's cover and title, the progress over its lesson courses, «Далее: …» (the space's next step, as «Сегодня»
// names it), the countdown, the newest mock result and one secondary «Открыть» to «Сегодня». The lesson courses of an
// exam have no card of their own (they live in the exam's Путь). Until `/me/home` answers, the card draws from the
// course list and a quiet line stands for the details. The page's one primary button stays «Продолжить» (UX research
// §0, §9: no 3+ competing cards above the fold at 375 px; a student has one or two exams).
import React from "react";
import { ArrowRight, Trophy } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import type { HomeCourseOut, HomeExamOut } from "@/lib/lms/homeTypes";
import { pickLocalized } from "@/lib/lms/localized";
import { LinkButton, Skeleton } from "@/components/ui";
import { CourseCard } from "@/components/lms/course/CourseCard";
import { ProChip } from "@/components/lms/modules/ProLockCard";
import { examStepHref } from "@/lib/lms/examSpace";
import { ExamCountdown } from "./CourseGroups";

/** Same grid as the hub's course groups (one column at 375 px, two next to the side column at 1440 px). */
const GRID = "grid gap-4 grid-cols-[repeat(auto-fill,minmax(min(100%,256px),360px))]";

/** A number from the API ("151.00" or 151) as the card shows it: no trailing zeros. */
function num(v: string | number | null | undefined): string {
  if (v === null || v === undefined || v === "") return "";
  const n = Number(v);
  return Number.isFinite(n) ? String(Math.round(n * 100) / 100) : String(v);
}

/** «Далее: …» of the card from the space's step; null when there is nothing to name (`open_path`). */
function NextLine({ exam }: { exam: HomeExamOut }) {
  const { lang, t } = useTranslation();
  const step = exam.next;
  const title = step.title ? pickLocalized(step.title, lang) : "";
  let text = "";
  if (step.kind === "resume") text = t("home.hub.exams.resume", { title: title || t("exam.next.kindLabel.mock") });
  else if (step.kind === "lesson" || step.kind === "pro") text = t("home.hub.exams.next", { title: title || t("exam.next.kindLabel.lesson") });
  else if (step.kind === "mock") text = t("home.hub.exams.next", { title: title || t("exam.mock.title") });
  if (!text) return null;
  const locked = step.kind === "pro" || step.locked;
  return (
    <p className="flex min-w-0 items-start gap-1.5 text-sm font-medium leading-5 text-slate-800">
      <ArrowRight aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" />
      <span className="min-w-0 break-words max-sm:line-clamp-2">{text}{locked && <span className="ml-2 inline-flex align-middle"><ProChip /></span>}</span>
    </p>
  );
}

function LastMockLine({ exam }: { exam: HomeExamOut }) {
  const { t } = useTranslation();
  const last = exam.last_mock;
  if (!last || last.value === null) return null;
  const value = num(last.value);
  const max = num(last.max_value);
  return (
    <p className="flex items-center gap-1.5 text-sm leading-5 text-slate-700">
      <Trophy aria-hidden="true" className="h-4 w-4 shrink-0 text-gold-600" />
      <span className="min-w-0 break-words">{max ? t("home.hub.exams.lastMockOf", { value, max }) : t("home.hub.exams.lastMock", { value })}</span>
    </p>
  );
}

export function ExamHubCard({ course, exam, loading, headingLevel, heroHref }: {
  course: HomeCourseOut;
  /** `/me/home`'s card; null while it loads (or when it failed: the card still opens «Сегодня») */
  exam: HomeExamOut | null;
  loading: boolean;
  headingLevel: 3 | 4;
  /** the «Продолжить» hero's href: a «Далее» line naming the same step is left out */
  heroHref?: string | null;
}) {
  const { lang, t } = useTranslation();
  const href = `/${lang}/courses/${course.id}`;
  const prog = exam?.progress && exam.progress.total > 0 ? exam.progress : null;
  const sameAsHero = !!exam && !!heroHref && examStepHref(exam.next, lang, exam.exam_course_id) === heroHref;
  return (
    <CourseCard course={course} href={href} headingLevel={headingLevel} progress={prog}
      progressLabel={prog ? t("home.hub.exams.lessons", { done: prog.done, total: prog.total }) : undefined}
      action={(
        <div className="space-y-2">
          {exam ? (sameAsHero ? null : <NextLine exam={exam} />) : loading ? <Skeleton aria-hidden="true" className="h-5 w-3/4" /> : null}
          {course.exam_date && <ExamCountdown date={course.exam_date} />}
          {exam && <LastMockLine exam={exam} />}
          <LinkButton href={href} variant="secondary" size="sm" rightIcon={<ArrowRight aria-hidden="true" className="h-4 w-4" />}>
            {t("home.hub.exams.open")}
          </LinkButton>
        </div>
      )} />
  );
}

/** «Мои экзамены»: `courses` = the student's exam courses in enrolment order; `cards` = `/me/home`'s `exams`. */
export function ExamHubCards({ courses, cards, loading, level, heroHref }: {
  courses: HomeCourseOut[]; cards: HomeExamOut[] | null; loading: boolean; level: 3 | 4; heroHref?: string | null;
}) {
  const byId = new Map((cards ?? []).map((c) => [c.exam_course_id, c]));
  return (
    <ul className={GRID}>
      {courses.map((c) => <ExamHubCard key={c.id} course={c} exam={byId.get(c.id) ?? null} loading={loading} headingLevel={level} heroHref={heroHref} />)}
    </ul>
  );
}
