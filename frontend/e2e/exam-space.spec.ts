import fs from "node:fs";
import path from "node:path";
import { expect, test, type Browser, type Page } from "@playwright/test";
import { acceptPolicies, api, E2E_DIR, seed, settle, tr, VIEWPORTS, type Lang, type SeedUser } from "./helpers";

/**
 * Exam space E2 (docs/designs/exam-space.md B.1-B.3, C.4; owner answers Q3, Q5, Q7, Q10): the journey of a new
 * student, at 1440 and 375 px (one course per exam: the lessons live in the exam course itself, no flag):
 * sign-up → catalog → the exam's landing → «Записаться» → «Сегодня» (the exam frame with five tabs, «Далее» naming the
 * first lesson, the empty mock card, the parts strip in the server's order, the forecast hint) → «Уроки» (the exam's
 * own plan, its block `#c-{exam}`) → the first lesson inside the exam frame with «Уроки» current → back to «Уроки».
 * The sidebar shows «Мои экзамены» above «Мои курсы». Old address (redesign S1): the exam's `/path` → `/lessons`
 * (query kept).
 *
 * E3 «Прогресс» (B.4, B.5, Q4, Q5, Q9): after the student answers a lesson check of the analogies module (12 questions,
 * 8 right, two topics) through the API: the tab with five part rows in the server's order (Аналогии 67 %, its topics
 * weakest first), the forecast hint, «Повторить ошибки» of a part → the Повторение tab (redesign S1, `/review`) with
 * the mistakes of that section; `/analytics` → `/progress`, `/saved?tab=mistakes` → `/review?tab=mistakes`, the old
 * block link `/progress?tab=mistakes#review` → `/review?tab=mistakes`. At 360 px the five tabs fit in ru and ky.
 *
 * The exam (a platform ORT-template course with its lessons) is made here and deleted afterwards. Screens (ru: Сегодня,
 * Уроки, Повторение and Прогресс at 375, 1440, 1920; ky: Сегодня, Уроки, Повторение at 360, Сегодня and Прогресс at
 * 375) into $EXAM_SPACE_SHOTS when set.
 */

const L: Lang = "ru";
const t = (key: string, vars: Record<string, string | number> = {}) => tr(L, key, vars);
const SHOTS = process.env.EXAM_SPACE_SHOTS;
const PASSWORD = `e2e-${Math.random().toString(36).slice(2)}-pass`;
const rand = () => Math.random().toString(36).slice(2, 8);

const EXAM = `ОРТ Пространство E2E ${rand()}`;
const STAGE = "Основа E2E";
const MOD_A = "Аналогии: связи E2E";
const MOD_B = "Чтение: главная мысль E2E";
const LESSON_1 = "Синонимы и антонимы в парах";
const LESSON_2 = "Пять типов связей";
const LESSON_3 = "Главная мысль текста";
const CHECK = "Проверка: аналогии E2E";
const CHECK_RIGHT = 8; // of CHECK_ITEMS answered right
const CHECK_ITEMS = 12;
const TOPIC_SYN = "Синонимы E2E";
const TOPIC_ANT = "Антонимы E2E";

let examId = "";
let checkBase = ""; // the lesson check's assessment path (E3)

type Started = { id: string; items: { position: number }[] };

/** E3: the student answers the analogies lesson check through the API (the first `CHECK_RIGHT` right). */
async function answerCheck(student: SeedUser) {
  const st = (await api(student, "POST", `${checkBase}/attempts`, { language: "ru" })) as Started;
  let ts = 1000;
  const answers = st.items.map((it) => ({
    position: it.position, response: { choice_id: it.position <= CHECK_RIGHT ? "A" : "B" }, flagged: it.position === CHECK_ITEMS,
    client_ts: (ts += 1),
  }));
  await api(student, "PUT", `/attempts/${st.id}/answers`, { answers });
  await api(student, "POST", `/attempts/${st.id}/submit`, {});
}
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
  await acceptPolicies(page);
  await page.getByRole("button", { name: t("auth.signUpButton") }).click();
  await expect(page.getByRole("heading", { name: t("auth.verify.title") })).toBeVisible();
  await page.getByLabel(t("auth.verify.codeLabel")).fill(await emailCode(email));
  await page.getByRole("button", { name: t("auth.verify.button") }).click();
  await page.waitForURL(new RegExp(`/${L}/courses/catalog`));
}

