"use client";

// Student step 1 S4 (docs/phases/STUDENT_STEP1_DESIGN.md §6.3, §5.1; mock_lesson_*): «Проверь себя» inside the lesson
// page. One question at a time: choose → «Ответить» → the server's verdict (the chosen option green or red, the
// correct one green) and the explanation → «Следующий вопрос»; dots show the progress; after the last answer the
// result line, «Ещё раз» (a new attempt; 429 → «Сегодня попыток больше нет») and «Разобрать ошибки» (the result page).
// The browser only ever has the student view of the current question; the key and the explanation arrive with the
// verdict of an answered item (`POST …/inline/answer`). A reload restores the open attempt (`GET …/inline`). Every
// inline check is a normal attempt, so Аналитика and Повторение see it. What the inline path cannot do (Pro or module
// lock, no attempts left, a check too long or not a lesson check, a read-only view) falls back to the lesson quiz
// card, which says it the way the lobby does.
import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowRight, Check, CheckCheck, Lock, RotateCcw, X } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { answerInline, getInline, startInline } from "@/lib/lms/inline";
import {
  choiceOptions, dotStates, keyValues, optionResponse, optionTone, resultCounts, responseValue, toStudentQuestion, wholeCount,
  type InlineFeedback, type InlineOption, type InlineStateOut, type LessonCheckOut, type OptionTone,
} from "@/lib/lms/inlineTypes";
import { listMyAttempts } from "@/lib/lms/attempts";
import type { ItemStudentOut } from "@/lib/lms/modulesTypes";
import type { StudentQuestion } from "@/lib/lms/attemptTypes";
import type { Lang } from "@/lib/lms/types";
import { optionLabel } from "@/lib/lms/optionLabel";
import { isLmsApiError } from "@/lib/lms/client";
import { useCourse } from "@/components/lms/CourseContext";
import { AssessmentError } from "@/components/lms/assessments/AssessmentError";
import { MathRenderer } from "@/components/math/MathRenderer";
import { ItemView } from "@/components/lms/player/ItemView";
import type { ResponseObj } from "@/components/lms/player/playerUtils";
import { withReturn } from "@/components/lms/player/returnPath";
import { Button, GoldPill, LoadingState, cn, focusRing } from "@/components/ui";
import { LessonQuizCard } from "./LessonQuizCard";

/** Codes after which the lesson quiz card takes over (it explains them with the lobby as the way on). */
const FALLBACK_CODES = new Set([
  "not_inline", "inline_too_long", "access_required", "item_locked", "module_locked", "max_attempts_reached",
  "attempts_exhausted", "access_code_required", "assessment_closed", "not_open_yet", "assessment_not_available",
]);

type Phase = "loading" | "intro" | "question" | "finished" | "fallback" | "pro";

/** The check card's frame (the inline check and its locked state share it). Phones (mobile fix, MOBILE_REVIEW §3.2,
 * one surface level): no card, the check sits on the page under a top rule, so the answers take the full width. */
const CARD = "space-y-4 rounded-card border border-slate-200 bg-white p-4 shadow-sm max-sm:rounded-none max-sm:border-0 max-sm:border-t max-sm:bg-transparent max-sm:px-0 max-sm:pb-0 max-sm:pt-4 max-sm:shadow-none sm:p-6";

function CardHead({ children }: { children?: React.ReactNode }) {
  const { t } = useTranslation();
  return (
    <div className="flex items-center gap-3">
      <span aria-hidden="true" className="flex h-8 w-8 shrink-0 items-center justify-center rounded-control bg-brand-50 text-brand-700">
        <CheckCheck className="h-4 w-4" />
      </span>
      <h2 id="inline-check-title" className="min-w-0 flex-1 text-lg font-semibold leading-7 text-slate-900">{t("modules.inline.title")}</h2>
      {children}
    </div>
  );
}

/** sux-fix1: a check the student cannot start yet, said up front (no «Начать» that then fails): a Pro module's check
 * with the one Pro button, or a module rule («Сначала выполните элементы выше»). */
export function LockedCheck({ pro }: { pro: boolean }) {
  const { lang, t } = useTranslation();
  return (
    <section aria-labelledby="inline-check-title" data-testid="inline-check-locked" className={CARD}>
      <CardHead><Lock aria-hidden="true" className="h-4 w-4 shrink-0 text-slate-400" /></CardHead>
      <p className="text-sm leading-6 text-slate-700">{pro ? t("modules.inline.proLocked") : t("modules.reason.sequentialItem")}</p>
      {pro && (
        <GoldPill href={`/${lang}/pro`} icon={<Lock />} className="w-full justify-center sm:w-auto">{t("access.unlockPro")}</GoldPill>
      )}
    </section>
  );
}

