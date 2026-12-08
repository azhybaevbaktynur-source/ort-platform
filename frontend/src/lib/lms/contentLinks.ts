import { lmsFetch } from "./client";

/** Content links of a lesson course (consistency audit 2026-12 §1, UI_CONTRACT §7.2): lesson checks of at most 10
 *  questions not attached to a lesson, module reviews left in the lesson placement, videos not attached. Read-only
 *  counts; zeros for a course that is not a lesson course. `GET /courses/{c}/content-links` (course staff); the same
 *  totals are in plan-coverage and on the Admin -> Services diagnostic gate card. */
export interface ContentLinks {
  checks_unattached: number;
  reviews_in_lessons: number;
  videos_unattached: number;
}

export const getContentLinks = (courseId: string) => lmsFetch<ContentLinks>(`/courses/${courseId}/content-links`);

type T = (key: string, vars?: Record<string, string | number>) => string;

/** «N проверок не привязаны к урокам · M обзоров в разделе уроков» (+ videos when asked); only the non-zero parts,
 *  "" when there is nothing to warn about. */
export function contentLinksLine(c: ContentLinks | null | undefined, t: T, withVideos = false): string {
  if (!c) return "";
  const parts: string[] = [];
  if (c.checks_unattached > 0) parts.push(t("modules.contentLinks.checks", { count: c.checks_unattached }));
  if (c.reviews_in_lessons > 0) parts.push(t("modules.contentLinks.reviews", { count: c.reviews_in_lessons }));
  if (withVideos && c.videos_unattached > 0) parts.push(t("modules.contentLinks.videos", { count: c.videos_unattached }));
  return parts.filter(Boolean).join(" · "); // a staff key renders "" until the staff dictionary arrives
}
