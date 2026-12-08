"use client";

// Session A3 (docs/rules/UI_CONTRACT.md §1): the one place the player reads what to show. The server sends `player`
// on the attempt state (`attempts/player.py`); the shell never checks a placement or a preset itself. A state
// without it (an older server during a deploy) gets the test or practice chrome it had before.
import { useEffect, useMemo, useState } from "react";
import type { AttemptState, PlayerSettings } from "@/lib/lms/attemptTypes";
import { getDiagnostic, type DiagnosticBlockOut } from "@/lib/lms/plan";

export function playerSettingsOf(state: AttemptState | null): PlayerSettings {
  if (state?.player) return state.player;
  const practice = !!state?.is_practice;
  return {
    mode: practice ? "practice" : "test",
    timer: state?.deadline_at || state?.sections.some((s) => s.deadline_at) ? "deadline" : "none",
    navigation: state?.navigation ?? "free",
    display: state?.display_mode ?? "one_per_page",
    header: "section",
    flag: true,
    question_map: true,
    review_page: true,
    feedback: practice ? "on_check" : "none",
    end: "result",
    hotkeys: true,
  };
}

export function usePlayerSettings(state: AttemptState | null): PlayerSettings {
  return useMemo(() => playerSettingsOf(state), [state]);
}

/** Where a diagnostic block sits in the set (`GET /plan/diagnostic`): «Блок n из N · <part>» and what comes next. */
export interface BlockContext {
  blockNo: number;
  blocksTotal: number;
  part: string;
  /** the block «Продолжить» opens (null after the last one) */
  next: DiagnosticBlockOut | null;
  /** blocks left after this one, and their minutes */
  remainingAfter: number;
  remainingMinutesAfter: number;
}

/** The block context of `attemptId` for a `header: "block"` attempt (null while loading, on error, or otherwise). */
export function useBlockContext(courseId: string, attemptId: string, enabled: boolean): BlockContext | null {
  const [ctx, setCtx] = useState<BlockContext | null>(null);
  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    getDiagnostic(courseId)
      .then((set) => {
        if (!alive) return;
        const i = set.blocks.findIndex((b) => b.attempt_id === attemptId);
        if (i < 0) return;
        const cur = set.blocks[i];
        const later = set.blocks.filter((b, j) => j !== i && b.status !== "done");
        setCtx({
          blockNo: cur.block_no,
          blocksTotal: set.blocks.length,
          part: cur.part,
          next: set.blocks.slice(i + 1).find((b) => b.status !== "done") ?? later[0] ?? null,
          remainingAfter: later.length,
          remainingMinutesAfter: later.reduce((sum, b) => sum + (b.minutes ?? 0), 0),
        });
      })
      .catch(() => { /* the header falls back to «Диагностика» */ });
    return () => { alive = false; };
  }, [courseId, attemptId, enabled]);
  return ctx;
}
