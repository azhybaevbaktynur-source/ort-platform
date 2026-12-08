import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { expect, test, type Browser, type BrowserContext, type Page } from "@playwright/test";
import { api, E2E_DIR, seed, settle, signIn, tr, type SeedUser } from "./helpers";

/**
 * Step 3c S2 (docs/phases/LANDING_DESIGN.md §2, §4): records the four real phone screens of the landing page into
 * `public/landing/{today,path,player,result}-{en,ky,ru}.webp` (750 x 1500, each <= 40 kB). Skipped unless
 * RECORD_LANDING=1. Build the frontend first (docs/phases/ORT_BASELINE/README.md, "Run"), then one command:
 *
 *   cd frontend && RECORD_LANDING=1 E2E_WEB_DIR=<build dir> E2E_PYTHON=<backend venv python> npx playwright test e2e/landing-screens.spec.ts
 *
 * The harness starts its own scratch backend and frontend. Needs system `python3` with Pillow (e2e/landing_webp.py).
 * Commit the new files. Fictional data only: the student of `seed_landing` (Айбек Осмонов) in the suite's ORT (Russian)
 * course. The exam space screens need the rollout flag on for that student and a lesson course linked to the exam: both
 * are set here (the allow-list gets the student, then goes back to what it was; the lesson course is deleted after), so
 * no other spec sees them. The student starts the suite's ORT exam (the player on the first comparison question), then
 * finishes it through the API with about three answers in four right (the result with the scaled score).
 */

const RECORD = process.env.RECORD_LANDING === "1";
const PNG_DIR = path.join(E2E_DIR, "landing-png");
const OUT_DIR = path.resolve(__dirname, "../public/landing");
const LANGS = ["en", "ky", "ru"] as const;
type L3 = (typeof LANGS)[number];

// a phone (MOBILE_REVIEW §3): 375 CSS px, recorded at 2x = 750 px wide
const VIEWPORT = { width: 375, height: 750 };
const SCALE = 2;

const tri = (ru: string, ky: string, en: string) => ({ ru, ky, en });

// the suite's ORT exams are named «ОРТ E2E …»; only their display strings change, in the browser, for the screenshots
const SHOW: Record<L3, [string, string][]> = {
  en: [["ОРТ E2E staff", "ORT practice test, version 2"], ["ОРТ E2E", "ORT practice test"]],
  ky: [["ОРТ E2E staff", "ЖРТ сынамыгы, 2-вариант"], ["ОРТ E2E", "ЖРТ сынамыгы"]],
  ru: [["ОРТ E2E staff", "Пробный ОРТ, вариант 2"], ["ОРТ E2E", "Пробный ОРТ"]],
};

const LC = tri("Подготовка к ОРТ: основа", "ЖРТга даярдык: негиз", "ORT preparation: the basics");
const STAGE = tri("Основа", "Негиз", "The basics");
const MODULES = [
  { title: tri("Аналогии: типы связей", "Аналогиялар: байланыштын түрлөрү", "Analogies: kinds of links"), subject: "analogies",
    lessons: [tri("Синонимы и антонимы", "Синонимдер жана антонимдер", "Synonyms and antonyms"),
              tri("Часть и целое", "Бөлүк жана бүтүн", "Part and whole")] },
  { title: tri("Чтение: главная мысль", "Окуу: негизги ой", "Reading: the main idea"), subject: "reading",
    lessons: [tri("Как найти главную мысль", "Негизги ойду кантип табуу керек", "How to find the main idea")] },
  { title: tri("Математика: сравнение величин", "Математика: чоңдуктарды салыштыруу", "Maths: comparing quantities"), subject: "math",
    lessons: [tri("Сравнение дробей", "Бөлчөктөрдү салыштыруу", "Comparing fractions")] },
];

const student = () => (seed() as unknown as { landing: { student: SeedUser } }).landing.student;
let lcId = "";
let savedAllow: string[] = [];
let attemptPath = "";

