import fs from "node:fs";
import path from "node:path";
import { expect, test, type Browser, type Page } from "@playwright/test";
import { api, E2E_DIR, seed, settle, signIn, tr, VIEWPORTS, type Lang, type SeedUser } from "./helpers";

/**
 * ORT subject tests S3 + S3b (docs/designs/ort-subject-tests.md §3.6, §3.7, §7; owner 2026-12-17), ru:
 * - teacher (the platform admin): in an `ort_subject` course («Математика») the create dialog fixes the subject (no
 *   picker) and starts on the subject test preset; the preview of the new test runs on the 80-minute timer. In the
 *   English course the preview shows the passage with its numbered lines (60-minute timer).
 * - student (1440 and 375): the hub shows the main ORT card and one «Предметные тесты» card that opens the enrolled
 *   subject courses; the catalog's ОРТ family shows one «Предметные тесты» group that opens every listed subject course;
 *   a subject course's Сегодня has three tabs (no Уроки, no Повторение), the mock card «Предметный тест», the family
 *   line «предметный тест»; Тесты lists the subject test and no main ORT part; the result is on 60–150.
 *
 * The courses are made here and deleted afterwards. ORT_SUBJECT_SHOTS=<dir>: screenshots of the hub with the group
 * opened, the catalog group, a subject course's Сегодня and Тесты at 375, 1440 and 1920 (not baselines).
 */

const L: Lang = "ru";
const t = (key: string, vars: Record<string, string | number> = {}) => tr(L, key, vars);
const SHOTS = process.env.ORT_SUBJECT_SHOTS;
const rand = () => Math.random().toString(36).slice(2, 8);

const MATH = `ОРТ: Математика E2E ${rand()}`;
const ENG = `ОРТ: Английский E2E ${rand()}`;
const MATH_TEST = "Математика: предметный тест №1";
const ENG_TEST = "Английский язык: предметный тест №1";
const LINES = Array.from({ length: 10 }, (_, i) => `Line ${i + 1}: the mountains and rivers of Kyrgyzstan.`);
const BODY = LINES.map((l, i) => ((i + 1) % 5 === 0 ? `[${i + 1}] ${l}` : l)).join("\n");

let admin: SeedUser;
let mathId = "";
let engId = "";
let mathBank = "";
let mathTestId = "";
let engTestId = "";
const mathQuestions: string[] = [];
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

/** An `ort_subject` course of the platform organization, published, open, in the catalog. */
async function subjectCourse(title: string, subjectKey: string): Promise<string> {
  const ort = await api(admin, "GET", `/courses/${seed().course_id}`);
  const c = await api(admin, "POST", "/courses", {
    title: { ru: title }, languages: ["ru"], default_language: "ru", organization_id: ort.organization_id,
    template_key: "ort_subject", subject_key: subjectKey,
  });
  made.push(c.id);
  expect(c.template?.family).toBe("ort");
  expect(c.template?.subject_key).toBe(subjectKey);
  await api(admin, "POST", `/courses/${c.id}/publish`);
  await api(admin, "PATCH", `/courses/${c.id}`, { enrollment_mode: "open", visibility: "catalog" });
  return c.id as string;
}

const choice = (stem: string, section: string, passageId?: string) => ({
  type: "single_choice", language: "ru", stem, section, ...(passageId ? { passage_id: passageId } : {}),
  data: { choices: [{ id: "A", text: "Да" }, { id: "B", text: "Нет" }, { id: "C", text: "Не знаю" }, { id: "D", text: "Иногда" }], correct: "A" },
});

/** Fill the one section of a subject test, publish it, free (a new platform test starts paid). */
async function fillAndPublish(cid: string, aid: string, questionIds: string[]) {
  const base = `/courses/${cid}/assessments/${aid}`;
  const a = await api(admin, "GET", base);
  expect(a.sections.length).toBe(1);
  const r = await api(admin, "POST", `${base}/sections/${a.sections[0].id}/items/bulk`, { question_ids: questionIds, group_passages: true });
  expect(r.added).toBe(questionIds.length);
}

