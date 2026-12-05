"use client";

// ADMIN_REVIEW_2026-12 #22: what was the storage page, inside the R2 card on Services: the free-tier level, objects,
// this month's writes and the R2 check. The stored bytes and class A / B operations are the card's own metrics.
import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, TriangleAlert, XCircle } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { LmsApiError } from "@/lib/lms/client";
import { formatBytes, getStorageSummary, runStorageSmoke, type StorageSmokeOut, type StorageSummaryOut } from "@/lib/lms/storage";
import { StorageLevelBanner } from "@/components/lms/admin/StorageLevelBanner";
import { OrgError } from "@/components/lms/org/OrgUi";
import { Button, Skeleton } from "@/components/ui";
import { formatDateIntl } from "@/lib/format";

/** "2026-12" as "декабрь 2026" / "December 2026" (the month on its own, in the nominative, then the year). */
export function monthLabel(ym: string, lang: string): string {
  const [y, m] = ym.split("-").map(Number);
  if (!y || !m) return ym;
  const name = formatDateIntl(new Date(Date.UTC(y, m - 1, 1)), lang, { month: "long", timeZone: "UTC" });
  return `${name} ${y}`;
}

function Check({ ok, label }: { ok: boolean; label: string }) {
  const { t } = useTranslation();
  return (
    <li className="flex items-center gap-2 text-sm">
      {ok ? <CheckCircle2 className="h-4 w-4 shrink-0 text-success-700" aria-hidden="true" /> : <XCircle className="h-4 w-4 shrink-0 text-danger-700" aria-hidden="true" />}
      <span className="text-slate-800">{label}</span>
      <span className="sr-only">{ok ? t("storage.smoke.passed") : t("storage.smoke.failed")}</span>
    </li>
  );
}

export function R2Storage() {
  const { lang, t } = useTranslation();
  const [summary, setSummary] = useState<StorageSummaryOut | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [running, setRunning] = useState(false);
  const [smoke, setSmoke] = useState<StorageSmokeOut | null>(null);
  const [smokeError, setSmokeError] = useState<unknown>(null);

  const load = useCallback(async () => {
    setError(null);
    try { setSummary(await getStorageSummary()); } catch (e) { setError(e); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const units: [string, string, string, string] = [t("storage.units.b"), t("storage.units.kb"), t("storage.units.mb"), t("storage.units.gb")];
  const bytes = (n: number) => formatBytes(n, lang, units);
  const num = (n: number) => new Intl.NumberFormat(lang).format(n);

  const run = async () => {
    setRunning(true);
    setSmoke(null);
    setSmokeError(null);
    try {
      setSmoke(await runStorageSmoke());
      void load();
    } catch (e) {
      setSmokeError(e);
    } finally {
      setRunning(false);
    }
  };
  const smokeErrorText = (e: unknown): string | null => {
    if (!(e instanceof LmsApiError)) return null;
    if (e.code === "storage_driver_not_r2") return t("storage.smoke.notR2");
    if (e.code === "rate_limited") return t("storage.smoke.rateLimited");
    return null;
  };
  const allOk = !!smoke && smoke.put_ok && smoke.head_ok && smoke.public_read_ok && smoke.deleted;
  const dt = "text-sm leading-5 text-slate-600";
  const dd = "mt-0.5 text-base font-semibold text-slate-900";

  return (
    <div data-testid="r2-storage" className="space-y-4 border-t border-slate-100 pt-3">
      {error ? <OrgError error={error} onRetry={() => void load()} /> : null}
      {!summary && !error ? <Skeleton className="h-16 w-full" /> : null}
      {summary ? (
        <>
          <StorageLevelBanner level={summary.level} />
          {summary.public_base_is_r2dev ? (
            <p className="flex gap-2 rounded-xl border border-warning-200 bg-warning-50 px-3 py-2 text-sm leading-5 text-warning-900">
              <TriangleAlert aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{t("storage.r2devWarning")}</span>
            </p>
          ) : null}
          <dl className="grid grid-cols-2 gap-3" title={t("storage.totals.everWritten")}>
            <div><dt className={dt}>{t("storage.totals.objects")}</dt><dd className={dd}>{num(summary.object_count)}</dd></div>
            <div><dt className={dt}>{t("storage.totals.level")}</dt><dd className={dd}>{t(`storage.level.${summary.level}`)}</dd></div>
          </dl>
          <p className="text-sm leading-5 text-slate-600">{t("storage.totals.limits", { warn: bytes(summary.warn_bytes), hard: bytes(summary.hard_bytes) })}</p>
          <div>
            <h3 className="text-sm font-semibold text-slate-900" data-testid="r2-month">{t("storage.month.title", { month: monthLabel(summary.month.month, lang) })}</h3>
            <dl className="mt-2 grid grid-cols-2 gap-3">
              <div><dt className={dt}>{t("storage.month.objectsWritten")}</dt><dd className={dd}>{num(summary.month.objects_written)}</dd></div>
              <div><dt className={dt}>{t("storage.month.bytesWritten")}</dt><dd className={dd}>{bytes(summary.month.bytes_written)}</dd></div>
            </dl>
          </div>
        </>
      ) : null}
      <div>
        <h3 className="text-sm font-semibold text-slate-900">{t("storage.smoke.title")}</h3>
        <p className="mt-1 text-sm leading-5 text-slate-600">{t("storage.smoke.hint")}</p>
        <Button className="mt-3" size="sm" variant="secondary" onClick={() => void run()} loading={running}>
          {running ? t("storage.smoke.running") : t("storage.smoke.run")}
        </Button>
        {smokeError ? (
          smokeErrorText(smokeError)
            ? <p role="alert" className="mt-3 rounded-xl border border-warning-200 bg-warning-50 px-3 py-2 text-sm text-warning-900">{smokeErrorText(smokeError)}</p>
            : <OrgError error={smokeError} className="mt-3" />
        ) : null}
        {smoke ? (
          <div className="mt-3" aria-live="polite">
            <p className={`mb-2 text-sm font-semibold ${allOk ? "text-success-700" : "text-danger-700"}`}>
              {allOk ? t("storage.smoke.allOk") : t("storage.smoke.someFailed")}
            </p>
            <ul className="space-y-1">
              <Check ok={smoke.put_ok} label={t("storage.smoke.put")} />
              <Check ok={smoke.head_ok} label={t("storage.smoke.head")} />
              <Check ok={smoke.public_read_ok} label={t("storage.smoke.publicRead")} />
              <Check ok={smoke.deleted} label={t("storage.smoke.deleted")} />
            </ul>
            <dl className="mt-3 space-y-1 text-sm text-slate-700">
              {smoke.public_url ? <div><dt className="inline font-medium">{t("storage.smoke.publicUrl")}: </dt><dd className="inline break-all">{smoke.public_url}</dd></div> : null}
              {smoke.status_code !== null ? <div><dt className="inline font-medium">{t("storage.smoke.statusCode")}: </dt><dd className="inline">{smoke.status_code}</dd></div> : null}
              <div><dt className="inline font-medium">{t("storage.smoke.latency")}: </dt><dd className="inline">{t("storage.smoke.ms", { n: num(smoke.latency_ms) })}</dd></div>
              {smoke.error ? <div><dt className="inline font-medium">{t("storage.smoke.error")}: </dt><dd className="inline break-all font-mono">{smoke.error}</dd></div> : null}
            </dl>
          </div>
        ) : null}
      </div>
    </div>
  );
}
