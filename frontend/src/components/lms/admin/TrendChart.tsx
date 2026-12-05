"use client";

// Admin review #12: the overview's 30-day chart (sign-ups, active students, submitted tests per UTC day). A plain
// inline SVG like the student score history (no chart library): one count axis shared by the three series, a legend
// with each series' 30-day total (active students: the busiest day), a crosshair with the day's three numbers on hover
// or keyboard focus, and the same numbers as a list for screen readers. Colours: brand-600, success-600, gold-500.
import React, { useEffect, useRef, useState } from "react";
import { useTranslation } from "@/lib/i18n/context";
import type { PlatformOverviewTrendDay } from "@/lib/lms/admin";
import { Card, ErrorState, Skeleton } from "@/components/ui";
import { lmsErrorKey } from "@/components/lms/ErrorMessage";
import { formatDateIntl } from "@/lib/format";

const DEFAULT_W = 640;
const PAD = { left: 36, right: 12, top: 12, bottom: 24 };
const SERIES = [
  { key: "signups", label: "platformAdmin.overview.trend.signups", color: "rgb(var(--brand-600))" },
  { key: "active_students", label: "platformAdmin.overview.trend.active", color: "#059669" },
  { key: "submitted", label: "platformAdmin.overview.trend.submitted", color: "#f59e0b" },
] as const;
type SeriesKey = (typeof SERIES)[number]["key"];

function fmtDay(iso: string, lang: string): string {
  try {
    return formatDateIntl(new Date(`${iso}T00:00:00Z`), lang, { day: "numeric", month: "short", timeZone: "UTC" });
  } catch {
    return iso;
  }
}

/** A round top for the count axis: 1, 2, 5, 10, 20, 50 ... */
function niceTop(max: number): number {
  if (max <= 1) return 1;
  const p = 10 ** Math.floor(Math.log10(max));
  for (const m of [1, 2, 5, 10]) if (m * p >= max) return m * p;
  return 10 * p;
}

