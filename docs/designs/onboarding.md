# Onboarding questionnaire after registration

**Status:** proposed 2026-12-20. Owner r3 (2026-12-20): ask the profile questions right after registration and
enrol the student in matching courses. Audit by an agent on the same day (§1). Owner questions in §4.

## 1. Today (audit 2026-12-20, production counts)

**E-mail sign-up**: 3 screens and 1 tap before the student is inside a course.
1. `/register`: name, e-mail, password, age band, policies.
2. The code screen.
3. The catalog with a welcome line (`/courses/catalog?welcome=1`), where «Записаться» takes the student into the
   course. The diagnostic `/start` follows only for the one allowlisted user.

**Google sign-up**: Google's screen, then the profile step, then the same catalog.

**Gap found:** e-mail sign-up never sets `users.locale`; Google sign-up does. On production 11 of 14 students have
none.

**Earlier decisions this touches** (owner questions, rule 11):
- student-ia v3: the catalog is the only way to add a course; the «choose» step and `POST /catalog/choose` were
  removed in S10.
- 3c D2: no enrolment without a tap. This is kept through the final button.

**Production, 2026-12-20**
- The main ORT courses are open: ru `f2a2186b` and ky `faf4c969`.
- `ort_subject` courses: 5 published in Russian, 0 in Kyrgyz. No НЦТ courses.
- 14 students.

## 2. Proposal: «Давайте познакомимся», `/{lang}/welcome`

- It runs after the account exists, instead of the welcome-line catalog.
- These go elsewhere first, unchanged: invitation and code links (`?redirect=`), under 14 → `/privacy`, parents.
- It never shows for teachers, test students or parents.
- One question per screen, with a progress line and «Назад». One `POST` at the end saves everything.

| # | Question | Options | Drives | Skip |
|---|---|---|---|---|
| 1 | К чему готовитесь? | One card per exam family with listed courses (today «ОРТ»), «Пока просто смотрю» | which family | «просто смотрю» → catalog, no enrolment |
| 2 | На каком языке будете сдавать ОРТ? | Кыргыз тилинде · На русском (preselected from the URL language; none in en) | main course ky/ru: the **test** language, the interface language is not changed | required for ORT |
| 3 | Какие предметные тесты будете сдавать? | Published subject courses in that language | enrol in each | skippable; hidden when none exist (ky today) |
| 4 | Класс, then регион → район → школа | 9 · 10 · 11 · Уже окончил(а); 9 regions, 57 districts, school search or own text | `student_profiles` (graduation year, region, district, school) | each part skippable |
| 5 | Сколько баллов хотите набрать? (optional) | 110 · 140 · 170 · 200+ · Пока не знаю | the existing `exam_goals` | «Пока не знаю» |

**After the questions**
- The final button «Начать подготовку» enrols the student, server-side, in each chosen course that is open, listed
  and published.
- A course that cannot be joined is shown as «Курс X сейчас недоступен». The admin services panel warns when a main
  course cannot be joined.
- Then the student goes to the main course, where the existing diagnostic offer takes over.
- Not asked here: exam date and hours, which stay in the study plan (UI contract §6); phone, ПИН, date of birth,
  address.

**Existing students, and those who joined by invitation or code**
- They see one dismissible card «Расскажите о себе — 1 минута» on `/home`.
- Steps they don't need are skipped: an already-enrolled student is not asked steps 1–3.

**Data**
- The `schools` and `student_profiles` tables of `rankings.md`. `student_profiles` adds `exam_language`,
  `onboarding_completed_at` and `onboarding_skipped_at`.
- `POST /auth/register` sets `users.locale`.
- The enrolment source `onboarding`. The rate limit counts the onboarding as one join.
- Bootstrap gets `onboarding_due`. Privacy registry entries are added.

**API**
- `GET/POST /me/onboarding`, `GET/PUT /me/profile`, and `GET /schools` (search, paginated).
- All are in the route inventory, with tests.

**UI contract**
- §8.1: the test language is separate from the interface language.
- §5: no helper paragraphs; empty steps are hidden.
- §3.1: display titles only.
- §6: one place per fact.
- §7: production counts, a staff warning when a course is missing, and a production journey at 375 and 1440.

## 3. Risks

- **A long form before the student sees anything useful.** Mitigation: 4–5 taps, a skip on every step except the
  ORT language, and a completion counter. Drop step 5 if completion falls below 70 %.
- **The wrong ORT language.** It is asked explicitly; the other language stays one tap away in the catalog.
- **Minors' privacy.** School, class and name together identify a child. So: no phone, no ПИН; statistics hide
  groups smaller than 5; one line added to the privacy text.

## 4. Owner questions (recommendation first)

1. With the interface in English, preselect no ORT language, so the student must choose. Recommended.
2. Invited and code students skip the questionnaire at sign-up and get the «О себе» card on `/home` later.
   Recommended.
3. The 14 existing students are asked once through a card on `/home`, not a blocking screen. Recommended.
4. Keep the goal-score step as optional step 5. Recommended.
5. Exam date and hours stay in the study plan, not here. Recommended.
6. «Пока просто смотрю» enrols nothing and opens the catalog. Never enrol both ORT languages. Recommended.
7. Kyrgyz subject courses do not exist yet. Don't record wished-for subjects now; add «уведомить» later.
   Recommended.
8. Retire the catalog's welcome line (`?welcome=1`). Recommended.