async function publishFree(cid: string, aid: string) {
  const base = `/courses/${cid}/assessments/${aid}`;
  const v = await api(admin, "POST", `${base}/validate`, {});
  expect(v.errors, JSON.stringify(v.errors)).toEqual([]);
  await api(admin, "POST", `${base}/publish`, {});
  await api(admin, "PATCH", `/platform/access/exams/${aid}`, { access_tier: "free" });
}

/** One submitted attempt through the API: the first choice everywhere (the correct one: «A»). */
async function takeTest(user: SeedUser, cid: string, aid: string): Promise<string> {
  const st = await api(user, "POST", `/courses/${cid}/assessments/${aid}/attempts`, { language: "ru" });
  const tid = st.id as string;
  let ts = 1000;
  const sections = (st.sections as { pos: number }[]).map((s) => s.pos).sort((a, b) => a - b);
  for (const pos of sections) {
    const content = await api(user, "GET", `/attempts/${tid}/content?section=${pos}`);
    const items = (st.items as { section_pos: number; position: number; qv: string; choice_order?: string[] }[])
      .filter((i) => i.section_pos === pos).sort((a, b) => a.position - b.position);
    const answers = items.map((it) => {
      ts += 1;
      const q = content.questions[it.qv];
      const order = it.choice_order ?? q.data.choices.map((c: { id: string }) => c.id);
      return { position: it.position, response: { choice_id: order.includes("A") ? "A" : order[0] }, client_ts: ts };
    });
    await api(user, "PUT", `/attempts/${tid}/answers`, { answers });
    if (pos < sections.length) await api(user, "POST", `/attempts/${tid}/sections/${pos}/close`, {});
  }
  await api(user, "POST", `/attempts/${tid}/submit`, {});
  return tid;
}

test.describe.configure({ mode: "serial" });

test.beforeAll(async () => {
  admin = seed().admin;
  mathId = await subjectCourse(MATH, "advanced_math");
  engId = await subjectCourse(ENG, "english");
  // Математика: ten questions (a part is rated from 10 answers: accuracy and the 60–150 estimate) for the test the
  // teacher creates in the dialog
  mathBank = (await api(admin, "POST", `/courses/${mathId}/banks`, { title: "Математика E2E", default_language: "ru" })).id;
  for (let n = 1; n <= 10; n += 1) {
    mathQuestions.push((await api(admin, "POST", `/courses/${mathId}/banks/${mathBank}/questions`, choice(`${n} + ${n} = ${2 * n}?`, "advanced_math"))).id);
  }
  // English: a passage with «[5]» / «[10]» line markers and two questions on it, one published subject test
  const bank = (await api(admin, "POST", `/courses/${engId}/banks`, { title: "English E2E", default_language: "ru" })).id;
  const passage = await api(admin, "POST", `/courses/${engId}/banks/${bank}/passages`, { language: "ru", title: "Kyrgyzstan", body: BODY });
  const qs = [];
  for (const n of [5, 10]) qs.push((await api(admin, "POST", `/courses/${engId}/banks/${bank}/questions`, choice(`What is line ${n} about?`, "english", passage.id))).id);
  const eng = await api(admin, "POST", `/courses/${engId}/assessments`, {
    title: { ru: ENG_TEST }, preset: "ort_subject", subject_key: "english", languages: ["ru"],
  });
  engTestId = eng.id;
  expect(eng.sections.map((s: { key: string; time_limit_s: number }) => [s.key, s.time_limit_s])).toEqual([["english", 3600]]);
  await fillAndPublish(engId, engTestId, qs);
  await publishFree(engId, engTestId);
});

test.afterAll(async () => {
  for (const id of made) await api(seed().admin, "DELETE", `/courses/${id}`, undefined, [200, 204, 404]);
});

