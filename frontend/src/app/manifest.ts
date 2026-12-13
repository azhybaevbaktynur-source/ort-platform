import type { MetadataRoute } from "next";
import ruDict from "@/lib/i18n/ru.json";

/*
 * S5 installable app (docs/state/ROADMAP.md): the web app manifest, served at /manifest.webmanifest and linked
 * from every page by Next.js. The name is the platform name `common.appName` (ru.json): changing it there
 * renames the installed app at the next build. The app opens on /ru/home; the URL language wins (UI_CONTRACT §8.1),
 * so the installed app starts in Russian whatever was saved before. Colours (student redesign slice 2, «Ледник»):
 * theme = brand-600 #0078c9, background = the student page tint #f3fcff (tailwind.config.ts `page`). Icons:
 * public/icons, rendered from public/icons/icon.svg by scripts/pwa_icons.mjs.
 */
export const dynamic = "force-static";

export default function manifest(): MetadataRoute.Manifest {
  const name = ruDict.common.appName;
  return {
    id: "/",
    name,
    short_name: name,
    description: ruDict.landing.badge,
    lang: "ru",
    start_url: "/?go=home", // the root page sends it to /{saved language}/home (UI_CONTRACT §8.1); step 3a S3 (decision N8): the hub; signed out -> login with ?redirect=, a teacher -> Teaching
    scope: "/",
    display: "standalone",
    orientation: "any",
    theme_color: "#0078c9",
    background_color: "#f3fcff",
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/icons/icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
