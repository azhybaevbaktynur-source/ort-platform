"use client";

import React from "react";
import { Wallet } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import type { InfraCosts } from "@/lib/lms/infra";
import { StatTile } from "@/components/ui";

/** "2026-12-05" as the page language writes a date ("05.12.2026" in ru); anything else as it came. */
function asOf(iso: string, lang: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!m) return iso;
  const d = new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])));
  return new Intl.DateTimeFormat(lang, { day: "2-digit", month: "2-digit", year: "numeric", timeZone: "UTC" }).format(d);
}

/** Monthly cost estimate (static rows mirroring docs/COSTS.md; ADMIN_REVIEW #23: the date of the prices, no file path). */
export function CostCard({ costs }: { costs: InfraCosts }) {
  const { lang, t } = useTranslation();
  const usd = (n: number) => new Intl.NumberFormat(lang, { style: "currency", currency: "USD" }).format(n);
  return (
    <div data-testid="infra-costs">
      <StatTile size="sm" className="h-full" icon={<Wallet />} label={t("infra.costs.title")} value={usd(costs.total_usd)}
        hint={
          <>
            {!costs.complete ? <span className="block">{t("infra.costs.incomplete")}</span> : null}
            <span className="block">{t("infra.costs.source", { date: asOf(costs.as_of, lang) })}</span>
            <span className="mt-1 block space-y-0.5">
              {costs.rows.map((r) => (
                <span key={r.key} className="block">
                  {r.service} · {r.plan}: {r.usd_per_month === null ? t("infra.costs.unknown") : usd(r.usd_per_month)}
                  {r.next_plan ? ` (${t("infra.costs.next", { plan: r.next_plan })}${r.next_usd_per_month !== null ? ` ${usd(r.next_usd_per_month)}` : ""}${r.verified ? "" : `, ${t("infra.costs.unverified")}`})` : ""}
                </span>
              ))}
            </span>
          </>
        } />
    </div>
  );
}
