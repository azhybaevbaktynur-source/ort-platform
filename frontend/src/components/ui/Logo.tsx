// Student redesign slice 2 (docs/designs/student-khan-layout.md §8.9): the BilimSpace mark, B1 «Китеп-Тоо», variant
// «Чистый» (owner 2026-12-14): an open book whose pages are two equal peaks with page lines and a light snow line, on
// the «Ледник» tile. The same drawing as `public/icons/icon.svg` (the PNG icons are rendered from that file by
// `scripts/pwa_icons.mjs`). Inline so it costs no request; the gradient ids come from `useId`, because a page can
// draw the mark twice with one copy hidden (`display: none` would break a gradient another copy points at).
import React, { useId } from "react";

const HALF_PAGE = "M241 268L170 176L99 252V360Q178 368 241 398Z";
const HALF_LINES = "M122 296Q180 304 224 320M122 326Q180 334 224 350";
const HALF_SNOW = "M146 208l12-10 12 11 12-11 12 10";
const STOPS = ["#5cd0ea", "#41c2e9", "#26b3e8", "#14a4e4", "#0994de", "#1387d5", "#1a7acb"];

/** The mark on its tile; decorative (the caller names the link or shows the app name next to it). */
export function LogoMark({ className }: { className?: string }) {
  const id = useId().replace(/:/g, "");
  const bg = `${id}-bg`;
  const sheen = `${id}-sheen`;
  const shade = `${id}-shade`;
  const half = `${id}-half`;
  return (
    <svg viewBox="0 0 512 512" aria-hidden="true" focusable="false" className={className} data-logo="b1">
      <defs>
        <linearGradient id={bg} x1="0.29" y1="0.05" x2="0.71" y2="0.95">
          {STOPS.map((c, i) => <stop key={c} offset={i / (STOPS.length - 1)} stopColor={c} />)}
        </linearGradient>
        <radialGradient id={sheen} cx="0.2" cy="0.06" r="0.62">
          <stop offset="0" stopColor="#fff" stopOpacity="0.30" />
          <stop offset="1" stopColor="#fff" stopOpacity="0" />
        </radialGradient>
        <radialGradient id={shade} cx="0.9" cy="1" r="0.6">
          <stop offset="0" stopColor="#000" stopOpacity="0.14" />
          <stop offset="1" stopColor="#000" stopOpacity="0" />
        </radialGradient>
        <g id={half}>
          <path d={HALF_PAGE} fill="#fff" stroke="#fff" strokeWidth="14" strokeLinejoin="round" />
          <path d={HALF_LINES} fill="none" stroke="#b5dff1" strokeWidth="9" strokeLinecap="round" />
          <path d={HALF_SNOW} fill="none" stroke="#b5dff1" strokeWidth="8" strokeLinecap="round" strokeLinejoin="round" />
        </g>
      </defs>
      <rect width="512" height="512" rx="112" fill={`url(#${bg})`} />
      <rect width="512" height="512" rx="112" fill={`url(#${sheen})`} />
      <rect width="512" height="512" rx="112" fill={`url(#${shade})`} />
      <g transform="translate(256 256) scale(1.12) translate(-256 -287)">
        <use href={`#${half}`} />
        <use href={`#${half}`} transform="matrix(-1 0 0 1 512 0)" />
      </g>
    </svg>
  );
}
