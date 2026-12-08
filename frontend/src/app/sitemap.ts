import type { MetadataRoute } from "next";
import { SITE_LANGS, SITE_URL, languageAlternates } from "@/lib/site";

// Step 3c S3 (LANDING_DESIGN §4 SEO): the public pages in the three languages, each with its language alternates.
// Everything behind sign-in stays out (robots.ts disallows it too).
export const dynamic = "force-static";

const PUBLIC_PATHS = ["", "/about", "/help", "/contacts", "/for-teachers", "/for-teachers/apply", "/policies/privacy"];

export default function sitemap(): MetadataRoute.Sitemap {
  return PUBLIC_PATHS.flatMap((p) => SITE_LANGS.map((lang) => ({
    url: `${SITE_URL}/${lang}${p}`,
    changeFrequency: p ? ("monthly" as const) : ("weekly" as const),
    priority: p ? 0.5 : 1,
    alternates: { languages: languageAlternates(p) },
  })));
}