async function open(browser: Browser, user: SeedUser, lang: L3): Promise<{ ctx: BrowserContext; page: Page }> {
  const ctx = await browser.newContext({
    viewport: VIEWPORT, deviceScaleFactor: SCALE, isMobile: true, hasTouch: true,
    locale: lang === "en" ? "en-US" : "ru-RU", timezoneId: "Asia/Bishkek", colorScheme: "light",
  });
  await ctx.route("**/api/v1/**", async (route) => {
    if (route.request().method() !== "GET") return route.continue();
    const res = await route.fetch();
    let body = await res.text();
    for (const [from, to] of SHOW[lang]) body = body.split(from).join(to);
    await route.fulfill({ response: res, body });
  });
  const page = await ctx.newPage();
  await signIn(page, user);
  await page.addInitScript((l) => { window.localStorage.setItem("ort_preferred_language", l); }, lang);
  return { ctx, page };
}

async function shoot(page: Page, name: string, lang: L3): Promise<void> {
  await settle(page);
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(PNG_DIR, `${name}-${lang}.png`), animations: "disabled", caret: "hide" });
}

const ORT_SECTIONS = ["math_1", "math_2", "analogies", "reading", "grammar"]; // the fixed ORT order (seed `picks` keys)

/** The rest of the attempt through the API: every section in order, about three in four answers right (seed `keys`). */
async function finish(user: SeedUser, attemptId: string) {
  const s = seed();
  const st = await api(user, "GET", `/attempts/${attemptId}`);
  const sections = [...st.sections].sort((a: { pos: number }, b: { pos: number }) => a.pos - b.pos);
  let ts = 5000;
  let n = 0;
  for (const sec of sections) {
    const content = await api(user, "GET", `/attempts/${attemptId}/content?section=${sec.pos}`);
    const items = st.items.filter((i: { section_pos: number }) => i.section_pos === sec.pos)
      .sort((a: { position: number }, b: { position: number }) => a.position - b.position);
    const qids: string[] = s.picks[ORT_SECTIONS[sec.pos - 1]] ?? []; // the attempt names sections by position only
    const answers = items.map((it: { position: number; qv: string; choice_order?: string[] }, i: number) => {
      const q = content.questions[it.qv];
      const key = s.keys[qids[i]];
      const right = n++ % 4 !== 3;
      const idx = key ? (right ? key.correct : (key.correct + 1) % key.choices) : 0;
      ts += 1;
      if (q.type === "comparison") return { position: it.position, response: { choice: "ABCD"[idx] }, client_ts: ts };
      const order: string[] = it.choice_order ?? q.data.choices.map((c: { id: string }) => c.id);
      return { position: it.position, response: { choice_id: order[idx] }, client_ts: ts };
    });
    await api(user, "PUT", `/attempts/${attemptId}/answers`, { answers });
    if (sec.pos < sections.length) await api(user, "POST", `/attempts/${attemptId}/sections/${sec.pos}/close`, {});
  }
  await api(user, "POST", `/attempts/${attemptId}/submit`, {});
}

