"use client";

import React, { useEffect, useState } from "react";
import { NotFoundView } from "@/components/mascot/NotFoundView";
import { staticLangOf, type StaticLang } from "@/components/mascot/staticText";

/** Admin fix round #7: this page is prerendered once at build time (path `/_not-found`, so Kyrgyz). Reading the
 *  language from the URL during hydration rendered other text than that HTML (React #418), so the first client render
 *  keeps the prerendered language and switches to the URL's language after mount. Unknown `/{lang}/...` URLs normally
 *  reach `[lang]/[...rest]` and `[lang]/not-found.tsx` instead, rendered on the server in the right language. */
export default function RootNotFound() {
  const [lang, setLang] = useState<StaticLang>("ky");
  useEffect(() => { setLang(staticLangOf(window.location.pathname)); }, []);
  return <NotFoundView lang={lang} />;
}
