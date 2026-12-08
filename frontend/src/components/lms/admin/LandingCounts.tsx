"use client";

// Step 3c D5 (LANDING_DESIGN §6): the landing page's first-party counters on the admin overview: visits (the landing's
// cookie-less beacon) and sign-ups (counted at account creation) over 30 UTC days, with one row per language. Numbers
// only: the counters hold day, kind and language, nothing about a person.
import React from "react";
import { useTranslation } from "@/lib/i18n/context";
import type { PlatformOverviewLanding } from "@/lib/lms/admin";
import { Card, Skeleton } from "@/components/ui";

const LANGS = ["ky", "ru", "en"] as const;

export function LandingCounts({ data }: { data: PlatformOverviewLanding | null | undefined }) {
  const { lang, t } = useTranslation();
  const k = (key: string, vars?: Record<string, string | number>) => t(`platformAdmin.overview.landing.${key}`, vars);
  const fmt = (n: number) => n.toLocaleString(lang === "en" ? "en-US" : "ru-RU");
  return (
    <Card title={k("title")} description={k("subtitle")} headingLevel={2} data-testid="overview-landing">
      {data === undefined ? <Skeleton className="h-24 w-full" /> : !data ? null : data.views + data.signups === 0 ? (
        <p className="text-sm text-slate-600">{k("empty")}</p>
      ) : (
        <>
          <dl className="grid grid-cols-2 gap-3">
            <div className="rounded-xl bg-slate-50 p-3">
              <dt className="text-sm text-slate-600">{k("views")}</dt>
              <dd className="mt-1 text-2xl font-bold tabular-nums text-slate-900">{fmt(data.views)}</dd>
            </div>
            <div className="rounded-xl bg-slate-50 p-3">
              <dt className="text-sm text-slate-600">{k("signups")}</dt>
              <dd className="mt-1 text-2xl font-bold tabular-nums text-slate-900">{fmt(data.signups)}</dd>
            </div>
          </dl>
          {data.views > 0 && (
            <p className="mt-3 text-sm text-slate-600">{k("conversion", { value: (Math.round((data.signups / data.views) * 1000) / 10).toLocaleString(lang === "en" ? "en-US" : "ru-RU") })}</p>
          )}
          <table className="mt-3 w-full text-sm">
            <thead>
              <tr className="text-left text-slate-500">
                <th scope="col" className="py-1.5 font-medium">{k("lang")}</th>
                <th scope="col" className="py-1.5 text-right font-medium">{k("views")}</th>
                <th scope="col" className="py-1.5 text-right font-medium">{k("signups")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {LANGS.map((l) => (
                <tr key={l}>
                  <th scope="row" className="py-1.5 text-left font-medium text-slate-800">{t(`landing.footer.languages.${l}`)}</th>
                  <td className="py-1.5 text-right tabular-nums text-slate-800">{fmt(data.by_lang[l]?.views ?? 0)}</td>
                  <td className="py-1.5 text-right tabular-nums text-slate-800">{fmt(data.by_lang[l]?.signups ?? 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </Card>
  );
}
