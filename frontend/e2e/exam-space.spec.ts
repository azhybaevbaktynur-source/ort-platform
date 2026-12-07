import fs from "node:fs";
import path from "node:path";
import { expect, test, type Browser, type Page } from "@playwright/test";
import { api, E2E_DIR, seed, settle, tr, VIEWPORTS, type Lang, type SeedUser } from "./helpers";

/**
 * Exam space E2 (docs/phases/EXAM_SPACE_DESIGN.md B.1-B.3, C.4; owner answers Q3, Q5, Q7, Q10): the journey of a new
 * student with the flag on (the platform admin's allow-list, `PUT /admin/features/exam-space`), at 1440 and 375 px:
 * sign-up → catalog → the exam's landing → «Записаться» → «Сегодня» (the exam frame with four tabs, «Далее» naming the
 * first lesson, the empty mock card, the parts strip in the server's order, the forecast hint) → «Путь» (the lesson
 * course's plan, its block `#c-{lc}`) → the first lesson inside the exam frame with «Путь» current → back to «Путь».
 * The sidebar shows «Мои экзамены» above «Мои курсы», without the lesson course. Old addresses redirect: the exam's
 * `/lessons` → `/path`, the lesson course's Обзор and `/lessons` → `/courses/{exam}/path#c-{lc}` (query kept).
 *
 * Flag off (a student who joined the same exam, not on the list): today's course frame («Обзор» tab, no exam tabs),
 * `/path` leads to the old Уроки, the space and path reads answer 404.
 *
 * The exam (a platform ORT-template course) and its lesson course are made here and deleted afterwards; the allow-list
 * is emptied, so every other spec sees the seed's data with the flag off. Screens (ru: Сегодня and Путь at 375, 1440,
 * 1920; ky: Сегодня at 375) into $EXAM_SPACE_SHOTS when set.
 */

const L: Lang = "ru";
const t = (key: string, vars: Record<string, string | number> = {}) => tr(L, key, vars);
const SHOTS = process.env.EXAM_SPACE_SHOTS;
const PASSWORD = `e2e-${Math.random().toString(36).slice(2)}-pass`;
const rand = () => Math.random().toString(36).slice(2, 8);

const EXAM = `ОРТ Пространство E2E ${rand()}`;
const LC = "Подготовка: пространство E2E";
const STAGE = "Основа E2E";
const MOD_A = "Аналогии: связи E2E";
const MOD_B = "Чтение: главная мысль E2E";
const LESSON_1 = "Синонимы и антонимы в парах";
const LESSON_2 = "Пять типов связей";
const LESSON_3 = "Главная мысль текста";

let examId = "";
let lcId = "";
const made: string[] = [];
const listed: string[] = [];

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

async function fresh(browser: Browser, viewport: { width: number; height: number }): Promise<Page> {
  const ctx = await browser.newContext({ viewport, locale: "ru-RU", timezoneId: "UTC", colorScheme: "light" });
  return ctx.newPage();
}

/** The sign-up form as a student of 18+ (fake name), up to the verified account (lands in the catalog). */
async function signUp(page: Page, email: string) {
  await page.goto(`/${L}/register`);
  await page.getByRole("button", { name: t("privacy.age.18_plus") }).click();
  await page.getByLabel(t("auth.displayName")).fill("Айдана Пробная");
  await page.getByLabel(t("auth.email")).fill(email);
  await page.getByLabel(t("auth.password")).fill(PASSWORD);
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: t("auth.signUpButton") }).click();
  await expect(page.getByRole("heading", { name: t("auth.verify.title") })).toBeVisible();
  await page.getByLabel(t("auth.verify.codeLabel")).fill(await emailCode(email));
  await page.getByRole("button", { name: t("auth.verify.button") }).click();
  await page.waitForURL(new RegExp(`/${L}/courses/catalog`));
}

/** A verified account through the API (the flag-off student). */
async function registerApi(email: string, name: string): Promise<SeedUser> {
  const base = `${seed().api.replace(/\/+$/, "")}/api/v1`;
  const json = async (r: Response) => { const text = await r.text(); expect(r.ok, text.slice(0, 300)).toBe(true); return text ? JSON.parse(text) : null; };
  const policies = await json(await fetch(`${base}/privacy/policies/current`));
  const ids = (policies as { id: string; kind: string }[]).filter((p) => p.kind === "privacy" || p.kind === "terms").map((p) => p.id);
  const password = `e2e-${rand()}-${rand()}`;
  await json(await fetch(`${base}/auth/register`, { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password, displayName: name, lang: "ru", ageBand: "18_plus", policyVersionIds: ids }) }));
  const out = await json(await fetch(`${base}/auth/verify-email`, { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password, code: await emailCode(email) }) }));
  const user = { email, name, token: out.access_token } as SeedUser;
  user.profile = await api(user, "GET", "/auth/me");
  return user;
}

/** The signed-in page's own token (from the device storage) as a SeedUser for the API helper. */
async function pageUser(page: Page): Promise<SeedUser> {
  const token = await page.evaluate(() => localStorage.getItem("ort_token") ?? "");
  const user = { email: "", name: "", token } as SeedUser;
  user.profile = await api(user, "GET", "/auth/me");
  return user;
}

