import fs from "node:fs";
import path from "node:path";
import { expect, test, type Browser, type Page } from "@playwright/test";
import { api, E2E_DIR, seed, settle, signIn, tr, VIEWPORTS, type Lang, type SeedUser } from "./helpers";

/**
 * Exam space E4 (docs/designs/exam-space.md B.1 «Sidebar and hub», «Catalog»; owner answer Q6), at 1440 and 375 px;
 * one course per exam (docs/designs/one-course-per-exam.md): the lessons live in the exam course itself, no flag:
 * - the hub `/home`: «Продолжить» names the exam's «Далее» (the first lesson); «Мои экзамены» with one card for the exam
 *   (its «Далее» line left out, «Уроки: 0 из 3»); the card's «Открыть» leads to «Сегодня»; the sidebar (1440) has the exam;
 * - the catalog: one entry for the exam carrying its lessons («3 урока»), and its landing.
 *
 * The exam is made here and deleted afterwards. Screens (ru: the hub with the sidebar, the catalog family view, the
 * exam's catalog card, at 375, 1440, 1920) into $EXAM_HUB_SHOTS when set.
 */

const L: Lang = "ru";
const t = (key: string, vars: Record<string, string | number> = {}) => tr(L, key, vars);
const SHOTS = process.env.EXAM_HUB_SHOTS;
const rand = () => Math.random().toString(36).slice(2, 8);

const EXAM = `ОРТ Хаб E2E ${rand()}`;
const LESSONS = ["Синонимы в парах", "Типы связей", "Главная мысль"];

let examId = "";
const made: string[] = [];

async function emailCode(email: string): Promise<string> {
  const end = Date.now() + 30_000;
  while (Date.now() < end) {
    const log = fs.readFileSync(path.join(E2E_DIR, "backend.log"), "utf-8");
    const blocks = log.split("[EMAIL console] To: ").filter((b) => b.startsWith(`${email} `));
    const m = blocks[blocks.length - 1]?.match(/\b(\d{6})\b/);
    if (m) return m[1];
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error(`no code for ${email}`);
}

/** A verified student account through the API. */
async function registerApi(email: string, name: string): Promise<SeedUser> {
  const base = `${seed().api.replace(/\/+$/, "")}/api/v1`;
  const json = async (r: Response) => { const text = await r.text(); expect(r.ok, text.slice(0, 300)).toBe(true); return text ? JSON.parse(text) : null; };
  const policies = await json(await fetch(`${base}/privacy/policies/current`));
  const ids = (policies as { id: string; kind: string }[]).filter((p) => p.kind !== "guardian_consent").map((p) => p.id);
  const password = `e2e-${rand()}-${rand()}`;
  await json(await fetch(`${base}/auth/register`, { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password, displayName: name, lang: "ru", ageBand: "18_plus", policyVersionIds: ids }) }));
  const out = await json(await fetch(`${base}/auth/verify-email`, { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password, code: await emailCode(email) }) }));
  const user = { email, name, token: out.access_token } as SeedUser;
  user.profile = await api(user, "GET", "/auth/me");
  return user;
}

async function open(browser: Browser, user: SeedUser, viewport: { width: number; height: number }): Promise<Page> {
  const ctx = await browser.newContext({ viewport, locale: "ru-RU", timezoneId: "UTC", colorScheme: "light" });
  const page = await ctx.newPage();
  await signIn(page, user);
  return page;
}

async function noSideScroll(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), "side scroll").toBeLessThanOrEqual(0);
}

async function shot(page: Page, name: string, widths: number[]) {
  if (!SHOTS) return;
  fs.mkdirSync(SHOTS, { recursive: true });
  for (const width of widths) {
    await page.setViewportSize({ width, height: width < 640 ? 812 : 900 });
    await settle(page);
    await page.waitForTimeout(300);
    await noSideScroll(page);
    await page.screenshot({ path: path.join(SHOTS, `${name}-${width}-${L}.png`), fullPage: true, animations: "disabled", caret: "hide" });
  }
}

const examNav = (page: Page) => page.getByRole("navigation", { name: t("exam.tabs.label") });
const hubCard = (page: Page, title: string) => page.getByRole("listitem").filter({ has: page.getByRole("heading", { name: title }) });

test.describe.configure({ mode: "serial" });

