"use client";

// FB8-5 S4 (STAFF_UX_AUDIT §6): the admin overview's metrics row, from `GET /platform/overview` (D-FB8-5-4).
// Staff redesign R8 (A2): the figures in one strip between hairlines, no icon tiles.
import React from "react";
import { useTranslation } from "@/lib/i18n/context";
import type { PlatformOverviewOut } from "@/lib/lms/admin";
import { lmsErrorKey } from "@/components/lms/ErrorMessage";
import { ErrorState, Skeleton } from "@/components/ui";
import { FigureStrip } from "./FigureStrip";

export function MetricsRow({ data, error, onRetry }: {
  data: PlatformOverviewOut | null; error: { code?: string } | null; onRetry: () => void;
}) {
  const { lang, t } = useTranslation();
  if (error && !data) return <ErrorState variant="inline" message={t(lmsErrorKey(error.code))} onRetry={onRetry} />;
  const base = `/${lang}/admin`;
  const fmt = (n: number | undefined) => (n === undefined ? <Skeleton className="mt-1 h-6 w-12" /> : n.toLocaleString(lang === "en" ? "en-US" : "ru-RU"));
  return (
    <FigureStrip testId="overview-metrics" items={[
      { key: "users", label: t("platformAdmin.overview.metrics.users"), value: fmt(data?.users_total), href: `${base}/users` },
      { key: "activeStudents", label: t("platformAdmin.overview.metrics.activeStudents"), value: fmt(data?.active_students_7d) },
      { key: "pro", label: t("platformAdmin.overview.metrics.pro"), value: fmt(data?.pro_active), href: `${base}/access` },
      { key: "tests", label: t("platformAdmin.overview.metrics.tests"), value: fmt(data?.attempts_submitted_7d) },
    ]} />
  );
}
