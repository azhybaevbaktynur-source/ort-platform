// Owner round 2026-11-09 item 5 (I5b, INFRA_PANEL_DESIGN): admin -> System -> Services. Playwright route mocks for
// GET /platform/infra and POST /platform/infra/refresh cover every card state; one unmocked run uses the scratch
// backend (all cards "not connected", R2 shows only our own counter). With S5_SHOTS_DIR set it writes ru screenshots at
// 375 / 1440 / 1920.
import fs from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { api, seed, settle, signIn, tr, VIEWPORTS } from "./helpers";

const t = (key: string, vars: Record<string, string | number> = {}) => tr("ru", key, vars);
const SHOTS = process.env.S5_SHOTS_DIR || "";
const SIZES = [
  { name: "375", width: 375, height: 812 },
  { name: "1440", width: 1440, height: 900 },
  { name: "1920", width: 1920, height: 1080 },
];

async function shots(page: Page, name: string): Promise<void> {
  if (!SHOTS) return;
  fs.mkdirSync(SHOTS, { recursive: true });
  for (const size of SIZES) {
    await page.setViewportSize({ width: size.width, height: size.height });
    await settle(page, false);
    await page.waitForTimeout(150);
    await page.screenshot({ path: path.join(SHOTS, `${name}-${size.name}.png`), fullPage: true });
  }
  await page.setViewportSize(VIEWPORTS.desktop);
}

const GB = 1_000_000_000;
const ago = (min: number) => new Date(Date.now() - min * 60_000).toISOString();
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;
// USAGE_MONITORING_DESIGN 1, 4: levels 70 / 90 %; every metric carries its reset (`reset_at`, `period`), `measured` and
// `estimated`.
const metric = (key: string, value: number, limit: number | null, unit: string, source: string | null = null, over: Record<string, unknown> = {}) => {
  const percent = limit ? Math.round((1000 * value) / limit) / 10 : null;
  const level = percent === null ? "ok" : percent >= 90 ? "critical" : percent >= 70 ? "warning" : "ok";
  return { key, value, limit, unit, percent, level, source, reset_at: null, period: "none", measured: true, estimated: false, ...over };
};
/** A plan allowance the provider's API does not report (`measured=false`): only the limit is known. */
const unmeasured = (key: string, limit: number, unit: string) =>
  ({ key, value: null, limit, unit, percent: null, level: "ok", source: null, reset_at: null, period: "month", measured: false, estimated: false });
const MONTH_END = "2027-01-01T00:00:00Z";
const card = (provider: string, over: Record<string, unknown> = {}): Any => ({
  provider, status: "ok", plan: null, fetched_at: ago(4), duration_ms: 320, error_code: null, error_status: null,
  dashboard_url: `https://example.test/${provider}`, metrics: [], flags: [], details: {}, ...over,
});

const NO_ALERTS = { last_check_at: null, sent_today: [], thresholds: { warning: 70, critical: 90 } };

function infra(cards: Any[], capacity: Record<string, unknown> = {}, alerts: Any = NO_ALERTS): Any {
  return {
    generated_at: ago(4), ttl_seconds: 1200, cards, alerts,
    capacity: {
      fits: 4, students: 6000, exam_bytes: 226_000_000, used_bytes: 41_451_520, limit_bytes: 1_073_741_824, used_source: "neon",
      percent: 3.9, level: "ok", measured_at: ago(4), estimated: true, history_seconds: 21600, branches: 6, branches_limit: 10,
      upgrade_storage_usd_per_gb_month: 0.35, per_row_bytes: { attempt_items: 241 }, ...capacity,
    },
    costs: {
      total_usd: 0, complete: true, source: "docs/COSTS.md", as_of: "2026-11-09",
      rows: [
        { key: "render", service: "Render", plan: "Free", usd_per_month: 0, next_plan: "Starter", next_usd_per_month: 7, next_unit: "month", verified: false },
        { key: "neon", service: "Neon", plan: "Free", usd_per_month: 0, next_plan: "Launch", next_usd_per_month: null, next_unit: null, verified: false },
      ],
    },
  };
}

