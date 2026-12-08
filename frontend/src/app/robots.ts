import type { MetadataRoute } from "next";
import { SITE_LANGS, SITE_URL } from "@/lib/site";

// Step 3c S3 (LANDING_DESIGN §4 SEO): public pages are open to crawlers; the signed-in areas and the auth forms are not
// (they hold nothing to index, and the student area is personal).
export const dynamic = "force-static";

const PRIVATE = [
  "courses", "home", "admin", "org", "pro", "unlock", "parent", "privacy", "invite", "invitations", "grading-schemes",
  "exam-templates", "teacher-access", "dev", "offline",
  "login", "register", "forgot-password", "reset-password", "confirm-email", "oauth-callback",
];

export default function robots(): MetadataRoute.Robots {
  return {
    // per language, not `/*/x`: a robots wildcard also matches slashes, so `/*/privacy` would hide /ru/policies/privacy
    rules: [{ userAgent: "*", allow: "/", disallow: ["/api/", ...SITE_LANGS.flatMap((l) => PRIVATE.map((p) => `/${l}/${p}`))] }],
    sitemap: `${SITE_URL}/sitemap.xml`,
    host: SITE_URL,
  };
}
