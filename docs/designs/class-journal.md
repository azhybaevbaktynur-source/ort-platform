# Class journal (teacher «Оценки» → «Журнал»)

**Status:** approved with changes 2026-12-20 (§6). Shown in staff preview v2. Build in R7 (`staff-ui-redesign.md` §6).
Owner, 2026-12-20: «Оценки» should return to the vision, an LMS with a class journal where teachers see their
students' progress and give marks, checked against e-Kundoluk.

## 1. Research (2026-12-20, sources in the agent report, summarised)

**e-Kundoluk**
- It is the state system АИС «Күндөлүк» of the Ministry of Education, built by ОсОО «Улут Софт» on a World Bank
  contract.
- It has been in all state schools since November 2024 and in Bishkek since September 2025: over 400k students and
  about 100k teachers.
- It covers the journal, the diary, the student's personal file and the official reports. Student lists are keyed by
  ПИН, and lesson topics come preloaded from the plan.
- In 2026 the 11th graders registered for ORT through it, so it exchanges data with ЦООМО.
- **No public API, no partner programme, no «войти через e-Kundoluk».** Its only exchange is between state bodies
  through Түндүк.
- The private «Kundoluk» (EDUGATE) and others (ЭлМектеп, Edupage) also exist, and schools may choose their system.

**The official journal**
- Subject teachers keep the class journal by quarters (четверти).
- An electronic journal is **printed at the end of each quarter** and kept by the school (order №1097/1, 2020/2022).
- Columns are lessons: date, topic, homework. Cells hold a mark 2–5 or «н» (absent).
- Each student gets a quarter mark and a year mark.
- The 12-year standard (2025) moves grades 7–12 to criteria-based assessment, but the 5-point mark is kept for now.

**Elsewhere**
- Google Classroom and Canvas: students × assignments, grading periods, weighted categories; attendance as a separate
  tool.
- National diaries (Дневник.ру, Kundelik.kz) are closed and integrate only through bilateral deals.

**Law**
- Since 5 February 2026 personal data falls under the **Digital Code** (Law №178). It replaced the 2008 law.
- Fines go up to 140,000 soms for violations involving children's data.
- Check the registry of personal-data holders, and cross-border hosting (Neon Frankfurt, R2), with a lawyer before
  schools keep journals here.

**Decision proposal:** no integration now. **Mirror the official format and export it** (quarter PDF to print, XLSX),
so a teacher can copy marks into e-Kundoluk. Revisit a bilateral deal (roster by ПИН) when schools ask.

## 2. Today

- «Оценки» is a Canvas-style gradebook: students × published assignments and quizzes, with points, grading schemes as
  data, a course total, manual release, a nine-entry legend, and a page that is 582 px wide at 375 (T4).
- It shows test and assignment results only. Lessons read, practice, mock trend and attendance are on other pages or
  missing.

## 3. Proposal: «Журнал» with three views

**«Работы»** (the current gradebook, cleaned)
- Students × tests and assignments.
- The cell shows the mark in the course's scheme. A 5-point scheme «2–5» is added as a system scheme, so a teacher can
  show 87 % as «5».
- The legend sits behind «Обозначения». The table scrolls in its own box with a sticky name column.
- Quarters: a period filter (Google Classroom style). The periods are set once per course: «Четверти 2026–27» preset
  with the official dates, editable.

**«Уроки»** (for teachers who teach a real class; can be switched off per course)
- A column per lesson date: date, topic (picked from the course's modules or typed), homework (optional).
- The cell holds a mark 2–5, «н» (absent) or blank.
- Entry is fast: click a cell and type 2–5 or н, arrows move between cells, and the cell saves itself.
- At 375 the view shows one lesson at a time: a list of students with mark buttons.
- Quarter mark: suggested from the average of the quarter's marks and work (rule shown in a tooltip), and confirmed by
  the teacher.

**«Прогресс»**
- One row per student: lessons done / total, last active, practice answers this week, the latest mock score and the
  «Прогноз».
- Students who need attention come first: no activity for 7 days, or a falling score.
- A click opens the student's page, which exists today («Ученики» → person).

**Export**
- «Скачать журнал за четверть»: a PDF in the official layout to print and sign, and XLSX.

**Students and parents**
- The student sees their own marks and attendance in the course («Оценки» tab, already there for work).
- Parents through the existing guardian accounts (Phase 11), read-only.

## 4. Data (outline, architect agent before building)

- `journal_periods`: course_id, name, starts_on, ends_on.
- `journal_lessons`: course_id, date, topic, homework, module_item_id nullable.
- `journal_marks`: lesson_id, enrollment_id, value (2–5 | 'н' | 'н/у'), comment.
  - It is append-only like grade events, through a `journal_mark_events` table, with the latest value cached.
  - Unique per lesson and enrollment.
- `journal_period_marks`: period_id, enrollment_id, value, confirmed_by, confirmed_at.
- All of it is paginated by students (the gradebook's existing roster page), scoped to course staff on the server,
  covered by the privacy registry, and listed in the route inventory with tests.

## 5. Owner questions (recommendation first)

1. No e-Kundoluk integration now. Mirror its format and give the quarter PDF + XLSX export. Recommended.
2. Three views «Работы · Уроки · Прогресс» under one «Журнал», with «Уроки» switchable per course (off for online
   ORT courses). Recommended.
3. Add the 2–5 scheme as a system grading scheme and the quarter periods with official dates. Recommended.
4. Attendance (н / н/у) in «Уроки» only, not counted in the course total. Recommended.
5. Before schools use the journal: a lawyer checks the Digital Code points (registry, hosting abroad). Recommended;
   this is the owner's step.

## 6. Owner answers 2026-12-20

- j1–j3 accepted: no e-Kundoluk integration, mirror plus export; «Журнал» = Работы · Уроки · Прогресс; a 2–5 scheme
  and quarters.
- **j4: no attendance.** BilimSpace is online, so take only what fits us. The «Уроки» view therefore follows the
  **course's own lessons** (module items), not calendar dates:
  - each column is a lesson of the course;
  - the cell shows whether the student finished it (✓) and an optional teacher mark 2–5;
  - no «н», no typed topic or homework (the lesson is the topic, assignments are the homework).
  - Teachers of a live class can still add a dated column «Урок в классе» for a mark. Recommended for preview v2.
- j5: the lawyer check is skipped for now (owner decision; the risk is noted in §1).