/** The signed-in page's own token (from the device storage) as a SeedUser for the API helper. */
async function pageUser(page: Page): Promise<SeedUser> {
  const token = await page.evaluate(() => localStorage.getItem("ort_token") ?? "");
  const user = { email: "", name: "", token } as SeedUser;
  user.profile = await api(user, "GET", "/auth/me");
  return user;
}

async function noSideScroll(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), "side scroll").toBeLessThanOrEqual(0);
}

const examNav = (page: Page) => page.getByRole("navigation", { name: t("exam.tabs.label") });

/** UI_CONTRACT §4: every tab label is shown whole (no clipping, no ellipsis) and the strip does not scroll. */
async function tabsFit(page: Page, lang: Lang = L) {
  const nav = page.getByRole("navigation", { name: tr(lang, "exam.tabs.label") });
  const clipped = await nav.evaluate((el) => {
    const bad: string[] = [];
    if (el.scrollWidth > el.clientWidth + 1) bad.push("strip scrolls");
    el.querySelectorAll("a span").forEach((s) => { if (s.scrollWidth > s.clientWidth + 1) bad.push(`${s.textContent} ${s.scrollWidth}/${s.clientWidth}`); });
    return bad;
  });
  expect(clipped, "tab labels fit").toEqual([]);
}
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

  // one course per exam: the lessons, the stage and the lesson check live in the exam course itself
  const stage = await api(admin, "POST", `/courses/${examId}/stages`, { title: { ru: STAGE } });
  const mod = async (title: string, subject: string) =>
    (await api(admin, "POST", `/courses/${examId}/modules`, { title: { ru: title }, published: true, subject, stage_id: stage.id })).id as string;
  const lesson = async (m: string, title: string, minutes: number) => {
    const pg = await api(admin, "POST", `/courses/${examId}/pages`, { title, language: "ru", body_md: `Текст урока: ${title}.`, published: true });
    await api(admin, "POST", `/courses/${examId}/modules/${m}/items`, { kind: "page", page_id: pg.id, published: true, duration_s: minutes * 60 });
  };
  const a = await mod(MOD_A, "analogies");
  await lesson(a, LESSON_1, 10);
  await lesson(a, LESSON_2, 12);
  const b = await mod(MOD_B, "reading");
  await lesson(b, LESSON_3, 9);
  // E3: a lesson check at the end of the analogies module (questions of the analogies section, two topics)
  const quiz = await api(admin, "POST", `/courses/${examId}/modules/${a}/quiz`, { kind: "quiz", title: { ru: CHECK }, quiz: { languages: ["ru"] } });
  const bank = await api(admin, "POST", `/courses/${examId}/banks`, { title: "Банк E2E", default_language: "ru" });
  const qids: string[] = [];
  for (let n = 1; n <= CHECK_ITEMS; n += 1) {
    qids.push((await api(admin, "POST", `/courses/${examId}/banks/${bank.id}/questions`, {
      type: "single_choice", language: "ru", stem: `Подберите пару к слову ${n}`, section: "analogies",
      topic: n <= CHECK_ITEMS / 2 ? TOPIC_SYN : TOPIC_ANT, // the first half right, the second mostly wrong
      data: { choices: [{ id: "A", text: `верно ${n}` }, { id: "B", text: `неверно ${n}` }], correct: "A" },
    })).id);
  }
  checkBase = `/courses/${examId}/assessments/${quiz.assessment_id}`;
  const sec = await api(admin, "POST", `${checkBase}/sections`, { title: { ru: "Часть 1" } });
  await api(admin, "POST", `${checkBase}/sections/${sec.id}/items/bulk`, { question_ids: qids });
  const draft = await api(admin, "GET", checkBase);
  await api(admin, "PATCH", checkBase, { draft_rev: draft.draft_rev, results_policy: "after_submit", show_correct_answers: true, placement: "lesson" });
  await api(admin, "POST", `${checkBase}/publish`, {});
});

