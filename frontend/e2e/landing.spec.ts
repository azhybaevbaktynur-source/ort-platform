import fs from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { seed, settle, signIn, tr } from "./helpers";

/**
 * Step 3c (docs/phases/LANDING_DESIGN.md §2 A, §6; PRODUCT_DECISIONS «3c, landing page»): the public landing page and its
 * short pages, logged out unless a test says otherwise. First phone screen: ОРТ/ЖРТ and free in the headline, one
 * primary button → /register (no automatic enrolment), the mascot, language and «Войти» in the header. Then the three
 * steps, the four real phone screens, the facts, Free/Pro, the FAQ, the teachers line, the final block. D5: one
 * cookie-less visit beacon for signed-out visitors.
 * LANDING_SHOTS=<dir> writes ru and ky shots (fold and full page) at 375, 1440 and 1920 px for the UX check.
 */

const L = "ru" as const;
const t = (key: string) => tr(L, key);
const PAGES = ["", "/for-teachers", "/about", "/help", "/contacts"];
const WIDTHS = [375, 1440, 1920];
const SHOTS = ["today", "path", "player", "result"];
const OUT = process.env.LANDING_SHOTS || "";
const header = (page: Page) => page.locator("header");
const footer = (page: Page) => page.locator("footer");
const hero = (page: Page) => page.getByRole("main").locator("section").first();

async function noHorizontalScroll(page: Page, label: string) {
  const { scroll, client } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth }));
  expect(scroll, `${label}: horizontal scroll`).toBeLessThanOrEqual(client);
}

/** Scroll through once so the lazy screenshots load before a full-page shot. */
async function loadLazy(page: Page) {
  const height = await page.evaluate(() => document.documentElement.scrollHeight);
  for (let y = 0; y < height; y += 500) {
    await page.evaluate((top) => window.scrollTo(0, top), y);
    await page.waitForTimeout(60);
  }
  await page.evaluate(() => window.scrollTo(0, 0));
}

