"use client";

// Step 3a S3 (STUDENT_IA_DESIGN §2.2, §7.1-§7.3): Главная `/home`, a hub only. The greeting; one «Продолжить» card (the
// remembered last place, else the server fallback: the in-progress attempt, the first next lesson, the newest exam
// course's Обзор; a quiet «Серия N дней» line from the bootstrap's cross-course activity when N >= 2); «Мои курсы»
// grouped ОРТ · НЦТ · Другие курсы (4 cards per group); «К выполнению» across courses with the announcement rows (OPEN
// Q1); the notices that live on the home. No test list, results list or statistics. One API round on a fresh load: the
// shell's `GET /me/bootstrap?include=home` carries `/me/home` and the activity (`pageData.ts`, P2). A student sees only
// what the server sends.
// Step 3a S7 (v3 V3, V7, V8): «Добавить курс» opens the catalog; the «Мои курсы» section is `#courses` (the sidebar's
// «Все курсы (N)» target) and a capped group expands in place; with no course, one button «Открыть каталог».
// Exam space E4 (EXAM_SPACE_DESIGN B.1 «Sidebar and hub»; `features.exam_space` on): «Мои экзамены» first, one card per
// exam in enrolment order (`ExamHubCards`: progress over its lesson courses, «Далее», the newest mock), then «Мои
// курсы» with the remaining courses only (the server already leaves out the lesson courses of the student's exams; a
// lesson course joined by hand without its exam stays a course). «Продолжить» names a lesson of an exam by the exam.
// Flag off: the page as before.
import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowRight, Compass, Flame, Megaphone, Plus } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { useAuth } from "@/lib/auth-context";
import { loadHome, peekHomeActivity } from "@/lib/lms/pageData";
import { listHomeCourses } from "@/lib/lms/home";
import type { HomeCourseOut, HomeOut } from "@/lib/lms/homeTypes";
import { continueTarget, type ContinueTarget } from "@/lib/lms/lastPlace";
import { examStepHref } from "@/lib/lms/examSpace";
import { useLastPlaceRead } from "@/lib/lms/useLastPlace";
import { HUB_GROUP_MAX } from "@/lib/lms/examFamilies";
import { pickLocalized } from "@/lib/lms/localized";
import { LMS_ME_STALE_EVENT } from "@/lib/lms/meStale";
import type { ActivityOut } from "@/lib/lms/progress";
import { EmptyState, ErrorState, LinkButton, Mascot, Skeleton, cn, focusRing } from "@/components/ui";
import { STUDENT_TITLE } from "@/components/lms/student/StudentPageHeader";
import { useStudentShellDataContext } from "@/components/lms/student/StudentShellDataContext";
import { PendingApplicationsLine } from "@/components/lms/catalog/ApplicationStatus";
import { CourseGroups } from "./CourseGroups";
import { ExamHubCards } from "./ExamHubCards";
import { TeacherApplicationNotice } from "./TeacherApplicationNotice";
import { PlatformAnnouncementBanner } from "./PlatformAnnouncementBanner";
import { SideRow, SideSection, TodoRows } from "./TodoList";
import { fmtDayMonthTime } from "./format";
import { useGreeting } from "./greeting";
import { useErrorText } from "./useErrorText";

const CARD = "min-w-0 rounded-card border border-slate-200 bg-white p-4 sm:p-5";

/** The greeting; without the mascot above the empty state (which has its own). */
function Greeting({ mascot = true }: { mascot?: boolean }) {
  const greeting = useGreeting();
  return (
    <header className="flex min-w-0 items-center gap-3">
      {mascot && <Mascot pose="hello" size={64} eager className="h-10 w-auto sm:h-16" />}
      <h1 className={STUDENT_TITLE}>{greeting}</h1>
    </header>
  );
}

