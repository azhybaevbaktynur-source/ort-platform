"use client";

import React from "react";
import { BellRing } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import type { InfraAlerts } from "@/lib/lms/infra";
import { ago } from "./ServiceCard";

/** Page header line (USAGE_MONITORING_DESIGN 5, 7): when alerts were last checked, mails sent today and the thresholds. */
export function AlertsLine({ alerts }: { alerts: InfraAlerts | undefined }) {
  const { lang, t } = useTranslation();
  if (!alerts) return null;
  const sent = alerts.sent_today?.length ?? 0;
  const parts = [
    alerts.last_check_at ? t("infra.alerts.lastCheck", { when: ago(alerts.last_check_at, lang, "") }) : t("infra.alerts.never"),
    sent > 0 ? t("infra.alerts.sentToday", { n: sent }) : t("infra.alerts.none"),
    t("infra.alerts.thresholds", { warning: alerts.thresholds?.warning ?? 70, critical: alerts.thresholds?.critical ?? 90 }),
  ];
  return (
    <p data-testid="infra-alerts" data-sent={sent} className="mt-1 flex gap-1.5 text-sm leading-6 text-slate-600">
      <BellRing aria-hidden="true" className="mt-1 h-4 w-4 shrink-0 text-slate-500" />
      <span className="min-w-0 break-words">
        <span className="font-medium text-slate-700">{t("infra.alerts.title")}:</span> {parts.join(" · ")}
      </span>
    </p>
  );
}