test.describe("landing page", () => {
  test("the header has the only login link and one register link", async ({ page }) => {
    for (const p of PAGES) {
      await page.goto(`/${L}${p}`);
      await expect(header(page).getByRole("link", { name: t("common.login"), exact: true })).toHaveAttribute("href", `/${L}/login`);
      await expect(header(page).getByRole("link", { name: t("common.register"), exact: true })).toHaveAttribute("href", `/${L}/register`);
      await expect(page.locator(`a[href="/${L}/login"]`)).toHaveCount(1); // no second login anywhere on the page
      await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
    }
    await page.goto(`/${L}`);
    await expect(page.locator(`header a[href="/${L}/register"]`)).toHaveCount(1);
  });

  test("the hero: ОРТ/ЖРТ and free in the headline, one button to sign-up, no role choice", async ({ page }) => {
    for (const [lang, exam, free] of [["ru", "ОРТ", "бесплатно"], ["ky", "ЖРТ", "акысыз"], ["en", "ORT", "free"]] as const) {
      await page.goto(`/${lang}`);
      const h1 = page.getByRole("heading", { level: 1 });
      await expect(h1).toHaveText(tr(lang, "landing.hero.title"));
      await expect(h1).toContainText(exam);
      await expect(h1).toContainText(free);
      const links = hero(page).getByRole("link");
      await expect(links).toHaveCount(1); // one primary button, nothing competing
      await expect(links.first()).toHaveText(tr(lang, "landing.hero.cta"));
      await expect(links.first()).toHaveAttribute("href", `/${lang}/register`);
      await expect(hero(page)).toContainText(tr(lang, "landing.hero.ctaHint"));
    }
    await expect(page.getByRole("main").getByRole("link", { name: /родител|parent|Я преподаватель/i })).toHaveCount(0);
    await page.goto(`/${L}`);
    await hero(page).getByRole("link", { name: t("landing.hero.cta") }).click();
    await expect(page).toHaveURL(new RegExp(`/${L}/register$`));
  });

  test("the sections: steps, screens, facts, Free/Pro without a price, FAQ, teachers line, final block", async ({ page }) => {
    await page.goto(`/${L}`);
    const main = page.getByRole("main");
    for (const key of ["steps", "screens", "facts", "pro", "faq"]) {
      await expect(main.getByRole("heading", { level: 2, name: t(`landing.${key}.title`) })).toBeVisible();
    }
    await expect(main.getByRole("region", { name: t("landing.steps.title") }).getByRole("listitem")).toHaveCount(3);
    await expect(main.getByRole("region", { name: t("landing.facts.title") }).getByRole("listitem")).toHaveCount(4);
    const pro = main.getByRole("region", { name: t("landing.pro.title") });
    await expect(pro).toContainText(t("access.pro.compare.freeTests"));
    await expect(pro).toContainText(t("access.pro.compare.keep"));
    await expect(pro).toContainText(t("landing.pro.note")); // D4: no price until the owner sets one
    await expect(pro).not.toContainText(/сом|KGS/);
    await expect(pro.getByRole("link", { name: t("landing.pro.link") })).toHaveAttribute("href", `/${L}/pro`);
    const faq = main.getByRole("region", { name: t("landing.faq.title") });
    await expect(faq.locator("details")).toHaveCount(5);
    await faq.getByText(t("landing.faq.q5")).click();
    await expect(faq.getByRole("link", { name: t("landing.faq.privacyLink") })).toHaveAttribute("href", `/${L}/policies/privacy`);
    await expect(main.getByRole("link", { name: t("landing.teachersLine.link") })).toHaveAttribute("href", `/${L}/for-teachers`);
    await expect(main.getByRole("link", { name: t("landing.final.button") })).toHaveAttribute("href", `/${L}/register`);
    await main.getByRole("link", { name: t("landing.teachersLine.link") }).click();
    await expect(page).toHaveURL(new RegExp(`/${L}/for-teachers$`));
    await expect(page.getByRole("heading", { level: 1, name: t("landing.forTeachers.title") })).toBeVisible();
    await expect(page.getByRole("main").getByRole("link", { name: t("landing.forTeachers.apply"), exact: true })).toHaveAttribute("href", `/${L}/for-teachers/apply`);
  });

  test("every footer link resolves to 200, with Pro and «Сделано в Кыргызстане»", async ({ page, baseURL }) => {
    await page.goto(`/${L}`);
    const hrefs = await footer(page).getByRole("link").evaluateAll((els) => els.map((e) => e.getAttribute("href")!));
    expect(hrefs.sort()).toEqual([`/${L}/about`, `/${L}/contacts`, `/${L}/for-teachers`, `/${L}/help`, `/${L}/policies/privacy`, `/${L}/pro`].sort());
    for (const href of hrefs) {
      expect((await page.request.get(`${baseURL}${href}`)).status(), href).toBe(200);
    }
    await expect(footer(page)).toContainText(t("landing.footer.madeIn"));
    await page.goto(`/${L}/contacts`);
    await expect(page.getByRole("main")).toContainText(t("landing.contacts.body"));
  });

  test("the language switchers keep the page", async ({ page }) => {
    await page.goto(`/${L}`);
    await header(page).getByRole("combobox", { name: t("common.language") }).selectOption("en");
    await expect(page).toHaveURL(/\/en$/);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(tr("en", "landing.hero.title"));
    await page.goto("/en/help");
    await footer(page).getByRole("button", { name: tr("en", "landing.footer.languages.ky") }).click();
    await expect(page).toHaveURL(/\/ky\/help$/);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(tr("ky", "landing.help.title"));
    await expect(footer(page).getByRole("button", { name: tr("ky", "landing.footer.languages.ky") })).toHaveAttribute("aria-pressed", "true");
    await header(page).getByRole("combobox", { name: tr("ky", "common.language") }).selectOption("ru");
    await expect(page).toHaveURL(/\/ru\/help$/);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(t("landing.help.title"));
  });

  test("no horizontal scroll at 375, 1440 and 1920 px, in all three languages", async ({ browser }) => {
    test.setTimeout(240_000);
    for (const lang of ["ru", "ky", "en"] as const) {
      // a fresh context per language: a saved language would win over the URL
      const ctx = await browser.newContext({ locale: "ru-RU", timezoneId: "UTC", colorScheme: "light" });
      const page = await ctx.newPage();
      for (const width of WIDTHS) {
        await page.setViewportSize({ width, height: width === 375 ? 812 : 900 });
        for (const p of PAGES) {
          await page.goto(`/${lang}${p}`);
          await settle(page);
          await noHorizontalScroll(page, `/${lang}${p} at ${width}`);
        }
      }
      await ctx.close();
    }
  });

  test("the first phone screen (375 x 812): headline, button, hint and mascot without scrolling; the header fits", async ({ browser }) => {
    for (const lang of ["ru", "ky", "en"] as const) {
      const ctx = await browser.newContext({ viewport: { width: 375, height: 812 }, locale: "ru-RU", timezoneId: "UTC", colorScheme: "light" });
      const page = await ctx.newPage();
      await page.goto(`/${lang}`);
      await settle(page);
      const fold = async (label: string, box: { y: number; height: number } | null) => {
        expect(box, label).not.toBeNull();
        expect(box!.y + box!.height, `${lang}: ${label}`).toBeLessThanOrEqual(812);
      };
      await fold("h1", await page.getByRole("heading", { level: 1 }).boundingBox());
      await fold("cta", await hero(page).getByRole("link", { name: tr(lang, "landing.hero.cta") }).boundingBox());
      await fold("hint", await hero(page).getByText(tr(lang, "landing.hero.ctaHint")).boundingBox());
      const mascot = hero(page).locator('img[src*="/mascot/hello"]:visible');
      await expect(mascot).toHaveCount(1);
      await fold("mascot", await mascot.boundingBox());
      expect((await hero(page).getByRole("link").boundingBox())!.height).toBeGreaterThanOrEqual(44);
      const links = header(page).getByRole("link");
      for (let i = 0; i < await links.count(); i++) {
        const box = (await links.nth(i).boundingBox())!;
        expect(box.x + box.width).toBeLessThanOrEqual(375);
        expect(box.height).toBeGreaterThanOrEqual(44);
      }
      await expect(header(page).getByRole("combobox", { name: tr(lang, "common.language") })).toBeVisible();
      // one mascot per phone screen: the steps show numbers on a phone, the poses from md up
      await expect(page.getByRole("region", { name: tr(lang, "landing.steps.title") }).locator('img[src*="/mascot/"]:visible')).toHaveCount(0);
      const footerLinks = footer(page).getByRole("link");
      for (let i = 0; i < await footerLinks.count(); i++) {
        expect((await footerLinks.nth(i).boundingBox())!.height).toBeGreaterThanOrEqual(44);
      }
      await ctx.close();
    }
  });

  test("the mascot is decorative; the phone screens have real alt text and exist in every language", async ({ page, baseURL }) => {
    for (const p of PAGES) {
      await page.goto(`/${L}${p}`);
      const alts = await page.locator('img[src*="/mascot/"]').evaluateAll((els) => els.map((e) => e.getAttribute("alt")));
      expect(alts.length, p).toBeGreaterThan(0);
      for (const alt of alts) expect(alt, p).toBe("");
    }
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(`/${L}`);
    const shots = page.locator('img[src^="/landing/"]');
    await expect(shots).toHaveCount(5); // the hero's Сегодня (lg) + the band's four (Сегодня hidden from lg)
    await expect(page.locator('img[src^="/landing/"]:visible')).toHaveCount(4);
    for (let i = 0; i < 5; i++) {
      const img = shots.nth(i);
      expect((await img.getAttribute("alt"))!.length).toBeGreaterThan(10);
      expect(await img.getAttribute("loading")).toBe("lazy");
      if (!(await img.isVisible())) continue;
      await img.scrollIntoViewIfNeeded();
      await expect.poll(() => img.evaluate((e) => (e as HTMLImageElement).naturalWidth)).toBe(750);
    }
    for (const name of SHOTS) {
      for (const lang of ["en", "ky", "ru"]) {
        const res = await page.request.get(`${baseURL}/landing/${name}-${lang}.webp`);
        expect(res.status(), `${name}-${lang}`).toBe(200);
        expect((await res.body()).length, `${name}-${lang} size`).toBeLessThanOrEqual(40_000);
      }
    }
  });

  test("D5: one cookie-less visit beacon with the kind and the language only; none when signed in", async ({ page }) => {
    const bodies: string[] = [];
    page.on("request", (r) => { if (r.url().includes("/public/visit")) bodies.push(r.postData() ?? ""); });
    await page.goto(`/${L}`);
    await expect.poll(() => bodies.length).toBe(1);
    expect(JSON.parse(bodies[0])).toEqual({ kind: "landing_view", lang: L });
    expect(await page.context().cookies()).toEqual([]);
    await page.waitForTimeout(500);
    expect(bodies).toHaveLength(1);

    const signed: string[] = [];
    const page2 = await page.context().newPage();
    page2.on("request", (r) => { if (r.url().includes("/public/visit")) signed.push(r.url()); });
    await signIn(page2, seed().students["flow-ru"]);
    await page2.goto(`/${L}`);
    await settle(page2);
    expect(signed).toHaveLength(0);
  });

  test("S3: the prerendered HTML has the title, description, canonical, hreflang x4 and the OG image per language", async ({ page, baseURL }) => {
    for (const lang of ["ru", "ky", "en"] as const) {
      const html = await (await page.request.get(`${baseURL}/${lang}`)).text();
      const app = tr(lang, "common.appName");
      const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/"/g, "&quot;");
      expect(html).toContain(`<title>${tr(lang, "landing.seo.title", { app })}</title>`);
      expect(html).toContain(`<meta name="description" content="${esc(tr(lang, "landing.seo.description"))}"/>`);
      expect(html).toContain(tr(lang, "landing.hero.title")); // the copy is in the HTML, not only after hydration
      expect(html).toMatch(new RegExp(`<link rel="canonical" href="https://[^"]+/${lang}"/>`));
      for (const l of ["ky", "ru", "en", "x-default"]) expect(html, `${lang}: hreflang ${l}`).toContain(`hrefLang="${l}"`);
      expect(html).toMatch(new RegExp(`<meta property="og:image" content="https://[^"]+/og/landing-${lang}.png"/>`));
      expect(html).toContain('"@type":"Organization"');
      expect(html).not.toMatch(/AggregateRating|"Review"/);
      const og = await page.request.get(`${baseURL}/og/landing-${lang}.png`);
      expect(og.status()).toBe(200);
      expect((await og.body()).length).toBeLessThanOrEqual(120_000);
    }
    const sitemap = await (await page.request.get(`${baseURL}/sitemap.xml`)).text();
    for (const p of ["/ru", "/ky/about", "/en/policies/privacy"]) expect(sitemap).toContain(`${p}</loc>`);
    expect(sitemap).not.toContain("/courses");
    const robots = await (await page.request.get(`${baseURL}/robots.txt`)).text();
    expect(robots).toContain("Disallow: /ru/courses");
    expect(robots).toContain("Sitemap: ");
    expect(robots).not.toContain("Disallow: /ru/policies");
  });

  test("signed in: my courses and the name in the header, one continue button in the hero", async ({ page }) => {
    const user = seed().students["flow-ru"];
    await signIn(page, user);
    await page.setViewportSize({ width: 375, height: 812 });
    await page.goto(`/${L}`);
    await expect(header(page).getByRole("link", { name: t("landing.myCourses") })).toHaveAttribute("href", `/${L}/courses`);
    await expect(header(page)).toContainText(user.name);
    await expect(header(page).getByRole("link", { name: t("common.login"), exact: true })).toHaveCount(0);
    await expect(header(page).getByRole("link", { name: t("common.register"), exact: true })).toHaveCount(0);
    await expect(hero(page).getByRole("link")).toHaveCount(1);
    await expect(hero(page).getByRole("link", { name: t("landing.hero.continue") })).toHaveAttribute("href", `/${L}/home`);
    await expect(page.getByRole("main").getByRole("link", { name: t("landing.final.button") })).toHaveCount(0);
    await noHorizontalScroll(page, "signed in at 375");
  });

  test("look: ru and ky shots at 375, 1440 and 1920 (fold and full page)", async ({ browser }) => {
    test.skip(!OUT, "set LANDING_SHOTS=<dir>");
    test.setTimeout(240_000);
    fs.mkdirSync(OUT, { recursive: true });
    for (const lang of ["ru", "ky"] as const) {
      for (const width of WIDTHS) {
        const height = width === 375 ? 812 : width === 1440 ? 900 : 1080;
        const ctx = await browser.newContext({ viewport: { width, height }, locale: "ru-RU", timezoneId: "UTC", colorScheme: "light" });
        const page = await ctx.newPage();
        await page.goto(`/${lang}`);
        await loadLazy(page);
        await settle(page);
        await page.screenshot({ path: path.join(OUT, `landing-${lang}-${width}-fold.png`), animations: "disabled", caret: "hide" });
        await page.screenshot({ path: path.join(OUT, `landing-${lang}-${width}.png`), fullPage: true, animations: "disabled", caret: "hide" });
        await ctx.close();
      }
    }
  });
});
