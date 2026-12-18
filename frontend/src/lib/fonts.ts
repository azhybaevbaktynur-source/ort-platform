import { Onest } from "next/font/google";

/*
 * Brand rework Phase 1 (owner 2026-12-17/18, docs/rules/PRODUCT_DECISIONS.md): Onest is the one font everywhere: the
 * student frame, the teacher and admin frames, rendered lessons and pages (`.page-body`, in place of Noto Sans) and
 * the landing. Before: Inter in the student shell, Noto Sans in lessons, the system font elsewhere.
 * Self-hosted by Next at build time (served from /_next/static, CSP `font-src 'self'`). Variable weight 100–900;
 * `cyrillic-ext` carries the Kyrgyz letters ң ө ү. Onest has no italic: the browser slants it for <em>.
 * `onest.variable` defines `--font-onest` on <html> (app/layout.tsx); `font-sans` (tailwind.config.ts) and
 * `.page-body` (globals.css) read it.
 */
export const onest = Onest({
  subsets: ["latin", "cyrillic", "cyrillic-ext"],
  display: "swap",
  variable: "--font-onest",
});
