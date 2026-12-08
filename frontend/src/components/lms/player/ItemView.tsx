"use client";

import React from "react";
import type { StudentQuestion } from "@/lib/lms/attemptTypes";
import type { ResponseObj } from "./playerUtils";
import { QuestionView, type QuestionMode } from "@/components/lms/question/QuestionView";
import type { OptionVerdict } from "@/lib/lms/questionOptions";

/**
 * One question of the player with its answer input. Session A2: drawn by the one question card (`QuestionView`,
 * mode `answer`; a checked practice item shows its verdict on the rows, mode `feedback`).
 */
export function ItemView({
  question,
  choiceOrder,
  number,
  total,
  response,
  flagged,
  disabled,
  onChange,
  onToggleFlag,
  headingId,
  hideFlag,
  verdict,
}: {
  /** Phase 8b S3: id of the "Question n of N" heading (scrolling list: `item-<pos>-h`); default `q-<question id>-h`. */
  headingId?: string;
  /** Phase 10 S1: no flag button (practice). */
  hideFlag?: boolean;
  question: StudentQuestion;
  choiceOrder: string[] | null;
  number: number;
  total: number;
  response: ResponseObj;
  flagged: boolean;
  disabled?: boolean;
  onChange: (response: ResponseObj) => void;
  onToggleFlag: () => void;
  /** a checked practice item: its verdict on the option rows (the explanation stays in PracticeCheck) */
  verdict?: OptionVerdict | null;
}) {
  const mode: QuestionMode = verdict ? "feedback" : "answer";
  return (
    <QuestionView
      question={question}
      choiceOrder={choiceOrder}
      mode={mode}
      response={response}
      onChange={onChange}
      verdict={verdict ?? null}
      showVerdictBox={false}
      disabled={disabled}
      headingId={headingId}
      header={{ number, total, flag: hideFlag ? null : { on: flagged, toggle: onToggleFlag } }}
    />
  );
}
