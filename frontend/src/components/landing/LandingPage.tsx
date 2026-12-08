"use client";

// Step 3c (docs/phases/LANDING_DESIGN.md §2 A with B's road as the three steps, §3; owner answers §6, PRODUCT_DECISIONS
// «3c, landing page»): one job, a student creates an account and starts the first free ORT test. Hero (ОРТ/ЖРТ and
// free in the headline, one primary button → /register, never an automatic enrolment), how it works (3 steps), the real
// phone screens, honest facts, Free vs Pro (no prices until the owner sets them), FAQ, one teachers line, final CTA.
// Mascot: hello (hero), thinking / reading / celebrating (steps), encouraging (final); at most one per phone screen.
import React from "react";
import Link from "next/link";
import { ArrowRight, Check, Crown } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { useAuth } from "@/lib/auth-context";
import { LinkButton, Mascot, buttonClasses, cn, focusRing, type MascotPose } from "@/components/ui";
import { PublicShell } from "./PublicShell";
import { LANDING_INNER } from "./roles";
import { PhoneShot, type LandingShot } from "./PhoneShot";
import { Facts } from "./Facts";
import { Faq } from "./Faq";
import { useLandingVisit } from "./useLandingVisit";

const H2 = "text-title font-bold tracking-tight text-slate-900 sm:text-3xl";
const arrow = <ArrowRight aria-hidden="true" className="h-5 w-5" />;

function Hero() {
  const { lang, t } = useTranslation();
  const { user } = useAuth();
  return (
    <section className="bg-brand-50">
      <div className={cn(LANDING_INNER, "grid items-center gap-8 py-5 sm:py-12 lg:grid-cols-[minmax(0,1fr)_auto] lg:gap-16 lg:py-16")}>
        <div className="max-w-2xl">
          {/* phone: the mascot beside the headline (96 px); from lg it sits beside the phone screen instead */}
          <div className="flex items-start gap-3">
            <h1 className="min-w-0 flex-1 text-display font-extrabold tracking-tight text-slate-900 sm:text-5xl sm:leading-[1.1] lg:text-[3.25rem]">
              {t("landing.hero.title")}
            </h1>
            <Mascot pose="hello" eager size={96} className="h-20 w-auto sm:h-28 lg:hidden" />
          </div>
          <p className="mt-3 text-base leading-6 text-slate-600 sm:mt-5 sm:text-xl sm:leading-8">{t("landing.hero.subtitle")}</p>
          <div className="mt-5 sm:mt-8">
            {user ? (
              <LinkButton size="lg" href={`/${lang}/home`} className="w-full sm:w-auto sm:min-w-[16rem]" rightIcon={arrow}>
                {t("landing.hero.continue")}
              </LinkButton>
            ) : (
              <>
                <LinkButton size="lg" href={`/${lang}/register`} className="w-full sm:w-auto sm:min-w-[16rem]" rightIcon={arrow}>
                  {t("landing.hero.cta")}
                </LinkButton>
                <p className="mt-2.5 text-sm text-slate-600">{t("landing.hero.ctaHint")}</p>
              </>
            )}
          </div>
        </div>
        <div className="relative hidden lg:block">
          <PhoneShot name="today" alt={t("landing.hero.shotAlt")} className="w-[17rem] xl:w-[18.5rem]" />
          <Mascot pose="hello" size={160} className="absolute -bottom-4 -left-32 h-32 w-auto xl:-left-36 xl:h-36" />
        </div>
      </div>
    </section>
  );
}

const STEPS: { key: "s1" | "s2" | "s3"; pose: MascotPose }[] = [
  { key: "s1", pose: "thinking" },
  { key: "s2", pose: "reading" },
  { key: "s3", pose: "celebrating" },
];

