import fs from "node:fs";
import path from "node:path";
import { expect, test, type Browser, type Page } from "@playwright/test";
import { seed, settle, signIn, tr, type SeedUser } from "./helpers";

/**
 * Student UI U8 (docs/archive/2026-11-13_STUDENT_UI_DESIGN.md §3.4, §3.6, §5.1): Повторение (flagged questions and the mistakes
 * notebook; since redesign S1 the exam's own Повторение tab `/review`, `/saved` leads there), the
 * "Начало работы" checklist
 * (sidebar pill, phone "More", home card), the practice list and /pro in the student shell, at 375, 1440 and 1920 px
 * in ru; fails on sideways page scroll. One student without flags, one who takes the seeded ORT exam through the API and
 * flags three questions. With UX_SCREENS_DIR set it saves the screens there and adds a practice set to the ORT course
 * (run it alone then: that set changes what other specs see).
 */
const OUT = process.env.UX_SCREENS_DIR ? path.resolve(process.env.UX_SCREENS_DIR) : null;
const SIZES = [[375, 812], [1440, 900], [1920, 1080]] as const;
const t = (key: string, vars: Record<string, string | number> = {}) => tr("ru", key, vars);

async function api(user: SeedUser, method: string, p: string, body?: unknown) {
  const r = await fetch(`${seed().api}/api/v1${p}`, {
    method, headers: { Authorization: `Bearer ${user.token}`, "Content-Type": "application/json" },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const text = await r.text();
  expect(r.status, `${method} ${p}: ${text.slice(0, 300)}`).toBeLessThan(300);
  return text ? JSON.parse(text) : null;
}

type Started = { id: string; sections: { pos: number }[]; items: { section_pos: number; position: number; qv: string; choice_order?: string[] | null }[] };

/** One submitted attempt with every third question flagged (some right, some wrong answers). */
async function takeExamWithFlags(user: SeedUser) {
  const s = seed();
  const st = (await api(user, "POST", `/courses/${s.course_id}/assessments/${s.exam.id}/attempts`, { language: "ru" })) as Started;
  let ts = 1000;
  const sections = st.sections.map((x) => x.pos).sort((a, b) => a - b);
  for (const pos of sections) {
    const content = await api(user, "GET", `/attempts/${st.id}/content?section=${pos}`);
    const answers = st.items.filter((i) => i.section_pos === pos).sort((a, b) => a.position - b.position).map((it, k) => {
      const q = content.questions[it.qv];
      ts += 1;
      const flagged = it.position % 3 === 1;
      if (q.type === "comparison") return { position: it.position, response: { choice: "ABCD"[k % 4] }, flagged, client_ts: ts };
      const order: string[] = it.choice_order ?? q.data.choices.map((c: { id: string }) => c.id);
      return { position: it.position, response: { choice_id: order[(k * 3) % order.length] }, flagged, client_ts: ts };
    });
    await api(user, "PUT", `/attempts/${st.id}/answers`, { answers });
    if (pos < sections.length) await api(user, "POST", `/attempts/${st.id}/sections/${pos}/close`, {});
  }
  await api(user, "POST", `/attempts/${st.id}/submit`, {});
}

async function noSideScroll(page: Page, name: string) {
  const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(over, `${name} scrolls sideways`).toBeLessThanOrEqual(0);
}

async function shot(page: Page, name: string) {
  if (OUT) await page.screenshot({ path: path.join(OUT, `${name}.jpg`), type: "jpeg", quality: 70, fullPage: true, animations: "disabled" });
}

/** Each size in its own context: signed in, then `check(page, width)`. */
async function sizes(browser: Browser, user: SeedUser, check: (page: Page, w: number) => Promise<void>) {
  for (const [w, h] of SIZES) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, locale: "ru-RU", timezoneId: "UTC" });
    const page = await ctx.newPage();
    await signIn(page, user);
    await check(page, w);
    await ctx.close();
  }
}

// redesign S1 (UI_CONTRACT §4): Повторение is the exam's own tab (the exam frame for every student)
const savedUrl = () => `/ru/courses/${seed().course_id}/review`;
const review = (page: Page) => page.getByRole("main");

