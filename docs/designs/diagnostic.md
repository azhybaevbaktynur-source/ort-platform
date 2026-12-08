# Diagnostic onboarding and the personal study plan (design v2, 2026-12-07)

**Status:** built 2026-12-08 (D1–D5 deployed behind the allowlist switch, see `e5-rollout.md`); its plan order rule is to be replaced per `../state/CONSISTENCY_AUDIT_2026-12.md` §3.

Owner request (2026-12-07): instead of the studio's manual first module («пройди диагностику и сам выбери модули по
ошибкам»), the student takes a diagnostic while onboarding and the platform proposes the study program itself.
Builds on step 1 (`student-lessons.md`: stages, `course_modules.subject`, one lesson = one page + check) and
step 2 (`exam-space.md`, E1 deployed: `GET /courses/{exam}/space` with `next`, `free_next`, `parts`,
`forecast`; E2 «Сегодня» and «Путь» = `GET /courses/{exam}/path` in progress). Nothing here is built yet.

**v2** = v1 approved by the owner with the changes of `docs/rules/PRODUCT_DECISIONS.md` «Owner 2026-12-07: diagnostic onboarding
and course generality»: five short blocks with honest minutes (C.0, C.4), block drop-off logging (C.10), the `known`
guard (C.5), retakes only on a second form (C.4, C.2), diagnostic items never in the public repo (C.8), the go-live gate
(C.11), the personal-data list for the legal drafts (C.12), slice sizes and studio deliverables (Part D).

**General by construction.** Every rule below reads two pieces of data from the generality audit's model
(`course-generality.md`, slices G1 and G2): the exam's *profile* (parts, subjects, `part_of_answer`) with its
*topic list* (`taxonomy_topics`, with an exam weight per topic added here) and the *topic → module map*
(`module_topics`). ORT is the first configuration; an olympiad or НЦТ profile gets a diagnostic and a plan by
supplying the same data. Nothing ORT-specific is in these code paths beyond the ORT profile itself.

## Part A. For the owner

**What the student sees, step by step** (ru strings; ky/en in Part C.7).

1. **Catalog → «Выбрать»** an exam (as today). The first time the exam opens, instead of «Сегодня» the student lands on
   a three-step onboarding; every step has «Пропустить».
2. **«Когда экзамен?»** Date (prefilled from the course's exam date) and «Сколько часов в неделю?» (chips 2 · 4 · 6 ·
   8+). Both optional. Used only to size the plan.
3. **«Диагностика»** card: «5 коротких блоков: М1 · М2 · Аналогии · Чтение · Грамматика. Без таймера и без баллов.
   После любого блока можно остановиться: план появится сразу, остальные части будут «не измерено».» Below it the
   five blocks as rows «Математика 1 · 14 заданий · ≈ 21 мин» (50 questions in all; minutes per block, honest: C.4). Buttons: **«Начать
   блок 1 (≈ 21 мин)»**, «Пропустить: начать с первого урока». Skippers get a small «Диагностика: блок 1 из 5, ≈ 21 мин
   → личный план» card on «Сегодня» until they finish or every block is done.
4. **A block**: one question per screen in the normal inline style, no feedback between questions, a progress line
   «Блок 2 из 5 · Математика 2 · 3/12». Inside a block: «Сохранить и выйти» (resume later from the same question).
   At the end of a block: «Продолжить: блок 3 · Аналогии · ≈ 6 мин» / «Закончить сейчас → мой план». Unanswered
   questions are never counted as wrong; a block the student did not take stays «не измерено».
5. **«Твой план»** (the result page, free): per part a row «Математика 1 · 6 из 14 · слабо» or «Чтение · не измерено ·
   пройти блок (≈ 16 мин)», then **«С чего начать»** (2–4 weak topics, the modules and first lessons that teach them),
   **«Скорее знаешь»** (modules offered as a short review instead of lessons), **«Уже знаешь»** (modules folded in the
   path; one tap restores any), and when a date is set: «До ОРТ 22 недели · ≈ 3 ч в неделю · план помещается» or «не
   помещается: уберём N модулей тем, которые ты знаешь, в «если останется время»». One primary button «Открыть Путь»,
   secondary «Начать первый урок».
6. **«Путь»** afterwards is the same path (stages, modules, lessons) with the plan drawn over it: chips «С этого
   начни» / «Короткая проверка» / «Уже знаешь» / «Если останется время» on modules, weak modules first inside each
   stage, folded modules collapsed. «Сегодня → Далее» follows the plan order. Pro modules keep the Pro mark; «Сегодня»
   keeps its free step.
7. **The plan keeps itself up to date**: every lesson check, section practice and mock moves the topic estimates
   (a mock counts fully, a lesson check half). No second diagnostic needed. «Пройти диагностику заново» appears in
   «Прогресс» only when a second form of the diagnostic exists for that exam language, and then after 30 days or when
   half the plan is done (C.4).
8. **Honesty**: with two questions per topic the page says «ориентир по 2 заданиям», shows words and dots, never a
   percent per topic; «Уже знаешь» is auto-applied only when the evidence is strong (4+ answers) and never from the
   module's own lesson checks alone (C.5); otherwise the module becomes a 15-question «Обзор модуля» the student can
   pass to skip it. The forecast (Прогноз) is untouched: the diagnostic is not a mock and gives no score.

**Size**: five slices (Part D), ~8 agent sessions after E2 and the generality audit's G1/G2; flag `LMS_DIAGNOSTIC`
(allowlist, like exam space), on for everyone only after the gate of C.11. **Studio**: topic list draft, topics per
module and lesson, one diagnostic bundle per exam language, m00 l04/l05 retired (Part D «Studio deliverables»).

## Part B. Research (what others do, what fits us)

