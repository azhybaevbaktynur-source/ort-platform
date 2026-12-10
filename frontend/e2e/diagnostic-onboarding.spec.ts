import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { expect, test, type Browser, type Page } from "@playwright/test";
import { api, E2E_DIR, linkLessonCourse, seed, settle, signIn, tr, VIEWPORTS, type SeedUser } from "./helpers";

/**
 * Diagnostic onboarding D5a (docs/designs/diagnostic.md C.4, C.6; owner 2026-12-07: ONE «Начать
 * диагностику», a continuous block runner) in ru, at 1440 and 375 px. The diagnostic flag (`LMS_DIAGNOSTIC=allowlist`,
 * the default) is turned on for this spec's students only, by writing the allow-list row into the scratch database (there
 * is no API for it); the exam-space flag through `PUT /admin/features/exam-space`. Both lists are emptied afterwards.
 *
 * Content is synthetic (C.8: no real diagnostic item ever enters this repo): five `e2ediag.*` topics (one per part), an
 * ORT-template exam with a linked lesson course (a math module and a reading module, each with its topic as primary),
 * and a `kind: diagnostic` bundle of 10 placeholder items (2 per part; math_1 comparisons, reading on one passage) built
 * here and imported through `POST /courses/{exam}/imports`.
 *
 * Session A3: every block runs in the one player (`/courses/{exam}/attempts/{id}`, server settings `diagnostic`):
 * the block header «Диагностика · Блок n из 5 · <часть>» with this block's progress line, no question map, no flag, no
 * timer, «Далее» always enabled (owner D1: no «Не знаю» button; an empty answer is never counted wrong), and at the
 * block's last question the block-end sheet (the unanswered note, «Продолжить: <часть> · ≈ N мин», «Сохранить и выйти»).
 *
 * Journey: catalog → join → «Сегодня» sends to the onboarding → date + hours → «Начать диагностику» → block 1 in the
 * player (both answers wrong, no unanswered note) → «Продолжить» → block 2 (one «Далее» without an answer) → the sheet
 * says 1 unanswered → «Сохранить и выйти» → the plan with 3 × «не измерено» and the math module in «С чего начать» →
 * «пройти блок» → block 3: one answer, «Сохранить и выйти» from the top bar, resume at the open question with the answer
 * kept → «Продолжить» → the reading block (passage) stays open. «Прогресс» «Темы», the teacher's person page with the
 * plan summary, and a last block that ends on the plan. Screens into $DIAG_SHOTS when set (ru, 375, 1440 and 1920).
 *
 * D5b: «Сегодня» shows the diagnostic nudge while blocks remain and «×» hides it; «Путь» carries the plan's mark chips,
 * folds a known module into «Уже знаете: N модулей · Показать», and the chip sheet gives the reason and «Вернуть в план»;
 * a lesson check (4 answers on the reading topic, all wrong) moves that topic's band from «не измерено».
 */

const t = (key: string, vars: Record<string, string | number> = {}) => tr("ru", key, vars);
const SHOTS = process.env.DIAG_SHOTS;
const rand = () => Math.random().toString(36).slice(2, 8);

const EXAM = `ОРТ Диагностика E2E ${rand()}`;
const LC = "Подготовка: диагностика E2E";
const MOD_MATH = "Сравнение величин E2E";
const MOD_READ = "Главная мысль E2E";
const PARTS = ["math_1", "math_2", "analogies", "reading", "grammar"] as const;
const TOPIC = (part: string) => `e2ediag.${part}`;
const TOPIC_TITLE: Record<string, string> = {
  math_1: "E2E Сравнение дробей", math_2: "E2E Уравнения", analogies: "E2E Связи слов", reading: "E2E Главная мысль", grammar: "E2E Падежи",
};

let examId = "";
let lcId = "";
let checkBase = ""; // D5b: the reading module's lesson check
const CHECK_ITEMS = 4; // 4 × 0.5 (a lesson check's weight) > 1.5: enough to leave «не измерено»
const made: string[] = [];
const students: SeedUser[] = [];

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

/** A verified student through the API (18+, fake name). */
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

/** The diagnostic allow-list (`features.diagnostic.allowlist`) in the scratch SQLite database: no API sets it. */
function allowDiagnostic(ids: string[]) {
  const code = `
import json, sqlite3, sys, datetime
con = sqlite3.connect(sys.argv[1])
now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S.000000")
con.execute("insert or replace into platform_settings (key, value, updated_at) values (?, ?, ?)",
            ("features.diagnostic.allowlist", json.dumps({"user_ids": json.loads(sys.argv[2])}), now))
con.commit()
`;
  execFileSync("python3", ["-I", "-c", code, path.join(E2E_DIR, "e2e.db"), JSON.stringify(ids)], { encoding: "utf-8" });
}