export function TrendChart({ days, error, onRetry }: { days: PlatformOverviewTrendDay[] | null; error?: { code?: string } | null; onRetry?: () => void }) {
  const { lang, t } = useTranslation();
  const [active, setActive] = useState<number | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const [W, setW] = useState(DEFAULT_W);
  const has = !!days && days.length > 0;
  useEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(260, Math.round(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, [has]);

  const title = t("platformAdmin.overview.trend.title");
  if (!days) {
    return (
      <Card title={title} headingLevel={2} data-testid="overview-trend">
        {error ? <ErrorState variant="inline" message={t(lmsErrorKey(error.code))} onRetry={onRetry} /> : <Skeleton className="h-40 w-full" />}
      </Card>
    );
  }
  const H = W < 480 ? 160 : 190;
  const n = days.length;
  const value = (d: PlatformOverviewTrendDay, k: SeriesKey) => (typeof d[k] === "number" ? d[k] : 0);
  const top = niceTop(Math.max(0, ...days.flatMap((d) => SERIES.map((s) => value(d, s.key)))));
  const plotW = W - PAD.left - PAD.right;
  const x = (i: number) => PAD.left + (n <= 1 ? plotW / 2 : (i / (n - 1)) * plotW);
  const y = (v: number) => PAD.top + (1 - v / top) * (H - PAD.top - PAD.bottom);
  const sum = (k: SeriesKey) => days.reduce((s, d) => s + value(d, k), 0);
  const peak = (k: SeriesKey) => days.reduce((m, d) => Math.max(m, value(d, k)), 0);
  const totals: Record<SeriesKey, number> = { signups: sum("signups"), active_students: peak("active_students"), submitted: sum("submitted") };
  const empty = totals.signups === 0 && totals.active_students === 0 && totals.submitted === 0;
  const describe = (i: number) => {
    const d = days[i];
    return t("platformAdmin.overview.trend.point", { date: fmtDay(d.day, lang), signups: d.signups, active: d.active_students, submitted: d.submitted });
  };
  const ticks = n > 1 ? [0, Math.round((n - 1) / 2), n - 1] : [0];
  const pick = (clientX: number, rect: DOMRect) => {
    const px = ((clientX - rect.left) / rect.width) * W;
    const i = n <= 1 ? 0 : Math.round(((px - PAD.left) / plotW) * (n - 1));
    setActive(Math.min(n - 1, Math.max(0, i)));
  };

  return (
    <Card title={title} headingLevel={2} data-testid="overview-trend">
      <p className="-mt-1 text-sm text-slate-600">{t("platformAdmin.overview.trend.subtitle")}</p>
      <ul aria-label={t("platformAdmin.overview.trend.legend")} className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm leading-5 text-slate-700">
        {SERIES.map((s) => (
          <li key={s.key} className="inline-flex items-center gap-1.5">
            <span aria-hidden="true" className="inline-block h-0.5 w-4 rounded" style={{ background: s.color }} />
            {t(s.label)}
            <span className="font-semibold tabular-nums text-slate-900">{totals[s.key]}</span>
          </li>
        ))}
      </ul>
      {empty ? (
        <p className="mt-3 text-sm text-slate-600">{t("platformAdmin.overview.trend.empty")}</p>
      ) : (
        <>
          <div ref={box} className="relative mt-3">
            <svg viewBox={`0 0 ${W} ${H}`} role="img" tabIndex={0}
              aria-label={t("platformAdmin.overview.trend.summary", { signups: totals.signups, active: totals.active_students, submitted: totals.submitted })}
              onMouseMove={(e) => pick(e.clientX, e.currentTarget.getBoundingClientRect())}
              onMouseLeave={() => setActive(null)}
              onTouchStart={(e) => pick(e.touches[0].clientX, e.currentTarget.getBoundingClientRect())}
              onBlur={() => setActive(null)}
              onKeyDown={(e) => {
                if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
                  e.preventDefault();
                  const step = e.key === "ArrowRight" ? 1 : -1;
                  setActive((a) => Math.min(n - 1, Math.max(0, (a ?? (step > 0 ? -1 : n)) + step)));
                } else if (e.key === "Escape") setActive(null);
              }}
              className="block h-auto w-full touch-pan-y rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-brand-500">
              {[0, top / 2, top].map((v) => (
                <g key={v}>
                  <line x1={PAD.left} x2={W - PAD.right} y1={y(v)} y2={y(v)} className={v === 0 ? "stroke-slate-300" : "stroke-slate-100"} strokeWidth={1} />
                  <text x={PAD.left - 6} y={y(v)} dy="0.35em" textAnchor="end" className="fill-slate-500 text-[12px] tabular-nums">{Number.isInteger(v) ? v : ""}</text>
                </g>
              ))}
              {ticks.map((i) => (
                <text key={i} x={x(i)} y={H - 6} textAnchor={i === 0 ? "start" : i === n - 1 ? "end" : "middle"} className="fill-slate-500 text-[12px]">
                  {fmtDay(days[i].day, lang)}
                </text>
              ))}
              {active !== null && (
                <line x1={x(active)} x2={x(active)} y1={PAD.top} y2={H - PAD.bottom} className="stroke-slate-300" strokeWidth={1} />
              )}
              {SERIES.map((s) => (
                <polyline key={s.key} fill="none" stroke={s.color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round"
                  points={days.map((d, i) => `${x(i)},${y(value(d, s.key))}`).join(" ")} />
              ))}
              {active !== null && SERIES.map((s) => (
                <circle key={s.key} cx={x(active)} cy={y(value(days[active], s.key))} r={4} fill={s.color} className="stroke-white" strokeWidth={2} />
              ))}
            </svg>
            {active !== null && (
              <div role="status" className="pointer-events-none absolute left-1/2 top-0 max-w-[90%] -translate-x-1/2 rounded-lg bg-slate-900 px-2.5 py-1.5 text-xs leading-5 text-white shadow">
                {describe(active)}
              </div>
            )}
          </div>
          <ol className="sr-only">
            {days.map((d, i) => <li key={d.day}>{describe(i)}</li>)}
          </ol>
        </>
      )}
    </Card>
  );
}
