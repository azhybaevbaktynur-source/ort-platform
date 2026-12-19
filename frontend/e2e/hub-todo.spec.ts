import { expect, test } from "@playwright/test";
import { seed, settle, signIn, tr } from "./helpers";

/*
 * Home «К выполнению» (brand rework Phase 2, owner fix 2026-12-20): the open tests of one course are one row (the first
 * in the server's order) and a «Все тесты · N» row to that course's Тесты, per course. A student in two exam courses
 * (ru + ky ORT on production) used to get every mock as its own row, because the rule asked for a single course.
 * Seed: `seed_hub_todo` (two private courses, two published tests each, one student in both).
 */
const t = (key: string, vars: Record<string, string | number> = {}) => tr("ru", key, vars);

test("home to-do: one test row and «Все тесты · 2» per course", async ({ page }) => {
  test.setTimeout(120_000);
  const { student, courses } = seed().hub_todo;
  await page.setViewportSize({ width: 1440, height: 900 });
  await signIn(page, student);
  await page.goto("/ru/home");
  await settle(page);
  const todo = page.locator('section[aria-labelledby="home-todo"]');
  await expect(todo).toBeVisible();

  const all = todo.getByTestId("todo-all-tests");
  await expect(all).toHaveCount(2);
  for (const c of courses) {
    const link = todo.locator(`a[data-testid="todo-all-tests"][href="/ru/courses/${c.id}/tests"]`);
    await expect(link).toContainText(t("home.hub.allTests"));
    await expect(link).toContainText("2");
    // exactly one test of this course is listed by name
    await expect(todo.getByText(new RegExp(`^${c.title}: тест \\d$`))).toHaveCount(1);
  }

  // phone: the same rows, no sideways scroll
  await page.setViewportSize({ width: 375, height: 812 });
  await expect(all).toHaveCount(2);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
});
