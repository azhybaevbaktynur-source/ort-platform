"use client";

// Admin → Сервисы. Staff redesign R8 (A4, owner 2026-12-20): one ~4,100 px page split into URL tabs (`?tab=`):
// Расходы (capacity, costs, database cleanup) · Включение функций (rollout) · Готовность диагностики (the gate) ·
// Провайдеры (one card per provider, R2 storage). Every control stays; the refresh button, the time of the data and
// the alerts line stay above the tabs.
import React, { Suspense, useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowsClockwiseIcon } from "@phosphor-icons/react/dist/csr/ArrowsClockwise";
import { useTranslation } from "@/lib/i18n/context";
import { LmsApiError } from "@/lib/lms/client";
import { getInfra, refreshInfra, type InfraOut } from "@/lib/lms/infra";
import { useAdminCrumbs } from "@/components/lms/admin/AdminShell";
import { ServiceCard, ago } from "@/components/lms/admin/infra/ServiceCard";
import { CapacityCard } from "@/components/lms/admin/infra/CapacityCard";
import { CostCard } from "@/components/lms/admin/infra/CostCard";
import { MaintenanceCard } from "@/components/lms/admin/infra/MaintenanceCard";
import { DiagnosticGateCard } from "@/components/lms/admin/infra/DiagnosticGateCard";
import { RolloutCard } from "@/components/lms/admin/infra/RolloutCard";
import { AlertsLine } from "@/components/lms/admin/infra/AlertsLine";
import { R2Storage } from "@/components/lms/admin/infra/R2Storage";
import { LoadError, OrgError } from "@/components/lms/org/OrgUi";
import { Button, LoadingState, PageHeader, STAFF_WIDTH, TabPanel, Tabs } from "@/components/ui";

const POLL_MS = 3000;
const TABS = ["costs", "rollout", "diagnostics", "providers"] as const;
type Tab = (typeof TABS)[number];
const asTab = (v: string | null): Tab => (TABS.includes(v as Tab) ? (v as Tab) : "costs");
const TABS_ID = "infra-tabs";

export default function AdminServicesPage() {
  return (
    <Suspense fallback={null}>
      <AdminServices />
    </Suspense>
  );
}

function AdminServices() {
  const { lang, t } = useTranslation();
  const crumbs = useAdminCrumbs();
  const router = useRouter();
  const params = useSearchParams();
  const [tab, setTabRaw] = useState<Tab>(() => asTab(params.get("tab")));
  const setTab = (next: Tab) => {
    setTabRaw(next);
    router.replace(`/${lang}/admin/services${next === "costs" ? "" : `?tab=${next}`}`, { scroll: false });
  };
  const [data, setData] = useState<InfraOut | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [limited, setLimited] = useState(false);
  const [refreshError, setRefreshError] = useState<unknown>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      setData(await getInfra());
    } catch (e) {
      setError(e);
    }
  }, []);
  useEffect(() => { void load(); }, [load]);

  // ADMIN_REVIEW #22: /admin/storage and the overview's storage row land on #storage (the R2 card, tab Провайдеры);
  // the cards arrive after the first paint, so scroll there once they are drawn
  const loaded = !!data;
  // the URL decides the tab (a link to another tab while this page is open; an old `#storage` bookmark)
  useEffect(() => {
    const q = params.get("tab");
    setTabRaw(q ? asTab(q) : window.location.hash === "#storage" ? "providers" : "costs");
  }, [params]);
  useEffect(() => {
    if (!loaded || tab !== "providers" || window.location.hash !== "#storage") return;
    document.getElementById("storage")?.scrollIntoView({ block: "start" });
  }, [loaded, tab]);

  // another request is refreshing a provider: look again in a few seconds
  const anyRefreshing = !!data?.cards.some((c) => c.status === "refreshing");
  useEffect(() => {
    if (!anyRefreshing) return;
    const id = setTimeout(() => void load(), POLL_MS);
    return () => clearTimeout(id);
  }, [anyRefreshing, data, load]);

  const refresh = async () => {
    setBusy(true);
    setLimited(false);
    setRefreshError(null);
    try {
      setData(await refreshInfra());
    } catch (e) {
      if (e instanceof LmsApiError && (e.status === 429 || e.code === "rate_limited")) setLimited(true);
      else setRefreshError(e);
    } finally {
      setBusy(false);
    }
  };

  const working = busy || anyRefreshing;
  // the rollout and the diagnostic gate load their own data; costs and providers need the infra answer
  const needsData = tab === "costs" || tab === "providers";
  return (
    <div className={`w-full ${STAFF_WIDTH.list}`}>
      <PageHeader title={t("infra.title")} breadcrumbs={crumbs({ label: t("infra.nav") })}
        secondaryActions={
          <Button variant="secondary" leftIcon={<ArrowsClockwiseIcon aria-hidden="true" className="h-4 w-4" />} onClick={() => void refresh()} loading={busy} disabled={working}>
            {working ? t("infra.refreshing") : t("infra.refresh")}
          </Button>
        }>
        {data ? <p data-testid="infra-updated" className="mt-2 text-sm text-slate-600">{t("infra.updated", { when: ago(data.generated_at, lang, t("infra.never")) })}</p> : null}
        {data ? <AlertsLine alerts={data.alerts} /> : null}
      </PageHeader>
      {limited ? <p role="alert" data-testid="infra-rate-limited" className="mb-4 rounded-xl border border-warning-200 bg-warning-50 px-3.5 py-3 text-sm text-warning-900">{t("infra.rateLimited")}</p> : null}
      {refreshError ? <OrgError error={refreshError} className="mb-4" /> : null}
      <Tabs id={TABS_ID} label={t("infra.tabs.label")} value={tab} onChange={(v) => setTab(v as Tab)}
        items={TABS.map((id) => ({ id, label: t(`infra.tabs.${id}`) }))} />
      <TabPanel tabsId={TABS_ID} value={tab}>
        {needsData && error && !data ? <LoadError error={error} onRetry={() => void load()} /> : null}
        {needsData && error && data ? <OrgError error={error} onRetry={() => void load()} className="mb-4" /> : null}
        {needsData && !data && !error ? <LoadingState label={t("lms.common.loading")} /> : null}
        {tab === "costs" && data ? (
          <div className="space-y-6">
            <div className="grid gap-4 md:grid-cols-2">
              <CapacityCard capacity={data.capacity} />
              <CostCard costs={data.costs} />
            </div>
            <MaintenanceCard />
          </div>
        ) : null}
        {tab === "rollout" ? <RolloutCard /> : null}
        {tab === "diagnostics" ? <DiagnosticGateCard /> : null}
        {tab === "providers" && data ? (
          <div className="grid gap-4 md:grid-cols-2 min-[1700px]:grid-cols-3" data-testid="infra-cards">
            {data.cards.map((c) => <ServiceCard key={c.provider} card={c}>{c.provider === "r2" ? <R2Storage /> : null}</ServiceCard>)}
          </div>
        ) : null}
      </TabPanel>
    </div>
  );
}
