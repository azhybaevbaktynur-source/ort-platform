"use client";

import React, { useEffect, useMemo, useSyncExternalStore } from "react";
import "katex/dist/katex.min.css";

/*
 * Mobile review P9 (docs/rules/MOBILE_REVIEW_2026-12.md): KaTeX is ~76 kB compressed. It is loaded only when a text
 * actually contains $…$, as its own chunk after the page is interactive; until it arrives the formula shows as its
 * source text. Components that render rich text subscribe with `useMathReady()` (MathRenderer does) so they re-render
 * once it is loaded. Pages that will certainly show math (the exam player) may call `preloadMath()` early.
 */
type Katex = typeof import("katex").default;
let katex: Katex | null = null;
let loading: Promise<void> | null = null;
const listeners = new Set<() => void>();

export function preloadMath(): Promise<void> {
  loading ??= import("katex").then((m) => {
    katex = (m.default ?? m) as Katex;
    listeners.forEach((f) => f());
  }).catch(() => { loading = null; });
  return loading;
}

const subscribe = (f: () => void) => { listeners.add(f); return () => { listeners.delete(f); }; };

/** True once KaTeX is loaded; re-renders the caller when it arrives. Starts the load when `text` contains math. */
export function useMathReady(text?: string | null): boolean {
  const ready = useSyncExternalStore(subscribe, () => katex !== null, () => false);
  const needs = !!text && text.includes("$");
  useEffect(() => { if (needs && !katex) void preloadMath(); }, [needs]);
  return ready;
}

interface MathRendererProps {
  content: string;
  className?: string;
}

// Inline $math$ and block $$math$$ (block first, so $$ is never read as two inline delimiters)
const MATH_PATTERN = /\$\$([\s\S]*?)\$\$|\$([^$]+?)\$/g;
// After escaping, only <u> and <b> (underline/bold, e.g. grammar questions) are turned back into tags
const ALLOWED_TAG_PATTERN = /&lt;(\/?)(u|b)&gt;/gi;

function escapeText(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;")
    .replace(ALLOWED_TAG_PATTERN, (_, slash: string, tag: string) => `<${slash}${tag.toLowerCase()}>`)
    .replace(/\n/g, "<br />");
}

function renderMath(math: string, displayMode: boolean, original: string): string {
  if (!katex) {
    void preloadMath();
    return escapeText(original);
  }
  try {
    return katex.renderToString(math.trim(), { displayMode, throwOnError: false, trust: false, maxSize: 20, maxExpand: 200 });
  } catch {
    return escapeText(original);
  }
}

/**
 * Converts question text to safe HTML: LaTeX between $...$ / $$...$$ via KaTeX, <u> and <b> kept,
 * every other HTML tag escaped, and line breaks preserved.
 */
export function renderRichText(content: string): string {
  if (!content) return "";
  let html = "";
  let last = 0;
  for (const match of content.matchAll(MATH_PATTERN)) {
    const index = match.index ?? 0;
    html += escapeText(content.slice(last, index));
    html += match[1] !== undefined ? renderMath(match[1], true, match[0]) : renderMath(match[2], false, match[0]);
    last = index + match[0].length;
  }
  return html + escapeText(content.slice(last));
}

/**
 * High-performance KaTeX renderer that parses mixed text containing
 * inline $math$ and block $$math$$ formulas, fully supporting Cyrillic characters.
 */
export const MathRenderer: React.FC<MathRendererProps> = ({ content, className = "" }) => {
  const ready = useMathReady(content);
  const renderedContent = useMemo(() => renderRichText(content), [content, ready]);

  return (
    <div
      className={`prose max-w-none text-slate-800 leading-relaxed ${className}`}
      dangerouslySetInnerHTML={{ __html: renderedContent }}
    />
  );
};
