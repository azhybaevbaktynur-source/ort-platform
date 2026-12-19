# Discussions on lessons and mock tests

**Status:** approved 2026-12-20 (§6; the seven §8 recommendations accepted the same day). Architect design in §7.
Nothing built; slices S1–S6 come after the staff redesign slices.

## 1. Goal and risks

- Students ask about a lesson or about a mock question they got wrong. Other students and the teacher answer.
- Risks:
  - Answers leaking while a mock is still open.
  - Abuse between minors.
  - Moderation load on a small team.
  - Write load at 6,000 concurrent students.

## 2. Proposal

**Where**
- **Lesson** (`module_item` of kind page/video): a «Вопросы · N» block under the lesson.
- **Mock test question**: only in the **review** after the student's attempt is submitted («Обсуждение» under each
  question in «Разбор»). A student who has not finished that mock cannot open it, which prevents leaks.
- Not on the course as a whole: no forum section to look after.

**How it works**
- A post is a question; replies are one level deep.
- The teacher (or the course staff) can mark one reply «Ответ учителя / Лучший ответ», and that reply is pinned.
- Students can mark «У меня тот же вопрос» (+1) instead of posting duplicates; questions are sorted by +1 and
  answered state.
- Text plus math (KaTeX) only, no images at first. The text is sanitized by the pages sanitizer, with a
  1,000-character limit and a rate limit: 5 posts per 10 minutes per user.
- «Пожаловаться» on every post: 3 reports hide the post until a teacher or admin looks at it.
- Teachers can hide posts and mute a student in the course for 7 days.
- Names are shown as «Имя Ф.» (the same rule as `rankings.md`).
- Notifications: the author sees «Вам ответили» on home; there is no e-mail, to save the free e-mail quota.

**Data**
- `discussion_threads`:
  - id, course_id, target_kind ('item' | 'question').
  - target_id: the module item id, or the **question version id** of the snapshot, so a thread stays with that
    exact question.
  - author_id, body, status (visible / hidden / deleted), plus_count, answered_post_id, timestamps.
- `discussion_posts` (replies): id, thread_id, author_id, body, status, is_staff, timestamps.
- `discussion_reports`: post or thread, reporter_id, reason, unique per reporter.
- Plus counts: a `discussion_votes` row (thread_id, user_id) unique. The count is kept on the thread inside the same
  transaction.

**Access**
- Read and write require a course member: an enrolled student or the course staff, decided server-side. Question
  threads also need the user's own submitted attempt of that assessment, or staff.
- Paginated by cursor (newest or top); never the whole thread list.

**Teacher side**
- «Вопросы учеников» in the course menu, with unanswered first, the same list as the «На проверке» pattern.
- Each row links to the lesson or question.

## 3. Load and cost

- Reads are cached per item for 30 s. Writes are rare compared with attempts.
- Neon storage is small: text only, no images.
- No new paid service.

## 4. Build outline (after approval)

1. Migration and models; privacy registry (delete/anonymize); route inventory and policies; tests including the
   no-leak rule for open mocks.
2. API: list/create threads and replies, +1, mark answered, hide, report, mute.
3. UI:
   - The lesson block; the review block per question; the teacher's «Вопросы учеников».
   - A home line «Вам ответили».
   - en/ky/ru strings and the UI contract check: the block is part of the lesson page, not a new player.
4. Use the architect agent for the access rules (attempt-gated threads), moderation, and the load at 6,000 users.

## 5. Owner questions (recommendation first)

1. Discussions on lessons and on mock questions in the review only (not during the test, no course-wide forum).
   Recommended.
2. Public to the course (students help each other) vs private questions to the teacher. Recommended: public, with
   reports and teacher moderation. A private «Спросить учителя» can be added later.
3. Text and math only at first, no images. Recommended: yes, it keeps moderation and R2 storage simple.
4. Who moderates ORT platform courses (no teacher answers there today)? Recommended: the platform admin team plus
   student +1 and reports. Answers to common questions go into the lesson text.

## 6. Owner answers 2026-12-20

- d1: mock question discussions live inside **«Повторение»**, after the exam. An architect designs the storage so the
  database is not loaded (§7).
- d2 accepted: public to the course.
- d3: the owner asked why there are no images. Answer: a student's photo needs R2 storage (free tier) and someone to
  check every picture sent between minors. The question's own image is already on the card. Still open (§8 q5).
- d4: no moderation team. **Expert badges** instead, so students can tell good answers.

## 7. Architect design (2026-12-20, summary)

**Where it shows**
- «Повторение» (`/courses/{c}/review`, `ExamReview` → `SavedPage` tabs Отмеченные / Ошибки) and the attempt result all
  render `ReviewItemCard`.
- One collapsed «Обсуждение · N» block in the card's footer appears in all three. It is part of the card: no new
  player or tab.

**One thread per bank question in the course**
- The thread follows `question_versions.question_id`, so it survives typo fixes and is shared by mocks of the same
  bank.
- Russian and Kyrgyz twins have separate threads.
- Each post keeps the version the author saw.

**Tables** (migration `discussions`)
- `discussion_topics`: created on the first post, with denormalised counts.
- `discussion_posts`: one reply level, body at most 1,000 characters, Markdown + KaTeX through the pages sanitizer,
  status visible / auto_hidden / hidden / deleted.
- `discussion_votes` and `discussion_reports`: the primary key makes them idempotent.
- `discussion_mutes` and `expert_badges`.
- Counters are updated atomically in the same transaction, and a nightly recount repairs drift.
- Privacy registry entries.

**No leaks**
- A student may read or write a question thread only with their own final, non-preview attempt containing that
  question, with results released.
- The student must also have no open attempt containing it.
- Staff pass.

**Load**
- About 15–30 MB a month, no R2.
- The review endpoints stay unchanged. One batched, cached request gets the counts per page, with an off switch.
- A thread loads only when opened: cursor pages of 20, the first page cached for 20 s with an ETag.
- Rate limits: 5 posts per 10 minutes and 40 a day.

**Experts**
- Badges:
  - Teachers and assistants are implicit experts («Преподаватель»).
  - A platform admin grants «Эксперт BilimSpace».
  - Course staff grant «Эксперт курса».
  - «Лучший ученик» is granted manually at first.
- Order: the accepted answer, then expert answers, then by «+1».

**Abuse handling without a team**
- Weighted reports auto-hide a post: a student report counts 1, an expert's 3, and the post hides at 3.
- Three auto-hides in 30 days mute the author for 7 days.
- No links in posts.
- Lesson posts need an enrolment at least 24 h old.
- Everything goes to the audit log.

**Slices:** S1 models/policies → S2 question threads + no-leak tests → S3 lesson threads, «Вопросы учеников»,
moderation rules → S4 badges → S5 frontend → S6 operations.

## 8. Owner questions (all seven recommendations accepted by the owner 2026-12-20)

1. One thread per bank question in the course (shared across versions and mocks, ru/ky separate). Recommended.
2. Discussion opens only when the attempt's results are released. Recommended; otherwise the thread leaks the key
   early.
3. Course staff and platform/course experts may accept answers and hide posts. Top students get the badge only.
   Recommended.
4. «Лучший ученик» badge: manual now, automatic from the ranking later. Recommended.
5. No images in version 1 (text + math). Recommended.
6. Discussion counts on the review lists through one cached request. Recommended.
7. «Вам ответили» on the home page only, no e-mail. Recommended.
