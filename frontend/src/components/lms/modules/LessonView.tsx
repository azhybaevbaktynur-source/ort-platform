"use client";

// Student UI U7 (docs/archive/2026-11-13_STUDENT_UI_DESIGN.md §3.5) + F5b (COURSE_LESSONS_DESIGN L3, 4, 7.2): the lesson page
// `/courses/{c}/modules/{m}/items/{i}`. A video gets the click-to-load player, a page its content inline
// (`GET /pages/{id}`), a link or a file a small card. The view fact is recorded when the student reaches the content:
// video on the play tap, page on open, file on the download click, link on the open click (idempotent on the server).
// LESSON_VIDEOS V4: a hosted `video` item plays in `LessonVideo`; its view fact is sent at 90 %.
// Student step 1 S4 (docs/designs/student-lessons.md §6.3, mock_lesson_*): one lesson = one page. A lesson unit (a
// page owning a video and / or a check) shows the video on top with our control bar, then the title with «Предмет ·
// Урок n из N в модуле · 10 мин», the text, the inline «Проверь себя» (≤ 10 questions; a longer one keeps the quiz
// card) and previous / next lesson. An attached item's address opens its lesson. The module's lessons sit beside it
// from 1024 px and in one collapsible row above it on phones. Legacy rows (a video item, an unattached check) render
// as before. Data: the student's evaluated outline (`GET /courses/{c}/modules`). A locked row comes without address,
// video, page or file id (and a locked lesson without its video and check), so this page renders the lock card only:
// the Pro card with "Открыть всё с Pro" or the module reasons with "К программе". The facts routes refuse locked items
// (403 / 423) on the server.
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft, ArrowRight, CheckCircle2, ChevronDown, Download, ExternalLink, ListTree, Lock,
} from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { pickLocalized } from "@/lib/lms/localized";
import { getModules, recordView, setDone } from "@/lib/lms/modules";
import { downloadCourseFile } from "@/lib/lms/courseFiles";
import { getPage } from "@/lib/lms/pages";
import type { PageAnyOut } from "@/lib/lms/pagesTypes";
import { inCourseSpace } from "@/lib/lms/templates";
import { isStaffModules, type ModuleStudentOut, type ModulesStudentOut } from "@/lib/lms/modulesTypes";
import { inlineEligible, lessonOf, ownRows, ownerOf, subjectOf, type UnitModule } from "@/lib/lms/inlineTypes";
import { subjectIcon, subjectLabel, useProfile } from "@/lib/lms/profile";
import { SubjectBadge } from "./plan/SubjectChips";
import { useCourse } from "@/components/lms/CourseContext";
import { STUDENT_TITLE } from "@/components/lms/student/StudentPageHeader";
import { SafeHtml } from "@/components/lms/pages/SafeHtml";
import { Button, EmptyState, ErrorState, LinkButton, LoadingState, buttonClasses, cn, focusRing } from "@/components/ui";
import { useLockReasonText, useModuleErrorText, useRequirementText } from "./moduleUi";
import { formatDuration, isAccessLocked, isDone, isLessonQuiz, isLocked, lessonHref, lessonRoute, type LessonRef } from "./lessons";
import { LessonQuizCard } from "./LessonQuizCard"; // lesson course requests C3
import { rememberLessonModules } from "./lessonNav";
import { VideoPlayer } from "./VideoPlayer";
import { LessonVideo } from "./LessonVideo"; // LESSON_VIDEOS V4
import { InlineCheck, LockedCheck } from "./InlineCheck"; // student step 1 S4
import { StatusIcon, viewOnOpen } from "./StudentSyllabus";
import { ProChip, ProLockCard } from "./ProLockCard";
// redesign S4 (docs/designs/student-khan-layout.md §2.3, §8.4): in an exam course the course menu sits on the left
import { useExamSpaceContext } from "@/components/lms/exam/ExamSpaceContext";
import { peekExamPath } from "@/lib/lms/examSpace";
import { CourseMenu, CourseMenuSheet } from "@/components/lms/exam/grid/CourseMenu";
import { SquareTipProvider } from "@/components/lms/exam/grid/LessonSquare";
import { useGridModel } from "@/components/lms/exam/grid/useGridModel";
import { moduleRefLabel } from "@/components/lms/exam/grid/moduleLabel";

