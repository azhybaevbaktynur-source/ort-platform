import type { Metadata } from "next";
import { LandingPage } from "@/components/landing/LandingPage";
import enDict from "@/lib/i18n/en.json";
import kyDict from "@/lib/i18n/ky.json";
import ruDict from "@/lib/i18n/ru.json";
import { SITE_URL, languageAlternates } from "@/lib/site";

// Step 3c S3 (LANDING_DESIGN §4 SEO): a server page, so the landing keeps being prerendered per language with its own
// title, description, canonical, hreflang (ky, ru, en, x-default) and OpenGraph image (public/og/landing-{lang}.png,
// scripts/og_images.mjs). The page itself is the client component `LandingPage` (auth for the signed-in variant).
const DICTS = { en: enDict, ky: kyDict, ru: ruDict } as const;
const OG_LOCALE = { en: "en_US", ky: "ky_KG", ru: "ru_RU" } as const;

export async function generateMetadata({ params }: { params: Promise<{ lang: string }> }): Promise<Metadata> {
  const { lang: raw } = await params;
  const lang = raw === "ru" || raw === "en" ? raw : "ky";
  const d = DICTS[lang];
  const app = d.common.appName;
  const title = d.landing.seo.title.replace("{app}", app);
  const description = d.landing.seo.description;
  const image = { url: `${SITE_URL}/og/landing-${lang}.png`, width: 1200, height: 630, alt: d.landing.seo.ogAlt.replace("{app}", app) };
  return {
    metadataBase: new URL(SITE_URL),
    title: { absolute: title },
    description,
    alternates: { canonical: `${SITE_URL}/${lang}`, languages: languageAlternates("") },
    openGraph: {
      type: "website", siteName: app, title, description, url: `${SITE_URL}/${lang}`, locale: OG_LOCALE[lang],
      alternateLocale: (Object.keys(OG_LOCALE) as (keyof typeof OG_LOCALE)[]).filter((l) => l !== lang).map((l) => OG_LOCALE[l]),
      images: [image],
    },
    twitter: { card: "summary_large_image", title, description, images: [image.url] },
  };
}

/** JSON-LD: Organization + WebSite only (never ratings, reviews or invented numbers; LANDING_DESIGN §4). */
function jsonLd(lang: "en" | "ky" | "ru"): string {
  const d = DICTS[lang];
  return JSON.stringify({
    "@context": "https://schema.org",
    "@graph": [
      { "@type": "Organization", "@id": `${SITE_URL}/#org`, name: d.common.appName, url: `${SITE_URL}/`, logo: `${SITE_URL}/icons/icon-512.png` },
      { "@type": "WebSite", "@id": `${SITE_URL}/#site`, name: d.common.appName, url: `${SITE_URL}/${lang}`, inLanguage: lang,
        publisher: { "@id": `${SITE_URL}/#org` } },
    ],
  }).replace(/</g, "\\u003c");
}

export default async function HomePage({ params }: { params: Promise<{ lang: string }> }) {
  const { lang: raw } = await params;
  const lang = raw === "ru" || raw === "en" ? raw : "ky";
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(lang) }} />
      <LandingPage />
    </>
  );
}
