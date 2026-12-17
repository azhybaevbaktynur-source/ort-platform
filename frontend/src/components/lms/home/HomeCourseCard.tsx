"use client";

// Student redesign slice 5 (docs/designs/student-khan-layout.md §2.2, mockup view #explore «Мои курсы»): the home's
// own course card. No cover: a row of subject circles (an exam: its profile's parts; a subject course: its subject; any
// other course: its mark or cover thumbnail) with the countdown pill on the right, the title (the link, stretched over
// the card), the progress bar, for an exam a strip with one dot per module, the facts the hub showed before (exam:
// «Далее: …» unless the «Продолжить» card names the same step, the newest mock; other courses: teacher, next due,
// last result) and one secondary button. The page's one primary button stays «Продолжить». The catalog and the
// Teaching list keep `CourseCard` (with its cover).
import React from "react";
import Link from "next/link";
import { ArrowRight, CalendarClock, Trophy } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import type { HomeCourseOut, HomeExamOut } from "@/lib/lms/homeTypes";
import type { Lang } from "@/lib/lms/types";
import { pickLocalized } from "@/lib/lms/localized";
import { examStepHref } from "@/lib/lms/examSpace";
import { nextStepLink } from "@/lib/lms/lastPlace";
import { examDayStart } from "@/components/ui/Countdown";
import { LinkButton, Skeleton, cn } from "@/components/ui";
import { SubjectBadge, toneOfCourseSubject, toneOfIcon, type SubjectTone } from "@/components/lms/SubjectBadge";
import { CourseRowMark } from "@/components/lms/student/CourseRowMark";
import { CourseMark } from "@/lib/lms/courseIcon";
import { isSubjectTestCard } from "@/lib/lms/templates";
import { ProChip } from "@/components/lms/modules/ProLockCard";
import { useGradeListText } from "@/components/lms/results/GradeBadge";
import { fmtDayMonthTime, isDueSoon } from "./format";

/** The home's card grid: as many 320 px+ columns as fit (one on phones, three in the 1200 px frame). */
export const HOME_GRID = "grid gap-4 max-sm:gap-3 grid-cols-[repeat(auto-fill,minmax(min(100%,320px),1fr))]";

const CARD = "group relative flex min-w-0 flex-col gap-3 rounded-card border border-slate-200 bg-white p-4 shadow-sm transition-shadow hover:shadow-md max-sm:gap-2 max-sm:rounded-[14px] max-sm:p-3";
const META = "text-sm leading-5 text-slate-600 max-sm:text-[12px] max-sm:leading-4";
const BTN = "max-sm:text-[14px]";
const FACT = "flex min-w-0 items-start gap-1.5 text-sm leading-5 text-slate-700 max-sm:text-[13px] max-sm:leading-[18px]";

/** A number from the API ("151.00" or 151) as the card shows it: no trailing zeros. */
function num(v: string | number | null | undefined): string {
  if (v === null || v === undefined || v === "") return "";
  const n = Number(v);
  return Number.isFinite(n) ? String(Math.round(n * 100) / 100) : String(v);
}

/** «До экзамена 30 дн.» / «Экзамен сегодня» as a pill; nothing without a date or after the exam day (the course
 * header's count: whole days to the start of the exam day, Bishkek time). */
export function CountdownPill({ date }: { date: string }) {
  const { t } = useTranslation();
  const ms = examDayStart(date).getTime() - Date.now();
  if (ms <= -86_400_000) return null;
  const days = Math.floor(ms / 86_400_000);
  return (
    <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-brand-50 px-2.5 py-0.5 text-[13px] font-semibold leading-5 text-brand-700 max-sm:px-2 max-sm:text-[12px]">
      <CalendarClock aria-hidden="true" className="h-3.5 w-3.5" />
      {days < 1 ? t("home.hub.card.examToday") : t("home.hub.card.examIn", { count: days })}
    </span>
  );
}

function Title({ title, href, level = 3 }: { title: string; href: string; level?: 3 | 4 }) {
  const H = level === 4 ? "h4" : "h3";
  return (
    <H title={title} className="line-clamp-2 min-w-0 break-words text-[17px] font-semibold leading-6 text-slate-900 max-sm:text-[15px] max-sm:leading-5">
      <Link href={href}
        className="rounded after:absolute after:inset-0 after:rounded-card group-hover:text-brand-700 focus:outline-none focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-brand-500">
        {title}
      </Link>
    </H>
  );
}

function Bar({ done, total, label }: { done: number; total: number; label: string }) {
  return (
    <div className="space-y-1">
      <div role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={total} aria-valuenow={done}
        className="h-2 overflow-hidden rounded-full bg-brand-100 max-sm:h-1.5">
        <div className="h-full rounded-full bg-brand-500" style={{ width: `${total > 0 ? Math.min(100, (done / total) * 100) : 0}%` }} />
      </div>
      <p aria-hidden="true" className={META}>{label}</p>
    </div>
  );
}

