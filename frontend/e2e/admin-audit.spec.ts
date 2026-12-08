// Admin review 2026-12 #1-#3 (docs/archive/2026-12-06_ADMIN_REVIEW_2026-12.md): the audit log in ru shows a label for every action
// (no raw `x.y` codes), the object is named with a link to its admin page, «Детали» are labelled rows with the raw JSON
// only behind «Для разработчиков», and Organization → Журнал lists the school's member additions
// (`details.organization_id`). With AUDIT_SHOTS_DIR set it writes ru / ky / en screenshots at 375 and 1440.
import fs from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { expectNoRawKeys, seed, settle, signIn, tr, VIEWPORTS } from "./helpers";

const SHOTS = process.env.AUDIT_SHOTS_DIR || "";
const RAW_CODE = /^[a-z_]+(\.[a-z_]+)+$/;

async function shots(page: Page, name: string): Promise<void> {
  if (!SHOTS) return;
  fs.mkdirSync(SHOTS, { recursive: true });
  for (const size of [VIEWPORTS.phone, VIEWPORTS.desktop]) {
    await page.setViewportSize(size);
    await settle(page, false);
    await page.waitForTimeout(150);
    await page.screenshot({ path: path.join(SHOTS, `${name}-${size.width}.png`), fullPage: true });
  }
  await page.setViewportSize(VIEWPORTS.desktop);
}

/** The visible action cells (desktop table: the row headers) of the audit table. */
async function actionTexts(page: Page): Promise<string[]> {
  return page.locator("main table tbody tr th").allInnerTexts();
}

test("Audit log: every action labelled, named objects, labelled details; the org journal lists member additions", async ({ page }) => {
  await page.setViewportSize(VIEWPORTS.desktop);
  const s = seed();
  const school = s.org_admin;
  await signIn(page, s.admin);

  await page.goto("/ru/admin/audit-log");
  await expect(page.getByRole("heading", { level: 1, name: tr("ru", "platformAdmin.audit.title") })).toBeVisible();
  await expect(page.locator("main table tbody tr").first()).toBeVisible();
  await settle(page);
  const actions = await actionTexts(page);
  expect(actions.length).toBeGreaterThan(10);
  const raw = actions.map((a) => a.split("\n")[0].trim()).filter((a) => RAW_CODE.test(a) || a.startsWith(tr("ru", "platformAdmin.audit.otherAction")));
  expect(raw, "audit actions without a ru label").toEqual([]);
  await expectNoRawKeys(page);
  await shots(page, "01-audit-log-ru");

  // #2: a member addition names the person and the school, with links to their admin pages
  await page.getByRole("combobox", { name: tr("ru", "platformAdmin.audit.action"), exact: true }).selectOption("organization.member.add");
  await page.getByRole("button", { name: tr("ru", "platformAdmin.audit.apply"), exact: true }).click();
  const row = page.locator("main table tbody tr").filter({ hasText: school.maths.name });
  await expect(row.first()).toBeVisible();
  await expect(row.first().locator("th")).toContainText(tr("ru", "platformAdmin.auditActions.organization_member_add"));
  await expect(row.first().getByRole("link", { name: school.maths.name })).toHaveAttribute("href", `/ru/admin/users/${school.maths.profile.id}`);

  await row.first().getByRole("button", { name: tr("ru", "platformAdmin.audit.details") }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText(tr("ru", "platformAdmin.audit.detailKeys.organization_id"), { exact: true })).toBeVisible();
  await expect(dialog.getByRole("link", { name: "Лицей 61 E2E" })).toHaveAttribute("href", `/ru/admin/organizations/${school.organization_id}`);
  await expect(dialog.getByText(tr("ru", "organizations.roles.teacher"), { exact: true })).toBeVisible();
  const json = dialog.locator("pre");
  await expect(json).toBeHidden(); // raw JSON only behind «Для разработчиков»
  await shots(page, "02-details-ru");
  await dialog.getByText(tr("ru", "platformAdmin.audit.devToggle")).click();
  await expect(json).toBeVisible();
  await expect(json).toContainText("organization.member.add");
  await page.keyboard.press("Escape");

  // #3: Organization → Журнал lists the school's member additions (target = the person, details.organization_id)
  await page.goto(`/ru/admin/organizations/${school.organization_id}`);
  await page.getByRole("tab", { name: tr("ru", "organizations.admin.tabs.log") }).click();
  const journal = page.locator("main table tbody tr");
  await expect(journal.filter({ hasText: school.maths.name }).first()).toBeVisible();
  await expect(journal.filter({ hasText: school.org_admin.name }).first()).toBeVisible();
  const memberAdds = journal.filter({ has: page.locator("th", { hasText: tr("ru", "platformAdmin.auditActions.organization_member_add") }) });
  expect(await memberAdds.count()).toBeGreaterThanOrEqual(3);
  await expectNoRawKeys(page);
  await shots(page, "03-org-journal-ru");

  if (SHOTS) {
    for (const lang of ["ky", "en"] as const) {
      await page.goto(`/${lang}/admin/audit-log`);
      await expect(page.locator("main table tbody tr").first()).toBeVisible();
      await shots(page, `01-audit-log-${lang}`);
      await page.getByRole("textbox", { name: tr(lang, "platformAdmin.audit.action"), exact: true }).fill("organization.member.add");
      await page.getByRole("button", { name: tr(lang, "platformAdmin.audit.apply"), exact: true }).click();
      const r = page.locator("main table tbody tr").filter({ hasText: school.maths.name }).first();
      await r.getByRole("button", { name: tr(lang, "platformAdmin.audit.details") }).click();
      await expect(page.getByRole("dialog")).toBeVisible();
      await shots(page, `02-details-${lang}`);
      await page.keyboard.press("Escape");
      await page.goto(`/${lang}/admin/organizations/${school.organization_id}`);
      await page.getByRole("tab", { name: tr(lang, "organizations.admin.tabs.log") }).click();
      await expect(page.locator("main table tbody tr").filter({ hasText: school.maths.name }).first()).toBeVisible();
      await shots(page, `03-org-journal-${lang}`);
    }
  }
});
