import type { Config } from "tailwindcss";
import colors from "tailwindcss/colors";

/*
 * Design tokens (Phase 6b S5a, docs/rules/UX_GUIDELINES.md §5, 2026-10-25_PHASE_6_DESIGN.md §8.3).
 * - brand-*: primary actions and links: «Ледник, ярче» since student redesign slice 2 (CSS variables in
 *   styles/globals.css; docs/designs/student-khan-layout.md §8.10). Tailwind blue before.
 * - slate: text and borders (Tailwind slate + the two extra dark shades used before).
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
          850: "#152033",
          950: "#0b1120",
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
        // --- Student redesign slice 2 (docs/designs/student-khan-layout.md §8.10, mockup `[data-pal="glacier"]`) ---
        // the student page tint and the «Продолжить» card's gradient (white text >= 4.7:1)
        page: "#f3fcff",
        continue: { from: "#13559b", to: "#0079bd" },
        // subject circles (`SubjectBadge`): the fill; the glyph is white on cmp/ops/lang/sci/neutral and `subject-ink`
        // on ana/read/gram (white would be under 3:1 there)
        subject: {
          cmp: "#009de2", // Математика: сравнение (Macaw, darkened for a white glyph 3:1)
          ops: "#2b70c9", // Математика: задачи (Humpback)
          ana: "#ce82ff", // Аналогии (Beetle)
          read: "#ffc800", // Чтение (Bee)
          gram: "#ff9600", // Грамматика (Fox)
          lang: "#5b5bd6", // future: язык
          sci: "#0b6aa8", // future: наука
          neutral: "#5a6c79", // lessons without a subject (ORT «Общее»), unknown icon names
          ink: "#1b2a3a",
        },
        // states: done = «Ледник» teal (white 4.6:1), locked = grey outline
        state: { done: "#008388", lock: "#7b8794" },
        // redesign S4 (§2.3, mockup `.sq`): the lesson squares of the course grid; done = brand-500, check 85%+ = the
        // deep teal (with a tick), closed = light grey (with a lock), the module review star = gold (3.6:1 on white)
        square: { line: "#9dbfcf", started: "#85cff3", high: "#005b8b", lock: "#e6edf3", gold: "#b07a00" },
        // activity heatmap levels (0, 1-4, 5-14, 15-29, 30+ answers a day)
        heat: { 0: "#eef2f7", 1: "#c7d7fb", 2: "#8fb0f6", 3: "#4f82ee", 4: "#1d4ed8" },
      },
      // Student UI U1: the student shell defines `--font-inter` (next/font, lib/fonts.ts) and sets `font-sans` again;
      // everywhere else the variable is unset and `font-sans` resolves to exactly the system stack used before.
      // `font-system` is the system stack alone.
      fontFamily: {
        sans: ["var(--font-inter, system-ui)", ...SYSTEM_STACK.slice(1)],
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
