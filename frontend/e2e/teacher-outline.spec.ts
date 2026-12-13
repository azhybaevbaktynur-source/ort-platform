import fs from "node:fs";
import path from "node:path";
import { expect, test, type Browser, type Page } from "@playwright/test";
import { seed, settle, signIn, tr, VIEWPORTS, type SeedUser } from "./helpers";

/**
 * Teacher outline 2026-12-13 (owner, docs/rules/PRODUCT_DECISIONS.md «Owner 2026-12-13»):
 * - one row per lesson: a page with an attached video and check is one row with chips; the parts have no rows;
 * - the lesson row's publish switch sets the page and its parts; ↓ and «Переместить в модуль» move the parts along;
 * - the title opens the lesson editor (Видео / Текст / Проверка); «Добавить проверку» attaches a new lesson check;
 * - the Course page has no tab row; the ORT course's «Тесты» link lists published tests, the diagnostic behind a chip.
 * With TEACHER_SHOTS_DIR=<dir> it writes the outline, the lesson editor and the ORT Tests page at 375, 1440 and 1920 px
 * (ru) for the UX check.
 */

const L = "ru" as const;
const t = (key: string, vars: Record<string, string | number> = {}) => tr(L, key, vars);
const SHOTS = process.env.TEACHER_SHOTS_DIR ? path.resolve(process.env.TEACHER_SHOTS_DIR) : null;
if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });
const MP4 = path.join(__dirname, "fixtures/lesson-video.mp4");

const MOD_A = "Дроби";
const MOD_B = "Проценты";
const P1 = "Сложение дробей";
const P2 = "Сравнение дробей";
const LINK = "Справочник по дробям";

