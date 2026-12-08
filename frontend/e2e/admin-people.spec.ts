// Admin review 2026-12, slice C (docs/archive/2026-12-06_ADMIN_REVIEW_2026-12.md #4, #17, #19, #20, #26): the course participants
// show the enrolment state in words and link to the person page; a student's person page has «Выдать Pro» as the main
// button and «Сделать преподавателем» / «Добавить в организацию» inside the «…» menu (the add dialog does not preselect
// a staff role); a listed draft says «В каталоге после публикации» and every catalog row has «Открыть»; the system
// account is «Системный» and an organization admin who does not teach is labelled; exam templates show
// «Организация / автор» and hide the raw JSON behind «Для разработчиков». With ADM_C_SHOTS_DIR set it writes
// screenshots at 375 and 1440 px in ru, ky and en.
import fs from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { expectNoRawKeys, seed, settle, signIn, tr, VIEWPORTS } from "./helpers";

type Lang = "ru" | "ky" | "en";

const t = (key: string, vars: Record<string, string | number> = {}) => tr("ru", key, vars);
const SHOTS = process.env.ADM_C_SHOTS_DIR || "";
const SIZES = [
  { name: "375", width: 375, height: 812 },
  { name: "1440", width: 1440, height: 900 },
];

/** ru, ky and en at 375 and 1440 (only with ADM_C_SHOTS_DIR); `prepare` re-opens what the shot needs after a reload. */
async function shots(page: Page, name: string, url: string, prepare?: (page: Page, lang: Lang) => Promise<void>): Promise<void> {
  if (!SHOTS) return;
  fs.mkdirSync(SHOTS, { recursive: true });
  for (const lang of ["ru", "ky", "en"] as Lang[]) {
    for (const size of SIZES) {
      await page.setViewportSize({ width: size.width, height: size.height });
      await page.goto(url.replace(/^\/ru\//, `/${lang}/`));
      await settle(page);
      if (prepare) await prepare(page, lang);
      await page.waitForTimeout(200);
      await page.screenshot({ path: path.join(SHOTS, `${name}-${lang}-${size.name}.png`), fullPage: true });
    }
  }
  await page.setViewportSize(VIEWPORTS.desktop);
}

test("course participants: the state in words and a link to the person page (#4)", async ({ page }) => {
  await page.setViewportSize(VIEWPORTS.desktop);
  const s = seed();
  const student = s.course_nav.students.sidebar;
  await signIn(page, s.admin);
  const url = `/ru/admin/courses/${s.course_nav.course_id}`;
  await page.goto(url);
  await page.getByRole("button", { name: t("platformAdmin.courses.showRoster") }).click();
  const row = page.getByRole("row").filter({ hasText: student.email });
  await expect(row).toHaveCount(1);
  await expect(row.getByText(t("courses.people.states.active"), { exact: true })).toBeVisible();
  await expect(row.getByText("active", { exact: true })).toHaveCount(0);
  await expect(row.getByRole("link", { name: student.name })).toHaveAttribute("href", `/ru/admin/users/${student.profile.id}`);
  await expectNoRawKeys(page);
  await shots(page, "01-course-people", url, async (p, lang) => {
    await p.getByRole("button", { name: tr(lang, "platformAdmin.courses.showRoster") }).click();
    await settle(p);
  });
});

test("a student's person page: «Выдать Pro» first, the teacher and organization actions in the «…» menu (#17)", async ({ page }) => {
  await page.setViewportSize(VIEWPORTS.desktop);
  const s = seed();
  const student = s.teacher_signup.student;
  await signIn(page, s.admin);
  const url = `/ru/admin/users/${student.profile.id}`;
  await page.goto(url);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  const header = page.locator("main header").first();
  await expect(header.getByRole("button", { name: t("access.admin.pro.grant"), exact: true })).toBeVisible();
  // the two moved actions are not buttons on the page any more
  await expect(page.getByRole("button", { name: t("platformAdmin.users.grantTeacher"), exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: t("organizations.adminUser.addToOrg"), exact: true })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: t("organizations.adminUser.addToOrg"), exact: true })).toHaveCount(0);

  // «Выдать Pro» opens the grant dialog
  await header.getByRole("button", { name: t("access.admin.pro.grant"), exact: true }).click();
  const pro = page.locator("dialog[open]");
  await expect(pro).toBeVisible();
  await pro.getByRole("button", { name: t("ui.cancel") }).click();
  await expect(pro).toHaveCount(0);

  // the «…» menu holds «Сделать преподавателем» and «Добавить в организацию»
  await page.getByRole("button", { name: t("coursePage.moreActions") }).click();
  await expect(page.getByRole("menuitem", { name: t("platformAdmin.users.grantTeacher") })).toBeVisible();
  await page.getByRole("menuitem", { name: t("organizations.adminUser.addToOrg") }).click();
  const add = page.getByRole("dialog", { name: t("organizations.adminUser.addToOrg") });
  await expect(add).toBeVisible();
  // a student account: no staff role is preselected
  await expect(add.getByLabel(t("organizations.adminUser.role"))).toHaveValue("");
  await expect(add.getByText(t("organizations.adminUser.studentRoleHint"))).toBeVisible();
  await expect(add.getByRole("button", { name: t("organizations.adminUser.addToOrg") })).toBeDisabled();
  await expectNoRawKeys(page);
  await add.getByRole("button", { name: t("ui.cancel") }).click();
  await expect(add).toHaveCount(0);

  // a teacher keeps the teacher action as the main button
  await page.goto(`/ru/admin/users/${s.course_nav.teacher.profile.id}`);
  await expect(page.locator("main header").first().getByRole("button", { name: t("platformAdmin.users.revokeTeacher") })).toBeVisible();
  await expect(page.getByRole("button", { name: t("access.admin.pro.grant"), exact: true })).toHaveCount(1); // the access card's own

  await shots(page, "02-person", url);
  await shots(page, "03-person-menu", url, async (p, lang) => {
    await p.getByRole("button", { name: tr(lang, "coursePage.moreActions") }).click();
  });
  await shots(page, "04-person-add-org", url, async (p, lang) => {
    await p.getByRole("button", { name: tr(lang, "coursePage.moreActions") }).click();
    await p.getByRole("menuitem", { name: tr(lang, "organizations.adminUser.addToOrg") }).click();
    await settle(p);
  });
});

