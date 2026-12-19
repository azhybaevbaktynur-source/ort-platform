# Attempt storage and clean-up of older mock attempts

Status: approved, option A (owner 2026-12-19: no rule for real students now; test attempts wiped 2026-12-19, wipe again before launch; `../rules/PRODUCT_DECISIONS.md` 2026-12-19)

Background: owner 2026-12-18, every full ORT mock has `allowed_attempts = 3`, `score_policy = latest`. Earlier
measurement and limits: `../archive/2026-11-12_DB_STORAGE_REVIEW.md` (§1 limit, §3 growth, §6 never deleted).

## 1. Measured on production (Neon `production`, 2026-12-18, read-only)

- Database: `pg_database_size` 50.7 MB + 23.5 MB system databases ≈ **74 MB logical, ≈ 7 % of the 1 GiB Free limit**
  (the project limit is 1 GiB since 2026-10-02, not 0.5 GB).
- Attempt tables today: 27 attempts, 55 sections, 1,206 items, 7 attempt grades; together < 1 MB.

Per attempt (row bytes from `pg_column_size`, plus line pointers, the PK `(attempt_id, position)` and page slack;
the "all-in" column uses the 240 B per item measured 2026-11-12, which includes autosave dead tuples):

| attempt | items | item rows (data) | attempt row | sections | grade | all-in |
|---|---|---|---|---|---|---|
| full ORT mock, all 150 answered | 150 | 18.3 kB | 0.9 kB | 0.35 kB | 0.4 kB | **≈ 30 kB clean, ≈ 38 kB planning** |
| lesson check (`placement=lesson`) | 8 | 0.8 kB | 0.3 kB | 0.06 kB | none | **≈ 3.5 kB** |
| diagnostic | 10 | 1.4 kB | 0.4 kB | 0.07 kB | none | **≈ 4 kB** |

An `attempt_items` row is ≈ 122 B of data, and only ≈ 22 B of that is the answer (`{"choice_id": "E"}`); the rest is
the tuple header, two UUIDs, small ints, timestamps and the score. So 95 % of a mock attempt is per-row overhead of
the 150 item rows.

## 2. Projection (active students, ru: 30 mocks + 220 lesson checks + 5 diagnostics; ky: 23 mocks)

| active students | worst case: every mock 3×, every lesson check once (≈ 4.3 MB per student) | typical: 10 mocks × 1.5 + 60 lesson checks (≈ 0.8 MB) |
|---|---|---|
| 100 | ≈ 0.43 GB | ≈ 0.08 GB |
| 1,000 | ≈ 4.3 GB | ≈ 0.8 GB |
| 10,000 | ≈ 43 GB | ≈ 8 GB |

Free (1 GiB) holds about 230 worst-case students or about 1,200 typical ones. Above the limit Neon refuses writes,
so students could not submit. The Services panel warns at 50, 70 and 85 %, and the "exams that still fit" line shows the
same thing earlier (`infra/capacity.py`).

## 3. What reads `attempt_items` (checked in code)

| feature | reads | consequence of dropping older items |
|---|---|---|
| forecast (`exam_prep/forecast.py`) | attempt scores only | none |
| exam space accuracy by section and topic (`exam_prep/space.py`, `ACCURACY_DAYS = 90`) | items of final attempts, last 90 days | none if only items older than 90 days are dropped |
| «Прогресс» totals, activity days, heatmap, streaks, hours (`progress/service.py`) | **all** answered items of final attempts | older answers disappear from the totals and the heatmap |
| Повторение / mistakes (`progress/service.py` `_latest_rows`) | latest answer per question | none if the latest attempt is kept |
| study plan (`plans/service.py`) | items in a window, plus per-attempt counts | small, windowed |
| teacher quiz statistics (`statistics/compute.py`) | items of the **first** counted attempt per student | item analysis breaks if the first attempt's items go |
| student review of a past attempt (`attempts/results.py`) | that attempt's items | the review of a dropped attempt can only show the scores |
| privacy export (`privacy/export.py`) | all items | exports less; fine |
| scaled score, percentile, certificate | attempt + `attempt_grades` | none; but §6 of the 2026-11-12 review lists real students' items as "never deleted" (the proof behind a score) |

So the studio's rule ("keep only the latest attempt's items") breaks teacher statistics, which uses the **first**
attempt, and it changes an earlier owner rule.

## 4. Options

A. **Do nothing now** (recommended until the panel's "notice" level, 50 %). The 1 GiB holds the first ≈ 1,000 typical
   students. Real launch needs Neon Launch anyway (`../COSTS.md` "At 6,000 students" item 2: 7-day restore, no egress
   suspension), and on Launch storage is cheap.

B. **Drop the middle attempts** (small code, one maintenance task, owner switch): 90 days after submission, for a
   full mock, delete the items of an attempt that is neither the student's first nor their latest submitted attempt on
   that mock. Keep the attempt, sections and grade. Statistics, mistakes, accuracy and forecast stay correct. The
   review of that attempt shows only scores, and «Прогресс» totals lose those answers. It saves at most a third of mock
   storage.

C. **Compact older attempts** (a real slice: migration plus reads in review, statistics, progress and export): pack the
   150 item rows into one compact column on the attempt (answer letters, correctness, answered offsets ≈ 1–2 kB) and
   drop the rows. That is about 95 % less per compacted attempt, and every feature keeps working. Build it only if
   growth needs it.

D. **Pay for storage** (owner decides): on Neon Launch storage is about $0.35 per GB-month (2026-11-12 review; check
   neon.com/pricing again before deciding). The worst case at 10,000 students, 43 GB, is about $15 a month; compute,
   not storage, is most of the Launch bill. Archiving old attempts to R2 (10 GB free, then $0.015 per GB-month) is
   cheaper per GB, but the data can no longer be queried and it needs import/export code: not worth it at these sizes.

Owner questions: (1) Option A now, with B or C when the panel reaches 50 %? (2) May a real student's older answers be
compacted or deleted at all? That changes the 2026-11-12 rule "students' attempts and answers are never deleted".
