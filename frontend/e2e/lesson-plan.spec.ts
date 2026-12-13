import fs from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { api, linkLessonCourse, seed, settle, signIn, tr, VIEWPORTS, type SeedUser } from "./helpers";

/**
 * Student step 1 S3 (docs/designs/student-lessons.md §6.2, §7; approved mock_lessons_{1440,375}): the «Уроки» tab
 * as a plan. The platform admin builds a platform lesson course with the ORT profile (linked to the seeded ORT course
 * in the scratch database; since one course per exam the ORT course itself opens the exam's Уроки (the plan), not the syllabus; the ORT modules
 * student joins it and has no pass): three stages, five modules with stored subjects (one ungrouped, one Pro in stage 3), page lessons and a lesson
 * check (`placement = lesson`) attached to the first math lesson. The student has seen the stage 1 lesson. The tab: one
 * (visually hidden) h1, no «О курсе»; the «Далее» card names the next lesson with «Продолжить» and two figures
 * «Уроки 1 из 6» and «Проверки 0 из 1»; stage 1 is finished (one line, «Пройден»), stage 2 is current and open
 * («Модуль 1 из 2») with its current module open, stage 3 is closed («1 модуль»); the ungrouped module follows without a
 * stage; the attached check is a chip on its lesson, never a row; a Pro lesson is muted with a lock and links to the
 * lesson page; one Pro bar and one Pro link on the page. Chips «Мой план · Математика · Аналогии · Чтение · Грамматика»:
 * a subject shows its modules only, survives a reload (`?subject=`), «Мой план» brings the stages back. 375 / 1440 px:
 * no horizontal scroll; screenshots into $SUX_S3_SHOTS (default /tmp/sux_s3_shots). Cleanup removes everything.
 */

const L = "ru" as const;
const t = (key: string, vars: Record<string, string | number> = {}) => tr(L, key, vars);
const SHOTS = path.resolve(process.env.SUX_S3_SHOTS || "/tmp/sux_s3_shots");

const S1 = "Знакомство E2E";
const S2 = "Метод E2E";
const S3 = "Дальше E2E";
const MA = "Как устроен экзамен E2E";
const MB1 = "Математика: сравнение E2E";
const MB2 = "Аналогии: связи E2E";
const MC = "Чтение: Pro E2E";
const MU = "Грамматика: без этапа E2E";
const PA = "Что проверяет экзамен";
const PB1 = "Сравнение величин: метод";
const PB2A = "Что такое аналогия";
const PB2B = "Пять типов связей";
const PC = "Главная мысль текста";
const PU = "Лексика и сочетаемость";
const QUIZ = "Проверь себя E2E";

async function noHorizontalScroll(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
}

async function shots(page: Page, name: string) {
  fs.mkdirSync(SHOTS, { recursive: true });
  for (const width of [1440, 375]) {
    await page.setViewportSize({ width, height: 900 });
    await settle(page);
    await noHorizontalScroll(page);
    await page.screenshot({ path: path.join(SHOTS, `${name}-${width}-ru.png`), fullPage: true, animations: "disabled", caret: "hide" });
  }
  await page.setViewportSize(VIEWPORTS.desktop);
  await settle(page);
}

