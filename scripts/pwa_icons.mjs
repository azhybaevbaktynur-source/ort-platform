// Renders the app icons in frontend/public/icons from frontend/public/icons/icon.svg, the BilimSpace mark
// (B1 «Китеп-Тоо», variant «Чистый»: docs/designs/student-khan-layout.md §8.9). No new dependency: Playwright's
// Chrome draws the SVG.
//   node scripts/pwa_icons.mjs          (from the repository root; needs frontend/node_modules)
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const OUT = path.join(ROOT, "frontend", "public", "icons");
const require = createRequire(path.join(ROOT, "frontend", "package.json"));
const { chromium } = require("@playwright/test");

const SOURCE = readFileSync(path.join(OUT, "icon.svg"), "utf8");
const TILE_RADIUS = 'rx="112"'; // 0.22 of the 512 side
const BOOK_SCALE = "scale(1.12)";
if (!SOURCE.includes(TILE_RADIUS) || !SOURCE.includes(BOOK_SCALE)) throw new Error("icon.svg changed: update pwa_icons.mjs");

/** radius: tile corner radius as a share of the side (0 = full bleed); book: the book's scale relative to icon.svg. */
function svg(size, radius, book) {
  return SOURCE
    .replace(/<svg /, `<svg width="${size}" height="${size}" `)
    .replaceAll(TILE_RADIUS, `rx="${(512 * radius).toFixed(1)}"`)
    .replace(BOOK_SCALE, `scale(${(1.12 * book).toFixed(4)})`);
}

const ICONS = [
  { file: "icon-192.png", size: 192, radius: 0.22, book: 1 },
  { file: "icon-512.png", size: 512, radius: 0.22, book: 1 },
  // maskable: full bleed, the book inside the 80 % safe circle
  { file: "icon-maskable-512.png", size: 512, radius: 0, book: 0.82 },
  // iOS rounds the corners itself and fills transparency with black: full bleed
  { file: "apple-touch-icon.png", size: 180, radius: 0, book: 0.92 },
  { file: "favicon-32.png", size: 32, radius: 0.22, book: 1.06 },
];

const browser = await chromium.launch({ channel: process.env.CI ? undefined : "chrome" });
const page = await browser.newPage({ deviceScaleFactor: 1 });
for (const icon of ICONS) {
  await page.setViewportSize({ width: icon.size, height: icon.size });
  await page.setContent(`<html><body style="margin:0;background:transparent">${svg(icon.size, icon.radius, icon.book)}</body></html>`);
  await page.screenshot({ path: path.join(OUT, icon.file), omitBackground: true, clip: { x: 0, y: 0, width: icon.size, height: icon.size } });
  console.log("wrote", icon.file);
}
await browser.close();
