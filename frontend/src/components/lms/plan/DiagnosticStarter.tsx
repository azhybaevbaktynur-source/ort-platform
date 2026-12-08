"use client";

// Session A3 (audit 02 §5.2, docs/designs/diagnostic.md C.6): `/courses/{exam}/start/run` is a thin starter. One
// `POST /plan/diagnostic/start` resumes the open block or starts the next one, and the block opens in the one player
// (`/courses/{exam}/attempts/{id}`, settings `diagnostic`); the page is replaced, so «Назад» leaves the diagnostic.
// Every block is done (`diagnostic_done`): the plan.
import React, { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useTranslation } from "@/lib/i18n/context";
import { isLmsApiError } from "@/lib/lms/client";
import { invalidatePlan, startDiagnostic } from "@/lib/lms/plan";
import { useCourse } from "@/components/lms/CourseContext";
import { useErrorText } from "@/components/lms/home/useErrorText";
import { ErrorState, LinkButton, LoadingState } from "@/components/ui";

export function DiagnosticStarter() {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const router = useRouter();
  const errorText = useErrorText();
  const base = `/${lang}/courses/${course.id}`;
  const [error, setError] = useState<unknown>(null);
  const started = useRef(false);

  const begin = useCallback(async () => {
    setError(null);
    try {
      const out = await startDiagnostic(course.id);
      router.replace(`${base}/attempts/${out.attempt.id}`);
    } catch (e) {
      if (isLmsApiError(e) && e.code === "diagnostic_done") {
        invalidatePlan(course.id);
        router.replace(`${base}/plan`);
        return;
      }
      setError(e);
    }
  }, [course.id, base, router]);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    void begin();
  }, [begin]);

  if (error) {
    return (
      <div className="mx-auto w-full max-w-2xl space-y-4">
        <h1 className="text-title font-bold text-slate-900">{t("plan.onboarding.diagTitle")}</h1>
        <ErrorState message={errorText(error)} onRetry={() => void begin()} />
        <LinkButton href={base} variant="secondary">{t("plan.diag.backToday")}</LinkButton>
      </div>
    );
  }
  return <LoadingState rows={4} label={t("lms.common.loading")} />;
}
