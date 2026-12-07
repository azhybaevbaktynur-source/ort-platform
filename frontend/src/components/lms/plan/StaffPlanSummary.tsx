"use client";

// Diagnostic onboarding D5a (DIAGNOSTIC_ONBOARDING_DESIGN C.6 «Teacher», Q6; UX research §8): one student's plan for
// the staff of the exam course (`GET /courses/{c}/people/{u}/plan`, teachers and assistants): the diagnostic status
// (blocks finished of N), the five part rows (correct of planned, band word), the module marks counted, and how many
// modules the student marked «Я это знаю» by hand. No class view in v1. Renders nothing on 404 (flag off, not an exam,
// not a student) or 403.
import React, { useEffect, useState } from "react";
import { useTranslation } from "@/lib/i18n/context";
import { bandKey, getStaffPlan, planOff, type PlanOut } from "@/lib/lms/plan";
import { partLabel, useProfile } from "@/lib/lms/profile";
import { useErrorText } from "@/components/lms/home/useErrorText";
import { ErrorState, LoadingState } from "@/components/ui";
import { countText } from "./PlanResult";

const MARKS = ["start_here", "review_first", "normal", "optional", "known"] as const;

export function StaffPlanSummary({ courseId, userId }: { courseId: string; userId: string }) {
  const { lang, t } = useTranslation();
  const profile = useProfile();
  const errorText = useErrorText();
  const [plan, setPlan] = useState<PlanOut | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let alive = true;
    setError(null);
    getStaffPlan(courseId, userId, lang).then((p) => { if (alive) setPlan(p); }, (e) => { if (alive) setError(e); });
    return () => { alive = false; };
  }, [courseId, userId, lang, tick]);

  if (planOff(error)) return null;
  if (error && !plan) return <ErrorState message={errorText(error)} onRetry={() => setTick((n) => n + 1)} />;
  if (!plan) return <LoadingState rows={3} label={t("lms.common.loading")} />;

  const d = plan.diagnostic;
  const done = d.blocks.filter((b) => b.status === "done").length;
  const blocks = new Map(d.blocks.map((b) => [b.part, b]));
  const counts = Object.fromEntries(MARKS.map((m) => [m, plan.modules.filter((x) => x.mark === m).length]));
  const markedKnown = plan.modules.filter((x) => x.overridden && x.mark === "known").length;
  return (
    <section aria-labelledby="staff-plan-h" className="rounded-card border border-slate-200 bg-white p-card">
      <h2 id="staff-plan-h" className="text-heading font-semibold text-slate-900">{t("plan.staff.title")}</h2>
      <p className="mt-1 text-meta text-slate-600">
        {d.blocks.length > 0 ? t("plan.staff.blocks", { done, total: d.blocks.length }) : t("plan.staff.noDiag")}
        {d.state === "skipped" ? ` · ${t("plan.staff.skipped")}` : ""}
      </p>
      <table className="mt-3 w-full text-left text-ui">
        <caption className="sr-only">{t("plan.result.partsTitle")}</caption>
        <thead>
          <tr className="border-b border-slate-200 text-meta text-slate-500">
            <th scope="col" className="py-1.5 pr-3 font-medium">{t("plan.staff.part")}</th>
            <th scope="col" className="py-1.5 pr-3 font-medium">{t("plan.staff.answers")}</th>
            <th scope="col" className="py-1.5 font-medium">{t("plan.staff.band")}</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {plan.parts.map((p) => {
            const b = blocks.get(p.key);
            const measured = b?.status === "done" && p.diag;
            return (
              <tr key={p.key}>
                <th scope="row" className="py-1.5 pr-3 font-medium text-slate-900">{partLabel(t, profile, p.key)}</th>
                <td className="py-1.5 pr-3 tabular-nums text-slate-700">
                  {measured && p.diag ? t("plan.result.ofCount", { n: countText(p.diag.correct, lang), total: p.diag.planned }) : "—"}
                </td>
                <td className="py-1.5 text-slate-700">{t(p.band === "mixed" && p.lean === "yes" ? "plan.staff.bandLikelyYes" : p.band === "mixed" && p.lean === "no" ? "plan.staff.bandLikelyNo" : bandKey(p.band, p.lean, p.diag?.answered))}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {plan.modules.length > 0 && (
        <p className="mt-3 text-meta text-slate-700">
          {MARKS.filter((m) => counts[m] > 0).map((m) => t("plan.staff.markCount", { mark: t(`plan.staff.marks.${m}`), count: counts[m] })).join(" · ")}
        </p>
      )}
      {markedKnown > 0 && <p className="mt-1 text-meta text-slate-700">{t("plan.staff.markedKnown", { count: markedKnown })}</p>}
    </section>
  );
}
