"use client";

import React from "react";
import Link from "next/link";
import { ChevronDown } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { cn, focusRing } from "@/components/ui";
import { LANDING_INNER } from "./roles";

const QUESTIONS = [1, 2, 3, 4, 5] as const;

/** Step 3c (LANDING_DESIGN D8): five questions as native `<details>` (keyboard-native, no script); the last links the policy. */
export function Faq() {
  const { lang, t } = useTranslation();
  return (
    <section aria-labelledby="landing-faq" className="bg-white">
      <div className={cn(LANDING_INNER, "py-8 sm:py-14")}>
        <h2 id="landing-faq" className="text-title font-bold tracking-tight text-slate-900 sm:text-3xl">{t("landing.faq.title")}</h2>
        <div className="mt-4 max-w-3xl divide-y divide-slate-200 border-y border-slate-200 sm:mt-6">
          {QUESTIONS.map((n) => (
            <details key={n} className="group">
              <summary className={cn("flex min-h-12 cursor-pointer list-none items-center justify-between gap-3 py-3 text-base font-semibold text-slate-900 [&::-webkit-details-marker]:hidden", focusRing)}>
                {t(`landing.faq.q${n}`)}
                <ChevronDown aria-hidden="true" className="h-5 w-5 shrink-0 text-slate-500 transition-transform group-open:rotate-180 motion-reduce:transition-none" />
              </summary>
              <p className="pb-4 text-base leading-6 text-slate-600">
                {t(`landing.faq.a${n}`)}
                {n === 5 && (
                  <>
                    {" "}
                    <Link href={`/${lang}/policies/privacy`} className={cn("font-semibold text-brand-700 underline underline-offset-2 hover:text-brand-800", focusRing)}>
                      {t("landing.faq.privacyLink")}
                    </Link>
                  </>
                )}
              </p>
            </details>
          ))}
        </div>
      </div>
    </section>
  );
}
