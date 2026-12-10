import fs from "node:fs";
import path from "node:path";
import { expect, test, type Locator, type Page } from "@playwright/test";
import { api, linkLessonCourse, seed, settle, signIn, tr, VIEWPORTS, type SeedUser } from "./helpers";
import { gradientPng } from "./png";

/**
 * Session A2 (docs/rules/UI_CONTRACT.md §1.6, audit 12_passage_numbers §6), ru at 375 and 1440 px. A lesson course
 * without a template linked to an ORT exam (`exam_course_id`) holds a reading passage with «[5]» / «[10]» printed-line
 * markers and an image. Through the inline lesson check, the full player (a quiz of 11 questions), the result review
 * and «Ошибки», every screen shows the margin numbers 5 and 10, never the raw «[5]», and the passage image; no page
 * scrolls sideways at 375. The inline check and the review also show a comparison question (columns, А–Г rows).
 *
 * PASSAGE_SHOTS_DIR=<dir>: screenshots of the inline check, the review card and the mistakes at 375 and 1440 (not
 * baselines).
 */

const L = "ru" as const;
const t = (key: string, vars: Record<string, string | number> = {}) => tr(L, key, vars);
const SHOTS = process.env.PASSAGE_SHOTS_DIR || "";

const EXAM = "ОРТ: строки E2E";
const LC = "Чтение со строками E2E";
const LINES = Array.from({ length: 12 }, (_, i) => `Строка ${i + 1}: горы, реки и степи Кыргызстана.`);
const BODY = LINES.map((l, i) => ((i + 1) % 5 === 0 ? `[${i + 1}] ${l}` : l)).join("\n");
const PASSAGE_TITLE = "Текст о стране";
const COLUMN_A = "Число дней в неделе";
const COLUMN_B = "Число месяцев в году";

let cid = "";
let examId = "";
let m1 = "";
let page1 = "";
let quizId = "";
let student: SeedUser;

async function noSideScroll(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), "side scroll").toBeLessThanOrEqual(0);
}

/** The margin numbers of a numbered passage, the raw markers and the image inside `scope`. */
async function expectNumbered(scope: Locator, page: Page) {
  await expect(scope.locator("[data-line-number]").first()).toBeVisible();
  expect(await scope.locator("span.font-mono[aria-hidden='true']").allInnerTexts()).toEqual(["5", "10"]);
  await expect(page.getByText("[5]")).toHaveCount(0);
  await expect(page.getByText("[10]")).toHaveCount(0);
  const img = scope.locator("img").first();
  await expect(img).toBeVisible();
  expect(await img.evaluate((el: HTMLImageElement) => el.naturalWidth), "the passage image loaded").toBeGreaterThan(0);
}

async function bothWidths(page: Page, check: () => Promise<void>, shot?: string) {
  for (const vp of [VIEWPORTS.desktop, VIEWPORTS.phone]) {
    await page.setViewportSize(vp);
    await settle(page);
    await check();
    if (vp.width === VIEWPORTS.phone.width) await noSideScroll(page);
    if (SHOTS && shot) {
      fs.mkdirSync(SHOTS, { recursive: true });
      await page.screenshot({ path: path.join(SHOTS, `${shot}-${vp.width}.png`), fullPage: true, animations: "disabled", caret: "hide" });
    }
  }
}

test.describe.configure({ mode: "serial" });

