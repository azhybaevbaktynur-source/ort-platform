"use client";

// Diagnostic onboarding D5a (DIAGNOSTIC_ONBOARDING_DESIGN C.4, C.6; owner 2026-12-07 follow-up (a)): the continuous block
// runner at `/courses/{exam}/start/run`. One «Начать диагностику» leads here; `POST /plan/diagnostic/start` resumes the
// open block or starts the next one, and after each block the student either continues (the same call again) or stops
// («Закончить сейчас → мой план»). A block is an ordinary untimed attempt: autosave per answer (`PUT /attempts/{id}/answers`),
// submit sends what is still unsaved; no verdict, no key until the plan page. «Сохранить и выйти» keeps the attempt open.
// One question at a time with the inline check's option rows (Cyrillic letters, KaTeX); comparison items show
// Column A / B with the answers A–D; a passage question shows its text above (phones, scrolling box) or beside it (lg).
import React, { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowLeft, ArrowRight, LogOut } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { getAttemptContent, saveAnswers, saveAnswersKeepalive, submitAttempt } from "@/lib/lms/attempts";
import type { AnswerIn, AttemptContent, StudentPassage } from "@/lib/lms/attemptTypes";
import { choiceOptions, optionResponse, responseValue } from "@/lib/lms/inlineTypes";
import { isLmsApiError } from "@/lib/lms/client";
import { dismissOnboarding, invalidatePlan, startDiagnostic, type DiagnosticStartOut } from "@/lib/lms/plan";
import { partLabel, useProfile } from "@/lib/lms/profile";
import { useCourse } from "@/components/lms/CourseContext";
import { useErrorText } from "@/components/lms/home/useErrorText";
import { MathRenderer } from "@/components/math/MathRenderer";
import { ItemView } from "@/components/lms/player/ItemView";
import { OptionRow } from "@/components/lms/modules/InlineCheck";
import { Button, ErrorState, LinkButton, LoadingState, Sheet, cn } from "@/components/ui";


type Phase = "loading" | "question" | "ended" | "error";
type Answers = Record<number, Record<string, unknown> | null>;

function Passage({ passage, className }: { passage: StudentPassage; className?: string }) {
  return (
    <div className={cn("rounded-control border border-slate-200 bg-slate-50 p-3 text-body text-slate-800 sm:p-4", className)}>
      {passage.title ? <p className="mb-1 font-semibold">{passage.title}</p> : null}
      <MathRenderer content={passage.body} className="leading-relaxed" />
    </div>
  );
}

