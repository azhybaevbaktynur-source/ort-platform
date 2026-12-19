"use client";

// Staff redesign R8 (docs/designs/staff-ui-redesign.md §5, O1/A2): the figures of an overview in one strip between
// hairlines, no icon tiles, no cards. A figure with `href` links to the list it counts.
import React from "react";
import Link from "next/link";
import { cn, focusRing } from "@/components/ui";

export interface Figure {
  key: string;
  label: string;
  value: React.ReactNode;
  href?: string;
}

// phones: three figures stay on one row, four go two by two
const COLS: Record<number, string> = {
  1: "grid-cols-1",
  2: "grid-cols-2",
  3: "grid-cols-3",
  4: "grid-cols-2 sm:grid-cols-4",
};

export function FigureStrip({ items, className, testId }: { items: Figure[]; className?: string; testId?: string }) {
  return (
    <div data-testid={testId}
      className={cn("grid gap-px border-y border-slate-200 bg-slate-200", COLS[items.length] ?? "grid-cols-2 sm:grid-cols-4", className)}>
      {items.map((f) => {
        const body = (
          <>
            <div className="break-words text-sm leading-5 text-slate-600">{f.label}</div>
            <div className="mt-0.5 text-2xl font-semibold leading-8 tabular-nums tracking-tight text-slate-900">{f.value}</div>
          </>
        );
        return f.href ? (
          <Link key={f.key} href={f.href} data-testid={`figure-${f.key}`}
            className={cn("block min-w-0 bg-white px-3 py-3 hover:bg-slate-50 sm:px-4", focusRing, "focus-visible:ring-inset focus-visible:ring-offset-0")}>
            {body}
          </Link>
        ) : (
          <div key={f.key} data-testid={`figure-${f.key}`} className="min-w-0 bg-white px-3 py-3 sm:px-4">{body}</div>
        );
      })}
    </div>
  );
}