const OK_NEON = card("neon", { plan: "free", metrics: [
  metric("storage", 41_451_520, 1_073_741_824, "bytes"), metric("compute", 6.6, 100, "cu_hours"), metric("branches", 4, 10, "count"),
  metric("data_transfer", 123_000_000, null, "bytes"),
] });
const WARN_R2 = card("r2", { plan: "free", metrics: [
  metric("storage", 8_500_000_000, 10 * GB, "bytes", "cloudflare"), metric("class_a", 120_000, 1_000_000, "requests", "cloudflare"),
  metric("storage", 6_000_000_000, 10 * GB, "bytes", "counter"),
], flags: [{ key: "counter_drift", level: "warning", at: null }], details: { storage_page: "/admin/storage" } });
const CRIT_EMAIL = card("email", { plan: "free", metrics: [metric("sent_today", 290, 300, "emails", null, { period: "day", reset_at: "2026-12-06T00:00:00Z" })], details: { provider: "brevo" } });
const NOT_CONN_WORKERS = card("workers", { status: "not_connected", fetched_at: null, duration_ms: null });
const OK_RENDER = card("render", { plan: "free", metrics: [
  metric("bandwidth", 1_200_000_000, 5 * GB, "bytes", null, { period: "month", reset_at: MONTH_END }),
  unmeasured("instance_hours", 750, "hours"), unmeasured("build_minutes", 500, "minutes"),
], flags: [{ key: "sleeps", level: "warning", at: null }] });
const WORKERS = card("workers", { plan: "Paid", metrics: [
  metric("requests", 7_400_000, 10_000_000, "requests", null, { period: "month", reset_at: MONTH_END }),
  metric("cpu_ms", 2_900_000, 30_000_000, "ms", null, { period: "month", reset_at: MONTH_END, estimated: true }),
  metric("errors", 312, null, "count", null, { period: "month", reset_at: MONTH_END }),
] });
const STALE_BACKUP = card("backup", { metrics: [
  metric("storage", 2_550_000, 10 * GB, "bytes"), metric("copies", 1, null, "count"),
], flags: [{ key: "backup_stale", level: "critical", at: "2026-11-25T03:10:00Z" }, { key: "runs_unavailable", level: "ok", at: null }],
details: {
  last_backup_at: "2026-11-25T03:10:00Z", last_backup_bytes: 2_550_000, last_backup_key: "db/ort-2026-11-25-0123456789ab.dump.age",
  last_run_conclusion: "failure", last_run_at: "2026-12-02T03:05:00Z", last_run_url: "https://github.com/example/runs/1", days_since: 10,
} });
const ALERTS = {
  last_check_at: ago(25), thresholds: { warning: 70, critical: 90 },
  sent_today: [{ metric_key: "workers.requests", level: "warning", sent_at: ago(25) }, { metric_key: "backup.backup_stale", level: "critical", sent_at: ago(25) }],
};
const ERROR_RENDER = card("render", { status: "error", plan: "free", error_code: "timeout", fetched_at: ago(95), metrics: [], flags: [{ key: "sleeps", level: "warning", at: null }] });

async function mock(page: Page, body: Any, refresh?: (route: import("@playwright/test").Route) => Promise<void>): Promise<void> {
  await page.route("**/api/v1/platform/infra", (route) => route.fulfill({ json: body }));
  await page.route("**/api/v1/platform/infra/refresh", refresh ?? ((route) => route.fulfill({ json: body })));
}

test.beforeEach(async ({ page }) => {
  await page.setViewportSize(VIEWPORTS.desktop);
  await signIn(page, seed().admin);
});

test("all card states render with levels, flags, hints and no secrets", async ({ page }) => {
  const body = infra([OK_NEON, ERROR_RENDER, NOT_CONN_WORKERS, WARN_R2, CRIT_EMAIL]);
  await mock(page, body);
  await page.goto("/ru/admin/services?tab=providers");
  await expect(page.getByRole("heading", { level: 1, name: t("infra.title") })).toBeVisible();
  await expect(page.getByTestId("infra-updated")).toContainText("4");
  await expect(page.getByTestId("infra-alerts")).toContainText(t("infra.alerts.never"));
  await expect(page.getByTestId("infra-alerts")).toContainText(t("infra.alerts.thresholds", { warning: 70, critical: 90 }));

  // menu entry in the System group
  await expect(page.getByRole("link", { name: t("infra.nav") }).first()).toBeVisible();

  // ok: bars with value of limit and percent, no warning styling
  const neon = page.getByTestId("service-neon");
  await expect(neon).toHaveAttribute("data-tone", "ok");
  await expect(neon.getByTestId("metric-storage")).toContainText("3,9%"); // 41.45 MB of 1.07 GB
  await expect(neon.getByTestId("metric-branches")).toContainText(t("infra.of", { value: 4, limit: 10 }));
  await expect(neon.getByRole("progressbar", { name: t("infra.metric.compute") })).toHaveAttribute("aria-valuenow", "7");
  await expect(neon.getByTestId("metric-data_transfer")).toContainText(t("infra.noLimit"));
  await expect(neon.getByRole("link", { name: t("infra.openDashboard") })).toHaveAttribute("href", "https://example.test/neon");

  // R2 warning: both sources, amber, drift flag; the storage details and the R2 check live in the card (ADMIN_REVIEW #22)
  const r2 = page.getByTestId("service-r2");
  await expect(r2).toHaveAttribute("data-tone", "warning");
  await expect(r2.getByTestId("metric-storage-cloudflare")).toHaveAttribute("data-level", "warning");
  await expect(r2.getByTestId("metric-storage-cloudflare")).toContainText(t("infra.source.cloudflare"));
  await expect(r2.getByTestId("metric-storage-counter")).toContainText(t("infra.source.counter"));
  await expect(r2.getByTestId("metric-storage-counter")).toHaveAttribute("data-level", "ok");
  await expect(r2.getByText(t("infra.flag.counter_drift"))).toBeVisible();
  await expect(r2).toHaveAttribute("id", "storage");
  await expect(r2.getByTestId("r2-storage")).toBeVisible();
  await expect(r2.getByRole("button", { name: t("storage.smoke.run") })).toBeVisible();

  // critical (97 %)
  const email = page.getByTestId("service-email");
  await expect(email).toHaveAttribute("data-tone", "critical");
  await expect(email.getByTestId("metric-sent_today")).toHaveAttribute("data-level", "critical");
  await expect(email.getByTestId("metric-sent_today").getByTestId("metric-reset")).toHaveText(t("infra.resetsDaily"));

  // error keeps the flags/time and says why
  const render = page.getByTestId("service-render");
  await expect(render).toHaveAttribute("data-tone", "error");
  await expect(render.getByRole("alert")).toContainText(t("infra.errorLine", { reason: t("infra.error.timeout") }));
  await expect(render.getByRole("alert")).toContainText(t("infra.previous", { when: "" }).split(" ")[0]);
  await expect(render.getByText(t("infra.flag.sleeps"))).toBeVisible();

  // not connected: what to set on the server + dashboard link, never a key
  const workers = page.getByTestId("service-workers");
  await expect(workers).toHaveAttribute("data-tone", "muted");
  await expect(workers).toContainText(t("infra.status.not_connected"));
  await expect(workers).toContainText("CLOUDFLARE_WORKER_NAME");
  await expect(workers.getByRole("link", { name: t("infra.openDashboard") })).toBeVisible();

  // capacity and cost tiles: the «Расходы» tab (R8, A4), the URL follows
  await page.getByRole("tab", { name: t("infra.tabs.costs") }).click();
  await expect(page).toHaveURL(/\/ru\/admin\/services$/);
  await expect(page.getByTestId("service-neon")).toHaveCount(0);
  await expect(page.getByTestId("infra-capacity")).toContainText(t("infra.capacity.fits", { students: "6 000" }));
  await expect(page.getByTestId("infra-capacity")).toContainText(t("infra.capacity.estimated"));
  await expect(page.getByTestId("infra-costs")).toContainText(t("infra.costs.title"));
  await expect(page.getByTestId("infra-costs")).toContainText("Render · Free");
  // ADMIN_REVIEW #23: the date of the prices in the page language, no file path
  await expect(page.getByTestId("infra-costs")).toContainText(t("infra.costs.source", { date: "09.11.2026" }));
  await expect(page.getByTestId("infra-costs")).not.toContainText("COSTS.md");
  await shots(page, "01-services-mixed");
});

