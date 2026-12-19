"use client";

// FB8-5 S4 (STAFF_UX_AUDIT §6): what the admin should look at now. Each row shows only when it applies; with none,
// one line says everything is fine.
import React from "react";
import Link from "next/link";
import { Archive, BookPlus, BookX, CheckCircle2, ChevronRight, Database, Gauge, HardDrive, KeyRound, ShieldAlert, UserCheck, UserX } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { lmsErrorKey } from "@/components/lms/ErrorMessage";
import type { PlatformOverviewBackup, PlatformOverviewDatabase, PlatformOverviewUsage } from "@/lib/lms/admin";
import { Badge, Card, ErrorState, Skeleton, cn, focusRing } from "@/components/ui";

export interface AttentionInput {
  /** Pending teacher requests (the shell's live summary); null while loading. */
  pending: number | null;
  storageLevel: "ok" | "warn" | "full" | null;
  reveals: { count: number; alert: boolean } | null;
  /** Failed health checks; null while the check runs or when it failed to answer. */
  failedChecks: number | null;
  /** ADMIN_REVIEW #24: the health check did not answer (one row instead of the old status line). */
  healthUnavailable?: boolean;
  /** DB_STORAGE_REVIEW 7.4: the stored database measurement (overview answer); null while loading or unavailable. */
  database?: PlatformOverviewDatabase | null;
  /** Step 3b S1, owner D10: courses that left the catalog in 7 days because their teacher was revoked (overview). */
  catalogRevoked?: number | null;
  /** Step 3b S2: courses waiting for a catalog decision (overview `catalog_pending`; Admin → Каталог). */
  catalogPending?: number | null;
  /** Admin review #8: Services cards at warning or critical (overview `usage`), one row each. */
  usage?: PlatformOverviewUsage[] | null;
  /** Admin review #8: a stale, missing or failed backup (overview `backup`). */
  backup?: PlatformOverviewBackup | null;
  /** Admin review #8: deletion requests past their deadline / due within 3 days (overview `deletion_requests`). */
  deletionRequests?: { overdue: number; due_soon: number } | null;
  /** FIX_ROUND_2026-11-12 1a: the shell's summary failed (after its retries); only this card shows it, with a retry. */
  summaryError?: { code?: string } | null;
  onRetry?: () => void;
}

interface Row {
  id: string;
  icon: React.ReactNode;
  text: string;
  href: string;
  badge: React.ReactNode;
}

