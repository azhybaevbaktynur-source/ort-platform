"use client";

import React from "react";
import { useTranslation } from "@/lib/i18n/context";
import { MathRenderer } from "@/components/math/MathRenderer";
import type { StudentQuestion } from "@/lib/lms/attemptTypes";

/** The question text and its image. `exam`: the player's size (md:text-lg, a 56 px floor); `compact`: inline / review. */
export function QuestionStem({ question, density = "exam" }: { question: Pick<StudentQuestion, "stem" | "image_url">; density?: "exam" | "compact" }) {
  const { t } = useTranslation();
  return (
    <>
      {question.stem ? (
        density === "exam" ? (
          <div className="min-h-[56px]">
            <MathRenderer content={question.stem} className="text-base leading-relaxed text-slate-900 md:text-lg" />
          </div>
        ) : (
          <MathRenderer content={question.stem} className="text-base leading-relaxed text-slate-900 sm:text-lg" />
        )
      ) : null}
      {question.image_url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={question.image_url} alt={t("player.imageAlt")} className="max-h-80 w-auto rounded-lg border border-slate-100" />
      ) : null}
    </>
  );
}