async function allow(ids: string[]) {
  await api(seed().admin, "PUT", "/admin/features/exam-space", { user_ids: ids });
  allowDiagnostic(ids);
}

/** The synthetic form 1: 2 placeholder items per part (the bundle's JSONL rows, BUNDLE_FORMAT §9). */
function diagnosticRows() {
  const rows: Record<string, string>[] = [];
  let n = 0;
  for (const part of PARTS) {
    for (let i = 1; i <= 2; i += 1) {
      n += 1;
      const row: Record<string, string> = {
        section: part, topic: TOPIC_TITLE[part], difficulty: "medium", stem: "", column_a: "", column_b: "", option_a: "",
        option_b: "", option_c: "", option_d: "", option_e: "", correct_option: "", passage_text: "", image_url: "",
        explanation: `Пояснение ${n}`, diag_topic_id: TOPIC(part), slot: `${TOPIC(part)}#${i}`, q_num: String(n), origin: "synthetic",
      };
      if (part === "math_1") Object.assign(row, { column_a: `$\\frac{${n}}{${n + 1}}$`, column_b: `$\\frac{${n + 1}}{${n + 2}}$`, correct_option: "C" });
      else Object.assign(row, { stem: `Заготовка вопроса ${n}: выбери вариант`, option_a: "один", option_b: "два", option_c: "три", option_d: "четыре", correct_option: "B" });
      if (part === "reading") row.passage_text = "Заготовка текста для чтения.\nВторая строка текста, чтобы было что прочитать.";
      rows.push(row);
    }
  }
  return rows;
}

function diagnosticZip(): Buffer {
  const dir = path.join(E2E_DIR, `diag_${rand()}`);
  fs.mkdirSync(dir, { recursive: true });
  const manifest = { format: "ort-question-bundle", format_version: 1, kind: "diagnostic", form: 1, source_id: `diag_e2e_${rand()}`,
    language: "ru", questions_file: "questions.jsonl" };
  fs.writeFileSync(path.join(dir, "manifest.json"), JSON.stringify(manifest));
  fs.writeFileSync(path.join(dir, "questions.jsonl"), diagnosticRows().map((r) => JSON.stringify(r)).join("\n") + "\n");
  const out = path.join(dir, "form.zip");
  const code = `
import sys, zipfile, os
d, out = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(out, "w") as z:
    for name in ("manifest.json", "questions.jsonl"):
        z.write(os.path.join(d, name), "form/" + name)
`;
  execFileSync("python3", ["-I", "-c", code, dir, out]);
  return fs.readFileSync(out);
}

async function importDiagnostic(admin: SeedUser) {
  const form = new FormData();
  form.append("language", "ru");
  form.append("file", new Blob([new Uint8Array(diagnosticZip())], { type: "application/zip" }), "diag_e2e_f1.zip");
  const r = await fetch(`${seed().api}/api/v1/courses/${examId}/imports`, { method: "POST", headers: { Authorization: `Bearer ${admin.token}` }, body: form });
  const text = await r.text();
  expect(r.ok, text.slice(0, 500)).toBe(true);
  const rep = JSON.parse(text);
  expect(rep.diagnostic.blocks.map((b: { part: string }) => b.part)).toEqual([...PARTS]);
}

async function fresh(browser: Browser, viewport: { width: number; height: number }): Promise<Page> {
  const ctx = await browser.newContext({ viewport, locale: "ru-RU", timezoneId: "UTC", colorScheme: "light" });
  return ctx.newPage();
}

async function noSideScroll(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), "side scroll").toBeLessThanOrEqual(0);
}

async function shot(page: Page, name: string) {
  await noSideScroll(page);
  if (!SHOTS) return;
  fs.mkdirSync(SHOTS, { recursive: true });
  await settle(page);
  await page.waitForTimeout(300);
  const size = page.viewportSize();
  const width = size?.width ?? 0;
  await page.screenshot({ path: path.join(SHOTS, `${name}-${width}-ru.png`), fullPage: true, animations: "disabled", caret: "hide" });
  if (size && width === VIEWPORTS.desktop.width) { // the desktop run also shows 1920 (UX check, CLAUDE.md hard rule 10)
    await page.setViewportSize({ width: 1920, height: 1080 });
    await page.waitForTimeout(300);
    await noSideScroll(page);
    await page.screenshot({ path: path.join(SHOTS, `${name}-1920-ru.png`), fullPage: true, animations: "disabled", caret: "hide" });
    await page.setViewportSize(size);
    await page.waitForTimeout(150);
  }
}

