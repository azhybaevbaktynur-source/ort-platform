import fs from "node:fs";
import path from "node:path";
import { expect, test, type Browser, type Page } from "@playwright/test";
import { api, seed, signIn, tr, type SeedUser } from "./helpers";

/**
 * G2 «topics in the DB» (docs/phases/COURSE_GENERALITY_AUDIT.md §4.5–4.6) in ru. The platform admin imports a synthetic
 * topic list (`POST /admin/taxonomy/ort/topics/import`; the approved ORT list never lives in this repo). In the ORT course
 * (Структура tab) the module settings dialog shows «Темы» grouped by the exam's parts; picking one and saving stores `topic_ids`. A
 * general teacher course shows no topic field (and no subject select). 375 and 1440 px, no sideways scroll. With
 * UX_SCREENS_DIR set the dialogs are saved there.
 */
const OUT = process.env.UX_SCREENS_DIR ? path.resolve(process.env.UX_SCREENS_DIR) : null;
const SIZES = [[375, 812], [1440, 900]] as const;
const t = (key: string, vars: Record<string, string | number> = {}) => tr("ru", key, vars);
const LIST = {
  profile: "ort",
  parts: {
    math_2: [{ id: "e2e.fractions", title: { ru: "E2E Дроби", ky: "E2E Бөлчөктөр", en: "E2E Fractions" }, aliases: ["E2E дроби и проценты"] }],
    reading: [{ id: "e2e.facts", title: { ru: "E2E Факты в тексте", en: "E2E Facts" } }],
  },
};

const card = (page: Page, title: string) =>
  page.locator('[id^="m-"]').filter({ has: page.getByRole("heading", { name: title, exact: true }) }).first();

async function openSettings(browser: Browser, user: SeedUser, url: string, module: string, w: number, h: number) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, locale: "ru-RU", timezoneId: "UTC", colorScheme: "light" });
  const page = await ctx.newPage();
  await signIn(page, user);
  await page.goto(url);
  await card(page, module).getByRole("button", { name: t("modules.editor.actions") }).first().click();
  await page.getByRole("menuitem", { name: t("modules.editor.editSettings") }).click();
  const dlg = page.getByRole("dialog", { name: t("modules.settings.editTitle") });
  await expect(dlg).toBeVisible();
  return { ctx, page, dlg };
}

async function noSideScroll(page: Page, name: string) {
  const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(over, `${name} scrolls sideways`).toBeLessThanOrEqual(0);
}

test.describe("module topics (ru)", () => {
  test("ORT course: pick a topic and save; a general course has no topic field", async ({ browser }) => {
    test.setTimeout(180_000);
    if (OUT) fs.mkdirSync(OUT, { recursive: true });
    const s = seed();
    const admin = s.admin;
    await api(admin, "POST", "/admin/taxonomy/ort/topics/import", LIST);
    const topics = (await api(admin, "GET", "/taxonomy/ort/topics?limit=100")).items as { id: string; key: string }[];
    const fractions = topics.find((x) => x.key === "e2e.fractions")!.id;

    const cid = s.course_id;
    const title = `Темы E2E ${Date.now()}`;
    const m = await api(admin, "POST", `/courses/${cid}/modules`, { title: { ru: title } });
    // D1: the studio marks a topic `secondary`; saving the dialog keeps that role (a picked topic is primary)
    const facts = topics.find((x) => x.key === "e2e.facts")!.id;
    await api(admin, "PATCH", `/courses/${cid}/modules/${m.id}`, { topics: [{ topic_id: facts, role: "secondary" }] });
    for (const [w, h] of SIZES) {
      const { ctx, page, dlg } = await openSettings(browser, admin, `/ru/courses/${cid}?tab=structure`, title, w, h);
      const field = dlg.getByRole("group", { name: t("modules.moduleSettings.topics") });
      await expect(field).toBeVisible();
      await expect(field.getByRole("checkbox", { name: "E2E Дроби" })).toBeVisible();
      await expect(field).toContainText(t("sections.reading"));
      await noSideScroll(page, `topics dialog ${w}`);
      if (OUT) await page.screenshot({ path: path.join(OUT, `module-topics-ort-${w}.jpg`), type: "jpeg", quality: 70 });
      if (w === 1440) {
        await field.getByRole("checkbox", { name: "E2E Дроби" }).check();
        await expect(field).toContainText(t("modules.moduleSettings.topicsCount", { count: 2, max: 10 }));
        await dlg.getByRole("button", { name: t("lms.common.save") }).click();
        await expect(dlg).toBeHidden();
      }
      await ctx.close();
    }
    const staff = await api(admin, "GET", `/courses/${cid}/modules`);
    const saved = staff.modules.find((x: { id: string }) => x.id === m.id);
    expect(saved.topic_ids).toEqual([fractions, facts]);
    expect(saved.topics).toEqual([{ topic_id: fractions, role: "primary" }, { topic_id: facts, role: "secondary" }]);

    // ---- a general teacher course: neither a subject select nor a topic field
    const teacher = s.lesson_video.teacher;
    const c = await api(teacher, "POST", "/courses", { title: { ru: "Химия без тем E2E" }, languages: ["ru"], default_language: "ru" });
    const gTitle = "Органика: введение";
    await api(teacher, "POST", `/courses/${c.id}/modules`, { title: { ru: gTitle } });
    const { ctx, page, dlg } = await openSettings(browser, teacher, `/ru/courses/${c.id}`, gTitle, 375, 812);
    await expect(dlg.getByRole("group", { name: t("modules.moduleSettings.topics") })).toHaveCount(0);
    await expect(dlg.getByLabel(t("modules.moduleSettings.subject"))).toHaveCount(0);
    if (OUT) await page.screenshot({ path: path.join(OUT, "module-topics-general-375.jpg"), type: "jpeg", quality: 70 });
    await ctx.close();
  });
});
