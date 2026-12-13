// Teacher outline 2026-12-13 (owner, PRODUCT_DECISIONS «Owner 2026-12-13»): one row per lesson in the teacher outline.
// A page item that is not itself attached owns the videos and checks whose `lesson_item_id` points at it; the row is
// the page with its parts (the same unit the student row shows). Items attached to something that is not a visible
// owner page keep their own row, as the student payload does (`_attach_lessons`). Frontend grouping only: the parts
// keep their own module items, and the server moves them with their page (`move_item`).
import type { ItemStaffOut } from "@/lib/lms/modulesTypes";
import { itemLesson } from "@/lib/lms/stages";

export interface OutlineRow {
  item: ItemStaffOut;
  /** The attached video and check (in module order); empty for every row that is not a lesson page. */
  parts: ItemStaffOut[];
}

/** A page item that can own a lesson (a page, not attached itself): its row opens the lesson editor. */
export function isLessonPage(item: ItemStaffOut): boolean {
  return item.kind === "page" && !itemLesson(item).lesson_item_id;
}

/** `items` sorted by position -> one row per lesson page (with its parts) and per other item. */
export function lessonRows(items: ItemStaffOut[]): OutlineRow[] {
  const owners = new Set(items.filter(isLessonPage).map((x) => x.id));
  const parts = new Map<string, ItemStaffOut[]>();
  const attached = (x: ItemStaffOut) => {
    const owner = itemLesson(x).lesson_item_id;
    return owner && owners.has(owner) && (x.kind === "video" || x.kind === "assignment") ? owner : null;
  };
  for (const x of items) {
    const owner = attached(x);
    if (owner) parts.set(owner, [...(parts.get(owner) ?? []), x]);
  }
  return items.filter((x) => !attached(x)).map((x) => ({ item: x, parts: parts.get(x.id) ?? [] }));
}

/** The module items of `rows` in row order (a lesson's parts right after its page). */
export function flatItems(rows: OutlineRow[]): ItemStaffOut[] {
  return rows.flatMap((r) => [r.item, ...r.parts]);
}

/** Items before row `index` (its 0-based position among the module items). */
export function flatIndex(rows: OutlineRow[], index: number): number {
  return rows.slice(0, index).reduce((n, r) => n + 1 + r.parts.length, 0);
}

export const lessonVideo = (row: OutlineRow) => row.parts.find((p) => p.kind === "video") ?? null;
export const lessonCheck = (row: OutlineRow) => row.parts.find((p) => p.kind === "assignment") ?? null;
