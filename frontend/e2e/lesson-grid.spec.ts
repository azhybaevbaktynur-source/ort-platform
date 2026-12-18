import fs from "node:fs";
import path from "node:path";
import { expect, test, type Browser, type Page } from "@playwright/test";
import { api, E2E_DIR, seed, settle, signIn, tr, VIEWPORTS, type Lang, type SeedUser } from "./helpers";

/**
 * Redesign S4 (docs/designs/student-khan-layout.md §2.3, §3, §7 Q4, Q5; mockup #course, #lesson): the course menu and
 * the lesson-square grid of an exam's «Уроки», and the course menu on a lesson page.
 *
 * The exam (a platform ORT-template course, made here and deleted afterwards): «Пропорции» (math: four lessons, an
 * attached lesson check on lesson 2, a mark-done requirement on lesson 3, a module review quiz), «Аналогии» (one lesson)
 * and «Pro-модуль» (math, Pro). The student has opened lessons 1–3 and answered the check 2 of 2. Checked:
 * - the square states (Пройден, Проверка на 85%+, Начат, Не начат, the review star, Закрыт), the legend, «Пройдено 33%»;
 * - the tip on hover names the lesson, «проверка» and the state;
 * - «Далее» = Сегодня's lesson (`GET /space` next = `GET /path` next): its module is highlighted in place with the
 *   footer «Урок 3 · …» and «Продолжить урок», its square ringed; nothing reordered (studio order, parts by subject);
 * - one Pro line, right above the locked module; the course menu (desktop inline, phones a sheet); `?subject=` lands on
 *   its part;
 * - the lesson page: the menu on the left with the module's lessons (desktop), «Математика · модуль 1 · урок 3 из 4» on
 *   phones (the number inside the subject, owner 2026-12-18);
 * - no sideways scroll at 375 ru and 360 ky.
 * Screens into $S4_SHOTS when set (Уроки, the menu sheet, a lesson with the menu, the Pro module; 375 / 1440 / 1920 ru,
 * 360 ky).
 */

const L: Lang = "ru";
const t = (key: string, vars: Record<string, string | number> = {}) => tr(L, key, vars);
const SHOTS = process.env.S4_SHOTS;
const rand = () => Math.random().toString(36).slice(2, 8);

const EXAM = `ОРТ Сетка E2E ${rand()}`;
const M1 = "Пропорции E2E";
const M2 = "Аналогии: связи E2E";
const M3 = "Pro-модуль E2E";
const L1 = "Что такое пропорция";
const L2 = "Прямая пропорция";
const L3 = "Обратная пропорция";
const L4 = "Задачи на пропорции";
const L5 = "Пары слов";
const L6 = "Закрытый урок";
const REVIEW = "Обзор: пропорции E2E";

let examId = "";
const ids: Record<string, string> = {};
let student: SeedUser;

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

async function registerApi(email: string, name: string): Promise<SeedUser> {
  const base = `${seed().api.replace(/\/+$/, "")}/api/v1`;
  const json = async (r: Response) => { const text = await r.text(); expect(r.ok, text.slice(0, 300)).toBe(true); return text ? JSON.parse(text) : null; };
  const policies = await json(await fetch(`${base}/privacy/policies/current`));
  const pids = (policies as { id: string; kind: string }[]).filter((p) => p.kind !== "guardian_consent").map((p) => p.id);
  const password = `e2e-${rand()}-${rand()}`;
  await json(await fetch(`${base}/auth/register`, { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password, displayName: name, lang: "ru", ageBand: "18_plus", policyVersionIds: pids }) }));
  const out = await json(await fetch(`${base}/auth/verify-email`, { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password, code: await emailCode(email) }) }));
  const user = { email, name, token: out.access_token } as SeedUser;
  user.profile = await api(user, "GET", "/auth/me");
  return user;
}

async function open(browser: Browser, viewport: { width: number; height: number }): Promise<Page> {
  const ctx = await browser.newContext({ viewport, locale: "ru-RU", timezoneId: "UTC", colorScheme: "light" });
  const page = await ctx.newPage();
  await signIn(page, student);
  return page;
}

async function noSideScroll(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), "side scroll").toBeLessThanOrEqual(0);
}

