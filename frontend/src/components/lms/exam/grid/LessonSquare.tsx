"use client";

// Redesign S4 (docs/designs/student-khan-layout.md §2.3, §3 `LessonSquare` + `SquareTip`; mockup `.sq`): one square per
// lesson (or a star for the module review). The square is a link to the lesson (a locked one to its lesson page, which
// says why). Hover, keyboard focus or a tap shows the tip: «Урок k · title», minutes, «проверка» and the state. On a
// touch screen the first tap shows the tip and the second opens the lesson. The tip is one fixed bubble per page,
// clamped to the viewport (never a sideways scroll at 360 px). Colour is never the only cue: the high band carries a
// tick, a locked square a lock, the review a star, and every square names its state in its accessible name.
import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { Check, Lock, Star } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { pickLocalized } from "@/lib/lms/localized";
import { useCourse } from "@/components/lms/CourseContext";
import { cn, focusRing } from "@/components/ui";
import { formatDuration } from "@/components/lms/modules/lessons";
import type { GridSquare, SquareState } from "./grid";

/* ------------------------------------------------------------------ the one tip of the page */

interface TipState { id: string; rect: DOMRect; title: string; line: string }

interface TipApi {
  show: (id: string, el: HTMLElement, title: string, line: string) => void;
  hide: (id?: string) => void;
  openId: string | null;
}

const TipContext = createContext<TipApi | null>(null);

export function SquareTipProvider({ children }: { children: React.ReactNode }) {
  const [tip, setTip] = useState<TipState | null>(null);
  const show = useCallback((id: string, el: HTMLElement, title: string, line: string) => {
    setTip({ id, rect: el.getBoundingClientRect(), title, line });
  }, []);
  const hide = useCallback((id?: string) => setTip((cur) => (cur && (!id || cur.id === id) ? null : cur)), []);
  useEffect(() => {
    if (!tip) return;
    const close = () => setTip(null);
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") close(); };
    const onDown = (e: PointerEvent) => {
      const el = e.target as HTMLElement | null;
      if (!el?.closest?.("[data-square]")) close();
    };
    window.addEventListener("scroll", close, { passive: true, capture: true });
    window.addEventListener("resize", close);
    window.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onDown);
    return () => {
      window.removeEventListener("scroll", close, { capture: true });
      window.removeEventListener("resize", close);
      window.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onDown);
    };
  }, [tip]);
  const api = useMemo<TipApi>(() => ({ show, hide, openId: tip?.id ?? null }), [show, hide, tip?.id]);
  return (
    <TipContext.Provider value={api}>
      {children}
      {tip && <TipBubble tip={tip} />}
    </TipContext.Provider>
  );
}

function TipBubble({ tip }: { tip: TipState }) {
  const ref = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState<{ left: number; top: number } | null>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const w = el.offsetWidth;
    const h = el.offsetHeight;
    const vw = document.documentElement.clientWidth;
    const margin = 8;
    const left = Math.min(Math.max(margin, tip.rect.left + tip.rect.width / 2 - w / 2), Math.max(margin, vw - w - margin));
    const above = tip.rect.top - h - 8;
    const top = above >= margin ? above : tip.rect.bottom + 8;
    setPos({ left, top });
  }, [tip]);
  return (
    <div ref={ref} role="tooltip" id="square-tip" data-testid="square-tip"
      style={{ left: pos?.left ?? 0, top: pos?.top ?? -9999, visibility: pos ? "visible" : "hidden" }}
      className="pointer-events-none fixed z-50 max-w-[min(18rem,calc(100vw-16px))] rounded-lg bg-slate-900 px-3 py-2 text-left text-white shadow-lg">
      <span className="block break-words text-[13px] font-semibold leading-5">{tip.title}</span>
      <span className="block text-[12px] leading-4 text-slate-200">{tip.line}</span>
    </div>
  );
}

/* ------------------------------------------------------------------ the square */

/** The square's look by state (mockup `.sq.st-*`): white outline, half sky (started), brand blue (done), deep teal
 * with a tick (check 85%+), grey with a lock (closed); the review star is gold. */