const codeOf = (e: unknown): string | null => (isLmsApiError(e) ? e.code : (e as { code?: string } | null)?.code ?? null);
const statusOf = (e: unknown): number | null => (isLmsApiError(e) ? e.status : null);

function Dots({ total, feedback, current }: { total: number; feedback: InlineFeedback[]; current: boolean }) {
  const dots = dotStates(total, feedback, current);
  if (dots.length === 0) return null;
  return (
    <span aria-hidden="true" className="flex shrink-0 items-center gap-1.5">
      {dots.map((d, i) => (
        <span key={i} className={cn("h-2 rounded-full transition-all",
          d === "current" ? "w-5 bg-brand-600" : "w-2",
          d === "correct" && "bg-success-600", d === "wrong" && "bg-danger-500", d === "todo" && "bg-slate-200")} />
      ))}
    </span>
  );
}

const TONE: Record<OptionTone, string> = {
  idle: "border-slate-200 bg-white text-slate-800",
  selected: "border-brand-600 bg-brand-50/40 ring-1 ring-brand-600 font-medium text-slate-900",
  "chosen-correct": "border-success-300 bg-success-50 font-medium text-slate-900",
  "chosen-wrong": "border-danger-300 bg-danger-50 text-slate-900",
  correct: "border-success-300 bg-white text-slate-900",
};

/** Exported for the diagnostic runner (D5a): the same option row, never with a verdict there. */
export function OptionRow({ option, language, tone, answered, disabled, onPick }: {
  option: InlineOption; language: string; tone: OptionTone; answered: boolean; disabled: boolean; onPick: () => void;
}) {
  const { t } = useTranslation();
  const on = tone === "selected" || tone === "chosen-correct" || tone === "chosen-wrong";
  const badge = tone === "chosen-correct" ? "bg-success-700 text-white" : tone === "chosen-wrong" ? "bg-danger-600 text-white"
    : tone === "selected" ? "bg-brand-600 text-white" : "border border-slate-200 bg-slate-100 text-slate-700";
  const verdict = tone === "chosen-correct" || tone === "correct" ? t("modules.inline.optionCorrect")
    : tone === "chosen-wrong" ? t("modules.inline.optionWrong") : null;
  return (
    <button type="button" role="radio" aria-checked={on} disabled={disabled} onClick={onPick}
      className={cn("flex min-h-11 w-full items-center gap-3 rounded-xl border px-4 py-3 text-left text-base transition-colors max-sm:min-h-12 max-sm:px-3", focusRing,
        TONE[tone], !answered && tone === "idle" && "hover:border-brand-300 hover:bg-slate-50/50",
        answered && tone === "idle" && "text-slate-500", "disabled:cursor-default")}>
      <span aria-hidden="true" className={cn("flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-sm font-semibold", badge)}>
        {optionLabel(option.letter, language)}
      </span>
      <span className="flex min-w-0 flex-1 flex-col gap-2 break-words">
        {option.labelKey ? <span>{t(option.labelKey)}</span> : option.text ? <MathRenderer content={option.text} className="leading-relaxed" /> : null}
        {option.imageUrl ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={option.imageUrl} alt="" className="max-h-40 w-auto rounded-md" />
        ) : null}
      </span>
      {(tone === "chosen-correct" || tone === "correct") && <Check aria-hidden="true" className="h-5 w-5 shrink-0 text-success-700" />}
      {tone === "chosen-wrong" && <X aria-hidden="true" className="h-5 w-5 shrink-0 text-danger-600" />}
      {verdict && <span className="sr-only">{`, ${verdict}`}</span>}
    </button>
  );
}

/** The key in words for the types without option rows (numeric, short text, …). */
function keyLine(q: StudentQuestion, key: Record<string, unknown>, t: (k: string) => string): string {
  if (Array.isArray(key.answers) && key.answers.length) {
    return key.answers.map((a) => {
      if (a && typeof a === "object") {
        const o = a as Record<string, unknown>;
        if ("min" in o && "max" in o) return `${String(o.min)} – ${String(o.max)}`;
        if ("value" in o) return String(o.value);
        return "";
      }
      return String(a);
    }).filter(Boolean).join(" ; ");
  }
  if (typeof key.correct === "boolean") return key.correct ? t("player.true") : t("player.false");
  const ids = keyValues(key);
  const choices = q.data.choices ?? [];
  return ids.map((id) => choices.find((c) => c.id === id)?.text ?? id).join("; ");
}

