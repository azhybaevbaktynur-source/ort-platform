// G2 (docs/phases/COURSE_GENERALITY_AUDIT.md §4.3–4.5): the topics of an exam profile. Staff of a course that
// resolves to the profile read them (`GET /taxonomy/{profile}/topics`, paginated); platform admins write them over
// `/admin/taxonomy/{profile}/topics` (the content studio imports the approved list there). A teacher course has no
// profile and no topics.
import { useEffect, useState } from "react";
import { lmsFetch } from "./client";
import type { LocalizedText } from "./types";

export interface TopicOut {
  id: string;
  profile_key: string;
  part_key: string;
  key: string;
  title: LocalizedText;
  aliases: string[];
  position: number;
  archived_at: string | null;
}

interface TopicPage {
  items: TopicOut[];
  next_cursor: string | null;
}

/** The server's cap (422 `topic_invalid` above it). */
export const TOPICS_PER_MODULE_MAX = 10;
const PAGE = 100;
const MAX_PAGES = 5; // 300 topics per profile at most

/** Every live topic of a profile, in list order (all pages). */
export async function listAllTopics(profileKey: string, signal?: AbortSignal): Promise<TopicOut[]> {
  const out: TopicOut[] = [];
  let cursor: string | null = null;
  for (let i = 0; i < MAX_PAGES; i += 1) {
    const params: Record<string, string> = { limit: String(PAGE) };
    if (cursor) params.cursor = cursor;
    const page: TopicPage = await lmsFetch<TopicPage>(`/taxonomy/${encodeURIComponent(profileKey)}/topics`, { params, signal });
    out.push(...page.items);
    cursor = page.next_cursor;
    if (!cursor) break;
  }
  return out;
}

export type TopicsState = { status: "idle" | "loading" | "ready" | "error"; topics: TopicOut[] };

/** The profile's topics for a staff dialog; `profileKey` null (a teacher course): nothing is loaded. */
export function useProfileTopics(profileKey: string | null | undefined): TopicsState {
  const [state, setState] = useState<TopicsState>({ status: profileKey ? "loading" : "idle", topics: [] });
  useEffect(() => {
    if (!profileKey) {
      setState({ status: "idle", topics: [] });
      return undefined;
    }
    const ctrl = new AbortController();
    setState({ status: "loading", topics: [] });
    listAllTopics(profileKey, ctrl.signal)
      .then((topics) => setState({ status: "ready", topics }))
      .catch(() => { if (!ctrl.signal.aborted) setState({ status: "error", topics: [] }); });
    return () => ctrl.abort();
  }, [profileKey]);
  return state;
}