test.beforeAll(async () => {
  const s = seed();
  const admin = s.admin;
  student = s.students["passage-ru"];
  const ort = await api(admin, "GET", `/courses/${s.course_id}`);
  const exam = await api(admin, "POST", "/courses", {
    title: { ru: EXAM }, languages: ["ru"], default_language: "ru", organization_id: ort.organization_id, template_key: "ort",
  });
  examId = exam.id;
  await api(admin, "POST", `/courses/${examId}/publish`);
  const lc = await api(admin, "POST", "/courses", {
    title: { ru: LC }, languages: ["ru"], default_language: "ru", organization_id: ort.organization_id,
  });
  cid = lc.id;
  // state A (one course per exam: the API makes no new link; production keeps linked courses until the data move)
  linkLessonCourse(cid, examId);
  await api(admin, "POST", `/courses/${cid}/publish`);
  await api(student, "POST", "/courses/join", { code: lc.join_code });

  // the passage (markers + image) and its questions, a comparison question, plain fillers
  const form = new FormData();
  form.append("file", new Blob([new Uint8Array(gradientPng(480, 200))], { type: "image/png" }), "map.png");
  const up = await fetch(`${s.api}/api/v1/courses/${cid}/assets`, { method: "POST", headers: { Authorization: `Bearer ${admin.token}` }, body: form });
  expect(up.status, await up.clone().text()).toBeLessThan(300);
  const asset = await up.json();
  const bank = await api(admin, "POST", `/courses/${cid}/banks`, { title: "Банк строк E2E", default_language: "ru" });
  const passage = await api(admin, "POST", `/courses/${cid}/banks/${bank.id}/passages`, {
    language: "ru", title: PASSAGE_TITLE, body: BODY, image_asset_id: asset.id,
  });
  const q = async (body: Record<string, unknown>) => (await api(admin, "POST", `/courses/${cid}/banks/${bank.id}/questions`, { language: "ru", ...body })).id as string;
  const reading = (n: number) => q({
    type: "single_choice", stem: `О чём строка ${n * 5}?`, passage_id: passage.id,
    data: { choices: [{ id: "A", text: "О горах" }, { id: "B", text: "О море" }], correct: "A" },
  });
  const comparison = () => q({ type: "comparison", stem: "Сравните величины.", data: { column_a: COLUMN_A, column_b: COLUMN_B, correct: "B" } });
  const filler = (n: number) => q({ type: "single_choice", stem: `Сколько будет ${n} + 1?`, data: { choices: [{ id: "A", text: String(n + 1) }, { id: "B", text: String(n + 2) }], correct: "A" } });

  const quiz = async (mid: string, title: string, placement: "lesson" | "tests", items: (sid: string, base: string) => Promise<void>) => {
    const out = await api(admin, "POST", `/courses/${cid}/modules/${mid}/quiz`, { kind: "quiz", title: { ru: title }, quiz: { languages: ["ru"], placement } });
    const base = `/courses/${cid}/assessments/${out.assessment_id}`;
    const sec = await api(admin, "POST", `${base}/sections`, { title: { ru: "Часть 1" } });
    await items(sec.id, base);
    const draft = await api(admin, "GET", base);
    await api(admin, "PATCH", base, { draft_rev: draft.draft_rev, allowed_attempts: -1, show_correct_answers: true, results_policy: "after_submit" });
    await api(admin, "POST", `${base}/publish`, {});
    return { itemId: out.item.id as string, assessmentId: out.assessment_id as string };
  };

  m1 = (await api(admin, "POST", `/courses/${cid}/modules`, { title: { ru: "Чтение" }, published: true })).id;
  const pg = await api(admin, "POST", `/courses/${cid}/pages`, { title: "Как читать текст", language: "ru", body_md: "Номера строк стоят на полях.", published: true });
  page1 = (await api(admin, "POST", `/courses/${cid}/modules/${m1}/items`, { kind: "page", page_id: pg.id, published: true })).id;
  // the inline check (2 questions): the reading question, then the comparison
  const check = await quiz(m1, "Проверь себя: строки", "lesson", async (sid, base) => {
    await api(admin, "POST", `${base}/sections/${sid}/items`, { kind: "passage", passage_id: passage.id, question_ids: [await reading(1)] });
    await api(admin, "POST", `${base}/sections/${sid}/items`, { kind: "question", question_id: await comparison() });
  });
  await api(admin, "PATCH", `/courses/${cid}/modules/${m1}/items/${check.itemId}`, { lesson_item_id: page1 });
  // the player quiz (11 questions): the passage block first, then the comparison and fillers
  const big = await quiz(m1, "Обзор модуля: чтение", "tests", async (sid, base) => {
    await api(admin, "POST", `${base}/sections/${sid}/items`, { kind: "passage", passage_id: passage.id, question_ids: [await reading(1), await reading(2)] });
    await api(admin, "POST", `${base}/sections/${sid}/items`, { kind: "question", question_id: await comparison() });
    for (let n = 1; n <= 8; n += 1) await api(admin, "POST", `${base}/sections/${sid}/items`, { kind: "question", question_id: await filler(n) });
  });
  quizId = big.assessmentId;
  // S3 access: a new test of a platform course starts paid; free like the seeded tests (migration 0022)
  await api(admin, "PATCH", `/platform/access/exams/${quizId}`, { access_tier: "free" });
});

