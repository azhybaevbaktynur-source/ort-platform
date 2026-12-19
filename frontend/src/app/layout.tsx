import React from "react";
import type { Metadata, Viewport } from "next";
import ruDict from "@/lib/i18n/ru.json";
import "@/styles/globals.css";
import { onest } from "@/lib/fonts";

export const metadata: Metadata = {
  title: ruDict.common.appName, // the platform name; [lang]/layout.tsx sets it per language
  description: "Кыргызстандын окуучулары үчүн бекер ЖРТ даярдоо жана сыноо платформасы",
  // S5 installable app: icons (public/icons, scripts/pwa_icons.mjs) and the iOS home screen tags; the manifest is app/manifest.ts
  icons: {
    icon: [
      { url: "/icons/favicon.svg", type: "image/svg+xml" },
      { url: "/icons/favicon-32.png", sizes: "32x32", type: "image/png" },
      { url: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
    ],
    apple: [{ url: "/icons/apple-touch-icon.png", sizes: "180x180" }],
  },
  appleWebApp: { capable: true, title: ruDict.common.appName, statusBarStyle: "default" },
  formatDetection: { telephone: false },
};

// Item 4 (phone sheets): the page extends under the browser bars; sheets and the tab bar pad with env(safe-area-inset-*)
export const viewport: Viewport = { width: "device-width", initialScale: 1, viewportFit: "cover" };

// S5: Chrome fires `beforeinstallprompt` once, often before React hydrates; keep it for the "Install the app" menu entry
// (components/pwa/PwaProvider.tsx). Inline scripts are allowed by the CSP (next.config.ts).
const CAPTURE_INSTALL_PROMPT =
  "window.addEventListener('beforeinstallprompt',function(e){e.preventDefault();window.__pwaInstallPrompt=e;window.dispatchEvent(new Event('pwa-install-available'));});";

// MOBILE_REVIEW §3.1: `<html lang>` before the first paint, for the right language in assistive tech and the browser's line breaking
// and screen readers pick the right voice. The root layout is outside `[lang]` and the pages are static, so the language
// comes from the path here; `LanguageProvider` keeps it current after a language switch.
const SET_LANG =
  "document.documentElement.lang=(location.pathname.match(/^\\/(en|ky|ru)(?=\\/|$)/)||[0,'ky'])[1];";

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html suppressHydrationWarning className={onest.variable}>
      <head>
        <script dangerouslySetInnerHTML={{ __html: SET_LANG }} />
        <script dangerouslySetInnerHTML={{ __html: CAPTURE_INSTALL_PROMPT }} />
      </head>
      {/* staff redesign R5 (S1): a white canvas everywhere (brand §1); sections use hairlines, not a grey page */}
      <body suppressHydrationWarning className="min-h-screen bg-white antialiased font-sans">
        {children}
      </body>
    </html>
  );
}