// USAGE_MONITORING_DESIGN 6, 7: resets per metric, limits the API does not report, "≈" for estimates, the backup card
// (stale: critical tone, failed run, days ago) and the alerts line in the header.
test("usage: resets, unmeasured limits, estimates, a stale backup and the alerts line", async ({ page }) => {
  await mock(page, infra([OK_RENDER, WORKERS, STALE_BACKUP, CRIT_EMAIL], {}, ALERTS));
  await page.goto("/ru/admin/services?tab=providers");

  const alerts = page.getByTestId("infra-alerts");
  await expect(alerts).toHaveAttribute("data-sent", "2");
  await expect(alerts).toContainText(t("infra.alerts.title"));
  await expect(alerts).toContainText(t("infra.alerts.sentToday", { n: 2 }));
  await expect(alerts).toContainText(t("infra.alerts.lastCheck", { when: "" }).trim());

  // measured=false: the limit, the note and the dashboard link, no bar
  const render = page.getByTestId("service-render");
  const hours = render.getByTestId("metric-instance_hours");
  await expect(hours).toHaveAttribute("data-measured", "false");
  await expect(hours).toContainText(t("infra.limit", { limit: t("infra.units.hours", { n: 750 }) }));
  await expect(hours.getByTestId("metric-not-measured")).toContainText(t("infra.notMeasured"));
  await expect(hours.getByRole("link", { name: t("infra.openDashboard") })).toHaveAttribute("href", "https://example.test/render");
  await expect(hours.getByRole("progressbar")).toHaveCount(0);
  await expect(render.getByTestId("metric-bandwidth").getByTestId("metric-reset")).toHaveText(t("infra.resetAt", { date: "1 янв." }));
  await expect(render.getByTestId("metric-bandwidth").getByRole("progressbar")).toHaveAttribute("aria-valuenow", "24");

  // Workers: 74 % is a warning at the new 70 % level; estimated CPU carries "≈"
  const workers = page.getByTestId("service-workers");
  await expect(workers).toHaveAttribute("data-tone", "warning");
  await expect(workers.getByTestId("metric-requests")).toHaveAttribute("data-level", "warning");
  await expect(workers.getByTestId("metric-cpu_ms")).toContainText("≈");
  await expect(workers.getByTestId("metric-errors")).not.toContainText(t("infra.noLimit"));

  // stale backup: critical tone, last copy, failed run linked, days ago, copies, B2 bar, flags with tone
  const backup = page.getByTestId("service-backup");
  await expect(backup).toHaveAttribute("data-tone", "critical");
  const last = backup.getByTestId("backup-last");
  await expect(last).toHaveAttribute("data-stale", "true");
  await expect(last).toContainText(t("infra.backup.last", { date: new Intl.DateTimeFormat("ru", { day: "numeric", month: "short", year: "numeric" }).format(new Date("2026-11-25T03:10:00Z")), size: "2,55 МБ" }));
  await expect(last).toContainText(new Intl.RelativeTimeFormat("ru", { numeric: "auto" }).format(-10, "day"));
  await expect(last).toContainText(t("infra.backup.copies", { n: 1 }));
  await expect(backup.getByRole("link", { name: t("infra.backup.failed") })).toHaveAttribute("href", "https://github.com/example/runs/1");
  await expect(backup.getByRole("progressbar", { name: t("infra.backup.storage") })).toBeVisible();
  await expect(backup.getByTestId("flag-backup_stale")).toHaveAttribute("data-level", "critical");
  await expect(backup.getByTestId("flag-backup_stale")).toContainText(t("infra.flag.backup_stale"));
  await expect(backup.getByTestId("flag-runs_unavailable")).toHaveAttribute("data-level", "ok");
  await shots(page, "05-services-usage");
});