async function shot(page: Page, name: string, widths: number[], lang: Lang = L, reach?: () => Promise<void>) {
  if (!SHOTS) return;
  fs.mkdirSync(SHOTS, { recursive: true });
  for (const width of widths) {
    await page.setViewportSize({ width, height: width < 640 ? 812 : 900 });
    await settle(page);
    if (reach) await reach();
    await page.waitForTimeout(300);
    await noSideScroll(page);
    await page.screenshot({ path: path.join(SHOTS, `${name}-${width}-${lang}.png`), fullPage: !reach, animations: "disabled", caret: "hide" });
  }
}

const square = (page: Page, itemId: string) => page.locator(`#c-${examId} a[data-square][href$="/items/${itemId}"]`);

test.describe.configure({ mode: "serial" });

test.beforeAll(async () => {
  test.setTimeout(180_000);
  const s = seed();
  const admin = s.admin;
  const ort = await api(admin, "GET", `/courses/${s.course_id}`);
  const exam = await api(admin, "POST", "/courses", {
    title: { ru: EXAM }, languages: ["ru"], default_language: "ru", organization_id: ort.organization_id, template_key: "ort",
  });
  examId = exam.id;
  await api(admin, "POST", `/courses/${examId}/publish`);
  await api(admin, "PATCH", `/courses/${examId}`, { enrollment_mode: "open", visibility: "catalog", exam_family: "ort" });
  const mod = async (title: string, subject: string, extra: Record<string, unknown> = {}) =>
    (await api(admin, "POST", `/courses/${examId}/modules`, { title: { ru: title }, published: true, subject, ...extra })).id as string;
  const lesson = async (m: string, title: string, minutes: number) => {
    const pg = await api(admin, "POST", `/courses/${examId}/pages`, { title, language: "ru", body_md: `Текст урока: ${title}.`, published: true });
    return (await api(admin, "POST", `/courses/${examId}/modules/${m}/items`, { kind: "page", page_id: pg.id, published: true, duration_s: minutes * 60 })).id as string;
  };
  const bank = await api(admin, "POST", `/courses/${examId}/banks`, { title: "Банк сетки E2E", default_language: "ru" });
  const questions = async (n: number) => {
    const out: string[] = [];
    for (let k = 1; k <= n; k += 1) {
      out.push((await api(admin, "POST", `/courses/${examId}/banks/${bank.id}/questions`, {
        type: "single_choice", language: "ru", stem: `Найдите x: ${k} : x = 1 : 2`, section: "math_2",
        data: { choices: [{ id: "A", text: String(2 * k) }, { id: "B", text: String(2 * k + 1) }], correct: "A" },
      })).id);
    }
    return out;
  };
  const quiz = async (m: string, title: string, placement: "lesson" | "tests", n: number) => {
    const q = await api(admin, "POST", `/courses/${examId}/modules/${m}/quiz`, { kind: "quiz", title: { ru: title }, quiz: { languages: ["ru"], placement } });
    const qbase = `/courses/${examId}/assessments/${q.assessment_id}`;
    const sec = await api(admin, "POST", `${qbase}/sections`, { title: { ru: "Часть 1" } });
    await api(admin, "POST", `${qbase}/sections/${sec.id}/items/bulk`, { question_ids: await questions(n) });
    const draft = await api(admin, "GET", qbase);
    await api(admin, "PATCH", qbase, { draft_rev: draft.draft_rev, results_policy: "after_submit", show_correct_answers: true });
    await api(admin, "POST", `${qbase}/publish`, {});
    return { item: q.item.id as string, base: qbase };
  };

  ids.m1 = await mod(M1, "math");
  ids.l1 = await lesson(ids.m1, L1, 8);
  ids.l2 = await lesson(ids.m1, L2, 10);
  const check = await quiz(ids.m1, "Проверь себя E2E", "lesson", 2);
  await api(admin, "PATCH", `/courses/${examId}/modules/${ids.m1}/items/${check.item}`, { lesson_item_id: ids.l2 });
  ids.l3 = await lesson(ids.m1, L3, 12);
  await api(admin, "PUT", `/courses/${examId}/modules/${ids.m1}/items/${ids.l3}/requirement`, { type: "mark_done" });
  ids.l4 = await lesson(ids.m1, L4, 9);
  ids.review = (await quiz(ids.m1, REVIEW, "tests", 2)).item;
  ids.m2 = await mod(M2, "analogies");
  ids.l5 = await lesson(ids.m2, L5, 7);
  ids.m3 = await mod(M3, "math", { access_tier: "paid" });
  ids.l6 = await lesson(ids.m3, L6, 6);

  // the student: lessons 1–3 opened, the check answered 2 of 2
  student = await registerApi(`e2e-grid-${rand()}@example.com`, "Сетка Ученик");
  await api(student, "POST", `/courses/${examId}/join`, {});
  await api(student, "GET", `/courses/${examId}/modules`);
  for (const l of [ids.l1, ids.l2, ids.l3]) await api(student, "POST", `/courses/${examId}/modules/${ids.m1}/items/${l}/view`, {});
  const st = await api(student, "POST", `${check.base}/attempts`, { language: "ru" }) as { id: string; items: { position: number }[] };
  let ts = 1000;
  await api(student, "PUT", `/attempts/${st.id}/answers`, {
    answers: st.items.map((it) => ({ position: it.position, response: { choice_id: "A" }, flagged: false, client_ts: (ts += 1) })),
  });
  await api(student, "POST", `/attempts/${st.id}/submit`, {});
});