test.describe("landing page screens", () => {
  test.skip(!RECORD, "set RECORD_LANDING=1");
  test.describe.configure({ mode: "serial" });

  test.beforeAll(async () => {
    test.setTimeout(120_000);
    fs.rmSync(PNG_DIR, { recursive: true, force: true });
    fs.mkdirSync(PNG_DIR, { recursive: true });
    const s = seed();
    const admin = s.admin;
    // the lesson course of the exam's Путь (as exam-space.spec.ts builds one), in three languages
    const ort = await api(admin, "GET", `/courses/${s.course_id}`);
    const lc = await api(admin, "POST", "/courses", {
      title: LC, languages: ["ru", "ky", "en"], default_language: "ru", organization_id: ort.organization_id,
    });
    lcId = lc.id;
    await api(admin, "PATCH", `/courses/${lcId}`, { exam_course_id: s.course_id });
    const stage = await api(admin, "POST", `/courses/${lcId}/stages`, { title: STAGE });
    let minutes = 8;
    for (const m of MODULES) {
      const mod = await api(admin, "POST", `/courses/${lcId}/modules`, { title: m.title, published: true, subject: m.subject, stage_id: stage.id });
      for (const title of m.lessons) {
        const pg = await api(admin, "POST", `/courses/${lcId}/pages`, { title: title.ru, language: "ru", body_md: `${title.ru}.`, published: true });
        await api(admin, "POST", `/courses/${lcId}/modules/${mod.id}/items`, {
          kind: "page", page_id: pg.id, published: true, duration_s: (minutes += 2) * 60, title_override: title,
        });
      }
    }
    await api(admin, "POST", `/courses/${lcId}/publish`);
    await api(admin, "PATCH", `/courses/${lcId}`, { enrollment_mode: "open", visibility: "catalog" });
    // the exam space flag for this student only (the allow-list goes back to what it was afterwards)
    const flag = await api(admin, "GET", "/admin/features/exam-space");
    savedAllow = (flag.user_ids ?? []) as string[];
    await api(admin, "PUT", "/admin/features/exam-space", { user_ids: [...new Set([...savedAllow, student().profile.id])] });
  });

  test.afterAll(async () => {
    const admin = seed().admin;
    await api(admin, "PUT", "/admin/features/exam-space", { user_ids: savedAllow });
    if (lcId) await api(admin, "DELETE", `/courses/${lcId}`, undefined, [200, 204, 404]);
  });

  for (const lang of LANGS) {
    test(`Сегодня and Путь ${lang}`, async ({ browser }) => {
      const s = seed();
      const { ctx, page } = await open(browser, student(), lang);
      await page.goto(`/${lang}/courses/${s.course_id}`);
      const tabs = page.getByRole("navigation", { name: tr(lang, "exam.tabs.label") });
      await expect(tabs.getByRole("link", { name: tr(lang, "exam.tabs.today"), exact: true })).toHaveAttribute("aria-current", "page");
      await shoot(page, "today", lang);
      await tabs.getByRole("link", { name: tr(lang, "exam.tabs.path"), exact: true }).click();
      await page.waitForURL(new RegExp(`/courses/${s.course_id}/path`));
      await expect(page.locator(`#c-${lcId}`)).toBeVisible();
      await shoot(page, "path", lang);
      await ctx.close();
    });
  }

  test("player", async ({ browser }) => {
    const s = seed();
    for (const lang of LANGS) {
      const { ctx, page } = await open(browser, student(), lang);
      if (!attemptPath) {
        await page.goto(`/${lang}/courses/${s.course_id}/assessments/${s.exam.id}`);
        await page.getByRole("button", { name: tr(lang, "assessments.lobby.start"), exact: true }).click();
        await page.waitForURL(/\/attempts\/[0-9a-f-]{36}$/);
        attemptPath = new URL(page.url()).pathname.replace(/^\/[a-z]{2}/, "");
      } else {
        await page.goto(`/${lang}${attemptPath}`);
      }
      await expect(page.getByTestId("player-top-bar")).toBeVisible();
      // the first comparison question (only maths, so it reads the same in every language) with an answer chosen
      await page.getByRole("radiogroup", { name: tr(lang, "player.answers") }).getByRole("radio").nth(1).click();
      await expect(page.getByTestId("player-top-bar").getByText(tr(lang, "player.save.saved"))).toBeVisible();
      await shoot(page, "player", lang);
      await ctx.close();
    }
  });

  test("result", async ({ browser }) => {
    const s = seed();
    const id = attemptPath.split("/").pop()!;
    await finish(student(), id);
    for (const lang of LANGS) {
      const { ctx, page } = await open(browser, student(), lang);
      await page.goto(`/${lang}/courses/${s.course_id}/attempts/${id}/result`);
      await expect(page.getByRole("group", { name: tr(lang, "results.grade.title") })).toBeVisible();
      await shoot(page, "result", lang);
      await ctx.close();
    }
  });

  test("convert to WebP", () => {
    const out = execFileSync("python3", [path.resolve(__dirname, "landing_webp.py"), PNG_DIR, OUT_DIR], { encoding: "utf-8" });
    console.log(out);
    for (const name of ["today", "path", "player", "result"]) {
      for (const lang of LANGS) {
        const file = path.join(OUT_DIR, `${name}-${lang}.webp`);
        expect(fs.statSync(file).size, file).toBeLessThanOrEqual(40_000);
      }
    }
  });
});