test("refresh button posts, disables while in flight and shows new data", async ({ page }) => {
  const before = infra([card("neon", { plan: "free", metrics: [metric("branches", 4, 10, "count")] })]);
  const after = infra([card("neon", { plan: "free", metrics: [metric("branches", 6, 10, "count")] })]);
  let posts = 0;
  await mock(page, before, async (route) => {
    posts += 1;
    await new Promise((r) => setTimeout(r, 600));
    await route.fulfill({ json: after });
  });
  await page.goto("/ru/admin/services?tab=providers");
  const btn = page.getByRole("button", { name: t("infra.refresh") });
  await expect(page.getByTestId("metric-branches")).toContainText(t("infra.of", { value: 4, limit: 10 }));
  await btn.click();
  await expect(page.getByRole("button", { name: t("infra.refreshing") })).toBeDisabled();
  await expect(page.getByTestId("metric-branches")).toContainText(t("infra.of", { value: 6, limit: 10 }));
  await expect(page.getByRole("button", { name: t("infra.refresh") })).toBeEnabled();
  expect(posts).toBe(1);
});

test("a 429 on refresh shows the rate-limit message and keeps the figures", async ({ page }) => {
  await mock(page, infra([OK_NEON]), (route) => route.fulfill({ status: 429, json: { code: "rate_limited", message: "x", details: {} } }));
  await page.goto("/ru/admin/services?tab=providers");
  await page.getByRole("button", { name: t("infra.refresh") }).click();
  await expect(page.getByTestId("infra-rate-limited")).toContainText(t("infra.rateLimited"));
  await expect(page.getByTestId("metric-branches")).toBeVisible();
  await expect(page.getByRole("button", { name: t("infra.refresh") })).toBeEnabled();
});

test("a refreshing card shows progress, the button waits, and the page polls until it settles", async ({ page }) => {
  let gets = 0;
  const busy = infra([card("neon", { status: "refreshing", plan: "free", metrics: [metric("branches", 4, 10, "count")] })]);
  const done = infra([card("neon", { plan: "free", metrics: [metric("branches", 5, 10, "count")] })]);
  await page.route("**/api/v1/platform/infra", (route) => { gets += 1; return route.fulfill({ json: gets === 1 ? busy : done }); });
  await page.goto("/ru/admin/services?tab=providers");
  const neon = page.getByTestId("service-neon");
  await expect(neon.getByRole("status")).toContainText(t("infra.status.refreshing"));
  await expect(neon.getByTestId("metric-branches")).toBeVisible(); // previous figures stay
  await expect(page.getByRole("button", { name: t("infra.refreshing") })).toBeDisabled();
  await expect(neon.getByTestId("metric-branches")).toContainText(t("infra.of", { value: 5, limit: 10 }), { timeout: 10_000 });
  await expect(page.getByRole("button", { name: t("infra.refresh") })).toBeEnabled();
});

test("unmocked: the scratch backend has nothing connected except our R2 counter", async ({ page }) => {
  await page.goto("/ru/admin/services?tab=providers");
  await expect(page.getByRole("heading", { level: 1, name: t("infra.title") })).toBeVisible();
  for (const p of ["neon", "render", "workers"]) {
    await expect(page.getByTestId(`service-${p}`)).toHaveAttribute("data-status", "not_connected");
  }
  const r2 = page.getByTestId("service-r2");
  await expect(r2.getByTestId("metric-storage-counter")).toBeVisible();
  await expect(r2.getByTestId("metric-storage-cloudflare")).toHaveCount(0);
  await expect(r2).toContainText("CLOUDFLARE_API_TOKEN");
  await page.getByRole("tab", { name: t("infra.tabs.costs") }).click();
  await expect(page.getByTestId("infra-capacity")).toBeVisible();
  await expect(page.getByTestId("infra-costs")).toBeVisible();
  await shots(page, "02-services-unmocked");
});