export function squareClasses(state: SquareState, review: boolean): string {
  if (review) {
    if (state === "locked") return "border-square-lock bg-square-lock text-slate-500";
    if (state === "done" || state === "high") return "border-square-gold bg-square-gold text-white";
    return "border-square-gold bg-white text-square-gold";
  }
  switch (state) {
    case "started": return "border-brand-500 bg-[linear-gradient(135deg,#85cff3_50%,#fff_50%)]";
    case "done": return "border-brand-500 bg-brand-500";
    case "high": return "border-square-high bg-square-high text-white";
    case "locked": return "border-square-lock bg-square-lock text-slate-500";
    default: return "border-square-line bg-white";
  }
}

export function SquareGlyph({ state, review, className }: { state: SquareState; review: boolean; className?: string }) {
  const cls = cn("h-[60%] w-[60%]", className);
  if (state === "locked") return <Lock aria-hidden="true" className={cls} strokeWidth={2.6} />;
  if (review) return <Star aria-hidden="true" className={cls} strokeWidth={2.4} fill={state === "done" || state === "high" ? "currentColor" : "none"} />;
  if (state === "high") return <Check aria-hidden="true" className={cls} strokeWidth={3.2} />;
  return null;
}

/** The words of a square: the tip's two lines and the accessible name. */
export function useSquareText() {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  return useCallback((sq: GridSquare, isNext: boolean) => {
    const name = pickLocalized(sq.item.title, lang, course.default_language) || t("modules.untitledItem");
    const title = sq.kind === "review" ? `${t("exam.grid.review")} · ${name}` : t("exam.grid.tip.lesson", { n: sq.n, title: name });
    const parts: string[] = [];
    const minutes = formatDuration(sq.duration_s, t);
    if (minutes && sq.state !== "locked") parts.push(minutes);
    if (sq.check) parts.push(t("exam.grid.tip.check"));
    const state = sq.state === "locked"
      ? (sq.pro ? t("exam.grid.state.pro") : t("exam.grid.state.locked"))
      : sq.kind === "review" && sq.state === "none" ? t("exam.grid.state.reviewOpen") : t(`exam.grid.state.${sq.state}`);
    parts.push(state);
    if (isNext) parts.push(t("exam.grid.tip.next"));
    return { title, line: parts.join(" · ") };
  }, [lang, t, course.default_language]);
}

export function LessonSquare({ sq, href, isNext, size = "md" }: {
  sq: GridSquare;
  href: string;
  isNext: boolean;
  size?: "sm" | "md";
}) {
  const api = useContext(TipContext);
  const text = useSquareText()(sq, isNext);
  const touch = useRef(false);
  const id = sq.item.id;
  const review = sq.kind === "review";
  const show = (el: HTMLElement) => api?.show(id, el, text.title, text.line);
  return (
    <Link href={href} data-square={sq.state} data-kind={sq.kind} data-next={isNext ? "true" : undefined}
      aria-label={`${text.title}, ${text.line}`} aria-current={isNext ? "step" : undefined}
      onPointerDown={(e) => { touch.current = e.pointerType === "touch"; }}
      onMouseEnter={(e) => show(e.currentTarget)}
      onMouseLeave={() => api?.hide(id)}
      onFocus={(e) => { if (!touch.current) show(e.currentTarget); }}
      onBlur={() => api?.hide(id)}
      onClick={(e) => {
        // a tap: the first one shows the tip, the second one opens the lesson
        if (touch.current && api && api.openId !== id) {
          e.preventDefault();
          show(e.currentTarget);
        }
      }}
      className={cn(
        "relative inline-flex shrink-0 items-center justify-center rounded-[5px] border-[1.5px] transition-transform hover:scale-110",
        // §8.3: 18 px on phones, 20 from 640 px, 22 from 1024 px
        size === "sm" ? "h-[18px] w-[18px]" : "h-[18px] w-[18px] sm:h-5 sm:w-5 lg:h-[22px] lg:w-[22px]",
        squareClasses(sq.state, review),
        isNext && "outline outline-[2.5px] outline-offset-2 outline-brand-500",
        focusRing,
      )}>
      <SquareGlyph state={sq.state} review={review} />
    </Link>
  );
}
