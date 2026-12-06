import fs from "node:fs";
import path from "node:path";
import { expect, test, type Page, type Response } from "@playwright/test";
import { api, seed, settle, signIn, tr, VIEWPORTS, type SeedUser } from "./helpers";

/**
 * Student step 1 S4 (docs/phases/STUDENT_STEP1_DESIGN.md §6.3, §5.1, mock_lesson_*), integration walk in ru. An approved
 * teacher builds a course through the API: module 1 («Математика») = lesson 1 (a page with an attached video and an
 * attached lesson check of three single-choice questions with explanations) and lesson 2 (a page with an attached
 * check of eleven questions: too long to play inline). The student: the lesson page shows the video with our control
 * bar on top, the title with «Урок 1 из 2 в модуле», the text, «Проверь себя»; «Начать» starts the inline attempt; no
 * response before an answer carries a key or an explanation; a wrong answer turns red with the correct option green and
 * the explanation below; «Следующий вопрос»; a reload restores the open attempt on its third question; the last answer
 * shows «Результат: 2 из 3», «Разобрать ошибки» (the result page) and «Ещё раз» (a new attempt; a 429 says «Сегодня
 * попыток больше нет»). An attached item's address opens its lesson; the eleven-question check keeps the quiz card.
 * The module outline (desktop aside, phone collapsible row) lists the two lessons only; no page scrolls sideways.
 *
 * S4_SHOTS=1: the lesson with an answered question at 375 and 1440 px (ru) as PNG into $S4_SHOTS_DIR
 * (default /tmp/sux_s4_shots). Not baselines.
 */

const L = "ru" as const;
const t = (key: string, vars: Record<string, string | number> = {}) => tr(L, key, vars);
const SHOTS = process.env.S4_SHOTS === "1";
const SHOTS_DIR = process.env.S4_SHOTS_DIR || "/tmp/sux_s4_shots";
const MP4 = path.join(__dirname, "fixtures/lesson-video.mp4");

const COURSE = "Темп: уроки с проверкой E2E";
const M1 = "Как устроен ОРТ и с чего начать";
const P1 = "Темп: два прохода и правило пропуска";
const P1_TEXT = "В каждом разделе ОРТ время ограничено, а задания идут не по порядку сложности.";
const P2 = "Как заниматься по курсу";
const EXPL = (n: number) => `ПОЯСНЕНИЕ-${n}-E2E: сначала соберите быстрые баллы.`;
const RIGHT = (n: number) => `Отметить и вернуться ${n}`;

const q4 = (n: number) => ({
  type: "single_choice", language: "ru", stem: `Вопрос ${n}: что лучше сделать?`, explanation: EXPL(n),
  data: {
    choices: [
      { id: "A", text: `Решить до конца ${n}` }, { id: "B", text: RIGHT(n) },
      { id: "C", text: `Оставить без ответа ${n}` }, { id: "D", text: `Начать раздел сначала ${n}` },
    ],
    correct: "B",
  },
});

/** A lesson check (`placement = lesson`) of `count` questions, published, attached to the page item `owner`. */
async function attachedCheck(teacher: SeedUser, cid: string, mid: string, owner: string, count: number, tag: string, reveal = true) {
  const out = await api(teacher, "POST", `/courses/${cid}/modules/${mid}/quiz`, {
    kind: "quiz", title: { ru: `Проверь себя ${tag}` }, quiz: { languages: ["ru"], placement: "lesson" },
  });
  const bank = await api(teacher, "POST", `/courses/${cid}/banks`, { title: `Банк ${tag}`, default_language: "ru" });
  const ids: string[] = [];
  for (let n = 1; n <= count; n += 1) ids.push((await api(teacher, "POST", `/courses/${cid}/banks/${bank.id}/questions`, q4(n))).id);
  const base = `/courses/${cid}/assessments/${out.assessment_id}`;
  const sec = await api(teacher, "POST", `${base}/sections`, { title: { ru: "Часть 1" } });
  await api(teacher, "POST", `${base}/sections/${sec.id}/items/bulk`, { question_ids: ids });
  // a lesson check is meant to be retried («Ещё раз»): unlimited attempts (a quiz allows one by default); the key and
  // the explanation come with the verdict only when the quiz shows correct answers after submit (as the studio sets)
  const draft = await api(teacher, "GET", base);
  await api(teacher, "PATCH", base, {
    draft_rev: draft.draft_rev, allowed_attempts: -1, show_correct_answers: reveal, results_policy: "after_submit",
  });
  await api(teacher, "POST", `${base}/publish`, {});
  await api(teacher, "PATCH", `/courses/${cid}/modules/${mid}/items/${out.item.id}`, { lesson_item_id: owner });
  return { itemId: out.item.id as string, assessmentId: out.assessment_id as string };
}

