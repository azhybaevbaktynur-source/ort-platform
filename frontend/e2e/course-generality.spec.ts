import fs from "node:fs";
import path from "node:path";
import { expect, test, type Browser, type Page } from "@playwright/test";
import { api, expectNoRawKeys, seed, settle, signIn, tr, type SeedUser } from "./helpers";

/**
 * G0 «stop the leak» (docs/phases/COURSE_GENERALITY_AUDIT.md §5, §6) in ru. An approved teacher builds a general course
 * through the API: modules whose titles start with ORT subject words («Математика: разминка», «Чтение задач»), a page
 * lesson, a quiz whose questions use the teacher's own section «Органика». A module subject is refused (422
 * `subject_not_available`). The student answers wrong; at 375 and 1440 px: the Уроки plan has no subject chips and the
 * outline no subject; Повторение → Ошибки shows the pill «Органика» (never `sections.Органика`); Аналитика shows no raw
 * key. With UX_SCREENS_DIR set the screens are saved there.
 */
const OUT = process.env.UX_SCREENS_DIR ? path.resolve(process.env.UX_SCREENS_DIR) : null;
const SIZES = [[375, 812], [1440, 900]] as const;
const t = (key: string, vars: Record<string, string | number> = {}) => tr("ru", key, vars);
const COURSE = "Органическая химия E2E";
const SECTION = "Органика";

type Started = { id: string; items: { position: number; qv: string; choice_order?: string[] | null }[] };

const question = (n: number) => ({
  type: "single_choice", language: "ru", stem: `Сколько атомов углерода в молекуле ${n}?`, section: SECTION, topic: "Алканы",
  data: { choices: [{ id: "A", text: `${n}` }, { id: "B", text: `${n + 1}` }, { id: "C", text: `${n + 2}` }], correct: "A" },
});

async function shot(page: Page, name: string) {
  if (OUT) await page.screenshot({ path: path.join(OUT, `${name}.jpg`), type: "jpeg", quality: 70, fullPage: true, animations: "disabled" });
}

async function noSideScroll(page: Page, name: string) {
  const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(over, `${name} scrolls sideways`).toBeLessThanOrEqual(0);
}

async function noRawSectionKey(page: Page) {
  expect(await page.evaluate(() => document.body.innerText.includes("sections.")), "a raw sections.* label").toBe(false);
}

async function sizes(browser: Browser, user: SeedUser, check: (page: Page, w: number) => Promise<void>) {
  for (const [w, h] of SIZES) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, locale: "ru-RU", timezoneId: "UTC", colorScheme: "light" });
    const page = await ctx.newPage();
    await signIn(page, user);
    await check(page, w);
    await ctx.close();
  }
}

test.describe("a general course: no ORT subjects, own section labels (ru)", () => {
  test("plan without subject chips, «Органика» in mistakes, no raw keys, subject write refused", async ({ browser }) => {
    test.setTimeout(240_000);
    if (OUT) fs.mkdirSync(OUT, { recursive: true });
    const { teacher, student } = seed().lesson_video;

    // ---- the teacher's course
    const c = await api(teacher, "POST", "/courses", { title: { ru: COURSE }, languages: ["ru"], default_language: "ru" });
    const cid = c.id as string;
    await api(teacher, "POST", `/courses/${cid}/publish`, {});
    await api(student, "POST", "/courses/join", { code: c.join_code });
    const m1 = (await api(teacher, "POST", `/courses/${cid}/modules`, { title: { ru: "Математика: разминка" }, published: true })).id as string;
    const m2 = (await api(teacher, "POST", `/courses/${cid}/modules`, { title: { ru: "Чтение задач" }, published: true })).id as string;
    const refused = await fetch(`${seed().api}/api/v1/courses/${cid}/modules/${m1}`, {
      method: "PATCH", headers: { Authorization: `Bearer ${teacher.token}`, "Content-Type": "application/json" },
      body: JSON.stringify({ subject: "math" }),
    });
    expect(refused.status).toBe(422);
    expect((await refused.json()).error.code).toBe("subject_not_available");
    const pg = await api(teacher, "POST", `/courses/${cid}/pages`, { title: "Алканы", language: "ru", body_md: "Предельные углеводороды.", published: true });
    await api(teacher, "POST", `/courses/${cid}/modules/${m2}/items`, { kind: "page", page_id: pg.id, published: true, duration_s: 600 });
    const quiz = await api(teacher, "POST", `/courses/${cid}/modules/${m1}/quiz`, { kind: "quiz", title: { ru: "Алканы: тест" }, quiz: { languages: ["ru"] } });
    const bank = await api(teacher, "POST", `/courses/${cid}/banks`, { title: "Банк химии", default_language: "ru" });
    const ids: string[] = [];
    for (let n = 1; n <= 3; n += 1) ids.push((await api(teacher, "POST", `/courses/${cid}/banks/${bank.id}/questions`, question(n))).id);
    const base = `/courses/${cid}/assessments/${quiz.assessment_id}`;
    const sec = await api(teacher, "POST", `${base}/sections`, { title: { ru: "Часть 1" } });
    await api(teacher, "POST", `${base}/sections/${sec.id}/items/bulk`, { question_ids: ids });
    const draft = await api(teacher, "GET", base);
    await api(teacher, "PATCH", base, { draft_rev: draft.draft_rev, results_policy: "after_submit", show_correct_answers: true });
    await api(teacher, "POST", `${base}/publish`, {});

    // ---- the student answers every question wrong
    const st = (await api(student, "POST", `${base}/attempts`, { language: "ru" })) as Started;
    let ts = 1000;
    const answers = st.items.map((it) => ({ position: it.position, response: { choice_id: "B" }, flagged: false, client_ts: (ts += 1) }));
    await api(student, "PUT", `/attempts/${st.id}/answers`, { answers });
    await api(student, "POST", `/attempts/${st.id}/submit`, {});

    // ---- the server: no subject anywhere in the student outline (no title guess)
    const outline = await api(student, "GET", `/courses/${cid}/modules`);
    expect(outline.modules.map((m: { subject: string | null }) => m.subject)).toEqual([null, null]);

    await sizes(browser, student, async (page, w) => {
      await page.goto(`/ru/courses/${cid}/lessons`);
      await settle(page);
      await expect(page.getByText("Математика: разминка").first()).toBeVisible();
      await expect(page.getByRole("group", { name: t("modules.plan.chipsLabel") })).toHaveCount(0);
      // G1: module rows carry their number instead of a neutral subject mark
      await expect(page.locator("[data-module-number]").first()).toHaveText("1");
      await expectNoRawKeys(page);
      await noSideScroll(page, `lessons ${w}`);
      await shot(page, `g0-lessons-${w}`);

      await page.goto(`/ru/courses/${cid}/saved?tab=mistakes`);
      await settle(page);
      await expect(page.getByText(SECTION, { exact: true }).first()).toBeVisible();
      await noRawSectionKey(page);
      await expectNoRawKeys(page);
      await noSideScroll(page, `mistakes ${w}`);
      await shot(page, `g0-mistakes-${w}`);

      await page.goto(`/ru/courses/${cid}/analytics`);
      await settle(page);
      await noRawSectionKey(page);
      await expectNoRawKeys(page);
      await noSideScroll(page, `analytics ${w}`);
      await shot(page, `g0-analytics-${w}`);
    });
  });
});