test.beforeAll(async () => {
  const s = seed();
  const admin = s.admin;
  const ort = await api(admin, "GET", `/courses/${s.course_id}`);
  const exam = await api(admin, "POST", "/courses", {
    title: { ru: EXAM }, description: { ru: "Подготовка к экзамену: уроки и пробные тесты." }, languages: ["ru"],
    default_language: "ru", organization_id: ort.organization_id, template_key: "ort",
  });
  examId = exam.id;
  made.push(examId);
  await api(admin, "POST", `/courses/${examId}/publish`);
  await api(admin, "PATCH", `/courses/${examId}`, { enrollment_mode: "open", visibility: "catalog", exam_family: "ort" });
  // one course per exam: the lessons live in the exam course itself
  const mod = (await api(admin, "POST", `/courses/${examId}/modules`, { title: { ru: "Аналогии E2E" }, published: true, subject: "analogies" })).id as string;
  for (const title of LESSONS) {
    const pg = await api(admin, "POST", `/courses/${examId}/pages`, { title, language: "ru", body_md: `Текст урока: ${title}.`, published: true });
    const item = await api(admin, "POST", `/courses/${examId}/modules/${mod}/items`, { kind: "page", page_id: pg.id, published: true, duration_s: 600 });
    await api(admin, "PUT", `/courses/${examId}/modules/${mod}/items/${item.id}/requirement`, { type: "mark_done" });
  }
});

test.afterAll(async () => {
  for (const id of made) await api(seed().admin, "DELETE", `/courses/${id}`, undefined, [200, 204, 404]);
});

for (const vp of [VIEWPORTS.desktop, VIEWPORTS.phone]) {
  test(`at ${vp.width}: hub card per exam → Сегодня, one catalog entry with counts`, async ({ browser }) => {
    test.setTimeout(180_000);
    const student = await registerApi(`e2e-exam-hub-${vp.width}-${rand()}@example.com`, "Хаб Включён");
    await api(student, "POST", `/courses/${examId}/join`, {});
    const page = await open(browser, student, vp);
    const wide = vp.width >= 1024;

    // the hub: «Мои курсы» with the exam's card (redesign slice 5: one section)
    await page.goto(`/${L}/home`);
    await expect(page.getByRole("heading", { level: 2, name: t("home.hub.coursesTitle") })).toBeVisible();
    const card = hubCard(page, EXAM);
    await expect(card).toHaveCount(1);
    // the hero names the same step: the card's «Далее» line is left out; progress reads «Пройдено 0% · 0 из 3 уроков»
    await expect(card).not.toContainText(t("home.hub.exams.next", { title: LESSONS[0] }));
    await expect(card).toContainText(t("home.hub.card.passed", { percent: 0, done: 0, count: LESSONS.length }));
    await expect(page.getByRole("link", { name: t("home.hub.addCourse") })).toBeVisible();
    await expect(page.locator("section[aria-labelledby^='group-']")).toHaveCount(0); // no other course
    // one module: no module strip on the card
    // «Продолжить» is the exam's «Далее» (the page's one primary button), not the exam's Обзор
    const cont = page.getByRole("region", { name: t("home.hub.continue") });
    await expect(cont).toContainText(LESSONS[0]);
    await expect(cont.getByRole("link", { name: t("home.hub.step.continue_lesson") })).toHaveCount(1);
    // slice 5: the strip of the module's lessons (3 squares, the first ringed) and «0 из 3 уроков модуля»
    await expect(card.getByTestId("home-module-strip")).toHaveCount(0);
    await expect(cont.getByTestId("continue-strip").locator("span")).toHaveCount(LESSONS.length);
    await expect(cont).toContainText(t("home.hub.moduleLessons", { done: 0, count: LESSONS.length }));
    // redesign slice 3: no sidebar rows; the exam is a card of the hub (the top bar holds no course rows)
    await expect(page.getByRole("navigation", { name: t("student.nav.label") }).getByRole("link", { name: EXAM })).toHaveCount(0);
    await expect(page.locator("#exams").getByText(EXAM).first()).toBeVisible();
    await noSideScroll(page);
    await shot(page, "hub", wide ? [1440, 1920] : [375]);
    if (!wide) await page.setViewportSize(vp);

    // the card's «Открыть» → «Сегодня»
    await card.getByRole("link", { name: t("home.hub.step.open") }).click();
    await page.waitForURL(new RegExp(`/${L}/courses/${examId}$`));
    await expect(examNav(page).getByRole("link", { name: t("exam.tabs.today"), exact: true })).toHaveAttribute("aria-current", "page");

    // the catalog: one entry for the exam with its lessons
    await page.goto(`/${L}/courses/catalog?exam=ort`);
    const entry = page.getByRole("listitem").filter({ has: page.getByRole("heading", { name: EXAM }) });
    await expect(entry).toHaveCount(1);
    await expect(entry).toContainText(t("courses.card.lessons_few", { count: LESSONS.length }));
    await noSideScroll(page);
    await shot(page, "catalog", wide ? [1440, 1920] : [375]);
    if (!wide) await page.setViewportSize(vp);
    // the exam's own catalog card (its landing) carries the counts too
    await page.goto(`/${L}/courses/catalog/${examId}`);
    await expect(page.getByRole("heading", { level: 1, name: EXAM })).toBeVisible();
    await noSideScroll(page);
    await shot(page, "exam-card", wide ? [1440, 1920] : [375]);
    if (!wide) await page.setViewportSize(vp);

    await page.context().close();
  });
}
