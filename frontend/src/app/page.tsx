import { DEFAULT_UI_LANGUAGE, LANG_STORAGE_KEY, UI_LANGUAGES } from "@/lib/i18n/preference";

/*
 * The language-less entry `/` (UI_CONTRACT §8.1): the only place the saved language is used. It sends the visitor to
 * `/{saved}` when the browser holds a valid saved language (written by LanguageProvider), else to `/ky`.
 * Why a tiny inline script and not a server cookie read: every page is pre-rendered and served as a static asset by
 * Cloudflare Workers, the preference already lives in localStorage on existing devices (a new cookie would be empty
 * for all of them), and this page draws nothing, so the browser leaves it before any paint (no visible flash).
 * `?go=home` (the installed app's start_url) goes to `/{saved}/home`.
 * Without JavaScript the meta refresh goes to `/ky`.
 */
const LANGS_JSON = JSON.stringify(UI_LANGUAGES);
const GO_TO_SAVED =
  `(function(){var l=${JSON.stringify(DEFAULT_UI_LANGUAGE)};` +
  `try{var s=localStorage.getItem(${JSON.stringify(LANG_STORAGE_KEY)});if(${LANGS_JSON}.indexOf(s)>=0)l=s;}catch(e){}` +
  `var q=new URLSearchParams(location.search),h=q.get("go")==="home";q.delete("go");var r=q.toString();` +
  `location.replace("/"+l+(h?"/home":"")+(r?"?"+r:"")+location.hash);})();`;

export default function RootPage() {
  return (
    <>
      <script dangerouslySetInnerHTML={{ __html: GO_TO_SAVED }} />
      <noscript>
        <meta httpEquiv="refresh" content={`0;url=/${DEFAULT_UI_LANGUAGE}`} />
      </noscript>
    </>
  );
}
