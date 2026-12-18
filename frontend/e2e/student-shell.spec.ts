import path from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { api, seed, settle, signIn, tr, VIEWPORTS } from "./helpers";
import { gradientPng } from "./png";

/**
 * Redesign slice 3 (docs/designs/student-khan-layout.md §2.1, §8.3, §8.5; replaces step 3a S3/S7's sidebar and phone
 * bar): the global frame is one top bar. Desktop: logo → /home, «Обзор» (the catalog by exam family, «Вы учитесь»,
 * «Весь каталог», «Войти по коду»), the search field (courses), the one language switcher, the Pro pill and the account
 * menu; 64 px from 1024 px, 56 px from 640 px (search icon below 768 px), 48 px below 640 px (logo mark · search · avatar;
 * the search sheet holds the field and «Обзор»; the account sheet holds the language). No global bottom bar; inside an
 * exam course the five tabs are the fixed 56 px bottom icon row below 640 px. Inside a course page there is no second
 * navigation; nothing scrolls sideways at 375 px; people who teach keep the AppHeader. Read-only: no data changes.
 */

const L = "ru" as const;
const t = (key: string, vars: Record<string, string | number> = {}) => tr(L, key, vars);
const topBar = (page: Page) => page.getByRole("navigation", { name: t("student.nav.label") });
const examTabs = (page: Page) => page.getByRole("navigation", { name: t("exam.tabs.label") });
const shots = process.env.S3_SHOTS;

async function shot(page: Page, name: string, fullPage = true) {
  if (!shots) return;
  await settle(page);
  await page.screenshot({ path: path.join(shots, `${name}.png`), fullPage, animations: "disabled", caret: "hide" });
}

/** No second navigation inside a course: no course sidebar, no «Меню курса» drawer, one student menu. */
async function oneNavigation(page: Page, where: string) {
  await expect(page.getByRole("navigation", { name: t("courses.home.tabsLabel") }), `${where}: no course sidebar`).toHaveCount(0);
  await expect(page.getByRole("button", { name: t("courseNav.menu") }), `${where}: no course drawer`).toHaveCount(0);
  await expect(page.getByRole("group", { name: t("student.switcher.label") }), `${where}: no exam switcher`).toHaveCount(0);
  await expect(topBar(page), `${where}: one top bar`).toHaveCount(1);
  // the old frame is gone: no global phone bar, no sidebar course rows
  await expect(page.getByRole("navigation", { name: t("student.nav.tabBar") }), `${where}: no global bottom bar`).toHaveCount(0);
}

async function navHeight(page: Page): Promise<number> {
  return (await topBar(page).boundingBox())?.height ?? 0;
}

