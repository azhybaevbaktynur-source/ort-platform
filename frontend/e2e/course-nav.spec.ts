import { expect, test, type Browser, type Locator, type Page } from "@playwright/test";
import { seed, settle, signIn, tr, VIEWPORTS, type SeedUser } from "./helpers";

/**
 * Phase 8c navigation walk (PHASE_8C_DESIGN 12, S4a): the course sidebar and everything built on it.
 *
 *  1. sidebar links, order and active states for a teacher (FB8-5 S1: five sections + "More", "Hidden" badges, Content tabs)
 *  2. step 3a S2: a student at 375 px gets the course tabs (horizontal strip), never the "Course menu" sheet
 *  3. auto-hide for students (step 3a S2: tabs from published content; Announcements and Files reached from Обзор
 *     once published; the "not available" page before)
 *  4. redirects of the old URLs (section 4.2), query strings kept
 *  5. Student view: a real test-student session in this tab (banner, student sidebar, hand-ins and quizzes work and stay
 *     out of the staff lists, staff routes 403 `test_student_forbidden`), reset, a dead token returns to the teacher
 *  6. "To grade" list -> assignment page on the Submissions tab with `filter=to_grade`
 *  7. "Not in modules" row and "Move to module"
 *  8. grouped "+ -> Quiz": inline title, the row links to the 7c editor, Back returns to the module (`from=...#m-{id}`)
 *
 * Parts 1-3 and the S1 half of 4 and 5 run against the S1 shell. The rest is written against the design's roles and
 * i18n keys (`todo.*`, `coursePage.*`, `assignments.page.*`) and waits for S2 (Course page) and S3 (one-page objects).
 *
 * Data: `seed_backend.py` (`seed_course_nav`, written after every other row): course "Навигация E2E" of an approved
 * teacher, published and empty, three enrolled students (`sidebar`, `handin`, `phone`). The tests create their own
 * content through the API with unique titles, in order (serial). Student view runs as the course ASSISTANT and as the
 * OWNER teacher, who also administers their personal organization (fix 2: enrolled staff are downgraded even when they
 * are org admins, with every org-admin power off for the course). "Start" uses the seeded published quiz.
 *
 * Run (same harness as the ORT specs, docs/phases/ORT_BASELINE/README.md "Run"):
 *   cd frontend && E2E_WEB_DIR=/tmp/ort_e2e_fe npx playwright test e2e/course-nav.spec.ts
 * (in a git worktree add E2E_PYTHON=<main repo>/backend/venv/bin/python).
 */

const L = "ru" as const;
const t = (key: string, vars: Record<string, string | number> = {}) => tr(L, key, vars);

const HAND_IN = "Работа для проверки";
const ANN_TITLE = "Объявление навигации";
const FILE_TITLE = "Файл навигации";
const PAGE_TITLE = "Страница вне модуля";
const LOOSE_TASK = "Задание вне модуля";
const QUIZ_VIEW = "Квиз из карточки";
const MOD_A = "Модуль навигации А";
const MOD_B = "Модуль навигации Б";
const MOD_C = "Модуль навигации В";
const PDF = Buffer.from("%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[]/Count 0>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n");

const nav = () => seed().course_nav;
const base = () => `/${L}/courses/${nav().course_id}`;