test("teacher: the create dialog fixes the subject; the preview runs on 80 minutes; passages carry line numbers", async ({ browser }) => {
  test.setTimeout(180_000);
  const page = await open(browser, admin, VIEWPORTS.desktop);
  // the staff «Тесты» list of a locked ORT-family course opens its create dialog (`?new=1`)
  await page.goto(`/${L}/courses/${mathId}/assessments?new=1`);
  const dialog = page.getByRole("dialog", { name: t("assessments.create.title") });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("radio", { name: new RegExp(t("assessments.presets.ort_subject.name")) })).toBeChecked();
  await expect(dialog.getByTestId("fixed-subject")).toContainText(t("sections.advanced_math"));
  await expect(dialog.locator("select#subject-key")).toHaveCount(0);
  await dialog.getByRole("textbox").first().fill(MATH_TEST);
  await dialog.getByRole("button", { name: t("assessments.create.submit") }).click();
  await page.waitForURL(new RegExp(`/${L}/courses/${mathId}/assessments/[^/]+/edit`));
  mathTestId = page.url().match(/assessments\/([^/?]+)\/edit/)![1];
  const created = await api(admin, "GET", `/courses/${mathId}/assessments/${mathTestId}`);
  expect([created.preset, created.sections.map((s: { key: string; time_limit_s: number }) => [s.key, s.time_limit_s])])
    .toEqual(["ort_subject", [["advanced_math", 4800]]]);
  await fillAndPublish(mathId, mathTestId, mathQuestions);

  // the preview: the player with the section's 80-minute timer
  await page.reload();
  await page.getByRole("button", { name: t("assessments.publish.preview"), exact: true }).click();
  await page.waitForURL(new RegExp(`/${L}/courses/${mathId}/attempts/[^/?]+`));
  const timer = page.getByRole("timer", { name: t("player.timer.label") });
  await expect(timer).toHaveText(/^1:(19|20):\d\d$/);
  await publishFree(mathId, mathTestId);

  // English: the preview shows the passage with margin numbers 5 and 10, never the raw markers; 60 minutes
  await page.goto(`/${L}/courses/${engId}/assessments/${engTestId}/edit`);
  await page.getByRole("button", { name: t("assessments.publish.preview"), exact: true }).click();
  await page.waitForURL(new RegExp(`/${L}/courses/${engId}/attempts/[^/?]+`));
  await expect(page.getByRole("timer", { name: t("player.timer.label") })).toHaveText(/^(1:00:00|59:\d\d)$/);
  await expect(page.locator("[data-line-number]").first()).toBeVisible();
  expect(await page.locator("span.font-mono[aria-hidden='true']").allInnerTexts()).toEqual(["5", "10"]);
  await expect(page.getByText("[5]")).toHaveCount(0);
  await page.context().close();
});

