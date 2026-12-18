import fs from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { api, seed, settle, signIn, tr, VIEWPORTS } from "./helpers";
import { joinEightCourses } from "./hubCourses";

/**
 * Step 3a S3, S7 (docs/designs/student-ia.md §2.2, §7.1-§7.3, v3 V1, V3, V7, V8): Главная `/home` is a hub only.
 * With no course: the greeting and the empty state with one button «Открыть каталог», no to-do; the top bar has no
 * course rows and no phone bottom bar (redesign slice 3). With one course: the «Продолжить» card (the course's
 * Обзор, then the remembered last place), one group with one card, «К выполнению». With eight courses: groups ОРТ · НЦТ
 * · Другие курсы (4 cards + «Все курсы ОРТ (5)», which expands in place and «Свернуть» collapses), «Добавить курс» →
 * the catalog, the continue fallback order (exam Обзор → next lesson → in-progress attempt; a remembered place first),
 * the to-do with an announcement row; «Обзор» tags the two exams «Вы учитесь» (slice 3: the course rows left the
 * sidebar for the hub and «Обзор»); old `/courses#ort` links land on
 * `/home#courses`. The hub is one API round on a fresh load (P2). Screens at 375 / 1440 / 1920 (ru) go to $U3_SHOTS.
 * Redesign slice 5 (docs/designs/student-khan-layout.md §2.2): one «Мои курсы» section (the exams' cards first, `#exams`,
 * then the groups), «Экзамены в каталоге» tiles (read when near the screen) and the student footer; the empty hub's one
 * button is «Выбрать экзамен».
 */

const L = "ru" as const;
const t = (key: string, vars: Record<string, string | number> = {}) => tr(L, key, vars);
const WIDTHS = [375, 1440, 1920] as const;

async function noOverflowAndShoot(page: Page, name: string, dir = process.env.U3_SHOTS) {
  if (dir) fs.mkdirSync(dir, { recursive: true });
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 });
    await settle(page);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow, `horizontal scroll at ${width}px (${name})`).toBeLessThanOrEqual(0);
    if (dir) await page.screenshot({ path: path.join(dir, `${name}-${width}-ru.png`), fullPage: true, animations: "disabled", caret: "hide" });
  }
  await page.setViewportSize({ width: 1440, height: 900 });
}

const continueCard = (page: Page) => page.getByRole("region", { name: t("home.hub.continue") });
const topBar = (page: Page) => page.getByRole("navigation", { name: t("student.nav.label") });
/** Redesign slice 3: the logo is the way home (the sidebar's «Главная» is gone). */
const goHome = (page: Page) => topBar(page).getByRole("link", { name: `${t("common.appName")}, ${t("student.nav.home")}` }).click();

/** Forget this device's last place (the server fallback decides again). */
async function forgetPlace(page: Page, userId: string) {
  await page.evaluate((id) => { window.localStorage.removeItem(`ort_last_place:${id}`); }, userId);
}

