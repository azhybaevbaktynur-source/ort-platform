"use client";

import React from "react";
import { ExternalLink } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { formatBytes } from "@/lib/lms/storage";
import type { InfraMetric } from "@/lib/lms/infra";
import { formatDateIntl } from "@/lib/format";

export const BAR = { ok: "bg-brand-600", notice: "bg-warning-300", warning: "bg-warning-500", critical: "bg-danger-600" } as const;
export const TEXT = { ok: "text-slate-600", notice: "text-warning-800", warning: "text-warning-900", critical: "text-danger-700" } as const;

/** A value in the metric's unit, in the page language; counts from a million up are compact ("10 млн"). */
export function useMetricFormat(unit: InfraMetric["unit"]): (n: number) => string {
  const { lang, t } = useTranslation();
  const num = (n: number) =>
    new Intl.NumberFormat(lang, Math.abs(n) >= 1_000_000 ? { notation: "compact", maximumFractionDigits: 1 } : { maximumFractionDigits: 2 }).format(n);
  const units: [string, string, string, string] = [t("storage.units.b"), t("storage.units.kb"), t("storage.units.mb"), t("storage.units.gb")];
  return (n: number): string => {
    switch (unit) {
      case "bytes": return formatBytes(n, lang, units);
      case "cu_hours": return t("infra.units.cuHours", { n: num(n) });
      case "seconds": return t("infra.units.hours", { n: num(n / 3600) });
      case "hours": return t("infra.units.hours", { n: num(n) });
      case "minutes": return t("infra.units.minutes", { n: num(n) });
      case "ms": return t("infra.units.ms", { n: num(n) });
      default: return num(n);
    }
  };
}

/** Metrics that have no plan limit at all (a plain count), so "limit is not published" would mislead. */
const NO_LIMIT = new Set(["errors", "copies"]);

/** "1 янв." in UTC (reset instants are UTC midnights). */
function resetDate(iso: string, lang: string): string {
  return formatDateIntl(new Date(iso), lang, { day: "numeric", month: "short", timeZone: "UTC" });
}

/**
 * One usage line: label, "value of limit", percent, a bar coloured by the server's `level` and when the included usage
 * resets. `measured=false` (the provider's API does not report usage) shows the plan limit, a note and the dashboard link,
 * no bar; `estimated` values carry "≈".
 */
export function MetricBar({ metric, label: labelOverride, dashboardUrl }: { metric: InfraMetric; label?: string; dashboardUrl?: string | null }) {
  const { lang, t } = useTranslation();
  const fmt = useMetricFormat(metric.unit);
  const label = labelOverride ?? t(`infra.metric.${metric.key}`);
  const measured = metric.measured !== false;
  const approx = metric.estimated ? "≈ " : "";
  const value = metric.value === null ? "-" : `${approx}${fmt(metric.value)}`;
  const text = !measured
    ? (metric.limit === null ? "-" : t("infra.limit", { limit: fmt(metric.limit) }))
    : metric.limit === null ? value : t("infra.of", { value, limit: fmt(metric.limit) });
  const pct = !measured || metric.percent === null ? null : Math.min(100, Math.max(0, metric.percent));
  const reset = metric.period === "day" ? t("infra.resetsDaily") : metric.reset_at ? t("infra.resetAt", { date: resetDate(metric.reset_at, lang) }) : null;
  return (
    <div data-testid={`metric-${metric.key}${metric.source ? `-${metric.source}` : ""}`} data-level={metric.level} data-measured={measured ? "true" : "false"}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <span className="min-w-0 break-words text-sm font-medium text-slate-800">
          {label}
          {metric.source ? <span className="ml-1.5 text-xs font-normal text-slate-600">· {t(`infra.source.${metric.source}`)}</span> : null}
        </span>
        <span className={`min-w-0 break-words text-sm ${measured ? TEXT[metric.level] : "text-slate-600"}`}>
          {text}
          {measured && metric.percent !== null ? <span className="ml-1.5 font-semibold">{new Intl.NumberFormat(lang, { maximumFractionDigits: 1 }).format(metric.percent)}%</span> : null}
          {metric.estimated && measured ? <span className="sr-only"> ({t("infra.estimated")})</span> : null}
          {measured && metric.level !== "ok" ? <span className="sr-only"> ({t(`infra.level.${metric.level}`)})</span> : null}
        </span>
      </div>
      {pct !== null ? (
        <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-slate-100" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(pct)}>
          <div className={`h-2 rounded-full ${BAR[metric.level]}`} style={{ width: `${pct}%` }} />
        </div>
      ) : null}
      {!measured ? (
        <p data-testid="metric-not-measured" className="mt-0.5 text-xs leading-5 text-slate-600">
          {t("infra.notMeasured")}
          {dashboardUrl ? (
            <>
              {" "}
              <a href={dashboardUrl} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-0.5 font-medium text-brand-700 hover:underline">
                {t("infra.openDashboard")}<ExternalLink aria-hidden="true" className="h-3 w-3" />
              </a>
            </>
          ) : null}
        </p>
      ) : metric.limit === null && metric.value !== null && !NO_LIMIT.has(metric.key) ? (
        <p className="mt-0.5 text-xs text-slate-600">{t("infra.noLimit")}</p>
      ) : null}
      {reset ? <p data-testid="metric-reset" className="mt-0.5 text-xs text-slate-600">{reset}</p> : null}
    </div>
  );
}
