# Brand and student UI rework (logo, colour, icons, mascot, lesson reading)

**Status:** built: Phase 1 and Phase 2 (branch `brand-p1`, 2026-12-18); the landing (Phase 3) parked, not built. Decisions: `../rules/PRODUCT_DECISIONS.md` «Owner 2026-12-17/18», «Owner 2026-12-18»,
«Owner 2026-12-18, second round». Preview: https://claude.ai/artifact/GVCcMCSBtbjP68ZEyGZcfG (v4). Replaces the brand
parts of `student-khan-layout.md` §8.9–8.10 (logo B1 «Чистый», «Ледник» palette, subject circles, Khan-style content
squares).

## 1. Decisions

| Area | Decision |
|---|---|
| Font | Onest everywhere (UI, lessons, landing); replaces Inter (student shell), Noto Sans (lessons) and the system font. |
| Canvas | Pure white student page; neutrals are zinc (#fafafa subtle, #f4f4f5 hover, #e4e4e7 border, #18181b text, #71717a secondary). |
| Accent | Лазурит, bright #0369da (buttons, active tabs, links, progress); light tints only for the current item, never a page wash. |
| Logo | The owner's «Ilbirs + Spark Crest», traced to one SVG path; Onest Bold one-colour wordmark. App icon and favicon: the crest's leopard head, white on a Лазурит tile (simplified head for 16–32 px). |
| Icons | Phosphor (MIT), option B «Редакционный»: subjects as duotone glyphs on a white tile with a hairline, each subject its own ink; the lightbulb («Общее») has yellow glass, the olympiad trophy is gold. Content types are bare glyphs in their own colour. |
| Icon rule | An icon must do a job the words beside it don't: one identity tile per course card and course header, one tile per subject heading in a lesson list, part-type icons only in an opened module's part list, data marks (squares, gold star, tick, lock), the phone tab bar. No icons in meta lines, no tiles on to-do rows, a colour dot for subjects in the sidebar, no arrows after button text. |
| Mascot | The six approved poses as transparent cut-outs (images unchanged inside); only on white surfaces, at most one per screen. |
| Lessons | Onest 17/1.65 phone, 18 desktop; one rhythm on white (hairline between cards, no boxes); each callout kind its own light colour (key blue, tip yellow, trap orange, recall violet, check green), sentence-case label, no grey boxes; a label that repeats the heading above it is hidden; answer options split by line breaks get line height 2; display math sizes to the column; comparison tables full width with equal centred cells; «Показать ответ» a white button with Лазурит text. |
| Video tours | Vertical 9:16 phone videos, the studio's male TTS voice; `student-tour-videos.md`. |
| Landing | Parked until the student screens are done; the headline «Готовься к ОРТ по темам, а не наугад» is rejected. |

## 2. Phases

1. **Phase 1 (tokens and assets):** Onest (`lib/fonts.ts`, `<html>`), tokens (`tailwind.config.ts`: `brand` = bright
   Лазурит, `slate` = zinc, `page` white, subject inks, squares, heatmap; `globals.css` variables), crest `Logo.tsx`,
   `public/icons/*` (`icon.svg`, `favicon.svg`, PNGs from `scripts/pwa_icons.mjs`), one-colour wordmark,
   `@phosphor-icons/react` in `SubjectBadge` / `ContentTypeIcon` / `CourseMark`, mascot cut-outs in `public/mascot/`,
   lesson CSS (`.page-body`) and the repeated-label rule (`SafeHtml`).
2. **Phase 2 (screens):** the preview v4 «Уроки» and «Обзор» layouts with the icon rule (no grey sidebar box or
   repeated course title, colour dots in the sidebar, continue card and to-do row without tiles, «Все тесты» as a
   quiet row, course card with one tile, no arrows on buttons), the mascot-on-white check on every screen that shows it,
   the remaining lucide icons in student screens moved to Phosphor.
3. **Phase 3 (landing):** after Phase 2, with a new headline.

## 3. Results

- **Phase 1** (2026-12-18): as §2.1. e2e lesson-grid, lesson-course, student-home, student-shell, mascot, pwa green.
- **Phase 2** (2026-12-18): «Уроки»: the course menu on the page with a hairline (no card, no repeated title or
  counts), subject colour dots, no course-order numbers, current module tinted; module rows without «Модуль N», the
  «Далее» module with a 3 px Лазурит edge, parts in words; three-item legend; Лазурит squares; the exam header tile
  is the course mark; the phone tab bar in Phosphor (duotone when current). «Обзор»: white continue card (Лазурит
  button, no arrow), to-do rows without icons, open tests of one exam as one row + «Все тесты · N» (new key
  `home.hub.allTests`), course card with one identity tile, no arrows on buttons. Top bar: light avatar. Sign-in:
  the mascot stands on white snow, mountains in Лазурит.
- UX check 375 / 1440 / 1920 ru on the built frontend (e2e screenshots): no sideways scroll; e2e lesson-grid,
  lesson-inline-check, lesson-course, exam-space, exam-hub, lessons, lesson-plan, module-topics, catalog-listing,
  ort-subject, student-ia-screens, student-home, student-shell, auth-screens, mascot, pwa green. Tests updated to the
  approved design: the legend (three items), the continue card (Лазурит button on white), the hub exam card (one mark
  instead of five part tiles).
- Not done (Phase 2b): the remaining lucide icons inside student pages (account menu, materials, players) move to
  Phosphor; arrows after link text («Весь каталог →»).
