"use client";

import React from "react";
import { useTranslation } from "@/lib/i18n/context";
import { cn } from "@/components/ui";

/** The real phone screens of the landing page (step 3c S2: `e2e/landing-screens.spec.ts` records them). */
export type LandingShot = "today" | "path" | "player" | "result";
export const LANDING_SHOTS: readonly LandingShot[] = ["today", "path", "player", "result"];

/** 375 x 750 CSS px recorded at 2x: 750 x 1500 WebP, each <= 40 kB. */
export const SHOT_WIDTH = 750;
export const SHOT_HEIGHT = 1500;

/**
 * A screenshot in a thin phone outline (CSS only, no image frame). Lazy, with its size set so nothing jumps; the
 * service worker never caches `/landing/` (public/sw.js keeps only the offline shell and build files).
 */
export function PhoneShot({ name, alt, className }: { name: LandingShot; alt: string; className?: string }) {
  const { lang } = useTranslation();
  return (
    <div className={cn("rounded-[2rem] border border-slate-300 bg-slate-900 p-1.5 shadow-xl shadow-slate-900/15", className)}>
      <img src={`/landing/${name}-${lang}.webp`} alt={alt} width={SHOT_WIDTH} height={SHOT_HEIGHT} loading="lazy" decoding="async"
        className="block h-auto w-full rounded-[1.6rem] bg-white" />
    </div>
  );
}
