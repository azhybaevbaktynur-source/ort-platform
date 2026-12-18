import type { Config } from "tailwindcss";
import colors from "tailwindcss/colors";

/*
 * Design tokens (Phase 6b S5a, docs/rules/UX_GUIDELINES.md §5, 2026-10-25_PHASE_6_DESIGN.md §8.3).
 * - brand-*: primary actions, active tabs, links and progress: «Лазурит, яркий» #0369da since the brand rework
 *   (owner 2026-12-18; CSS variables in styles/globals.css). «Ледник» before, Tailwind blue before that.
 * - slate: text and borders. Since the brand rework the `slate` names carry Tailwind's **zinc** (true neutral greys,
 *   no blue: owner 2026-12-18), so every existing `slate-*` class turned neutral at once.
 * - success / warning / danger: full scales for states. Text on white uses the 700 shade
 *   (contrast >= 4.5:1); filled buttons use the 600 shade with white text.
 * - gold: achievements only (for example the ORT golden certificate).
 * Spacing is the Tailwind default 4 px scale. One font family (`font-sans`).
 *
 * Student UI U1 (docs/archive/2026-11-13_STUDENT_UI_DESIGN.md §1): navy, tag, acc, heat and chart colours, the `control` and
 * `card` radii, and Inter for the student shell only (see `fontFamily`). The same values are CSS variables on
 * `:root` in styles/globals.css.
 */

/** The system font stack every frame used before Student UI U1 (the teacher and admin frames still do). */
const SYSTEM_STACK = [
  "system-ui",
  "-apple-system",
  "BlinkMacSystemFont",
  '"Segoe UI"',
  "Roboto",
  "Oxygen",
  "Ubuntu",
  "Cantarell",
  '"Open Sans"',
  '"Helvetica Neue"',
  "sans-serif",
];

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        // `brand` reads CSS variables (space-separated RGB channels, so opacity modifiers keep working): `:root` in
        // styles/globals.css holds the «Ледник» brand blue for every frame (student redesign slice 2).
        brand: Object.fromEntries(
          [50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950].map((k) => [k, `rgb(var(--brand-${k}) / <alpha-value>)`]),
        ),
        slate: {
          ...colors.zinc,
          850: "#1f1f23",
          950: "#09090b",
        },
        success: { ...colors.emerald },
        warning: { ...colors.amber },
        danger: { ...colors.red },
        gold: {
          50: colors.amber[50],
          100: colors.amber[100],
          200: colors.amber[200],
          300: colors.amber[300],
          400: "#fbbf24",
          500: "#f59e0b",
          600: "#d97706",
          700: colors.amber[700],
          800: colors.amber[800],
          900: colors.amber[900],
        },
        // --- Student UI U1 ---
        // the student sidebar, the phone top bar's brand mark and the "More" sheet header
        // (Student UI colour: CSS variables like `brand`; `.student-theme` turns them into the owner's teal)
        navy: { 800: "rgb(var(--navy-800) / <alpha-value>)", 900: "rgb(var(--navy-900) / <alpha-value>)" },
        // accuracy bands (< 60 %, 60-84 %, >= 85 %): fill `bg-acc-<band>`, text `text-acc-<band>-text`
        acc: {
          low: { DEFAULT: "#f43f5e", text: "#be123c" },
          mid: { DEFAULT: "#f59e0b", text: "#b45309" },
          high: { DEFAULT: "#10b981", text: "#047857" },
        },
        // --- Student redesign slice 2, brand rework Phase 1 (owner 2026-12-18): the student page is pure white ---
        // the «Продолжить» card's gradient (white text >= 4.7:1) stays until Phase 2 replaces that card
        page: "#ffffff",
        continue: { from: "#13559b", to: "#0079bd" },
        // subject inks (`SubjectBadge`, icon option B «Редакционный», owner 2026-12-18): the glyph colour on a white
        // tile with a hairline (OKLCH L .52–.62, >= 3.7:1 on white); `bulb` is the lightbulb's yellow glass
        subject: {
          cmp: "#077fa8", // Математика 1: сравнение
          ops: "#315fcf", // Математика 2
          ana: "#7c44c3", // Аналогии
          read: "#067d51", // Чтение
          gram: "#c85d02", // Грамматика
          lang: "#5b4fd0", // языки
          sci: "#05837e", // естественные науки
          neutral: "#a86b00", // lessons without a subject (ORT «Общее»): the lightbulb, amber ink + yellow glass
          bulb: "#fcc419",
          ink: "#18181b",
        },
        // states: done = success green (white 5.3:1), locked = grey outline
        state: { done: "#0a7d3e", lock: "#71717a" },
        // the lesson squares of the course grid: done = brand-600, started = brand-200, check 85%+ = brand-800 (with a
        // tick), closed = zinc-100 (with a lock), the module review star = bright gold (always with a label)
        square: { line: "#d4d4d8", started: "#c9defe", high: "#0a4aa0", lock: "#f4f4f5", gold: "#f2a900" },
        // activity heatmap levels (0, 1-4, 5-14, 15-29, 30+ answers a day), on the Лазурит ramp
        heat: { 0: "#f4f4f5", 1: "#c9defe", 2: "#9fc7fe", 3: "#5a9fff", 4: "#0369da" },
      },
      // Brand rework Phase 1: Onest everywhere; <html> defines `--font-onest` (next/font, lib/fonts.ts).
      // `font-system` is the system stack alone.
      fontFamily: {
        sans: ["var(--font-onest, system-ui)", ...SYSTEM_STACK.slice(1)],
        system: SYSTEM_STACK,
      },
      // Mobile type scale and spacing (docs/rules/MOBILE_REVIEW_2026-12.md §3): semantic names that read CSS variables
      // from styles/globals.css, phone values below 640 px and desktop values from 640 px. Use these for new screens
      // instead of raw `text-2xl`/`p-6`, so every screen gets the phone sizes automatically.
      //   display  hero titles (landing)      28/34 phone, 36/40 desktop
      //   title    the page h1                22/28 phone, 24/32 desktop
      //   heading  section h2 / card title    18/24 phone, 18/28 desktop
      //   body     reading text, inputs       16/24 everywhere (inputs never below 16 px on phones: no iOS zoom)
      //   ui       buttons, tabs, list rows   15/20 phone, 14/20 desktop
      //   meta     meta lines, captions       13/18 everywhere
      fontSize: {
        display: ["var(--fs-display)", { lineHeight: "var(--lh-display)", letterSpacing: "-0.01em" }],
        title: ["var(--fs-title)", { lineHeight: "var(--lh-title)" }],
        heading: ["var(--fs-heading)", { lineHeight: "var(--lh-heading)" }],
        body: ["1rem", { lineHeight: "1.5rem" }],
        ui: ["var(--fs-ui)", { lineHeight: "1.25rem" }],
        meta: ["0.8125rem", { lineHeight: "1.125rem" }],
      },
      //   page     page side gutter           16 phone, 24 desktop
      //   section  gap between page sections  16 phone, 24 desktop
      //   card     card inner padding         16 phone, 24 desktop (one card level on phones: no card in a card)
      spacing: {
        page: "var(--sp-page)",
        section: "var(--sp-section)",
        card: "var(--sp-card)",
      },
      // Student UI U1: controls (buttons, inputs, sidebar pills) and cards
      borderRadius: {
        control: "12px",
        card: "16px",
      },
    },
  },
  plugins: [],
};
export default config;
