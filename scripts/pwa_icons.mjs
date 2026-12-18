// Renders the app icons in frontend/public/icons from frontend/public/icons/icon.svg: the crest's snow-leopard head,
// white on a Лазурит tile (brand rework Phase 1, owner 2026-12-17/18). The 32 px favicon uses favicon.svg, the head
// simplified for 16–32 px. No new dependency: Playwright's Chrome draws the SVG.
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
const HEAD_SCALE = "scale(0.9)";
if (!SOURCE.includes(TILE_RADIUS) || !SOURCE.includes(HEAD_SCALE)) throw new Error("icon.svg changed: update pwa_icons.mjs");
const SMALL = readFileSync(path.join(OUT, "favicon.svg"), "utf8");

/** radius: tile corner radius as a share of the side (0 = full bleed); book: the head's scale relative to icon.svg. */
function svg(size, radius, book, small) {
  if (small) return SMALL.replace(/<svg /, `<svg width="${size}" height="${size}" `);
  return SOURCE
    .replace(/<svg /, `<svg width="${size}" height="${size}" `)
    .replaceAll(TILE_RADIUS, `rx="${(512 * radius).toFixed(1)}"`)
    .replace(HEAD_SCALE, `scale(${(0.9 * book).toFixed(4)})`);
}

const ICONS = [
  { file: "icon-192.png", size: 192, radius: 0.22, book: 1 },
  { file: "icon-512.png", size: 512, radius: 0.22, book: 1 },
  // maskable: full bleed, the book inside the 80 % safe circle
  { file: "icon-maskable-512.png", size: 512, radius: 0, book: 0.82 },
  // iOS rounds the corners itself and fills transparency with black: full bleed
  { file: "apple-touch-icon.png", size: 180, radius: 0, book: 0.92 },
  { file: "favicon-32.png", size: 32, small: true },
];

const browser = await chromium.launch({ channel: process.env.CI ? undefined : "chrome" });
const page = await browser.newPage({ deviceScaleFactor: 1 });
for (const icon of ICONS) {
  // headless Chrome lays out tiny viewports wrongly (the 180 px icon came out tiled): draw in a 512 px page and clip
  await page.setViewportSize({ width: Math.max(icon.size, 512), height: Math.max(icon.size, 512) });
  await page.setContent(`<html><body style="margin:0;background:transparent">${svg(icon.size, icon.radius, icon.book, icon.small)}</body></html>`);
  await page.screenshot({ path: path.join(OUT, icon.file), omitBackground: true, clip: { x: 0, y: 0, width: icon.size, height: icon.size } });
  console.log("wrote", icon.file);
}
await browser.close();