/** What the continue card says about its target: the course, the place, the button label and where it goes. */
function useContinueText(target: ContinueTarget, courses: HomeCourseOut[], home: HomeOut | null, examSpace = false) {
  const { lang, t } = useTranslation();
  const course = courses.find((c) => c.id === target.courseId);
  const courseTitle = course ? pickLocalized(course.title, lang, course.default_language) || t("courses.list.untitled") : "";
  const href = target.href;
  // a course's Обзор stood for the course's own next step (`continueTarget`): its title and its label (E4: an exam's
  // «Далее» brings its own title)
  if (target.kind === "step" && target.stepLabel) {
    const own = target.stepTitle ?? course?.next_step?.title;
    const title = own ? pickLocalized(own, lang) : "";
    return { courseTitle, place: title || t(target.stepLabel), action: t(target.stepLabel), href };
  }
  const attempt = home?.in_progress.find((r) => r.attempt_id === target.attemptId)
    ?? (target.kind === "place" && target.placeKind === "lobby" ? home?.in_progress.find((r) => r.course_id === target.courseId) : undefined);
  if (target.kind === "resume") {
    const title = attempt ? pickLocalized(attempt.assessment_title, lang) : "";
    return { courseTitle, place: [title, t("home.hub.inProgress")].filter(Boolean).join(" · "), action: t("home.hub.continueTest"), href };
  }
  if (target.kind === "lesson") {
    const row = home?.modules_next?.find((r) => r.course_id === target.courseId)
      ?? (course?.next_step?.kind === "continue_lesson" ? { title: course.next_step.title, module_title: undefined } : undefined);
    const place = [row?.module_title ? pickLocalized(row.module_title, lang) : "", row?.title ? pickLocalized(row.title, lang) : ""].filter(Boolean).join(" · ");
    return { courseTitle, place: place || t("home.hub.place.lesson"), action: t("home.hub.continueLesson"), href };
  }
  if (target.kind === "place" && target.placeKind) {
    const action = target.placeKind === "lesson" ? t("home.hub.continueLesson")
      : target.placeKind === "lobby" && attempt ? t("home.hub.continueTest") : t("home.hub.open");
    const space = examSpace && course?.student_layout === "exam_prep" && target.placeKind === "overview";
    return { courseTitle, place: space ? t("exam.tabs.today") : t(`home.hub.place.${target.placeKind}`), action, href };
  }
  // E4: an exam's Обзор is «Сегодня»
  const today = examSpace && course?.student_layout === "exam_prep";
  return { courseTitle, place: today ? t("exam.tabs.today") : t("home.hub.overview"), action: t("home.hub.open"), href };
}

/** E4: «Продолжить» on an exam's «Сегодня» (remembered, or the fallback) is the exam's «Далее» when it names a lesson,
 * an open test or the mock (`/me/home`'s card); a Pro lesson or an empty path keeps «Сегодня» (it explains them). */
function examContinue(target: ContinueTarget, home: HomeOut | null, lang: string): ContinueTarget {
  const onToday = target.kind === "overview" || (target.kind === "place" && target.placeKind === "overview");
  const card = onToday && target.courseId ? home?.exams?.find((e) => e.exam_course_id === target.courseId) : undefined;
  const step = card?.next;
  if (!card || !step || step.locked || !(step.kind === "lesson" || step.kind === "resume" || step.kind === "mock")) return target;
  const href = examStepHref(step, lang, card.exam_course_id);
  if (!href) return target;
  const stepLabel = step.kind === "lesson" ? "home.hub.step.continue_lesson" : step.kind === "resume" ? "home.hub.step.resume_test" : "exam.next.action.mock";
  return { kind: "step", href, courseId: card.exam_course_id, stepLabel, stepTitle: step.title ?? null };
}

