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
// Exam space E4 (EXAM_SPACE_DESIGN B.1 «Sidebar and hub»): «Мои экзамены» first, one card per
// exam in enrolment order (`ExamHomeCard` since slice 5: progress over its own modules, «Далее», the newest mock), then «Мои
// курсы» with the remaining courses only (the server already leaves out the lesson courses of the student's exams; a
// lesson course joined by hand without its exam stays a course). «Продолжить» names a lesson of an exam by the exam.
// Flag off: the page as before.
// Student redesign slice 5 (docs/designs/student-khan-layout.md §2.2, mockup #explore): the greeting with the streak
// line under it; a first row with the «Продолжить» card (the deep «Ледник» gradient, a strip of the «Далее» module's
// lessons when the server names them) and «К выполнению»; then one «Мои курсы» section (the exams' cards first, in
// enrolment order, then the other courses grouped ОРТ · НЦТ · Другие курсы; `HomeCourseCard`); «Экзамены в каталоге»
// tiles; the student footer. A new student sees only the greeting, one «Выбрать экзамен» button and the footer.
import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ChevronRight, Compass, Flame, Plus } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { useAuth } from "@/lib/auth-context";
import { loadHome, peekHomeActivity } from "@/lib/lms/pageData";
import { listHomeCourses } from "@/lib/lms/home";
import type { HomeCourseOut, HomeExamOut, HomeOut, HomeTodoOut } from "@/lib/lms/homeTypes";
import { continueTarget, type ContinueTarget } from "@/lib/lms/lastPlace";
import { examStepHref } from "@/lib/lms/examSpace";
import { useLastPlaceRead } from "@/lib/lms/useLastPlace";
import { HUB_GROUP_MAX } from "@/lib/lms/examFamilies";
import { pickLocalized } from "@/lib/lms/localized";
import { LMS_ME_STALE_EVENT } from "@/lib/lms/meStale";
import type { ActivityOut } from "@/lib/lms/progress";
import { EmptyState, ErrorState, LinkButton, Skeleton, cn, focusRing } from "@/components/ui";
import { STUDENT_TITLE } from "@/components/lms/student/StudentPageHeader";
import { useStudentShellDataContext } from "@/components/lms/student/StudentShellDataContext";
import { PendingApplicationsLine } from "@/components/lms/catalog/ApplicationStatus";
import { CourseGroups } from "./CourseGroups";
import { ExamHomeCard, HOME_GRID } from "./HomeCourseCard";
import { ExamTiles } from "./ExamTiles";
import { SubjectTestsCard } from "./SubjectTestsGroup";
import { isSubjectTestCard } from "@/lib/lms/templates";
import { StudentFooter } from "./StudentFooter";
import { TeacherApplicationNotice } from "./TeacherApplicationNotice";
import { PlatformAnnouncementBanner } from "./PlatformAnnouncementBanner";
import { SideRow, SideSection, TodoRows } from "./TodoList";
import { fmtDayMonthTime } from "./format";
import { useGreeting } from "./greeting";
import { useErrorText } from "./useErrorText";

const CARD = "min-w-0 rounded-card border border-slate-200 bg-white p-4 sm:p-5";

/** The greeting; the quiet streak line under it (from the bootstrap's cross-course activity, when N >= 2). */
function Greeting({ streak }: { streak: number }) {
  const greeting = useGreeting();
  const { t } = useTranslation();
  return (
    <header className="min-w-0">
      <h1 className={cn(STUDENT_TITLE, "max-sm:text-[18px] max-sm:leading-6")}>{greeting}</h1>
      {streak >= 2 && (
        <p className="mt-1 flex items-center gap-1.5 text-sm font-medium leading-5 text-slate-700 max-sm:text-[13px]">
          <Flame aria-hidden="true" className="h-4 w-4 shrink-0 text-gold-600" />
          {t("home.hub.streak", { count: streak })}
        </p>
      )}
    </header>
  );
}

