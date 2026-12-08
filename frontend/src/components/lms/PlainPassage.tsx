"use client";

import React from "react";
import { useTemplateUi } from "@/lib/lms/templates";
import { PassageText } from "./NumberedPassage";
import type { PassageDisplay } from "@/lib/lms/blocks";

/** A passage without counted line numbers (general courses, design §5.3): same typography, line breaks kept. Session
 * A2: a passage with "[N] " markers is still numbered from them (the markers never show as text). */
export function PlainPassage({ text, className = "" }: { text: string; className?: string }) {
  return <PassageText text={text} className={className} display="plain" />;
}

/**
 * Numbered or plain passage. Phase 8b S3 (PHASE_8B_DESIGN 8.2): the player and result pages pass `display` from the
 * attempt state / result payload (the server resolves NULL to the course template's value, so ORT stays "numbered";
 * Session A2: a course without a template to its exam profile's); without it (builder screens, or a payload without
 * the field) the course template decides as before. Markers always win (`passageLines`).
 */
export function TemplatePassage({ text, className, display }: { text: string; className?: string; display?: PassageDisplay | null }) {
  const ui = useTemplateUi();
  return <PassageText text={text} className={className} display={display ?? ui.passageDisplay} />;
}
