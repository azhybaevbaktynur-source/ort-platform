// Admin fix round 2026-12, slice B (docs/archive/2026-12-06_ADMIN_REVIEW_2026-12.md #5, #7): unknown URLs render the 404 page with
// no hydration error (React #418 fails the test), an unknown admin URL keeps the admin navigation, and a wrong or old
// user / organization / gift-code batch id shows the admin not-found state (no Retry, no email or form message).
// With ADMIN_NF_SHOTS=1 it also writes ru/ky/en screenshots at 375 and 1440 px to $E2E_DIR/admin-not-found/.
import { expect, test, type Page } from "@playwright/test";
import { expectNoRawKeys, seed, signIn, tr, uxShots, VIEWPORTS } from "./helpers";

const SHOTS = !!process.env.ADMIN_NF_SHOTS;
const LANGS = ["ru", "ky", "en"] as const;

/** Uncaught page errors and console errors, except the expected 404 answers (the document itself and the API GET). */
function collectErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
  page.on("console", (m) => {
    if (m.type() !== "error") return;
    if (/Failed to load resource: the server responded with a status of 404/.test(m.text())) return;
    errors.push(`console: ${m.text()}`);
  });
  return errors;
}

test("unknown public URL: 404 page in the URL's language, no hydration error", async ({ page }) => {
  await page.setViewportSize(VIEWPORTS.desktop);
  const errors = collectErrors(page);
  for (const lang of LANGS) {
    const res = await page.goto(`/${lang}/no-such-page/deeper`);
    expect(res?.status()).toBe(404);
    await page.waitForLoadState("networkidle");
    await expect(page.getByRole("heading", { level: 1, name: tr(lang, "mascot.notFound.title") })).toBeVisible();
    await expect(page.getByRole("link", { name: tr(lang, "mascot.notFound.home") })).toHaveAttribute("href", `/${lang}`);
  }
  expect(errors).toEqual([]);
  if (SHOTS) {
    await page.goto("/ru/no-such-page/deeper");
    await uxShots(page, "admin-not-found", "01-public-404", [...LANGS]);
  }
});

test("unknown admin URL: admin navigation stays, link back to the overview", async ({ page }) => {
  await page.setViewportSize(VIEWPORTS.desktop);
  const errors = collectErrors(page);
  await signIn(page, seed().admin);
  for (const lang of LANGS) {
    // the status stays 200 here: the admin shell draws its pages only in the browser (after the admin check), so the
    // server never renders the not-found boundary; the page itself is what counts
    await page.goto(`/${lang}/admin/no-such-page`);
    await page.waitForLoadState("networkidle");
    await expect(page.getByRole("navigation", { name: tr(lang, "platformAdmin.nav.label") })).toBeVisible();
    await expect(page.getByTestId("admin-not-found")).toHaveText(tr(lang, "platformAdmin.notFound.page"));
    await expect(page.getByRole("link", { name: tr(lang, "platformAdmin.notFound.backOverview") })).toHaveAttribute("href", `/${lang}/admin`);
    await expectNoRawKeys(page);
  }
  expect(errors).toEqual([]);
  if (SHOTS) {
    await page.goto("/ru/admin/no-such-page");
    await uxShots(page, "admin-not-found", "02-admin-404", [...LANGS]);
  }
});

const DETAILS = [
  { name: "user", path: "users", key: "user", back: "backUsers", list: "/ru/admin/users" },
  { name: "organization", path: "organizations", key: "organization", back: "backOrganizations", list: "/ru/admin/organizations" },
  { name: "batch", path: "access/batches", key: "batch", back: "backBatches", list: "/ru/admin/access/vouchers" },
];

for (const d of DETAILS) {
  test(`wrong ${d.name} id: admin not-found state, no Retry`, async ({ page }) => {
    await page.setViewportSize(VIEWPORTS.desktop);
    const errors = collectErrors(page);
    await signIn(page, seed().admin);
    for (const id of ["not-a-uuid", "00000000-0000-4000-8000-000000000000"]) {
      await page.goto(`/ru/admin/${d.path}/${id}`);
      await expect(page.getByTestId("admin-not-found")).toHaveText(tr("ru", `platformAdmin.notFound.${d.key}`));
      await expect(page.getByRole("link", { name: tr("ru", `platformAdmin.notFound.${d.back}`) })).toHaveAttribute("href", d.list);
      await expect(page.getByRole("navigation", { name: tr("ru", "platformAdmin.nav.label") })).toBeVisible();
      await expect(page.getByRole("button", { name: tr("ru", "ui.retry") })).toHaveCount(0);
      await expect(page.getByText(tr("ru", "lms.errors.user_not_found"))).toHaveCount(0);
      await expect(page.getByText(tr("ru", "lms.errors.validation_failed"))).toHaveCount(0);
    }
    if (d.name === "batch") {
      // #6: the batch crumb sits under the gift codes page, not under Pro users
      const crumbs = page.getByRole("navigation", { name: tr("ru", "ui.breadcrumbs") });
      await expect(crumbs.getByRole("link", { name: tr("ru", "access.admin.pages.vouchers") })).toBeVisible();
      await expect(crumbs.getByRole("link", { name: tr("ru", "access.admin.pages.pro") })).toHaveCount(0);
    }
    expect(errors).toEqual([]);
    if (SHOTS) await uxShots(page, "admin-not-found", `03-${d.name}`, [...LANGS]);
  });
}
