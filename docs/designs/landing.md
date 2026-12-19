# Landing page (whole platform: ORT, olympiads, НЦТ; students, teachers, schools)

**Status:** proposed (2026-12-18/19). Preview v6 is the current proposal; not built. Owner decisions so far:
`../rules/PRODUCT_DECISIONS.md` «Owner 2026-12-18/19 (landing)». Brand: `brand-rework.md`.

## 1. Previews (each version kept)

| Version | Link | What it tried |
|---|---|---|
| v2 | https://claude.ai/artifact/JFpmP1V41jte3Pc3H4PUXa (version 2) | vision, «Для кого» with AI people, six-screen tour, teacher + school view |
| v3 | https://claude.ai/artifact/CTHVaLnL65dopiqr6dpN1Z | headline B, no lead text, illustrated catalog covers, illustrations vs real photos switch |
| v4 | https://claude.ai/artifact/8WeCkXWBVLzDuptVAMNVrT | product mockups instead of AI people, visual steps, proverb language covers, contact block |
| v5 | https://claude.ai/artifact/RLH1rjobChyXbYPL7ERXwD | v4 + a five-step cycle: mock test → lessons → practice → Повторение → next mock (score growth to the 219 line) |
| **v6** | https://claude.ai/artifact/BmhcGZZnaHYsjoFnDwBoWo | v5 without the dotted grey mockup backgrounds (plain white); «Для кого» teacher and school cards and the teacher section show the redesigned staff screens (`assets/st_*.webp`, rendered from the staff preview `staff-ui-redesign.md` §5) |

Sources: `../screens/landing-2026-12/` (`src/tpl_v2…v6.html`, `src/build.py`, `assets/*.webp`, the generated
originals in `generated/`, built pages in `built/`). Rebuild: `python3 docs/screens/landing-2026-12/src/build.py v6
/tmp/landing-v6.html`. Always make a new `tpl_vN.html` for a new round; never edit an older one (owner 2026-12-19).

## 2. Page (v5), top to bottom

1. **Header:** crest, Что внутри · Экзамены · Учителям, RU, Войти, «Начать бесплатно».
2. **Hero:** «Готовься к экзаменам как к настоящим» (option B), no lead paragraph; buttons «Начать бесплатно» and
   «Посмотреть, что внутри»; chips ОРТ (открыт) · Олимпиады (скоро) · НЦТ (скоро); facts from production (6 172 задания,
   196 уроков ru, 198 сабак ky). Right: the snow leopard on five exam-coloured books before Ала-Тоо (the page's one
   mascot, generated in Antigravity from the approved pose), with a floating result card (178 из 245, выше 82,4 %),
   lesson squares and a streak chip.
3. **Vision:** «Хорошая подготовка к экзамену не должна зависеть от того, где ты живёшь и в какой школе учишься.»
   (draft; alternatives in the owner notes) + three goals: real exam rules; a clear path for the student; one platform
   for students, teachers, tutors and schools in ky/ru.
4. **Для кого:** Ученикам · Учителям и репетиторам · Школам и учебным центрам, each with a small product mockup in the
   brand (phone «Обзор»; course gradebook + «3 работы на проверке»; school dashboard with class averages), not AI
   pictures of people.
5. **Что внутри:** six tabs with the real screens redrawn in HTML: Уроки, Урок (a real frame of the studio's video
   «Выделение полного квадрата»), Пробный тест, Результат (60–245 scale, golden certificate 219, sections), Повторение,
   Аналитика (the full analytics of `../oneprep_design/our_new/analytics-data-1440.png`: period, 4 tiles, activity,
   topics by Математика / Язык, time by section, active hours, sessions, year calendar).
6. **Экзамены и курсы:** ЖРТ / ОРТ / Олимпиады cards and the eight subject-test cards; covers = subject tint +
   typographic specimen (x², F=ma, H₂O, ДНК, 1991) + an illustration on the right; languages carry proverbs instead
   of alphabets («Окуган озот», «Ученье — свет», «Knowledge is power»).
7. **Как идёт подготовка (v5):** five steps that repeat until the exam, each with a mini product card: 1 Пробный тест
   (score by section) → 2 Уроки по слабым темам → 3 Практика (sets by section, topic, difficulty; answer and solution
   after each question) → 4 Повторение (46 → 31 исправлено) → 5 Снова пробный тест (158 → 171 → 178 → 196 against
   the 219 golden-certificate line; example numbers).
8. **Учителям, репетиторам и школам:** teacher course with code and gradebook, work to check, school organization card;
   buttons «Подать заявку учителя» and «Подключить школу» (→ contact).
9. **Подключить школу:** phone, WhatsApp/Telegram, e-mail: placeholders until the owner gives the number.
10. **End:** «Начни с первого пробного теста», footer links. No ЦООМО line, no owner notes, no explainer text.

## 3. Assets and how they were made

- Catalog covers and the hero leopard: Antigravity CLI (`~/.gemini/bin/agy -p=...`, `image-generator` = Nano Banana),
  flat vector on white, our palette; covers keep the left 45 % empty for the specimen text and are blended into the
  tint with `mix-blend-mode: multiply`. Image generation has its own quota (not shown by `agy usage`): about 13 images
  per window, then HTTP 429; one 503 «no capacity» on 2026-12-19.
- Real photos (Pexels, free licence) were tried in v3 and rejected by the owner (2026-12-19).
- Missing: the biology cover (generation failed twice; v4 shows the DNA glyph).

## 4. Open (owner)

0. Done in v6: the dotted backgrounds are plain white; the teacher and school cards show the proposed staff screens
   (still renders of the preview: after the staff build, real app screenshots replace `st_*.webp`). The landing header
   nav is 2 px wider than a 390 px phone (since v5; fix in the real build).

1. The vision line (the draft or: «Знания, а не адрес, должны решать результат экзамена»; «Сильная подготовка к ОРТ —
   для каждого ученика Кыргызстана, из любого города и села»).
2. The contact phone number and e-mail for «Подключить школу».
3. The Free/Pro section (no prices yet; Finik is live but off).
4. v6 approval; then build: `app/[lang]/page.tsx` + `components/landing/*` (header link to /home when signed in),
   real screens rendered from the app components or kept as static images, and the same covers in the in-app catalog
   (`CourseCardCover`, `courseMarkKey`: new language marks).