function Steps() {
  const { t } = useTranslation();
  return (
    <section aria-labelledby="landing-steps" className="bg-white">
      <div className={cn(LANDING_INNER, "py-8 sm:py-14 lg:py-20")}>
        <h2 id="landing-steps" className={H2}>{t("landing.steps.title")}</h2>
        <ol className="mt-5 grid gap-4 sm:mt-8 md:grid-cols-3 md:gap-8">
          {STEPS.map(({ key, pose }, i) => (
            <li key={key} className="grid grid-cols-[2.5rem_minmax(0,1fr)] items-start gap-3 md:block">
              {/* phone: a number (one mascot per phone screen); from md: the pose with the number on it */}
              <div className="relative md:mb-4 md:flex md:h-32 md:items-end">
                <Mascot pose={pose} size={128} className="hidden h-32 w-auto md:block" />
                <span aria-hidden="true" className="flex h-10 w-10 items-center justify-center rounded-full bg-brand-600 text-base font-bold text-white md:absolute md:bottom-0 md:left-0 md:h-9 md:w-9 md:ring-4 md:ring-white">
                  {i + 1}
                </span>
              </div>
              <div>
                <h3 className="text-heading font-bold text-slate-900 md:text-xl">{t(`landing.steps.${key}.title`)}</h3>
                <p className="mt-1 text-base leading-6 text-slate-600 md:mt-2">{t(`landing.steps.${key}.text`)}</p>
              </div>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

function Screens() {
  const { t } = useTranslation();
  // `today` is the hero's screen from lg up, so the band shows it only below lg
  const shots: { name: LandingShot; className?: string }[] = [
    { name: "today", className: "lg:hidden" }, { name: "path" }, { name: "player" }, { name: "result" },
  ];
  return (
    <section aria-labelledby="landing-screens" className="bg-slate-50">
      <div className={cn(LANDING_INNER, "py-8 sm:py-14 lg:py-20")}>
        <h2 id="landing-screens" className={H2}>{t("landing.screens.title")}</h2>
        <ul className="mt-6 grid gap-8 sm:mt-10 md:grid-cols-2 lg:grid-cols-3 lg:gap-10">
          {shots.map(({ name, className }) => (
            <li key={name} className={cn("flex flex-col items-center", className)}>
              <PhoneShot name={name} alt={t(`landing.screens.${name}.alt`)} className="w-[15rem] sm:w-[16rem]" />
              <p className="mt-4 max-w-[18rem] text-center text-base leading-6 text-slate-700">{t(`landing.screens.${name}.caption`)}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

function Row({ children, gold }: { children: React.ReactNode; gold?: boolean }) {
  return (
    <li className="flex items-start gap-3 text-base leading-6 text-slate-700">
      <span aria-hidden="true" className={cn("mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full",
        gold ? "bg-gold-100 text-gold-800" : "bg-brand-100 text-brand-700")}>
        <Check className="h-3.5 w-3.5" strokeWidth={3} />
      </span>
      {children}
    </li>
  );
}

/** Free vs Pro from the `access.pro.compare.*` rows; the price only once the owner has set one (decision D4). */
function ProBlock({ priceFrom }: { priceFrom: number | null }) {
  const { lang, t } = useTranslation();
  const c = (k: string) => t(`access.pro.compare.${k}`);
  return (
    <section aria-labelledby="landing-pro" className="bg-slate-50">
      <div className={cn(LANDING_INNER, "py-8 sm:py-14")}>
        <h2 id="landing-pro" className={H2}>{t("landing.pro.title")}</h2>
        <div className="mt-5 grid gap-4 sm:mt-8 md:grid-cols-2 md:gap-6">
          <div className="rounded-2xl border border-slate-200 bg-white p-card">
            <h3 className="text-heading font-bold text-slate-900">{c("free")}</h3>
            <ul className="mt-4 space-y-3">
              {["freeTests", "analytics", "results", "practiceFree"].map((k) => <Row key={k}>{c(k)}</Row>)}
            </ul>
          </div>
          <div className="rounded-2xl border border-gold-200 bg-white p-card">
            <h3 className="flex items-center gap-2 text-heading font-bold text-slate-900">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-gold-100 px-2.5 py-0.5 text-sm font-bold text-gold-900">
                <Crown aria-hidden="true" className="h-4 w-4" />{c("pro")}
              </span>
            </h3>
            <ul className="mt-4 space-y-3">
              {["everythingFree", "tests", "courses", "keep"].map((k) => <Row key={k} gold>{c(k)}</Row>)}
            </ul>
          </div>
        </div>
        <p className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1 text-base text-slate-600">
          <span>{priceFrom ? t("landing.pro.priceFrom", { price: priceFrom.toLocaleString(lang === "en" ? "en-US" : "ru-RU") }) : t("landing.pro.note")}</span>
          <Link href={`/${lang}/pro`} className={cn("inline-flex min-h-11 items-center gap-1 font-semibold text-brand-700 hover:text-brand-800", focusRing)}>
            {t("landing.pro.link")}<ArrowRight aria-hidden="true" className="h-4 w-4" />
          </Link>
        </p>
      </div>
    </section>
  );
}

function TeachersLine() {
  const { lang, t } = useTranslation();
  return (
    <section aria-label={t("landing.teachersLine.link")} className="bg-white">
      <div className={cn(LANDING_INNER, "pb-8 sm:pb-14")}>
        <p className="flex flex-col gap-1 rounded-2xl bg-slate-100 px-4 py-3 text-base text-slate-700 sm:flex-row sm:items-center sm:justify-between sm:px-6 sm:py-4">
          <span>{t("landing.teachersLine.text")}</span>
          <Link href={`/${lang}/for-teachers`} className={cn("inline-flex min-h-11 shrink-0 items-center gap-1 font-semibold text-brand-700 hover:text-brand-800", focusRing)}>
            {t("landing.teachersLine.link")}<ArrowRight aria-hidden="true" className="h-4 w-4" />
          </Link>
        </p>
      </div>
    </section>
  );
}

function FinalBlock() {
  const { lang, t } = useTranslation();
  const { user } = useAuth();
  return (
    <section aria-labelledby="landing-final" className="bg-brand-700">
      <div className={cn(LANDING_INNER, "flex flex-col items-center gap-5 py-8 text-center sm:gap-6 sm:py-14 lg:flex-row lg:justify-between lg:py-16 lg:text-left")}>
        <div className="flex flex-col items-center gap-4 sm:gap-5 lg:flex-row lg:gap-8">
          <div className="shrink-0">
            <Mascot pose="encouraging" size={160} className="h-20 w-auto rounded-full bg-white p-2 sm:h-28 lg:h-36 lg:p-3" />
          </div>
          <div>
            <h2 id="landing-final" className="text-title font-bold tracking-tight text-white sm:text-3xl">
              {t(user ? "landing.final.titleSignedIn" : "landing.final.title")}
            </h2>
            <p className="mt-2 text-base leading-7 text-brand-100 sm:text-lg">{t(user ? "landing.final.bodySignedIn" : "landing.final.body")}</p>
          </div>
        </div>
        <Link href={user ? `/${lang}/home` : `/${lang}/register`}
          className={buttonClasses({ variant: "secondary", size: "lg", className: "w-full shrink-0 border-white sm:w-auto sm:min-w-[14rem]" })}>
          {t(user ? "landing.hero.continue" : "landing.final.button")}
        </Link>
      </div>
    </section>
  );
}

export function LandingPage() {
  const priceFrom = useLandingVisit();
  return (
    <PublicShell>
      <Hero />
      <Steps />
      <Screens />
      <Facts />
      <ProBlock priceFrom={priceFrom} />
      <Faq />
      <TeachersLine />
      <FinalBlock />
    </PublicShell>
  );
}