// ADMIN_REVIEW #22: the storage page is folded into the R2 card; old links land there. The month reads «декабрь 2026»
// (locale-aware), never "2026-12", and the storage driver is not shown.
test("the old storage page opens the R2 card on Services with the R2 check", async ({ page }) => {
  await page.goto("/ru/admin/storage");
  await page.waitForURL(/\/ru\/admin\/services\?tab=providers#storage$/);
  const storage = page.getByTestId("r2-storage");
  await expect(storage).toBeVisible();
  const now = new Date();
  const month = `${new Intl.DateTimeFormat("ru", { month: "long", timeZone: "UTC" }).format(now)} ${now.getUTCFullYear()}`;
  await expect(storage.getByTestId("r2-month")).toHaveText(t("storage.month.title", { month }));
  await expect(storage).not.toContainText(/\d{4}-\d{2}/);
  await expect(page.getByTestId("service-r2").getByRole("button", { name: t("storage.smoke.run") })).toBeVisible();
  await expect(page.getByRole("navigation", { name: t("platformAdmin.nav.label") }).getByRole("link", { name: t("infra.nav") }))
    .toHaveAttribute("aria-current", "page");
  await shots(page, "03-services-storage");
});

// DB_STORAGE_REVIEW 7 (slice D1): the database has its own levels (notice 50 %, warning 70 %, critical 85 %, and no full
// exam left is critical at any percent); the writes-stop sentence is always there, the upgrade hint from warning up.
const GIB = 1_073_741_824;
const capAt = (percent: number, fits: number, level: string): Record<string, unknown> => ({
  percent, fits, level, used_bytes: Math.round((GIB * percent) / 100), used_source: "database",
});

for (const c of [
  { name: "55 % notice", cap: capAt(55, 2, "notice"), advice: "infra.capacity.notice", alert: false },
  { name: "72 % warning", cap: capAt(72, 1, "warning"), advice: "infra.capacity.upgradeHint", alert: true },
  { name: "90 % critical", cap: capAt(90, 0, "critical"), advice: "infra.capacity.upgradeHint", alert: true },
  { name: "fits = 0 at 40 %", cap: capAt(40, 0, "critical"), advice: "infra.capacity.upgradeHint", alert: true },
]) {
  test(`database capacity: ${c.name}`, async ({ page }) => {
    await mock(page, infra([OK_NEON], c.cap));
    await page.goto("/ru/admin/services");
    const cap = page.getByTestId("infra-capacity");
    await expect(cap).toHaveAttribute("data-level", String(c.cap.level));
    await expect(cap.getByTestId("infra-capacity-fits")).toHaveText(String(c.cap.fits));
    await expect(cap.getByText(t(`infra.level.${c.cap.level}`), { exact: true })).toBeVisible();
    await expect(cap.getByTestId("infra-capacity-writes-stop")).toHaveText(t("infra.capacity.writesStop"));
    const advice = cap.getByTestId("infra-capacity-advice");
    await expect(advice).toContainText(t(c.advice).split("{")[0].trim());
    if (c.alert) {
      await expect(advice).toHaveAttribute("role", "alert");
      await expect(advice).toContainText("0,35"); // the price comes from the backend (costs.py)
    } else {
      await expect(advice).not.toHaveAttribute("role", "alert");
      await expect(cap).not.toContainText(t("infra.capacity.upgradeHint").split("{")[0].trim());
    }
    await expect(cap.getByRole("progressbar")).toHaveAttribute("aria-valuenow", String(c.cap.percent));
    await expect(cap).toContainText(t("infra.capacity.source.database"));
    await expect(cap.getByTestId("infra-capacity-branches")).toHaveText(t("infra.capacity.branches", { value: 6, limit: 10 }));
    await expect(cap.getByTestId("infra-capacity-measured")).toBeVisible();
    if (c.cap.percent === 72) await shots(page, "03-services-db-warning");
    await page.unrouteAll({ behavior: "ignoreErrors" });
  });
}

test("database capacity: ok keeps the writes-stop sentence and shows no advice", async ({ page }) => {
  await mock(page, infra([OK_NEON], { used_source: "database_estimate" }));
  await page.goto("/ru/admin/services");
  const cap = page.getByTestId("infra-capacity");
  await expect(cap).toHaveAttribute("data-level", "ok");
  await expect(cap.getByTestId("infra-capacity-writes-stop")).toHaveText(t("infra.capacity.writesStop"));
  await expect(cap.getByTestId("infra-capacity-advice")).toHaveCount(0);
  await expect(cap).toContainText(t("infra.capacity.source.database_estimate"));
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

// DB_STORAGE_REVIEW 5 (slice D2): the cleanup block runs against the scratch backend (only the provider cards are
// mocked): a check is a dry run, the cleanup asks first; both show the per-task counts and the last-run line.
test("database cleanup: check, then clean up after the confirmation", async ({ page }) => {
  await mock(page, infra([OK_NEON]));
  await page.goto("/ru/admin/services");
  const block = page.getByTestId("infra-maintenance");
  await expect(block.getByRole("heading", { name: t("infra.maintenance.title") })).toBeVisible();
  await expect(block).toContainText(t("infra.maintenance.subtitle"));
  const check = block.getByRole("button", { name: t("infra.maintenance.check") });
  await expect(check).toBeEnabled();
  await check.click();
  const last = block.getByTestId("maintenance-last-run");
  await expect(last).toContainText(t("infra.maintenance.mode.dryRun"));
  await expect(last).toContainText(t("infra.maintenance.trigger.admin"));
  const counts = block.getByTestId("maintenance-counts");
  await expect(counts.locator("[data-task]")).toHaveCount(15);
  await expect(counts.locator('[data-task="preview_attempts"]')).toContainText(t("infra.maintenance.task.preview_attempts"));
  await expect(counts.locator('[data-task="measure_storage"]')).toContainText(t("infra.maintenance.measured"));
  await shots(page, "04-services-maintenance");

  await block.getByRole("button", { name: t("infra.maintenance.apply") }).click();
  const dialog = page.getByRole("alertdialog");
  await expect(dialog).toContainText(t("infra.maintenance.confirmTitle"));
  await expect(dialog).toContainText(t("infra.maintenance.confirmEffect"));
  await dialog.getByRole("button", { name: t("ui.cancel") }).click();
  await expect(dialog).toHaveCount(0);
  await expect(last).toContainText(t("infra.maintenance.mode.dryRun"));
  await block.getByRole("button", { name: t("infra.maintenance.apply") }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: t("infra.maintenance.apply") }).click();
  await expect(page.getByRole("alertdialog")).toHaveCount(0);
  await expect(last).toContainText(t("infra.maintenance.mode.applied"));
  await expect(block.getByTestId("maintenance-errors")).toHaveCount(0);
  await page.reload();
  await expect(page.getByTestId("maintenance-last-run")).toContainText(t("infra.maintenance.mode.applied"));
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

// DIAGNOSTIC_ONBOARDING_DESIGN C.11 (slice D1): the «Диагностика: готовность» card. Mocked gate rows show the four
// checks with their counts, the funnel and the switch state; the owner's phone check is the only write (PUT). With
// D1_SHOTS_DIR set it writes the card at 375 and 1440 in ru.
const GATE_ROW = (over: Record<string, unknown> = {}): Any => ({
  course_id: "11111111-1111-4111-8111-111111111111", title: { ru: "ОРТ (русский)" }, language: "ru", ready: false,
  owner_phone_ok_on: null, form: 1, funnel: { offered: 12, skipped: 3 },
  checks: [
    { key: "coverage", ok: true, counts: { topics: 24, topics_without_primary_module: 0, modules_without_primary_topic: 0, neutral_modules_with_primary: 0, parts_missing: 0, topics_under_covered: 0, items_without_topic: 0 } },
    { key: "videos", ok: true, counts: { lessons: 195, without_video: 0 } },
    { key: "mock", ok: true, counts: { published: 2 } },
    { key: "owner_phone", ok: false, counts: {} },
  ],
  blocks: [
    { assessment_id: "b1", form: 1, part: "reading", published: true, items: 8, started: 9, finished: 7, abandoned: 1, median_minutes: 19, attempts_counted: 7 },
    { assessment_id: "b2", form: 1, part: "chemistry", published: true, items: 8, started: 6, finished: 5, abandoned: 0, median_minutes: null, attempts_counted: 5 },
  ],
  ...over,
});
const GATE_KY = GATE_ROW({
  course_id: "22222222-2222-4222-8222-222222222222", title: { ky: "ЖРТ (кыргызча)" }, language: "ky", form: null,
  funnel: { offered: 0, skipped: 0 }, blocks: [],
  checks: [
    { key: "coverage", ok: false, counts: { topics: 24, topics_without_primary_module: 6, modules_without_primary_topic: 2, neutral_modules_with_primary: 1, parts_missing: 5, topics_under_covered: 24, items_without_topic: 0 } },
    { key: "videos", ok: false, counts: { lessons: 120, without_video: 40 } },
    { key: "mock", ok: false, counts: { published: 0 } },
    { key: "owner_phone", ok: false, counts: {} },
  ],
  // audit 2026-12 §1: a warning row under the checks, not a check
  content_links: { checks_unattached: 123, reviews_in_tests: 20, videos_unattached: 24 },
});

async function cardShots(page: Page, name: string): Promise<void> {
  const dir = process.env.D1_SHOTS_DIR || "";
  if (!dir) return;
  fs.mkdirSync(dir, { recursive: true });
  for (const size of SIZES.filter((s) => s.name !== "1920")) {
    await page.setViewportSize({ width: size.width, height: size.height });
    await settle(page, false);
    await page.waitForTimeout(150);
    await page.getByTestId("diag-gate").screenshot({ path: path.join(dir, `${name}-${size.name}.png`) });
  }
  await page.setViewportSize(VIEWPORTS.desktop);
}

test("diagnostic gate card: four checks per exam course, the funnel, the switch and the owner's phone check", async ({ page }) => {
  await mock(page, infra([OK_NEON]));
  let put: Any = null;
  await page.route("**/api/v1/admin/diagnostic-gate", (route) =>
    route.fulfill({ json: { flag: { mode: "allowlist", allowlist: 3 }, courses: [GATE_ROW(), GATE_KY] } }));
  await page.route("**/api/v1/admin/diagnostic-gate/*", async (route) => {
    put = route.request().postDataJSON();
    await route.fulfill({ json: GATE_ROW({ ready: true, owner_phone_ok_on: "2026-12-07",
      checks: GATE_ROW().checks.map((c: Any) => (c.key === "owner_phone" ? { ...c, ok: true } : c)) }) });
  });
  await page.goto("/ru/admin/services?tab=diagnostics");
  const card = page.getByTestId("diag-gate");
  await expect(card.getByRole("heading", { name: t("infra.diagGate.title") })).toBeVisible();
  await expect(card.getByTestId("diag-gate-flag")).toContainText(t("infra.diagGate.flag.allowlist", { n: 3 }));
  const ru = card.getByTestId("diag-gate-11111111-1111-4111-8111-111111111111");
  const ky = card.getByTestId("diag-gate-22222222-2222-4222-8222-222222222222");
  await expect(ru).toHaveAttribute("data-ready", "0");
  await expect(ru.getByTestId("diag-check-coverage")).toHaveAttribute("data-ok", "1");
  await expect(ru.getByTestId("diag-check-owner_phone")).toContainText(t("infra.diagGate.detail.ownerTodo"));
  await expect(ru.getByTestId("diag-funnel")).toContainText(t("infra.diagGate.funnel", { form: 1, offered: 12, skipped: 3 }));
  await expect(ru.getByTestId("diag-funnel")).toContainText(t("infra.diagGate.median", { min: 19 }).trim());
  await expect(ky.getByTestId("diag-check-coverage")).toHaveAttribute("data-ok", "0");
  await expect(ky.getByTestId("diag-check-videos")).toContainText(t("infra.diagGate.detail.videos", { without: 40, lessons: 120 }));
  await expect(ky.getByTestId("diag-funnel")).toContainText(t("infra.diagGate.noForm"));
  await expect(ru.getByTestId("diag-content-links")).toHaveCount(0);
  await expect(ky.getByTestId("diag-content-links")).toHaveText(t("modules.contentLinks.label") + [
    t("modules.contentLinks.checks_few", { count: 123 }), t("modules.contentLinks.reviews_many", { count: 20 }),
    t("modules.contentLinks.videos_few", { count: 24 })].join(" · "));
  await cardShots(page, "d1-gate-card");
  // a controlled box: it turns checked when the server answers (no optimistic state), so click, then wait
  await ru.getByTestId("diag-owner-ok").click();
  await expect(ru.getByTestId("diag-owner-ok")).toBeChecked();
  await expect(ru).toHaveAttribute("data-ready", "1");
  expect(put).toEqual({ owner_phone_ok: true });
  await expect(ru.getByTestId("diag-check-owner_phone")).toHaveAttribute("data-ok", "1");
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

test("diagnostic gate card: unmocked, the scratch backend answers without an error", async ({ page }) => {
  await mock(page, infra([OK_NEON]));
  await page.goto("/ru/admin/services?tab=diagnostics");
  const card = page.getByTestId("diag-gate");
  await expect(card.getByRole("heading", { name: t("infra.diagGate.title") })).toBeVisible();
  await expect(card.getByTestId("diag-gate-flag")).toBeVisible();
  await expect(card.getByRole("alert")).toHaveCount(0);
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

// E5 (docs/designs/e5-rollout.md): «Включение функций». Mocked: both rows, the kill-switch notice, the chips, the
// confirmation of «Для всех» and the diagnostic's 409 -> «Включить всё равно» (force). Unmocked: the admin switches the
// exam space to «Только список», adds a seeded student by email (that student's bootstrap turns the space on), then
// «Для всех» (another student sees it too); the switch is put back afterwards. With E5_SHOTS_DIR set it writes the
// card at 375 and 1440 in ru.
const FLAG = (over: Record<string, unknown> = {}): Any => ({
  mode: "allowlist", env_mode: "allowlist", stored_mode: null, kill_switch: false, user_ids: [], users: [], ...over,
});

async function rolloutShots(page: Page, name: string): Promise<void> {
  const dir = process.env.E5_SHOTS_DIR || "";
  if (!dir) return;
  fs.mkdirSync(dir, { recursive: true });
  for (const size of SIZES.filter((s) => s.name !== "1920")) {
    await page.setViewportSize({ width: size.width, height: size.height });
    await settle(page, false);
    await page.waitForTimeout(150);
    await page.getByTestId("rollout").screenshot({ path: path.join(dir, `${name}-${size.name}.png`) });
  }
  await page.setViewportSize(VIEWPORTS.desktop);
}

test("rollout card: modes, kill switch, chips, «Для всех» confirmation and the diagnostic gate override", async ({ page }) => {
  // one course per exam slice 3: the exam space flag is gone, the diagnostic is the card's one row
  await mock(page, infra([OK_NEON]));
  const puts: { url: string; body: Any }[] = [];
  const known: Record<string, Any> = {
    usr_a: { id: "usr_a", email: "owner@example.com", display_name: "Владелец" },
    usr_b: { id: "usr_b", email: "tester@example.com", display_name: "Тестер" },
  };
  let diag = FLAG({ user_ids: ["usr_a"], users: [known.usr_a] });
  await page.route("**/api/v1/admin/diagnostic-gate", (route) =>
    route.fulfill({ json: { flag: { mode: "allowlist", allowlist: 1 }, courses: [GATE_ROW(), GATE_KY] } }));
  let forced = false;
  await page.route("**/api/v1/admin/features/diagnostic", async (route) => {
    if (route.request().method() === "PUT") {
      const body = route.request().postDataJSON();
      puts.push({ url: "diagnostic", body });
      if (body.mode === "on" && !body.force) {
        await route.fulfill({ status: 409, json: { error: { code: "diagnostic_gate_not_green", message: "x",
          details: { failing: [{ course_id: "11111111-1111-4111-8111-111111111111", language: "ru", checks: ["owner_phone"] }] } } } });
        return;
      }
      forced = !!body.force;
      const ids: string[] = body.user_ids ?? diag.user_ids;
      diag = { ...diag, user_ids: ids, users: ids.map((i) => known[i]), ...(body.mode ? { mode: body.mode, stored_mode: body.mode } : {}) };
    }
    await route.fulfill({ json: diag });
  });
  await page.route("**/api/v1/platform/users?*", (route) => {
    const q = new URL(route.request().url()).searchParams.get("q");
    const items = q === "tester@example.com"
      ? [{ ...known.usr_b, created_at: ago(9), email_verified: true, is_platform_admin: false, teacher_status: "none" }] : [];
    return route.fulfill({ json: { items, next_cursor: null } });
  });
  await page.goto("/ru/admin/services?tab=rollout");
  const card = page.getByTestId("rollout");
  await expect(card.getByRole("heading", { name: t("infra.rollout.title") })).toBeVisible();
  await expect(card.getByTestId("rollout-exam_space")).toHaveCount(0);
  const dg = card.getByTestId("rollout-diagnostic");
  await expect(dg.getByTestId("rollout-diagnostic-state")).toHaveText(t("infra.rollout.state.allowlist", { n: 1 }));
  await expect(dg.getByRole("radio", { name: t("infra.rollout.mode.allowlist") })).toHaveAttribute("aria-checked", "true");
  await expect(dg).toContainText(t("infra.rollout.envDefault", { mode: t("infra.rollout.mode.allowlist") }));
  await expect(dg.getByTestId("rollout-chip-usr_a")).toContainText("owner@example.com");
  await expect(dg.getByTestId("rollout-diagnostic-gate")).toHaveText(t("infra.rollout.gate.notReady"));
  await rolloutShots(page, "e5-rollout-card");
  // add by email: unknown, then a real account
  await dg.getByTestId("rollout-diagnostic-email").fill("nobody@example.com");
  await dg.getByTestId("rollout-diagnostic-add").click();
  await expect(dg).toContainText(t("infra.rollout.notFound"));
  await dg.getByTestId("rollout-diagnostic-email").fill("tester@example.com");
  await dg.getByTestId("rollout-diagnostic-add").click();
  await expect(dg.getByTestId("rollout-chip-usr_b")).toContainText("Тестер");
  expect(puts.at(-1)).toEqual({ url: "diagnostic", body: { user_ids: ["usr_a", "usr_b"] } });
  // remove a chip
  await dg.getByRole("button", { name: t("infra.rollout.remove", { email: "owner@example.com" }) }).click();
  await expect(dg.getByTestId("rollout-chip-usr_a")).toHaveCount(0);
  // «Для всех» asks first; cancel changes nothing
  await dg.getByRole("radio", { name: t("infra.rollout.mode.on") }).click();
  const confirm = page.getByRole("alertdialog", { name: t("infra.rollout.confirmOn.title") });
  await confirm.getByRole("button", { name: t("ui.cancel") }).click();
  await expect(dg.getByTestId("rollout-diagnostic-state")).toHaveText(t("infra.rollout.state.allowlist", { n: 1 }));
  // confirmed: 409 -> the failing checks -> «Включить всё равно»
  await dg.getByRole("radio", { name: t("infra.rollout.mode.on") }).click();
  await confirm.getByRole("button", { name: t("infra.rollout.confirmOn.confirm") }).click();
  const force = page.getByRole("alertdialog", { name: t("infra.rollout.force.title") });
  await expect(force.getByTestId("rollout-force-list")).toContainText(
    t("infra.rollout.force.course", { language: t("courses.languages.ru"), checks: t("infra.diagGate.check.owner_phone") }));
  await force.getByRole("button", { name: t("infra.rollout.force.confirm") }).click();
  await expect(force).toHaveCount(0);
  expect(forced).toBe(true);
  expect(puts.at(-1)).toEqual({ url: "diagnostic", body: { mode: "on", force: true } });
  await expect(dg.getByTestId("rollout-diagnostic-state")).toHaveText(t("infra.rollout.state.on"));
  // the server's kill switch (env `off`) is named on the row
  diag = { ...diag, env_mode: "off", mode: "off", kill_switch: true };
  await page.reload();
  await expect(page.getByTestId("rollout-diagnostic-kill")).toContainText(t("infra.rollout.killSwitch", { env: "LMS_DIAGNOSTIC" }));
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

test("rollout card, unmocked: the diagnostic's list only, add a student by email", async ({ page }) => {
  await mock(page, infra([OK_NEON]));
  const [listed] = Object.values(seed().students);
  const admin = seed().admin;
  const listedIds = async () => (await api(admin, "GET", "/admin/features/diagnostic")).user_ids as string[];
  const before = await api(admin, "GET", "/admin/features/diagnostic");
  await api(admin, "PUT", "/admin/features/diagnostic", { mode: "allowlist", user_ids: [] });
  try {
    await page.goto("/ru/admin/services?tab=rollout");
    const dg = page.getByTestId("rollout-diagnostic");
    await expect(dg.getByRole("radio", { name: t("infra.rollout.mode.allowlist") })).toHaveAttribute("aria-checked", "true");
    await dg.getByRole("radio", { name: t("infra.rollout.mode.off") }).click();
    await expect(dg.getByTestId("rollout-diagnostic-state")).toHaveText(t("infra.rollout.state.off"));
    await dg.getByRole("radio", { name: t("infra.rollout.mode.allowlist") }).click();
    await expect(dg.getByTestId("rollout-diagnostic-state")).toHaveText(t("infra.rollout.state.allowlist", { n: 0 }));
    await dg.getByTestId("rollout-diagnostic-email").fill(listed.email.toUpperCase());
    await dg.getByTestId("rollout-diagnostic-add").click();
    await expect(dg.getByTestId(`rollout-chip-${listed.profile.id}`)).toContainText(listed.email);
    expect(await listedIds()).toEqual([listed.profile.id]);
    await expect(page.getByTestId("rollout").getByRole("alert")).toHaveCount(0);
  } finally {
    await api(admin, "PUT", "/admin/features/diagnostic", { mode: before.stored_mode ?? "allowlist", user_ids: before.user_ids });
    await page.unrouteAll({ behavior: "ignoreErrors" });
  }
});

// Staff redesign R8 (A4, owner 2026-12-20): the ~4,100 px page is four URL tabs; every card is on exactly one of them.
test("Сервисы tabs: Расходы · Включение функций · Готовность диагностики · Провайдеры, in the URL", async ({ page }) => {
  await page.goto("/ru/admin/services");
  const tabs = page.getByRole("tablist", { name: t("infra.tabs.label") });
  await expect(tabs.getByRole("tab")).toHaveText([t("infra.tabs.costs"), t("infra.tabs.rollout"), t("infra.tabs.diagnostics"), t("infra.tabs.providers")]);
  await expect(tabs.getByRole("tab", { name: t("infra.tabs.costs") })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByTestId("infra-capacity")).toBeVisible();
  await expect(page.getByTestId("infra-costs")).toBeVisible();
  for (const hidden of ["rollout", "diag-gate", "infra-cards"]) await expect(page.getByTestId(hidden)).toHaveCount(0);
  // no explainer under the title (UI contract §5); the time of the data stays
  await expect(page.getByTestId("infra-updated")).toBeVisible();

  const steps: [string, string, string][] = [
    ["rollout", t("infra.tabs.rollout"), "rollout"],
    ["diagnostics", t("infra.tabs.diagnostics"), "diag-gate"],
    ["providers", t("infra.tabs.providers"), "infra-cards"],
  ];
  for (const [id, name, card] of steps) {
    await tabs.getByRole("tab", { name }).click();
    await expect(page).toHaveURL(new RegExp(`/ru/admin/services\\?tab=${id}$`));
    await expect(page.getByTestId(card)).toBeVisible();
    await expect(page.getByTestId("infra-capacity")).toHaveCount(0);
  }
  // a reload keeps the tab; the refresh button is above the tabs on every tab
  await page.reload();
  await expect(tabs.getByRole("tab", { name: t("infra.tabs.providers") })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByTestId("service-r2")).toBeVisible();
  await expect(page.getByRole("button", { name: t("infra.refresh") })).toBeVisible();
});