/** What the continue card says about its target: the course, the place, the button label and where it goes. */
function useContinueText(target: ContinueTarget, courses: HomeCourseOut[], home: HomeOut | null) {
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
    // slice 5: the lesson is the card's title, its module the line under it
    const lesson = row?.title ? pickLocalized(row.title, lang) : "";
    const moduleTitle = row?.module_title ? pickLocalized(row.module_title, lang) : "";
    return { courseTitle, place: lesson || moduleTitle || t("home.hub.place.lesson"), meta: lesson ? moduleTitle : "", action: t("home.hub.continueLesson"), href };
  }
  if (target.kind === "place" && target.placeKind) {
    const action = target.placeKind === "lesson" ? t("home.hub.continueLesson")
      : target.placeKind === "lobby" && attempt ? t("home.hub.continueTest") : t("home.hub.open");
    const space = course?.student_layout === "exam_prep" && target.placeKind === "overview";
    return { courseTitle, place: space ? t("exam.tabs.today") : t(`home.hub.place.${target.placeKind}`), action, href };
  }
  // E4: an exam's Обзор is «Сегодня»
  const today = course?.student_layout === "exam_prep";
  return { courseTitle, place: today ? t("exam.tabs.today") : t("home.hub.overview"), action: t("home.hub.open"), href };
}

/** E4: «Продолжить» on an exam's «Сегодня» (remembered, or the fallback) is the exam's «Далее» when it names a lesson,
 * an open test or the mock (`/me/home`'s card); a Pro lesson or an empty path keeps «Сегодня» (it explains them). */
function examContinue(target: ContinueTarget, home: HomeOut | null, lang: string, courses: readonly HomeCourseOut[]): ContinueTarget {
  const onToday = target.kind === "overview" || (target.kind === "place" && target.placeKind === "overview");
  const card = onToday && target.courseId ? home?.exams?.find((e) => e.exam_course_id === target.courseId) : undefined;
  const step = card?.next;
  if (!card || !step || step.locked || !(step.kind === "lesson" || step.kind === "resume" || step.kind === "mock")) return target;
  const href = examStepHref(step, lang, card.exam_course_id);
  if (!href) return target;
  // ORT subject tests §3.6: a subject test course's mock is «Начать предметный тест»
  const subject = courses.some((c) => c.id === card.exam_course_id && isSubjectTestCard(c));
  const stepLabel = step.kind === "lesson" ? "home.hub.step.continue_lesson" : step.kind === "resume" ? "home.hub.step.resume_test"
    : subject ? "exam.mock.subjectStart" : "exam.next.action.mock";
  return { kind: "step", href, courseId: card.exam_course_id, stepLabel, stepTitle: step.title ?? null };
}

/** The lessons of the continue target's module, when it is an exam's «Далее» module the server names
 * (`next_lessons`), with the lesson the button opens. */