test.afterAll(async () => {
  const admin = seed().admin;
  if (cid) await api(admin, "DELETE", `/courses/${cid}`, undefined, [200, 204, 404]);
  if (examId) await api(admin, "DELETE", `/courses/${examId}`, undefined, [200, 204, 404]);
});

test("numbered passage with its image in the inline check, the player, the review and Ошибки (375, 1440)", async ({ page }) => {
  test.setTimeout(240_000);
  await signIn(page, student);
  await page.setViewportSize(VIEWPORTS.desktop);
  const base = `/${L}/courses/${cid}`;

  // ---- inline check: the passage in its scroll box, numbered from the markers, the image
  await page.goto(`${base}/modules/${m1}/items/${page1}`);
  const card = page.getByTestId("inline-check");
  await card.getByRole("button", { name: t("modules.inline.start"), exact: true }).click();
  const box = card.getByTestId("inline-passage");
  await bothWidths(page, () => expectNumbered(box, page), "inline-passage");
  // a wrong answer, then the comparison question: two columns, А–Г rows
  await page.setViewportSize(VIEWPORTS.desktop);
  await card.getByRole("radio", { name: /О море/ }).click();
  await card.getByRole("button", { name: t("modules.inline.answer"), exact: true }).click();
  await expect(card.getByTestId("inline-feedback")).toHaveAttribute("data-correctness", "incorrect");
  await card.getByRole("button", { name: t("modules.inline.next"), exact: true }).click();
  await expect(card.getByText(COLUMN_A)).toBeVisible();
  await expect(card.getByRole("radiogroup", { name: t("player.answers") }).getByRole("radio")).toHaveCount(4);
  await card.getByRole("radio").first().click(); // А: wrong (the key is Б)
  await card.getByRole("button", { name: t("modules.inline.answer"), exact: true }).click();
  await expect(card.getByTestId("inline-feedback")).toContainText(`${t("results.correctAnswer")}: Б.`);
  await bothWidths(page, async () => {
    await expect(card.getByText(COLUMN_B)).toBeVisible();
  }, "inline-comparison");

  // ---- the player (11 questions): the passage pane numbered with the image
  const st = await api(student, "POST", `/courses/${cid}/assessments/${quizId}/attempts`, { language: "ru" });
  const tid = st.id as string;
  expect(st.passage_display, "a lesson course linked to ORT: numbered").toBe("numbered");
  await page.goto(`${base}/attempts/${tid}`);
  const pane = page.locator("section").filter({ has: page.locator("[data-line-number]") }).first();
  await bothWidths(page, () => expectNumbered(pane, page), "player-passage");

  // answers: reading 1 wrong, reading 2 right, comparison wrong; submit
  const content = await api(student, "GET", `/attempts/${tid}`);
  const resp = (pos: number) => (pos === 3 ? { choice: "A" } : { choice_id: pos === 1 ? "B" : "A" });
  await api(student, "PUT", `/attempts/${tid}/answers`, {
    answers: [1, 2, 3].map((p, i) => ({ position: p, client_ts: Date.now() + i, response: resp(p) })),
  });
  expect(content.items.length).toBe(11);
  await api(student, "POST", `/attempts/${tid}/submit`, {});

  // ---- the result review: the folded passage numbered with the image; comparison rows А–Г with ✓ / ✗
  await page.goto(`${base}/attempts/${tid}/result`);
  const first = page.getByRole("article", { name: t("results.questionN", { n: 1 }) });
  await first.locator("summary").click();
  await bothWidths(page, () => expectNumbered(first, page), "review-passage");
  const cmp = page.getByRole("article", { name: t("results.questionN", { n: 3 }) });
  const rows = cmp.getByRole("list", { name: t("player.answers") }).getByRole("listitem");
  await expect(rows).toHaveCount(4);
  await expect(rows.nth(0)).toContainText("А");
  await expect(rows.nth(0)).toContainText(t("results.yourAnswer"));
  await expect(rows.nth(1)).toContainText(t("results.correctAnswer"));
  await bothWidths(page, async () => { await cmp.scrollIntoViewIfNeeded(); }, "review-comparison");

  // ---- Ошибки: the same passage, numbered from the item's passage_display, with the image
  await page.goto(`${base}/saved?tab=mistakes`);
  const reading = page.getByRole("article").filter({ has: page.locator("summary") }).first();
  await reading.locator("summary").click();
  await bothWidths(page, () => expectNumbered(reading, page), "mistakes");
});