/** D5b: the lesson check of the reading module, answered through the API (every answer wrong). */
async function answerCheck(student: SeedUser) {
  const st = (await api(student, "POST", `${checkBase}/attempts`, { language: "ru" })) as { id: string; items: { position: number }[] };
  let ts = 1000;
  const answers = st.items.map((it) => ({ position: it.position, response: { choice_id: "B" }, client_ts: (ts += 1) }));
  await api(student, "PUT", `/attempts/${st.id}/answers`, { answers });
  await api(student, "POST", `/attempts/${st.id}/submit`, {});
}

/** The band word of a plan topic, as the page writes it (`bandKey`). */
function bandWord(x: { band: string; lean: string | null; n_answers: number }): string {
  if (x.band === "mixed" && x.lean === "yes") return t("plan.band.likelyYes");
  if (x.band === "mixed" && x.lean === "no") return t("plan.band.likelyNo");
  if (x.band === "unknown") return t(x.n_answers > 0 ? "plan.band.fewAnswers" : "plan.band.unknown");
  return t(`plan.band.${x.band}`);
}

/** Starts the next block through the API and submits it without answers (unanswered is never wrong). */
async function finishBlockApi(student: SeedUser) {
  const out = await api(student, "POST", `/courses/${examId}/plan/diagnostic/start`);
  await api(student, "POST", `/attempts/${out.attempt.id}/submit`, {});
  return out;
}

const partRow = (page: Page, part: string) => page.locator(`[data-part="${part}"]`);
const ATTEMPT_URL = () => new RegExp(`/ru/courses/${examId}/attempts/([0-9a-f-]+)$`);
const attemptOf = (page: Page) => ATTEMPT_URL().exec(new URL(page.url()).pathname)?.[1] ?? "";
/** a «≈ N мин» text with any N */
const anyMinutes = (text: string) => new RegExp(text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace("999", "\\d+"));

/** The player's block header (Session A3): «Диагностика · Блок n из 5 · <часть>», no map, no flag, no timer. */
async function expectBlock(page: Page, n: number, part: string, items: number) {
  await page.waitForURL(ATTEMPT_URL());
  const bar = page.getByTestId("player-top-bar");
  await expect(bar).toContainText(`${t("plan.diag.kicker")} · ${t("plan.diag.block", { n, total: 5 })} · ${t(`exam.parts.${part}`)}`);
  await expect(page.getByTestId("block-progress").getByRole("progressbar", { name: t("plan.diag.progressLabel") })).toHaveAttribute("aria-valuemax", String(items));
  await expect(page.getByTestId("player-bottom-bar").locator("[aria-haspopup]")).toHaveCount(0); // no question map
  await expect(page.getByRole("button", { name: t("player.flag") })).toHaveCount(0); // no flag
  await expect(bar.getByText(t("player.timer.unlimited"))).toHaveCount(0); // no timer
}

/** Answers the block's questions in the player: `choice` picks the first option, `skip` presses «Далее» without one. */
async function answerOnScreen(page: Page, plan: ("choice" | "skip")[]) {
  for (let i = 0; i < plan.length; i += 1) {
    await expect(page.getByTestId("block-progress")).toContainText(t("plan.diag.position", { n: i + 1, total: plan.length }));
    if (plan[i] === "choice") {
      const radio = page.getByRole("radiogroup", { name: t("player.answers") }).getByRole("radio").first();
      const saved = page.waitForResponse((r) => /\/attempts\/[^/]+\/answers$/.test(r.url()) && r.request().method() === "PUT");
      await radio.click();
      await expect(radio).toHaveAttribute("aria-checked", "true");
      expect((await saved).ok()).toBe(true); // autosave
    }
    const next = page.getByTestId("player-bottom-bar").getByRole("button", { name: t("player.next"), exact: true });
    await expect(next).toBeEnabled(); // «Далее» is always allowed, with or without an answer
    await next.click();
  }
}

/** The block-end sheet after the block's last «Далее». */
const blockEnd = (page: Page, n: number) => page.getByRole("dialog", { name: t("plan.diag.blockDone", { n }) });

/** The top bar's «Сохранить и выйти» (an icon on phones) and its confirmation. */
async function saveAndExit(page: Page) {
  const wide = page.getByTestId("player-exit-wide");
  await (await wide.isVisible() ? wide : page.getByTestId("player-exit")).click();
  await page.getByRole("alertdialog").getByRole("button", { name: t("player.exit.button"), exact: true }).click();
  await page.waitForURL(new RegExp(`/ru/courses/${examId}$`));
}

test.describe.configure({ mode: "serial" });

