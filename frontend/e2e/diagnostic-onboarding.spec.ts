import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { expect, test, type Browser, type Page } from "@playwright/test";
import { api, E2E_DIR, seed, settle, signIn, tr, VIEWPORTS, type SeedUser } from "./helpers";

/**
 * Diagnostic onboarding D5a (docs/phases/DIAGNOSTIC_ONBOARDING_DESIGN.md C.4, C.6; owner 2026-12-07: ONE «Начать
 * диагностику», a continuous block runner) in ru, at 1440 and 375 px. The diagnostic flag (`LMS_DIAGNOSTIC=allowlist`,
 * the default) is turned on for this spec's students only, by writing the allow-list row into the scratch database (there
 * is no API for it); the exam-space flag through `PUT /admin/features/exam-space`. Both lists are emptied afterwards.
 *
 * Content is synthetic (C.8: no real diagnostic item ever enters this repo): five `e2ediag.*` topics (one per part), an
 * ORT-template exam with a linked lesson course (a math module and a reading module, each with its topic as primary),
 * and a `kind: diagnostic` bundle of 10 placeholder items (2 per part; math_1 comparisons, reading on one passage) built
 * here and imported through `POST /courses/{exam}/imports`.
 *
 * Journey: catalog → join → «Сегодня» sends to the onboarding → date + hours → «Начать диагностику» → block 1 (both
 * answers wrong) → «Закончить сейчас → мой план» → the plan with 4 × «не измерено» and the math module in «С чего
 * начать» → «пройти блок» → block 2 («Не знаю — дальше» on one item, which stays unanswered) → the plan with 3 ×
 * «не измерено». Then (API) blocks 3 and the open reading block for the passage screen, «Прогресс» «Темы», and the
 * teacher's person page with the plan summary. Screens into $DIAG_SHOTS when set (ru, 375 and 1440).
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
  const width = page.viewportSize()?.width ?? 0;
  await page.screenshot({ path: path.join(SHOTS, `${name}-${width}-ru.png`), fullPage: true, animations: "disabled", caret: "hide" });
}

/** Answers the open block's items through the API and submits it (screens only). */
async function finishBlockApi(student: SeedUser) {
  const out = await api(student, "POST", `/courses/${examId}/plan/diagnostic/start`);
  const st = out.attempt as { id: string; items: { position: number; choice_order: string[] | null }[] };
  let ts = Date.now();
  const answers = st.items.map((it) => ({ position: it.position, response: { choice_id: (it.choice_order ?? ["A"])[0] }, client_ts: (ts += 1) }));
  await api(student, "PUT", `/attempts/${st.id}/answers`, { answers });
  await api(student, "POST", `/attempts/${st.id}/submit`, {});
  return out;
}

const partRow = (page: Page, part: string) => page.locator(`[data-part="${part}"]`);
const blockHeading = (page: Page, n: number, part: string) =>
  page.getByRole("heading", { level: 1, name: `${t("plan.diag.block", { n, total: 5 })} · ${t(`exam.parts.${part}`)}` });

/** Answers the runner's questions on screen: `choice` picks the first option, `skip` uses «Не знаю — дальше». */
async function answerOnScreen(page: Page, plan: ("choice" | "skip")[]) {
  for (let i = 0; i < plan.length; i += 1) {
    await expect(page.getByText(t("plan.diag.position", { n: i + 1, total: plan.length }), { exact: true })).toBeVisible();
    if (plan[i] === "choice") {
      const radio = page.getByRole("radiogroup", { name: t("player.answers") }).getByRole("radio").first();
      const saved = page.waitForResponse((r) => /\/attempts\/[^/]+\/answers$/.test(r.url()) && r.request().method() === "PUT");
      await radio.click();
      await expect(radio).toHaveAttribute("aria-checked", "true");
      expect((await saved).ok()).toBe(true); // autosave per answer
      if (i < plan.length - 1) await page.getByRole("button", { name: t("plan.diag.next"), exact: true }).click();
    } else {
      await page.getByRole("button", { name: t("plan.diag.dontKnow") }).click();
    }
  }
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
  await api(admin, "PATCH", `/courses/${lcId}`, { exam_course_id: examId });
  const stage = await api(admin, "POST", `/courses/${lcId}/stages`, { title: { ru: "Основа E2E" } });
  const mod = async (title: string, subject: string, part: string, lessons: string[]) => {
    const m = await api(admin, "POST", `/courses/${lcId}/modules`, { title: { ru: title }, published: true, subject, stage_id: stage.id });
    await api(admin, "PATCH", `/courses/${lcId}/modules/${m.id}`, { topics: [{ topic_id: topicId(part), role: "primary" }] });
    for (const title2 of lessons) {
      const pg = await api(admin, "POST", `/courses/${lcId}/pages`, { title: title2, language: "ru", body_md: `Текст урока: ${title2}.`, published: true });
      const it = await api(admin, "POST", `/courses/${lcId}/modules/${m.id}/items`, { kind: "page", page_id: pg.id, published: true, duration_s: 600 });
      await api(admin, "PATCH", `/courses/${lcId}/modules/${m.id}/items/${it.id}`, { topics: [{ topic_id: topicId(part), role: "primary" }] });
    }
  };
  await mod(MOD_MATH, "math", "math_1", ["Как сравнивать дроби", "Сравнение с нулём"]);
  await mod(MOD_READ, "reading", "reading", ["Как найти главную мысль"]);
  await api(admin, "POST", `/courses/${lcId}/publish`);
  await api(admin, "PATCH", `/courses/${lcId}`, { enrollment_mode: "open", visibility: "catalog" });
  await importDiagnostic(admin);
});