test.describe("student saved, checklist, practice, unlock (ru)", () => {
  test.describe.configure({ mode: "serial" });

  test("empty: both tabs, no getting-started checklist", async ({ browser }) => {
    if (OUT) fs.mkdirSync(OUT, { recursive: true });
    const user = seed().students["saved-empty-ru"];
    await sizes(browser, user, async (page, w) => {
      await page.goto(savedUrl());
      await expect(review(page)).toBeVisible();
      await expect(review(page).getByText(t("student.saved.empty"))).toBeVisible();
      await expect(page.getByRole("heading", { level: 1, name: t("exam.tabs.review") })).toBeAttached();
      await expect(page.getByRole("navigation", { name: t("exam.tabs.label") }).getByRole("link", { name: t("exam.tabs.review"), exact: true }))
        .toHaveAttribute("aria-current", "page");
      const nav = w >= 1024 ? page.getByRole("navigation", { name: t("student.nav.label") }) : null;
      if (nav) {
        // step 3a S3: no global Повторение link; the course's «Мои курсы» row is current
        await expect(nav.locator(`a[href^="/ru/courses/${seed().course_id}"]`)).toHaveAttribute("aria-current", "page");
        await expect(nav.getByRole("link", { name: t("student.nav.saved") })).toHaveCount(0);
        await expect(nav.getByRole("link", { name: t("student.nav.mistakes") })).toHaveCount(0);
      }
      await settle(page);
      await noSideScroll(page, `saved empty at ${w}px`);
      await shot(page, `saved-empty-${w}`);
      await review(page).getByRole("tab", { name: t("student.saved.tabs.mistakes") }).click();
      await expect(review(page).getByRole("tab", { name: t("student.saved.tabs.mistakes") })).toHaveAttribute("aria-selected", "true");
      await expect(review(page).getByText(t("progress.mistakes.emptyOpen"))).toBeVisible();
      await settle(page);
      await noSideScroll(page, `mistakes empty at ${w}px`);
      await shot(page, `mistakes-empty-${w}`);

      // getting started: no checklist since the exam space is on for every student (exam space E4: «Сегодня»'s «Далее»
      // card carries the first steps), neither in the sidebar nor in «Ещё»
      await page.goto("/ru/home"); // step 3a S3: the hub
      await expect(page.getByRole("region", { name: t("home.hub.continue") })).toBeVisible();
      await expect(page.getByRole("button", { name: new RegExp(`^${t("student.nav.gettingStarted")}`) })).toHaveCount(0);
    });
  });

  test("with data: flagged rows open the review; analytics without history hides the history cards", async ({ browser }) => {
    const user = seed().students["saved-data-ru"];
    await takeExamWithFlags(user);
    if (OUT) {
      // screens only: a practice set in the ORT course, so the practice list has a card
      const s = seed();
      await api(s.admin, "POST", `/courses/${s.course_id}/practice`, {
        title: { ru: "Математика: сравнение" }, languages: ["ru"],
        blocks: [{ bank_id: s.bank_id, count: 2, section: "math_1" }, { bank_id: s.bank_id, count: 2, section: "math_2" }],
      });
    }
    await sizes(browser, user, async (page, w) => {
      await page.goto(savedUrl());
      await expect(review(page)).toBeVisible();
      const open = review(page).getByRole("link", { name: new RegExp(`^${t("student.saved.open")}\\s*: `) });
      await expect(open.first()).toBeVisible();
      await expect(open.first()).toHaveAttribute("href", new RegExp(`/attempts/[0-9a-f-]{36}/result#item-\\d+$`));
      await settle(page);
      await noSideScroll(page, `saved at ${w}px`);
      await shot(page, `saved-data-${w}`);
      await review(page).getByRole("tab", { name: t("student.saved.tabs.mistakes") }).click();
      await expect(review(page).getByRole("tab", { name: t("student.saved.tabs.mistakes") })).toHaveAttribute("aria-selected", "true");
      await settle(page);
      await noSideScroll(page, `mistakes at ${w}px`);
      await shot(page, `mistakes-data-${w}`);

      // the old addresses: `/saved` and the old block of «Прогресс» lead to Повторение (redesign S1), `/analytics`
      // to «Прогресс» (exam space E3)
      await page.goto(`/ru/courses/${seed().course_id}/saved`);
      await page.waitForURL(new RegExp(`/courses/${seed().course_id}/review$`));
      await page.goto(`/ru/courses/${seed().course_id}/progress#review`);
      await page.waitForURL(new RegExp(`/courses/${seed().course_id}/review$`));
      await page.goto(`/ru/courses/${seed().course_id}/analytics`);
      await page.waitForURL(new RegExp(`/courses/${seed().course_id}/progress$`));

      // step 3a S2 (D6): practice is the «Тренировки» section of the Тесты tab; the old URL leads there
      await page.goto(`/ru/courses/${seed().course_id}/practice`);
      await page.waitForURL(new RegExp(`/courses/${seed().course_id}/tests#practice$`));
      if (OUT) await expect(page.getByRole("heading", { level: 2, name: t("course.tests.practiceSection") })).toBeVisible();
      await settle(page);
      await noSideScroll(page, `practice at ${w}px`);
      await shot(page, `practice-${w}`);

      await page.goto("/ru/pro");
      await expect(page.getByRole("heading", { level: 1, name: t("access.pro.title") })).toBeVisible();
      // inside the student shell: its navigation, not the AppHeader's areas
      const shellNav = w >= 1024 ? t("student.nav.label") : t("student.nav.tabBar");
      await expect(page.getByRole("navigation", { name: shellNav })).toBeVisible();
      await settle(page);
      await noSideScroll(page, `pro at ${w}px`);
      await shot(page, `unlock-${w}`);
    });
  });
});
