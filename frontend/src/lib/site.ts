/**
 * The public site address for absolute URLs in metadata (canonical, hreflang, OpenGraph), the sitemap and robots.txt
 * (step 3c S3). `NEXT_PUBLIC_SITE_URL` overrides it for a preview; production is bilimspace.org.
 */
export const SITE_URL = (process.env.NEXT_PUBLIC_SITE_URL || "https://bilimspace.org").trim().replace(/\/+$/, "");

export const SITE_LANGS = ["ky", "ru", "en"] as const;
export type SiteLang = (typeof SITE_LANGS)[number];

/** `alternates.languages` of a public path (`""` is the landing page): the three languages plus `x-default` (`/` → `/ky`). */
export function languageAlternates(path: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const l of SITE_LANGS) out[l] = `${SITE_URL}/${l}${path}`;
  out["x-default"] = path ? `${SITE_URL}/ky${path}` : `${SITE_URL}/`;
  return out;
}
