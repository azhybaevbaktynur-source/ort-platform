"use client";

// Session A2 (UI_CONTRACT §1.1): the one drawing of the math_1 comparison columns (Column A / Column B), taken from
// the player. Short columns sit side by side at every width; long text or images stack below `md` (P6).
import React from "react";
import { cn } from "@/components/ui";
import { useTranslation } from "@/lib/i18n/context";
import { MathRenderer } from "@/components/math/MathRenderer";

/** Visible length of a comparison column: LaTeX commands, braces and `$` do not count (P6 heuristic). */
function visibleLength(s: string | null | undefined): number {
  return (s ?? "").replace(/\\[a-zA-Z]+/g, "").replace(/[{}$\\^_]/g, "").replace(/\s+/g, " ").trim().length;
}

/** Both comparison columns are short text without images: they sit side by side even on a phone. */
export function compactColumns(a: string | null | undefined, b: string | null | undefined): boolean {
  const img = /!\[|<img/i;
  return !img.test(a ?? "") && !img.test(b ?? "") && visibleLength(a) <= 40 && visibleLength(b) <= 40;
}

export function ComparisonColumns({ columnA, columnB }: { columnA: string | null | undefined; columnB: string | null | undefined }) {
  const { t } = useTranslation();
  const compact = compactColumns(columnA, columnB);
  return (
    // P6: short columns side by side at every width (compact on phones); long text or images stack below `md`.
    <div className={cn("grid gap-2 sm:gap-4 md:grid-cols-2", compact ? "grid-cols-2" : "grid-cols-1")}>
      {(["a", "b"] as const).map((k) => (
        <div key={k} className="flex min-w-0 flex-col items-center rounded-xl border border-slate-200 bg-slate-50/60 p-3 text-center sm:rounded-2xl sm:border-2 sm:p-4 md:p-6">
          <span className="mb-1.5 inline-block rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-bold uppercase leading-4 tracking-wide text-slate-600 sm:mb-3 sm:px-3 sm:py-1 sm:text-xs sm:tracking-widest">
            {k === "a" ? t("player.comparison.columnA") : t("player.comparison.columnB")}
          </span>
          <div className={cn("flex min-h-11 max-w-full items-center justify-center text-slate-900 sm:min-h-[60px] sm:text-xl sm:font-semibold",
            compact ? "text-lg font-semibold" : "text-base font-medium")}>
            <MathRenderer content={(k === "a" ? columnA : columnB) || "—"} />
          </div>
        </div>
      ))}
    </div>
  );
}