/** The one «Продолжить» card: the page's only primary button; the quiet streak line below it. */
function ContinueCard({ target, courses, home, streak, examSpace = false }: {
  target: ContinueTarget; courses: HomeCourseOut[]; home: HomeOut | null; streak: number; examSpace?: boolean;
}) {
  const { t } = useTranslation();
  const text = useContinueText(target, courses, home, examSpace);
  return (
    <section aria-labelledby="hub-continue" className={cn(CARD, "border-[#cde5fa] bg-gradient-to-br from-[#dff1ff] to-[#f5fbff] max-sm:p-3")}>
      <h2 id="hub-continue" className="text-xs font-semibold uppercase leading-4 tracking-wide text-slate-600">{t("home.hub.continue")}</h2>
      <div className="mt-2 flex flex-col gap-3 max-sm:mt-1 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0">
          <p className="break-words text-lg font-semibold leading-7 text-slate-900 max-sm:text-heading">{text.courseTitle}</p>
          {/* phones: one meta line (mobile fix) */}
          <p title={text.place} className="mt-0.5 break-words text-sm leading-5 text-slate-700 max-sm:truncate">{text.place}</p>
        </div>
        <LinkButton href={text.href} size="lg" className="w-full shrink-0 max-sm:min-h-11 sm:w-auto" rightIcon={<ArrowRight aria-hidden="true" className="h-5 w-5" />}>
          {text.action}
        </LinkButton>
      </div>
      {streak >= 2 && (
        <p className="mt-3 flex items-center gap-1.5 text-sm font-medium leading-5 text-slate-700">
          <Flame aria-hidden="true" className="h-4 w-4 shrink-0 text-brand-600" />
          {t("home.hub.streak", { count: streak })}
        </p>
      )}
    </section>
  );
}

/** «К выполнению» across courses: the server's to-do rows (in-progress first, due dates, overdue flagged), each named
 * with its course, then the announcement rows (OPEN Q1: the newest three). */
function HubTodo({ home }: { home: HomeOut }) {
  const { lang, t } = useTranslation();
  const todo = home.todo ?? [];
  const news = (home.announcements ?? []).slice(0, 3);
  return (
    <SideSection id="home-todo" title={t("home.todo.title")}>
      {todo.length === 0 && news.length === 0 ? (
        <p className="px-3 py-3 text-base leading-6 text-slate-600 sm:text-sm">{t("home.hub.todoEmpty")}</p>
      ) : (
        <>
          {todo.length > 0 && <TodoRows rows={todo} />}
          {news.length > 0 && (
            <ul className={cn("divide-y divide-slate-100", todo.length > 0 && "border-t border-slate-100")}>
              {news.map((r) => (
                <SideRow key={r.id} href={`/${lang}/courses/${r.course_id}/announcements`}
                  icon={<Megaphone aria-hidden="true" className="mt-1 h-4 w-4 shrink-0 text-slate-500 sm:mt-0.5" />}
                  title={r.title}
                  lines={(
                    <>
                      <span className="block break-words">{pickLocalized(r.course_title, lang) || t("courses.list.untitled")}</span>
                      <span className="block">{t("home.hub.announcement")} · {fmtDayMonthTime(r.published_at, lang)}</span>
                    </>
                  )} />
              ))}
            </ul>
          )}
        </>
      )}
    </SideSection>
  );
}

function HubSkeleton() {
  const { t } = useTranslation();
  return (
    <div role="status" aria-live="polite" className="space-y-6">
      <span className="sr-only">{t("ui.loading")}</span>
      <div aria-hidden="true" className="space-y-6">
        <Skeleton className="h-28 w-full rounded-card" />
        <div className="grid gap-4 grid-cols-[repeat(auto-fill,minmax(min(100%,256px),360px))]">
          {[0, 1].map((i) => <Skeleton key={i} className="h-64 w-full rounded-2xl" />)}
        </div>
      </div>
    </div>
  );
}