test.describe("student frame (ru)", () => {
  test("desktop top bar: logo, Обзор, search, language, Pro, account; no sidebar; one navigation in a course", async ({ page }) => {
    const s = seed();
    await page.setViewportSize(VIEWPORTS.desktop);
    await signIn(page, s.students["vis-desktop-ru"]);
    await page.goto(`/${L}/home`);
    const bar = topBar(page);
    await expect(bar).toBeVisible();
    expect(await navHeight(page)).toBe(64);
    await expect(bar.getByRole("link", { name: `${t("common.appName")}, ${t("student.nav.home")}` })).toHaveAttribute("href", `/${L}/home`);
    // the content uses the whole width: <main> is centred, no 264 px column on the left
    const main = await page.locator("main#main").boundingBox();
    expect(main).not.toBeNull();
    expect(Math.abs(main!.x - (1440 - main!.width) / 2)).toBeLessThanOrEqual(1);
    // no course rows in the bar (they live on /home and as «Вы учитесь» in «Обзор»)
    await expect(bar.locator(`a[href^="/${L}/courses/${s.course_id}"]`)).toHaveCount(0);
    await expect(bar.getByRole("button", { name: t("student.top.languageButton", { name: t("common.russian") }) })).toBeVisible();
    await expect(bar.getByRole("link", { name: t("access.unlockPro") })).toHaveAttribute("href", `/${L}/pro`);
    await expect(page.locator("[data-course-tabbar]")).toBeHidden();
    await oneNavigation(page, "/home");
    await shot(page, "home-1440-ru");

    // «Обзор»: the family, the student's course with «Вы учитесь», the two footer links; Esc closes it
    const explore = bar.getByRole("button", { name: t("student.top.explore"), exact: true });
    await explore.click();
    const panel = page.getByRole("region", { name: t("student.top.exploreTitle") });
    await expect(panel).toBeVisible();
    await expect(panel.getByRole("heading", { name: t("exam.family.ort"), exact: true })).toBeVisible();
    const mine = panel.locator(`a[href="/${L}/courses/${s.course_id}"]`);
    await expect(mine).toBeVisible();
    await expect(mine).toContainText(t("student.top.enrolled"));
    await expect(panel.getByRole("link", { name: t("student.top.allCatalog") })).toHaveAttribute("href", `/${L}/courses/catalog`);
    await expect(panel.getByRole("link", { name: t("home.primary.join") })).toHaveAttribute("href", `/${L}/courses/join`);
    await shot(page, "explore-1440-ru", false);
    await page.keyboard.press("Escape");
    await expect(panel).toBeHidden();
    await expect(explore).toBeFocused();

    // search: courses first; Enter opens the first result
    const search = bar.getByRole("searchbox", { name: t("student.top.search") });
    await search.fill("ОРТ");
    const result = page.locator(`a[data-search-result][href="/${L}/courses/${s.course_id}"]`);
    await expect(result).toBeVisible();
    await expect(result).toContainText(t("student.top.enrolled"));
    await shot(page, "search-1440-ru", false);
    await search.fill("");

    // the account menu: Главная · Pro · account · help · about / contacts · sign out
    const account = bar.getByRole("button", { name: t("shell.account.menu", { name: s.students["vis-desktop-ru"].name }) });
    await account.click();
    const menu = page.locator(`[id="${await account.getAttribute("aria-controls")}"]`);
    await expect(menu).toBeVisible();
    for (const [name, href] of [
      [t("student.nav.home"), `/${L}/home`], [t("access.unlockPro"), `/${L}/pro`], [t("student.top.account.privacy"), `/${L}/privacy`],
      [t("student.top.account.help"), `/${L}/help`], [t("student.top.account.about"), `/${L}/about`], [t("student.top.account.contacts"), `/${L}/contacts`],
    ]) await expect(menu.getByRole("link", { name, exact: true }), name).toHaveAttribute("href", href);
    await expect(menu.getByRole("button", { name: t("common.logout") })).toBeVisible();
    await shot(page, "account-1440-ru", false);
    await page.keyboard.press("Escape");
    await expect(menu).toBeHidden();
    await expect(account).toBeFocused();

    // inside the exam: the text tabs under the title, no bottom row on desktop
    await page.goto(`/${L}/courses/${s.course_id}`);
    await expect(examTabs(page)).toBeVisible();
    await expect(page.locator("[data-course-tabbar]")).toBeHidden();
    await oneNavigation(page, "Сегодня");
    await page.goto(`/${L}/courses/${s.course_id}/assessments/${s.exam.id}`);
    await expect(page.getByRole("heading", { name: "ОРТ E2E", exact: true })).toBeVisible();
    await expect(bar).toBeVisible();
    await oneNavigation(page, "lobby");
    if (shots) {
      for (const width of [1440, 1920]) {
        await page.setViewportSize({ width, height: 900 });
        for (const [p, name] of [["/home", "home"], ["/courses/catalog", "catalog"], [`/courses/${s.course_id}`, "today"], [`/courses/${s.course_id}/lessons`, "lessons"], [`/courses/${s.course_id}/review`, "review"]]) {
          await page.goto(`/${L}${p}`);
          await shot(page, `${name}-${width}-ru`);
        }
      }
    }
  });

  test("a general course: no second sidebar on any course page", async ({ page }) => {
    const s = seed();
    await page.setViewportSize(VIEWPORTS.desktop);
    await signIn(page, s.modules.student);
    const base = `/${L}/courses/${s.modules.course_id}`;
    for (const p of ["", "/lessons", "/tests", "/announcements", "/files"]) {
      await page.goto(`${base}${p}`);
      await expect(topBar(page)).toBeVisible();
      await expect(page.getByRole("navigation", { name: t("course.tabs.label") })).toBeVisible();
      await oneNavigation(page, `${base}${p}`);
    }
    if (shots) {
      // UX screens: a lesson inside the new frame (desktop keeps the module column on the right, sticky under the bar)
      await page.goto(`${base}/lessons`);
      await settle(page);
      // modules may be folded; the seeded course has lessons only once modules.spec.ts / lessons.spec.ts ran
      const lesson = page.locator(`main a[href*="/modules/"][href*="/items/"]`).first();
      const href = (await lesson.count()) ? (await lesson.getAttribute("href"))! : null;
      if (href) for (const [width, lang] of [[1440, "ru"], [1920, "ru"], [375, "ru"], [360, "ky"]] as const) {
        await page.setViewportSize({ width, height: width < 640 ? 800 : 900 });
        await page.goto(href.replace(/^\/ru\//, `/${lang}/`));
        await expect(topBar(page).or(page.getByRole("navigation", { name: tr("ky", "student.nav.label") })).first()).toBeVisible();
        await shot(page, `lesson-${width}-${lang}`);
      }
    }
  });

  test("640–1023 px: 56 px, «Обзор» in the bar, the search field from 768 px (an icon below)", async ({ page }) => {
    const s = seed();
    await signIn(page, s.students["vis-desktop-ru"]);
    for (const [width, field] of [[700, false], [900, true]] as const) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(`/${L}/home`);
      const bar = topBar(page);
      await expect(bar).toBeVisible();
      expect(await navHeight(page), `${width}`).toBe(56);
      await expect(bar.getByRole("button", { name: t("student.top.explore"), exact: true })).toBeVisible();
      if (field) {
        await expect(bar.getByRole("searchbox", { name: t("student.top.search") })).toBeVisible();
        await expect(bar.getByRole("button", { name: t("student.top.searchAndExplore") })).toBeHidden();
      } else {
        await expect(bar.getByRole("searchbox", { name: t("student.top.search") })).toBeHidden();
        await expect(bar.getByRole("button", { name: t("student.top.searchAndExplore") })).toBeVisible();
      }
      await settle(page);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), `${width}`).toBeLessThanOrEqual(0);
    }
  });

  test("phone: 48 px bar on every page, the course tabs at the bottom only inside the exam, search and account sheets", async ({ page }) => {
    const s = seed();
    await page.setViewportSize(VIEWPORTS.phone);
    const user = s.students["vis-phone-ru"];
    await signIn(page, user);
    const c = `/${L}/courses/${s.course_id}`;
    for (const [url, inCourse] of [[`/${L}/home`, false], [`/${L}/courses`, false], [`/${L}/courses/catalog`, false], [c, true], [`${c}/tests`, true],
      [`${c}/assessments/${s.exam.id}`, true], [`/${L}/pro`, false]] as const) {
      await page.goto(url);
      await expect(topBar(page), url).toBeVisible();
      expect(await navHeight(page), url).toBe(48);
      const row = page.locator("[data-course-tabbar]");
      if (inCourse) {
        await expect(row, url).toBeVisible();
        const box = await row.boundingBox();
        expect(box && Math.round(box.y + box.height), url).toBe(812);
        expect(box && Math.round(box.height), url).toBe(57); // 56 px row + its 1 px top border
        await expect(row.getByRole("link"), url).toHaveText([t("exam.tabs.today"), t("exam.tabs.lessons"), t("exam.tabs.tests"), t("exam.tabs.review"), t("exam.tabs.progress")]);
      } else {
        await expect(row, url).toHaveCount(0);
      }
      await oneNavigation(page, url);
      await settle(page);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), url).toBeLessThanOrEqual(0);
    }

    // the search sheet: the field and «Обзор»; typing shows course results; Esc closes, focus back on the icon
    await page.goto(`/${L}/home`);
    const open = topBar(page).getByRole("button", { name: t("student.top.searchAndExplore") });
    await open.click();
    const sheet = page.getByRole("dialog", { name: t("student.top.searchAndExplore") });
    await expect(sheet).toBeVisible();
    await expect(sheet.getByRole("heading", { name: t("exam.family.ort"), exact: true })).toBeVisible();
    await expect(sheet.locator(`a[href="/${L}/courses/${s.course_id}"]`)).toContainText(t("student.top.enrolled"));
    await expect(sheet.getByRole("link", { name: t("student.top.allCatalog") })).toHaveAttribute("href", `/${L}/courses/catalog`);
    await expect(sheet.getByRole("link", { name: t("home.primary.join") })).toHaveAttribute("href", `/${L}/courses/join`);
    await shot(page, "search-sheet-375-ru", false);
    await sheet.getByRole("searchbox", { name: t("student.top.search") }).fill("ОРТ");
    await expect(sheet.locator(`a[data-search-result][href="/${L}/courses/${s.course_id}"]`)).toBeVisible();
    await shot(page, "search-results-375-ru", false);
    // Esc in a filled search field first clears it (the browser's own behaviour), the next Esc closes the sheet
    await page.keyboard.press("Escape");
    await expect(sheet.getByRole("heading", { name: t("exam.family.ort"), exact: true })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(sheet).toBeHidden();
    await expect(open).toBeFocused();

    // the account sheet: the page's one language switcher on phones, the links, sign out
    const avatar = topBar(page).getByRole("button", { name: t("shell.account.menu", { name: user.name }) });
    await avatar.click();
    const acc = page.getByRole("dialog", { name: t("student.account.title") });
    await expect(acc).toBeVisible();
    const langs = acc.getByRole("group", { name: t("student.top.language") });
    await expect(langs.getByRole("button")).toHaveCount(3);
    await expect(langs.getByRole("button", { name: /RU/ })).toHaveAttribute("aria-pressed", "true");
    for (const name of [t("student.nav.home"), t("access.unlockPro"), t("student.top.account.privacy"), t("student.top.account.help")]) {
      await expect(acc.getByRole("link", { name, exact: true }), name).toBeVisible();
    }
    await expect(acc.getByRole("button", { name: t("common.logout") })).toBeVisible();
    await expect(topBar(page).getByRole("button", { name: /^Язык/ })).toBeHidden(); // one switcher per page
    await shot(page, "account-375-ru", false);
    await page.keyboard.press("Escape");
    await expect(acc).toBeHidden();
    await expect(avatar).toBeFocused();
    if (shots) {
      for (const [p, name] of [["/home", "home"], ["/courses/catalog", "catalog"], [`/courses/${s.course_id}`, "today"], [`/courses/${s.course_id}/lessons`, "lessons"], [`/courses/${s.course_id}/review`, "review"]]) {
        await page.goto(`/${L}${p}`);
        await shot(page, `${name}-375-ru`);
      }
    }
  });

  test("ky at 360 px: the bar, the course row and the sheets fit (UX screens only)", async ({ page }) => {
    test.skip(!shots, "screens only (S3_SHOTS)");
    const s = seed();
    const k = (key: string, vars: Record<string, string | number> = {}) => tr("ky", key, vars);
    await page.setViewportSize({ width: 360, height: 780 });
    await signIn(page, s.students["vis-phone-ru"]);
    for (const [p, name] of [["/home", "home"], ["/courses/catalog", "catalog"], [`/courses/${s.course_id}`, "today"], [`/courses/${s.course_id}/lessons`, "lessons"], [`/courses/${s.course_id}/review`, "review"]]) {
      await page.goto(`/ky${p}`);
      await expect(page.getByRole("navigation", { name: k("student.nav.label") })).toBeVisible();
      await settle(page);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), p).toBeLessThanOrEqual(0);
      await shot(page, `${name}-360-ky`);
    }
    await page.goto(`/ky/home`);
    await page.getByRole("button", { name: k("student.top.searchAndExplore") }).click();
    await expect(page.getByRole("dialog", { name: k("student.top.searchAndExplore") })).toBeVisible();
    await shot(page, "search-sheet-360-ky", false);
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: k("shell.account.menu", { name: s.students["vis-phone-ru"].name }) }).click();
    await expect(page.getByRole("dialog", { name: k("student.account.title") })).toBeVisible();
    await shot(page, "account-360-ky", false);
  });

  test("course marks: a subject icon per course, the cover thumbnail, never the brand cap (S9)", async ({ page }) => {
    test.setTimeout(240_000);
    const s = seed();
    const user = s.hub.icons;
    const ort = await api(s.admin, "GET", `/courses/${s.course_id}`);
    const made: string[] = [];
    const mk = async (title: string, patch: Record<string, unknown>) => {
      const c = await api(s.admin, "POST", "/courses", {
        title: { ru: title }, languages: ["ru"], default_language: "ru", organization_id: ort.organization_id, enrollment_mode: "open",
      });
      made.push(c.id);
      await api(s.admin, "POST", `/courses/${c.id}/publish`);
      await api(s.admin, "PATCH", `/courses/${c.id}`, { enrollment_mode: "open", visibility: "catalog", ...patch });
      return c.id as string;
    };
    try {
      // fake titles; joined oldest first, so the newest join (the covered course) is the top row
      const kyrgyz = await mk("ОРТ: Кыргыз тили", { exam_family: "ort", subject: "kyrgyz" });
      const chemistry = await mk("НЦТ: Химия", { exam_family: "nct", subject: "chemistry" });
      const history = await mk("ОРТ: История", { exam_family: "ort", subject: "history" });
      const physics = await mk("ОРТ: Физика", { exam_family: "ort", subject: "physics" });
      const form = new FormData();
      form.append("file", new Blob([new Uint8Array(gradientPng(640, 360))], { type: "image/png" }), "cover.png");
      const up = await fetch(`${s.api}/api/v1/courses/${physics}/cover`, { method: "POST", headers: { Authorization: `Bearer ${s.admin.token}` }, body: form });
      expect(up.status, await up.clone().text()).toBeLessThan(300);
      await api(user, "POST", "/courses/join", { code: s.modules.join_code });
      await api(user, "POST", `/courses/${s.course_id}/join`, {});
      for (const id of [kyrgyz, chemistry, history, physics]) await api(user, "POST", `/courses/${id}/join`, {});
      const marks: [string, string][] = [
        [s.course_id, "award"], [s.modules.course_id, "book-open"], [kyrgyz, "languages"], [chemistry, "flask-conical"],
        [history, "landmark"], [physics, "cover"],
      ];

      await page.setViewportSize(VIEWPORTS.desktop);
      await signIn(page, user);
      await page.goto(`/${L}/home`);
      // redesign slice 3: no sidebar rows any more; the top bar's search draws each course's mark (subject or family)
      const search = topBar(page).getByRole("searchbox", { name: t("student.top.search") });
      await search.fill("ОРТ: ");
      for (const [id, key] of [[kyrgyz, "languages"], [history, "landmark"], [physics, "atom"]] as const) {
        await expect(page.locator(`a[data-search-result][href="/${L}/courses/${id}"] [data-icon]`), `search row ${key}`).toHaveAttribute("data-icon", key);
      }
      await search.fill("");
      // no default cover uses the brand's graduation cap
      await expect(page.locator("main svg.lucide-graduation-cap")).toHaveCount(0);
      await expect(page.locator("header svg.lucide-graduation-cap")).toHaveCount(0);
      // the hub cards: the default cover draws the same mark, a covered course its picture
      const card = (id: string) => page.locator("main li").filter({ has: page.locator(`a[href="/${L}/courses/${id}"]`) }).first();
      for (const [id, key] of marks) {
        if (key === "cover") await expect(card(id).locator("img").first()).toBeVisible();
        // redesign slice 5: an exam's home card shows its parts as subject circles (no cover, no family mark)
        // brand rework Phase 2: the exam card shows one identity tile (the exam mark), not its parts
        else if (id === s.course_id) await expect(card(id).locator('[data-icon="award"]'), "hub exam card mark").toHaveCount(1);
        else await expect(card(id).locator(`[data-icon="${key}"]`), `hub card ${key}`).toHaveCount(1);
      }
      const shot = async (name: string) => {
        if (!process.env.S9_SHOTS) return;
        await settle(page);
        await page.screenshot({ path: path.join(process.env.S9_SHOTS, `${name}.png`), fullPage: true, animations: "disabled", caret: "hide" });
      };
      for (const width of [1440, 1920]) {
        await page.setViewportSize({ width, height: 900 });
        await shot(`home-${width}-ru`);
      }
      // the catalog's cards (НЦТ chip): chemistry's flask
      await page.goto(`/${L}/courses/catalog?exam=nct`);
      const catalogCard = page.locator("main li").filter({ has: page.locator(`a[href*="${chemistry}"]`) }).first();
      await expect(catalogCard.locator('[data-icon="flask-conical"]')).toHaveCount(1);
      for (const width of [1440, 1920]) {
        await page.setViewportSize({ width, height: 900 });
        await shot(`catalog-nct-${width}-ru`);
      }
      await page.goto(`/${L}/courses/catalog?exam=ort`);
      await expect(page.locator("main").getByText("ОРТ: История").first()).toBeVisible();
      await shot("catalog-ort-1920-ru");

      // phone: the hub's cards carry the same marks
      await page.setViewportSize(VIEWPORTS.phone);
      await page.goto(`/${L}/home`);
      await shot("home-375-ru");
      for (const [id, key] of marks) {
        if (key !== "cover") await expect(card(id).locator(`[data-icon="${key}"]`), `phone hub card ${key}`).toHaveCount(1);
      }
      await page.goto(`/${L}/courses/catalog?exam=ort`);
      await shot("catalog-ort-375-ru");
    } finally {
      for (const id of made) await api(s.admin, "DELETE", `/courses/${id}`);
    }
  });

  test("people who teach keep the AppHeader, also on /home", async ({ page }) => {
    const s = seed();
    await page.setViewportSize(VIEWPORTS.desktop);
    await signIn(page, s.admin);
    await page.goto(`/${L}/courses`);
    await expect(page.getByRole("navigation", { name: t("shell.areas.label") })).toBeVisible();
    await expect(page.getByRole("navigation", { name: t("student.nav.label") })).toHaveCount(0);
    await page.goto(`/${L}/home`);
    await page.waitForURL(new RegExp(`/${L}/courses$`));
    await expect(page.locator("[data-shell]").first()).toHaveAttribute("data-shell", "app");
    await expect(page.getByRole("navigation", { name: t("student.nav.label") })).toHaveCount(0);
    // an old link: ?view=teaching opens the same list without the parameter
    await page.goto(`/${L}/courses?view=teaching`);
    await page.waitForURL(new RegExp(`/${L}/courses$`));
  });

  test("old links: /courses and ?view=learning open the hub for a learner, #catalog the catalog", async ({ page }) => {
    const s = seed();
    await page.setViewportSize(VIEWPORTS.desktop);
    await signIn(page, s.students["vis-desktop-ru"]);
    await page.goto(`/${L}/courses?view=learning`);
    await page.waitForURL(new RegExp(`/${L}/home$`));
    await page.goto(`/${L}/courses`);
    await page.waitForURL(new RegExp(`/${L}/home$`));
    await page.goto(`/${L}/courses#catalog`);
    await page.waitForURL(new RegExp(`/${L}/courses/catalog$`));
  });
});