/** One square per module (studio order): done = teal, started = light sky, not started = grey. */
function ModuleStrip({ modules }: { modules: { done: number; total: number }[] }) {
  const { t } = useTranslation();
  const finished = modules.filter((m) => m.total > 0 && m.done >= m.total).length;
  return (
    <div role="img" aria-label={t("home.hub.card.modules", { done: finished, count: modules.length })} data-testid="home-module-strip"
      className="flex flex-wrap gap-[3px]">
      {modules.map((m, i) => (
        <span key={i} className={cn("h-2.5 w-2.5 rounded-[3px] max-sm:h-2 max-sm:w-2",
          m.total > 0 && m.done >= m.total ? "bg-state-done" : m.done > 0 ? "bg-brand-300" : "bg-slate-200")} />
      ))}
    </div>
  );
}

function Tones({ tones }: { tones: SubjectTone[] }) {
  return (
    <div className="flex min-w-0 flex-wrap items-center gap-1.5 max-sm:gap-1">
      {tones.map((tone, i) => <SubjectBadge key={`${tone}-${i}`} tone={tone} size="md" className="max-sm:h-6 max-sm:w-6" />)}
    </div>
  );
}

/** A course's own mark (or its cover thumbnail) in a small tile, for courses without a subject colour. */
function MarkTile({ course }: { course: HomeCourseOut }) {
  return (
    <span aria-hidden="true" className="flex h-7 w-7 shrink-0 items-center justify-center overflow-hidden rounded-lg bg-brand-50 text-brand-700 max-sm:h-6 max-sm:w-6 [&>svg]:h-4 [&>svg]:w-4">
      <CourseRowMark course={{ exam_family: course.exam_family ?? null, subject: course.subject ?? null, cover_url: course.cover_url }} />
    </span>
  );
}

function TopRow({ badges, date }: { badges: React.ReactNode; date?: string | null }) {
  return (
    <div className="flex min-w-0 flex-wrap items-center justify-between gap-2">
      {badges}
      {date && <CountdownPill date={date} />}
    </div>
  );
}

const MOCK_KEY = "exam.mock.title";
/** ORT subject tests §3.6: a subject test course's mock is «Предметный тест» (the hub has no profile: its template). */
const SUBJECT_MOCK_KEY = "exam.mock.subjectTitle";

/** «Далее: …» of an exam card from the space's step; null when there is nothing to name (`open_path`). */
function NextLine({ exam, mockKey }: { exam: HomeExamOut; mockKey: string }) {
  const { lang, t } = useTranslation();
  const step = exam.next;
  const title = step.title ? pickLocalized(step.title, lang) : "";
  let text = "";
  if (step.kind === "resume") text = t("home.hub.exams.resume", { title: title || t(mockKey === MOCK_KEY ? "exam.next.kindLabel.mock" : mockKey) });
  else if (step.kind === "lesson" || step.kind === "pro") text = t("home.hub.exams.next", { title: title || t("exam.next.kindLabel.lesson") });
  else if (step.kind === "mock") text = t("home.hub.exams.next", { title: title || t(mockKey) });
  if (!text) return null;
  const locked = step.kind === "pro" || step.locked;
  return (
    <p className={cn(FACT, "font-medium text-slate-800")}>
      <ArrowRight aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" />
      <span className="min-w-0 break-words max-sm:line-clamp-2">{text}{locked && <span className="ml-2 inline-flex align-middle"><ProChip /></span>}</span>
    </p>
  );
}

function TrophyLine({ text }: { text: string }) {
  return (
    <p className={FACT}>
      <Trophy aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-gold-600" />
      <span className="min-w-0 break-words">{text}</span>
    </p>
  );
}

/** An exam course: its parts, countdown, «Пройдено N% · X из M уроков», module strip, «Далее», newest mock. */
export function ExamHomeCard({ course, exam, loading, heroHref, headingLevel = 3 }: {
  course: HomeCourseOut;
  /** `/me/home`'s card; null while it loads (or when it failed: the card still opens «Сегодня») */
  exam: HomeExamOut | null;
  loading: boolean;
  /** the «Продолжить» card's href: a «Далее» line naming the same step is left out */
  heroHref?: string | null;
  /** S3b: 4 inside the «Предметные тесты» list (under its h3) */
  headingLevel?: 3 | 4;
}) {
  const { lang, t } = useTranslation();
  const href = `/${lang}/courses/${course.id}`;
  const title = pickLocalized(course.title, lang as Lang, course.default_language) || t("courses.list.untitled");
  const prog = exam?.progress && exam.progress.total > 0 ? exam.progress : null;
  const sameAsHero = !!exam && !!heroHref && examStepHref(exam.next, lang, exam.exam_course_id) === heroHref;
  const icons = exam?.part_icons ?? [];
  const last = exam?.last_mock && exam.last_mock.value !== null ? exam.last_mock : null;
  // ORT subject tests §3.6: a subject test course's last result is «Последний предметный тест»
  const lastKey = isSubjectTestCard(course) ? "home.hub.exams.lastSubject" : "home.hub.exams.lastMock";
  const lastText = last
    ? (num(last.max_value) ? t(`${lastKey}Of`, { value: num(last.value), max: num(last.max_value) }) : t(lastKey, { value: num(last.value) }))
    : "";
  return (
    <li className={CARD} data-testid="home-exam-card">
      <TopRow date={course.exam_date}
        badges={icons.length > 0 ? <Tones tones={icons.map(toneOfIcon)} /> : <MarkTile course={course} />} />
      <Title title={title} href={href} level={headingLevel} />
      {prog && (
        <Bar done={prog.done} total={prog.total}
          label={t("home.hub.card.passed", { percent: Math.floor((prog.done / prog.total) * 100), done: prog.done, count: prog.total })} />
      )}
      {exam?.modules && exam.modules.length > 1 && <ModuleStrip modules={exam.modules} />}
      <div className="mt-auto space-y-2 pt-0.5 max-sm:space-y-1.5">
        {exam ? (sameAsHero ? null : <NextLine exam={exam} mockKey={isSubjectTestCard(course) ? SUBJECT_MOCK_KEY : MOCK_KEY} />) : loading ? <Skeleton aria-hidden="true" className="h-5 w-3/4" /> : null}
        {lastText && <TrophyLine text={lastText} />}
        <div className="relative z-10 pt-1">
          <LinkButton href={href} variant="secondary" size="sm" className={BTN} rightIcon={<ArrowRight aria-hidden="true" className="h-4 w-4" />}>
            {t("home.hub.step.open")}
          </LinkButton>
        </div>
      </div>
    </li>
  );
}

