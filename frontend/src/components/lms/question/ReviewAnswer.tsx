"use client";

// Session A2: the read-only answer of the types without option rows (numeric, short text, matching, fill in the blank,
// ordering, essay) with the key when present; moved from the result page's ReviewItemCard.
import React from "react";
import { useTranslation } from "@/lib/i18n/context";
import { MathRenderer } from "@/components/math/MathRenderer";
import type { StudentQuestion } from "@/lib/lms/attemptTypes";
import type { StudentQuestionOut } from "@/lib/lms/contentTypes";
import { keyEntryText } from "./VerdictBox";

export function ReviewAnswer({ question: q, response, keyData: key, answerLabel }: {
  question: StudentQuestion;
  response: Record<string, unknown> | null;
  keyData: Record<string, unknown> | null;
  answerLabel: string;
}) {
  const { t } = useTranslation();
  const resp = response ?? {};
  const sd = q.data as StudentQuestionOut["data"]; // Phase 10 S1: structured fields
  const keyList = (name: string): Record<string, unknown>[] => (key && Array.isArray(key[name]) ? (key[name] as Record<string, unknown>[]) : []);

  return (
    <>
      {(q.type === "numeric" || q.type === "short_text") && (
        <dl className="grid gap-2 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-xs text-slate-500">{answerLabel}</dt>
            <dd className="font-mono font-medium">{(q.type === "numeric" ? (resp.value as string | undefined) : (resp.text as string | undefined)) || t("results.noAnswer")}</dd>
          </div>
          {key && Array.isArray(key.answers) && key.answers.length > 0 && (
            <div><dt className="text-xs text-slate-500">{t("results.acceptedAnswers")}</dt><dd className="font-mono font-medium text-emerald-700">{key.answers.map((a) => keyEntryText(a) || JSON.stringify(a)).join(" ; ")}</dd></div>
          )}
        </dl>
      )}

      {q.type === "matching" && (() => {
        const given = (resp.pairs ?? {}) as Record<string, string>;
        const rightText = new Map((sd.rights ?? []).map((r) => [r.id, r.text]));
        const keyPairs = new Map(keyList("pairs").map((p) => [String(p.left_id), String(p.right_id)]));
        return (
          <ul className="space-y-2">
            {(sd.lefts ?? []).map((l) => {
              const g = given[l.id];
              const ok = key ? keyPairs.get(l.id) === g : false;
              const cls = !key ? "border-slate-200 bg-white" : ok ? "border-emerald-400 bg-emerald-50" : "border-red-300 bg-red-50";
              return (
                <li key={l.id} className={`rounded-xl border px-4 py-2.5 text-sm ${cls}`}>
                  <MathRenderer content={l.text} className="font-medium text-slate-900" />
                  <p className="text-slate-700">{answerLabel}: {g ? rightText.get(g) ?? g : t("results.noAnswer")}</p>
                  {key && !ok && <p className="font-medium text-emerald-700">{t("results.correctAnswer")}: {rightText.get(keyPairs.get(l.id) ?? "") ?? ""}</p>}
                </li>
              );
            })}
          </ul>
        );
      })()}

      {q.type === "fill_blank" && (() => {
        const given = (resp.blanks ?? {}) as Record<string, string>;
        const blanks = keyList("blanks");
        const n = blanks.length || sd.blank_count || Object.keys(given).length;
        return (
          <ol className="space-y-1 text-sm">
            {Array.from({ length: n }, (_, i) => {
              const answers = Array.isArray(blanks[i]?.answers) ? (blanks[i].answers as string[]) : null;
              return (
                <li key={i} className="rounded-xl border border-slate-200 px-4 py-2">
                  <span className="text-xs text-slate-500">{t("results.structured.blankN", { n: i + 1 })}</span>{" "}
                  <span className="font-mono font-medium">{given[String(i + 1)] || t("results.noAnswer")}</span>
                  {answers && <span className="block font-mono font-medium text-emerald-700">{t("results.acceptedAnswers")}: {answers.join(" ; ")}</span>}
                </li>
              );
            })}
          </ol>
        );
      })()}

      {q.type === "ordering" && (() => {
        const text = new Map((sd.items ?? []).map((i) => [i.id, i.text]));
        const given = Array.isArray(resp.order) ? (resp.order as string[]) : [];
        const correct = key && Array.isArray(key.order) ? (key.order as string[]) : null;
        return (
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <p className="mb-1 text-xs text-slate-500">{answerLabel}</p>
              {given.length ? (
                <ol className="space-y-1 text-sm">
                  {given.map((id, i) => (
                    <li key={`${id}-${i}`} className={`rounded-xl border px-3 py-1.5 ${correct ? (correct[i] === id ? "border-emerald-400 bg-emerald-50" : "border-red-300 bg-red-50") : "border-slate-200"}`}>
                      {i + 1}. {text.get(id) ?? id}
                    </li>
                  ))}
                </ol>
              ) : <p className="text-sm text-slate-500">{t("results.noAnswer")}</p>}
            </div>
            {correct && (
              <div>
                <p className="mb-1 text-xs text-slate-500">{t("results.correctAnswer")}</p>
                <ol className="space-y-1 text-sm">{correct.map((id, i) => <li key={id} className="rounded-xl border border-slate-200 px-3 py-1.5 text-emerald-700">{i + 1}. {text.get(id) ?? id}</li>)}</ol>
              </div>
            )}
          </div>
        );
      })()}

      {q.type === "essay" && (
        <div>
          <p className="mb-1 text-xs text-slate-500">{answerLabel}</p>
          {typeof resp.text === "string" && resp.text.trim() ? (
            <p className="whitespace-pre-wrap rounded-xl border border-slate-200 bg-slate-50 p-3 text-sm text-slate-900">{resp.text}</p>
          ) : (
            <p className="text-sm text-slate-500">{t("results.noAnswer")}</p>
          )}
        </div>
      )}
    </>
  );
}
