"use client";

import React from "react";
import { useTranslation } from "@/lib/i18n/context";
import type { StudentQuestionOut } from "@/lib/lms/contentTypes";
import type { StudentQuestion } from "@/lib/lms/attemptTypes";
import { QuestionView } from "@/components/lms/question/QuestionView";
import { PassageView } from "@/components/lms/question/PassageView";

/** Read-only render of the student view (no key). Session A2: the one question card (`QuestionView`, mode `preview`)
 * and the one `PassageView` (the course template decides line numbers for passages without markers). */
export function StudentPreview({ q }: { q: StudentQuestionOut }) {
  const { t } = useTranslation();
  return (
    <div className="space-y-4">
      {q.passage && (
        <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4">
          <PassageView passage={q.passage} />
        </div>
      )}
      <div className="rounded-2xl border border-slate-200 bg-white p-5">
        <QuestionView question={q as unknown as StudentQuestion} choiceOrder={null} mode="preview" density="compact" response={null} />
        {q.points !== undefined && (
          <p className="mt-3 text-xs text-slate-500">{t("bank.preview.points", { n: String(q.points) })}</p>
        )}
      </div>
    </div>
  );
}