test.afterAll(async () => {
  if (examId) await api(seed().admin, "DELETE", `/courses/${examId}`, undefined, [200, 204, 404]);
});

test("the API: per-lesson started, the check's best percent, the review flag, «Далее» = Сегодня's lesson", async () => {
  const p = (await api(student, "GET", `/courses/${examId}/path`)).courses[0];
  const rows = Object.fromEntries(p.modules.flatMap((m: { items: { id: string }[] }) => m.items).map((i: { id: string }) => [i.id, i]));
  expect(rows[ids.l3].started).toBe(true);
  expect(rows[ids.l3].done).toBe(false);
  expect(rows[ids.l1].started).toBeUndefined(); // left out while false
  expect(rows[ids.l2].lesson.check.best_percent).toBe(100);
  expect(rows[ids.review].review).toBe(true);
  const today = (await api(student, "GET", `/courses/${examId}/space`)).next;
  expect(p.next.item_id).toBe(ids.l3);
  expect(today.item_id).toBe(ids.l3);
});

test("desktop: the grid, the tip, «Далее» in place, one Pro line, the course menu, the lesson page", async ({ browser }) => {
  test.setTimeout(180_000);
  const page = await open(browser, VIEWPORTS.desktop);
  await page.goto(`/${L}/courses/${examId}/lessons`);
  const grid = page.locator(`#c-${examId}`);
  await expect(grid).toBeVisible();

  // the square states, in studio order
  await expect(square(page, ids.l1)).toHaveAttribute("data-square", "done");
  await expect(square(page, ids.l2)).toHaveAttribute("data-square", "high");
  await expect(square(page, ids.l3)).toHaveAttribute("data-square", "started");
  await expect(square(page, ids.l4)).toHaveAttribute("data-square", "none");
  const star = page.locator(`#module-${ids.m1} a[data-kind="review"]`); // the review opens its lobby
  await expect(star).toHaveCount(1);
  await expect(star).toHaveAttribute("data-square", "none");
  await expect(square(page, ids.l6)).toHaveAttribute("data-square", "locked");
  const m1Squares = page.locator(`#module-${ids.m1} a[data-square]`);
  await expect(m1Squares).toHaveCount(5); // four lessons + the review star (the attached check is no square)
  expect(await m1Squares.evaluateAll((els) => els.map((e) => e.getAttribute("data-kind") === "review" ? "review" : e.getAttribute("href")?.split("/").pop())))
    .toEqual([ids.l1, ids.l2, ids.l3, ids.l4, "review"]);
  // parts by subject, studio order inside: math (M1, M3) then analogies (M2)
  expect(await page.locator('[data-testid="module-row"]').evaluateAll((els) => els.map((e) => e.id))).toEqual(
    [`module-${ids.m1}`, `module-${ids.m3}`, `module-${ids.m2}`]);
  await expect(page.locator("#part-math")).toBeVisible();
  await expect(page.locator("#part-analogies")).toBeVisible();

  // summary and legend
  await expect(page.getByTestId("grid-summary")).toContainText(t("exam.grid.done", { percent: 33 }));
  await expect(page.getByTestId("grid-summary")).toContainText(t("exam.grid.lessonsOf", { done: 2, count: 6 }));
  const legend = page.getByRole("list", { name: t("exam.grid.legend.label") });
  // brand rework Phase 2: a three-item legend (the tick, the lock and the tips explain the rest)
  for (const k of ["done", "started", "review"]) await expect(legend).toContainText(t(`exam.grid.legend.${k}`));
  for (const k of ["none", "high", "locked"]) await expect(legend).not.toContainText(t(`exam.grid.legend.${k}`));

  // the tip
  await square(page, ids.l2).hover();
  const tip = page.getByTestId("square-tip");
  await expect(tip).toContainText(t("exam.grid.tip.lesson", { n: 2, title: L2 }));
  await expect(tip).toContainText(t("exam.grid.tip.check"));
  await expect(tip).toContainText(t("exam.grid.state.high"));
  await square(page, ids.l6).hover();
  await expect(tip).toContainText(t("exam.grid.state.pro"));

  // «Далее» in place: module 1 highlighted, footer, ring on lesson 3
  const m1 = page.locator(`#module-${ids.m1}`);
  await expect(m1).toHaveAttribute("data-next", "true");
  await expect(page.locator('[data-testid="module-row"][data-next]')).toHaveCount(1);
  const footer = m1.getByTestId("next-footer");
  await expect(footer).toContainText(t("exam.next.eyebrow"));
  await expect(footer).toContainText(t("exam.grid.tip.lesson", { n: 3, title: L3 }));
  await expect(footer.getByRole("link", { name: t("course.overview.continueLesson") })).toHaveAttribute("href", new RegExp(`/items/${ids.l3}$`));
  await expect(square(page, ids.l3)).toHaveAttribute("data-next", "true");

  // one Pro line, right above the locked module
  await expect(page.getByTestId("pro-line")).toHaveCount(1);
  expect(await page.getByTestId("pro-line").evaluate((el) => el.nextElementSibling?.id)).toBe(`module-${ids.m3}`);
  await expect(page.getByTestId("pro-line")).toContainText(t("exam.grid.proLine_one", { count: 1 }));

  // the course menu: three modules in two parts, the current dot on module 1; a link scrolls in place
  const menu = page.getByRole("navigation", { name: t("exam.grid.menu.label") });
  await expect(menu).toBeVisible();
  await expect(menu.getByRole("link", { name: new RegExp(M1) })).toHaveAttribute("aria-current", "true");
  await expect(menu).toContainText(t("exam.grid.menu.materials"));
  await menu.getByRole("link", { name: new RegExp(M2) }).click();
  await expect(page).toHaveURL(new RegExp(`/lessons#module-${ids.m2}$`));
  await expect(page.locator(`#module-${ids.m2}`)).toBeInViewport();

  // the row expands into today's lesson rows
  await m1.getByRole("button", { name: new RegExp(t("exam.grid.showLessons")) }).click();
  await expect(m1.getByRole("listitem").filter({ hasText: L4 })).toBeVisible();
  await noSideScroll(page);
  await shot(page, "lessons", [1440, 1920]);
  await page.setViewportSize(VIEWPORTS.desktop);

  // an old `?subject=` link lands on its part
  await page.goto(`/${L}/courses/${examId}/lessons?subject=analogies`);
  await expect(page.locator("#part-analogies")).toBeInViewport();
  await page.locator(`#module-${ids.m3}`).scrollIntoViewIfNeeded();
  await shot(page, "pro-module", [1440], L, async () => { await page.locator(`#module-${ids.m3}`).scrollIntoViewIfNeeded(); });
  await page.setViewportSize(VIEWPORTS.desktop);

  // the lesson page: the course menu on the left, module 1 expanded to its lessons
  await square(page, ids.l3).click();
  await page.waitForURL(new RegExp(`/items/${ids.l3}$`));
  const lessonMenu = page.getByRole("navigation", { name: t("exam.grid.menu.label") });
  await expect(lessonMenu).toBeVisible();
  const list = lessonMenu.getByTestId("menu-lessons");
  await expect(list.getByRole("link", { name: L3 })).toHaveAttribute("aria-current", "page");
  await expect(list.getByRole("link")).toHaveCount(5);
  await expect(page.getByRole("navigation", { name: t("modules.lesson.pagerLabel") })).toBeVisible();
  await noSideScroll(page);
  await shot(page, "lesson-menu", [1440, 1920]);
  await page.context().close();
});

