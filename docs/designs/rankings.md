# Student ranking, student profile and school statistics

**Status:** approved with changes 2026-12-20 (§7). Nothing built. The profile questions move into the onboarding
questionnaire (`onboarding.md`).

## 1. What the owner wants

- Students compete: a ranking by mock test results, maybe also by points for work done.
- The owner (and later schools) see results by school, district, region and class, not only a student's name.
- The olympiad sheet (`ОлимпиадаОкуучулар.xlsx`, 59,777 registrations for 2026; not in the repo, it holds personal
  data) shows which fields are worth asking: region (9: 7 oblasts + Бишкек + Ош), district (57), aiyl okrug, school
  (1,868 names), class, subjects.

## 2. Today

- Users have `display_name`, `email`, `phone` and `locale` only. There is no school, region or class.
- Per-course enrollment forms exist (`enrollment_forms`), but they belong to one course and its teacher. They do not
  fit platform-wide data.
- ORT scoring gives a scaled score and a percentile from the scheme's table, which is not our own cohort.
  `exam_prep/forecast.py` already defines the **usable full mock** (`ort_main`, graded, five closed sections, not
  practice, not void) and a weighted 3/2/1 centre of the latest three within 60 days.

## 3. Proposal: two boards, one profile

**A. «Рейтинг ОРТ» (skill)**
- The score is the weighted centre of the student's latest 3 usable full mocks within 60 days; the same rule gives
  the «Прогноз».
- Only the first attempt of each mock counts: retakes stay for practice, so nobody climbs by repeating one test.
- Shown per scope: my class · my school · my district · my region · Kyrgyzstan.
- Each scope shows the top 10 and the student's own place. «Вы на 37-м месте из 412 в Джалал-Абадской области» says
  more than one long list.
- A student without a usable mock sees «Пройдите пробный тест, чтобы попасть в рейтинг» and no list.

**B. Per-test result** (on the result page of each full mock)
- «Вы лучше, чем 68 % учеников, прошедших этот тест», plus place in the school and region.
- This replaces nothing in ORT scoring: the official-style percentile from the scheme stays as it is.

**C. «Активность за неделю» (effort, optional, owner question 2)**
- Points for lessons finished, practice answers and mocks completed. It resets every Monday.
- Groups of about 30 students from the same class level (league style), so a new student can win too.
- It rewards work, not talent, and keeps 9th–10th graders coming back. It is cheap: one counter per student per
  week.

**Profile «О себе»** (one card, not a sign-up step)
- It is asked once, after sign-up, at the first moment it is useful: opening «Рейтинг» or finishing the first mock.
- It is always skippable. Without it the student is ranked only in «Кыргызстан».
- Fields:
  - Регион: a list of 9.
  - Район / город: filtered by the region (57).
  - Школа: search in the school directory, or «Моей школы нет в списке» with free text, which the admin reviews and
    merges.
  - Класс: 9 · 10 · 11 · Уже окончил(а).
- We store the **graduation year**, not the class, so the class moves up by itself every September.
- Not asked: phone, PIN, teacher's name, address. They are not needed, and holding them about minors is a risk.

**School directory**
- A `schools` table: id, name (cleaned: without «Учреждение», quotes and spacing noise), region, district, optional
  aiyl okrug.
- It is seeded once from the olympiad sheet's school, region and district columns. Those are public facts about
  institutions, not personal data.
- A school organization (`organizations.kind = school`) can link its directory entry. The school admin then sees
  the statistics of students who chose that school and agreed (§4).

**Statistics** (platform admin → Аналитика, later the school admin)
- Students, active students, mocks taken and average score.
- By region / district / school / class, with a map-like table, aggregated only.
- Groups smaller than 5 students are hidden, so nobody is identifiable.

## 4. Privacy (minors)

- On ranking lists the name is shown as «Айбек О.» with the school. The student can switch «Показывать меня в
  рейтинге» off, and then appears as «Ученик».
- Under-14 accounts are hidden by default (consent rules, `../legal/`). Test students, staff and disabled accounts are
  never ranked.
- The privacy text gets one line about the profile fields and the ranking (legal drafts v3 → v4; owner reviews).
- Deleting the account removes the profile (the anonymize registry gets the new columns).

## 5. Build outline (after approval)

1. **Migration**
   - A `schools` table and a `student_profiles` table: user_id PK, school_id or a custom name, region_code,
     district_code, graduation_year, show_in_ranking, updated_at.
   - A seed script reads a cleaned CSV of schools. The CSV is generated from the sheet outside the repo; only school,
     region and district go into the repo.
2. **Ranking snapshot**
   - A table refreshed by the existing sweep every 10 minutes, not computed per request: scope, scope_id, user_id,
     score, rank.
   - Reads are paginated; this keeps 6,000 concurrent students cheap.
3. **API**
   - `GET/PUT /me/profile`, `GET /schools?query=&region=`.
   - `GET /rankings/ort?scope=` returns the top 10 plus me.
   - `GET /admin/stats/geo`.
   - Route inventory, policies, tests.
4. **UI**
   - Student: «Рейтинг» in the exam space (next to «Аналитика»), the «О себе» card, a place line on the mock
     result.
   - Admin: the geo statistics table. All strings in en/ky/ru.
5. Use the architect agent for the snapshot refresh, privacy filters and anti-gaming rules.

## 6. Owner questions (recommendation first)

1. The ORT ranking uses the weighted latest 3 first attempts of full mocks (same as «Прогноз»). Alternatives: best
   score, or the average of all. Recommended: as proposed.
2. Add «Активность за неделю» too. Recommended: yes, but as a second step after the ORT ranking.
3. Ask «О себе» after sign-up at the first useful moment, skippable, rather than as a required sign-up step.
   Recommended: yes. A required form at sign-up loses students before they see the product.
4. Names on lists as «Имя Ф.» + school, opt-out, under-14 hidden. Recommended: yes.
5. School admins see their students' aggregated results once their school organization is linked. Recommended: yes,
   aggregates only.

## 7. Owner answers 2026-12-20

- r1: the ORT ranking is the **average of all** of a student's full mocks, first attempts only.
  - Proposal: count the mocks of the current school year (September–June), so each class starts fresh and an early
    low score does not weigh on a student for years.
- r2 accepted: the weekly activity league, after the ORT ranking.
- r3: the profile is asked **right after registration**, in the onboarding questionnaire (`onboarding.md`). Its
  answers also enrol the student in matching courses.
- r4: no official name is needed. Lists show the name the student typed, as «Имя Ф.», with an opt-out. There is no
  special under-14 rule for rankings (they are rare; the consent gate stays).
- r5 accepted: school admins see aggregates.