test.beforeAll(async () => {
  test.setTimeout(180_000);
  const s = seed();
  const admin = s.admin;
  const list = { profile: "ort", topics: PARTS.map((p) => ({ key: TOPIC(p), part_key: p, title: { ru: TOPIC_TITLE[p], ky: TOPIC_TITLE[p], en: TOPIC_TITLE[p] }, diag_items: 2 })) };
  await api(admin, "POST", "/admin/taxonomy/ort/topics/import", list);
  const topics = (await api(admin, "GET", "/taxonomy/ort/topics?limit=100")).items as { id: string; key: string }[];
  const topicId = (part: string) => topics.find((x) => x.key === TOPIC(part))!.id;

  const ort = await api(admin, "GET", `/courses/${s.course_id}`);
  const exam = await api(admin, "POST", "/courses", {
    title: { ru: EXAM }, description: { ru: "Подготовка к экзамену: диагностика, уроки и пробные тесты." }, languages: ["ru"],
    default_language: "ru", organization_id: ort.organization_id, template_key: "ort",
  });
  examId = exam.id;
  made.push(examId);
  await api(admin, "POST", `/courses/${examId}/publish`);
  await api(admin, "PATCH", `/courses/${examId}`, { enrollment_mode: "open", visibility: "catalog", exam_family: "ort" });

  const lc = await api(admin, "POST", "/courses", { title: { ru: LC }, languages: ["ru"], default_language: "ru", organization_id: ort.organization_id });
  lcId = lc.id;
  made.unshift(lcId);
  // state A (one course per exam: the API makes no new link; production keeps linked courses until the data move)
  linkLessonCourse(lcId, examId);
  const stage = await api(admin, "POST", `/courses/${lcId}/stages`, { title: { ru: "Основа E2E" } });
  const mod = async (title: string, subject: string, part: string, lessons: string[]): Promise<string> => {
    const m = await api(admin, "POST", `/courses/${lcId}/modules`, { title: { ru: title }, published: true, subject, stage_id: stage.id });
    await api(admin, "PATCH", `/courses/${lcId}/modules/${m.id}`, { topics: [{ topic_id: topicId(part), role: "primary" }] });
    for (const title2 of lessons) {
      const pg = await api(admin, "POST", `/courses/${lcId}/pages`, { title: title2, language: "ru", body_md: `Текст урока: ${title2}.`, published: true });
      const it = await api(admin, "POST", `/courses/${lcId}/modules/${m.id}/items`, { kind: "page", page_id: pg.id, published: true, duration_s: 600 });
      await api(admin, "PATCH", `/courses/${lcId}/modules/${m.id}/items/${it.id}`, { topics: [{ topic_id: topicId(part), role: "primary" }] });
    }
    return m.id as string;
  };
  await mod(MOD_MATH, "math", "math_1", ["Как сравнивать дроби", "Сравнение с нулём"]);
  const readId = await mod(MOD_READ, "reading", "reading", ["Как найти главную мысль"]);
  // D5b: a lesson check at the end of the reading module, its questions on the reading topic (linked by the topic title)
  const quiz = await api(admin, "POST", `/courses/${lcId}/modules/${readId}/quiz`, { kind: "quiz", title: { ru: "Проверка E2E" }, quiz: { languages: ["ru"] } });
  const bank = await api(admin, "POST", `/courses/${lcId}/banks`, { title: "Банк E2E", default_language: "ru" });
  const qids: string[] = [];
  for (let n = 1; n <= CHECK_ITEMS; n += 1) {
    qids.push((await api(admin, "POST", `/courses/${lcId}/banks/${bank.id}/questions`, {
      type: "single_choice", language: "ru", stem: `Какая мысль главная ${n}`, section: "reading", topic: TOPIC_TITLE.reading,
      data: { choices: [{ id: "A", text: `верно ${n}` }, { id: "B", text: `неверно ${n}` }], correct: "A" },
    })).id);
  }
  checkBase = `/courses/${lcId}/assessments/${quiz.assessment_id}`;
  const sec = await api(admin, "POST", `${checkBase}/sections`, { title: { ru: "Часть 1" } });
  await api(admin, "POST", `${checkBase}/sections/${sec.id}/items/bulk`, { question_ids: qids });
  const draft = await api(admin, "GET", checkBase);
  await api(admin, "PATCH", checkBase, { draft_rev: draft.draft_rev, results_policy: "after_submit", show_correct_answers: true, placement: "lesson" });
  await api(admin, "POST", `${checkBase}/publish`, {});
  await api(admin, "POST", `/courses/${lcId}/publish`);
  await api(admin, "PATCH", `/courses/${lcId}`, { enrollment_mode: "open", visibility: "catalog" });
  await importDiagnostic(admin);
});