test("phones: the «Модули» sheet, the lesson's menu button, no sideways scroll at 375 ru and 360 ky", async ({ browser }) => {
  test.setTimeout(180_000);
  const page = await open(browser, VIEWPORTS.phone);
  await page.goto(`/${L}/courses/${examId}/lessons`);
  await expect(square(page, ids.l1)).toBeVisible();
  expect(await square(page, ids.l1).evaluate((el) => Math.round(el.getBoundingClientRect().width))).toBe(18); // §8.3
  await expect(page.getByRole("navigation", { name: t("exam.grid.menu.label") })).toBeHidden(); // no inline menu
  const button = page.getByTestId("menu-button");
  await expect(button).toContainText(t("exam.grid.menu.button"));
  await expect(button).toContainText(M1);
  await noSideScroll(page);
  await shot(page, "lessons", [375]);
  await page.setViewportSize(VIEWPORTS.phone);
  await button.click();
  const sheet = page.getByRole("dialog", { name: t("exam.grid.menu.button") });
  await expect(sheet.getByRole("navigation", { name: t("exam.grid.menu.label") })).toBeVisible();
  await shot(page, "menu-sheet", [375], L, async () => { if (!(await sheet.isVisible())) await button.click(); });
  await sheet.getByRole("link", { name: new RegExp(M3) }).click();
  await expect(sheet).toBeHidden();
  await expect(page.locator(`#module-${ids.m3}`)).toBeInViewport();
  await shot(page, "pro-module", [375], L, async () => { await page.locator(`#module-${ids.m3}`).scrollIntoViewIfNeeded(); });

  // the lesson page: «Математика · модуль 1 · урок 3 из 4» opens the menu sheet
  await page.setViewportSize(VIEWPORTS.phone);
  await page.goto(`/${L}/courses/${examId}/modules/${ids.m1}/items/${ids.l3}`);
  const lb = page.getByTestId("lesson-menu-button");
  // the module is named inside its subject as «Уроки» groups it, never by its course-wide number (owner 2026-12-18)
  const mathOne = t("exam.grid.moduleIn", { subject: t("modules.plan.subject.math"), n: 1 });
  await expect(lb).toContainText(t("exam.grid.menu.lessonButton", { module: mathOne, k: 3, total: 4 }));
  await noSideScroll(page);
  await shot(page, "lesson-menu", [375]);
  await page.setViewportSize(VIEWPORTS.phone);
  await lb.click();
  await expect(page.getByRole("dialog", { name: t("exam.grid.menu.button") }).getByTestId("menu-lessons")).toBeVisible();
  await page.keyboard.press("Escape");

  // 360 px ky: nothing scrolls sideways (grid, menu sheet, lesson)
  await page.setViewportSize({ width: 360, height: 760 });
  await page.goto(`/ky/courses/${examId}/lessons`);
  await expect(square(page, ids.l1)).toBeVisible();
  await noSideScroll(page);
  await shot(page, "lessons", [360], "ky");
  await page.getByTestId("menu-button").click();
  await expect(page.getByRole("dialog", { name: tr("ky", "exam.grid.menu.button") })).toBeVisible();
  await noSideScroll(page);
  await shot(page, "menu-sheet", [360], "ky", async () => {
    const dlg = page.getByRole("dialog", { name: tr("ky", "exam.grid.menu.button") });
    if (!(await dlg.isVisible())) await page.getByTestId("menu-button").click();
  });
  await page.keyboard.press("Escape");
  await page.goto(`/ky/courses/${examId}/modules/${ids.m1}/items/${ids.l3}`);
  await expect(page.getByTestId("lesson-menu-button")).toBeVisible();
  await noSideScroll(page);
  await shot(page, "lesson-menu", [360], "ky");
  await page.context().close();
});