/** Any other course: its subject (or mark), countdown, teacher, progress (requirements), next due, last result and
 * its next step. */
export function GeneralHomeCard({ course, headingLevel = 3 }: { course: HomeCourseOut; headingLevel?: 3 | 4 }) {
  const { lang, t } = useTranslation();
  const gradeText = useGradeListText();
  const uiLang = lang as Lang;
  const href = `/${lang}/courses/${course.id}`;
  const title = pickLocalized(course.title, uiLang, course.default_language) || t("courses.list.untitled");
  const description = pickLocalized(course.description, uiLang, course.default_language);
  const owner = course.owner_display_name && course.owner_display_name !== "—" ? course.owner_display_name : null;
  const people = course.is_platform_course ? null : [owner, course.organization_display_name || null].filter(Boolean).join(" · ") || null;
  const meta = [
    course.languages.map((l) => t(`courses.languages.${l}`)).join(", "),
    course.tests_count ? t("courses.card.tests", { count: course.tests_count }) : null,
    course.lessons_count ? t("courses.card.lessons", { count: course.lessons_count }) : null,
  ].filter(Boolean).join(" · ");
  const tone = toneOfCourseSubject(course.subject);
  const step = nextStepLink(lang, course.id, course.next_step);
  const last = course.last_result
    ? gradeText({ display_value: course.last_result.value, max_value: course.last_result.max_value, label: course.last_result.label,
      labels: course.last_result.labels, scheme_type: course.last_result.scheme_type })
    : "";
  const soon = isDueSoon(course.next_due_at);
  return (
    <li className={CARD}>
      <div className="flex min-w-0 items-start gap-2.5">
        {/* a cover: its thumbnail; a subject course: its own mark in its subject colour (as its cover draws it) */}
        {tone && !course.cover_url
          ? (
            <SubjectBadge tone={tone} size="md" className="max-sm:h-6 max-sm:w-6">
              <CourseMark course={{ exam_family: course.exam_family ?? null, subject: course.subject ?? null }} strokeWidth={2} />
            </SubjectBadge>
          )
          : <MarkTile course={course} />}
        <div className="min-w-0 flex-1 space-y-0.5">
          <Title title={title} href={href} level={headingLevel} />
          <p title={meta} className={cn(META, "truncate")}>{meta}</p>
          {people && <p title={people} className={cn(META, "truncate")}>{people}</p>}
        </div>
      </div>
      {course.exam_date && <div><CountdownPill date={course.exam_date} /></div>}
      {course.progress
        ? <Bar done={course.progress.done} total={course.progress.total} label={t("modules.progressCount", { done: course.progress.done, total: course.progress.total })} />
        : description ? <p className={cn(META, "line-clamp-2 break-words")}>{description}</p> : null}
      <div className="mt-auto space-y-2 pt-0.5 max-sm:space-y-1.5">
        {course.next_due_at && (
          <p className={cn(FACT, soon ? "font-medium text-danger-700" : "text-slate-600")}>
            <CalendarClock aria-hidden="true" className={cn("mt-0.5 h-4 w-4 shrink-0", soon ? "text-danger-700" : "text-slate-500")} />
            <span className="min-w-0 truncate">{t("home.todo.due", { date: fmtDayMonthTime(course.next_due_at, lang) })}</span>
          </p>
        )}
        {last && <TrophyLine text={t("home.hub.card.lastResult", { value: last })} />}
        <div className="relative z-10 pt-1">
          <LinkButton href={step.href} variant="secondary" size="sm" className={BTN} rightIcon={<ArrowRight aria-hidden="true" className="h-4 w-4" />}>
            {t(step.label)}
          </LinkButton>
        </div>
      </div>
    </li>
  );
}