test.afterAll(async () => {
  await allow([]);
  for (const id of made) await api(seed().admin, "DELETE", `/courses/${id}`, undefined, [200, 204, 404]);
});

for (const vp of [VIEWPORTS.desktop, VIEWPORTS.phone]) {
  test(`onboarding → blocks in the player → block-end sheet → save and exit → resume at ${vp.width}`, async ({ browser }) => {
    test.setTimeout(240_000);
    const student = await registerApi(`e2e-diag-${vp.width}-${rand()}@example.com`, `Айбек Пробный ${vp.width}`);
    students.push(student);
    await allow(students.map((x) => x.profile.id));
    const page = await fresh(browser, vp);
    await signIn(page, student);

    // choose the exam in the catalog: «Сегодня» sends a new student to the onboarding
    await page.goto(`/ru/courses/catalog/${examId}`);
    await page.getByRole("button", { name: t("catalog.join"), exact: true }).click();
    await page.waitForURL(new RegExp(`/ru/courses/${examId}/start$`));
    await expect(page.getByRole("heading", { level: 1, name: t("plan.onboarding.title") })).toBeVisible();
    const blocks = page.getByRole("list", { name: t("plan.onboarding.blocksLabel") }).getByRole("listitem");
    await expect(blocks).toHaveCount(5);
    await expect(blocks.first()).toContainText(t("exam.parts.math_1"));
    await expect(page.getByRole("button", { name: t("plan.onboarding.start"), exact: true })).toHaveCount(1); // ONE primary
    const date = new Date(Date.now() + 120 * 86_400_000).toISOString().slice(0, 10);
    await page.getByLabel(t("plan.onboarding.dateLabel")).fill(date);
    await page.getByRole("radio", { name: new RegExp(t("plan.onboarding.hoursChips.h3")) }).click();
    await shot(page, "onboarding");

    // «Начать диагностику»: date and hours saved, block 1 opens at once (no screen between)
    const saved = page.waitForResponse((r) => r.url().includes(`/courses/${examId}/plan`) && r.request().method() === "PUT");
    await page.getByRole("button", { name: t("plan.onboarding.start"), exact: true }).click();
    expect((await saved).ok()).toBe(true);
    await page.waitForURL(ATTEMPT_URL()); // `/start/run` starts the block and replaces itself with the player
    await expectBlock(page, 1, "math_1", 2);
    await expect(page.getByText(t("player.comparison.columnA")).first()).toBeVisible(); // math_1: Column A / B, answers A–D
    // math_1 items have an empty stem (as on the ORT): the fixed legend А–Г is the four answer rows
    const answers = page.getByRole("radiogroup", { name: t("player.answers") }).getByRole("radio");
    await expect(answers).toHaveCount(4);
    for (const [i, k] of (["A", "B", "C", "D"] as const).entries()) await expect(answers.nth(i)).toContainText(t(`bank.types.comparison.labels.${k}`));
    await expect(page.getByText(t("player.comparison.columnB")).first()).toBeVisible();
    await shot(page, "player-comparison");
    const first = attemptOf(page);
    await answerOnScreen(page, ["choice", "choice"]); // both «A»: the key is «C» (weak topic)
    await expect(page.locator("[data-correctness]")).toHaveCount(0); // no verdict in the diagnostic

    // the block-end sheet: no score, nothing unanswered; «Продолжить: Математика 2 · ≈ 3 мин» or «Сохранить и выйти»
    const sheet1 = blockEnd(page, 1);
    await expect(sheet1).toBeVisible();
    await expect(sheet1.getByTestId("block-end-unanswered")).toHaveCount(0);
    await expect(sheet1.getByRole("button", { name: t("plan.diag.saveExit"), exact: true })).toBeVisible();
    await sheet1.getByRole("button", { name: t("plan.diag.continueNext", { part: t("exam.parts.math_2"), minutes: 3 }) }).click();

    // block 2 replaces block 1 in the player; «Далее» without an answer, then one answer
    await expect.poll(() => attemptOf(page)).not.toBe(first);
    await expectBlock(page, 2, "math_2", 2);
    await answerOnScreen(page, ["skip", "choice"]);
    const sheet2 = blockEnd(page, 2);
    await expect(sheet2.getByTestId("block-end-unanswered")).toHaveText(t("plan.diag.unansweredNote_one", { count: 1 }));
    await shot(page, "block-end-unanswered");
    await sheet2.getByRole("button", { name: t("plan.diag.saveExit"), exact: true }).click();
    await page.waitForURL(new RegExp(`/ru/courses/${examId}$`));

    // the plan: math_1 counted (both wrong: its module first in «С чего начать»), math_2 counted, 3 × «не измерено»
    await page.goto(`/ru/courses/${examId}/plan`);
    await expect(partRow(page, "math_1")).toContainText(t("plan.result.ofCount", { n: 0, total: 2 }));
    // the answered item's options are shuffled: right or wrong, the part is now counted (never «не измерено»)
    await expect(partRow(page, "math_2")).toContainText(new RegExp(t("plan.result.ofCount", { n: "[01]", total: 2 })));
    await expect(partRow(page, "math_2")).not.toContainText(t("plan.band.unknown"));
    for (const p of PARTS.slice(2)) await expect(partRow(page, p)).toContainText(t("plan.band.unknown"));
    await expect(page.locator("[data-part]").filter({ hasText: t("plan.band.unknown") })).toHaveCount(3);
    await expect(page.getByText(t("plan.result.leadStart", { module: MOD_MATH }))).toBeVisible();
    await expect(page.getByRole("link", { name: new RegExp(t("plan.result.openLesson", { n: 1 })) })).toBeVisible();
    await expect(page.getByText(t("plan.result.honesty"))).toBeVisible();
    await shot(page, "plan-partial");
    const plan = await api(student, "GET", `/courses/${examId}/plan`);
    expect(plan.diagnostic.state).toBe("partial");
    expect(plan.exam_date).toBe(date);
    expect(plan.weekly_minutes).toBe(210);

    // block 3 from its row: one answer, «Сохранить и выйти» from the top bar, then it resumes at the open question
    await partRow(page, "analogies").getByRole("link", { name: anyMinutes(t("plan.diag.takeBlock", { minutes: 999 })) }).click();
    await expectBlock(page, 3, "analogies", 2);
    const third = attemptOf(page);
    const firstPick = page.getByRole("radiogroup", { name: t("player.answers") }).getByRole("radio").first();
    const pickText = ((await firstPick.textContent()) ?? "").trim();
    const saved3 = page.waitForResponse((r) => /\/attempts\/[^/]+\/answers$/.test(r.url()) && r.request().method() === "PUT");
    await firstPick.click();
    expect((await saved3).ok()).toBe(true);
    await saveAndExit(page);
    await page.goto(`/ru/courses/${examId}/start/run`);
    await page.waitForURL(ATTEMPT_URL());
    expect(attemptOf(page)).toBe(third); // the open block resumes, no new attempt
    await expectBlock(page, 3, "analogies", 2);
    await expect(page.getByTestId("block-progress")).toContainText(t("plan.diag.position", { n: 2, total: 2 })); // the first open question
    await page.getByTestId("player-bottom-bar").getByRole("button", { name: t("player.prev"), exact: true }).click();
    await expect(page.getByRole("radiogroup", { name: t("player.answers") }).getByRole("radio", { checked: true })).toContainText(pickText);
    await answerOnScreen(page, ["skip", "choice"]); // question 1 keeps its answer; «Далее», then answer question 2
    const sheet3 = blockEnd(page, 3);
    await expect(sheet3.getByTestId("block-end-unanswered")).toHaveCount(0);
    await sheet3.getByRole("button", { name: anyMinutes(t("plan.diag.continueNext", { part: t("exam.parts.reading"), minutes: 999 })) }).click();

    // the reading block (passage) opens in the player and stays open
    await expect.poll(() => attemptOf(page)).not.toBe(third);
    await expectBlock(page, 4, "reading", 2);
    await expect(page.getByText("Заготовка текста для чтения.").first()).toBeVisible();
    await shot(page, "player-passage");
    // «Прогресс»: the «Темы» block from the plan (dots + band word)
    await page.goto(`/ru/courses/${examId}/progress`);
    const topicsBlock = page.getByRole("region", { name: t("plan.topics.title") });
    await expect(topicsBlock).toBeVisible();
    await expect(topicsBlock.getByRole("list", { name: t("plan.topics.of", { part: t("exam.parts.math_1") }) })).toContainText(TOPIC_TITLE.math_1);
    await expect(topicsBlock.getByText(t("plan.diag.notMeasured")).first()).toBeVisible();
    await expect(topicsBlock.getByRole("link", { name: t("plan.result.retake") })).toHaveCount(0); // one form: no retake
    await shot(page, "progress-topics");
    await page.goto(`/ru/courses/${examId}/plan`);
    await expect(page.getByRole("heading", { level: 1, name: t("plan.result.title") })).toBeVisible();
    await shot(page, "plan-more");
    await page.context().close();
  });
}

