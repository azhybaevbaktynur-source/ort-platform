"use client";

import React from "react";
import { renderRichText, useMathReady } from "@/components/math/MathRenderer";
import { passageLines, type PassageDisplayValue } from "@/lib/lms/passageLines";

interface PassageTextProps {
  text: string;
  className?: string;
}

/**
 * The text of a reading passage. Session A2 (UI_CONTRACT §1.6, `passageLines`): a passage with "[N] " markers is
 * always numbered from them (markers stripped); without markers `display` decides, and `numbered` counts every 5th
 * stored line only for printed-looking text. A numbered text has a dedicated left gutter with monospace numbers.
 * Phones (S11a, F8, look only): a narrower gutter below `sm`; numbering and line breaks are unchanged, `sm` and up as
 * before. Mobile 2026-12: 16 px on phones too (the player's passage lost its card padding, so the line keeps its width).
 */
export function PassageText({ text, className = "", display }: PassageTextProps & { display: PassageDisplayValue | null | undefined }) {
  useMathReady(text); // re-render when KaTeX arrives (it loads lazily)
  if (!text) return null;
  const { numbered, lines } = passageLines(text, display);

  if (!numbered) {
    return (
      <div className={`font-serif text-gray-900 leading-relaxed text-base select-text space-y-1 ${className}`}>
        {lines.map((line, idx) => (
          <div key={idx} className="min-h-[1.5rem]">
            {line.text ? (
              <span className="leading-relaxed" dangerouslySetInnerHTML={{ __html: renderRichText(line.text) }} />
            ) : (
              <span className="leading-relaxed">{" "}</span>
            )}
          </div>
        ))}
      </div>
    );
  }

  return (
    <div className={`font-serif text-gray-900 leading-relaxed text-base select-text space-y-1 ${className}`} data-numbered="true">
      {lines.map((line, idx) => (
        <div key={idx} className="relative pl-7 sm:pl-10 min-h-[1.5rem]">
          {line.n !== null && (
            <span
              className="absolute left-1 top-0 text-xs text-gray-400 font-mono text-right w-5 sm:left-2 sm:w-6 select-none pointer-events-none"
              aria-hidden="true"
              data-line-number={line.n}
            >
              {line.n}
            </span>
          )}
          {line.text ? (
            <span className="leading-relaxed" dangerouslySetInnerHTML={{ __html: renderRichText(line.text) }} />
          ) : (
            <span className="leading-relaxed">{" "}</span>
          )}
        </div>
      ))}
    </div>
  );
}

/** An ORT-style passage: line numbers every 5 lines (5, 10, 15...), or the passage's own "[N] " markers. */
export const NumberedPassage: React.FC<PassageTextProps> = (props) => <PassageText {...props} display="numbered" />;