test.afterAll(async () => {
  for (const id of made) await api(seed().admin, "DELETE", `/courses/${id}`, undefined, [200, 204, 404]);
});

for (const vp of [VIEWPORTS.desktop, VIEWPORTS.phone]) {
  test(`journey at ${vp.width}: sign-up → catalog → exam → Сегодня → Уроки → lesson → back`, async ({ browser }) => {
    test.setTimeout(240_000);
    const page = await fresh(browser, vp);
    await signUp(page, `e2e-exam-space-${vp.width}-${rand()}@example.com`);
    const me = await pageUser(page);

    // catalog → the exam's landing → «Записаться» → the exam
    await page.goto(`/${L}/courses/catalog/${examId}`);
    await page.getByRole("button", { name: t("catalog.join"), exact: true }).click();
    await page.waitForURL(new RegExp(`/${L}/courses/${examId}$`));

    // «Сегодня»: the exam frame, five tabs, Сегодня current, the «Далее» card names the first lesson
    await expect(examNav(page)).toBeVisible();
    await expect(examNav(page).getByRole("link")).toHaveText([t("exam.tabs.today"), t("exam.tabs.lessons"), t("exam.tabs.tests"), t("exam.tabs.review"), t("exam.tabs.progress")]);
    await tabsFit(page);
    await expect(tab(page, "today")).toHaveAttribute("aria-current", "page");
    await expect(page.getByRole("navigation", { name: t("course.tabs.label") })).toHaveCount(0); // no CourseFrame
    await expect(page.getByRole("heading", { level: 1, name: t("exam.tabs.today") })).toBeAttached();
    const next = page.getByRole("region", { name: LESSON_1 });
    await expect(next).toBeVisible();
    await expect(next.getByRole("link", { name: t("exam.next.action.lesson") })).toHaveCount(1); // one primary button
    await expect(page.getByText(t("exam.mock.empty"))).toBeVisible(); // no mock published: no button
    await expect(page.getByRole("region", { name: t("exam.mock.title") }).getByRole("link")).toHaveCount(0);
    await expect(page.getByText(t("exam.strip.subtitle"))).toBeVisible();
    const parts = page.getByRole("region", { name: t("exam.strip.title") }).getByRole("listitem");
    await expect(parts).toHaveCount(5);
    await expect(parts.first()).toContainText(t("exam.parts.math_1"));
    await expect(parts.first()).toContainText(t("exam.strip.noAnswers"));
    // redesign slice 3: the exam's title heads the frame at every width (the top bar no longer names it)
    await expect(page.locator("main#main header").first()).toContainText(EXAM);
    await noSideScroll(page);
    await shot(page, "today", vp.width >= 1024 ? [1440, 1920] : [375]);

    // «Уроки»: the exam's own plan in its block
    await tab(page, "lessons").click();
    await page.waitForURL(new RegExp(`/${L}/courses/${examId}/lessons$`));
    await expect(tab(page, "lessons")).toHaveAttribute("aria-current", "page");
    await expect(page.getByRole("heading", { level: 1, name: t("exam.tabs.lessons") })).toBeAttached();
    await expect(page.locator(`#c-${examId}`)).toBeVisible();
    // redesign S4: the grid groups modules by part (stages are not shown); «Далее» is the first lesson's module
    await expect(page.locator("#part-analogies")).toBeVisible();
    await expect(page.locator('[data-testid="module-row"][data-next]')).toContainText(MOD_A);
    await noSideScroll(page);
    await shot(page, "lessons", vp.width >= 1024 ? [1440, 1920] : [375]);
    if (vp.width < 1024) await page.setViewportSize(vp);

    // the first lesson opens inside the exam frame with Уроки current, then back
    await page.locator(`#c-${examId}`).getByRole("link", { name: new RegExp(LESSON_1) }).click();
    await page.waitForURL(new RegExp(`/${L}/courses/${examId}/modules/[^/]+/items/[^/]+`));
    await expect(examNav(page)).toBeVisible();
    await expect(tab(page, "lessons")).toHaveAttribute("aria-current", "page");
    await expect(page.getByRole("heading", { level: 1, name: LESSON_1 })).toBeVisible();
    await noSideScroll(page);
    await page.goBack();
    await page.waitForURL(new RegExp(`/${L}/courses/${examId}/lessons`));
    await expect(page.locator(`#c-${examId}`)).toBeVisible();

    // old address (query kept: the `?subject=` filter)
    await page.goto(`/${L}/courses/${examId}/path?subject=x`);
    await page.waitForURL(new RegExp(`/${L}/courses/${examId}/lessons\\?subject=x$`));
    await expect(tab(page, "lessons")).toHaveAttribute("aria-current", "page");

    // «Прогресс» (E3): the student answers the lesson check, then opens the tab
    await answerCheck(me);
    await page.goto(`/${L}/courses/${examId}`);
    await tab(page, "progress").click();
    await page.waitForURL(new RegExp(`/${L}/courses/${examId}/progress$`));
    await expect(tab(page, "progress")).toHaveAttribute("aria-current", "page");
    await expect(page.getByRole("heading", { level: 1, name: t("exam.tabs.progress") })).toBeAttached();
    const rows = page.getByRole("region", { name: t("exam.progress.partsTitle") }).locator(":scope > ul > li");
    await expect(rows).toHaveCount(5);
    await expect(rows.first()).toContainText(t("exam.parts.math_1"));
    const analogies = rows.filter({ hasText: t("exam.parts.analogies") });
    await expect(analogies).toContainText(`${Math.round((CHECK_RIGHT / CHECK_ITEMS) * 100)} %`);
    await expect(analogies.getByRole("list", { name: t("exam.progress.topicsOf", { part: t("exam.parts.analogies") }) })
      .getByRole("listitem")).toHaveText([new RegExp(TOPIC_ANT), new RegExp(TOPIC_SYN)]); // weakest first
    await expect(page.getByText(t("exam.forecast.none"))).toBeVisible();
    // redesign S1: Повторение left Прогресс (UI_CONTRACT §6)
    await expect(page.getByRole("tab", { name: t("student.saved.tabs.saved") })).toHaveCount(0);
    await noSideScroll(page);
    await shot(page, "progress", vp.width >= 1024 ? [1440, 1920] : [375]);
    if (vp.width < 1024) await page.setViewportSize(vp);
    // «Повторить ошибки» only where the part has open mistakes
    await expect(page.getByRole("link", { name: new RegExp(t("exam.progress.repeatMistakes")) })).toHaveCount(1);
    await analogies.getByRole("link", { name: new RegExp(t("exam.progress.repeatMistakes")) }).click();
    await page.waitForURL(new RegExp(`/${L}/courses/${examId}/review\\?tab=mistakes&section=analogies$`));
    await expect(tab(page, "review")).toHaveAttribute("aria-current", "page");
    await expect(page.getByRole("heading", { level: 1, name: t("exam.tabs.review") })).toBeAttached();
    const review = page.getByRole("main");
    await expect(review.getByRole("tab", { name: t("student.saved.tabs.mistakes") })).toHaveAttribute("aria-selected", "true");
    await expect(review.getByText(t("sections.analogies")).first()).toBeVisible(); // the filter chip
    await expect(review.getByRole("link", { name: t("progress.mistakes.viewAttempt") })).toHaveCount(CHECK_ITEMS - CHECK_RIGHT);
    await noSideScroll(page);
    await shot(page, "review", vp.width >= 1024 ? [1440, 1920] : [375]);
    if (vp.width < 1024) await page.setViewportSize(vp);
    // the tab itself: Отмеченные first, no filter
    await tab(page, "review").click();
    await page.waitForURL(new RegExp(`/${L}/courses/${examId}/review$`));
    await expect(review.getByRole("tab", { name: t("student.saved.tabs.saved") })).toHaveAttribute("aria-selected", "true");
    // the forecast state (Q4 label and its basis): the read answered with a band and two released mocks (screens only
    // need a full mock, which this spec does not take)
    const progressRead = new RegExp(`/api/v1/courses/${examId}/progress(\\?|$)`); // `?lang=` (G2 topic titles)
    await page.route(progressRead, async (route) => {
      const res = await route.fetch();
      const body = await res.json();
      const at = (d: number) => new Date(Date.now() - d * 86_400_000).toISOString();
      const point = (d: number, value: number) => ({ attempt_id: `${d}`, assessment_id: "x", title: { ru: "Пробный ОРТ" }, at: at(d), value });
      await route.fulfill({ response: res, json: { ...body, forecast: { low: 150, high: 180, based_on: 2, newest_at: at(3) },
        history: [point(20, 148), point(3, 171)], goal: { ...body.goal, target_score: 190 } } });
    });
    await page.goto(`/${L}/courses/${examId}/progress`);
    await expect(page.getByText(t("exam.forecast.label", { low: 150, high: 180 }))).toBeVisible();
    await page.getByRole("button", { name: t("exam.forecast.howTitle") }).click();
    await expect(page.getByText(t("exam.forecast.help", { mocks: 3, days: 60, one: 15, min: 10 }))).toBeVisible();
    await noSideScroll(page);
    await shot(page, "progress-forecast", vp.width >= 1024 ? [1440] : [375]);
    if (vp.width < 1024) await page.setViewportSize(vp);
    await page.unroute(progressRead);

    // old addresses of Прогресс (query kept)
    await page.goto(`/${L}/courses/${examId}/analytics`);
    await page.waitForURL(new RegExp(`/${L}/courses/${examId}/progress$`));
    await page.goto(`/${L}/courses/${examId}/saved?tab=mistakes`);
    await page.waitForURL(new RegExp(`/${L}/courses/${examId}/review\\?tab=mistakes$`));
    await expect(review.getByRole("tab", { name: t("student.saved.tabs.mistakes") })).toHaveAttribute("aria-selected", "true");
    // an old link to the Повторение block of Прогресс lands on the tab
    await page.goto(`/${L}/courses/${examId}/progress?tab=mistakes#review`);
    await page.waitForURL(new RegExp(`/${L}/courses/${examId}/review\\?tab=mistakes$`));
    await expect(tab(page, "review")).toHaveAttribute("aria-current", "page");
    await page.goto(`/${L}/courses/${examId}/progress#review`);
    await page.waitForURL(new RegExp(`/${L}/courses/${examId}/review$`));

    if (vp.width < 1024) {
      // UI_CONTRACT §4: the five tabs fit at 360 px in ru and ky, nothing scrolls sideways
      await page.setViewportSize({ width: 360, height: 760 });
      for (const lang of ["ru", "ky"] as const) {
        await page.goto(`/${lang}/courses/${examId}/review`);
        await expect(page.getByRole("navigation", { name: tr(lang, "exam.tabs.label") })
          .getByRole("link", { name: tr(lang, "exam.tabs.review"), exact: true })).toHaveAttribute("aria-current", "page");
        await tabsFit(page, lang);
        await noSideScroll(page);
      }
      await page.setViewportSize(vp);
    }
    if (vp.width < 1024 && SHOTS) {
      await page.goto(`/ky/courses/${examId}`);
      await expect(page.getByRole("navigation", { name: tr("ky", "exam.tabs.label") })
        .getByRole("link", { name: tr("ky", "exam.tabs.today"), exact: true })).toHaveAttribute("aria-current", "page");
      await shot(page, "today", [360, 375], "ky");
      await page.goto(`/ky/courses/${examId}/lessons`);
      await expect(page.locator(`#c-${examId}`)).toBeVisible();
      await shot(page, "lessons", [360], "ky");
      await page.goto(`/ky/courses/${examId}/review?tab=mistakes`);
      await expect(page.getByRole("main").getByRole("link", { name: tr("ky", "progress.mistakes.viewAttempt") }).first()).toBeVisible();
      await shot(page, "review", [360], "ky");
      await page.goto(`/ky/courses/${examId}/progress`);
      await expect(page.getByRole("region", { name: tr("ky", "exam.progress.partsTitle") })).toBeVisible();
      await shot(page, "progress", [375], "ky");
    }
    await page.context().close();
  });
}