for (const [i, vp] of [VIEWPORTS.desktop, VIEWPORTS.phone].entries()) {
  test(`D5b: Сегодня nudge, Путь marks and folds, a lesson check moves a band at ${vp.width}`, async ({ browser }) => {
    test.setTimeout(180_000);
    const student = students[i];
    const page = await fresh(browser, vp);
    await signIn(page, student);

    // «Сегодня»: «Далее» stays the one primary card; the nudge under it names the blocks left; «×» hides it (7 days)
    await page.goto(`/ru/courses/${examId}`);
    const nudge = page.getByTestId("diag-nudge");
    await expect(nudge).toContainText(t("plan.today.nudgeBlocks_few", { count: 2 }));
    await expect(nudge.getByRole("link", { name: t("plan.today.continue") })).toHaveAttribute("href", `/ru/courses/${examId}/start/run`);
    // D5 polish: «Далее» from a plan module says why in one plain line (the weak topics, else the mark and the module)
    const space = await api(student, "GET", `/courses/${examId}/space`);
    const reason = page.getByTestId("next-reason");
    const why0 = space.next.plan as { mark: string; module_title: { ru?: string } | null; weak_topics: { ru?: string }[] } | undefined;
    if (!why0) {
      await expect(reason).toHaveCount(0);
    } else if (why0.weak_topics.length === 1) {
      await expect(reason).toHaveText(t("exam.next.reason.weakOne", { topic: why0.weak_topics[0].ru ?? "" }));
    } else if (why0.weak_topics.length > 1) {
      await expect(reason).toHaveText(t("exam.next.reason.weakMany", { topics: why0.weak_topics.map((x) => x.ru ?? "").join(", ") }));
    } else {
      await expect(reason).toContainText(why0.module_title?.ru ?? "");
    }
    await shot(page, "today-nudge");
    await nudge.getByRole("button", { name: t("plan.today.hide") }).click();
    await expect(nudge).toHaveCount(0);
    await page.reload();
    await expect(page.locator("#exam-next-title")).toBeVisible();
    await expect(page.getByTestId("diag-nudge")).toHaveCount(0);

    // «Путь»: the math module (both math_1 answers wrong) carries «Начните здесь»
    await page.goto(`/ru/courses/${examId}/path`);
    const startChip = page.locator('[data-mark="start_here"]');
    await expect(startChip).toHaveCount(1);
    await expect(startChip).toHaveText(t("plan.mark.start_here"));
    await shot(page, "path-marks");
    // the reason sheet in words
    await startChip.click();
    const why = page.getByRole("dialog", { name: t("plan.path.whyTitle", { mark: t("plan.mark.start_here") }) });
    await expect(why).toContainText(t("plan.path.why.start_here"));
    await expect(why).toContainText(TOPIC_TITLE.math_1);
    await page.keyboard.press("Escape");
    await expect(why).toBeHidden();

    // the student marks the reading module «знаю» (PUT /plan): it folds into «Уже знаете: 1 модуль · Показать»
    const path = await api(student, "GET", `/courses/${examId}/path`);
    const readMod = (path.courses[0].modules as { id: string; title: { ru: string } }[]).find((m) => m.title.ru === MOD_READ)!;
    await api(student, "PUT", `/courses/${examId}/plan`, { overrides: [{ module_id: readMod.id, mark: "known" }] });
    await page.reload();
    const fold = page.getByTestId("known-fold");
    await expect(fold).toContainText(t("plan.path.knownFold_one", { count: 1 }));
    await expect(page.locator(`#module-${readMod.id}`)).toBeHidden();
    await fold.click();
    await expect(page.locator(`#module-${readMod.id}`)).toBeVisible();
    const knownChip = page.locator(`#module-${readMod.id} [data-mark="known"]`);
    await expect(knownChip).toHaveText(t("plan.mark.known"));
    await shot(page, "path-fold-open");
    await knownChip.click();
    const sheet = page.getByRole("dialog", { name: t("plan.path.whyTitle", { mark: t("plan.mark.known") }) });
    await expect(sheet).toContainText(t("plan.path.why.knownByYou"));
    await shot(page, "path-chip-sheet");
    await sheet.getByRole("button", { name: t("plan.result.restore") }).click();
    await expect(sheet).toBeHidden();
    await expect(page.getByTestId("known-fold")).toHaveCount(0);
    await expect(page.locator(`#module-${readMod.id}`)).toBeVisible();

    // D5 row: a lesson check moves a topic band (reading: no final reading answer yet, so «не измерено» before)
    const before = (await api(student, "GET", `/courses/${examId}/plan`)).topics.find((x: { part: string }) => x.part === "reading");
    expect(before.band).toBe("unknown");
    expect(before.n_answers).toBe(0);
    await answerCheck(student);
    const after = (await api(student, "GET", `/courses/${examId}/plan`)).topics.find((x: { part: string }) => x.part === "reading");
    expect(after.band).not.toBe("unknown");
    expect(after.n_answers).toBe(CHECK_ITEMS);
    await page.goto(`/ru/courses/${examId}/progress`);
    const topics = page.getByRole("region", { name: t("plan.topics.title") });
    const reading = topics.getByRole("list", { name: t("plan.topics.of", { part: t("exam.parts.reading") }) });
    await expect(reading).toContainText(TOPIC_TITLE.reading);
    await expect(reading).toContainText(bandWord(after));
    await expect(reading).not.toContainText(t("plan.band.unknown"));
    // D5 polish: with the plan's «Темы» the parts drop their own topic lists (no second, contradicting wording)
    const partsCard = page.getByRole("region", { name: t("exam.progress.partsTitle") });
    await expect(partsCard).toBeVisible();
    await expect(partsCard.getByRole("list", { name: t("exam.progress.topicsOf", { part: t("exam.parts.reading") }) })).toHaveCount(0);
    await shot(page, "progress-after-check");
    await page.goto(`/ru/courses/${examId}/tests`);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await shot(page, "tests");
    await page.context().close();
  });
}