test.afterAll(async () => {
  await allow([]);
  for (const id of made) await api(seed().admin, "DELETE", `/courses/${id}`, undefined, [200, 204, 404]);
});

for (const vp of [VIEWPORTS.desktop, VIEWPORTS.phone]) {
  test(`onboarding → block 1 → finish now → plan → block 2 → plan updated at ${vp.width}`, async ({ browser }) => {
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
    await page.waitForURL(new RegExp(`/ru/courses/${examId}/start/run$`));
    await expect(blockHeading(page, 1, "math_1")).toBeVisible();
    await expect(page.getByText(t("player.comparison.columnA")).first()).toBeVisible(); // math_1: Column A / B, answers A–D
    // math_1 items have an empty stem (as on the ORT): the fixed legend А–Г is the four answer rows, as in the player
    const answers = page.getByRole("radiogroup", { name: t("player.answers") }).getByRole("radio");
    await expect(answers).toHaveCount(4);
    for (const [i, k] of (["A", "B", "C", "D"] as const).entries()) await expect(answers.nth(i)).toContainText(t(`bank.types.comparison.labels.${k}`));
    await expect(page.getByText(t("player.comparison.columnB")).first()).toBeVisible();
    await expect(page.locator('[data-testid="diag-stem"]')).toHaveCount(0); // no empty stem paragraph
    await expect(page.getByText(t("plan.diag.noFeedback"))).toBeVisible();
    await shot(page, "runner-comparison");
    await answerOnScreen(page, ["choice", "choice"]); // both «A»: the key is «C» (weak topic)
    await expect(page.locator('[data-correctness]')).toHaveCount(0); // no verdict in the runner
    await page.getByRole("button", { name: t("plan.diag.finishBlock") }).click();

    // the block-end sheet: no score; «Дальше: Математика 2» or «Закончить сейчас → мой план»
    const sheet = page.getByRole("dialog", { name: t("plan.diag.blockDone", { n: 1 }) });
    await expect(sheet).toBeVisible();
    await expect(sheet.getByRole("button", { name: t("plan.diag.continueNext", { part: t("exam.parts.math_2"), minutes: 3 }) })).toBeVisible();
    await shot(page, "block-end");
    await sheet.getByRole("button", { name: t("plan.diag.finishNow") }).click();

    // the plan: 4 × «не измерено», math_1 counted, its module first in «С чего начать»
    await page.waitForURL(new RegExp(`/ru/courses/${examId}/plan$`));
    await expect(partRow(page, "math_1")).toContainText(t("plan.result.ofCount", { n: 0, total: 2 }));
    for (const p of PARTS.slice(1)) await expect(partRow(page, p)).toContainText(t("plan.band.unknown"));
    await expect(page.locator("[data-part]").filter({ hasText: t("plan.band.unknown") })).toHaveCount(4);
    await expect(page.getByText(t("plan.result.leadStart", { module: MOD_MATH }))).toBeVisible();
    await expect(page.getByRole("link", { name: new RegExp(t("plan.result.openLesson", { n: 1 })) })).toBeVisible();
    await expect(page.getByText(t("plan.result.honesty"))).toBeVisible();
    await shot(page, "plan-partial");

    // continue with block 2 from its row; one item «Не знаю — дальше» (it stays unanswered and the submit is fine)
    await partRow(page, "math_2").getByRole("link", { name: new RegExp(t("plan.diag.takeBlock", { minutes: 3 })) }).click();
    await page.waitForURL(new RegExp(`/ru/courses/${examId}/start/run$`));
    await expect(blockHeading(page, 2, "math_2")).toBeVisible();
    await answerOnScreen(page, ["skip", "choice"]);
    await expect(page.getByText(t("plan.diag.unansweredNote_one", { count: 1 }))).toBeVisible();
    await page.getByRole("button", { name: t("plan.diag.finishBlock") }).click();
    await page.getByRole("dialog", { name: t("plan.diag.blockDone", { n: 2 }) }).getByRole("button", { name: t("plan.diag.finishNow") }).click();
    await page.waitForURL(new RegExp(`/ru/courses/${examId}/plan$`));
    // the answered item's options are shuffled: right or wrong, the part is now counted (never «не измерено»)
    await expect(partRow(page, "math_2")).toContainText(new RegExp(t("plan.result.ofCount", { n: "[01]", total: 2 })));
    await expect(partRow(page, "math_2")).not.toContainText(t("plan.band.unknown"));
    for (const p of PARTS.slice(2)) await expect(partRow(page, p)).toContainText(t("plan.band.unknown"));
    await expect(page.locator("[data-part]").filter({ hasText: t("plan.band.unknown") })).toHaveCount(3);
    const plan = await api(student, "GET", `/courses/${examId}/plan`);
    expect(plan.diagnostic.state).toBe("partial");
    expect(plan.exam_date).toBe(date);
    expect(plan.weekly_minutes).toBe(210);

    // screens: the passage block (block 3 through the API, then the open reading block resumes on screen)
    await finishBlockApi(student);
    await page.goto(`/ru/courses/${examId}/start/run`);
    await expect(blockHeading(page, 4, "reading")).toBeVisible();
    await expect(page.getByText("Заготовка текста для чтения.")).toBeVisible();
    await shot(page, "runner-passage");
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
