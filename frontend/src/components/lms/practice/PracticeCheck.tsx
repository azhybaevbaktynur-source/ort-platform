"use client";

// Phase 10 S3 (PHASE_10_DESIGN 3): "Check" under a practice question: correct / partial / wrong, the key, the explanation.
// Mounted by PlayerShell only when `state.is_practice`; ORT and other attempts never render it.
import React, { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "@/lib/i18n/context";
import { ErrorMessage } from "@/components/lms/ErrorMessage";
import { Button } from "@/components/ui";
import { checkPracticeItem, getPracticeFeedback } from "@/lib/lms/practice";
import { isLmsApiError } from "@/lib/lms/client";
import { VerdictBox } from "@/components/lms/question/VerdictBox";
import type { PracticeFeedback, StudentQuestion } from "@/lib/lms/attemptTypes";

/** Feedback of the checked items of a practice attempt; loaded once on mount (reload keeps the checks). */
export function usePracticeFeedback(attemptId: string, enabled: boolean) {
  const [fb, setFb] = useState<Record<number, PracticeFeedback>>({});
  const ref = useRef<Record<number, PracticeFeedback>>({});
  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    getPracticeFeedback(attemptId)
      .then((r) => {
        if (!alive) return;
        const m: Record<number, PracticeFeedback> = {};
        for (const f of r.items) m[f.position] = f;
        ref.current = { ...m, ...ref.current };
        setFb(ref.current);
      })
      .catch(() => { /* the check button still works; feedback is just not restored */ });
    return () => { alive = false; };
  }, [attemptId, enabled]);
  const add = useCallback((f: PracticeFeedback) => {
    ref.current = { ...ref.current, [f.position]: f };
    setFb(ref.current);
  }, []);
  return { fb, add, lockedRef: ref };
}

export function PracticeCheck({ attemptId, position, question, choiceOrder, feedback, answered, flush, onChecked }: {
  attemptId: string;
  position: number;
  question: StudentQuestion;
  /** the item's display order (the key's letters match the rows) */
  choiceOrder?: string[] | null;
  feedback: PracticeFeedback | undefined;
  /** the student has given an answer (an empty one is refused by the server anyway) */
  answered: boolean;
  /** `queue.flushNow()`: the check scores the stored answer, so it must be saved first. */
  flush: () => Promise<boolean | undefined>;
  onChecked: (f: PracticeFeedback) => void;
}) {
  const { t } = useTranslation();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const press = async () => {
    setBusy(true);
    setError(null);
    try {
      if ((await flush()) === false) { setError({ code: "practice_save_failed" }); return; }
      onChecked(await checkPracticeItem(attemptId, position));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  if (!feedback) {
    const empty = isLmsApiError(error) && error.code === "empty_response";
    return (
      <div className="mt-3">
        <Button onClick={() => void press()} loading={busy} disabled={!answered && !busy}>{t("practice.check")}</Button>
        {!answered && <p className="mt-2 text-xs text-slate-600">{t("practice.answerFirst")}</p>}
        {empty ? <p role="alert" className="mt-2 text-sm text-danger-700">{t("practice.answerFirst")}</p>
          : error && (error as { code?: string }).code === "practice_save_failed" ? <p role="alert" className="mt-2 text-sm text-danger-700">{t("practice.saveFailed")}</p>
          : error ? <ErrorMessage error={error} className="mt-2" /> : null}
      </div>
    );
  }

  // Session A2: the one VerdictBox (the key as option letters, the explanation through MathRenderer, never raw LaTeX);
  // the option rows above show the verdict too (ItemView in feedback mode)
  return (
    <div className="mt-3">
      <VerdictBox question={question} choiceOrder={choiceOrder ?? null} testId="practice-feedback"
        verdict={{ correctness: feedback.correctness, key: feedback.key ?? null, explanation: feedback.explanation }} />
    </div>
  );
}