test("teacher: the student's plan summary on the person page; a student without the flag sees nothing new", async ({ browser }) => {
  test.setTimeout(120_000);
  const admin = seed().admin;
  const student = students[0];
  for (const vp of [VIEWPORTS.desktop, VIEWPORTS.phone]) {
    const page = await fresh(browser, vp);
    await signIn(page, admin);
    await page.goto(`/ru/courses/${examId}/people`);
    await page.getByRole("link", { name: student.name }).first().click();
    await page.waitForURL(new RegExp(`/ru/courses/${examId}/people/${student.profile.id}`));
    const summary = page.getByRole("region", { name: t("plan.staff.title") });
    await expect(summary).toBeVisible();
    await expect(summary).toContainText(t("plan.staff.blocks", { done: 3, total: 5 }));
    await expect(summary.getByRole("row")).toHaveCount(6); // header + five parts
    await shot(page, "teacher-plan");
    await page.context().close();
  }
  // flag off: the plan reads answer 404 and «Сегодня» stays «Сегодня»
  const off = await registerApi(`e2e-diag-off-${rand()}@example.com`, "Флаг Выключен");
  await api(off, "POST", `/courses/${examId}/join`, {});
  await api(off, "GET", `/courses/${examId}/plan`, undefined, [404]);
  await api(off, "POST", `/courses/${examId}/plan/diagnostic/start`, undefined, [404]);
  await api(seed().admin, "PUT", "/admin/features/exam-space", { user_ids: [...students.map((x) => x.profile.id), off.profile.id] });
  const page = await fresh(browser, VIEWPORTS.phone);
  await signIn(page, off);
  await page.goto(`/ru/courses/${examId}`);
  await expect(page.getByRole("heading", { level: 1, name: t("exam.tabs.today") })).toBeAttached();
  await page.waitForTimeout(800);
  expect(new URL(page.url()).pathname).toBe(`/ru/courses/${examId}`);
  await page.context().close();
});

