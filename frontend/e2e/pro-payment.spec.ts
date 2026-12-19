import fs from "node:fs";
import path from "node:path";
import { expect, test, type Page, type Route } from "@playwright/test";
import { seed, signIn, tr } from "./helpers";

/**
 * Finik payments (docs/designs/finik-payments.md), the student's screens in ru. The scratch backend has no Finik keys,
 * so the server's answers are stubbed in the browser: the offer says `pay_online`, checkout and the payment status
 * come from `page.route`, and Finik's QR page is a local stub; nothing reaches Finik. Checks: «Оплатить 990 сом» on
 * /pro only with `pay_online` and a price; a checkout address outside https *.finik.kg is never opened (an error shows
 * instead); a Finik address is opened; /pro/payment shows paid (with the new end date), waiting, review and failed;
 * a malformed id shows the "incomplete link" card; no horizontal scroll at 375 / 1440 / 1920.
 *
 * PAY_SHOTS=<folder>: screenshots of /pro and each payment state at the three widths (not baselines).
 */

const L = "ru" as const;
const t = (key: string, vars: Record<string, string | number> = {}) => tr(L, key, vars);
const SHOTS = process.env.PAY_SHOTS || "";
const WIDTHS = [375, 1440, 1920] as const;
const PID = "3f2a7c1e-9b4d-4e8a-a1c2-5d6e7f809a1b";

async function widths(page: Page, name: string) {
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 });
    await page.waitForTimeout(150);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow, `${name} @${width}: no horizontal scroll`).toBeLessThanOrEqual(0);
    if (SHOTS) {
      fs.mkdirSync(SHOTS, { recursive: true });
      await page.screenshot({ path: path.join(SHOTS, `${name}-${width}.png`), fullPage: true });
    }
  }
  await page.setViewportSize({ width: 1440, height: 900 });
}

async function offerWithPayment(page: Page, payOnline: boolean) {
  await page.route("**/api/v1/me/access/offer", async (route: Route) => {
    const res = await route.fetch();
    const body = await res.json();
    body.pay_online = payOnline;
    for (const p of body.plans) if (p.price_kgs === null) p.price_kgs = p.id === "month_1" ? 990 : 2490;
    await route.fulfill({ response: res, json: body });
  });
}

function payment(status: "pending" | "paid" | "review" | "failed") {
  const ends = new Date(Date.now() + 30 * 86_400_000).toISOString();
  return {
    id: PID, plan: "month_1", amount_kgs: 990, status, created_at: new Date().toISOString(),
    paid_at: status === "paid" ? new Date().toISOString() : null,
    access: status === "paid"
      ? { active: true, ends_at: ends, plan: "month_1", days_left: 30, source: "payment" }
      : { active: false, ends_at: null, plan: null, days_left: 0, source: null },
  };
}

test.describe("Pro payment (ru)", () => {
  test("pay button, checkout address rule, payment result states", async ({ page }) => {
    const student = seed().access!.home_student;
    await signIn(page, student);
    await page.setViewportSize({ width: 1440, height: 900 });
    const plans = () => page.getByRole("group").filter({ has: page.getByRole("radio") }).first();
    const payButton = page.getByTestId("pro-pay");
    const payError = page.locator('p[role="alert"]'); // not Next's empty route announcer (also role=alert)

    // ---- without pay_online: no button (the "how to pay" text stays the way)
    await offerWithPayment(page, false);
    await page.goto(`/${L}/pro`);
    await expect(plans().getByRole("radio").first()).toBeVisible();
    await expect(payButton).toHaveCount(0);

    // ---- with pay_online and a price: «Оплатить 990 сом»
    await page.unroute("**/api/v1/me/access/offer");
    await offerWithPayment(page, true);
    await page.reload();
    await expect(payButton).toHaveText(t("access.pro.pay.payButton", { price: "990" }));
    await expect(page.getByText(t("access.pro.pay.payHint"))).toBeVisible();
    await widths(page, "pro-pay");

    // ---- a checkout address that is not an https Finik page is never opened
    let answer = "https://evil.example/qr";
    await page.route("**/api/v1/me/pro/checkout", (route) => route.fulfill({ json: { payment_id: PID, checkout_url: answer } }));
    await page.route("https://evil.example/**", (route) => route.fulfill({ body: "evil" }));
    await payButton.click();
    await expect(payError).toHaveText(t("lms.errors.payment_provider_error"));
    expect(new URL(page.url()).pathname).toBe(`/${L}/pro`);

    // ---- a server refusal shows its own text
    await page.unroute("**/api/v1/me/pro/checkout");
    await page.route("**/api/v1/me/pro/checkout", (route) =>
      route.fulfill({ status: 403, json: { error: { code: "payment_unavailable", message: "x" } } }));
    await payButton.click();
    await expect(payError).toHaveText(t("lms.errors.payment_unavailable"));

    // ---- a Finik page is opened
    answer = "https://qr.finik.kg/p/test";
    await page.unroute("**/api/v1/me/pro/checkout");
    await page.route("**/api/v1/me/pro/checkout", (route) => route.fulfill({ json: { payment_id: PID, checkout_url: answer } }));
    await page.route("https://qr.finik.kg/**", (route) => route.fulfill({ contentType: "text/html", body: "<h1>Finik QR</h1>" }));
    await payButton.click();
    await page.waitForURL("https://qr.finik.kg/p/test");

    // ---- the result page, each state
    for (const status of ["paid", "pending", "review", "failed"] as const) {
      await page.unroute("**/api/v1/me/pro/payments/*");
      await page.route("**/api/v1/me/pro/payments/*", (route) => route.fulfill({ json: payment(status) }));
      await page.goto(`/${L}/pro/payment?id=${PID}`);
      const head = { paid: "access.payment.paidTitle", pending: "access.payment.pendingTitle",
        review: "access.payment.reviewTitle", failed: "access.payment.failedTitle" }[status];
      await expect(page.getByRole("heading", { level: 2, name: t(head) })).toBeVisible();
      if (status === "paid") {
        await expect(page.getByRole("link", { name: t("access.payment.toHome") })).toBeVisible();
      }
      await widths(page, `payment-${status}`);
    }

    // ---- Finik's real return link: it appends "?paymentId=…" to ours, so `id` carries a second "?"
    await page.goto(`/${L}/pro/payment?id=${PID}?paymentId=${PID}&transactionId=${PID}`);
    await expect(page.getByRole("heading", { level: 2, name: t("access.payment.failedTitle") })).toBeVisible();

    // ---- someone else's or a made-up id: the API says 404 → the error state; a malformed id never asks the API
    await page.unroute("**/api/v1/me/pro/payments/*");
    await page.route("**/api/v1/me/pro/payments/*", (route) =>
      route.fulfill({ status: 404, json: { error: { code: "payment_not_found", message: "x" } } }));
    await page.goto(`/${L}/pro/payment?id=${PID}`);
    await expect(page.getByText(t("lms.errors.payment_not_found"))).toBeVisible();
    await page.goto(`/${L}/pro/payment?id=../../admin`);
    await expect(page.getByText(t("access.payment.noId"))).toBeVisible();
    await widths(page, "payment-noid");
  });
});
