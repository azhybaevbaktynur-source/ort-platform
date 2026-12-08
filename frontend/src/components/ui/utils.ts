import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

/* The semantic type scale and spacing tokens of `tailwind.config.ts` (docs/rules/MOBILE_REVIEW_2026-12.md §3): without this,
   tailwind-merge reads `text-title` as a text colour and drops it next to `text-slate-900`, and `p-card` would not
   give way to a later `p-0`. */
const twMerge = extendTailwindMerge({
  extend: {
    classGroups: { "font-size": [{ text: ["display", "title", "heading", "body", "ui", "meta"] }] },
    theme: { spacing: ["page", "section", "card"] },
  },
});

/** Merge class names; later Tailwind classes win over earlier ones. */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

/** The one visible focus ring used by every interactive element (keyboard focus only). */
export const focusRing =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-600 focus-visible:ring-offset-2";

/** Shared look of text fields (Input, Textarea, Select). 16 px text on phones avoids iOS zoom. */
export const fieldBase =
  "block w-full rounded-xl border bg-white px-3 text-base leading-6 text-slate-900 placeholder:text-slate-500 " +
  "focus:outline-none focus:ring-2 focus:ring-brand-600/30 focus:border-brand-600 " +
  "disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-600 sm:text-sm sm:leading-6";

export function fieldBorder(invalid: boolean): string {
  return invalid ? "border-danger-600" : "border-slate-300";
}