async function api(user: SeedUser, method: string, p: string, body?: unknown, ok = [200, 201, 204]) {
  const r = await fetch(`${seed().api}/api/v1${p}`, {
    method,
    headers: { Authorization: `Bearer ${user.token}`, ...(body !== undefined ? { "Content-Type": "application/json" } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const text = await r.text();
  expect(ok, `${method} ${p} -> ${r.status} ${text.slice(0, 300)}`).toContain(r.status);
  return text ? JSON.parse(text) : null;
}

async function uploadVideo(user: SeedUser, cid: string, title: string): Promise<string> {
  const form = new FormData();
  form.append("file", new Blob([new Uint8Array(fs.readFileSync(MP4))], { type: "video/mp4" }), "lesson-video.mp4");
  form.append("title", title);
  const r = await fetch(`${seed().api}/api/v1/courses/${cid}/videos`, { method: "POST", body: form, headers: { Authorization: `Bearer ${user.token}` } });
  const text = await r.text();
  expect([200, 201], `upload -> ${r.status} ${text.slice(0, 300)}`).toContain(r.status);
  return JSON.parse(text).id;
}

async function open(browser: Browser, user: SeedUser, viewport: { width: number; height: number } = VIEWPORTS.desktop): Promise<Page> {
  const ctx = await browser.newContext({ viewport, locale: "ru-RU", timezoneId: "UTC", colorScheme: "light" });
  const page = await ctx.newPage();
  await signIn(page, user);
  return page;
}

interface Item { id: string; module_id: string; kind: string; position: number; published: boolean; lesson_item_id?: string | null }
async function moduleItems(user: SeedUser, cid: string, mid: string): Promise<Item[]> {
  const out = await api(user, "GET", `/courses/${cid}/modules`);
  const m = out.modules.find((x: { id: string }) => x.id === mid);
  return [...m.items].sort((a: Item, b: Item) => a.position - b.position);
}

async function noHorizontalScroll(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
}

async function shots(browser: Browser, user: SeedUser, url: string, name: string, ready: (p: Page) => Promise<void>) {
  if (!SHOTS) return;
  for (const vp of [{ width: 375, height: 812 }, { width: 1440, height: 900 }, { width: 1920, height: 1080 }]) {
    const p = await open(browser, user, vp);
    await p.goto(url);
    await ready(p);
    await settle(p);
    await noHorizontalScroll(p);
    await p.screenshot({ path: path.join(SHOTS, `${name}-${vp.width}-ru.png`), fullPage: true });
    await p.context().close();
  }
}

test.describe("teacher outline: one row per lesson", () => {
  test("lesson rows, publish and move with the parts, lesson editor, no tab row", async ({ browser }) => {
    test.setTimeout(240_000);
    const teacher = seed().modules.teacher;
    const course = await api(teacher, "POST", "/courses", { title: { ru: "Уроки одной строкой" }, languages: ["ru"], default_language: "ru" });
    const cid = course.id as string;
    const a = await api(teacher, "POST", `/courses/${cid}/modules`, { title: { ru: MOD_A }, published: true });
    const b = await api(teacher, "POST", `/courses/${cid}/modules`, { title: { ru: MOD_B }, published: true });
    const page1 = await api(teacher, "POST", `/courses/${cid}/pages`, { title: P1, language: "ru", body_md: "Текст урока.", published: true });
    const page2 = await api(teacher, "POST", `/courses/${cid}/pages`, { title: P2, language: "ru", body_md: "Второй урок.", published: true });
    const p1 = (await api(teacher, "POST", `/courses/${cid}/modules/${a.id}/items`, { kind: "page", page_id: page1.id, published: true, duration_s: 600 })).id as string;
    const videoId = await uploadVideo(teacher, cid, "Видео к уроку");
    const vid = (await api(teacher, "POST", `/courses/${cid}/modules/${a.id}/items`, {
      kind: "video", video_id: videoId, title_override: { ru: "Видео к уроку" }, published: true, lesson_item_id: p1,
    })).id as string;
    const q = await api(teacher, "POST", `/courses/${cid}/modules/${a.id}/quiz`, {
      kind: "quiz", title: { ru: `Проверь себя: ${P1}` }, quiz: { languages: ["ru"], placement: "lesson" },
    });
    await api(teacher, "PATCH", `/courses/${cid}/modules/${a.id}/items/${q.item.id}`, { lesson_item_id: p1 });
    const chk = q.item.id as string;
    const p2 = (await api(teacher, "POST", `/courses/${cid}/modules/${a.id}/items`, { kind: "page", page_id: page2.id, published: true, duration_s: 300 })).id as string;
    await api(teacher, "POST", `/courses/${cid}/modules/${a.id}/items`, { kind: "url", url: "https://example.com/fractions", title_override: { ru: LINK }, published: true });

    const tp = await open(browser, teacher);
    const base = `/${L}/courses/${cid}`;
    await tp.goto(base);
    // no tab row under the course bar; the outline is the page; the sidebar has its own Assignments link
    await expect(tp.getByRole("heading", { name: t("modules.editor.title"), exact: true })).toBeVisible();
    await expect(tp.locator(`nav:has(a[href$="/courses/${cid}/assignments"])`)).toHaveCount(1); // the sidebar only
    const card = tp.locator(`#m-${a.id}`);
    await expect(card.locator("ul > li")).toHaveCount(3); // P1 (with video and check), P2, the link
    const row1 = card.locator(`#mi-${p1}`);
    await expect(row1.locator('[data-lesson-part="video"]')).toBeVisible();
    await expect(row1.locator('[data-lesson-part="check"]')).toHaveText(new RegExp(t("modules.lessonRow.check")));
    await expect(card.locator(`#mi-${vid}`)).toHaveCount(0);
    await expect(card.locator(`#mi-${chk}`)).toHaveCount(0);
    await expect(row1.getByText(t("modules.lessonRow.kind"), { exact: true })).toBeVisible();

    // the lesson row's switch: the page and both parts off, then on again
    const sw = row1.getByRole("switch", { name: t("modules.editor.publishToggle", { title: P1 }), exact: true });
    await sw.click();
    await expect.poll(async () => (await moduleItems(teacher, cid, a.id)).filter((i) => [p1, vid, chk].includes(i.id)).map((i) => i.published))
      .toEqual([false, false, false]);
    await expect(row1.locator('[data-lesson-part="video"]')).toContainText(t("modules.editor.draft"));
    await sw.click();
    await expect.poll(async () => (await moduleItems(teacher, cid, a.id)).filter((i) => [p1, vid, chk].includes(i.id)).map((i) => i.published))
      .toEqual([true, true, true]);

    // ↓ moves the whole lesson below P2; its parts stay right after it
    await row1.getByRole("button", { name: t("modules.editor.moveItemDown", { title: P1 }) }).click();
    await expect.poll(async () => (await moduleItems(teacher, cid, a.id)).map((i) => i.id).slice(0, 4)).toEqual([p2, p1, vid, chk]);
    await expect(card.locator("ul > li").nth(1)).toHaveAttribute("id", `mi-${p1}`);

    if (SHOTS) {
      await shots(browser, teacher, base, "outline", async (p) => { await expect(p.locator(`#mi-${p1}`)).toBeVisible(); });
    }

    // «Переместить в модуль»: the lesson and both parts go to module B, still attached
    await row1.getByRole("button", { name: t("modules.editor.actionsFor", { title: P1 }) }).click();
    await tp.getByRole("menuitem", { name: t("modules.editor.moveTo") }).click();
    const dlg = tp.getByRole("dialog", { name: t("modules.move.title") });
    await dlg.getByLabel(t("modules.move.target")).selectOption({ label: MOD_B });
    await dlg.getByRole("button", { name: t("modules.move.submit") }).click();
    await expect(dlg).toHaveCount(0);
    await expect.poll(async () => (await moduleItems(teacher, cid, b.id)).map((i) => [i.id, i.lesson_item_id ?? null]))
      .toEqual([[p1, null], [vid, p1], [chk, p1]]);
    await expect(tp.locator(`#m-${b.id} ul > li`)).toHaveCount(1);

    // the title opens the lesson editor: Видео / Текст / Проверка with the existing editors
    await tp.locator(`#mi-${p1}`).getByRole("link", { name: P1, exact: true }).click();
    await tp.waitForURL(new RegExp(`/modules/${b.id}/items/${p1}`));
    for (const h of ["modules.lessonRow.video", "modules.lessonRow.text", "modules.lessonRow.check"]) {
      await expect(tp.getByRole("heading", { level: 2, name: t(h), exact: true })).toBeVisible();
    }
    await expect(tp.getByRole("textbox", { name: t("pages.editor.fieldTitle") })).toHaveValue(P1);
    await expect(tp.getByRole("link", { name: t("modules.editor.editQuiz") })).toBeVisible();
    await expect(tp.locator("video")).toHaveCount(1);
    if (SHOTS) {
      await shots(browser, teacher, `${base}/modules/${b.id}/items/${p1}`, "lesson-editor", async (p) => {
        await expect(p.getByRole("heading", { level: 2, name: t("modules.lessonRow.check"), exact: true })).toBeVisible();
      });
      // a real viewport scrolled to «Текст»: the title field is visible, nothing sits on it
      for (const vp of [{ width: 375, height: 812 }, { width: 1440, height: 900 }]) {
        const p = await open(browser, teacher, vp);
        await p.goto(`${base}/modules/${b.id}/items/${p1}`);
        const text = p.getByRole("heading", { level: 2, name: t("modules.lessonRow.text"), exact: true });
        await expect(p.getByRole("textbox", { name: t("pages.editor.fieldTitle") })).toHaveValue(P1);
        await settle(p);
        await text.evaluate((el) => el.scrollIntoView({ block: "start" }));
        await p.screenshot({ path: path.join(SHOTS, `lesson-editor-text-viewport-${vp.width}-ru.png`) });
        await p.context().close();
      }
    }
    // an attached part's URL opens its lesson
    await tp.goto(`${base}/modules/${b.id}/items/${chk}`);
    await tp.waitForURL(new RegExp(`/modules/${b.id}/items/${p1}$`));

    // P2 has nothing attached: «Добавить видео» and «Добавить проверку»; the check is created, attached, and opened
    await tp.goto(`${base}/modules/${a.id}/items/${p2}`);
    await expect(tp.getByRole("button", { name: t("modules.lessonRow.addVideo") })).toBeVisible();
    await tp.getByRole("button", { name: t("modules.lessonRow.addCheck") }).click();
    await tp.waitForURL(/\/assessments\/[0-9a-f-]{36}\/edit/);
    expect(new URL(tp.url()).searchParams.get("from")).toContain(`/modules/${a.id}/items/${p2}`);
    await expect.poll(async () => (await moduleItems(teacher, cid, a.id)).filter((i) => i.lesson_item_id === p2).map((i) => i.kind)).toEqual(["assignment"]);
    await tp.context().close();
  });

  test("ORT: «Тесты» lists published tests; drafts and the diagnostic behind chips", async ({ browser }) => {
    const admin = seed().admin;
    const cid = seed().course_id;
    const ap = await open(browser, admin);
    await ap.goto(`/${L}/courses/${cid}`);
    await expect(ap.getByRole("heading", { name: t("modules.editor.title"), exact: true })).toBeVisible();
    const tests = ap.getByRole("link", { name: t("courseNav.tests"), exact: true }).first();
    await tests.click();
    await ap.waitForURL(new RegExp(`/courses/${cid}/assignments$`));
    await expect(ap.getByRole("heading", { level: 1, name: t("courseNav.tests") })).toBeVisible();
    const chips = ap.getByTestId("test-views");
    await expect(chips.getByRole("button", { name: t("assessments.list.views.published") })).toHaveAttribute("aria-pressed", "true");
    const all = await api(admin, "GET", `/courses/${cid}/assessments?limit=100&view=published`);
    for (const row of all.items as { display_title?: Record<string, string> | null }[]) {
      expect(JSON.stringify(row.display_title ?? {})).not.toMatch(/·\s*[a-z]+_\d/); // no «Диагностика · math_1»
    }
    await chips.getByRole("button", { name: t("assessments.list.views.diagnostic") }).click();
    await ap.waitForURL(/view=diagnostic/);
    await expect(chips.getByRole("button", { name: t("assessments.list.views.diagnostic") })).toHaveAttribute("aria-pressed", "true");
    await ap.context().close();
    await shots(browser, admin, `/${L}/courses/${cid}/assignments`, "ort-tests", async (p) => {
      await expect(p.getByTestId("test-views")).toBeVisible();
    });
  });
});
