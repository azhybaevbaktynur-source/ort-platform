"use client";

// Session A2 (UI_CONTRACT §1.6): the one passage of every question screen: its title, its image and the text (line
// numbers from `TemplatePassage`). The player's pane, the inline check's scroll box, the review's folded passage and
// the staff preview all draw it here; only the frame around it differs.
import React from "react";
import { TemplatePassage } from "@/components/lms/PlainPassage";
import type { StudentPassage } from "@/lib/lms/attemptTypes";
import type { PassageDisplay } from "@/lib/lms/blocks";

export function PassageView({ passage, display, title = true, compact = false }: {
  passage: Pick<StudentPassage, "title" | "body" | "image_url">;
  /** the server-resolved `passage_display`; absent = the course template */
  display?: PassageDisplay | null;
  /** false: the frame shows the title itself (the review's folded summary) */
  title?: boolean;
  /** true: inside a small scroll box (inline check): a shorter image so the text starts in view */
  compact?: boolean;
}) {
  return (
    <>
      {title && passage.title ? <h2 className="mb-3 text-base font-bold text-slate-900">{passage.title}</h2> : null}
      {passage.image_url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={passage.image_url} alt="" className={`mb-3 w-auto max-w-full rounded-lg ${compact ? "max-h-32 sm:max-h-40" : "max-h-72"}`} />
      ) : null}
      <TemplatePassage text={passage.body} display={display} />
    </>
  );
}