async function api(user: SeedUser, method: string, path: string, body?: unknown, ok: number[] = [200, 201, 204]) {
  const r = await fetch(`${seed().api}/api/v1${path}`, {
    method,
    headers: { Authorization: `Bearer ${user.token}`, ...(body !== undefined ? { "Content-Type": "application/json" } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const text = await r.text();
  expect(ok, `${method} ${path} -> ${r.status} ${text.slice(0, 300)}`).toContain(r.status);
  return text ? JSON.parse(text) : null;
}

async function open(browser: Browser, user: SeedUser, viewport: { width: number; height: number } = VIEWPORTS.desktop): Promise<Page> {
  const ctx = await browser.newContext({ viewport, locale: "ru-RU", timezoneId: "UTC", colorScheme: "light" });
  const page = await ctx.newPage();
  await signIn(page, user);
  return page;
}

/** The course sidebar (desktop side nav) of staff and read-only viewers: same landmark name as the old tab bar. */
const sidebar = (page: Page) => page.getByRole("navigation", { name: t("courses.home.tabsLabel") });
/** Step 3a S2: the course space tabs of a student (Student view too). */
const courseTabs = (page: Page) => page.getByRole("navigation", { name: t("course.tabs.label") });
const tab = (page: Page, key: string) => courseTabs(page).getByRole("link", { name: t(key), exact: true });
/** One sidebar link by label; a staff link with a "hidden from students" mark carries the mark's text in its name. */
const link = (page: Page, key: string) => sidebar(page).getByRole("link", { name: new RegExp(`^${esc(t(key))}(\\s|$)`) });
const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
/** The "hidden from students" mark inside a link (`role=img`, design 2.3). */
const mark = (l: Locator) => l.locator('[role="img"]');
const linkNames = async (page: Page) => (await sidebar(page).getByRole("link").allInnerTexts()).map((s) => s.trim());

/** Sidebar link keys in design order (2.2). */
const LINKS = {
  course: "courses.home.tab",
  announcements: "announcements.title",
  assignments: "assignments.tab",
  grades: "gradebook.tab",
  people: "courses.people.tab",
  bank: "bank.tab",
  settings: "courses.settings.tab",
  files: "courseFiles.title",
  practice: "practice.nav", // Phase 10
  analytics: "analytics.nav", // Phase 10
} as const;

/** FB8-5 S1 (D-FB8-5-1): the staff sidebar: five sections, then the "More" group. Teacher outline 2026-12-13: Tests
 * (here «Задания», a general course) right after Content, no tab row. */
const STAFF_LINKS = {
  content: "courseNav.content",
  assignments: "assignments.tab",
  people: "courseNav.students",
  grades: "gradebook.tab",
  analytics: "analytics.nav",
  settings: "courses.settings.tab",
  announcements: "announcements.title",
  files: "courseFiles.title",
  practice: "practice.nav",
  bank: "bank.tab",
} as const;

async function createTextAssignment(title: string, published = true): Promise<string> {
  const a = await api(nav().teacher, "POST", `/courses/${nav().course_id}/assignments`, { kind: "text", title: { ru: title }, points_possible: 10 });
  if (published) await api(nav().teacher, "PATCH", `/courses/${nav().course_id}/assignments/${a.id}`, { published: true });
  return a.id;
}

async function noHorizontalScroll(page: Page) {
  const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(over, "horizontal page scroll").toBeLessThanOrEqual(0);
}

test.describe("course navigation (ru)", () => {
  test.describe.configure({ mode: "serial" });

  let quizAssignment = "";
  let quizAssessment = "";
  let pageId = "";

  test("setup: a quiz and a page the checks below navigate to", async () => {
    const q = await api(nav().teacher, "POST", `/courses/${nav().course_id}/assignments`, {
      kind: "quiz", title: { ru: "Квиз навигации" }, quiz: { preset: "none", languages: ["ru"] },
    });
    quizAssignment = q.id;
    quizAssessment = q.assessment_id;
    expect(quizAssessment).toBeTruthy();
    const p = await api(nav().teacher, "POST", `/courses/${nav().course_id}/pages`, { title: "Страница навигации", language: "ru", body_md: "Текст.", published: false });
    pageId = p.id;
  });

  // ---------------------------------------------------------------- 1. sidebar, teacher
  test("teacher: sidebar sections and More group, hidden badges, no Content tabs, active states, no Teaching sub-menu", async ({ browser }) => {
    const tp = await open(browser, nav().teacher);
    await tp.goto(base());
    await expect(sidebar(tp)).toBeVisible();
    // FB8-5 S1 (D-FB8-5-1): five sections, then the "More" group; no crossed-eye marks (D-FB8-5-2)
    expect(await linkNames(tp)).toEqual(Object.values(STAFF_LINKS).map((k) => t(k)));
    await expect(sidebar(tp).getByText(t("courseNav.more"), { exact: true })).toBeVisible();
    await expect(sidebar(tp).locator('[role="img"]')).toHaveCount(0);
    await expect(link(tp, STAFF_LINKS.content)).toHaveAttribute("aria-current", "page");
    // teacher outline 2026-12-13: no tab row under the course bar; Content is the module outline
    await expect(tp.getByRole("heading", { name: t("modules.editor.title"), exact: true })).toBeVisible();
    // the Teaching sub-menu (Courses / Create / Grading schemes / Exam templates) is gone inside a course (2.5)
    await expect(tp.getByRole("link", { name: t("lms.nav.gradingSchemes"), exact: true })).toHaveCount(0);
    // Student view button in the course bar (2.4)
    await expect(tp.getByRole("button", { name: t("studentView.button") })).toBeVisible();
    // Assignments is its own sidebar link (/assignments)
    await link(tp, STAFF_LINKS.assignments).click();
    await tp.waitForURL(new RegExp(`/courses/${nav().course_id}/assignments$`));
    await expect(link(tp, STAFF_LINKS.assignments)).toHaveAttribute("aria-current", "page");

    // clicking a link navigates and moves the active state
    for (const [k, path] of [["people", "people"], ["grades", "grades"], ["analytics", "analytics"], ["settings", "settings"],
      ["announcements", "announcements"], ["files", "files"], ["practice", "practice"], ["bank", "bank"]] as const) {
      await link(tp, STAFF_LINKS[k]).click();
      await tp.waitForURL(new RegExp(`/courses/${nav().course_id}/${path}(\\?.*)?$`));
      await expect(link(tp, STAFF_LINKS[k])).toHaveAttribute("aria-current", "page");
      await expect(sidebar(tp).locator('[aria-current="page"]')).toHaveCount(1);
      // nothing published in Announcements, Files and Practice yet: "Hidden" on the page itself, with its reason as tooltip
      if (k === "announcements" || k === "files" || k === "practice") {
        const badge = tp.locator(`[title="${t("courseNav.hiddenFromStudents")}"]`);
        await expect(badge).toHaveCount(1);
        await expect(badge).toHaveText(t("ui.hidden"));
      }
    }
    // Assignments stays active on the quiz builder, the quiz lobby / attempts list (/assessments/**) and the objects
    for (const path of [`assessments/${quizAssessment}/edit`, `assessments/${quizAssessment}`, `assessments/${quizAssessment}/attempts`, `assignments/${quizAssignment}`]) {
      await tp.goto(`${base()}/${path}`);
      await expect(link(tp, STAFF_LINKS.assignments)).toHaveAttribute("aria-current", "page");
    }
    // a page belongs to Content too (pages are reached from the course page)
    await tp.goto(`${base()}/pages/${pageId}`);
    await expect(link(tp, STAFF_LINKS.content)).toHaveAttribute("aria-current", "page");
    await tp.context().close();
  });

  // ---------------------------------------------------------------- 2. phone, student (step 3a S2)
  test("phone: a student gets the course tabs, no 'Course menu' sheet", async ({ browser }) => {
    const sp = await open(browser, nav().students.phone, VIEWPORTS.phone);
    await sp.goto(base());
    await expect(courseTabs(sp)).toBeVisible();
    await expect(tab(sp, "course.tabs.overview")).toHaveAttribute("aria-current", "page");
    await expect(sp.getByRole("button", { name: new RegExp(`^${t("courseNav.menu")}`) })).toHaveCount(0);
    await expect(sidebar(sp)).toHaveCount(0);
    // a tab is a link: the URL changes and the tab becomes current
    await tab(sp, "course.tabs.tests").click();
    await sp.waitForURL(new RegExp(`/courses/${nav().course_id}/tests$`));
    await expect(tab(sp, "course.tabs.tests")).toHaveAttribute("aria-current", "page");
    await expect(courseTabs(sp).locator('[aria-current="page"]')).toHaveCount(1);
    // 44 px targets
    const h = await tab(sp, "course.tabs.tests").evaluate((el) => el.getBoundingClientRect().height);
    expect(h).toBeGreaterThanOrEqual(44);
    await noHorizontalScroll(sp);
    await sp.context().close();
  });

  // ---------------------------------------------------------------- 3. auto-hide for students
  test("student: tabs follow published content; Announcements and Files reached from Обзор once published; 'not available' page before", async ({ browser }) => {
    const sp = await open(browser, nav().students.sidebar);
    await sp.goto(base());
    // a published quiz, nothing else: Обзор · Тесты · Аналитика · Повторение; no course sidebar for students
    await expect(tab(sp, "course.tabs.overview")).toHaveAttribute("aria-current", "page");
    expect((await courseTabs(sp).getByRole("link").allInnerTexts()).map((x) => x.trim()))
      .toEqual([t("course.tabs.overview"), t("course.tabs.tests"), t("course.tabs.analytics"), t("course.tabs.saved")]);
    await expect(sidebar(sp)).toHaveCount(0);
    // a tab without content opened by URL: the "not available" page inside the frame
    await sp.goto(`${base()}/lessons`);
    await expect(sp.getByText(t("courseNav.unavailable.title"))).toBeVisible();
    await expect(courseTabs(sp)).toBeVisible();
    // opening a hidden area by URL: the "not available" page, no list
    for (const area of ["announcements", "files"]) {
      await sp.goto(`${base()}/${area}`);
      await expect(sp.getByText(t("courseNav.unavailable.title"))).toBeVisible();
      await expect(sp.getByText(t("courseNav.unavailable.body"))).toBeVisible();
      await sp.getByRole("link", { name: t("courseNav.unavailable.back") }).click();
      await sp.waitForURL(new RegExp(`/courses/${nav().course_id}/?$`));
    }
    // a draft announcement changes nothing; posting it shows the Обзор strip
    const ann = await api(nav().teacher, "POST", `/courses/${nav().course_id}/announcements`, { title: ANN_TITLE, body_md: "Текст объявления.", pinned: false, publish: false });
    await sp.goto(base());
    await expect(tab(sp, "course.tabs.overview")).toHaveAttribute("aria-current", "page");
    await expect(sp.getByRole("link", { name: t("course.overview.allAnnouncements") })).toHaveCount(0);
    await api(nav().teacher, "POST", `/courses/${nav().course_id}/announcements/${ann.id}/publish`, {}, [200, 201, 204]);
    await sp.goto(base());
    await expect(sp.getByText(ANN_TITLE)).toBeVisible();
    await sp.getByRole("link", { name: t("course.overview.allAnnouncements") }).click();
    await sp.waitForURL(new RegExp(`/courses/${nav().course_id}/announcements$`));
    await expect(sp.getByRole("heading", { name: ANN_TITLE })).toBeVisible();
    await expect(tab(sp, "course.tabs.overview")).toHaveAttribute("aria-current", "page"); // object page: parent tab
    // a published file shows «Материалы» on Обзор
    const form = new FormData();
    form.append("file", new Blob([PDF], { type: "application/pdf" }), "nav.pdf");
    form.append("folder", "");
    form.append("title", FILE_TITLE);
    form.append("published", "true");
    const up = await fetch(`${seed().api}/api/v1/courses/${nav().course_id}/course-files`, { method: "POST", headers: { Authorization: `Bearer ${nav().teacher.token}` }, body: form });
    expect(up.status).toBe(201);
    await sp.goto(base());
    await sp.getByRole("link", { name: t("course.overview.materials") }).click();
    await sp.waitForURL(new RegExp(`/courses/${nav().course_id}/files$`));
    await expect(sp.getByText(FILE_TITLE, { exact: true })).toBeVisible();
    // staff now see both pages without the "Hidden" badge (FB8-5 S1, D-FB8-5-2)
    const tp = await open(browser, nav().teacher);
    for (const area of ["announcements", "files"]) {
      await tp.goto(`${base()}/${area}`);
      await expect(tp.getByRole("heading", { level: 1 })).toBeVisible();
      await expect(tp.locator(`[title="${t("courseNav.hiddenFromStudents")}"]`)).toHaveCount(0);
    }
    await tp.context().close();
    await sp.context().close();
  });

  // ---------------------------------------------------------------- 4. redirects (design 4.2)
  test("old URLs redirect, query strings are kept", async ({ browser }) => {
    const tp = await open(browser, nav().teacher);
    const c = `/courses/${nav().course_id}`;
    const landed = async (from: string, to: RegExp) => {
      await tp.goto(`/${L}${c}${from}`);
      await tp.waitForURL((u) => to.test(u.pathname + u.search));
      await expect(sidebar(tp)).toBeVisible();
    };
    // S1: /assessments -> Assignments filtered to quizzes; ?new=1 -> the quiz form; staff /modules -> the Course page
    await landed("/assessments", new RegExp(`${c}/assignments\\?kind=quiz$`));
    await landed("/assessments?new=1", new RegExp(`${c}/assignments\\?new=quiz$`));
    await landed("/assessments?published=yes", new RegExp(`${c}/assignments\\?(published=yes&kind=quiz|kind=quiz&published=yes)$`));
    await landed("/modules", new RegExp(`${c}/?$`));
    // S3: the old assignment and page routes land on the object page
    await landed(`/assignments/${quizAssignment}/edit`, new RegExp(`${c}/assignments/${quizAssignment}\\?tab=settings`));
    await landed(`/assignments/${quizAssignment}/grade?filter=to_grade`, new RegExp(`${c}/assignments/${quizAssignment}\\?(tab=submissions&filter=to_grade|filter=to_grade&tab=submissions)`));
    await landed(`/pages/${pageId}/edit`, new RegExp(`${c}/pages/${pageId}\\?tab=edit`));
    // staff on /assignments/{id} stay on the object page (no redirect to /edit any more)
    await tp.goto(`/${L}${c}/assignments/${quizAssignment}`);
    await expect(tp).toHaveURL(new RegExp(`${c}/assignments/${quizAssignment}$`));
    await tp.context().close();

    // students (step 3a S2, STUDENT_IA_DESIGN §3.7): the old pages lead to the course tabs, query and fragment kept
    const sp = await open(browser, nav().students.sidebar);
    const went = async (from: string, to: RegExp) => {
      await sp.goto(`/${L}${c}${from}`);
      await sp.waitForURL((u) => to.test(u.pathname + u.search + u.hash));
      await expect(courseTabs(sp)).toBeVisible();
    };
    await went("/assessments", new RegExp(`${c}/tests\\?kind=quiz$`));
    await went("/assignments?x=1", new RegExp(`${c}/tests\\?x=1$`));
    await went("/modules#m-1", new RegExp(`${c}/lessons#m-1$`));
    await went("/progress", new RegExp(`${c}/analytics$`));
    await went("/progress?tab=mistakes", new RegExp(`${c}/saved\\?tab=mistakes$`));
    await went("/grades", new RegExp(`${c}/analytics#grades$`));
    await went("/practice", new RegExp(`${c}/tests#practice$`));
    await went("/people", new RegExp(`${c}$`));
    await sp.context().close();

    // ORT courses: ?new=1 goes to the Tests page (teacher outline 2026-12-13), which opens its create dialog; the old
    // Course page links (?tab=structure, ?tab=exams, ?new=1) land on the outline or the Tests page
    const ap = await open(browser, seed().admin);
    await ap.goto(`/${L}/courses/${seed().course_id}/assessments?new=1`);
    await ap.waitForURL(new RegExp(`/courses/${seed().course_id}/assignments(\\?.*)?$`));
    await expect(ap.getByRole("dialog", { name: t("assessments.create.title") })).toBeVisible();
    const oc = `/${L}/courses/${seed().course_id}`;
    await ap.goto(`${oc}?new=1`);
    await ap.waitForURL(new RegExp(`/courses/${seed().course_id}/assignments(\\?.*)?$`));
    await expect(ap.getByRole("dialog", { name: t("assessments.create.title") })).toBeVisible();
    await ap.goto(`${oc}?tab=exams`);
    await ap.waitForURL(new RegExp(`/courses/${seed().course_id}/assignments$`));
    await expect(ap.getByRole("heading", { level: 1, name: t("courseNav.tests") })).toBeVisible();
    await ap.goto(`${oc}?tab=structure`);
    await ap.waitForURL(new RegExp(`/courses/${seed().course_id}$`));
    await expect(ap.getByRole("heading", { name: t("modules.editor.title"), exact: true })).toBeVisible();
    await ap.context().close();
  });

  // ---------------------------------------------------------------- 5. Student view
  /** The test student's token this tab holds (per-tab `sessionStorage`). */
  // reset and leave reload the page: read after the navigation, and retry if one starts mid-read
  const tabSession = async (tp: Page) => {
    for (let i = 0; ; i++) {
      try {
        await tp.waitForLoadState("load");
        return await tp.evaluate(() => JSON.parse(window.sessionStorage.getItem("studentView") || "null"));
      } catch (e) {
        if (i >= 4) throw e;
        await tp.waitForTimeout(300);
      }
    }
  };
  const SV_NAME = () => t("studentView.testStudentName");

  test("Student view: banner, student sidebar, a hand-in stays out of the staff lists, staff routes refused, leave", async ({ browser }) => {
    const cid = nav().course_id;
    const taskId = await createTextAssignment("Задание для обзора");
    const outlineBefore = await api(nav().teacher, "GET", `/courses/${cid}/modules`);
    const tp = await open(browser, nav().students.assistant);
    await tp.goto(base());
    await tp.getByRole("button", { name: t("studentView.button") }).click();
    // the banner (role=status) is sticky over the student frame; the sidebar is the student's
    const banner = tp.getByRole("status").filter({ hasText: t("studentView.banner") });
    await expect(banner).toBeVisible();
    await expect(banner.getByRole("button", { name: t("studentView.leave") })).toBeVisible();
    await expect(banner.getByRole("button", { name: t("studentView.reset") })).toBeVisible();
    await expect(link(tp, LINKS.bank)).toHaveCount(0); // staff-only link (assistants have no Settings)
    await expect(tp.getByRole("button", { name: t("studentView.button") })).toHaveCount(0);
    // step 3a S2: Student view opens the course Обзор with the student's tabs, no course sidebar
    await expect(tab(tp, "course.tabs.overview")).toHaveAttribute("aria-current", "page");
    await expect(sidebar(tp)).toHaveCount(0);
    const session = await tabSession(tp);
    expect(session.courseId).toBe(cid);
    const testStudent = { ...nav().students.assistant, token: session.token };
    const me = await api(testStudent, "GET", "/auth/me");
    expect(me.is_test_student).toBe(true);
    // every request of this tab is the test student's
    const sawToken = tp.waitForRequest((r) => r.url().includes(`/api/v1/courses/${cid}/`) && r.headers()["authorization"] === `Bearer ${session.token}`);
    await tp.goto(`${base()}/assignments`);
    await sawToken;
    // a real hand-in works, and staff do not see it
    await api(testStudent, "POST", `/courses/${cid}/assignments/${taskId}/submissions`, { body_text: "Проверка." }, [200, 201]);
    const rows = await api(nav().teacher, "GET", `/courses/${cid}/assignments/${taskId}/submissions`);
    expect(rows.rows.some((r: { user_id: string }) => r.user_id === me.id)).toBe(false);
    // staff routes are refused and change nothing
    const refused = await fetch(`${seed().api}/api/v1/courses/${cid}/modules`, {
      method: "POST",
      headers: { Authorization: `Bearer ${session.token}`, "Content-Type": "application/json" },
      body: JSON.stringify({ title: { ru: "Не должен появиться" } }),
    });
    expect(refused.status).toBe(403);
    expect((await refused.json()).error.code).toBe("test_student_forbidden");
    const outlineAfter = await api(nav().teacher, "GET", `/courses/${cid}/modules`);
    expect(outlineAfter.modules.length).toBe(outlineBefore.modules.length);
    // the assistant's own token is untouched: still staff
    expect((await api(nav().students.assistant, "GET", `/courses/${cid}`)).my_enrollment.role).toBe("assistant");
    // leaving restores the staff frame, on the course page
    await banner.getByRole("button", { name: t("studentView.leave") }).click();
    await expect(tp.getByRole("status").filter({ hasText: t("studentView.banner") })).toHaveCount(0);
    await tp.waitForURL(new RegExp(`/courses/${cid}$`));
    await expect(link(tp, LINKS.bank)).toBeVisible();
    expect(await tabSession(tp)).toBeNull();
    await tp.context().close();
  });

  test("Student view as the owner teacher: header name, student shape, reset, a dead token returns to the teacher", async ({ browser }) => {
    const cid = nav().course_id;
    const owner = nav().teacher;
    const tp = await open(browser, owner);
    await tp.goto(base());
    await expect(link(tp, LINKS.settings)).toBeVisible(); // the owner's staff frame first
    await tp.getByRole("button", { name: t("studentView.button") }).click();
    const banner = tp.getByRole("status").filter({ hasText: t("studentView.banner") });
    await expect(banner).toBeVisible();
    await expect(link(tp, LINKS.settings)).toHaveCount(0);
    await expect(link(tp, LINKS.bank)).toHaveCount(0);
    await expect(tp.getByRole("button", { name: t("studentView.button") })).toHaveCount(0);
    // redesign slice 3: the top bar names the test student on its account button (the sidebar name is gone)
    await expect(tp.getByRole("button", { name: t("shell.account.menu", { name: SV_NAME() }) })).toBeVisible();
    // the owner's token keeps the staff shape; the tab's token gets the student shape
    const staff = await api(owner, "GET", `/courses/${cid}`);
    expect("join_code" in staff).toBe(true);
    const first = await tabSession(tp);
    const body = await api({ ...owner, token: first.token }, "GET", `/courses/${cid}`);
    expect("join_code" in body).toBe(false);
    expect(body.my_enrollment.role).toBe("student");
    const people = await api({ ...owner, token: first.token }, "GET", `/courses/${cid}/people`);
    expect(people.items.every((p: { role: string; user?: unknown }) => p.role !== "student" && !("user" in p))).toBe(true);
    // reset: confirm, a new token, the old one is dead
    await banner.getByRole("button", { name: t("studentView.reset") }).click();
    await tp.getByRole("alertdialog").getByRole("button", { name: t("studentView.reset") }).click();
    await expect.poll(async () => (await tabSession(tp))?.token).not.toBe(first.token);
    const dead = await fetch(`${seed().api}/api/v1/auth/me`, { headers: { Authorization: `Bearer ${first.token}` } });
    expect(dead.status).toBe(401);
    await expect(banner).toBeVisible();
    // a dead token in the tab returns to the course as the teacher, who stays signed in
    await tp.evaluate(() => {
      const v = JSON.parse(window.sessionStorage.getItem("studentView") || "{}");
      window.sessionStorage.setItem("studentView", JSON.stringify({ ...v, token: "dead.token.value" }));
    });
    // the dead token makes the page redirect while it reloads; a reload aborted by that redirect is expected
    await tp.reload({ waitUntil: "commit" }).catch(() => undefined);
    await expect(tp).toHaveURL(new RegExp(`/courses/${cid}$`), { timeout: 15_000 });
    await expect(link(tp, LINKS.settings)).toBeVisible();
    expect(await tabSession(tp)).toBeNull();
    expect(await tp.evaluate(() => !!localStorage.getItem("ort_token"))).toBe(true);
    await tp.context().close();
  });

  test("Student view: 'Start' on a quiz lobby starts a real attempt, not on the staff list", async ({ browser }) => {
    const cid = nav().course_id;
    const tp = await open(browser, nav().students.assistant);
    await tp.goto(base());
    await tp.getByRole("button", { name: t("studentView.button") }).click();
    await expect(tp.getByRole("status").filter({ hasText: t("studentView.banner") })).toBeVisible();
    await tp.goto(`${base()}/assessments/${nav().view_quiz}`);
    await tp.getByRole("button", { name: t("assessments.lobby.start") }).click();
    await tp.waitForURL(/\/attempts\/[0-9a-f-]{36}/);
    const attemptId = /\/attempts\/([0-9a-f-]{36})/.exec(tp.url())![1];
    const session = await tabSession(tp);
    const att = await api({ ...nav().students.assistant, token: session.token }, "GET", `/attempts/${attemptId}`);
    expect(att.is_preview).toBe(false);
    const list = await api(nav().teacher, "GET", `/courses/${cid}/assessments/${nav().view_quiz}/attempts`);
    expect(list.items.some((x: { id: string }) => x.id === attemptId)).toBe(false);
    await tp.context().close();
  });

// ---------------------------------------------------------------- 6. To do deep link (S2 + S3)
  test("To grade: the list links to the assignment's Submissions tab, filter to_grade", async ({ browser }) => {
    const cid = nav().course_id;
    const id = await createTextAssignment(HAND_IN);
    await api(nav().students.handin, "POST", `/courses/${cid}/assignments/${id}/submissions`, { body_text: "Мой ответ." }, [200, 201]);
    const tp = await open(browser, nav().teacher);
    await tp.goto(base());
    await expect(tp.getByRole("heading", { name: t("todo.toGrade") })).toBeVisible();
    const toGrade = tp.locator(`a[href*="/assignments/${id}?tab=submissions"]`).first();
    await expect(toGrade).toContainText(HAND_IN);
    await toGrade.click();
    await tp.waitForURL(new RegExp(`/assignments/${id}\\?.*tab=submissions`));
    expect(new URL(tp.url()).searchParams.get("filter")).toBe("to_grade");
    await expect(tp.getByRole("tab", { name: t("assignments.page.tabs.submissions") })).toHaveAttribute("aria-selected", "true");
    await expect(tp.locator("button:visible", { hasText: "Nav handin" }).first()).toBeVisible();
    // the sidebar marks Assignments active, not Grades
    await expect(link(tp, STAFF_LINKS.assignments)).toHaveAttribute("aria-current", "page");
    await tp.context().close();
  });

  // ---------------------------------------------------------------- 7. Unsorted (S2)
  test("'Not in modules' lists loose targets and moves one into a module", async ({ browser }) => {
    const cid = nav().course_id;
    const mod = await api(nav().teacher, "POST", `/courses/${cid}/modules`, { title: { ru: MOD_A }, published: true });
    await createTextAssignment(LOOSE_TASK);
    const pg = await api(nav().teacher, "POST", `/courses/${cid}/pages`, { title: PAGE_TITLE, language: "ru", body_md: "Текст.", published: true });
    const tp = await open(browser, nav().teacher);
    await tp.goto(base());
    // one collapsed row at the end of the outline; expanded, a flat list
    const unsorted = tp.locator("#unsorted");
    const toggle = unsorted.getByRole("button", { name: new RegExp(`^${t("coursePage.unsorted.row", { n: 0 }).replace(/\d+$/, "")}\\d+$`) });
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
    await expect(unsorted.getByText(PAGE_TITLE, { exact: true })).toBeHidden();
    await toggle.click();
    for (const title of [LOOSE_TASK, PAGE_TITLE, FILE_TITLE]) await expect(unsorted.getByText(title, { exact: true })).toBeVisible();
    // move the page into the module
    const row = unsorted.locator("li").filter({ hasText: PAGE_TITLE });
    await row.getByRole("button", { name: t("modules.editor.actions") }).click();
    await tp.getByRole("menuitem", { name: t("coursePage.unsorted.moveTo") }).click();
    const dlg = tp.getByRole("dialog");
    await dlg.getByLabel(t("modules.move.target")).selectOption({ label: MOD_A });
    await dlg.getByRole("button", { name: t("modules.move.submit") }).click();
    await expect(dlg).toBeHidden();
    await expect(unsorted.getByText(PAGE_TITLE, { exact: true })).toHaveCount(0);
    await expect(tp.locator(`#m-${mod.id}`).getByText(PAGE_TITLE, { exact: true })).toBeVisible();
    // the page is referenced by the module now; the API agrees
    const un = await api(nav().teacher, "GET", `/courses/${cid}/modules/unsorted?kind=page`);
    expect(JSON.stringify(un)).not.toContain(pg.id);
    await tp.context().close();
  });

  // ---------------------------------------------------------------- 8. grouped "+ Add -> Quiz" (S2 + S3)
  test("'+ -> Quiz' creates it inline, its row opens the 7c editor and Back returns to the module", async ({ browser }) => {
    const cid = nav().course_id;
    const mod = await api(nav().teacher, "POST", `/courses/${cid}/modules`, { title: { ru: MOD_B }, published: false });
    const tp = await open(browser, nav().teacher);
    await tp.goto(base());
    const card = tp.locator(`#m-${mod.id}`);
    await expect(card).toBeVisible();
    // the menu groups: Content (page, file, link, header) and Assessment (quiz, assignment)
    await card.getByRole("button", { name: t("coursePage.add", { title: MOD_B }) }).first().click();
    const menu = tp.getByRole("menu");
    await expect(menu.getByText(t("coursePage.addGroups.content"))).toBeVisible();
    await expect(menu.getByText(t("coursePage.addGroups.assessment"))).toBeVisible();
    for (const k of ["page", "file", "link", "header", "quiz", "assignment"]) {
      await expect(menu.getByRole("menuitem", { name: t(`coursePage.addItems.${k}`) })).toBeVisible();
    }
    await expect(menu.getByRole("menuitem", { name: t("coursePage.addExisting") })).toBeVisible();
    await menu.getByRole("menuitem", { name: t("coursePage.addItems.quiz") }).click();
    const input = card.getByRole("textbox", { name: t("coursePage.inlineTitle", { kind: t("coursePage.addItems.quiz") }) });
    await input.fill(QUIZ_VIEW);
    await input.press("Enter");
    // the quiz stays in the list; its row is the 7c editor, with the way back to the module in `from`
    await card.getByRole("link", { name: QUIZ_VIEW, exact: true }).click();
    await tp.waitForURL(/\/assessments\/[0-9a-f-]{36}\/edit/);
    const from = new URL(tp.url()).searchParams.get("from");
    expect(from).toBe(`${base()}#m-${mod.id}`);
    await expect(tp.getByText(t("quizEditor.section.emptyQuizTitle"))).toBeVisible();
    await expect(link(tp, STAFF_LINKS.assignments)).toHaveAttribute("aria-current", "page");
    // Back / Close returns to the Course page at the module, which now lists the quiz
    await tp.locator(`a[href="${base()}#m-${mod.id}"]`).first().click();
    await tp.waitForURL(new RegExp(`${base()}#m-${mod.id}$`));
    await expect(tp.locator(`#m-${mod.id}`).getByText(QUIZ_VIEW, { exact: true })).toBeVisible();
    // a hostile `from` is ignored (same rule as the player's ?return=)
    const aid = (await api(nav().teacher, "GET", `/courses/${cid}/modules`)).modules
      .find((m: { id: string }) => m.id === mod.id).items.find((i: { target: { assessment_id?: string } | null }) => i.target?.assessment_id).target.assessment_id as string;
    await tp.goto(`${base()}/assessments/${aid}/edit?from=${encodeURIComponent("https://evil.example/x")}`);
    await expect(tp.getByText(t("quizEditor.section.emptyQuizTitle"))).toBeVisible();
    await expect(tp.locator('a[href^="https://evil.example"]')).toHaveCount(0);
    await settle(tp);
    await tp.context().close();
  });

  // ---------------------------------------------------------------- 9. inline forms (UX rework D)
  test("inline: rename a module and an item (Esc cancels), add a page, an assignment and a header", async ({ browser }) => {
    const cid = nav().course_id;
    const mod = await api(nav().teacher, "POST", `/courses/${cid}/modules`, { title: { ru: MOD_C }, published: false });
    const renamed = `${MOD_C} (новое)`;
    const tp = await open(browser, nav().teacher);
    await tp.goto(base());
    const card = tp.locator(`#m-${mod.id}`);
    await expect(card).toBeVisible();

    const renameModule = async () => {
      await card.getByRole("button", { name: t("modules.editor.actions") }).first().click();
      await tp.getByRole("menuitem", { name: t("coursePage.rename") }).click();
      return card.getByRole("textbox", { name: t("coursePage.rename") });
    };
    let input = await renameModule();
    await input.fill("Не сохранять");
    await input.press("Escape");
    await expect(input).toHaveCount(0);
    await expect(card.getByRole("heading", { name: MOD_C, exact: true })).toBeVisible();
    input = await renameModule();
    await input.fill(renamed);
    await input.press("Enter");
    await expect(card.getByRole("heading", { name: renamed, exact: true })).toBeVisible();

    const add = async (kind: "page" | "assignment" | "header", title: string, assignmentKind?: string) => {
      await card.getByRole("button", { name: t("coursePage.add", { title: renamed }) }).first().click();
      await tp.getByRole("menuitem", { name: t(`coursePage.addItems.${kind}`) }).click();
      const field = card.getByRole("textbox", { name: t("coursePage.inlineTitle", { kind: t(`coursePage.addItems.${kind}`) }) });
      await field.fill(title);
      if (assignmentKind) await card.getByRole("combobox", { name: t("assignments.create.kind") }).selectOption(assignmentKind);
      await field.press("Enter");
      await expect(card.locator("li").filter({ hasText: title })).toBeVisible();
    };
    await add("page", "Новая страница");
    await add("assignment", "Новая сдача файла", "file");
    await add("header", "Новый заголовок");
    // page and assignment stay in the list with a link to edit (teacher outline 2026-12-13: a page is a lesson row and
    // opens the lesson editor)
    await expect(card.getByRole("link", { name: "Новая страница", exact: true })).toHaveAttribute("href", /\/modules\/[0-9a-f-]{36}\/items\/[0-9a-f-]{36}/);
    await expect(card.getByRole("link", { name: "Новая сдача файла", exact: true })).toHaveAttribute("href", /\/assignments\/[0-9a-f-]{36}/);

    // by id: while it is renamed, the row's title is an input value, not text
    const row = tp.locator(`#${await card.locator("li").filter({ hasText: "Новый заголовок" }).getAttribute("id")}`);
    await row.getByRole("button", { name: t("modules.editor.actions") }).click();
    await tp.getByRole("menuitem", { name: t("coursePage.rename") }).click();
    input = row.getByRole("textbox", { name: t("coursePage.rename") });
    await input.fill("Другой заголовок");
    await input.press("Enter");
    await expect(card.locator("li").filter({ hasText: "Другой заголовок" })).toBeVisible();

    const outline = await api(nav().teacher, "GET", `/courses/${cid}/modules`);
    const m = outline.modules.find((x: { id: string }) => x.id === mod.id);
    expect(m.title.ru).toBe(renamed);
    expect(m.items.map((i: { kind: string }) => i.kind)).toEqual(["page", "assignment", "header"]);
    expect(m.items[1].target.assignment_kind).toBe("file");
    expect(m.items[2].title_override.ru).toBe("Другой заголовок");

    // the join code moved to People, with the copy button and the way to the enrollment settings
    await tp.goto(`${base()}/people`);
    const code = tp.locator("section", { has: tp.getByRole("heading", { name: t("courses.settings.joinCode") }) });
    await expect(code.locator("code")).toBeVisible();
    await expect(code.getByRole("button", { name: t("lms.common.copy") })).toBeVisible();
    await expect(code.getByRole("link", { name: t("teaching.manageEnrollment") })).toHaveAttribute("href", new RegExp(`/courses/${cid}/settings`));
    await tp.context().close();
  });
});