const NO_MODULES: ModuleStudentOut[] = [];

/** The student's outline (student shape only; staff are sent to the course page). */
function useOutline() {
  const { lang } = useTranslation();
  const { course } = useCourse();
  const router = useRouter();
  const [data, setData] = useState<ModulesStudentOut | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const load = useCallback(async (quiet = false) => {
    if (!quiet) setLoading(true);
    setError(null);
    try {
      const out = await getModules(course.id);
      if (isStaffModules(out)) {
        router.replace(`/${lang}/courses/${course.id}`);
        return;
      }
      setData({ modules: out.modules ?? [], up_next: out.up_next ?? null, progress: out.progress });
      rememberLessonModules(course.id, out.modules ?? []);
    } catch (e) {
      if (!quiet) setError(e);
    } finally {
      setLoading(false);
    }
  }, [course.id, lang, router]);
  useEffect(() => { void load(); }, [load]);
  return { data, setData, error, loading, load };
}

/** Student step 1 S4 (mock_lesson_*): the current module's lessons (own rows only: an attached video or check is part
 * of its lesson), full titles, the current one highlighted, ✓ on done ones; a locked row stays a link (its page shows
 * why). */
function LessonOutline({ rows, current, track }: { rows: LessonRef[]; current: LessonRef; track: boolean }) {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const base = `/${lang}/courses/${course.id}`;
  return (
    <nav aria-label={t("modules.lesson.moduleOutline")}>
      <ul className="space-y-0.5">
        {rows.map((l) => {
          const here = l.item.id === current.item.id;
          const locked = isLocked(l.mod, l.item);
          const name = pickLocalized(l.item.title, lang, course.default_language) || t("modules.untitledItem");
          return (
            <li key={l.item.id}>
              <Link href={lessonHref(base, l)} onClick={viewOnOpen(course.id, l, track)} aria-current={here ? "page" : undefined}
                className={cn("flex min-h-11 w-full items-start gap-2.5 rounded-control px-2 py-2 text-left text-sm leading-5", focusRing, "focus-visible:ring-offset-0",
                  here ? "bg-brand-50 font-semibold text-brand-800" : locked ? "text-slate-500 hover:bg-slate-50" : "text-slate-800 hover:bg-slate-50")}>
                <StatusIcon locked={locked} done={isDone(l.item)} current={here} />
                <span className="min-w-0 flex-1 break-words">{name}</span>
                {locked && isAccessLocked(l.item) && <ProChip />}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

/** Previous and next lesson (course order, own rows) at the end of the lesson: a small label and the full title. A
 * locked next is still a link (its page says why), marked with its lock. */
export function LessonPager({ lessons, current, track }: { lessons: LessonRef[]; current: LessonRef; track: boolean }) {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const base = `/${lang}/courses/${course.id}`;
  const prev = current.index > 0 ? lessons[current.index - 1] : null;
  const next = current.index < lessons.length - 1 ? lessons[current.index + 1] : null;
  if (!prev && !next) return null;
  const titleOf = (l: LessonRef) => pickLocalized(l.item.title, lang, course.default_language) || t("modules.untitledItem");
  const cls = cn("group flex min-h-11 min-w-0 flex-col gap-0.5 rounded-control py-1", focusRing);
  return (
    // sux-fix1: phones stack previous and next full width (a locked next with its Pro chip was squeezed into half)
    <nav aria-label={t("modules.lesson.pagerLabel")} className="grid grid-cols-1 gap-3 border-t border-slate-200 pt-4 sm:grid-cols-2 sm:gap-4">
      {prev ? (
        <Link href={lessonHref(base, prev)} onClick={viewOnOpen(course.id, prev, track)} className={cls}>
          <span className="inline-flex items-center gap-1 text-xs font-medium text-slate-500">
            <ArrowLeft aria-hidden="true" className="h-3.5 w-3.5 shrink-0" />{t("modules.lesson.prev")}
          </span>
          <span className="break-words text-sm font-semibold leading-5 text-brand-700 group-hover:underline">{titleOf(prev)}</span>
        </Link>
      ) : <span className="hidden sm:block" />}
      {next ? (
        <Link href={lessonHref(base, next)} onClick={viewOnOpen(course.id, next, track)} className={cn(cls, "sm:items-end sm:text-right")}>
          <span className="inline-flex items-center gap-1 text-xs font-medium text-slate-500">
            {t("modules.lesson.next")}<ArrowRight aria-hidden="true" className="h-3.5 w-3.5 shrink-0" />
          </span>
          <span className="flex max-w-full flex-wrap items-center gap-1.5 text-sm font-semibold leading-5 text-brand-700 group-hover:underline sm:justify-end">
            {isLocked(next.mod, next.item) && (isAccessLocked(next.item) ? <ProChip /> : <Lock aria-hidden="true" className="h-4 w-4 shrink-0 text-slate-400" />)}
            <span className="min-w-0 break-words">{titleOf(next)}</span>
          </span>
          {isLocked(next.mod, next.item) && <span className="sr-only">{t("modules.syllabus.status.locked")}</span>}
        </Link>
      ) : <span className="hidden sm:block" />}
    </nav>
  );
}

/** A page lesson: the page's sanitized HTML inline (KaTeX in SafeHtml); `onOpen` once it is shown. */
function PageLessonBody({ pageId, onOpen, plain = false }: { pageId: string; onOpen: () => void; plain?: boolean }) {
  const { course } = useCourse();
  const errorText = useModuleErrorText();
  const [page, setPage] = useState<PageAnyOut | null>(null);
  const [error, setError] = useState<unknown>(null);
  const opened = useRef(onOpen);
  opened.current = onOpen;
  useEffect(() => {
    let live = true;
    setPage(null); setError(null);
    getPage(course.id, pageId)
      .then((p) => { if (!live) return; setPage(p); opened.current(); })
      .catch((e) => { if (live) setError(e); });
    return () => { live = false; };
  }, [course.id, pageId]);
  if (error) return <ErrorState variant="inline" message={errorText(error)} />;
  if (!page) return <LoadingState rows={3} />;
  // a body split into screen cards (`section.lesson-card`, server renderer) brings its own cards: no outer card
  // a lesson unit (step 1 S4) shows its text on the page itself, between the video and the check
  const cards = page.body_html.includes('<section class="lesson-card"');
  return (
    // phones (mobile fix, one surface level): the text sits on the page, like the screen cards (globals.css)
    <article className={cn("min-w-0", !cards && !plain && "rounded-card border border-slate-200 bg-white p-4 max-sm:rounded-none max-sm:border-0 max-sm:bg-transparent max-sm:p-0 sm:p-6")}>
      <SafeHtml html={page.body_html} />
    </article>
  );
}

export function LessonView({ moduleId, itemId }: { moduleId: string; itemId: string }) {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const profile = useProfile(); // G1: the subject mark and name of the lesson meta
  const router = useRouter();
  const reasonText = useLockReasonText();
  const reqText = useRequirementText();
  const errorText = useModuleErrorText();
  const { data, setData, error, loading, load } = useOutline();
  // redesign S4: an exam course shows the course menu (plan marks and «Далее» from the cached «Уроки» answer, if any)
  const examSpace = !!useExamSpaceContext();
  const cachedPath = useMemo(() => (examSpace ? peekExamPath(course.id)?.courses.find((c) => c.id === course.id) ?? null : null),
    [examSpace, course.id]);
  const grid = useGridModel(data?.modules ?? NO_MODULES, cachedPath ? cachedPath.next : undefined, data?.up_next ?? null, cachedPath?.modules);
  const [menuOpen, setMenuOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const base = `/${lang}/courses/${course.id}`;
  // step 3a S2: in the course space the compact header is no heading, so the lesson title is the page's h1
  const examPrep = inCourseSpace(course);
  const readOnly = course.my_enrollment.role !== "student" || !!course.my_enrollment.read_only || course.status === "concluded";
  const syllabusHref = examPrep ? `${base}/lessons` : `${base}/modules`;

  // step 1 S4: the lesson rows are the own rows; an attached video or check is part of its owner's page
  const lessons = useMemo(() => ownRows(data?.modules ?? []) as LessonRef[], [data]);
  const current = lessons.find((l) => l.item.id === itemId && l.mod.id === moduleId) ?? null;
  const attachedTo = useMemo(() => {
    const it = data?.modules.find((m) => m.id === moduleId)?.items.find((i) => i.id === itemId);
    return it ? ownerOf(it) : null;
  }, [data, moduleId, itemId]);
  const locked = current ? isLocked(current.mod, current.item) : false;
  // lesson course requests C3: a quiz placed in the lesson stays here (its card below); other assignments go to the lobby
  const forward = !!current && !locked && current.item.kind === "assignment" && !isLessonQuiz(current.item);

  const replaceModule = useCallback((next: ModuleStudentOut) => {
    setData((cur) => (cur ? { ...cur, modules: cur.modules.map((m) => (m.id === next.id ? next : m)) } : cur));
  }, [setData]);

  // assignments have their own route (the lobby), lesson quizzes excepted
  useEffect(() => {
    if (forward && current) router.replace(lessonHref(base, current));
  }, [forward, current, base, router]);
  // an attached video or check opens its lesson
  useEffect(() => {
    if (attachedTo) router.replace(lessonRoute(base, moduleId, attachedTo));
  }, [attachedTo, base, moduleId, router]);

  // the view fact, once per lesson, when the student reaches the content (design 4); the course bar refreshes after
  const viewed = useRef(false);
  const curModule = current?.mod.id ?? null;
  const curItem = current?.item.id ?? null;
  const curDone = current ? isDone(current.item) : false;
  const markViewed = useCallback(() => {
    if (!curModule || !curItem || locked || readOnly || viewed.current) return;
    viewed.current = true;
    if (curDone) return;
    recordView(course.id, curModule, curItem)
      .then((m) => { replaceModule(m); void load(true); })
      .catch(() => undefined); // a convenience fact: the content is already open
  }, [curModule, curItem, curDone, locked, readOnly, course.id, replaceModule, load]);

  // the attached video's view fact (its 90 %); the «Просмотрено» chip follows the outline
  const videoSent = useRef<string | null>(null);
  const videoWatched = useCallback((videoItemId: string) => {
    if (!curModule || readOnly || videoSent.current === videoItemId) return;
    videoSent.current = videoItemId;
    recordView(course.id, curModule, videoItemId)
      .then((m) => { replaceModule(m); void load(true); })
      .catch(() => undefined);
  }, [curModule, readOnly, course.id, replaceModule, load]);
  const refresh = useCallback(() => { void load(true); }, [load]);

  if (error && !data) return <ErrorState message={errorText(error)} onRetry={() => void load()} retrying={loading} />;
  if (!data || forward || attachedTo) return <LoadingState rows={4} />;

  const back = (
    <Link href={syllabusHref} className={cn("inline-flex min-h-11 items-center gap-1 self-start rounded-control text-sm font-medium text-brand-700 hover:underline", focusRing)}>
      <ArrowLeft aria-hidden="true" className="h-4 w-4 shrink-0" />
      <span className="min-w-0 break-words">{examPrep ? t("course.tabs.lessons") : t("modules.overview.syllabusTitle")}</span>
    </Link>
  );
  if (!current) {
    return (
      <div className="space-y-4">
        {back}
        <EmptyState mascot="thinking" title={t("modules.lesson.notFoundTitle")} description={t("modules.lesson.notFoundBody")}
          action={<LinkButton href={syllabusHref} variant="secondary">{t("modules.overview.toSyllabus")}</LinkButton>} />
      </div>
    );
  }

  const { mod, item } = current;
  const title = pickLocalized(item.title, lang, course.default_language) || t("modules.untitledItem");
  const moduleTitle = pickLocalized(mod.title, lang, course.default_language) || t("modules.untitledModule");
  const inModule = lessons.filter((l) => l.mod.id === mod.id);
  const moduleNumber = (mod as UnitModule).number ?? data.modules.findIndex((m) => m.id === mod.id) + 1;
  // an exam course groups modules by subject: name the module as «Уроки» shows it (owner 2026-12-18), never the
  // course-wide number (it jumped 1, 28 / 2, 4, 6 inside the groups)
  const moduleRef = examSpace ? grid.refs.get(mod.id) : undefined;
  const moduleName = moduleRef ? moduleRefLabel(t, profile, moduleRef) : t("modules.lesson.moduleEyebrow", { n: moduleNumber });
  const req = item.requirement;
  const met = !!req?.met;
  const done = isDone(item);
  const accessLocked = locked && isAccessLocked(item);
  const duration = formatDuration(item.duration_s, t);
  const subject = subjectOf(mod);
  const subjectMark = subject ? subjectIcon(profile, subject) : null; // G1: the profile's icon name

  // step 1 S4: a lesson unit (a page that owns a video and / or a check); a locked owner carries no lesson block
  const lesson = !locked ? lessonOf(item) : null;
  const videoItem = lesson?.video_item_id ? mod.items.find((i) => i.id === lesson.video_item_id) ?? null : null;
  const checkItem = lesson?.check_item_id ? mod.items.find((i) => i.id === lesson.check_item_id) ?? null : null;
  const lessonUrl = lessonRoute(base, mod.id, item.id);

  const toggleDone = async (value: boolean) => {
    setBusy(true);
    setActionError(null);
    try {
      replaceModule(await setDone(course.id, mod.id, item.id, value));
      void load(true);
    } catch (e) {
      setActionError(e);
    } finally {
      setBusy(false);
    }
  };
  const download = async () => {
    if (!item.link?.file_id) return;
    setBusy(true);
    setActionError(null);
    markViewed();
    try {
      await downloadCourseFile(course.id, item.link.file_id);
    } catch (e) {
      setActionError(e);
    } finally {
      setBusy(false);
    }
  };

  // the body's own action is the page's primary until the lesson is done
  const lessonQuiz = isLessonQuiz(item);
  const bodyPrimary = !done && (item.kind === "file" || (item.kind === "url" && !item.video) || lessonQuiz);
  // the video sits above the title (mock_lesson_*): the attached one of a lesson unit, or a legacy video row
  let media: React.ReactNode = null;
  let body: React.ReactNode = null;
  if (accessLocked) {
    body = <ProLockCard />;
  } else if (locked) {
    const reasons = mod.state === "locked" ? mod.lock_reasons.map((r) => reasonText(r, course.default_language)) : [t("modules.reason.sequentialItem")];
    body = (
      <div className="rounded-card border border-slate-200 bg-white p-5">
        <p className="flex items-center gap-2 text-base font-semibold text-slate-900"><Lock aria-hidden="true" className="h-5 w-5 text-slate-500" />{t("modules.lesson.lockedTitle")}</p>
        {reasons.length > 0 && (
          <ul className="mt-2 space-y-1 text-sm leading-6 text-slate-700">{reasons.map((r, i) => <li key={i} className="break-words">{r}</li>)}</ul>
        )}
        <LinkButton href={syllabusHref} variant="secondary" className="mt-4 w-full sm:w-auto">{t("modules.overview.toSyllabus")}</LinkButton>
      </div>
    );
  } else if (lessonQuiz) {
    body = <LessonQuizCard key={item.id} item={item} lessonUrl={lessonUrl} primary={bodyPrimary} readOnly={readOnly} onOpen={markViewed} />;
  } else if (item.kind === "url" && item.video) {
    media = <VideoPlayer key={item.id} video={item.video} title={title} onPlay={markViewed} />;
  } else if (item.kind === "video" && item.video_file) {
    media = <LessonVideo key={item.id} courseId={course.id} moduleId={mod.id} itemId={item.id} title={title}
      durationS={item.video_file.duration_s} onWatched={readOnly ? undefined : markViewed} />;
  } else if (item.kind === "page" && item.link?.page_id) {
    body = <PageLessonBody key={item.link.page_id} pageId={item.link.page_id} onOpen={markViewed} plain={!!lesson} />;
  } else if (item.kind === "url" && item.link?.url) {
    body = (
      <div className="rounded-card border border-slate-200 bg-white p-5">
        <p className="text-base font-semibold text-slate-900">{t("modules.lesson.externalTitle")}</p>
        <p className="mt-1 text-sm leading-5 text-slate-600">{t("modules.lesson.externalBody")}</p>
        <a href={item.link.url} target="_blank" rel="noopener noreferrer" onClick={markViewed}
          className={buttonClasses({ variant: bodyPrimary ? "primary" : "secondary", className: "mt-4 w-full sm:w-auto" })}>
          {t("modules.lesson.openLink")}<ExternalLink aria-hidden="true" className="h-4 w-4" /><span className="sr-only">{t("modules.opensNewTab")}</span>
        </a>
      </div>
    );
  } else if (item.kind === "file" && item.link?.file_id) {
    body = (
      <div className="rounded-card border border-slate-200 bg-white p-5">
        <p className="text-sm leading-5 text-slate-600">{t("modules.lesson.fileBody")}</p>
        <Button className="mt-3 w-full sm:w-auto" variant={bodyPrimary ? "primary" : "secondary"} onClick={() => void download()} loading={busy}
          leftIcon={<Download aria-hidden="true" className="h-4 w-4" />}>
          {t("modules.download")}
        </Button>
      </div>
    );
  }
  if (lesson && videoItem?.video_file) {
    const vTitle = pickLocalized(videoItem.title, lang, course.default_language) || title;
    media = <LessonVideo key={videoItem.id} courseId={course.id} moduleId={mod.id} itemId={videoItem.id} title={vTitle}
      durationS={videoItem.video_file.duration_s} watched={lesson.video_done || isDone(videoItem)}
      onWatched={readOnly ? undefined : () => videoWatched(videoItem.id)} />;
  }
  let check: React.ReactNode = null;
  if (lesson?.check && checkItem && !readOnly && isLocked(mod, checkItem)) {
    // sux-fix1: a locked check says so up front (Pro: the one Pro button), never a «Начать» that then fails
    check = <LockedCheck pro={isAccessLocked(checkItem)} />;
  } else if (lesson?.check) {
    const assessmentId = lesson.check.assessment_id;
    check = assessmentId && inlineEligible(lesson.check)
      ? <InlineCheck key={assessmentId} assessmentId={assessmentId} check={lesson.check} checkItem={checkItem} lessonUrl={lessonUrl} readOnly={readOnly} onFinished={refresh} />
      : checkItem ? <LessonQuizCard key={checkItem.id} item={checkItem} lessonUrl={lessonUrl} primary={false} readOnly={readOnly} onOpen={() => undefined} /> : null;
  }

  // the done line: a lesson unit shows only the «mark done» control (its ✓ is in the outline); legacy rows as before
  let doneRow: React.ReactNode = null;
  if (lessonQuiz && done) {
    doneRow = null; // the quiz card shows ✓
  } else if (req && !locked) {
    if (met) {
      doneRow = (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
          <p className="inline-flex items-center gap-2 text-base font-semibold text-success-800"><CheckCircle2 aria-hidden="true" className="h-5 w-5" />{t("modules.lesson.done")}</p>
          {req.type === "mark_done" && !readOnly && (
            <Button variant="link" onClick={() => void toggleDone(false)} disabled={busy}>{t("modules.lesson.undo")}</Button>
          )}
        </div>
      );
    } else if (req.type === "mark_done" && !readOnly) {
      doneRow = (
        <Button variant="secondary" className="w-full sm:w-auto" onClick={() => void toggleDone(true)} loading={busy} leftIcon={<CheckCircle2 aria-hidden="true" className="h-4 w-4" />}>
          {t("modules.lesson.markDone")}
        </Button>
      );
    } else if (!lesson) {
      doneRow = <p className="text-sm leading-5 text-slate-600">{reqText(req.type, req.threshold)}</p>;
    }
  } else if (!locked && done && !lesson) {
    doneRow = <p className="inline-flex items-center gap-2 text-sm font-medium text-success-800"><CheckCircle2 aria-hidden="true" className="h-4 w-4" />{t("modules.lesson.done")}</p>;
  }

  // redesign S4: an exam course numbers lessons as its grid does (lesson squares; the review is no lesson)
  const gridModule = examSpace ? grid.grids.find((g) => g.mod.id === mod.id) ?? null : null;
  const gridAt = gridModule ? gridModule.lessons.findIndex((sq) => sq.item.id === item.id) : -1;
  const position = gridAt >= 0 ? gridAt + 1 : inModule.findIndex((l) => l.item.id === item.id) + 1;
  const inModuleTotal = gridAt >= 0 && gridModule ? gridModule.total : inModule.length;
  const meta: React.ReactNode[] = [];
  if (subject) meta.push(<span key="s">{subjectLabel(t, profile, subject)}</span>);
  if (inModuleTotal > 1) meta.push(<span key="p" className="tabular-nums">{t("modules.lesson.positionInModule", { n: position, total: inModuleTotal })}</span>);
  if (!locked && duration) meta.push(<span key="d" className="tabular-nums">{duration}</span>);
  const outlineHead = (
    <>
      <span className="block text-xs font-semibold uppercase tracking-wide text-slate-500">{moduleName}</span>
      <span className="mt-0.5 block break-words text-base font-semibold leading-6 text-slate-900">{moduleTitle}</span>
    </>
  );

  // redesign S4: the course menu (exam courses): left from 1024 px, the current module expanded; below, one button
  // «Модуль N · урок k из t» opens it in a sheet. Other courses keep the module column on the right.
  const menuButtonText = gridModule && gridAt >= 0
    ? t("exam.grid.menu.lessonButton", { module: moduleName, k: gridAt + 1, total: gridModule.total })
    : moduleName;
  const menu = (inSheet: boolean) => (
    <CourseMenu data={grid.menu} mode="lesson" expandModuleId={mod.id} currentItemId={item.id}
      onNavigate={inSheet ? () => setMenuOpen(false) : undefined} />
  );
  const mainColumn = (
    <div className={cn("flex min-w-0 flex-col gap-5 max-sm:gap-4", examSpace && "w-full max-w-[45rem]")}>
      <div className="hidden sm:flex">{back}</div>
      {examSpace ? (
        <button type="button" onClick={() => setMenuOpen(true)} aria-haspopup="dialog" data-testid="lesson-menu-button"
          className={cn("flex min-h-12 w-full items-center gap-2.5 rounded-card border border-slate-200 bg-white px-3 py-1.5 text-left hover:bg-slate-50 lg:hidden", focusRing)}>
          <ListTree aria-hidden="true" className="h-5 w-5 shrink-0 text-brand-700" />
          <span className="min-w-0 flex-1">
            <span className="block text-xs leading-4 text-slate-500">{menuButtonText}</span>
            <span className="block truncate text-sm font-semibold leading-5 text-slate-900">{moduleTitle}</span>
          </span>
          <ChevronDown aria-hidden="true" className="h-5 w-5 shrink-0 -rotate-90 text-slate-500" />
        </button>
      ) : (
        /* phones and tablets: the module's lessons in one collapsible row above the lesson */
        <details className="group rounded-card border border-slate-200 bg-white lg:hidden">
          <summary className={cn("flex min-h-14 cursor-pointer list-none items-center gap-3 px-4 py-2 max-sm:min-h-12 max-sm:gap-2.5 max-sm:px-3 max-sm:py-1.5 [&::-webkit-details-marker]:hidden", focusRing, "focus-visible:ring-inset focus-visible:ring-offset-0")}>
            <ListTree aria-hidden="true" className="h-5 w-5 shrink-0 text-brand-700" />
            <span className="min-w-0 flex-1">
              <span className="block text-xs leading-4 text-slate-500">{t("modules.lesson.moduleOutline")}</span>
              <span className="block truncate text-sm font-semibold leading-5 text-slate-900 sm:whitespace-normal sm:break-words">{moduleTitle}</span>
            </span>
            <ChevronDown aria-hidden="true" className="h-5 w-5 shrink-0 text-slate-500 transition-transform group-[[open]]:rotate-180" />
          </summary>
          <div className="space-y-1 border-t border-slate-100 p-2">
            <LessonOutline rows={inModule} current={current} track={!readOnly} />
            <div className="px-2 pt-1 sm:hidden">{back}</div>
          </div>
        </details>
      )}
        {media}
        <div className="min-w-0">
          {/* exam-prep courses show no course header here: the lesson title is the page's h1 */}
          {examPrep
            ? <h1 className={cn(STUDENT_TITLE, "break-words")}>{title}</h1>
            : <h2 className="break-words text-2xl font-bold leading-8 text-slate-900 max-sm:text-title">{title}</h2>}
          {meta.length > 0 && (
            <p className="mt-1.5 flex flex-wrap items-center gap-x-1.5 gap-y-1 text-sm leading-5 text-slate-600 max-sm:mt-1 max-sm:text-meta">
              {subjectMark && <SubjectBadge subject={subject} size="sm" className="mr-0.5 max-sm:h-5 max-sm:w-5" />}
              {meta.map((m, i) => <React.Fragment key={i}>{i > 0 && <span aria-hidden="true">·</span>}{m}</React.Fragment>)}
            </p>
          )}
        </div>
        {body}
        {/* sux-fix1: the check card is as wide as the text's screen cards (`.page-body section.lesson-card`: the 40 rem
            text column + padding + border), not the whole column */}
        {check && <div className="w-full max-w-[calc(43rem+2px)]">{check}</div>}
        {actionError ? <ErrorState variant="inline" message={errorText(actionError)} /> : null}
        {doneRow && <div className="flex flex-col sm:items-start">{doneRow}</div>}
        <LessonPager lessons={lessons} current={current} track={!readOnly} />
    </div>
  );
  if (examSpace) {
    return (
      <SquareTipProvider>
        <div className="grid w-full gap-6 lg:grid-cols-[312px_minmax(0,1fr)] lg:items-start xl:gap-8">
          <aside className="hidden min-w-0 rounded-card border border-slate-200 bg-white px-3 py-4 lg:sticky lg:top-[calc(var(--bar-h,0px)+2rem)] lg:block lg:max-h-[calc(100vh-4rem-var(--bar-h,0px))] lg:overflow-y-auto">
            {menu(false)}
          </aside>
          {mainColumn}
        </div>
        <CourseMenuSheet open={menuOpen} onClose={() => setMenuOpen(false)}>{menu(true)}</CourseMenuSheet>
      </SquareTipProvider>
    );
  }

  return (
    <div className="grid w-full gap-6 lg:grid-cols-[minmax(0,1fr)_320px] lg:items-start xl:gap-8">
      {mainColumn}
      <aside className="hidden min-w-0 lg:sticky lg:top-[calc(var(--bar-h,0px)+2rem)] lg:block lg:max-h-[calc(100vh-4rem-var(--bar-h,0px))] lg:overflow-y-auto">
        <div className="rounded-card border border-slate-200 bg-white p-3">
          <p className="border-b border-slate-100 px-2 pb-3 pt-1">{outlineHead}</p>
          <div className="pt-2"><LessonOutline rows={inModule} current={current} track={!readOnly} /></div>
        </div>
      </aside>
    </div>
  );
}
