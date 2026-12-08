// Step 3c S3 (docs/phases/LANDING_DESIGN.md §4 SEO): the landing page's OpenGraph images, one per language, 1200 x 630
// PNG (<= 120 kB) in frontend/public/og/landing-{lang}.png. Drawn by Playwright's Chrome from an HTML template: the
// brand mark and name (`common.appName`), the hero headline (`landing.hero.title`) and the mascot's `hello` pose. No new
// dependency: Chrome draws, system python3 with Pillow reduces the PNG to a 128-colour palette (flat colours, so the
// mascot and the text stay clean) to fit the limit. Run again when the name or the headline changes:
//   node scripts/og_images.mjs          (from the repository root; needs frontend/node_modules)
import { execFileSync } from "node:child_process";
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const FE = path.join(ROOT, "frontend");
const OUT = path.join(FE, "public", "og");
const require = createRequire(path.join(FE, "package.json"));
const { chromium } = require("@playwright/test");

const LIMIT = 120_000;
const QUANTIZE = "import sys; from PIL import Image; f=sys.argv[1]; " +
  "Image.open(f).convert('RGB').quantize(colors=128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(f, optimize=True)";
const BRAND = "#2563eb";
const CAP = `<path d="M21.42 10.922a1 1 0 0 0-.019-1.838L12.83 5.18a2 2 0 0 0-1.66 0L2.6 9.08a1 1 0 0 0 0 1.832l8.57 3.908a2 2 0 0 0 1.66 0z"/>
  <path d="M22 10v6"/><path d="M6 12.5V16a6 3 0 0 0 12 0v-3.5"/>`;
const mascot = `data:image/png;base64,${fs.readFileSync(path.join(FE, "public", "mascot", "hello.png")).toString("base64")}`;
const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

function html(dict) {
  const [first, ...rest] = dict.landing.hero.title.split(/(?<=\.)\s+/); // «… онлайн.» / «Первый … бесплатно.»
  return `<!doctype html><html><head><meta charset="utf-8"><style>
  * { margin: 0; box-sizing: border-box; }
  body { width: 1200px; height: 630px; font-family: system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif;
    background: #eff6ff; color: #0f172a; display: flex; align-items: center; padding: 0 72px; gap: 40px; overflow: hidden; }
  .text { flex: 1; }
  .brand { display: flex; align-items: center; gap: 16px; font-size: 34px; font-weight: 800; color: #1e3a8a; }
  .mark { width: 64px; height: 64px; border-radius: 16px; background: ${BRAND}; display: flex; align-items: center; justify-content: center; }
  h1 { margin-top: 40px; font-size: 60px; line-height: 1.12; font-weight: 800; letter-spacing: -0.01em; }
  h1 span { display: block; color: ${BRAND}; }
  .url { margin-top: 36px; font-size: 28px; font-weight: 600; color: #475569; }
  img { height: 430px; width: auto; flex-shrink: 0; }
  </style></head><body><div class="text">
  <div class="brand"><div class="mark"><svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2"
    stroke-linecap="round" stroke-linejoin="round">${CAP}</svg></div>${esc(dict.common.appName)}</div>
  <h1>${esc(first)}${rest.length ? `<span>${esc(rest.join(" "))}</span>` : ""}</h1>
  <div class="url">bilimspace.org</div></div><img src="${mascot}" alt=""></body></html>`;
}

const browser = await chromium.launch({ channel: process.env.CI ? undefined : "chrome" });
const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
fs.mkdirSync(OUT, { recursive: true });
let failed = false;
for (const lang of ["ky", "ru", "en"]) {
  const dict = JSON.parse(fs.readFileSync(path.join(FE, "src", "lib", "i18n", `${lang}.json`), "utf-8"));
  await page.setContent(html(dict), { waitUntil: "load" });
  const file = path.join(OUT, `landing-${lang}.png`);
  await page.screenshot({ path: file, type: "png" });
  execFileSync("python3", ["-c", QUANTIZE, file]);
  const size = fs.statSync(file).size;
  failed ||= size > LIMIT;
  console.log(`${path.relative(ROOT, file)}: ${size} bytes${size > LIMIT ? " (over 120 kB)" : ""}`);
}
await browser.close();
process.exit(failed ? 1 : 0);