/** No course yet (V8): one way on, the catalog (it holds «Войти по коду»); the test student gets no button. */
function EmptyHub({ testStudent }: { testStudent: boolean }) {
  const { lang, t } = useTranslation();
  return (
    <EmptyState mascot="hello" title={t("home.hub.emptyTitle")} description={t("home.hub.emptyBody")}
      action={testStudent ? undefined : (
        <LinkButton size="lg" href={`/${lang}/courses/catalog`} leftIcon={<Compass aria-hidden="true" className="h-5 w-5" />}>{t("home.hub.openCatalog")}</LinkButton>
      )} />
  );
}

/** Pages of `GET /me/home/courses` read for one expand (50 courses a page; far more than anyone has). */
const ALL_PAGES_MAX = 20;

/** Every student course, all pages (V7: the first expand of a group when the bootstrap's list is not complete). */
async function loadAllCourses(): Promise<HomeCourseOut[]> {
  const out: HomeCourseOut[] = [];
  let cursor: string | null = null;
  for (let i = 0; i < ALL_PAGES_MAX; i++) {
    const page = await listHomeCourses(cursor, 50);
    out.push(...page.items);
    cursor = page.next_cursor;
    if (!cursor) break;
  }
  return out;
}

export function StudentHub() {
  const { lang, t } = useTranslation();
  const errorText = useErrorText();
  const shell = useStudentShellDataContext();
  const testStudent = !!useAuth().userProfile?.is_test_student; // Student view: no catalog
  const { place } = useLastPlaceRead();
  const [home, setHome] = useState<HomeOut | null>(null);
  const [activity, setActivity] = useState<ActivityOut | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  // V7: every course, read once on the first expand of a group when the list in hand is not complete
  const [allCourses, setAllCourses] = useState<HomeCourseOut[] | null>(null);
  const [loadingAll, setLoadingAll] = useState(false);
  const askedAll = useRef(false);
  const needAll = useCallback(() => {
    if (askedAll.current) return;
    askedAll.current = true;
    setLoadingAll(true);
    loadAllCourses().then(setAllCourses)
      .catch(() => { askedAll.current = false; }) // the cards in hand stay; the next expand tries again
      .finally(() => setLoadingAll(false));
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setHome(await loadHome()); // P2: from the shell's bootstrap on a fresh load (one request)
      setActivity(peekHomeActivity());
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => { void load(); }, [load]);
  // PERFORMANCE_AUDIT S2: joining or leaving a course reads the hub again (no page reload)
  useEffect(() => {
    const stale = () => { askedAll.current = false; setAllCourses(null); void load(); };
    window.addEventListener(LMS_ME_STALE_EVENT, stale);
    return () => window.removeEventListener(LMS_ME_STALE_EVENT, stale);
  }, [load]);

  // the cards: the home's list when it holds every course (fresh), else the bootstrap's (up to 50, known at once from
  // its cache, so the groups draw before `/me/home` answers on a repeat visit)
  const homeComplete = !!home && home.courses.length >= home.courses_total;
  const courses: HomeCourseOut[] | null = allCourses ?? (homeComplete ? home!.courses : shell?.loaded ? shell.courses : home?.courses ?? null);
  const known = courses !== null;
  const empty = known && courses!.length === 0 && (!home || home.courses_total === 0);
  // until `/me/home` answers, the bootstrap's list stands for every course (it holds up to 50)
  const complete = allCourses !== null || !home || (courses?.length ?? 0) >= home.courses_total;
  // V7: `/home#courses` (the sidebar's «Все курсы (N)», old `/courses#ort` links) scrolls once the section is drawn
  const showsCourses = known && !empty;
  useEffect(() => {
    if (showsCourses && window.location.hash === "#courses") document.getElementById("courses")?.scrollIntoView({ block: "start" });
  }, [showsCourses]);

  const notices = home ? (
    <>
      {home.teacher_application && <TeacherApplicationNotice application={home.teacher_application} />}
      <PendingApplicationsLine items={home.pending_applications ?? []} />
    </>
  ) : null;

  let body: React.ReactNode;
  if (!known && error) body = <ErrorState message={errorText(error)} onRetry={() => void load()} retrying={loading} />;
  else if (!known) body = <HubSkeleton />;
  else if (empty) body = <EmptyHub testStudent={testStudent} />;
  else {
    // E4: the exams first (enrolment order: `/me/home`'s `exams`, else the bootstrap's), the other courses below
    const examSpace = !!shell?.examSpace;
    const order = (home?.exams?.map((e) => e.exam_course_id) ?? shell?.exams?.map((e) => e.id) ?? []);
    const rank = new Map(order.map((id, i) => [id, i]));
    const examCourses = examSpace
      ? courses!.filter((c) => c.student_layout === "exam_prep")
        .sort((a, b) => (rank.get(a.id) ?? order.length) - (rank.get(b.id) ?? order.length))
      : [];
    const others = examSpace ? courses!.filter((c) => c.student_layout !== "exam_prep") : courses!;
    const lessonExam = new Map<string, string>();
    for (const e of home?.exams ?? []) for (const id of e.lesson_course_ids) lessonExam.set(id, e.exam_course_id);
    const examOf = (id: string) => shell?.examOfLesson(id) ?? lessonExam.get(id) ?? null;
    const found = continueTarget(lang, place, courses!, home ? { in_progress: home.in_progress, modules_next: home.modules_next } : null,
      examSpace ? { examOf, spaceExams: true } : {});
    const target = examSpace ? examContinue(found, home, lang) : found;
    const addCourse = !testStudent && (
      <Link href={`/${lang}/courses/catalog`}
        className={cn("inline-flex min-h-11 items-center gap-1 rounded text-sm font-medium text-brand-700 hover:underline", focusRing)}>
        <Plus aria-hidden="true" className="h-4 w-4" />{t("home.hub.addCourse")}
      </Link>
    );
    const addExam = !testStudent && (
      <Link href={`/${lang}/courses/catalog`}
        className={cn("inline-flex min-h-11 items-center gap-1 rounded text-sm font-medium text-brand-700 hover:underline", focusRing)}>
        <Plus aria-hidden="true" className="h-4 w-4" />{t("home.hub.exams.add")}
      </Link>
    );
    body = (
      <div className="flex flex-col gap-section lg:grid lg:grid-cols-[minmax(0,1fr)_320px] lg:items-start">
        <div className="min-w-0 space-y-section">
          <ContinueCard target={target} courses={courses!} home={home} streak={activity?.streak_current ?? 0} examSpace={examSpace} />
          {examCourses.length > 0 && (
            <section id="exams" aria-labelledby="hub-exams" className="min-w-0 scroll-mt-20 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
                <h2 id="hub-exams" className="text-lg font-semibold leading-7 text-slate-900">{t("home.hub.exams.title")}</h2>
                {others.length === 0 && addExam}
              </div>
              <ExamHubCards courses={examCourses} cards={home?.exams ?? null} loading={!home && !error} level={3} heroHref={target.kind === "step" ? target.href : null} />
            </section>
          )}
          {(others.length > 0 || examCourses.length === 0) && (
            <section id="courses" aria-labelledby="hub-courses" className="min-w-0 scroll-mt-20 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
                <h2 id="hub-courses" className="text-lg font-semibold leading-7 text-slate-900">{t("home.hub.coursesTitle")}</h2>
                {addCourse}
              </div>
              <CourseGroups courses={others} cap={HUB_GROUP_MAX} level={3} complete={complete} onNeedAll={needAll} loadingAll={loadingAll} />
            </section>
          )}
        </div>
        <div className="min-w-0 space-y-section">
          {home ? <HubTodo home={home} /> : error ? <ErrorState variant="inline" message={errorText(error)} onRetry={() => void load()} /> : (
            <Skeleton aria-hidden="true" className="h-40 w-full rounded-card" />
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="w-full space-y-section">
      <PlatformAnnouncementBanner />
      <Greeting mascot={!empty} />
      {notices}
      {body}
    </div>
  );
}