export function NeedsAttention({ pending, storageLevel, reveals, failedChecks, healthUnavailable, database, catalogRevoked, catalogPending, usage, backup, deletionRequests, summaryError, onRetry }: AttentionInput) {
  const { lang, t } = useTranslation();
  const base = `/${lang}/admin`;
  const rows: Row[] = [];
  if (pending && pending > 0) {
    rows.push({ id: "requests", icon: <UserCheck />, text: t("platformAdmin.overview.pendingRequests"),
      href: `${base}/teachers?tab=requests`, badge: <Badge tone="info">{pending}</Badge> });
  }
  if (storageLevel && storageLevel !== "ok") {
    rows.push({ id: "storage", icon: <HardDrive />, text: t(`platformAdmin.overview.attention.storage.${storageLevel}`),
      href: `${base}/services?tab=providers#storage`, badge: <Badge tone={storageLevel === "full" ? "danger" : "warning"}>{t(`storage.level.${storageLevel}`)}</Badge> });
  }
  // the database line: warning or worse, or no full exam left (the server already raised the level for that)
  const db = database && typeof database.level === "string" ? database : null;
  if (db && (db.level === "warning" || db.level === "critical" || (typeof db.fits === "number" && db.fits < 1))) {
    const percent = new Intl.NumberFormat(lang, { maximumFractionDigits: 0 }).format(db.percent ?? 0);
    const fits = typeof db.fits === "number" ? db.fits : null;
    rows.push({ id: "database", icon: <Database />,
      text: fits === null || fits < 1 ? t("platformAdmin.overview.attention.databaseFull", { percent })
        : t("platformAdmin.overview.attention.database", { percent, count: fits }),
      href: `${base}/services`,
      badge: <Badge tone={db.level === "critical" ? "danger" : "warning"}>{percent}%</Badge> });
  }
  for (const u of Array.isArray(usage) ? usage : []) {
    const percent = new Intl.NumberFormat(lang, { maximumFractionDigits: 0 }).format(u.percent);
    rows.push({ id: `usage-${u.provider}`, icon: <Gauge />,
      text: t("platformAdmin.overview.attention.usage", { service: t(`infra.provider.${u.provider}.name`), metric: t(`infra.metric.${u.metric}`) }),
      href: `${base}/services?tab=providers`, badge: <Badge tone={u.level === "critical" ? "danger" : "warning"}>{percent}%</Badge> });
  }
  if (backup && (backup.issue === "stale" || backup.issue === "none" || backup.issue === "failed")) {
    const text = backup.issue === "stale" && typeof backup.days_since === "number"
      ? t("platformAdmin.overview.attention.backupStale", { count: backup.days_since })
      : backup.issue === "failed" ? t("platformAdmin.overview.attention.backupFailed")
      : t("platformAdmin.overview.attention.backupNone");
    rows.push({ id: "backup", icon: <Archive />, text, href: `${base}/services?tab=providers`,
      badge: <Badge tone={backup.level === "critical" ? "danger" : "warning"}>{t(`platformAdmin.overview.attention.backupBadge.${backup.issue}`)}</Badge> });
  }
  if (deletionRequests && deletionRequests.overdue > 0) {
    rows.push({ id: "deletionOverdue", icon: <UserX />, text: t("platformAdmin.overview.attention.deletionOverdue"),
      href: `${base}/privacy`, badge: <Badge tone="danger">{deletionRequests.overdue}</Badge> });
  }
  if (deletionRequests && deletionRequests.due_soon > 0) {
    rows.push({ id: "deletionSoon", icon: <UserX />, text: t("platformAdmin.overview.attention.deletionSoon"),
      href: `${base}/privacy`, badge: <Badge tone="warning">{deletionRequests.due_soon}</Badge> });
  }
  if (catalogPending && catalogPending > 0) {
    rows.push({ id: "catalogPending", icon: <BookPlus />, text: t("platformAdmin.overview.attention.catalogPending"),
      href: `${base}/catalog`, badge: <Badge tone="info">{catalogPending}</Badge> });
  }
  if (catalogRevoked && catalogRevoked > 0) {
    rows.push({ id: "catalogRevoked", icon: <BookX />, text: t("platformAdmin.overview.attention.catalogRevoked"),
      href: `${base}/audit-log`, badge: <Badge tone="warning">{catalogRevoked}</Badge> });
  }
  if (reveals?.alert) {
    rows.push({ id: "reveals", icon: <KeyRound />, text: t("platformAdmin.overview.attention.reveals"),
      href: `${base}/access/vouchers`, badge: <Badge tone="danger">{reveals.count}</Badge> });
  }
  if (failedChecks && failedChecks > 0) {
    rows.push({ id: "health", icon: <ShieldAlert />, text: t("platformAdmin.overview.attention.health"),
      href: `${base}/health`, badge: <Badge tone="danger">{failedChecks}</Badge> });
  } else if (healthUnavailable) {
    rows.push({ id: "health", icon: <ShieldAlert />, text: t("platformAdmin.overview.attention.healthUnavailable"),
      href: `${base}/health`, badge: null });
  }
  const loaded = pending !== null || storageLevel !== null;
  const failed = !loaded && !!summaryError; // a value loaded before stays shown
  return (
    <Card title={t("platformAdmin.overview.attention.title")} headingLevel={2} data-testid="needs-attention">
      {failed && <ErrorState variant="inline" message={t(lmsErrorKey(summaryError?.code))} onRetry={onRetry}
        className={rows.length > 0 ? "mb-3" : undefined} />}
      {failed && rows.length === 0 ? null : !loaded && !failed ? <Skeleton className="h-6 w-2/3" /> : rows.length === 0 ? (
        <p className="flex items-center gap-2 text-sm text-slate-700">
          <CheckCircle2 aria-hidden="true" className="h-4 w-4 text-success-700" />
          {t("platformAdmin.overview.attention.none")}
        </p>
      ) : (
        <ul className="-my-1 divide-y divide-slate-100">
          {rows.map((r) => (
            <li key={r.id} data-attention={r.id}>
              <Link href={r.href} className={cn("flex min-h-11 items-center gap-3 rounded-lg py-2 text-sm text-slate-800 hover:text-brand-700", focusRing)}>
                <span aria-hidden="true" className="hidden h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-700 sm:inline-flex [&>svg]:h-4 [&>svg]:w-4">{r.icon}</span>
                <span className="min-w-0 flex-1 font-medium">{r.text}</span>
                {r.badge}
                <ChevronRight aria-hidden="true" className="h-4 w-4 shrink-0 text-slate-500" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
