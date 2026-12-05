import { notFound } from "next/navigation";

/** Admin fix round #7: an unknown `/{lang}/...` URL renders `[lang]/not-found.tsx` on the server, inside the language
 *  layout and in the URL's language, instead of the root 404 prerendered in Kyrgyz (hydration error #418). */
export default function UnknownPage(): never {
  notFound();
}