test.describe("student hub (ru)", () => {
  test("no course: the empty state with one button to the catalog, no to-do, no course group", async ({ page }) => {
    const s = seed();
    await page.setViewportSize(VIEWPORTS.desktop);
    await signIn(page, s.hub.empty);
    await page.goto(`/${L}/home`);
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Айгерим"); // the first word of the display name
    await expect(page.getByText(t("home.hub.emptyTitle"))).toBeVisible();
    const main = page.locator("main#main");
    await expect(main.getByText(t("home.hub.emptyBody"))).toBeVisible();
    await expect(main.getByRole("link", { name: t("home.hub.exams.add") })).toHaveAttribute("href", `/${L}/courses/catalog`);
    // slice 5: no empty section (no tiles, no «Мои курсы»); the footer is there
    await expect(page.getByRole("heading", { level: 2, name: t("home.hub.catalog.title") })).toHaveCount(0);
    await expect(page.getByRole("heading", { level: 2, name: t("home.hub.coursesTitle") })).toHaveCount(0);
    const footer = main.getByRole("navigation", { name: t("home.hub.footer.label") });
    await expect(footer.locator('a[href*="for-teachers"]')).toHaveCount(0); // a student never gets a teacher link
    await expect(footer.getByRole("link", { name: t("home.hub.footer.documents") })).toHaveAttribute("href", `/${L}/privacy`);
    await expect(main.locator(`a[href="/${L}/courses/join"]`)).toHaveCount(0); // one way on: «Войти по коду» is in the catalog
    await expect(page.getByRole("heading", { level: 2, name: t("home.todo.title") })).toHaveCount(0);
    await expect(continueCard(page)).toHaveCount(0);
    // the top bar (slice 3): the logo leads home, no course rows; the catalog is one click away in «Обзор»
    await expect(topBar(page).locator(`a[href^="/${L}/courses/"]`)).toHaveCount(0);
    await topBar(page).getByRole("button", { name: t("student.top.explore"), exact: true }).click();
    await expect(page.getByRole("region", { name: t("student.top.exploreTitle") }).getByRole("link", { name: t("student.top.allCatalog") }))
      .toHaveAttribute("href", `/${L}/courses/catalog`);
    await page.keyboard.press("Escape");
    await noOverflowAndShoot(page, "hub-empty");
    await page.setViewportSize(VIEWPORTS.phone);
    await expect(page.getByRole("navigation", { name: t("student.nav.tabBar") })).toHaveCount(0); // no global bottom bar
  });

  test("one course: the continue card (Обзор, then the last place), one group, the to-do", async ({ page }) => {
    const s = seed();
    const user = s.hub.one;
    await page.setViewportSize(VIEWPORTS.desktop);
    await signIn(page, user);
    await page.goto(`/${L}/home`);
    const card = continueCard(page);
    // a fresh student: the exam's «Далее» (exam space E4; no lesson in the seeded ORT course: the mock), not its Обзор
    const startTest = card.getByRole("link", { name: t("exam.next.action.mock") });
    await expect(startTest).toHaveAttribute("href", new RegExp(`^/${L}/courses/${s.course_id}/assessments/[^/]+$`));
    await expect(card).not.toContainText(t("home.hub.overview"));
    // the page's one primary button (brand rework Phase 2: a white card, the button in Лазурит)
    await expect(card.getByRole("link").first()).toHaveClass(/bg-brand-600/);
    await expect(card).not.toHaveClass(/from-continue-from/);
    // slice 5: «Мои курсы» with the one exam card (brand rework: one identity tile, no row of subject tiles); no group
    // without another course
    const mine = page.getByRole("region", { name: t("home.hub.coursesTitle") });
    await expect(mine.locator("#exams li")).toHaveCount(1);
    await expect(mine.locator("#exams li [data-subject]")).toHaveCount(0);
    await expect(mine.locator('#exams li [data-icon="award"]')).toHaveCount(1);
    await expect(mine.locator("section[aria-labelledby^='group-']")).toHaveCount(0);
    // the footer's four links (no teacher link for a student); «Экзамены в каталоге» (read once near the screen): the ОРТ tile to the catalog's family
    const footer = page.getByRole("navigation", { name: t("home.hub.footer.label") });
    await expect(footer.getByRole("link")).toHaveCount(4);
    await footer.scrollIntoViewIfNeeded();
    const tiles = page.getByRole("region", { name: t("home.hub.catalog.title") });
    await expect(tiles.locator(`a[href="/${L}/courses/catalog?exam=ort"]`)).toBeVisible();
    await page.evaluate(() => window.scrollTo(0, 0));
    await expect(page.getByRole("heading", { level: 2, name: t("home.todo.title") })).toBeVisible();
    // no test list, no results list, no statistics on the hub
    for (const key of ["examPrep.next.title", "home.results.title", "examPrep.sections.title", "progress.analytics.tiles.streak"]) {
      await expect(page.getByRole("region", { name: t(key) })).toHaveCount(0);
    }
    await noOverflowAndShoot(page, "hub-one");
    // the last place wins once the student opened a tab
    await page.goto(`/${L}/courses/${s.course_id}/tests`);
    await expect(page.getByRole("navigation", { name: t("exam.tabs.label") })).toBeVisible();
    await goHome(page);
    await page.waitForURL(new RegExp(`/${L}/home$`));
    await expect(card.getByRole("link", { name: t("home.hub.open") })).toHaveAttribute("href", `/${L}/courses/${s.course_id}/tests`);
    await expect(card).toContainText(t("home.hub.place.tests"));
  });

  test("eight courses: groups (expand in place), the continue fallback order, the to-do, «Все курсы» → #courses", async ({ page }) => {
    test.setTimeout(240_000);
    const s = seed();
    const user = s.hub.many;
    const hub = await joinEightCourses(user);
    try {
      await api(s.admin, "POST", `/courses/${hub.maths}/announcements`, { title: "Разбор задач в субботу", body_md: "Встречаемся в 18:00.", publish: true });
      const exams = new RegExp(`^/${L}/courses/(${hub.ortRu}|${hub.ortKy})(/|$)`);

      await page.setViewportSize(VIEWPORTS.desktop);
      await signIn(page, user);
      await page.goto(`/${L}/home`);
      // exam space E4: the two ORT exams are cards of «Мои экзамены»; the six other courses are grouped below
      await expect(page.locator("#exams li")).toHaveCount(2);
      const courses = page.getByRole("region", { name: t("home.hub.coursesTitle") });
      await expect(courses.locator("section[aria-labelledby^='group-'] > h3")).toHaveText([
        `${t("home.hub.groups.ort")} (3)`, `${t("home.hub.groups.nct")} (2)`, `${t("home.hub.groups.other")} (1)`,
      ]);
      const ort = page.getByRole("region", { name: new RegExp(`^${t("home.hub.groups.ort")}`) });
      await expect(ort.getByRole("listitem")).toHaveCount(3);
      await expect(page.getByRole("region", { name: new RegExp(`^${t("home.hub.groups.nct")}`) }).getByRole("listitem")).toHaveCount(2);
      await expect(courses.getByRole("link", { name: t("home.hub.addCourse") })).toHaveAttribute("href", `/${L}/courses/catalog`);
      await expect(page.locator("section#courses")).toHaveCount(1);
      // slice 3: «Обзор» tags the two exams «Вы учитесь» (the sidebar's «Мои экзамены» rows are gone)
      await topBar(page).getByRole("button", { name: t("student.top.explore"), exact: true }).click();
      const explore = page.getByRole("region", { name: t("student.top.exploreTitle") });
      for (const id of [hub.ortRu, hub.ortKy]) await expect(explore.locator(`a[href="/${L}/courses/${id}"]`)).toContainText(t("student.top.enrolled"));
      await page.keyboard.press("Escape");
      // the to-do across courses, with the announcement row
      const todo = page.locator('section[aria-labelledby="home-todo"]');
      await expect(todo.getByRole("link", { name: /Разбор задач в субботу/ })).toHaveAttribute("href", `/${L}/courses/${hub.maths}/announcements`);

      // continue fallback 3: nothing remembered, no attempt, no lesson state: an exam's «Далее» (E4)
      const card = continueCard(page);
      await expect(card.getByRole("link").first()).toHaveAttribute("href", exams);
      // fallback 2: the next lesson (the module states are stored once the student opened the course)
      await page.goto(`/${L}/courses/${hub.maths}/lessons`);
      await expect(page.getByRole("navigation", { name: t("course.tabs.label") })).toBeVisible();
      await settle(page);
      await forgetPlace(page, user.profile.id);
      await page.goto(`/${L}/home`);
      const lesson = card.getByRole("link", { name: t("home.hub.continueLesson") });
      await expect(lesson).toHaveAttribute("href", new RegExp(`^/${L}/courses/${hub.maths}/modules/${hub.mathsModule}/items/`));
      await expect(card).toContainText("Урок 1 · Что такое процент");
      // the lesson course of the ORT group: once, in the ORT group, its own next step into the lesson
      // (replaces the old home's «Уроки» section and «Продолжить урок» strip)
      const mathsCard = ort.getByRole("listitem").filter({ hasText: "ОРТ: Математика" });
      await expect(mathsCard).toHaveCount(1);
      await expect(page.locator("main#main").getByRole("heading", { name: "ОРТ: Математика" })).toHaveCount(1);
      await expect(mathsCard.getByRole("link", { name: t("home.hub.step.continue_lesson") }))
        .toHaveAttribute("href", new RegExp(`^/${L}/courses/${hub.maths}/modules/${hub.mathsModule}/items/`));
      // fallback 1: an attempt in progress beats the lesson
      const attempt = await api(user, "POST", `/courses/${s.course_id}/assessments/${s.exam.id}/attempts`, { language: "ru" });
      await page.reload();
      await expect(card.getByRole("link", { name: t("home.hub.continueTest") })).toHaveAttribute("href", `/${L}/courses/${s.course_id}/attempts/${attempt.id}`);
      await expect(todo).toContainText(t("home.todo.inProgress"));
      // the remembered place beats every fallback; the hub's cards keep their order (SUX-1: stable, never by recency)
      const hubCourses = async () => (await page.locator("section#courses a[href]").evaluateAll((els) => els.map((e) => e.getAttribute("href") ?? "")))
        .filter((h) => /^\/ru\/courses\/[^/]+$/.test(h) && !h.startsWith("/ru/courses/catalog"));
      const before = await hubCourses();
      await page.goto(`/${L}/courses/${hub.teacher}`);
      await expect(page.getByRole("navigation", { name: t("course.tabs.label") })).toBeVisible();
      await goHome(page);
      await page.waitForURL(new RegExp(`/${L}/home$`));
      // (its Обзор stands for the course's next step when it has one: either way the button stays in that course)
      await expect(card.getByRole("link")).toHaveAttribute("href", new RegExp(`^/${L}/courses/${hub.teacher}(/|$)`));
      expect(await hubCourses(), "opening a course does not reorder the hub").toEqual(before);
      expect(before.length).toBeGreaterThan(0);
      await noOverflowAndShoot(page, "hub-eight");

      // the old «Мои курсы» page and its anchors lead to the hub's «Мои курсы» section (V1, V15)
      for (const old of ["/courses", "/courses?view=learning", "/courses#nct", "/courses#ort"]) {
        await page.goto(`/${L}${old}`);
        await page.waitForURL(new RegExp(`/${L}/home${old.includes("#") ? "#courses" : ""}$`));
      }
      await expect(page.locator("section#courses")).toBeInViewport();
    } finally {
      await hub.cleanup();
    }
  });

  // PERFORMANCE_AUDIT P2: a fresh load of the hub is one API round: the shell's bootstrap carries `/me/home` and the
  // cross-course activity (`?include=home`); none of them is asked again, on a cold load or a reload
  test("P2: a fresh load of the hub is one API round (the bootstrap brings the home)", async ({ page }) => {
    const s = seed();
    await page.setViewportSize({ width: 1440, height: 900 });
    await signIn(page, s.access!.home_student);
    const apiBase = `${s.api}/api/v1/`;
    type Seen = { path: string; start: number; end: number };
    let seen: Seen[] = [];
    const byReq = new Map<object, Seen>();
    page.on("request", (r) => {
      if (!r.url().startsWith(apiBase) || r.method() === "OPTIONS") return;
      const row = { path: r.url().slice(apiBase.length - 1), start: Date.now(), end: Infinity };
      byReq.set(r, row);
      seen.push(row);
    });
    const finish = (r: object) => { const row = byReq.get(r); if (row) row.end = Date.now(); };
    page.on("requestfinished", finish);
    page.on("requestfailed", finish);
    const card = continueCard(page);
    const todo = page.getByRole("heading", { level: 2, name: t("home.todo.title") });
    for (const load of ["cold", "reload"] as const) {
      seen = [];
      if (load === "cold") await page.goto(`/${L}/home`); else await page.reload();
      await expect(card).toContainText("ОРТ S3 E2E");
      await expect(todo).toBeVisible();
      const content = Date.now();
      await settle(page);
      const boots = seen.filter((r) => r.path.startsWith("/me/bootstrap"));
      expect(boots.map((r) => r.path), `${load}: one bootstrap, with the home`).toEqual([expect.stringContaining("include=home")]);
      const own = seen.filter((r) => /^\/me\/home(\?|$)|\/exam-prep(\?|$)|\/my\/activity/.test(r.path)).map((r) => r.path);
      expect(own, `${load}: the hub asked nothing of its own`).toEqual([]);
      // one round before the first content: nothing that started before it waited for another API answer (redesign
      // slice 5: the «Экзамены в каталоге» tiles read `/catalog/exams` once the hub is drawn, near the screen; they are
      // below «Мои курсы», not part of the first content)
      const before = seen.filter((r) => r.start <= content && !r.path.startsWith("/catalog/exams"));
      const chained = before.filter((r) => before.some((o) => o !== r && o.end <= r.start)).map((r) => r.path);
      expect(chained, `${load}: requests asked after another API answer, before the first content`).toEqual([]);
    }
  });

  test("general course only: «Другие курсы», cards not thin at 1920 px", async ({ page }) => {
    const s = seed();
    await page.setViewportSize({ width: 1920, height: 900 });
    await signIn(page, s.quiz_editor.student);
    await page.goto(`/${L}/home`);
    const courses = page.getByRole("region", { name: t("home.hub.coursesTitle") });
    await expect(courses.getByRole("heading", { level: 3, name: t("home.hub.groups.other") })).toBeVisible();
    const card = courses.getByRole("listitem").first();
    await expect(card).toBeVisible();
    expect((await card.boundingBox())!.width).toBeGreaterThanOrEqual(256);
    await noOverflowAndShoot(page, "hub-general");
  });
});