| System | Mechanism | Take for us |
|---|---|---|
| **Khan Academy** mastery and course challenge: skills at Not started → Attempted → Familiar → Proficient → Mastered; course challenge / unit test answers move several skills at once; Mastery Challenges use **2 questions per skill**: both right → level up, both wrong → down, split → unchanged ([mastery levels](https://support.khanacademy.org/hc/en-us/articles/115002552631), [mastery challenges](https://support.khanacademy.org/hc/en-us/articles/360037494231)). | The 2-per-topic rule is cheap, explainable and robust with tiny banks. Our estimate is a Beta posterior per topic (C.5), which is the same rule with a memory. |
| **Duolingo** placement: ~10-minute adaptive test that places the learner in the course; «Jump here» = a short quiz to skip a unit without losing progress ([placement](https://blog.duolingo.com/partial-credit-improvements-to-duolingos-placement-test/), [jump here](https://lingoly.io/duolingo-jump-here/)). | Skipping is *offered*, then *confirmed* by a short unit quiz. Our «Скорее знаешь → Обзор модуля» is the same idea; auto-skip only on strong evidence. |
| **ALEKS** (Knowledge Space Theory, Doignon & Falmagne 1985): the initial Knowledge Check asks 20–30 adaptive questions and infers the whole knowledge state from the prerequisite structure ([what is a knowledge check](https://www.mheducation.com/prek-12/support/knowledge/what-is-a-knowledge-check.html), [KST perspective](https://www.mheducation.com/content/dam/mhe/research/prek-12/essa-tier-4/aleks-practical-perspective-knowledge-space-theory.pdf)). | Inference through prerequisites needs a validated knowledge structure and large response data; we have neither. We take the *idea* (a weak prerequisite module stays before its dependants) via `module_prerequisites`, not the inference. |
| **College Board Bluebook + Khan Academy**: full-length practice test in Bluebook → score report → linked Khan practice by skill ([Bluebook practice](https://satsuite.collegeboard.org/practice/practice-tests/bluebook), [Khan + Bluebook](https://blog.khanacademy.org/how-to-use-bluebook-tests-to-drive-real-sat-gains/)). | The mock is the gold signal and feeds the plan; we already have mocks with `section`/`topic` per question. Our mocks update the plan automatically (C.5). |
| **PrepScholar**: 60-question diagnostic over 45 skills, then a weekly guided plan ([how it works](https://www.prepscholar.com/sat/s/how-it-works)). **Magoosh**: diagnostic quiz → recommended schedule ([GRE diagnostic](https://magoosh.com/gre/magoosh-gre-quantitative-diagnostic-test/), [schedules](https://magoosh.com/gre/6-month-gre-study-schedule/)). | A plan is a *schedule*: time to exam × weekly hours decides what fits; ≈ 1–2 questions per skill is the norm for a one-sitting diagnostic. |
| **CAT / IRT**: adaptive tests need calibrated items; the rule of thumb is 500–2000 responses per item ([Olea et al.](https://personal.unizar.es/barrada/papers/12_SJP_Olea.pdf), [review](https://pmc.ncbi.nlm.nih.gov/articles/PMC9228691)). Bayesian knowledge tracing (Corbett & Anderson 1995, [doi](https://doi.org/10.1007/BF01099821)) tracks per-skill mastery with four parameters. | No IRT in v1: banks are 20–150 items per topic and uncalibrated. A Beta-Bernoulli estimate per topic with source weights and time decay is BKT-light, runs in one GROUP BY and is explainable. Adaptive selection can come later inside one function. |

**What fits a ~$30/month platform with a ~150-question exam and small banks**: a fixed, part-stratified form with
≈ 2 items per topic (ORT: 50), taken as five independent short blocks; Beta estimates per topic; a plan that is an
*overlay* on the existing path (marks and order), sized by time to exam; updated from every graded answer; no model
training, no per-request heavy computation.

## Part C. Design

### C.0 Proposal to the owner: how the five blocks are built (read before building)

Three ways to make «50 questions in 5 blocks, stop after any block, partial plan at once» with the attempt engine
(`backend/app/lms/attempts/`), checked against the code:

| | (a) one assessment, 5 sections, one attempt | **(b) five per-part assessments, one diagnostic set** | (c) inline-check engine, 5 checks |
|---|---|---|---|
| Block boundary | `engine.close_section` exists only for `section_forward_only` navigation (`engine.py:444`); it writes `attempt_sections.closed_at` but **grades nothing**: items get `correctness` only in `grading.finalize` at submit. | `engine.submit` of the block's attempt → `finalize` → scored hooks (`hooks.py`) → `plans.refresh`. The plan is updated the moment a block ends, by the existing path every quiz uses. | `inline.py` scores each answer at once but **returns the verdict and key in the answer response** (`answer_inline`), caps a check at `INLINE_MAX_QUESTIONS` = 10 and refuses anything but `placement = lesson` (`_require_lesson`). |
| Partial plan after block k | Needs a new engine feature: grade the closed section's items inside an open attempt, and an estimate that reads items of an in-progress attempt (today the one answer definition, `progress/service.py:189`, reads **final** attempts only). | Free: blocks 1..k are final attempts, blocks k+1..5 do not exist → `не измерено` (`n_eff = 0`). | Free, but the student would see the key after every question: the diagnostic must not give feedback before the plan page. |
| Stop after block 2, continue next week | Impossible after submit (the attempt is final; blocks 3–5 stay unanswered forever); possible only with «save and exit» (attempt open, no plan yet). | Natural: the nudge says «Осталось 3 блока · ≈ 34 мин»; `POST /plan/diagnostic/start` starts the next block. | Possible, with the feedback problem above. |
| Save and exit, resume | Existing: untimed attempt, `deadline_at IS NULL` → never swept (`sweep.expired_ids` filters `deadline_at IS NOT NULL`), `apply_lazy` has no transitions; resume via `start_attempt → _resume`. | Same, per block. | Same. |
| Unanswered never wrong | `grade_items` marks blank items `unanswered` (score 0, excluded from the one answer definition). | Same. | Same. |
| Block timestamps for drop-off | `attempt_sections.started_at / closed_at` (only for forward-only). | `attempts.started_at / submitted_at / status` per block, no new table. | Same as (b). |
| No retake on the same form (Q9) | Needs a rule of its own. | `allowed_attempts = 1` on each block assessment: the engine's `attempts_exhausted` enforces it. | Same as (b). |
| «Разбор» | one `/review`. | five `/review` links (one per block) on the plan page. | per check. |
| Engine changes | yes (section grading, in-progress reads). | **none**. | yes (inline rules and feedback). |
| ORT rules / player | untouched in all three. | | |

**Recommendation: (b).** One diagnostic *set* per exam language and form = five published assessments with
`placement = diagnostic`, `diagnostic_part = <part key>`, `diagnostic_form = 1`, untimed, free navigation,
`allowed_attempts = 1`, `preset = none`, grouped by one SELECT (C.2). A block is an ordinary attempt (start, autosave,
submit, review all existing); nothing in the engine changes; the student can stop after any block and finish the rest
any time; the plan is rebuilt by the existing scored-hook path; block logging and the «no retake on the same form» rule
come from columns the engine already has. Cost against (a): five `attempts` rows per student instead of one, and the
import creates five assessments from one bundle. Nothing better than (b) was found: a hybrid with a `diagnostic_sets`
table adds a table for what three columns on `assessments` already express.

### C.1 Taxonomy: what this design reads (from the generality audit, slices G1 and G2)

Dependencies, not redesigned here (`course-generality.md` §4, branch `generality-audit`):
- **G1, `ExamProfile` in code** (`app/lms/taxonomy/`): `profile.parts` (ordered `Part {key, label_key, short_key,
  icon}`; ORT = the five section keys from `ORT_MAIN_SECTIONS`), `profile.subjects`, `profile.neutral_subject`,
  `profile.mock_preset`, `profile.part_of_answer(section, module_subject, qtype)`. Resolver `profile_for(db, course)`.
  The audit's optional `diagnostic_preset` field is taken as **`profile.diagnostic: DiagnosticSpec | None`** =
  `{items_per_topic: 2, seconds_per_item: {part_key: int}}` (ORT values in C.4); a profile without it has no
  diagnostic (plan from checks and mocks only).
- **G2, topics in the DB** (migration `0041_taxonomy_topics`): `taxonomy_topics (profile_key, part_key, key,
  title{en,ky,ru}, aliases, position, archived_at)`, **one list per profile shared by both ORT language courses**
  (studio drafts, platform admin approves over `/admin/taxonomy/{profile}/topics`); `module_topics (module_id,
  topic_id)` across the exam and its lesson courses (`PATCH /modules/{m} {topic_ids}` ≤ 10, 422 `topic_invalid`);
  `bank_questions.topic_id` set by every import when the text equals a key, a title or an alias. ORT: the studio's
  draft (`work/diagnostic/topic_list_draft.json`, decided 2026-12-07) is **24 topics, 1:1 with `config/topics.json`**:
  math_1 7, math_2 6, analogies 2, reading 4, grammar 5; the ru and ky strings are the two titles (or aliases) of one
  row. A topic keeps its own part (`part_key`): 66 % of math_2 exam items carry math_1-list topics, and an answer counts
  for its topic whatever section it was asked in (`bank_questions.topic_id`, not `section`).

What this design **adds** to G2's table (migration `0042_diagnostic_plan`, C.2): `taxonomy_topics.weight` = expected
items per exam **per exam language** (`{ru: 6.6, ky: 4.2}`: the ru and ky tests weigh topics differently, e.g. spelling;
the builder reads the exam course's language, missing key → 1) and `taxonomy_topics.diag_items` (default
`profile.diagnostic.items_per_topic` = 2; ORT: «Аналогии» 4, «Дополнение предложений» 2). Both editable on the admin
topic API. It also adds a **role** to every topic link: `module_topics.role` and `module_item_topics.role` =
`primary` (the module/lesson teaches the topic) | `secondary` (mentions or uses it: the studio's map has
`m27_strategy` under 15 topics). The plan (C.5), «С чего начать» and «Далее» read primary links only; secondary links
exist for coverage display and the «Похожие уроки» list on the result page. A question's topic is
`bank_questions.topic_id`; an answer without one feeds its part only (`profile.part_of_answer`). No fuzzy matching.

**Scope of v1**: every course that resolves to a profile (ORT ru and ky today; an НЦТ or olympiad profile when added).
A teacher's course without a profile gets the same functions once the audit's G3 exists; nothing in C.4–C.6 reads ORT
constants.

### C.2 Data model (migration `0042_diagnostic_plan`, after G2's `0041`, additive)

```
taxonomy_topics     + weight JSON NOT NULL DEFAULT '{}'   # {lang: expected items per exam}, e.g. {"ru": 6.6, "ky": 4.2}
                    + diag_items SMALLINT NOT NULL DEFAULT 2                                              (C.1)

assessments         placement CHECK gains 'diagnostic'; placement_lesson_plain CHECK extended: diagnostic ⇒ preset none,
                    NOT is_practice
                    + diagnostic_part VARCHAR(40) NULL      # profile part key (== the items' section)
                    + diagnostic_form SMALLINT NULL         # 1, 2, … (C.4 retakes)
                    partial UNIQUE (course_id, diagnostic_form, diagnostic_part) WHERE placement = 'diagnostic'
                      AND deleted_at IS NULL   (postgresql_where / sqlite_where, as `uq_attempts_open` does)
                    each block: untimed, navigation free, allowed_attempts 1, results_policy after_submit,
                    show_correct_answers true (keys only for answered items: the lesson-check rule
                    `inline.item_keys_allowed` extended to `diagnostic`), free for every member (access service)

module_topics       + role VARCHAR(10) NOT NULL DEFAULT 'primary'  CHECK (role IN ('primary','secondary'))
module_item_topics  item_id fk module_items CASCADE, topic_id fk taxonomy_topics RESTRICT, role (same CHECK)  PK (item, topic)
                    INDEX (topic_id)   # lesson-level topics (page items only, ≤ 10); the plan names the first primary lesson

topic_estimates     user_id, course_id (the exam course), topic_id fk taxonomy_topics RESTRICT  PK
                    w_correct NUMERIC(8,3), w_total NUMERIC(8,3), n_answers INT, n_diag INT,
                    n_ext INT                  # answers from diagnostic, review, practice or mock (C.5 `known` guard)
                    p NUMERIC(5,4), lo NUMERIC(5,4), hi NUMERIC(5,4), band VARCHAR(8), last_answer_at, updated_at
                    INDEX (user_id, course_id)

study_plans         user_id, course_id  PK; exam_date DATE NULL, weekly_minutes INT NULL,
                    diagnostic_state VARCHAR(12)   # none | skipped | partial | done   (derived from the block attempts)
                    diagnostic_form SMALLINT NULL  # the form the student is taking / took last
                    diagnostic_offered_at, diagnostic_skipped_at TIMESTAMPTZ NULL     # onboarding funnel (C.10)
                    fits BOOL NULL, needed_minutes INT, available_minutes INT NULL, built_at, updated_at

study_plan_modules  plan (user_id, course_id) + module_id  PK; lesson_course_id;
                    mark VARCHAR(12)        # start_here | normal | review_first | known | optional
                    position INT            # plan order inside the module's stage
                    reason JSON             # {weak: [topic ids], strong: [...], unknown: [...], first_item_id?}
                    overridden BOOL         # student restored / folded by hand; the builder never changes it

assessment_version_stats  + median_seconds INT NULL     # per-attempt working time, median (C.4 real minutes)
```
No new per-request computation: `topic_estimates` and `study_plan_modules` are written by events (C.5) and read by
`GET /plan`, «Сегодня» and «Путь» with one SELECT each. Both are derived data: an on-demand rebuild
(`scripts/rebuild_plans.py`, bounded per user) restores them from `attempt_items`. Privacy registry: C.12.

The diagnostic set of a course = `SELECT … FROM assessments WHERE course_id = :exam AND placement = 'diagnostic' AND
deleted_at IS NULL AND status = 'published' ORDER BY diagnostic_form, <profile part order>`; a form is *complete* when
every `profile.parts` key has a published block. The student's block states = one SELECT over `attempts` of those ids.

### C.3 Staff and studio API (upload contract; copied into `docs/rules/CONTENT_STUDIO_GUIDE.md` §6 by D1)

G2 already gives: `GET /taxonomy/{profile}/topics` (the studio maps its exact strings → `topic_id`), `PATCH
/courses/{c}/modules/{m} {topic_ids}` (≤ 10, 422 `topic_invalid`), the admin topic API, and `topic_id` set on every
imported question whose text matches a title or alias. This design adds:

| Route | Body → result | Rules |
|---|---|---|
| `/admin/taxonomy/{profile}/topics` (G2) | `+ weight?, diag_items?` on create/patch | platform admin, audited as G2 does; a topic referenced by `topic_estimates` can be archived, never deleted (G2's `RESTRICT`). |
| `PATCH /courses/{c}/modules/{m}` (G2) | `topics?: [{topic_id, role: primary\|secondary}]` (≤ 10; G2's `topic_ids` stays as the all-primary shorthand) | 422 `topic_invalid`; the module field the studio maps `topic_map.json.modules.<dir>.topics` into. |
| `PATCH /courses/{c}/modules/{m}/items/{i}` | `+ topics?: [{topic_id, role}]` / `topic_ids?` (≤ 10; page items only, 422 `topic_invalid` / `item_kind_invalid`) | the lesson-level field the studio maps `topic_map.json.lessons.<lesson>.topics` into; staff of the course. |
| bundle zip import (existing) with manifest `kind: diagnostic, form: 1` | → **one assessment per part present** (`placement = diagnostic`, `diagnostic_part` = the questions' `section`, `diagnostic_form` = `form`, title «Диагностика: <part>»), items ordered by position | `course:content.manage`; the response carries `coverage: [{topic_id, items, planned: diag_items}]`, `blocks: [{part, items, assessment_id}]` and warnings `diag_under_covered` / `topic_unmatched` / `part_missing`; never refuses on coverage (the plan degrades, C.4). Items go to the exam course's bank with `source_ref` from the bundle; engine, autosave and resume are the existing ones. 409 `diagnostic_exists` for a (form, part) that exists unless the manifest names the stored assessment ids (re-upload = replace the version; an attempted block keeps its old version as every assessment does). |
| `GET /courses/{c}/plan-coverage` | staff: topics with no **primary** module (across the exam's lesson courses), modules with no primary topic (except `neutral_subject`), diagnostic coverage per topic and per form, questions in the diagnostic without `topic_id`, lessons without a video, published mocks (`profile.mock_preset`) count, and the block funnel of C.10 | the content checklist for the studio and the gate of C.11. |

Studio contract (one paragraph for the guide): every module carries `topics` with a role (`topic_map.json.modules.<dir>.topics`
resolved through `GET /taxonomy/ort/topics` by exact string; `primary` = the module teaches it, `secondary` = uses it)
and every lesson page item carries `topics` with a role (`lessons.<lesson>.topics`, ≤ 10); a module without a primary
topic must be `general` (strategy, intro); the diagnostic is one bundle per exam language and form with `diag_items` questions
per topic (ORT ru/ky: 50), each item written in its **topic's** part format and placed in that part's block, its `topic` strings exact topic titles or aliases and `section` the part key, **disjoint by
text hash from every lesson check and every mock** (the studio already enforces 0 overlap for ru mocks; ky de-overlap
is in progress); re-upload is a PATCH by stored ids. New topics: the studio proposes them to the platform admin (one
shared ORT list); it never invents a string that is not in the list.

### C.4 The diagnostic

- **Form**: fixed, stratified by part in `profile.parts` order; `diag_items` per topic (default
  `profile.diagnostic.items_per_topic` = 2); ORT form A = **50 questions**: 24 topics × 2, with «Аналогии» 4 and
  «Дополнение предложений» 2. Items per block = Σ `diag_items` of the topics whose `part_key` is that part: М1 14 (7
  topics), М2 12 (6), Аналогии 6 (4 + 2), Чтение 8 (4 topics; 2 passages × 4), Грамматика 10 (5). A math_1-list topic
  is tested in the М1 block in comparison format even though the exam also asks it in М2. Fixed form (no adaptivity, no shuffle across parts) because the banks are uncalibrated and a fixed
  form makes two students' plans comparable and testable. `shuffle_choices` on.
- **Blocks** (C.0 b): one published assessment per part. Order fixed: `POST /plan/diagnostic/start` resumes the open
  block if any, else starts the first part without a final attempt (409 `diagnostic_done` when none is left, 409
  `diagnostic_missing` when the course has no complete form). Inside a block only «Сохранить и выйти» (the attempt
  stays `in_progress`: untimed, never swept, resumed by the same call). The block ends with `POST /attempts/{id}/submit`
  (the runner sends the remaining unanswered items as they are; «Закончить сейчас» exists only between blocks and is a
  navigation to the plan page, no API). No time limit, no feedback until the plan page.
- **Honest minutes.** Shown per block, never as a single «≈ 45 мин». Two sources, chosen per block by
  `minutes_source`:
  1. *Estimate* (`profile.diagnostic.seconds_per_item[part]`) = the exam's own pace per item from
     `ORT_MAIN_SECTIONS` (30 items per section): **М1 90 s, М2 90 s, Аналогии 60 s, Чтение 120 s, Грамматика 70 s**.
     Reading at 120 s per item already includes reading the passage at exam pace; with 2 passages × 4 questions our
     passage-to-question ratio is higher than the exam's (≈ 6 per passage), so 120 s is a floor, not a generous number.
     The untimed diagnostic has no answer-sheet transfer and no time pressure, which cancel roughly; 55 s per item
     (v1) was an average over parts that understated reading by half. `minutes = ceil(items × seconds / 60)`:
     form A 21 · 18 · 6 · 16 · 12 (≈ 73 min in all; the first screen shows block 1's minutes and the per-block
     rows, the total only as a secondary line). The owner decides on a 24-question form from the drop-off data (C.10).
  2. *Measured* (`assessment_version_stats.median_seconds`), used when `attempts_counted ≥ 50` for that block (form,
     language). Per attempt: working time = Σ over answered items of `min(gap, 300 s)` where `gap` = seconds between
     consecutive `answered_at` (the first item from `started_at`), the statistics module's `seconds_between`; the cap
     drops save-and-exit pauses. Median over the first counted attempt per student (`statistics.compute.first_attempts`),
     computed in the existing single-flight refresh of `AssessmentVersionStats` (TTL `ttl_for`, `refreshing_since`),
     stored in the new column; `GET /plan` reads the five cached rows in one SELECT and never recomputes. The refresh is
     triggered the way it is today (a staff read of the quiz statistics) and additionally by the diagnostic's scored hook
     when the row is older than the TTL, so the number updates without anyone opening statistics. Shown as
     `ceil(median / 60)`, minimum 2.
- **When offered**: at the first open of an exam (onboarding), from the «Сегодня» nudge card while
  `diagnostic_state ∈ {none, skipped, partial}` («Осталось N блоков · ≈ M мин»), and as a retake from «Прогресс →
  Пройти диагностику заново» **only when** (1) the course has a complete form the student has not taken
  (forms ≥ 2) and (2) the last diagnostic block is ≥ 30 days old (`DIAG_RETAKE_DAYS`) or the plan is ≥ 50 % done.
  Until a second form exists there is no retake button. A retake takes the lowest untaken form; its answers enter the
  estimates with full weight and the earlier form's answers keep decaying (C.5). Within one form every block has
  `allowed_attempts = 1`: the engine refuses a second attempt (`attempts_exhausted`), so after «Разбор» nobody can
  redo the same questions.
- **Leakage**: a dedicated bank per exam, disjoint from checks and mocks (studio contract); the diagnostic never
  appears in «Тесты», practice facets (`BankQuestion` filters exclude the diagnostic's bank) or «Повторение»'s mistakes
  list (its answers are explained on the plan page's «Разбор» = the existing `/review` per block, keys only for
  answered items). Items never enter the public repo (C.8).
- **Not an ORT mock**: `placement = diagnostic`, preset `none`, no sections/timers, no scaled score, no grade event
  (the gradebook hook `grading.on_attempt_scored` returns early for `placement = diagnostic`, as `run_scored_hooks`
  does for practice), excluded from `_usable_mocks`, `history`, the forecast and `assessments_done`. ORT exam rules
  and the ORT player stay untouched.
- **Honesty on the result page**: per part «6 из 14» (counts, never a percent for < 10 answers, the E1 rule); per
  topic a word + dots (●●○ weak / ●●● mixed / ●●●● strong) and the line «Ориентир по 2 заданиям на тему. Точнее станет
  после проверок в уроках и пробного теста.»; blocks not taken: «не измерено · пройти блок (≈ N мин)». No percentile,
  no score, no «готов на N %».

### C.5 Estimates and the plan (pure functions in `app/lms/plans/{estimate,build}.py`; constants in `plans/ids.py`)

**Topic estimate** (per student, course scope = exam + its linked lesson courses, or the standalone course):
```
evidence per graded answer (the one answer definition of progress/service.py; blank never counts):
  value v = 1 (correct) | 0.5 (partial) | 0 (wrong)
  source weight s = 1.0 diagnostic (placement = diagnostic) | 1.0 mock (profile.mock_preset, placement tests)
                    | 0.8 section practice | 0.5 lesson check (placement lesson)
  age weight a = 0.5 ** (days_since / 90)   # half-life 90 days; answers older than 270 days are dropped
  w = s × a;  w_correct = Σ w·v;  w_total = Σ w;  n_eff = w_total
  n_ext = count of answers whose source is not a lesson check (diagnostic, review quiz, practice, mock)
posterior Beta(α0 + w_correct, β0 + w_total − w_correct), α0 = β0 = 1.5
  p = mean; lo, hi = 10th / 90th percentiles
band: unknown  if n_eff < 1.5
      weak     if hi ≤ 0.60
      strong   if lo ≥ 0.60 and n_eff ≥ 4
      mixed    otherwise (sub-label «скорее знаешь» when p ≥ 0.65, «скорее нет» when p ≤ 0.4)
```
With exactly two diagnostic answers: both wrong → weak (hi ≈ 0.58); both right → mixed/«скорее знаешь» (p = 0.7,
lo ≈ 0.42: not enough to call it strong); one each → mixed. Four right (e.g. two diagnostic + a passed review) →
strong. The topic of an answer = `bank_questions.topic_id` (G2); an answer without one feeds only its part
(`profile.part_of_answer`). The computation is one GROUP BY over the student's `attempt_items` (the
`progress.by_topic` statement grouped by `topic_id` with `answered_at` buckets for the age weight), bounded by one
student's answers; it runs on events, never on page reads.

**Module mark** (`build_plan`), for each published module with **primary** `module_topics` rows (secondary links never
change a mark; a module with only secondary links is treated as topic-less), in stage/position order:
- `start_here`: any topic `weak`, or ≥ half of its topics «скорее нет». Ordered inside its stage by
  Σ weight[lang](weak topics) desc (`lang` = the exam course's language). The first `start_here` module of the current stage is what «С чего начать» names; its
  first lesson with a **primary** `module_item_topics` link to a weak topic is `reason.first_item_id` («урок 3: Дроби»);
  «Далее» never points at a secondary lesson.
- `known`: every topic `strong` (n_eff ≥ 4 each) **and every topic has `n_ext ≥ 2`**: a module never becomes
  `known` from its own lesson checks alone; the evidence must include the diagnostic, a review quiz, practice or a
  mock (owner, Q5). Unit test `tests/lms/test_plan_build.py::test_known_never_from_own_lesson_checks_alone`: a
  student with 8 correct lesson-check answers on every topic of a module and nothing else gets `review_first` (or
  `normal` without a review quiz), never `known`; the same student after one passed review (15 answers) gets `known`.
  Folded in «Путь», skipped by «Далее»; its lessons remain openable; «Вернуть в план» sets `overridden`.
- `review_first`: every topic `strong` or «скорее знаешь» and the module has a review quiz (`placement = tests`,
  «Обзор модуля»): «Далее» offers the review instead of the lessons; ≥ 80 % correct → the topics gain evidence and
  `n_ext`, the next rebuild usually makes the module `known`; < 80 % → `normal` (the lessons). Without a review quiz →
  `normal`.
- `normal`: everything else, including every module with `unknown` topics and every module without topics
  (`profile.neutral_subject`, ORT `general`: intro, strategy; they are never skipped or demoted).
- Prerequisites: `module_prerequisites` and `sequential` stay authoritative (the gating evaluator is unchanged); the
  plan never orders a dependant before its prerequisite and never marks a prerequisite `known` while a dependant is
  `start_here` unless its own evidence is strong (the student still gets the shorter `review_first`).
- Pro: marks ignore `access_tier`; «Далее» keeps today's `next` (locked → `pro`) and `free_next` rules, now walking
  the plan order. The plan page shows «Pro открывает N модулей твоего плана» once.

**Time budget** (only when `exam_date` is known; `weekly_minutes` default 240 if unset, shown as an assumption):
`available = weeks_left × weekly_minutes`; `needed = Σ duration of lessons in modules not known (review_first counts
20 min) + reviews + MOCKS_PLANNED × mock minutes` (ORT: 3 × 215). If `needed > available`: mark modules `optional`
(«если останется время») in ascending order of Σ weight(topics) among `normal` modules whose topics are all
«скорее знаешь» or `mixed` with p ≥ 0.5, until it fits or no candidate remains; `start_here` and `unknown`-topic
modules are never demoted; `fits = needed ≤ available`. Weeks left < 2: the plan says «Сосредоточься на пробных
тестах и разборе ошибок» and marks only `start_here` modules.

**Rebuild triggers** (one function `plans.refresh(db, user_id, course_id)`, idempotent, in the same transaction):
a scored hook `plans.on_scored` in `ATTEMPT_SCORED_HOOKS` (every finalize of a diagnostic block, check, practice set
or mock in the exam's courses, inside the grading transaction; practice attempts are excluded by `run_scored_hooks`
today, so the hook is called for them from `practice.check_item`'s finalize path explicitly); module done; `PUT
/plan` (date, hours, overrides). `diagnostic_state` is recomputed in the same call (`partial` = ≥ 1 block final and
some part missing; `done` = every part of the form final). Cost: 1 GROUP BY + ≤ 100 modules × ≤ 20 topics in Python
+ 2 upserts. Debounce: `study_plans.updated_at` within 60 s → skip (a mock finalize and its release hook fire twice).
No celery, no cron; the rebuild script is for migrations/repairs. 6,000 concurrent students = at most a few hundred
finalizes per minute, each one bounded statement.

### C.6 Student API and UI

| Route (policy `course:course.read`, caller's own data) | Returns |
|---|---|
| `GET /courses/{c}/plan` | `PlanOut {diagnostic: {state, form, blocks: [{part, assessment_id, attempt_id?, items, minutes, minutes_source: estimate|measured, status: not_started|in_progress|done, answered, correct?}], next_part?, remaining_minutes, retake_allowed}, exam_date, weekly_minutes, weeks_left, fits, needed_minutes, available_minutes, parts: [{key, diag: {correct, answered, planned}, band}], topics: [{topic_id, part, title, band, lean, n_answers, dots}], modules: [{module_id, course_id, mark, position, reason, overridden}], pro_locked_in_plan}` |
| `PUT /courses/{c}/plan` | `{exam_date?, weekly_minutes?, overrides?: [{module_id, mark: normal|known}]}` → `PlanOut`; validates date ≥ today, minutes 30..2400; triggers refresh |
| `POST /courses/{c}/plan/diagnostic/start` | resume the open block or start the next one (engine `start_attempt`; `attempt_start_limit` applies) → the normal `AttemptStateOut` + `{part, block_no, blocks_total}`; 409 `diagnostic_missing` / `diagnostic_done`; a retake (C.4 conditions) starts the next form's first block |
| `POST /courses/{c}/plan/diagnostic/skip` | `diagnostic_state = skipped`, `diagnostic_skipped_at = now` |
| existing attempt routes | `GET /attempts/{id}`, `PUT /attempts/{id}/answers` (autosave), `POST /attempts/{id}/submit`, `GET /attempts/{id}/review`: unchanged |
| existing `GET /courses/{exam}/space` | `next`/`free_next` walk the plan order and skip `known`; `+ plan: {state, nudge: bool, next_part?, remaining_minutes?}` |
| existing `GET /courses/{exam}/path` | `+ modules[].plan: {mark, reason}`; module order inside a stage = plan position |
| staff `GET /courses/{c}/people/{u}/plan` | the student's `PlanOut` (teacher/admin of the course; `course:grades.read`) |

UI (ru; 375 and 1440 px):
- `OnboardingView` (`/courses/{exam}/start`, shown by `ExamFrame` when `plan.state = none` and no override):
  three cards stacked at 375, side by side at 1440; date input + hour chips; the diagnostic card with the five block
  rows (part, items, minutes) and the two buttons («Начать блок 1 (≈ N мин)», «Пропустить»). Returns to «Сегодня».
- `DiagnosticRunner`: reuses the inline-check *components* (one question, Cyrillic options, KaTeX) over the normal
  attempt API, with no feedback, a block header («Блок 2 из 5 · Математика 2») and a progress line; passage questions
  show the passage above (scrolling on 375, two columns at 1440 as the player does); «Сохранить и выйти» in the header;
  the block-end sheet with «Продолжить: <next part> · ≈ N мин» / «Закончить сейчас → мой план». Autosave per answer.
  *Replaced in session A3 (2026-12-08): see «Results (session A3)» below; the blocks run in the one player.*
- `PlanResult` (`/courses/{exam}/plan`): part rows (counts + band word, or «не измерено · пройти блок»), «С чего начать»
  list (module title, weak topics as chips, first lesson), «Скорее знаешь» list with «Пройти обзор (15 вопросов)»,
  «Уже знаешь» folded list, the time line, «Разбор ответов» per finished block (→ `/attempts/{id}/review`),
  «Открыть Путь». At 375 px each list is a collapsible section.
- «Путь»: module row gains a mark chip; `known` modules collapse into one row «Уже знаешь: N модулей» per stage with
  «Показать»; `optional` modules render muted at the end of their stage.
- «Сегодня»: the «Далее» card follows the plan; the nudge card (secondary) while blocks remain («Осталось N блоков ·
  ≈ M мин»); the greeting line names the plan step («Слабая тема: дроби. Сегодня урок 1 из модуля».)
- «Прогресс»: «Темы» block per part from `topics` (dots + word), «Пройти диагностику заново» only when `retake_allowed`.
- Teacher (platform course staff, person page): the plan summary (parts, marks); no class heatmap in v1 (Q6).

**Results (session A3, 2026-12-08).** `DiagnosticRunner` is deleted: every block runs in the one player
(`PlayerShell`, `docs/rules/UI_CONTRACT.md` §1), as C.0 (b) allowed (a block is an ordinary untimed free-navigation
attempt). The server sends `player` settings on the attempt state (`app/lms/attempts/player.py`; modes exam (ORT
presets, pinned by `tests/lms/test_player_settings.py`), test, practice, diagnostic); a `diagnostic` block has no timer,
no question map, no flag and no review page, a block header «Диагностика · Блок n из N · <часть>» with this block's
progress line, and `end: diagnostic_next`. Owner D1: there is no «Не знаю — дальше» button; «Далее» without an answer is
always allowed and an empty answer is never counted wrong. «Далее» at the block's last question opens the block-end
sheet: «N вопросов без ответа — они не считаются ошибкой» (only when N > 0), «Продолжить: <часть> · ≈ N мин» (submits the
block, `POST .../plan/diagnostic/start`, `router.replace` to the next block's attempt) and «Сохранить и выйти» (submits
the block, back to the course); after the last block «Посмотреть мой план» opens the plan. «Сохранить и выйти» in the top
bar keeps the block open. `/courses/{exam}/start/run` is a thin starter (start, then `router.replace` to
`/courses/{exam}/attempts/{id}`); an open block resumes in the player at its first unanswered question, with no data
change. The block context (n of N, part, next block and minutes) comes from `GET /plan/diagnostic`. e2e:
`frontend/e2e/diagnostic-onboarding.spec.ts`.

### C.7 i18n (en/ky/ru, parity script; namespace `plan.*`)

`plan.onboarding.{title,when,whenHint,hours,hoursChips,diagTitle,diagLine,blockRow,startBlock,totalLine,skipToLesson,skip}`,
`plan.diag.{block,of,saveExit,continueNext,finishNow,notMeasured,takeBlock,remaining,unansweredNote,minutesEstimate,
minutesMeasured}`, `plan.result.{title,startHere,likelyKnown,known,optional,review15,restore,fold,openPath,firstLesson,
timeFits,timeNoFit,weeksLeft,perWeek,assumedHours,honesty,noScore,proOpens,retake,retakeWhen,reviewBlock}`,
`plan.band.{unknown,weak,mixed,likelyYes,likelyNo,strong}` («не измерено / слабо / смешанно / скорее знаешь /
скорее нет / уверенно»; ky «ченелген эмес / алсыз / аралаш / билесиң окшойт / билбейсиң окшойт / ишенимдүү»; en
«not measured / weak / mixed / probably known / probably not / strong»), `plan.mark.*`, `plan.today.nudge`,
`errors.{topic_unmatched,diag_under_covered,part_missing,diagnostic_exists,diagnostic_missing,diagnostic_done}`,
admin `admin.diagGate.*` (C.11). Accessibility: dots carry the band word as text; the block progress is
`aria-live="polite"`; the mark chips are text, not colour only.

### C.8 Content: the studio's changes, and why no diagnostic item is ever in the public repo

- m00 l04 «Диагностика: математика» and l05 «Диагностика: вербальная часть» (20 + 20, frozen) stop being lessons: the
  «найди номера ошибок в таблице» instruction contradicts the automatic plan. Their 40 items become the core of form 1
  and are **removed from m00** (the lesson checks' bank, so no item is in both); the studio adds the missing 10 items to
  reach `diag_items` per topic (50) and uploads one `kind: diagnostic, form: 1` bundle per language (the ky course has its
  own m00 whose l04/l05 seed the ky form). l01–l03 (format, pace, how to use the course) stay as the free intro module.
- Every module and every lesson page item gets `topics` with roles (C.3). `GET /courses/{c}/plan-coverage` is the
  studio's checklist. Mock bundles: unchanged. Reviews «Обзор модуля» stay `placement = tests` (the `review_first`
  instrument).
- **Diagnostic items never enter `ort-platform`** (public repo). They exist in `~/ort-content-studio` (no git remote)
  and reach the platform only over the bundle import API, into the private `bank_questions` of the exam course. The
  platform repo holds no fixture, CSV, zip or snapshot with real diagnostic (or any real) items: tests use synthetic
  items built in code (`tests/lms/diag_fixtures.py`: `make_diagnostic_set(profile, topics)` generates 2 single-choice
  or comparison questions per topic with placeholder stems), the ORT importer parity tests keep their existing
  synthetic rows, and e2e specs seed through the API with the same generator. Rule for every agent: never paste a
  production question into a test, a doc or a screenshot baseline; the ORT screenshot suite uses its own seeded demo
  content as today. Review of a diagnostic bundle happens in the studio, not in a PR.

### C.9 Performance, privacy, failure cases

- Reads: `GET /plan` 5 statements (plan, modules, estimates, block attempts, cached block stats); «Сегодня»/«Путь»
  +1 each; all keyed by (user, course).
- Writes on events only (C.5), bounded; concurrent finalizes of one student: `study_plans` row lock
  (`SELECT … FOR UPDATE`, skip on SQLite) + upserts `ON CONFLICT DO UPDATE`. Two blocks cannot be open at once by
  the API (start resumes the open one), and the engine's `uq_attempts_open` guards each block.
- Failure cases: no profile → no diagnostic and no plan (the course behaves as today; G3 extends it); a profile
  without `diagnostic` or an exam without a complete form → onboarding shows only the date step and the plan is built
  from checks/mocks (`state = none`, no nudge); a form that loses a block (unpublished/deleted) → the set is incomplete:
  started students may finish the blocks that exist, nobody new is offered the form; an archived topic → its
  `module_topics` and estimates are kept and ignored (logged once per rebuild as `plan_topic_archived`); a student in two
  exams (ru and ky) has two independent plans over the one shared ORT topic list; a re-uploaded block (new version)
  never changes an attempted student's items (attempts pin `assessment_version_id`).
- Privacy: C.12. Test students (Student view) get a plan from their own attempts and no nudge persistence beyond the
  reset.
- Never overclaim: no percent per topic below 10 answers; `known` never from the diagnostic alone and never from lesson
  checks alone; the result page and «Прогресс» repeat the one-sentence honesty line; the forecast rules of E1/Q4 are
  unchanged and the diagnostic is not an input to them.

### C.10 Block-level logging (drop-off)

No new event table: a block is an attempt, so `attempts (assessment_id, user_id, started_at, submitted_at, status,
submit_reason)` of the five diagnostic assessments already record *started* and *finished* per block, and
`study_plans.diagnostic_offered_at / diagnostic_skipped_at` record the onboarding card. The funnel per exam language
and form, in `GET /courses/{c}/plan-coverage` (staff) and in the admin gate card (C.11):

```
offered → skipped → block k started (count of attempts) → block k finished (status graded) → open > 7 days
         (abandoned) → median working minutes (C.4 measured)       one GROUP BY over attempts of ≤ 10 assessment ids
```
Counts only, aggregated, no per-student rows in these reports. Also one JSON request-log line per block start/finish
(`core/request_log.py` fields: `event: diag_block`, `part`, `block_no`, `outcome`), no user id beyond what request logs
carry today. Privacy: the attempt columns are already in the registry (`attempts.user_id` keep_tombstone,
`attempt_items.response` keep_immutable, exported); the two new `study_plans` timestamps are registered as «activity
(onboarding)», `delete_row`, exported (C.12). The owner reads the funnel after the first ~50 students per block to
decide whether a 24-question (1 per topic) form is needed; nothing else is built for that decision.

### C.11 Go-live gate (before `LMS_DIAGNOSTIC` is on for everyone), per exam language

The flag stays an allowlist (owner + test accounts) until, for that exam course, all four are true:

| # | Check | Source | Automatic? |
|---|---|---|---|
| 1 | Plan coverage clean: every topic has ≥ 1 **primary** module in that course language, 0 modules without a primary topic (except `neutral_subject`), diagnostic coverage complete for form 1 (every topic has `diag_items` items; every block present; 0 diagnostic questions without `topic_id`) | `plan-coverage` counts (3–4 statements) | yes |
| 1a | No leak (C.8, gate key `no_leak`, added 2026-12-08): 0 published form items whose text (normalised stem + options + image) also sits in a published, reachable (no live module, or a published item of a published module) non-diagnostic assessment of the exam or its lesson courses | `plan-coverage` `leaked_items` + `leaked_assessments` (≤ 20 ids and titles; 2 statements) | yes |
| 2 | That course's lesson videos uploaded: 0 published lesson page items in the exam's lesson course without a linked `video` item (`lesson_item_id`) | 1 statement over `module_items` | yes |
| 3 | ≥ 1 published full mock (`profile.mock_preset`, all parts) in the exam course in production | 1 statement | yes |
| 4 | The owner completed the journey (onboarding → block 1 → plan → Путь) on a phone at 360–412 px | a dated checkbox the platform admin sets, stored in `platform_settings` (`diag_gate.<course_id>.owner_phone_ok = <date>`), audited | manual |

**Admin → Services card** («Диагностика: готовность»), one row per exam course: the four checks with ✓/✗ and the
counts behind them, the block funnel of C.10 in one line, and the flag state (off / allowlist N / on). Backend
`GET /admin/diagnostic-gate` (platform admin, route inventory): ≈ 7 statements per course, ≈ 15 for the two ORT
courses, run only when the Services page is opened (no cache needed); the checkbox is `PUT /admin/diagnostic-gate/{c}
{owner_phone_ok: true}` writing `platform_settings` + an audit row. Frontend: one `GateCard` built on the existing
`ServiceCard` (`components/lms/admin/infra/`), ≈ 12 i18n keys. **Cost ≈ half an agent session** (backend in D1 on top of
`plan-coverage`, the card in D5): cheap, so it is in scope. The card never switches the flag itself: the admin changes
the allowlist where E1 put it, after seeing four ✓. Known today: the ky course lacks teaching modules for 6 topics until
m21–m30 are uploaded, so check 1 blocks the ky diagnostic until then (the ky form is written and imported anyway; the
ru course can go first).

### C.12 New personal data (input for the legal drafts that precede G2)

Users are mostly minors (13–18). New data this design stores about a person, all deleted with the account
(`delete_row`), all exported as JSON, all visible only to the student and to course staff through DB-checked
permissions (teacher: person page; platform admin), never to other students:

| Table / column | What it is | Category | Note for the lawyer |
|---|---|---|---|
| `topic_estimates.{w_correct,w_total,n_answers,n_diag,n_ext,p,lo,hi,band,last_answer_at}` | an inferred per-topic ability estimate («слабо / уверенно») | inferred learning profile (derived from the student's own answers) | profiling-like processing of a minor's performance; derived, rebuildable from answers, decays after 270 days; shown to the student in words, never as a score |
| `study_plans.exam_date` | the student's own exam date | self-declared plan | optional |
| `study_plans.weekly_minutes` | self-declared study hours per week | self-declared plan | optional |
| `study_plans.{diagnostic_state,diagnostic_form,diagnostic_offered_at,diagnostic_skipped_at,fits,needed_minutes,available_minutes,built_at}` | onboarding and plan state | activity (onboarding), derived plan | timestamps feed only aggregated funnels (C.10) |
| `study_plan_modules.{mark,position,reason,overridden}` | the recommended order and marks per module, with the topic ids behind each mark | derived plan | the student can override; overrides are personal choices |
| `module_item_topics`, `taxonomy_topics.*`, `assessments.diagnostic_*` | content metadata | not personal | listed in `NOT_PERSONAL` |
| diagnostic block attempts (`attempts`, `attempt_items`) | the student's answers and timing on the diagnostic | own answers (existing categories) | already registered; the new use is «building a study plan», which the policy text must name |

Open points for the legal draft: (1) purpose text «подбор учебного плана по вашим ответам» and that the estimates are
not grades; (2) whether a guardian (privacy module, Phase 11 consent) sees the plan and estimates in v1 (default: the
same as today's progress visibility, nothing extra); (3) retention: estimates and plans live as long as the account,
answers older than 270 days stop influencing them; (4) the aggregated funnel holds no identifiers. Registry entries
land in `privacy/registry.py` with D1 (the registry test fails otherwise) and `docs/PERSONAL_DATA.md` is regenerated.

## Part D. Slices, sizes and studio deliverables

Sizes are agent sessions (one implementer worktree run of roughly half a working day including tests). Prerequisites
from the audit, for the same calendar: **G0** stop the leak 1–1.5 sessions (no migration); **G1** profile in code
1.5–2; **G2** topics 2 (migration 0041, admin/studio topic API, module topic select, import alias mapping, backfill dry
run). Legal drafts (one session, C.12) between G1 and G2 as decided.

| | Slice | Contents | Tests that must pass | Size |
|---|---|---|---|---|
| D1 | profile + topic extras (after G1, G2) | migration 0042 (`weight`, `diag_items`, `diagnostic` placement + `diagnostic_part/form` + partial unique, `module_item_topics`, `median_seconds`, the three plan tables), `profile.diagnostic` on `ExamProfile` (ORT seconds per part from `ORT_MAIN_SECTIONS`), `weight {lang}`/`diag_items` on the admin topic API, `role` on module and item topic links, item `topics`, ORT weights data step (ru and ky columns), `plan-coverage` (incl. funnel, videos, mocks), `GET/PUT /admin/diagnostic-gate`, registry entries, route inventory, studio guide §6 text | unit: ORT profile has `diagnostic` with five parts' seconds; a profile without it yields no diagnostic; API: weight per language and diag_items validation, archive keeps estimates, builder reads weight[lang], role validation, item topics ≤ 10 and page-only; coverage and gate rows; registry test; `alembic check` on PG | 1 |
| D2 | diagnostic import + blocks | bundle `kind: diagnostic, form` → one assessment per part, coverage warnings, 409 by (form, part); `start` (resume / next block / done / missing), `skip`; `allowed_attempts = 1`; keys only for answered items; free access; exclusion from Тесты, practice facets, mistakes, `_usable_mocks`, forecast, `assessments_done`; gradebook hook early return; `median_seconds` in the stats refresh | import creates N blocks with the right parts (a math_1-list topic lands in the М1 block even when another bank item of that topic has section math_2; an answer feeds its topic regardless of section); second start of a finished block → `attempts_exhausted`; unanswered items `unanswered`, never `incorrect`; untimed block not swept and resumable; the diagnostic never in any list or in the forecast (assert on JSON); no grade event; median computed with the 300 s cap; ORT parity, scoring parity, exam-rule e2e unchanged | 1.5 |
| D3 | estimates + plan builder | `estimate.py` (incl. `n_ext`), `build.py`, `plans.on_scored` hook + practice path, module-done, `GET/PUT /plan` (blocks, minutes with `minutes_source`, `retake_allowed`), staff plan read, rebuild script | unit tables: Beta bands at n = 0/1/2/4, source and age weights, **`test_known_never_from_own_lesson_checks_alone`**, `known` never from diagnostic only, prerequisite order kept, a secondary-only module never `start_here`/`known` and never the «Далее» target, `optional` cut never touches `start_here`/unknown, weeks < 2 rule, debounce, `diagnostic_state` partial/done, retake rules (forms = 1 → never; forms = 2 + 30 days or 50 %); isolation (A never reads B); idempotent refresh; PG concurrency of two finalizes | 2 |
| D4 | «Сегодня»/«Путь» integration | `next`/`free_next` walk the plan, skip `known`; `path.modules[].plan`; nudge with remaining blocks and minutes; first lesson of a weak topic | `free_next` still free with a plan; `known` skipped, restored on override; `space` statement count unchanged + 1 | 1 |
| D5 | frontend | onboarding (block rows), runner (block header, save-and-exit, block-end sheet), result page (per block review, not-measured rows), path chips and folds, Прогресс topics, teacher person page, admin `GateCard`; i18n; e2e `diagnostic-onboarding.spec.ts` (choose exam → date → block 1 → finish now → plan with 4 × «не измерено» → block 2 → plan updated → Путь marks → a check moves a band) at 375/1440 | `tsc`, parity, e2e; UX check at 375 / 1440 / 1920 in ru (hard rule 10); ORT baselines re-approved only where the frame changed deliberately | 2.5 |

Total D ≈ 8 sessions. Order D1 → D2 → D3 → D4 → D5; D2 and D3 can run in parallel worktrees after D1. Flag on for the
owner and test accounts first; everyone only after C.11 shows four ✓ per language.

**D4 built** (branch `diag-d4`, no migration; `exam_prep/space.py` plan section, `exam_prep/path.py`,
`tests/lms/test_plan_d4.py`). Only with `plans.gate.enabled` and stored `study_plan_modules` rows; otherwise the JSON
is byte-identical to before (`plan` keys are left out, not `null`). The space read never builds or refreshes the plan.
`GET /space`: one statement reads the `study_plans` header LEFT JOIN the exam's published diagnostic blocks (with the
caller's final/taken flags and stats medians) → `plan {state, nudge, next_part, remaining_blocks, remaining_minutes}`
with `GET /plan`'s rules (state computed, not the stored column; `remaining_blocks` added for «Осталось N блоков»);
`nudge` = blocks of the current form not final and state ≠ done, so a **skipped** diagnostic keeps the nudge (owner
Q2). «Далее» (after the resume branches) uses one statement that joins the plan rows to the first not-done visible
items of the lesson courses (continue item, review quiz by `build.py`'s rule, page lessons of `start_here` modules)
and replaces `_path_step`'s 2–4 statements; `free_next` walks the same rows (free modules only). Walk: plan order,
`known` left out (a module restored by `PUT /plan` is `normal`), modules the stored plan does not know yet in course
order, then `optional`; a stored `locked` module state is passed over (prerequisites stay authoritative). Measured:
space = flag off + 1 (14 → 15 with evaluated caches; flat in content); path = + 1 (the plan rows; inside a stage
the slots are refilled in plan position order, unknown modules after the planned ones). Allow-list mode adds the
gate's one primary-key read.

**Studio deliverables** (`~/ort-content-studio`, no git remote; everything reaches the platform over the API). Facts
from the studio: every question has `topic` = an exact `config/topics.json` string; lesson front matter has `topics`;
`courses/ort_prep_ru/topic_map.json` (28 modules, 195 lessons) and `courses/ort_prep_ky/topic_map.json` (21 modules so
far) exist with `modules.<dir>.topics`, `lessons.<lesson>.topics`, `quiz_topics`; the ky course has its own m00.

| # | Deliverable | Format / platform field | Needed by |
|---|---|---|---|
| S1 | Shared ORT topic list (24 topics 1:1 with `config/topics.json`: 7/6/2/4/5): rows with `key`, `part`, `title {en,ky,ru}`, `aliases` (every existing `topics.json` string in ru and ky that maps to the row), `weight {ru, ky}` (expected items per test, per language), `diag_items` (2; analogies 4, sentence completion 2) | `work/diagnostic/topic_list_draft.json` → the platform admin imports it over `POST /admin/taxonomy/ort/topics` (G2 adds `weight`/`diag_items` in D1; until D1 the admin stores them in the draft) | **before G2 is deployed** (G2's import alias mapping needs the aliases); running now |
| S2 | Topics per module with roles: `topic_map.json.modules.<dir>.topics` → `PATCH /courses/{c}/modules/{m} {topics: [{topic_id, role}]}` (≤ 10), ids from `GET /taxonomy/ort/topics` by exact title or alias; `m27_strategy`-style mentions are `secondary`; both courses | module field (G2 + D1 role) | after G2 deploy, **before D3 is tested in production** (the builder needs `module_topics`) |
| S3 | Topics per lesson with roles (primary/secondary per topic, as the studio delivers): `topic_map.json.lessons.<lesson>.topics` → `PATCH /courses/{c}/modules/{m}/items/{owner page item} {topics: [{topic_id, role}]}` (≤ 10) | page-item field (D1) | after D1 deploy, before D4 (first lesson of a weak topic) |
| S4 | Form 1 diagnostic bundle, ru: 50 items = 40 from m00 l04/l05 + 10 new for under-covered topics, each in its topic's part format; `manifest.kind: diagnostic, form: 1`; `section` = part key, `topic` = exact title/alias; 0 text-hash overlap with checks and mocks; plus the m00 re-upload without l04/l05 | bundle zip import (D2) | **before D2 is tested in production**; coverage must be clean in the import response |
| S5 | Form 1 diagnostic bundle, ky: same rules, seeded from the ky m00 l04/l05; plus modules m21–m30 (6 topics without a teaching module today) | bundle zip import; §6 module contract | written now, imported with S4; the ky gate (C.11 check 1) opens only when m21–m30 are published |
| S6 | «Обзор модуля» review quizzes (15 q, `placement = tests`) for modules meant to be skippable (`review_first`) | existing §6.4 contract | before D4 |
| S7 | Lesson videos for every published lesson of both courses (gate check 2) | existing §6.3 contract | before the gate per language |
| S8 | Form 2 per language (50 new items, 0 overlap with form 1, checks and mocks) for retakes | bundle `kind: diagnostic, form: 2` | no deadline; the retake button appears only when it is in |

Platform owes the studio: `GET /taxonomy/ort/topics` (G2), the two topic fields (G2, D1), the diagnostic bundle import
and its coverage response (D2), `GET /courses/{c}/plan-coverage` (D1). All four are in the guide §6 text D1 writes.

## Part E. Owner decisions (2026-12-07, recorded)

All eleven questions of v1 are answered in `docs/rules/PRODUCT_DECISIONS.md` «Owner 2026-12-07: diagnostic onboarding and
course generality» and folded into this text: Q1 five blocks with honest minutes and drop-off logging (C.0, C.4, C.10);
Q2 skippable with a nudge; Q3 retire m00 l04/l05, reuse 40 items, no items in the public repo (C.8); Q4 time-budget
demotion; Q5 strong evidence and never from own lesson checks alone (C.5); Q6 per-student teacher view; Q7 exam date
and weekly hours; Q8 forecast untouched; Q9 retakes only with a second form, then 30 days / 50 % (C.4); Q10 one shared
list, studio drafts, admin approves; Q11 source weights in one file, reviewed after 200 students. Still open for the
owner, before D2: the block proposal of C.0 (build (b) unless told otherwise) and the honest ≈ 73-minute total (the first
screen shows per-block minutes; a 24-question form is a data decision after the funnel of C.10).