test("catalog and courses: a listed draft says «после публикации», every catalog row opens (#19)", async ({ page }) => {
  await page.setViewportSize(VIEWPORTS.desktop);
  const s = seed();
  await signIn(page, s.admin);
  const url = "/ru/admin/catalog?state=listed";
  await page.goto(url);
  const rows = page.getByRole("row").filter({ has: page.getByRole("link") });
  await expect(rows.first()).toBeVisible();
  const n = await rows.count();
  for (let i = 0; i < n; i++) {
    await expect(rows.nth(i).getByRole("link", { name: t("platformAdmin.catalog.open"), exact: true })).toBeVisible();
  }
  const draft = page.getByRole("row").filter({ hasText: "Мастеркласс E2E" });
  if (await draft.count()) {
    await expect(draft.getByText(t("platformAdmin.catalog.listedAfterPublish"))).toBeVisible();
    await expect(draft.getByRole("link", { name: t("platformAdmin.catalog.open"), exact: true })).toHaveAttribute("href", `/ru/admin/courses/${s.item3.lesson_course_id}`);
    await page.goto("/ru/admin/courses");
    await page.locator("main").getByRole("searchbox").fill("Мастеркласс");
    await expect(page.getByRole("row").filter({ hasText: "Мастеркласс E2E" }).getByText(t("platformAdmin.catalog.listedAfterPublish"))).toBeVisible();
  }
  await expectNoRawKeys(page);
  await shots(page, "05-catalog-listed", url);
  await shots(page, "06-courses", "/ru/admin/courses");
});

test("teachers: the system account is «Системный», a non-teaching org admin is labelled (#20)", async ({ page }) => {
  await page.setViewportSize(VIEWPORTS.desktop);
  const s = seed();
  await signIn(page, s.admin);
  await page.goto("/ru/admin/teachers");
  const search = page.locator("main").getByRole("searchbox");
  await search.fill("platform.invalid");
  const system = page.getByRole("row").filter({ hasText: "platform.invalid" }).first();
  await expect(system.getByText(t("platformAdmin.teachers.system"), { exact: true })).toBeVisible();
  await expect(system.getByText(t("platformAdmin.accountStatus.disabled"), { exact: true })).toHaveCount(0);
  await search.fill(s.org_admin.org_admin.email);
  const admin = page.getByRole("row").filter({ hasText: s.org_admin.org_admin.email });
  await expect(admin.getByText(t("platformAdmin.teachers.orgAdminOnly"), { exact: true })).toBeVisible();
  await expectNoRawKeys(page);
  await shots(page, "07-teachers", "/ru/admin/teachers");
});

test("exam templates: «Организация / автор», the JSON behind «Для разработчиков» (#26)", async ({ page }) => {
  await page.setViewportSize(VIEWPORTS.desktop);
  const s = seed();
  const d = s.teacher_signup;
  await signIn(page, s.admin);
  await page.goto("/ru/admin/exam-templates");
  await expect(page.getByRole("columnheader", { name: t("examTemplates.list.owner") })).toBeVisible();
  const row = page.getByRole("row").filter({ hasText: d.personal_template_name });
  await expect(row.getByText(d.independent.name, { exact: true })).toBeVisible();
  await expectNoRawKeys(page);
  await shots(page, "08-templates", "/ru/admin/exam-templates");

  const url = `/ru/admin/exam-templates/${d.personal_template_id}`;
  await page.goto(url);
  const dev = page.getByRole("switch", { name: t("examTemplates.specForm.developers") });
  await expect(dev).toBeVisible();
  await expect(dev).toHaveAttribute("aria-checked", "false");
  await expect(page.getByLabel(t("examTemplates.specForm.json"))).toHaveCount(0);
  await dev.click();
  await expect(page.getByLabel(t("examTemplates.specForm.json"))).toBeVisible();
  await shots(page, "09-template-editor", url, async (p, lang) => {
    await p.getByRole("switch", { name: tr(lang, "examTemplates.specForm.developers") }).click();
  });
});