export function InlineCheck({ assessmentId, check, checkItem, lessonUrl, readOnly, onFinished }: {
  assessmentId: string;
  check: LessonCheckOut;
  /** the attached quiz row (the fallback card) */
  checkItem: ItemStudentOut | null;
  /** this lesson page: the result page's `return` */
  lessonUrl: string;
  readOnly: boolean;
  /** the attempt was finalized: the outline refreshes (check figures, done ticks) */
  onFinished: () => void;
}) {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const base = `/${lang}/courses/${course.id}`;
  const [phase, setPhase] = useState<Phase>(readOnly ? "fallback" : "loading");
  const [state, setState] = useState<InlineStateOut | null>(null);
  // the question on screen and, once answered, its verdict (the state moves on only with «Следующий вопрос»)
  const [shown, setShown] = useState<InlineStateOut["question"]>(null);
  const [verdict, setVerdict] = useState<InlineFeedback | null>(null);
  const [choice, setChoice] = useState<string | null>(null);
  const [response, setResponse] = useState<ResponseObj>(null);
  const [next, setNext] = useState<InlineStateOut | null>(null);
  const [lastAttempt, setLastAttempt] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [limitHit, setLimitHit] = useState(false);
  const stemRef = useRef<HTMLDivElement>(null);
  const feedbackRef = useRef<HTMLDivElement>(null);
  const finishedCb = useRef(onFinished);
  finishedCb.current = onFinished;

  // an attempt this card has loaded or started: its own state is the truth from then on (the lesson's refresh after the
  // last answer changes `check.state`, which must not replace the last verdict with the bare result)
  const live = useRef(false);

  const show = useCallback((s: InlineStateOut) => {
    live.current = true;
    setState(s);
    setLastAttempt(s.attempt_id);
    setVerdict(null);
    setChoice(null);
    setResponse(null);
    setNext(null);
    if (s.status === "in_progress" && s.question) {
      setShown(s.question);
      setPhase("question");
    } else {
      setShown(null);
      setPhase("finished");
    }
  }, []);

  const fail = useCallback((e: unknown): boolean => {
    const code = codeOf(e);
    if (code === "access_required") { setPhase("pro"); return true; } // sux-fix1: the Pro state, not the lobby card
    if (code && FALLBACK_CODES.has(code)) { setPhase("fallback"); return true; }
    if (statusOf(e) === 429 || code === "rate_limited") { setLimitHit(true); return true; }
    setError(e);
    return false;
  }, []);

  // first look: an open attempt is restored; a finished check shows its result; else the intro
  useEffect(() => {
    if (readOnly || live.current) return;
    let alive = true;
    const ctrl = new AbortController();
    (async () => {
      try {
        const rows = await listMyAttempts(course.id, assessmentId);
        if (!alive) return;
        const open = rows.find((a) => a.status === "in_progress");
        const finished = rows.filter((a) => a.status !== "in_progress" && a.status !== "void")
          .sort((a, b) => (b.submitted_at ?? b.started_at).localeCompare(a.submitted_at ?? a.started_at))[0];
        if (open) {
          const s = await getInline(open.id, ctrl.signal);
          if (alive) show(s);
          return;
        }
        if (finished) setLastAttempt(finished.id);
        setPhase(check.state === "done" && finished ? "finished" : "intro");
      } catch (e) {
        if (!alive) return;
        if (!fail(e)) { setError(null); setPhase("intro"); } // the intro still starts (or resumes) on the server
      }
    })();
    return () => { alive = false; ctrl.abort(); };
  }, [course.id, assessmentId, readOnly, check.state, show, fail]);

  const start = async () => {
    setBusy(true);
    setError(null);
    setLimitHit(false);
    try {
      show(await startInline(course.id, assessmentId));
      window.requestAnimationFrame(() => stemRef.current?.focus());
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  const question = shown && state ? toStudentQuestion(shown, lang as Lang) : null;
  const options = question && shown ? choiceOptions(question, shown.choice_order) : null;
  const picked: Record<string, unknown> | null = options
    ? (choice ? optionResponse(question!.type, choice) : null)
    : (response && Object.keys(response).length > 0 ? (response as Record<string, unknown>) : null);

  const answer = async () => {
    if (!state || !shown || !picked) return;
    setBusy(true);
    setError(null);
    try {
      const out = await answerInline(state.attempt_id, shown.position, picked);
      const feedback = [...state.feedback.filter((f) => f.position !== out.feedback.position), out.feedback];
      setVerdict(out.feedback);
      if (out.summary) {
        setState({ ...state, feedback, answered: feedback.length, status: "submitted", question: null, summary: out.summary });
        finishedCb.current();
      } else {
        setState({ ...state, feedback, answered: feedback.length });
        // the next question in the background (its student view only), so «Следующий вопрос» is instant
        getInline(state.attempt_id).then(setNext).catch(() => undefined);
      }
      window.requestAnimationFrame(() => feedbackRef.current?.focus());
    } catch (e) {
      if (codeOf(e) === "item_locked" && statusOf(e) === 409) {
        // already answered (another tab): the server's state is the truth
        try { show(await getInline(state.attempt_id)); } catch (e2) { fail(e2); }
      } else fail(e);
    } finally {
      setBusy(false);
    }
  };

  const goNext = async () => {
    if (!state) return;
    setBusy(true);
    setError(null);
    try {
      show(next ?? await getInline(state.attempt_id));
      window.requestAnimationFrame(() => stemRef.current?.focus());
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  if (phase === "pro") return <LockedCheck pro />;
  if (phase === "fallback") {
    return checkItem
      ? <LessonQuizCard key={checkItem.id} item={checkItem} lessonUrl={lessonUrl} primary={false} readOnly={readOnly} onOpen={() => undefined} />
      : null;
  }

  const total = state?.total ?? check.questions ?? 0;
  const feedback = state?.feedback ?? [];
  const answered = !!verdict;
  const finishedNow = phase === "finished" || (answered && state?.status === "submitted");
  const counts = state?.status === "submitted" ? resultCounts(state.summary, feedback, total) : null;
  const stored = wholeCount(check.points, check.points_possible);
  const reviewHref = lastAttempt ? withReturn(`${base}/attempts/${lastAttempt}/result`, lessonUrl) : null;
  const n = Math.min(total, feedback.length + (answered ? 0 : 1));

  const resultBlock = finishedNow ? (
    <div className="space-y-3 border-t border-slate-100 pt-4">
      <p className="text-base font-semibold text-slate-900" role="status">
        {counts
          ? t("modules.inline.result", { correct: counts.correct, total: counts.total })
          : stored ? t("modules.inline.result", { correct: stored.n, total: stored.of })
            : t("modules.inline.resultDone")}
      </p>
      {limitHit && <p role="alert" className="rounded-control border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-sm text-amber-900">{t("modules.inline.noAttemptsToday")}</p>}
      <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center">
        <Button variant="secondary" className="w-full sm:w-auto" loading={busy} disabled={limitHit} onClick={() => void start()}
          leftIcon={<RotateCcw aria-hidden="true" className="h-4 w-4" />}>
          {t("modules.inline.again")}
        </Button>
        {reviewHref && (
          <Link href={reviewHref} className={cn("inline-flex min-h-11 items-center justify-center gap-1 rounded-control px-2 text-sm font-medium text-brand-700 hover:underline", focusRing)}>
            {t("modules.inline.reviewMistakes")}<ArrowRight aria-hidden="true" className="h-4 w-4 shrink-0" />
          </Link>
        )}
      </div>
    </div>
  ) : null;

  return (
    <section aria-labelledby="inline-check-title" data-testid="inline-check" className={CARD}>
      <CardHead>
        {total > 0 && (phase === "question" || phase === "intro") && <Dots total={total} feedback={feedback} current={phase === "question" && !finishedNow} />}
      </CardHead>

      {phase === "loading" && <LoadingState rows={2} />}

      {phase === "intro" && (
        <div className="space-y-3">
          <p className="text-sm leading-6 text-slate-600">
            {total > 0 ? t("modules.inline.intro", { count: total }) : t("modules.inline.introNoCount")}
          </p>
          {limitHit && <p role="alert" className="rounded-control border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-sm text-amber-900">{t("modules.inline.noAttemptsToday")}</p>}
          <Button className="w-full sm:w-auto" loading={busy} disabled={limitHit} onClick={() => void start()}>{t("modules.inline.start")}</Button>
        </div>
      )}

      {phase === "question" && question && shown && (
        <div className="space-y-4">
          {question.passage?.body ? (
            <div className="max-h-72 overflow-y-auto rounded-control border border-slate-200 bg-slate-50 p-3 text-sm leading-6 text-slate-800">
              {question.passage.title ? <p className="mb-1 font-semibold">{question.passage.title}</p> : null}
              <MathRenderer content={question.passage.body} />
            </div>
          ) : null}
          {options ? (
            <>
              <div ref={stemRef} tabIndex={-1} className="space-y-3 outline-none">
                {question.stem ? <MathRenderer content={question.stem} className="text-base leading-relaxed text-slate-900 sm:text-lg" /> : null}
                {question.image_url ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={question.image_url} alt={t("player.imageAlt")} className="max-h-80 w-auto rounded-lg border border-slate-100" />
                ) : null}
                {question.type === "comparison" && (
                  <div className="grid grid-cols-2 gap-3">
                    {(["a", "b"] as const).map((k) => (
                      <div key={k} className="flex flex-col items-center rounded-xl border border-slate-200 bg-slate-50 p-3 text-center max-sm:bg-white max-sm:p-2.5">
                        <span className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                          {k === "a" ? t("player.comparison.columnA") : t("player.comparison.columnB")}
                        </span>
                        <MathRenderer content={(k === "a" ? question.data.column_a : question.data.column_b) || "—"} className="mt-1 text-lg font-semibold text-slate-900" />
                      </div>
                    ))}
                  </div>
                )}
              </div>
              <div role="radiogroup" aria-label={t("player.answers")} className="space-y-2">
                {options.map((o) => (
                  <OptionRow key={o.value} option={o} language={question.language} answered={answered}
                    tone={optionTone(o.value, answered ? responseValue(question.type, picked) : choice, verdict)}
                    disabled={answered || busy} onPick={() => setChoice((c) => (c === o.value ? null : o.value))} />
                ))}
              </div>
            </>
          ) : (
            <div ref={stemRef} tabIndex={-1} className="outline-none">
              <ItemView question={question} choiceOrder={shown.choice_order} number={n} total={total} response={response}
                flagged={false} hideFlag disabled={answered || busy} onChange={setResponse} onToggleFlag={() => undefined}
                headingId="inline-question-h" />
            </div>
          )}

          {verdict && (
            <div ref={feedbackRef} tabIndex={-1} role="status" data-testid="inline-feedback" data-correctness={verdict.correctness}
              className={cn("flex items-start gap-2 rounded-xl px-4 py-3 text-sm leading-6 outline-none max-sm:px-3 max-sm:py-2.5",
                verdict.correctness === "correct" ? "bg-success-50 text-success-900" : "bg-danger-50 text-danger-900")}>
              {verdict.correctness === "correct"
                ? <Check aria-hidden="true" className="mt-1 h-4 w-4 shrink-0 text-success-700" />
                : <X aria-hidden="true" className="mt-1 h-4 w-4 shrink-0 text-danger-600" />}
              <div className="min-w-0 flex-1 space-y-1">
                <p>
                  <span className="font-semibold">{verdict.correctness === "correct" ? t("modules.inline.correct") : t("modules.inline.wrong")}</span>
                  {verdict.correctness !== "correct" && !options && verdict.key && keyLine(question, verdict.key, t) && (
                    <> {t("results.correctAnswer")}: {keyLine(question, verdict.key, t)}</>
                  )}
                  {verdict.correctness !== "correct" && options && (() => {
                    const right = options.filter((o) => keyValues(verdict.key).includes(o.value));
                    return right.length > 0 ? <> {t("results.correctAnswer")}: {right.map((o) => optionLabel(o.letter, question.language)).join(", ")}.</> : null;
                  })()}
                </p>
                {verdict.explanation ? <MathRenderer content={verdict.explanation} className="whitespace-pre-line" /> : null}
              </div>
            </div>
          )}

          {error ? <AssessmentError error={error} /> : null}

          {!finishedNow && (
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-sm tabular-nums text-slate-600">{t("modules.inline.questionOf", { n, total })}</p>
              {answered ? (
                <Button size="lg" className="w-full sm:w-auto" loading={busy} onClick={() => void goNext()}
                  rightIcon={<ArrowRight aria-hidden="true" className="h-4 w-4" />}>
                  {t("modules.inline.next")}
                </Button>
              ) : (
                <Button size="lg" className="w-full sm:w-auto" loading={busy} disabled={!picked} onClick={() => void answer()}>
                  {t("modules.inline.answer")}
                </Button>
              )}
            </div>
          )}
        </div>
      )}

      {phase !== "question" && error ? <AssessmentError error={error} /> : null}
      {resultBlock}
    </section>
  );
}
