"use client";

import React from "react";
import { CheckCircle2, ExternalLink, XCircle } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { formatBytes } from "@/lib/lms/storage";
import type { InfraCard } from "@/lib/lms/infra";
import { Badge } from "@/components/ui";
import { MetricBar } from "./MetricBar";
import { formatDateIntl } from "@/lib/format";

/**
 * The backup card's body (USAGE_MONITORING_DESIGN 6): last copy (date, size), the last workflow run (OK / failed, linked),
 * how many days ago, the number of copies and the B2 storage bar. The B2 listing is the truth; the run only adds OK/failed.
 */
export function BackupCard({ card }: { card: InfraCard }) {
  const { lang, t } = useTranslation();
  const d = card.details;
  const lastAt = typeof d.last_backup_at === "string" ? d.last_backup_at : null;
  const lastBytes = typeof d.last_backup_bytes === "number" ? d.last_backup_bytes : null;
  const conclusion = typeof d.last_run_conclusion === "string" ? d.last_run_conclusion : null;
  const runUrl = typeof d.last_run_url === "string" && d.last_run_url.startsWith("https://") ? d.last_run_url : null;
  const daysSince = typeof d.days_since === "number" ? d.days_since : null;
  const storage = card.metrics.find((m) => m.key === "storage") ?? null;
  const copies = card.metrics.find((m) => m.key === "copies") ?? null;
  const others = card.metrics.filter((m) => m !== storage && m !== copies);
  const stale = card.flags.some((f) => f.key === "backup_stale" && f.level === "critical");
  const units: [string, string, string, string] = [t("storage.units.b"), t("storage.units.kb"), t("storage.units.mb"), t("storage.units.gb")];

  const date = lastAt ? formatDateIntl(new Date(lastAt), lang, { day: "numeric", month: "short", year: "numeric" }) : null;
  const size = lastBytes === null ? "-" : formatBytes(lastBytes, lang, units);
  const ago = daysSince === null ? null : new Intl.RelativeTimeFormat(lang, { numeric: "auto" }).format(-Math.round(daysSince), "day");
  const ok = conclusion === "success";

  return (
    <div className="space-y-3">
      {date ? (
        <div data-testid="backup-last" data-stale={stale ? "true" : "false"} className="space-y-1.5">
          <p className="break-words text-sm font-medium text-slate-800">{t("infra.backup.last", { date, size })}</p>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-sm">
            {ago ? <span className={stale ? "font-semibold text-danger-700" : "text-slate-700"}>{ago}</span> : null}
            {copies && copies.value !== null ? <span className="text-slate-700">{t("infra.backup.copies", { n: copies.value })}</span> : null}
            {conclusion ? (
              <Badge data-testid="backup-run" tone={ok ? "success" : "danger"} className="whitespace-normal"
                icon={ok ? <CheckCircle2 aria-hidden="true" className="h-3.5 w-3.5" /> : <XCircle aria-hidden="true" className="h-3.5 w-3.5" />}>
                {runUrl ? (
                  <a href={runUrl} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 hover:underline">
                    {t(ok ? "infra.backup.ok" : "infra.backup.failed")}<ExternalLink aria-hidden="true" className="h-3 w-3 shrink-0" />
                  </a>
                ) : t(ok ? "infra.backup.ok" : "infra.backup.failed")}
              </Badge>
            ) : null}
          </div>
        </div>
      ) : null}
      {storage ? <MetricBar metric={storage} label={t("infra.backup.storage")} dashboardUrl={card.dashboard_url} /> : null}
      {others.map((m) => <MetricBar key={`${m.key}-${m.source ?? ""}`} metric={m} dashboardUrl={card.dashboard_url} />)}
    </div>
  );
}
