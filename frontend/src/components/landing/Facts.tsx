"use client";

import React from "react";
import { Check } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { cn } from "@/components/ui";
import { LANDING_INNER } from "./roles";

const FACTS = ["f1", "f2", "f3", "f4"] as const;

/** Step 3c: the honest facts strip (LANDING_DESIGN §1 "Honest proof"): no numbers, nothing that is not true today. */
export function Facts() {
  const { t } = useTranslation();
  return (
    <section aria-labelledby="landing-facts" className="bg-white">
      <div className={cn(LANDING_INNER, "py-8 sm:py-14")}>
        <h2 id="landing-facts" className="text-title font-bold tracking-tight text-slate-900 sm:text-3xl">{t("landing.facts.title")}</h2>
        <ul className="mt-5 grid grid-cols-2 gap-3 sm:mt-8 sm:gap-4 lg:grid-cols-4">
          {FACTS.map((k) => (
            <li key={k} className="flex flex-col gap-2 rounded-2xl bg-brand-50 p-3 text-[15px] font-medium leading-5 text-slate-800 sm:flex-row sm:items-start sm:gap-3 sm:p-4 sm:text-base sm:leading-6">
              <span aria-hidden="true" className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-brand-600 text-white">
                <Check className="h-4 w-4" strokeWidth={3} />
              </span>
              {t(`landing.facts.${k}`)}
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
