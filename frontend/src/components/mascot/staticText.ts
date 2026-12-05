"use client";

import { usePathname } from "next/navigation";
import en from "@/lib/i18n/en.json";
import ky from "@/lib/i18n/ky.json";
import ru from "@/lib/i18n/ru.json";

const DICTS = { en: en.mascot, ky: ky.mascot, ru: ru.mascot } as const;
export type StaticLang = keyof typeof DICTS;

/** The language of a path: its first segment (default ky). */
export function staticLangOf(path: string): StaticLang {
  const first = path.split("/")[1];
  return first === "ru" || first === "en" ? first : "ky";
}

/** The mascot texts of one language. */
export const staticDict = (lang: StaticLang) => DICTS[lang];

/** Error and 404 screens outside the language providers: the language comes from the first URL segment (default ky). */
export function useStaticText() {
  const lang = staticLangOf(usePathname() ?? "");
  return { lang, m: DICTS[lang] };
}