for (const vp of [VIEWPORTS.desktop, VIEWPORTS.phone]) {
  test(`student at ${vp.width}: «Предметные тесты» on the hub and in the catalog, a subject course, a result on 60–150`, async ({ browser }) => {
    test.setTimeout(180_000);
    test.skip(!mathTestId, "the teacher test creates the Математика test");
    const wide = vp.width >= 1024;
    const s = seed();
    const student = await registerApi(`e2e-subject-${vp.width}-${rand()}@example.com`, "Предметник");
    await api(student, "POST", `/courses/${s.course_id}/join`, {});
    await api(student, "POST", `/courses/${mathId}/join`, {});
    await api(student, "POST", `/courses/${engId}/join`, {});
    const tid = await takeTest(student, mathId, mathTestId);
    const result = await api(student, "GET", `/attempts/${tid}/result`);
    expect([Number(result.grade.scale_min), Number(result.grade.scale_max)]).toEqual([60, 150]);
    const value = Number(result.grade.display_value);
    expect(value).toBeGreaterThanOrEqual(60);
    expect(value).toBeLessThanOrEqual(150);
    const page = await open(browser, student, vp);

    // ---- the hub: the main ORT card, one «Предметные тесты» card; it opens the two subject courses
    await page.goto(`/${L}/home`);
    const exams = page.locator("#exams");
    await expect(exams.getByTestId("home-exam-card")).toHaveCount(1); // the main ORT course only
    const group = exams.getByTestId("subject-tests-card");
    await expect(group).toHaveCount(1);
    await expect(group.getByRole("heading", { name: t("home.hub.subjectTests.title") })).toBeVisible();
    await expect(group).toContainText(t("home.hub.subjectTests.courses_few", { count: 2 }));
    const list = page.locator("#subject-tests");
    await expect(list).toBeHidden();
    const toggle = group.getByRole("button", { name: t("home.hub.subjectTests.show") });
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
    await toggle.click();
    await expect(list).toBeVisible();
    await expect(list.getByTestId("home-exam-card")).toHaveCount(2);
    // one place per fact: the opened list has no «Предметные тесты» heading of its own
    await expect(page.getByRole("heading", { name: t("home.hub.subjectTests.title") })).toHaveCount(1);
    await expect(list.getByRole("heading", { name: MATH })).toBeVisible();
    await expect(list.getByRole("heading", { name: ENG })).toBeVisible();
    const mathCard = list.getByRole("listitem").filter({ has: page.getByRole("heading", { name: MATH }) });
    await expect(mathCard).toContainText(t("home.hub.exams.lastSubjectOf", { value: String(Math.round(value * 100) / 100), max: 150 }));
    await noSideScroll(page);
    await shot(page, "hub-subject-group", wide ? [1440, 1920] : [375]);
    if (!wide) await page.setViewportSize(vp);

    // ---- the catalog: the ОРТ family's «Предметные тесты» group opens every listed subject course
    await page.goto(`/${L}/courses/catalog?exam=ort`);
    const catGroup = page.getByRole("region", { name: t("home.hub.subjectTests.title") });
    await expect(catGroup.getByTestId("subject-tests-card")).toHaveCount(1);
    await expect(catGroup.getByRole("heading", { level: 3, name: MATH })).toBeHidden();
    await catGroup.getByRole("button", { name: t("home.hub.subjectTests.show") }).click();
    await expect(catGroup.getByRole("heading", { level: 3, name: MATH })).toBeVisible();
    await expect(catGroup.getByRole("heading", { level: 3, name: ENG })).toBeVisible();
    await expect(page.getByRole("heading", { name: t("home.hub.subjectTests.title") })).toHaveCount(1);
    // the subject courses are nowhere else on the page (no «Математика» subject section of their own)
    await expect(page.getByRole("heading", { name: MATH })).toHaveCount(1);
    await noSideScroll(page);
    await shot(page, "catalog-subject-group", wide ? [1440, 1920] : [375]);
    if (!wide) await page.setViewportSize(vp);

    // ---- Сегодня of the subject course: three tabs, the family line, «Предметный тест»
    await page.goto(`/${L}/courses/${mathId}`);
    const nav = page.getByRole("navigation", { name: t("exam.tabs.label") }).filter({ visible: true }).first();
    await expect(nav.getByRole("link")).toHaveCount(3);
    await expect(nav.getByRole("link", { name: t("exam.tabs.lessons"), exact: true })).toHaveCount(0);
    await expect(nav.getByRole("link", { name: t("exam.tabs.review"), exact: true })).toHaveCount(0);
    await expect(page.getByText(t("exam.frame.subtitle.ortSubject"), { exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { level: 2, name: t("exam.mock.subjectTitle"), exact: true })).toBeVisible();
    // the only test is taken and Уроки is hidden: no «Откройте Уроки» card
    await expect(page.locator("#exam-next-title")).toHaveCount(0);
    await expect(page.getByText(t("exam.next.openPathLine"), { exact: true })).toHaveCount(0);
    await expect(page.getByText(t("exam.parts.analogies"), { exact: true })).toHaveCount(0);
    await expect(page.getByText(t("exam.forecast.subjectLabel", { low: "X", high: "Y" }).split("X")[0].trim(), { exact: false }).first()).toBeVisible();
    await noSideScroll(page);
    await shot(page, "subject-today", wide ? [1440, 1920] : [375]);
    if (!wide) await page.setViewportSize(vp);

    // ---- Тесты: the subject test, no part of the main ORT test
    await page.goto(`/${L}/courses/${mathId}/tests`);
    await expect(page.getByText(MATH_TEST).first()).toBeVisible();
    for (const part of ["math_1", "analogies", "grammar"]) await expect(page.getByText(t(`exam.parts.${part}`), { exact: true })).toHaveCount(0);
    await noSideScroll(page);
    await shot(page, "subject-tests", wide ? [1440, 1920] : [375]);
    if (!wide) await page.setViewportSize(vp);

    // ---- the result on 60–150
    await page.goto(`/${L}/courses/${mathId}/attempts/${tid}/result`);
    const grade = page.getByRole("group", { name: t("results.grade.title") });
    await expect(grade).toContainText(String(Math.round(value)));
    await noSideScroll(page);
    await page.context().close();
  });
}