async function noHorizontalScroll(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
}

test.describe("lesson page: inline check (ru)", () => {
  test("video bar, text, «Проверь себя» one question at a time, verdicts from the server, reload, result, again", async ({ page }) => {
    test.setTimeout(300_000);
    if (SHOTS) fs.mkdirSync(SHOTS_DIR, { recursive: true });
    const s = seed();
    const { teacher, student } = s.lesson_video;

    // ---- the course: module 1 (math) = lesson 1 (page + video + 3-question check), lesson 2 (page + 11-question check)
    const c = await api(teacher, "POST", "/courses", { title: { ru: COURSE }, languages: ["ru"], default_language: "ru" });
    const cid = c.id as string;
    await api(teacher, "POST", `/courses/${cid}/publish`, {});
    await api(student, "POST", "/courses/join", { code: c.join_code });
    const m1 = (await api(teacher, "POST", `/courses/${cid}/modules`, { title: { ru: M1 }, published: true, subject: "math" })).id as string;
    const pageItem = async (title: string, body: string) => {
      const pg = await api(teacher, "POST", `/courses/${cid}/pages`, { title, language: "ru", body_md: body, published: true });
      return (await api(teacher, "POST", `/courses/${cid}/modules/${m1}/items`, { kind: "page", page_id: pg.id, published: true, duration_s: 600 })).id as string;
    };
    const p1 = await pageItem(P1, `${P1_TEXT}\n\n**Правило пропуска:** если за минуту вы не видите пути к ответу, отметьте задание.`);
    const form = new FormData();
    form.append("file", new Blob([new Uint8Array(fs.readFileSync(MP4))], { type: "video/mp4" }), "lesson-video.mp4");
    form.append("title", "Два прохода по разделу");
    const up = await fetch(`${s.api}/api/v1/courses/${cid}/videos`, { method: "POST", headers: { Authorization: `Bearer ${teacher.token}` }, body: form });
    expect([200, 201], await up.clone().text()).toContain(up.status);
    const video = await up.json();
    const v1 = (await api(teacher, "POST", `/courses/${cid}/modules/${m1}/items`, {
      kind: "video", video_id: video.id, title_override: { ru: "Два прохода по разделу" }, published: true, lesson_item_id: p1,
    })).id as string;
    const check1 = await attachedCheck(teacher, cid, m1, p1, 3, "1");
    const p2 = await pageItem(P2, "Как заниматься: по одному уроку в день.");
    const check2 = await attachedCheck(teacher, cid, m1, p2, 11, "2");

    // the server's outline: the owner carries its lesson block, the attached rows their owner
    const outline = await api(student, "GET", `/courses/${cid}/modules`);
    const items = outline.modules[0].items as { id: string; lesson_item_id?: string | null; lesson?: { video_item_id: string; check: { questions: number } } | null }[];
    const owner = items.find((i) => i.id === p1)!;
    expect(owner.lesson).toMatchObject({ video_item_id: v1, check: { assessment_id: check1.assessmentId, questions: 3 } });
    expect(items.find((i) => i.id === check1.itemId)!.lesson_item_id).toBe(p1);

    // ---- every API response of the student's browser, to prove no key or explanation arrives before an answer
    const bodies: { url: string; body: string; at: number }[] = [];
    const watch = async (r: Response) => {
      if (!r.url().includes("/api/v1/")) return;
      try { bodies.push({ url: r.url(), body: await r.text(), at: Date.now() }); } catch { /* a stream or a redirect */ }
    };
    page.on("response", (r) => { void watch(r); });

    await signIn(page, student);
    await page.setViewportSize(VIEWPORTS.desktop);
    const base = `/${L}/courses/${cid}`;
    const lessonUrl = `${base}/modules/${m1}/items/${p1}`;

    // ---- an attached item's address opens its lesson
    await page.goto(`${base}/modules/${m1}/items/${check1.itemId}`);
    await page.waitForURL(new RegExp(`/modules/${m1}/items/${p1}$`));
    await page.goto(`${base}/modules/${m1}/items/${v1}`);
    await page.waitForURL(new RegExp(`/modules/${m1}/items/${p1}$`));

    // ---- the lesson: video (our bar, no native controls) above the title, meta, text, the check card
    const h1 = page.getByRole("heading", { level: 1, name: P1 });
    await expect(h1).toBeVisible();
    const v = page.locator("video");
    await expect(v).toHaveCount(1);
    expect(await v.evaluate((el: HTMLVideoElement) => el.controls), "no native controls").toBe(false);
    const bar = page.getByRole("group", { name: t("modules.lesson.video.controls") });
    await expect(bar.getByRole("button", { name: t("modules.lesson.video.play") })).toBeVisible();
    const videoBox = (await v.boundingBox())!;
    expect(videoBox.y, "the video is above the title").toBeLessThan((await h1.boundingBox())!.y);
    await expect(page.getByText(t("modules.lesson.positionInModule", { n: 1, total: 2 }))).toBeVisible();
    await expect(page.getByText(P1_TEXT)).toBeVisible();
    await expect(page.getByRole("button", { name: t("modules.lesson.video.watched") })).toHaveCount(0);

    // the module outline: the two lessons only (no video or check rows), the current one marked
    const aside = page.getByRole("navigation", { name: t("modules.lesson.moduleOutline") });
    await expect(aside.getByRole("link")).toHaveCount(2);
    await expect(aside.getByRole("link", { name: new RegExp(P1) })).toHaveAttribute("aria-current", "page");
    await expect(page.getByText(t("modules.lesson.moduleEyebrow", { n: 1 }))).toBeVisible();

    const card = page.getByTestId("inline-check");
    await expect(card.getByRole("heading", { name: t("modules.inline.title") })).toBeVisible();
    await expect(card).toContainText(t("modules.inline.intro_few", { count: 3 }));

    // ---- «Начать»: the first question; nothing so far carries an explanation or a key
    const startRes = page.waitForResponse((r) => r.url().includes(`/assessments/${check1.assessmentId}/inline-attempt`));
    await card.getByRole("button", { name: t("modules.inline.start"), exact: true }).click();
    const started = await (await startRes).json();
    expect(started.question.position).toBeGreaterThanOrEqual(1);
    expect(JSON.stringify(started.question)).not.toMatch(/"correct"|"key"|"explanation"/);
    await expect(card.getByText("Вопрос 1: что лучше сделать?")).toBeVisible();
    await expect(card.getByText(t("modules.inline.questionOf", { n: 1, total: 3 }))).toBeVisible();
    const leaked = () => bodies.filter((b) => /ПОЯСНЕНИЕ-\d-E2E/.test(b.body) || /"correct"\s*:\s*"B"/.test(b.body));
    expect(leaked(), "no explanation or key reached the browser before an answer").toEqual([]);

    const radios = card.getByRole("radiogroup", { name: t("player.answers") }).getByRole("radio");
    await expect(radios).toHaveCount(4);
    for (const [j, letter] of ["А", "Б", "В", "Г"].entries()) await expect(radios.nth(j)).toContainText(letter);
    const answerBtn = card.getByRole("button", { name: t("modules.inline.answer"), exact: true });
    await expect(answerBtn).toBeDisabled();

    // ---- Q1 wrong: red on the chosen one, green on the correct one, the explanation below
    await radios.nth(0).click();
    await expect(radios.nth(0)).toHaveAttribute("aria-checked", "true");
    await answerBtn.click();
    const fb = card.getByTestId("inline-feedback");
    await expect(fb).toHaveAttribute("data-correctness", "incorrect");
    await expect(fb).toContainText(t("modules.inline.wrong"));
    await expect(fb).toContainText(EXPL(1));
    await expect(radios.nth(0)).toContainText(t("modules.inline.optionWrong"));
    await expect(radios.nth(1)).toContainText(t("modules.inline.optionCorrect"));
    await expect(radios.nth(0)).toBeDisabled();
    expect(bodies.filter((b) => /ПОЯСНЕНИЕ-[23]-E2E/.test(b.body)), "only the answered item's explanation").toEqual([]);

    // ---- «Следующий вопрос» → Q2 right
    await card.getByRole("button", { name: t("modules.inline.next") }).click();
    await expect(card.getByText("Вопрос 2: что лучше сделать?")).toBeVisible();
    await expect(card.getByTestId("inline-feedback")).toHaveCount(0);
    await card.getByRole("radio", { name: new RegExp(RIGHT(2)) }).click();
    await answerBtn.click();
    await expect(card.getByTestId("inline-feedback")).toHaveAttribute("data-correctness", "correct");
    await expect(card.getByTestId("inline-feedback")).toContainText(t("modules.inline.correct"));
    await expect(card.getByTestId("inline-feedback")).toContainText(EXPL(2));
    if (SHOTS) {
      for (const width of [1440, 375]) {
        await page.setViewportSize({ width, height: width === 375 ? 812 : 900 });
        await settle(page);
        await noHorizontalScroll(page);
        const opts = { animations: "disabled" as const, caret: "hide" as const };
        await page.evaluate(() => window.scrollTo(0, 0));
        await settle(page, false);
        await page.screenshot({ ...opts, path: path.join(SHOTS_DIR, `lesson-top-${width}-ru.png`) });
        await card.evaluate((el) => el.scrollIntoView({ block: "center" }));
        await settle(page, false);
        await page.screenshot({ ...opts, path: path.join(SHOTS_DIR, `lesson-check-${width}-ru.png`) });
      }
      await page.setViewportSize(VIEWPORTS.desktop);
    }

    // ---- a reload restores the open attempt on its third question
    await page.reload();
    await expect(h1).toBeVisible();
    await expect(card.getByText("Вопрос 3: что лучше сделать?")).toBeVisible();
    await expect(card.getByText(t("modules.inline.questionOf", { n: 3, total: 3 }))).toBeVisible();
    expect(bodies.filter((b) => /ПОЯСНЕНИЕ-3-E2E/.test(b.body)), "Q3's explanation is still unknown").toEqual([]);

    // ---- the last answer finalizes: result line, review link, again
    await card.getByRole("radio", { name: new RegExp(RIGHT(3)) }).click();
    await answerBtn.click();
    await expect(card.getByTestId("inline-feedback")).toHaveAttribute("data-correctness", "correct");
    await expect(card.getByText(t("modules.inline.result", { correct: 2, total: 3 }))).toBeVisible();
    const review = card.getByRole("link", { name: t("modules.inline.reviewMistakes") });
    await expect(review).toHaveAttribute("href", new RegExp(`/attempts/${started.attempt_id}/result\\?return=`));
    await expect.poll(async () => {
      const out = await api(student, "GET", `/courses/${cid}/modules`);
      return out.modules[0].items.find((i: { id: string }) => i.id === p1).lesson?.check?.state;
    }, { message: "the outline knows the check is done" }).toBe("done");

    // after a reload the finished check shows its result (no new attempt is started by looking)
    await page.reload();
    await expect(card.getByText(t("modules.inline.result", { correct: 2, total: 3 }))).toBeVisible();
    expect((await api(student, "GET", `/courses/${cid}/assessments/${check1.assessmentId}/attempts/mine`)).length).toBe(1);

    // «Разобрать ошибки» opens the result page and leads back here
    await review.click();
    await page.waitForURL(new RegExp(`/attempts/${started.attempt_id}/result`));
    await page.goto(lessonUrl);

    // ---- «Ещё раз»: a new attempt from question 1; a 429 says there are no attempts left today
    await card.getByRole("button", { name: t("modules.inline.again") }).click();
    await expect(card.getByText("Вопрос 1: что лучше сделать?")).toBeVisible();
    await expect.poll(async () => (await api(student, "GET", `/courses/${cid}/assessments/${check1.assessmentId}/attempts/mine`)).length).toBe(2);
    for (let n = 1; n <= 3; n += 1) {
      await card.getByRole("radio", { name: new RegExp(RIGHT(n)) }).click();
      await answerBtn.click();
      await expect(card.getByTestId("inline-feedback")).toHaveAttribute("data-correctness", "correct");
      if (n < 3) await card.getByRole("button", { name: t("modules.inline.next") }).click();
    }
    await expect(card.getByText(t("modules.inline.result", { correct: 3, total: 3 }))).toBeVisible();
    // (the server's own 5 / 24 h limit is covered by the backend tests; here only the page's answer to a 429)
    await page.route(`**/assessments/${check1.assessmentId}/inline-attempt`, (route) => {
      if (route.request().method() !== "POST") return route.continue();
      return route.fulfill({
        status: 429, contentType: "application/json",
        headers: { "Access-Control-Allow-Origin": route.request().headers()["origin"] ?? "*" },
        body: JSON.stringify({ error: { code: "rate_limited", message: "Too many requests" } }),
      });
    });
    await card.getByRole("button", { name: t("modules.inline.again") }).click();
    await expect(card.getByText(t("modules.inline.noAttemptsToday"))).toBeVisible();
    await expect(card.getByRole("button", { name: t("modules.inline.again") })).toBeDisabled();
    await page.unroute(`**/assessments/${check1.assessmentId}/inline-attempt`);

    // ---- next lesson (prev / next at the end): the 11-question check keeps the quiz card (full player)
    const pager = page.getByRole("navigation", { name: t("modules.lesson.pagerLabel") });
    await pager.getByRole("link", { name: new RegExp(t("modules.lesson.next")) }).click();
    await page.waitForURL(new RegExp(`/modules/${m1}/items/${p2}$`));
    await expect(page.getByRole("heading", { level: 1, name: P2 })).toBeVisible();
    await expect(page.getByTestId("inline-check")).toHaveCount(0);
    const quizCard = page.locator(`section[aria-labelledby="quiz-${check2.itemId}"]`);
    await expect(quizCard).toContainText(t("modules.lesson.quiz.eyebrow"));
    await expect(quizCard.getByRole("button", { name: t("modules.lesson.quiz.start"), exact: true })).toBeVisible();
    await expect(pager.getByRole("link", { name: new RegExp(P1) })).toBeVisible();

    // ---- phone: the module outline is one row above the lesson; the bar fits; no page scroll sideways
    await page.setViewportSize(VIEWPORTS.phone);
    await page.goto(lessonUrl);
    await expect(h1).toBeVisible();
    const row = page.locator("summary").filter({ hasText: t("modules.lesson.moduleOutline") });
    await expect(row).toBeVisible();
    await expect(row).toContainText(M1);
    expect((await row.boundingBox())!.y, "the outline row is above the video").toBeLessThan((await v.boundingBox())!.y);
    await row.click();
    await expect(page.getByRole("navigation", { name: t("modules.lesson.moduleOutline") }).getByRole("link")).toHaveCount(2);
    for (const b of await bar.getByRole("button").all()) {
      const box = (await b.boundingBox())!;
      expect(box.height, "44 px targets").toBeGreaterThanOrEqual(44);
    }
    await settle(page);
    await noHorizontalScroll(page);

    // ---- a check that does not show correct answers: the verdict only (no key, no explanation)
    const m2 = (await api(teacher, "POST", `/courses/${cid}/modules`, { title: { ru: `${M1} 2` }, published: true, subject: "math" })).id as string;
    const pg3 = await api(teacher, "POST", `/courses/${cid}/pages`, { title: "Без ответов", language: "ru", body_md: "Текст.", published: true });
    const p3 = (await api(teacher, "POST", `/courses/${cid}/modules/${m2}/items`, { kind: "page", page_id: pg3.id, published: true })).id as string;
    const check3 = await attachedCheck(teacher, cid, m2, p3, 2, "3", false);
    await page.setViewportSize(VIEWPORTS.desktop);
    await page.goto(`${base}/modules/${m2}/items/${p3}`);
    const card3 = page.getByTestId("inline-check");
    await card3.getByRole("button", { name: t("modules.inline.start"), exact: true }).click();
    await expect(card3.getByText("Вопрос 1: что лучше сделать?")).toBeVisible();
    const answered = page.waitForResponse((r) => r.url().includes("/inline/answer"));
    await card3.getByRole("radiogroup", { name: t("player.answers") }).getByRole("radio").nth(0).click();
    await card3.getByRole("button", { name: t("modules.inline.answer"), exact: true }).click();
    const verdictOnly = (await (await answered).json()).feedback;
    expect(verdictOnly.correctness).toBe("incorrect");
    expect(verdictOnly.explanation ?? null, "no explanation").toBeNull();
    expect(verdictOnly.key ?? null, "no key").toBeNull();
    await expect(card3.getByTestId("inline-feedback")).toContainText(t("modules.inline.wrong"));
    await expect(card3.getByTestId("inline-feedback")).not.toContainText(EXPL(1));
    expect(check3.assessmentId).toBeTruthy();
  });
});
