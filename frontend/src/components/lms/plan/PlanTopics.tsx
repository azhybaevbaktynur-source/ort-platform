"use client";

// Diagnostic onboarding D5a (DIAGNOSTIC_ONBOARDING_DESIGN C.6 «Прогресс»; UX research §7): the «Темы» block of
// «Прогресс», from the plan's topic estimates: per part (the server's order) its topics with 0–5 evidence dots and the
// band word, weak first, «не измерено» as its own state; «Мой план» link; «Пройти диагностику заново» only when the plan
// says `retake_allowed`. Renders nothing while the diagnostic flag is off for the caller (the plan read answers 404).
// D5b: the page passes the plan (it places the block above «Мои баллы»); a part with more than 5 topics shows 5 and
// «Показать все: N» (research §9).
import React, { useState } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import type { PlanOut, PlanTopicOut } from "@/lib/lms/plan";
import { partLabel, useProfile } from "@/lib/lms/profile";
import { Button, LinkButton, cn, focusRing } from "@/components/ui";
import { BandMark, byBand } from "./PlanBits";

const TOPICS_SHOWN = 5;

function PartTopics({ label, topics }: { label: string; topics: PlanTopicOut[] }) {
  const { t } = useTranslation();
  const [all, setAll] = useState(false);
  const shown = all ? topics : topics.slice(0, TOPICS_SHOWN);
  return (
    <div>
      <h3 className="text-ui font-semibold text-slate-900">{label}</h3>
      <ul aria-label={t("plan.topics.of", { part: label })} className="mt-1 divide-y divide-slate-100">
        {shown.map((x) => (
          <li key={x.topic_id} className="flex items-center justify-between gap-3 py-2 text-ui">
            <span className="min-w-0 break-words text-slate-800">{x.title}</span>
            <BandMark band={x.band} lean={x.lean} answers={x.n_answers} t={t} />
          </li>
        ))}
      </ul>
      {topics.length > TOPICS_SHOWN && (
        <Button variant="link" size="sm" aria-expanded={all} onClick={() => setAll((v) => !v)}>
          {all ? t("plan.path.hide") : t("plan.topics.showAll", { count: topics.length })}
        </Button>
      )}
    </div>
  );
}

export function PlanTopicsSection({ examId, plan, className }: { examId: string; plan: PlanOut | null; className?: string }) {
  const { lang, t } = useTranslation();
  const profile = useProfile();
  if (!plan || plan.topics.length === 0) return null;
  const base = `/${lang}/courses/${examId}`;
  const parts = plan.parts.map((p) => ({ key: p.key, topics: plan.topics.filter((x) => x.part === p.key).sort(byBand) }))
    .filter((p) => p.topics.length > 0);
  return (
    <section aria-labelledby="plan-topics-h" className={cn("rounded-card border border-slate-200 bg-white p-card", className)}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id="plan-topics-h" className="break-words text-heading font-semibold text-slate-900">{t("plan.topics.title")}</h2>
        <Link href={`${base}/plan`} className={cn("inline-flex min-h-11 items-center gap-1 rounded text-ui font-medium text-brand-700 hover:underline", focusRing)}>
          {t("plan.topics.myPlan")}<ArrowRight aria-hidden="true" className="h-4 w-4" />
        </Link>
      </div>
      <p className="mt-1 text-meta text-slate-600">{t("plan.topics.hint")}</p>
      <div className="mt-4 grid gap-x-8 gap-y-5 sm:grid-cols-2 lg:grid-cols-1">
        {parts.map((p) => <PartTopics key={p.key} label={partLabel(t, profile, p.key)} topics={p.topics} />)}
      </div>
      {plan.diagnostic.retake_allowed && (
        <LinkButton href={`${base}/start`} variant="secondary" className="mt-4 w-full sm:w-auto">{t("plan.result.retake")}</LinkButton>
      )}
    </section>
  );
}
