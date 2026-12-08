"use client";

// FB8-5 S4 (STAFF_UX_AUDIT §6): metrics row, "Needs attention", quick actions and the recent exams card. ADMIN_REVIEW
// #24: a health problem is one attention row (full card on /admin/health); no status line, no "…" menu. #8: usage cards,
// backups and deletion deadlines are attention rows too; #12: the 30-day trend chart under them.
import React, { useCallback, useEffect, useState } from "react";
import { KeyRound, Plus, UserPlus } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { getPlatformOverview, type PlatformOverviewOut } from "@/lib/lms/admin";
import type { LmsApiError } from "@/lib/lms/client";
import { useAdminSummary } from "@/components/lms/admin/AdminShell";
import { MetricsRow } from "@/components/lms/admin/MetricsRow";
import { NeedsAttention } from "@/components/lms/admin/NeedsAttention";
import { failedHealthChecks, usePlatformHealth } from "@/components/lms/admin/HealthLine";
import { CardBoundary } from "@/components/lms/admin/CardBoundary";
import { TrendChart } from "@/components/lms/admin/TrendChart";
import { LandingCounts } from "@/components/lms/admin/LandingCounts";
import { RecentExamsCard, useAccessOverview } from "@/components/lms/access/AdminAccessUi";
import { LinkButton, PageHeader, STAFF_WIDTH, cn } from "@/components/ui";

function useOverview(enabled: boolean) {
  const [data, setData] = useState<PlatformOverviewOut | null>(null);
  const [error, setError] = useState<LmsApiError | null>(null);
  const load = useCallback(async () => {
    setError(null);
    try { setData(await getPlatformOverview()); } catch (e) { setError(e as LmsApiError); }
  }, []);
  useEffect(() => { if (enabled) void load(); }, [enabled, load]);
  return { data, error, reload: load };
}

export default function AdminOverviewPage() {
  const { lang, t } = useTranslation();
  const { pending, storageLevel, error, refresh } = useAdminSummary();
  const base = `/${lang}/admin`;
  // PERFORMANCE_AUDIT S3 (§5.2): the page's calls go out at mount, together with the shell's summary (one round, not
  // two); an admin who must set up two-step login gets them refused like the summary and is sent to the security page
  const ready = error?.code !== "mfa_enrollment_required";
  const overview = useOverview(ready);
  const access = useAccessOverview(ready);
  const { health, failed } = usePlatformHealth(ready);

  return (
    <div className={cn("w-full", STAFF_WIDTH.list)}>
      <PageHeader title={t("platformAdmin.overview.title")} />
      {/* FIX_ROUND_2026-11-12 1a: no page-level gate; each card loads, fails and retries alone (CardBoundary for a
          card that crashes while drawing), and the summary's failure shows only inside "Needs attention" */}
      <div className="space-y-3 sm:space-y-4">
        <CardBoundary onRetry={() => void overview.reload()} resetKey={overview.data}>
          <MetricsRow data={overview.data} error={overview.error} onRetry={() => void overview.reload()} />
        </CardBoundary>
        <div className="grid gap-3 sm:gap-4 lg:grid-cols-[minmax(0,1fr)_20rem]">
          <CardBoundary resetKey={pending}>
            <NeedsAttention pending={pending} storageLevel={storageLevel}
              reveals={overview.data ? { count: overview.data.reveals_last_hour, alert: overview.data.reveal_alert } : null}
              failedChecks={health ? failedHealthChecks(health) : null} healthUnavailable={failed}
              database={overview.data?.database ?? null}
              catalogRevoked={overview.data?.catalog_revoked_7d ?? null}
              catalogPending={overview.data?.catalog_pending ?? null}
              usage={overview.data?.usage ?? null} backup={overview.data?.backup ?? null}
              deletionRequests={overview.data?.deletion_requests ?? null}
              summaryError={ready ? error : null} onRetry={refresh} />
          </CardBoundary>
          <CardBoundary>
            <section aria-labelledby="quick-actions-title" className="rounded-2xl border border-slate-200 bg-white p-card">
              <h2 id="quick-actions-title" className="text-base font-semibold text-slate-900">{t("platformAdmin.overview.quick.title")}</h2>
              {/* phones: one full-width row per action (MOBILE_REVIEW §3.4) instead of a ragged wrap */}
              <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:flex-wrap lg:flex-col lg:items-stretch">
                <LinkButton href={`/${lang}/courses/new`} variant="secondary" size="sm" leftIcon={<Plus aria-hidden="true" className="h-4 w-4" />}>
                  {t("platformAdmin.overview.quick.newCourse")}
                </LinkButton>
                <LinkButton href={`${base}/access`} variant="secondary" size="sm" leftIcon={<UserPlus aria-hidden="true" className="h-4 w-4" />}>
                  {t("platformAdmin.overview.quick.grantPro")}
                </LinkButton>
                <LinkButton href={`${base}/access/vouchers`} variant="secondary" size="sm" leftIcon={<KeyRound aria-hidden="true" className="h-4 w-4" />}>
                  {t("platformAdmin.overview.quick.codes")}
                </LinkButton>
              </div>
            </section>
          </CardBoundary>
        </div>
        {/* admin review #12: the 30-day trend (from the same overview answer; on its error the attention card's retry
            is the one retry, so the chart is left out) */}
        {!overview.error && (
          <CardBoundary onRetry={() => void overview.reload()} resetKey={overview.data}>
            <TrendChart days={overview.data ? overview.data.trend ?? [] : null} error={null} onRetry={() => void overview.reload()} />
          </CardBoundary>
        )}
        {/* step 3c D5: the landing page's own counters (visits without cookies, sign-ups) */}
        {!overview.error && (
          <CardBoundary resetKey={overview.data}>
            <LandingCounts data={overview.data ? overview.data.landing ?? null : undefined} />
          </CardBoundary>
        )}
        <CardBoundary onRetry={() => void access.reload()} resetKey={access.data}>
          <RecentExamsCard data={access.data} error={access.error} onRetry={() => void access.reload()} compact />
        </CardBoundary>
      </div>
    </div>
  );
}
