"use client";

import React, { useEffect, useRef, useState } from "react";
import { AlarmClock, Clock, Eye, EyeOff } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { cn, focusRing } from "@/components/ui";
import { formatClock } from "./playerUtils";

/**
 * Countdown to an absolute deadline. The remaining time is recomputed from the (server-corrected) clock on
 * every tick, never decremented, so background-tab throttling and sleeping laptops cannot drift it.
 *
 * `hidden` only hides the digits: this component keeps ticking, warns and expires as usual, and in the last five
 * minutes the digits come back on their own and the Hide / Show button goes (BLUEBOOK_PLAYER).
 */
export function DeadlineTimer({
  deadlineMs,
  getNowMs,
  onExpire,
  onTick,
  label,
  hidden = false,
  onToggleHidden,
}: {
  deadlineMs: number | null;
  getNowMs: () => number;
  onExpire: () => void;
  onTick?: (remainingMs: number) => void;
  label?: string;
  hidden?: boolean;
  onToggleHidden?: () => void;
}) {
  const { t } = useTranslation();
  const [left, setLeft] = useState<number | null>(null);
  const expiredFor = useRef<number | null>(null);
  const cb = useRef({ onExpire, onTick, getNowMs });
  useEffect(() => {
    cb.current = { onExpire, onTick, getNowMs };
  });

  useEffect(() => {
    if (deadlineMs === null) {
      setLeft(null);
      return;
    }
    const tick = () => {
      const rem = deadlineMs - cb.current.getNowMs();
      setLeft(rem);
      cb.current.onTick?.(rem);
      if (rem <= 0 && expiredFor.current !== deadlineMs) {
        expiredFor.current = deadlineMs;
        cb.current.onExpire();
      }
    };
    tick();
    const id = setInterval(tick, 250);
    return () => clearInterval(id);
  }, [deadlineMs]);

  if (deadlineMs === null || left === null) {
    return (
      <span className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap text-sm text-slate-500">
        <Clock className="h-4 w-4" aria-hidden="true" />
        {/* UX: on phones the text would squeeze the section title; the icon stays, screen readers keep the words */}
        <span className="sr-only sm:not-sr-only">{t("player.timer.unlimited")}</span>
      </span>
    );
  }
  const secs = Math.max(0, Math.ceil(left / 1000));
  const urgent = secs <= 60;
  const warn = secs <= 300;
  const tone = urgent ? "bg-red-50 text-red-700 border-red-300" : warn ? "bg-amber-50 text-amber-900 border-amber-300" : "bg-slate-50 text-slate-800 border-slate-200";
  // Under five minutes the icon changes too and the digits turn bold: colour is never the only signal (S7b, P4).
  const Icon = warn ? AlarmClock : Clock;
  return (
    <div className="flex items-center gap-1">
      {hidden && !warn ? null : (
        <span
          role="timer"
          aria-label={t("player.timer.label")}
          title={label}
          className={`inline-flex items-center gap-1.5 rounded-xl border px-2 py-1.5 font-mono text-sm tabular-nums sm:px-3 ${warn ? "font-extrabold" : "font-semibold"} ${tone}`}
        >
          {/* Mobile (P6): on phones the calm clock icon gives its width to the section title; the alarm icon stays. */}
          <Icon className={`h-4 w-4 ${warn ? "" : "max-sm:hidden"}`} aria-hidden="true" />
          {formatClock(secs)}
        </span>
      )}
      {onToggleHidden && !warn ? (
        <button
          type="button"
          onClick={onToggleHidden}
          aria-label={hidden ? t("player.timer.showLabel") : t("player.timer.hideLabel")}
          className={cn("inline-flex min-h-11 min-w-10 items-center justify-center gap-1.5 rounded-xl px-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 sm:min-h-9 sm:min-w-0", focusRing)}
        >
          {hidden ? <Eye className="h-4 w-4" aria-hidden="true" /> : <EyeOff className="h-4 w-4" aria-hidden="true" />}
          <span className={hidden ? undefined : "hidden sm:inline"}>{hidden ? t("player.timer.show") : t("player.timer.hide")}</span>
        </button>
      ) : null}
      {/* Announce only at the two thresholds, not every second. */}
      <span className="sr-only" role="status" aria-live="polite">
        {secs <= 60 && secs > 55 ? t("player.timer.oneMinute") : secs <= 300 && secs > 295 ? t("player.timer.fiveMinutes") : ""}
      </span>
    </div>
  );
}
