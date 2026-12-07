// G0 (docs/phases/COURSE_GENERALITY_AUDIT.md §4.5, §7.1): the one label of a question / assessment section key.
// A known key (the ORT sections) reads its `sections.<key>` translation; any other key is a name the teacher wrote
// («Органика») and shows as written, never as a raw `sections.Органика`. Dependency-free, so `sectionLabel.check.ts`
// runs under node: `cd frontend && npx tsx src/lib/i18n/sectionLabel.check.ts`.

type Translate = (keyPath: string, params?: Record<string, string | number>) => string;

/** `t("sections.<key>")` when that key exists, else the key itself ("" for no key). `t` returns the key path for a
 * missing key (and "" while a staff dictionary loads): both fall back to the key. */
export function sectionLabel(t: Translate, key: string | null | undefined): string {
  if (!key) return "";
  const path = `sections.${key}`;
  const label = t(path);
  return label && label !== path ? label : key;
}