function moduleStrip(target: ContinueTarget, exams: HomeExamOut[] | undefined): { lessons: { item_id: string; done: boolean }[]; current: string } | null {
  const m = /\/modules\/([^/?#]+)\/items\/([^/?#]+)/.exec(target.href);
  if (!m || !target.courseId) return null;
  const exam = exams?.find((e) => e.exam_course_id === target.courseId);
  const lessons = exam?.next_lessons ?? [];
  if (!exam || exam.next.module_id !== m[1] || lessons.length < 2 || !lessons.some((l) => l.item_id === m[2])) return null;
  return { lessons, current: m[2] };
}

/** The one «Продолжить» card: the page's only primary button. */
function ContinueCard({ target, courses, home }: {
  target: ContinueTarget; courses: HomeCourseOut[]; home: HomeOut | null;
}) {
  const { t } = useTranslation();
  const text = useContinueText(target, courses, home);
  const strip = moduleStrip(target, home?.exams);
  const done = strip ? strip.lessons.filter((l) => l.done).length : 0;
  return (
    // brand rework Phase 2 (preview v4): a white card like the others; Лазурит only on its button (the page's one
    // primary button)
    <section aria-labelledby="hub-continue"
      className={cn(CARD, "flex flex-col gap-3 max-sm:gap-2.5 max-sm:rounded-[14px] max-sm:p-3 sm:p-6")}>
      <div className="flex min-w-0 flex-wrap items-baseline gap-x-1.5 text-[13px] font-medium leading-5 text-slate-600 max-sm:text-[12px]">
        <h2 id="hub-continue">{t("home.hub.continue")}</h2>
        {text.courseTitle && <span aria-hidden="true">·</span>}
        {text.courseTitle && <span className="min-w-0 break-words">{text.courseTitle}</span>}
      </div>
      <div className="min-w-0 space-y-1">
        <p title={text.place} className="break-words text-[22px] font-bold leading-7 tracking-[-0.01em] text-slate-900 max-sm:line-clamp-2 max-sm:text-[17px] max-sm:leading-[22px]">{text.place}</p>
        {text.meta && <p className="break-words text-sm leading-5 text-slate-600 max-sm:truncate max-sm:text-[13px]">{text.meta}</p>}
      </div>
      <div className="mt-auto flex flex-col gap-3 max-sm:gap-2.5 sm:flex-row sm:items-end sm:justify-between">
        {strip ? (
          <div className="min-w-0 space-y-1.5">
            <div aria-hidden="true" data-testid="continue-strip" className="flex flex-wrap gap-1">
              {strip.lessons.map((l) => (
                <span key={l.item_id} className={cn("h-3.5 w-3.5 rounded-[4px] max-sm:h-3 max-sm:w-3",
                  l.done ? "bg-brand-600" : "bg-white ring-[1.3px] ring-inset ring-slate-300", l.item_id === strip.current && !l.done && "bg-brand-200 ring-0")} />
              ))}
            </div>
            <p className="text-xs leading-4 text-slate-600">{t("home.hub.moduleLessons", { done, count: strip.lessons.length })}</p>
          </div>
        ) : <span className="max-sm:hidden" />}
        <LinkButton href={text.href} size="lg" className="w-full shrink-0 max-sm:min-h-11 sm:w-auto">
          {text.action}
        </LinkButton>
      </div>
    </section>
  );
}

/** «К выполнению» across courses: the server's to-do rows (in-progress first, due dates, overdue flagged), each named
 * with its course, then the announcement rows (OPEN Q1: the newest three). */
function HubTodo({ home }: { home: HomeOut }) {
  const { lang, t } = useTranslation();
  const all = home.todo ?? [];
  // brand rework Phase 2 (owner-approved fix): the open mocks of one exam are one row (the first, in the server's
  // order) and a quiet «Все тесты · 6» row to that exam's Тесты, not six rows of the same thing. Per course (owner
  // 2026-12-20: a student in both ORT languages got every mock as its own row, because the rule asked for one course);
  // tests in progress and other kinds stay their own rows.
  const openTests = (r: HomeTodoOut) => r.kind === "quiz" && !r.attempt_id;
  const testsPerCourse = new Map<string, number>();
  for (const r of all) if (openTests(r)) testsPerCourse.set(r.course_id, (testsPerCourse.get(r.course_id) ?? 0) + 1);
  const shown = new Set<string>();
  const todo = all.filter((r) => {
    if (!openTests(r) || (testsPerCourse.get(r.course_id) ?? 0) < 2) return true;
    if (shown.has(r.course_id)) return false;
    shown.add(r.course_id);
    return true;
  });
  const allTestsRow = (r: HomeTodoOut) => {
    const n = openTests(r) ? testsPerCourse.get(r.course_id) ?? 0 : 0;
    if (n < 2) return null;
    return (
      <li>
        <Link href={`/${lang}/courses/${r.course_id}/tests`} data-testid="todo-all-tests"
          className={cn("flex min-h-11 items-center justify-between gap-3 rounded-xl px-3 py-2 text-sm font-semibold text-slate-900 hover:bg-slate-100", focusRing)}>
          {t("home.hub.allTests")}
          <span className="inline-flex items-center gap-1.5 font-medium text-slate-500">
            <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-slate-100 px-1.5 text-[11px] tabular-nums text-slate-700">{n}</span>
            <ChevronRight aria-hidden="true" className="h-4 w-4" />
          </span>
        </Link>
      </li>
    );
  };
  const news = (home.announcements ?? []).slice(0, 3);
  return (
    <SideSection id="home-todo" title={t("home.todo.title")} titleClassName="max-sm:text-[15px] max-sm:leading-5">
      {todo.length === 0 && news.length === 0 ? (
        <p className="px-3 py-3 text-base leading-6 text-slate-600 sm:text-sm">{t("home.hub.todoEmpty")}</p>
      ) : (
        <>
          {todo.length > 0 && <TodoRows rows={todo} after={allTestsRow} />}
          {news.length > 0 && (
            <ul className={cn("divide-y divide-slate-100", todo.length > 0 && "border-t border-slate-100")}>
              {news.map((r) => (
                <SideRow key={r.id} href={`/${lang}/courses/${r.course_id}/announcements`}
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
        <div className={HOME_GRID}>
          {[0, 1].map((i) => <Skeleton key={i} className="h-48 w-full rounded-card" />)}
        </div>
      </div>
    </div>
  );
}

/** No course yet (V8; slice 5): one way on, «Выбрать экзамен» to the catalog (it holds «Войти по коду»); the test
 * student gets no button. */
function EmptyHub({ testStudent }: { testStudent: boolean }) {
  const { lang, t } = useTranslation();
  return (
    <EmptyState mascot="hello" title={t("home.hub.emptyTitle")} description={t("home.hub.emptyBody")}
      action={testStudent ? undefined : (
        <LinkButton size="lg" href={`/${lang}/courses/catalog`} leftIcon={<Compass aria-hidden="true" className="h-5 w-5" />}>{t("home.hub.exams.add")}</LinkButton>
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
  const [subjectOpen, setSubjectOpen] = useState(false); // S3b: the «Предметные тесты» list, opened in place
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
    const order = (home?.exams?.map((e) => e.exam_course_id) ?? shell?.exams?.map((e) => e.id) ?? []);
    const rank = new Map(order.map((id, i) => [id, i]));
    const examCourses = courses!.filter((c) => c.student_layout === "exam_prep")
      .sort((a, b) => (rank.get(a.id) ?? order.length) - (rank.get(b.id) ?? order.length));
    // ORT subject tests S3b: the subject test courses fold into one «Предметные тесты» card after the exams' cards
    const subjectCourses = examCourses.filter(isSubjectTestCard);
    const mainExams = examCourses.filter((c) => !isSubjectTestCard(c));
    const others = courses!.filter((c) => c.student_layout !== "exam_prep");
    const found = continueTarget(lang, place, courses!, home ? { in_progress: home.in_progress, modules_next: home.modules_next } : null);
    const target = examContinue(found, home, lang, courses!);
    const addCourse = !testStudent && (
      <Link href={`/${lang}/courses/catalog`}
        className={cn("inline-flex min-h-11 items-center gap-1 rounded text-sm font-semibold text-brand-700 hover:underline max-sm:text-[13px] sm:min-h-0", focusRing)}>
        <Plus aria-hidden="true" className="h-4 w-4" />{t("home.hub.addCourse")}
      </Link>
    );
    const byExam = new Map((home?.exams ?? []).map((e) => [e.exam_course_id, e]));
    const heroHref = target.kind === "step" ? target.href : null;
    body = (
      <>
        <div className="flex flex-col gap-section max-sm:gap-3.5 lg:grid lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)] lg:items-start">
          <ContinueCard target={target} courses={courses!} home={home} />
          <div className="min-w-0">
            {home ? <HubTodo home={home} /> : error ? <ErrorState variant="inline" message={errorText(error)} onRetry={() => void load()} /> : (
              <Skeleton aria-hidden="true" className="h-40 w-full rounded-card" />
            )}
          </div>
        </div>
        <section id="courses" aria-labelledby="hub-courses" className="min-w-0 scroll-mt-20 space-y-3 max-sm:space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
            <h2 id="hub-courses" className="text-lg font-semibold leading-7 text-slate-900 max-sm:text-[15px] max-sm:leading-5">{t("home.hub.coursesTitle")}</h2>
            {addCourse}
          </div>
          {examCourses.length > 0 && (
            <ul id="exams" className={HOME_GRID}>
              {mainExams.map((c) => (
                <ExamHomeCard key={c.id} course={c} exam={byExam.get(c.id) ?? null} loading={!home && !error} heroHref={heroHref} />
              ))}
              {subjectCourses.length > 0 && (
                <SubjectTestsCard courses={subjectCourses} expanded={subjectOpen} onToggle={() => setSubjectOpen((v) => !v)}
                  controls="subject-tests" />
              )}
            </ul>
          )}
          {subjectCourses.length > 0 && (
            // one place per fact: no heading of its own, the card above says «Предметные тесты»; the list sits right under it
            <ul id="subject-tests" aria-label={t("home.hub.subjectTests.listLabel")} hidden={!subjectOpen}
              className={cn(HOME_GRID, !subjectOpen && "hidden")}>
              {subjectCourses.map((c) => (
                <ExamHomeCard key={c.id} course={c} exam={byExam.get(c.id) ?? null} loading={!home && !error} heroHref={heroHref} />
              ))}
            </ul>
          )}
          {others.length > 0 && (
            <CourseGroups courses={others} cap={HUB_GROUP_MAX} level={3} complete={complete} onNeedAll={needAll} loadingAll={loadingAll} />
          )}
        </section>
        {!testStudent && <ExamTiles />}
      </>
    );
  }

  return (
    <div className="w-full space-y-section max-sm:-mx-1 max-sm:w-auto max-sm:space-y-3.5">
      <PlatformAnnouncementBanner />
      <Greeting streak={activity?.streak_current ?? 0} />
      {notices}
      {body}
      <StudentFooter testStudent={testStudent} />
    </div>
  );
}