const finishers: SeedUser[] = [];
for (const vp of [VIEWPORTS.desktop, VIEWPORTS.phone]) {
  test(`Session A3: the last block ends on the plan at ${vp.width}`, async ({ browser }) => {
    test.setTimeout(120_000);
    const student = await registerApi(`e2e-diag-last-${vp.width}-${rand()}@example.com`, `Последний Блок ${vp.width}`);
    finishers.push(student);
    await allow([...students, ...finishers].map((x) => x.profile.id));
    await api(student, "POST", `/courses/${examId}/join`, {});
    for (let i = 0; i < 4; i += 1) await finishBlockApi(student); // blocks 1–4 without answers
    const page = await fresh(browser, vp);
    await signIn(page, student);
    await page.goto(`/ru/courses/${examId}/start/run`);
    await expectBlock(page, 5, "grammar", 2);
    await answerOnScreen(page, ["skip", "skip"]);
    const sheet = blockEnd(page, 5);
    await expect(sheet.getByTestId("block-end-unanswered")).toHaveText(t("plan.diag.unansweredNote_few", { count: 2 }));
    await expect(sheet).toContainText(t("plan.diag.allDone"));
    await expect(sheet.getByTestId("block-end-continue")).toHaveCount(0);
    await sheet.getByRole("button", { name: t("plan.diag.seePlan"), exact: true }).click();
    await page.waitForURL(new RegExp(`/ru/courses/${examId}/plan$`));
    await expect(page.getByRole("heading", { level: 1, name: t("plan.result.title") })).toBeVisible();
    expect((await api(student, "GET", `/courses/${examId}/plan`)).diagnostic.state).toBe("done");
    await page.context().close();
  });
}
