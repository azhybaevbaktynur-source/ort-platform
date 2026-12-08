/**
 * The saved UI language (UI_CONTRACT §8.1). The URL language always wins: `LanguageProvider` writes the URL's
 * language here on every page, and a switch writes the chosen one. The saved value is read only at the
 * language-less entry `/` (app/page.tsx), which sends the visitor to `/{saved}`, else `/ky`.
 * Plain module (no "use client"), so the server-rendered root page can read the key as well.
 */
export const LANG_STORAGE_KEY = "ort_preferred_language";
export const UI_LANGUAGES = ["ky", "ru", "en"] as const;
export const DEFAULT_UI_LANGUAGE = "ky";

/** Stores `lang` as the preference; storage can be missing or blocked (private mode), then nothing is kept. */
export function saveLanguagePreference(lang: string): void {
  try {
    if (localStorage.getItem(LANG_STORAGE_KEY) !== lang) localStorage.setItem(LANG_STORAGE_KEY, lang);
  } catch {
    /* storage unavailable */
  }
}