async function allow(ids: string[]) {
  await api(seed().admin, "PUT", "/admin/features/exam-space", { user_ids: ids });
}

async function noSideScroll(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), "side scroll").toBeLessThanOrEqual(0);
}

const examNav = (page: Page) => page.getByRole("navigation", { name: t("exam.tabs.label") });
const tab = (page: Page, key: string) => examNav(page).getByRole("link", { name: t(`exam.tabs.${key}`), exact: true });

async function shot(page: Page, name: string, widths: number[], lang: Lang = L) {
  if (!SHOTS) return;
  fs.mkdirSync(SHOTS, { recursive: true });
  for (const width of widths) {
    await page.setViewportSize({ width, height: width < 640 ? 812 : 900 });
    await settle(page);
    await page.waitForTimeout(300);
    await noSideScroll(page);
    await page.screenshot({ path: path.join(SHOTS, `${name}-${width}-${lang}.png`), fullPage: true, animations: "disabled", caret: "hide" });
  }
}

test.describe.configure({ mode: "serial" });

test.beforeAll(async () => {
  const s = seed();
  const admin = s.admin;
  const ort = await api(admin, "GET", `/courses/${s.course_id}`);
  const exam = await api(admin, "POST", "/courses", {
    title: { ru: EXAM }, description: { ru: "Подготовка к экзамену: уроки, проверки и пробные тесты." }, languages: ["ru"],
    default_language: "ru", organization_id: ort.organization_id, template_key: "ort",
  });
  examId = exam.id;
  made.push(examId);
  await api(admin, "POST", `/courses/${examId}/publish`);
  await api(admin, "PATCH", `/courses/${examId}`, { enrollment_mode: "open", visibility: "catalog", exam_family: "ort" });

  const lc = await api(admin, "POST", "/courses", {
    title: { ru: LC }, languages: ["ru"], default_language: "ru", organization_id: ort.organization_id,
  });
  lcId = lc.id;
  made.unshift(lcId); // the lesson course goes first (it points to the exam)
  // G0/G1: linked first, so the course has the exam's profile (module subjects are refused in a course without one)
  await api(admin, "PATCH", `/courses/${lcId}`, { exam_course_id: examId });
  const stage = await api(admin, "POST", `/courses/${lcId}/stages`, { title: { ru: STAGE } });
  const mod = async (title: string, subject: string) =>
    (await api(admin, "POST", `/courses/${lcId}/modules`, { title: { ru: title }, published: true, subject, stage_id: stage.id })).id as string;
  const lesson = async (m: string, title: string, minutes: number) => {
    const pg = await api(admin, "POST", `/courses/${lcId}/pages`, { title, language: "ru", body_md: `Текст урока: ${title}.`, published: true });
    await api(admin, "POST", `/courses/${lcId}/modules/${m}/items`, { kind: "page", page_id: pg.id, published: true, duration_s: minutes * 60 });
  };
  const a = await mod(MOD_A, "analogies");
  await lesson(a, LESSON_1, 10);
  await lesson(a, LESSON_2, 12);
  const b = await mod(MOD_B, "reading");
  await lesson(b, LESSON_3, 9);
  await api(admin, "POST", `/courses/${lcId}/publish`);
  await api(admin, "PATCH", `/courses/${lcId}`, { enrollment_mode: "open", visibility: "catalog" });
});

test.afterAll(async () => {
  await allow([]);
  for (const id of made) await api(seed().admin, "DELETE", `/courses/${id}`, undefined, [200, 204, 404]);
});