export function DiagnosticRunner() {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const profile = useProfile();
  const router = useRouter();
  const errorText = useErrorText();
  const base = `/${lang}/courses/${course.id}`;

  const [phase, setPhase] = useState<Phase>("loading");
  const [block, setBlock] = useState<DiagnosticStartOut | null>(null);
  const [content, setContent] = useState<AttemptContent | null>(null);
  const [answers, setAnswers] = useState<Answers>({});
  const [idx, setIdx] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [saveFailed, setSaveFailed] = useState(false);
  const [endedAt, setEndedAt] = useState<number | null>(null);
  const pending = useRef(new Map<number, AnswerIn>());
  const inflight = useRef<Promise<void> | null>(null);
  const clock = useRef(0);
  const stemRef = useRef<HTMLDivElement>(null);
  const attemptId = block?.attempt.id ?? null;

  const begin = useCallback(async () => {
    setPhase("loading");
    setError(null);
    try {
      const out = await startDiagnostic(course.id);
      const c = await getAttemptContent(out.attempt);
      const a: Answers = {};
      for (const it of out.attempt.items) a[it.position] = it.response;
      const first = out.attempt.items.findIndex((it) => !it.response || Object.keys(it.response).length === 0);
      pending.current.clear();
      setBlock(out);
      setContent(c);
      setAnswers(a);
      setIdx(first >= 0 ? first : 0);
      setPhase("question");
      window.scrollTo({ top: 0 });
    } catch (e) {
      if (isLmsApiError(e) && e.code === "diagnostic_done") {
        invalidatePlan(course.id);
        router.replace(`${base}/plan`);
        return;
      }
      setError(e);
      setPhase("error");
    }
  }, [course.id, base, router]);

  useEffect(() => { void begin(); }, [begin]);

  // autosave: every change at once; a failed batch stays pending and goes with the next change or the submit
  const flush = useCallback(async (): Promise<void> => {
    if (!attemptId) return;
    if (inflight.current) { await inflight.current; }
    const batch = [...pending.current.values()];
    if (batch.length === 0) return;
    const run = (async () => {
      try {
        await saveAnswers(attemptId, batch);
        for (const b of batch) if (pending.current.get(b.position)?.client_ts === b.client_ts) pending.current.delete(b.position);
        setSaveFailed(false);
      } catch {
        setSaveFailed(true);
      }
    })();
    inflight.current = run;
    await run;
    inflight.current = null;
  }, [attemptId]);

  // leaving the page (tab hidden, closed): what is still unsaved goes with a keepalive request
  useEffect(() => {
    if (!attemptId) return;
    const out = () => {
      if (document.visibilityState === "hidden" && pending.current.size > 0) void saveAnswersKeepalive(attemptId, [...pending.current.values()]);
    };
    document.addEventListener("visibilitychange", out);
    return () => document.removeEventListener("visibilitychange", out);
  }, [attemptId]);

  const items = block?.attempt.items ?? [];
  const item = items[idx];
  const question = item && content && item.qv ? content.questions[item.qv] ?? block?.attempt.extra_questions?.[item.qv] ?? null : null;
  const passage = item && content ? (item.pv ? content.passages[item.pv] : null) ?? question?.passage ?? null : null;
  const options = question && item ? choiceOptions(question, item.choice_order) : null;
  const response = item ? answers[item.position] ?? null : null;
  const answeredCount = items.filter((it) => { const r = answers[it.position]; return !!r && Object.keys(r).length > 0; }).length;
  const unanswered = items.length - answeredCount;
  const last = idx === items.length - 1;

  const setResponse = (value: Record<string, unknown> | null) => {
    if (!item) return;
    clock.current = Math.max(clock.current + 1, Date.now());
    setAnswers((a) => ({ ...a, [item.position]: value }));
    pending.current.set(item.position, { position: item.position, response: value, client_ts: clock.current });
    void flush();
  };

  const go = (to: number) => {
    setIdx(Math.max(0, Math.min(items.length - 1, to)));
    window.requestAnimationFrame(() => { window.scrollTo({ top: 0 }); stemRef.current?.focus(); });
  };

  const finish = async () => {
    if (!attemptId) return;
    setBusy(true);
    setError(null);
    try {
      await flush();
      await submitAttempt(attemptId, { answers: [...pending.current.values()] });
      pending.current.clear();
      invalidatePlan(course.id);
      setEndedAt(Date.now());
      setPhase("ended");
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  const saveAndExit = async () => {
    setBusy(true);
    await flush();
    if (attemptId && pending.current.size > 0) await saveAnswersKeepalive(attemptId, [...pending.current.values()]);
    dismissOnboarding(course.id);
    invalidatePlan(course.id);
    router.push(base);
  };

  const toPlan = () => router.push(`${base}/plan`);

  // «Не знаю — дальше»: the item stays unanswered (never counted wrong, never in the estimates) and the next one opens
  const dontKnow = () => {
    if (!item) return;
    const r = answers[item.position];
    if (r && Object.keys(r).length > 0) setResponse(null);
    if (!last) go(idx + 1);
  };

  if (phase === "error") {
    return (
      <div className="mx-auto w-full max-w-2xl space-y-4">
        <h1 className="text-title font-bold text-slate-900">{t("plan.onboarding.diagTitle")}</h1>
        <ErrorState message={errorText(error)} onRetry={() => void begin()} />
        <LinkButton href={base} variant="secondary">{t("plan.diag.backToday")}</LinkButton>
      </div>
    );
  }
  if (phase === "loading" || !block) return <LoadingState rows={4} label={t("lms.common.loading")} />;

  const part = partLabel(t, profile, block.part);
  const next = block.next;
  const remainingAfter = Math.max(0, block.remaining_blocks - 1);
  // the block-end facts: questions and the minutes it took (left out after a long pause: save and exit, resumed later)
  const tookMin = endedAt ? Math.max(1, Math.round((endedAt - Date.parse(block.attempt.started_at)) / 60_000)) : null;
  const took = tookMin !== null && Number.isFinite(tookMin) && tookMin <= Math.max(30, (block.minutes ?? 10) * 3) ? tookMin : null;
  const half = block.block_no * 2 >= block.blocks_total && (block.block_no - 1) * 2 < block.blocks_total;
  const calm = half ? "plan.diag.calmHalf" : block.block_no % 2 === 1 ? "plan.diag.calmMore" : "plan.diag.calmLater";
  // progress of THIS block only (UX research §2.1: per-block bars restart at zero and fill quickly)
  const pct = items.length ? Math.round(((idx + 1) / items.length) * 100) : 0;

  const header = (
    <header className="border-b border-slate-200 pb-3 sm:rounded-card sm:border sm:bg-white sm:p-card">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-meta font-medium text-slate-600">{t("plan.diag.kicker")}</p>
          <h1 className="break-words text-heading font-semibold text-slate-900">
            {t("plan.diag.block", { n: block.block_no, total: block.blocks_total })} · {part}
          </h1>
        </div>
        <Button variant="link" size="sm" loading={busy && phase === "question"} onClick={() => void saveAndExit()}
          leftIcon={<LogOut aria-hidden="true" className="h-4 w-4" />} className="shrink-0 whitespace-normal text-right">
          {t("plan.diag.saveExit")}
        </Button>
      </div>
      <div className="mt-3 flex items-center gap-3">
        <div role="progressbar" aria-label={t("plan.diag.progressLabel")} aria-valuemin={1} aria-valuemax={items.length} aria-valuenow={idx + 1}
          className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-100">
          <div className="h-full rounded-full bg-brand-600 transition-all" style={{ width: `${pct}%` }} />
        </div>
        <p aria-live="polite" className="shrink-0 text-meta font-medium tabular-nums text-slate-700">
          {t("plan.diag.position", { n: idx + 1, total: items.length })}
        </p>
      </div>
      <p className="mt-2 text-meta text-slate-500">{t("plan.diag.noFeedback")}</p>
    </header>
  );

  const questionBody = question && item ? (
    <div ref={stemRef} tabIndex={-1} className="space-y-4 outline-none">
      {options ? (
        <>
          {question.stem?.trim() ? <div data-testid="diag-stem"><MathRenderer content={question.stem} className="text-body leading-relaxed text-slate-900 sm:text-lg" /></div> : null}
          {question.image_url ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={question.image_url} alt={t("player.imageAlt")} className="max-h-80 w-auto rounded-lg border border-slate-100" />
          ) : null}
          {question.type === "comparison" && (
            <div className="grid grid-cols-2 gap-3">
              {(["a", "b"] as const).map((k) => (
                <div key={k} className="flex flex-col items-center rounded-xl border border-slate-200 bg-slate-50 p-3 text-center">
                  <span className="text-meta font-semibold uppercase tracking-wide text-slate-600">
                    {k === "a" ? t("player.comparison.columnA") : t("player.comparison.columnB")}
                  </span>
                  <MathRenderer content={(k === "a" ? question.data.column_a : question.data.column_b) || "—"} className="mt-1 text-lg font-semibold text-slate-900" />
                </div>
              ))}
            </div>
          )}
          <div role="radiogroup" aria-label={t("player.answers")} className="space-y-2">
            {options.map((o) => {
              const chosen = responseValue(question.type, response) === o.value;
              return (
                <OptionRow key={o.value} option={o} language={question.language} answered={false}
                  tone={chosen ? "selected" : "idle"} disabled={busy}
                  onPick={() => setResponse(chosen ? null : optionResponse(question.type, o.value))} />
              );
            })}
          </div>
        </>
      ) : (
        <ItemView question={question} choiceOrder={item.choice_order} number={idx + 1} total={items.length} response={response}
          flagged={false} hideFlag disabled={busy} onChange={(r) => setResponse(r)} onToggleFlag={() => undefined}
          headingId="diag-question-h" />
      )}
    </div>
  ) : <LoadingState rows={2} />;

  const nav = (
    <div className="space-y-3 border-t border-slate-100 pt-4">
      {last && unanswered > 0 && <p className="text-meta text-slate-600">{t("plan.diag.unansweredNote", { count: unanswered })}</p>}
      {saveFailed && <p role="status" className="text-meta text-amber-800">{t("plan.diag.saveRetry")}</p>}
      {error ? <p role="alert" className="text-meta text-danger-700">{errorText(error)}</p> : null}
      <div className="flex justify-center">
        <Button variant="link" disabled={busy} onClick={dontKnow}>{t("plan.diag.dontKnow")}</Button>
      </div>
      <div className="flex items-center justify-between gap-3">
        <Button variant="secondary" disabled={idx === 0 || busy} onClick={() => go(idx - 1)}
          leftIcon={<ArrowLeft aria-hidden="true" className="h-4 w-4" />}>
          {t("plan.diag.prev")}
        </Button>
        {last ? (
          <Button loading={busy} onClick={() => void finish()}>{t("plan.diag.finishBlock")}</Button>
        ) : (
          <Button onClick={() => go(idx + 1)} rightIcon={<ArrowRight aria-hidden="true" className="h-4 w-4" />}>{t("plan.diag.next")}</Button>
        )}
      </div>
    </div>
  );

  return (
    <div className={cn("mx-auto flex w-full flex-col gap-section", passage ? "max-w-6xl" : "max-w-3xl")}>
      {header}
      {passage ? (
        <div className="grid gap-section lg:grid-cols-2 lg:items-start">
          <Passage passage={passage} className="max-h-72 overflow-y-auto lg:sticky lg:top-4 lg:max-h-[calc(100vh-8rem)]" />
          <div className="space-y-4">{questionBody}{nav}</div>
        </div>
      ) : (
        <div className="space-y-4">{questionBody}{nav}</div>
      )}

      <Sheet open={phase === "ended"} onClose={toPlan} title={t("plan.diag.blockDone", { n: block.block_no })}
        footer={
          <div className="flex w-full flex-col gap-2 sm:flex-row-reverse sm:justify-start">
            {next ? (
              <>
                <Button className="w-full sm:w-auto" onClick={() => void begin()}>
                  {t("plan.diag.continueNext", { part: partLabel(t, profile, next.part), minutes: next.minutes ?? 0 })}
                </Button>
                <Button variant="secondary" className="w-full sm:w-auto" onClick={toPlan}>{t("plan.diag.finishNow")}</Button>
              </>
            ) : (
              <Button className="w-full sm:w-auto" onClick={toPlan}>{t("plan.diag.seePlan")}</Button>
            )}
          </div>
        }>
        <p className="text-ui font-medium text-slate-900">
          {part} · {t("plan.diag.factItems", { count: items.length })}{took !== null ? ` · ${t("plan.diag.factMinutes", { minutes: took })}` : ""}
        </p>
        <p className="mt-2 text-body text-slate-700">{next ? t(calm) : t("plan.diag.allDone")}</p>
        {next && (
          <p className="mt-2 text-meta text-slate-600">
            {t("plan.diag.remaining", { count: remainingAfter, minutes: Math.max(0, block.remaining_minutes - (block.minutes ?? 0)) })}
          </p>
        )}
      </Sheet>
    </div>
  );
}