test.describe("lesson plan (ru)", () => {
  test("stages, current stage open, subject chips, two figures, no About, attached check chip, one Pro bar", async ({ browser }) => {
    test.setTimeout(240_000);
    const s = seed();
    const ort = await api(s.admin, "GET", `/courses/${s.course_id}`);
    const course = await api(s.admin, "POST", "/courses", {
      title: { ru: "План уроков E2E" }, languages: ["ru"], default_language: "ru", organization_id: ort.organization_id,
    });
    const cid = course.id as string;
    linkLessonCourse(cid, s.course_id); // the ORT profile (module subjects)
    await api(s.admin, "POST", `/courses/${cid}/publish`);
    await api(s.admin, "PATCH", `/courses/${cid}`, { enrollment_mode: "open", visibility: "catalog" });
    const base = `/${L}/courses/${cid}`;
    const admin = s.admin;
    const student: SeedUser = s.modules.ort_student;
    const modules: string[] = [];
    const pages: string[] = [];
    const stages: string[] = [];
    let quiz: { assessment_id: string; assignment: { id: string } } | null = null;
    const ctx = await browser.newContext({ viewport: VIEWPORTS.desktop, locale: "ru-RU", timezoneId: "UTC", colorScheme: "light" });
    try {
      const stage = async (title: string) => {
        const st = await api(admin, "POST", `/courses/${cid}/stages`, { title: { ru: title } });
        stages.push(st.id);
        return st.id as string;
      };
      const mod = async (title: string, subject: string, stageId: string | null, extra: Record<string, unknown> = {}) => {
        const m = await api(admin, "POST", `/courses/${cid}/modules`, { title: { ru: title }, published: true, subject, stage_id: stageId, ...extra });
        modules.push(m.id);
        return m.id as string;
      };
      const lesson = async (m: string, title: string, minutes: number) => {
        const pg = await api(admin, "POST", `/courses/${cid}/pages`, { title, language: "ru", body_md: `Текст: ${title}`, published: true });
        pages.push(pg.id);
        const it = await api(admin, "POST", `/courses/${cid}/modules/${m}/items`, { kind: "page", page_id: pg.id, published: true, duration_s: minutes * 60 });
        return it.id as string;
      };

      const s1 = await stage(S1);
      const s2 = await stage(S2);
      const s3 = await stage(S3);
      const ma = await mod(MA, "general", s1);
      const pa = await lesson(ma, PA, 8);
      const mb1 = await mod(MB1, "math", s2);
      const pb1 = await lesson(mb1, PB1, 10);
      // the lesson check: a quiz placed in the lesson, two seeded questions, attached to its page
      const q = await api(admin, "POST", `/courses/${cid}/modules/${mb1}/quiz`, {
        kind: "quiz", title: { ru: QUIZ }, quiz: { languages: ["ru"], placement: "lesson" },
      });
      quiz = { assessment_id: q.assessment_id, assignment: q.assignment };
      const qbase = `/courses/${cid}/assessments/${q.assessment_id}`;
      const sec = await api(admin, "POST", `${qbase}/sections`, { title: { ru: "Часть 1" } });
      // two questions of the lesson course's own bank (the seeded ORT bank belongs to the ORT course)
      const bank = await api(admin, "POST", `/courses/${cid}/banks`, { title: "Банк плана E2E", default_language: "ru" });
      const qids: string[] = [];
      for (const n of [1, 2]) {
        qids.push((await api(admin, "POST", `/courses/${cid}/banks/${bank.id}/questions`, {
          type: "single_choice", language: "ru", stem: `Сколько будет ${n} + ${n}?`, section: "math_2",
          data: { choices: [{ id: "A", text: String(2 * n) }, { id: "B", text: String(2 * n + 1) }], correct: "A" },
        })).id);
      }
      await api(admin, "POST", `${qbase}/sections/${sec.id}/items/bulk`, { question_ids: qids });
      await api(admin, "POST", `${qbase}/publish`, {});
      await api(admin, "PATCH", `/courses/${cid}/modules/${mb1}/items/${q.item.id}`, { lesson_item_id: pb1 });
      const mb2 = await mod(MB2, "analogies", s2);
      await lesson(mb2, PB2A, 10);
      await lesson(mb2, PB2B, 12);
      const mc = await mod(MC, "reading", s3, { access_tier: "paid" });
      const pc = await lesson(mc, PC, 9);
      const mu = await mod(MU, "grammar", null);
      await lesson(mu, PU, 11);

      // the student joins and has seen the stage 1 lesson
      await api(student, "POST", `/courses/${cid}/join`, {});
      await api(student, "GET", `/courses/${cid}/modules`);
      await api(student, "POST", `/courses/${cid}/modules/${ma}/items/${pa}/view`, {});
      const out = await api(student, "GET", `/courses/${cid}/modules`);
      expect(out.progress).toMatchObject({ done: 1, total: 6, checks_done: 0, checks_total: 1 });
      expect(out.stages.map((x: { id: string }) => x.id)).toEqual([s1, s2, s3]);

      const page = await ctx.newPage();
      await signIn(page, student);
      await page.goto(`${base}/lessons`);
      const main = page.getByRole("main");

      // ---- one h1 (the tab), no «О курсе» on Уроки
      await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(t("course.tabs.lessons"));
      await expect(page.getByRole("heading", { name: t("modules.syllabus.aboutTitle") })).toHaveCount(0);

      // ---- «Далее»: the next lesson, «Продолжить», two figures
      const next = page.locator('section[aria-labelledby="course-overview-title"]');
      await expect(next.getByText(t("modules.plan.next"), { exact: true })).toBeVisible();
      await expect(next.getByRole("heading", { name: PB1 })).toBeVisible();
      await expect(next.getByRole("link", { name: t("modules.plan.continue") })).toHaveAttribute("href", `${base}/modules/${mb1}/items/${pb1}`);
      const lessonsBar = next.getByRole("progressbar", { name: t("modules.plan.lessonsFigure") });
      await expect(lessonsBar).toHaveAttribute("aria-valuenow", "1");
      await expect(lessonsBar).toHaveAttribute("aria-valuemax", "6");
      const checksBar = next.getByRole("progressbar", { name: t("modules.plan.checksFigure") });
      await expect(checksBar).toHaveAttribute("aria-valuenow", "0");
      await expect(checksBar).toHaveAttribute("aria-valuemax", "1");
      await expect(next).toContainText(t("modules.plan.figureValue", { done: 1, total: 6 }));

      // ---- one Pro bar under the card, one Pro link on the page
      const bar = page.getByRole("region", { name: t("access.courseBar.title") });
      await expect(bar).toHaveCount(1);
      await expect(main.locator(`a[href="/${L}/pro"]`)).toHaveCount(1);

      // ---- stages: 1 finished (closed, «Пройден»), 2 current (open, «Модуль 1 из 2»), 3 closed («1 модуль»)
      const stageBtn = (id: string) => page.locator(`#stage-${id}`).getByRole("button").first();
      await expect(stageBtn(s1)).toHaveAttribute("aria-expanded", "false");
      await expect(page.locator(`#stage-${s1}`)).toContainText(t("modules.plan.stageDone"));
      await expect(stageBtn(s2)).toHaveAttribute("aria-expanded", "true");
      await expect(page.locator(`#stage-${s2}`)).toContainText(t("modules.plan.stageModuleOf", { k: 1, n: 2 }));
      await expect(stageBtn(s3)).toHaveAttribute("aria-expanded", "false");
      await expect(page.locator(`#stage-${s3}`)).toContainText(t("modules.plan.stageModules_one", { count: 1 }));
      await expect(stageBtn(s2)).toHaveAccessibleName(`${t("modules.plan.stage", { n: 2 })} ${S2}`);

      // ---- the current module is open; the attached check is a chip on its lesson, never a row
      const secB1 = page.locator(`#module-${mb1}`);
      await expect(secB1.getByRole("button", { name: MB1, exact: true })).toHaveAttribute("aria-expanded", "true");
      await expect(page.locator(`#module-${mb2}`).getByRole("button", { name: MB2, exact: true })).toHaveAttribute("aria-expanded", "false");
      const rowB1 = secB1.getByRole("link", { name: new RegExp(PB1) });
      await expect(rowB1).toHaveAttribute("href", `${base}/modules/${mb1}/items/${pb1}`);
      await expect(rowB1).toHaveAttribute("aria-current", "step");
      await expect(rowB1).toContainText(t("modules.plan.check"));
      await expect(rowB1).toContainText(t("modules.overview.durationMin", { n: 10 }));
      await expect(main.getByRole("link", { name: new RegExp(QUIZ) })).toHaveCount(0);

      // ---- the ungrouped module follows the stages, without a stage
      const secU = page.locator(`#module-${mu}`);
      await expect(secU.getByRole("button", { name: MU, exact: true })).toBeVisible();
      expect(await secU.evaluate((el) => !el.closest('[data-stage]'))).toBe(true);

      // ---- the Pro lesson: muted with a lock, a link to the lesson page (no per-row button)
      await stageBtn(s3).click();
      const secC = page.locator(`#module-${mc}`);
      await expect(secC.getByText(t("modules.overview.pro"), { exact: true })).toBeVisible();
      await secC.getByRole("button", { name: MC, exact: true }).click();
      const rowC = secC.getByRole("link", { name: new RegExp(PC) });
      await expect(rowC).toHaveAttribute("href", `${base}/modules/${mc}/items/${pc}`);
      await expect(rowC).toContainText(t("modules.syllabus.status.locked"));
      await expect(main.locator(`a[href="/${L}/pro"]`)).toHaveCount(1);
      await stageBtn(s3).click();
      await settle(page);
      await shots(page, "lessons");

      // ---- chips: a subject shows its modules only, survives a reload; «Мой план» brings the stages back
      const chips = page.getByRole("group", { name: t("modules.plan.chipsLabel") });
      const names = ["myPlan", "subject.math", "subject.analogies", "subject.reading", "subject.grammar"].map((k) => t(`modules.plan.${k}`));
      expect((await chips.getByRole("button").allInnerTexts()).map((x) => x.trim())).toEqual(names);
      await expect(chips.getByRole("button", { name: t("modules.plan.myPlan") })).toHaveAttribute("aria-pressed", "true");
      await chips.getByRole("button", { name: t("modules.plan.subject.analogies") }).click();
      await expect(chips.getByRole("button", { name: t("modules.plan.subject.analogies") })).toHaveAttribute("aria-pressed", "true");
      await expect(page).toHaveURL(/\?subject=analogies$/);
      await expect(page.locator(`#module-${mb2}`).getByRole("button", { name: MB2, exact: true })).toHaveAttribute("aria-expanded", "true");
      await expect(page.locator(`#module-${mb1}`)).toHaveCount(0);
      await expect(page.locator('[data-stage]')).toHaveCount(0);
      await shots(page, "lessons-analogies");
      await page.reload();
      await expect(chips.getByRole("button", { name: t("modules.plan.subject.analogies") })).toHaveAttribute("aria-pressed", "true");
      await expect(page.locator(`#module-${mb2}`)).toBeVisible();
      await expect(page.locator(`#module-${mu}`)).toHaveCount(0);
      await chips.getByRole("button", { name: t("modules.plan.myPlan") }).click();
      await expect(page).toHaveURL(new RegExp(`${base}/lessons$`));
      await expect(page.locator('[data-stage]')).toHaveCount(3);

      // ---- phone: the chips scroll inside their row, never the page
      await page.setViewportSize(VIEWPORTS.phone);
      await settle(page);
      await noHorizontalScroll(page);
      await expect(chips.getByRole("button", { name: t("modules.plan.myPlan") })).toBeInViewport();
    } finally {
      await ctx.close();
      for (const id of modules.reverse()) await api(admin, "DELETE", `/courses/${cid}/modules/${id}`).catch(() => undefined);
      if (quiz) {
        await api(admin, "DELETE", `/courses/${cid}/assignments/${quiz.assignment.id}`, undefined, [200, 204, 404, 405, 409]).catch(() => undefined);
        await api(admin, "DELETE", `/courses/${cid}/assessments/${quiz.assessment_id}`, undefined, [200, 204, 404, 405, 409]).catch(() => undefined);
      }
      for (const id of pages) await api(admin, "DELETE", `/courses/${cid}/pages/${id}`).catch(() => undefined);
      for (const id of stages) await api(admin, "DELETE", `/courses/${cid}/stages/${id}`).catch(() => undefined);
      await api(admin, "DELETE", `/courses/${cid}`, undefined, [200, 204, 404]).catch(() => undefined);
    }
  });
});