for (const vp of [VIEWPORTS.desktop, VIEWPORTS.phone]) {
  test(`journey with the flag on at ${vp.width}: sign-up → catalog → exam → Сегодня → Путь → lesson → back`, async ({ browser }) => {
    test.setTimeout(240_000);
    const page = await fresh(browser, vp);
    await signUp(page, `e2e-exam-space-${vp.width}-${rand()}@example.com`);
    const me = await pageUser(page);
    listed.push(me.profile.id);
    await allow(listed);

    // catalog → the exam's landing → «Записаться» → the exam (the join reads the bootstrap again: the flag is on)
    await page.goto(`/${L}/courses/catalog/${examId}`);
    await page.getByRole("button", { name: t("catalog.join"), exact: true }).click();
    await page.waitForURL(new RegExp(`/${L}/courses/${examId}$`));

    // «Сегодня»: the exam frame, four tabs, Сегодня current, the «Далее» card names the first lesson
    await expect(examNav(page)).toBeVisible();
    await expect(examNav(page).getByRole("link")).toHaveText([t("exam.tabs.today"), t("exam.tabs.path"), t("exam.tabs.tests"), t("exam.tabs.progress")]);
    await expect(tab(page, "today")).toHaveAttribute("aria-current", "page");
    await expect(page.getByRole("navigation", { name: t("course.tabs.label") })).toHaveCount(0); // no CourseFrame
    await expect(page.getByRole("heading", { level: 1, name: t("exam.tabs.today") })).toBeAttached();
    const next = page.getByRole("region", { name: LESSON_1 });
    await expect(next).toBeVisible();
    await expect(next.getByRole("link", { name: t("exam.next.action.lesson") })).toHaveCount(1); // one primary button
    await expect(page.getByText(t("exam.mock.empty"))).toBeVisible(); // no mock published: no button
    await expect(page.getByRole("region", { name: t("exam.mock.title") }).getByRole("link")).toHaveCount(0);
    await expect(page.getByText(t("exam.forecast.none"))).toBeVisible();
    const parts = page.getByRole("region", { name: t("exam.strip.title") }).getByRole("listitem");
    await expect(parts).toHaveCount(5);
    await expect(parts.first()).toContainText(t("exam.parts.math_1"));
    await expect(parts.first()).toContainText(t("exam.strip.noAnswers"));
    if (vp.width >= 1024) {
      const side = page.getByRole("navigation", { name: t("student.nav.label") });
      await expect(side.getByText(t("student.nav.myExams"), { exact: true })).toBeVisible();
      await expect(side.getByRole("link", { name: EXAM })).toHaveAttribute("aria-current", "page");
      await expect(side.getByRole("link", { name: LC })).toHaveCount(0); // the lesson course lives in Путь
    }
    await noSideScroll(page);
    await shot(page, "today", vp.width >= 1024 ? [1440, 1920] : [375]);

    // «Путь»: the lesson course's plan in its block
    await tab(page, "path").click();
    await page.waitForURL(new RegExp(`/${L}/courses/${examId}/path$`));
    await expect(tab(page, "path")).toHaveAttribute("aria-current", "page");
    await expect(page.locator(`#c-${lcId}`)).toBeVisible();
    await expect(page.getByText(STAGE)).toBeVisible();
    await noSideScroll(page);
    await shot(page, "path", vp.width >= 1024 ? [1440, 1920] : [375]);
    if (vp.width < 1024) await page.setViewportSize(vp);

    // the first lesson opens inside the exam frame with Путь current, then back
    await page.locator(`#c-${lcId}`).getByRole("link", { name: new RegExp(LESSON_1) }).click();
    await page.waitForURL(new RegExp(`/${L}/courses/${lcId}/modules/[^/]+/items/[^/]+`));
    await expect(examNav(page)).toBeVisible();
    await expect(tab(page, "path")).toHaveAttribute("aria-current", "page");
    await expect(page.getByRole("heading", { level: 1, name: LESSON_1 })).toBeVisible();
    await noSideScroll(page);
    await page.goBack();
    await page.waitForURL(new RegExp(`/${L}/courses/${examId}/path`));
    await expect(page.locator(`#c-${lcId}`)).toBeVisible();

    // old addresses (query kept)
    await page.goto(`/${L}/courses/${examId}/lessons?x=1`);
    await page.waitForURL(new RegExp(`/${L}/courses/${examId}/path\\?x=1$`));
    await page.goto(`/${L}/courses/${lcId}?y=2`);
    await page.waitForURL(new RegExp(`/${L}/courses/${examId}/path\\?y=2#c-${lcId}$`));
    await page.goto(`/${L}/courses/${lcId}/lessons`);
    await page.waitForURL(new RegExp(`/${L}/courses/${examId}/path#c-${lcId}$`));

    if (vp.width < 1024 && SHOTS) {
      await page.goto(`/ky/courses/${examId}`);
      await expect(page.getByRole("navigation", { name: tr("ky", "exam.tabs.label") })
        .getByRole("link", { name: tr("ky", "exam.tabs.today"), exact: true })).toHaveAttribute("aria-current", "page");
      await shot(page, "today", [375], "ky");
    }
    await page.context().close();
  });
}

test("flag off: today's course frame, no exam tabs, /path → Уроки, the reads answer 404", async ({ browser }) => {
  test.setTimeout(180_000);
  const student = await registerApi(`e2e-exam-space-off-${rand()}@example.com`, "Флаг Выключен");
  await api(student, "POST", `/courses/${examId}/join`, {});
  await api(student, "GET", `/courses/${examId}/space`, undefined, [404]);
  await api(student, "GET", `/courses/${examId}/path`, undefined, [404]);
  const page = await fresh(browser, VIEWPORTS.desktop);
  await page.addInitScript((token) => { try { localStorage.setItem("ort_token", token); } catch { /* none */ } }, student.token);
  await page.goto(`/${L}/courses/${examId}`);
  const courseNav = page.getByRole("navigation", { name: t("course.tabs.label") });
  await expect(courseNav.getByRole("link", { name: t("course.tabs.overview"), exact: true })).toHaveAttribute("aria-current", "page");
  await expect(examNav(page)).toHaveCount(0);
  const side = page.getByRole("navigation", { name: t("student.nav.label") });
  await expect(side.getByText(t("student.nav.myExams"), { exact: true })).toHaveCount(0);
  await page.goto(`/${L}/courses/${examId}/path`);
  await page.waitForURL(new RegExp(`/${L}/courses/${examId}/lessons$`));
  await expect(examNav(page)).toHaveCount(0);
  await page.context().close();
});
