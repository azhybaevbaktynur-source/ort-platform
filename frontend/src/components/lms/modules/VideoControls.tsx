"use client";

// Student step 1 S4 (docs/designs/student-lessons.md §6.3, mock_lesson_*): our control bar inside the lesson video
// frame (no native controls): seek bar (buffered + played; ←/→ 5 s, Home / End), play / pause, sound, current / total
// time, speed menu 0.75–2, captions (only with a captions file) and full screen. Every control is a button with its
// `aria-label`; at 375 px the bar is one row of 44 px targets.
// Auto-hide (owner 2026-12-18, as on YouTube): `LessonVideo` decides `visible`; hidden, the bar fades out but a mouse
// can still reach it (the move that brings the pointer there shows it again), on touch screens it takes no taps, and a
// keyboard focus inside it shows it. `onHold` reports the pointer over the bar or an open speed menu (no hiding then).
import React, { useEffect, useId, useRef, useState } from "react";
import { Captions, CaptionsOff, Maximize, Minimize, Pause, Play, Volume2, VolumeX } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { cn } from "@/components/ui";

/** «0:42», «12:05», «1:02:03». */
export function formatClock(seconds: number): string {
  const s = Number.isFinite(seconds) && seconds > 0 ? Math.floor(seconds) : 0;
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = String(s % 60).padStart(2, "0");
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${sec}` : `${m}:${sec}`;
}

const SEEK_STEP = 5;
const CONTROL = "inline-flex h-11 min-w-11 shrink-0 items-center justify-center rounded-control text-white hover:bg-white/15 "
  + "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white disabled:opacity-50";

function SeekBar({ current, duration, buffered, disabled, onSeek }: {
  current: number; duration: number; buffered: number; disabled: boolean; onSeek: (time: number) => void;
}) {
  const { t } = useTranslation();
  const track = useRef<HTMLDivElement>(null);
  const [drag, setDrag] = useState<number | null>(null);
  const known = duration > 0;
  const shown = drag ?? current;
  const played = known ? Math.min(1, Math.max(0, shown / duration)) : 0;
  const loaded = known ? Math.min(1, Math.max(0, buffered / duration)) : 0;
  const at = (clientX: number) => {
    const r = track.current?.getBoundingClientRect();
    if (!r || r.width <= 0 || !known) return 0;
    return Math.min(1, Math.max(0, (clientX - r.left) / r.width)) * duration;
  };
  const onKeyDown = (e: React.KeyboardEvent) => {
    if (!known || disabled) return;
    let next: number | null = null;
    if (e.key === "ArrowRight" || e.key === "ArrowUp") next = Math.min(duration, current + SEEK_STEP);
    else if (e.key === "ArrowLeft" || e.key === "ArrowDown") next = Math.max(0, current - SEEK_STEP);
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = duration;
    if (next === null) return;
    e.preventDefault();
    onSeek(next);
  };
  return (
    <div role="slider" tabIndex={disabled ? -1 : 0} aria-label={t("modules.lesson.video.seek")}
      aria-valuemin={0} aria-valuemax={Math.round(duration)} aria-valuenow={Math.round(shown)}
      aria-valuetext={t("modules.lesson.video.time", { current: formatClock(shown), total: formatClock(duration) })}
      aria-disabled={disabled || !known || undefined}
      onKeyDown={onKeyDown}
      onPointerDown={(e) => {
        if (disabled || !known) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        setDrag(at(e.clientX));
      }}
      onPointerMove={(e) => { if (drag !== null) setDrag(at(e.clientX)); }}
      onPointerUp={(e) => {
        if (drag === null) return;
        const time = at(e.clientX);
        setDrag(null);
        onSeek(time);
      }}
      onPointerCancel={() => setDrag(null)}
      className="group relative flex h-6 w-full cursor-pointer touch-none items-center rounded-full focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white">
      <div ref={track} className="relative h-1 w-full rounded-full bg-white/25">
        <div aria-hidden="true" className="absolute inset-y-0 left-0 rounded-full bg-white/40" style={{ width: `${loaded * 100}%` }} />
        <div aria-hidden="true" className="absolute inset-y-0 left-0 rounded-full bg-white" style={{ width: `${played * 100}%` }} />
        <div aria-hidden="true" className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-white shadow"
          style={{ left: `${played * 100}%` }} />
      </div>
    </div>
  );
}

function SpeedMenu({ rate, rates, disabled, onRate, onOpenChange }: {
  rate: number; rates: readonly number[]; disabled: boolean; onRate: (rate: number) => void; onOpenChange: (open: boolean) => void;
}) {
  const { lang, t } = useTranslation();
  const menuId = useId();
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const fmt = (r: number) => `${new Intl.NumberFormat(lang).format(r)}×`;
  useEffect(() => { onOpenChange(open); }, [open, onOpenChange]);
  useEffect(() => {
    if (!open) return;
    const items = wrap.current?.querySelectorAll<HTMLButtonElement>("[role=menuitemradio]");
    const on = Array.from(items ?? []).find((b) => b.getAttribute("aria-checked") === "true");
    (on ?? items?.[0])?.focus();
    const away = (e: PointerEvent) => { if (!wrap.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("pointerdown", away);
    return () => document.removeEventListener("pointerdown", away);
  }, [open]);
  const onMenuKey = (e: React.KeyboardEvent) => {
    const items = Array.from(wrap.current?.querySelectorAll<HTMLButtonElement>("[role=menuitemradio]") ?? []);
    const i = items.indexOf(document.activeElement as HTMLButtonElement);
    if (e.key === "Escape") { e.preventDefault(); setOpen(false); button.current?.focus(); }
    else if (e.key === "ArrowDown") { e.preventDefault(); items[(i + 1) % items.length]?.focus(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); items[(i - 1 + items.length) % items.length]?.focus(); }
    else if (e.key === "Tab") setOpen(false);
  };
  return (
    <div ref={wrap} className="relative">
      <button ref={button} type="button" disabled={disabled} aria-haspopup="menu" aria-expanded={open} aria-controls={open ? menuId : undefined}
        aria-label={t("modules.lesson.video.speedValue", { rate: fmt(rate) })}
        onClick={() => setOpen((o) => !o)} className={CONTROL}>
        <span aria-hidden="true" className="rounded border border-white/70 px-1.5 text-xs font-semibold leading-5 tabular-nums">{fmt(rate)}</span>
      </button>
      {open && (
        <div id={menuId} role="menu" aria-label={t("modules.lesson.video.speed")} onKeyDown={onMenuKey}
          className="absolute bottom-full right-0 z-10 mb-2 min-w-24 rounded-control border border-white/15 bg-navy-900/95 p-1 shadow-lg">
          {rates.map((r) => (
            <button key={r} type="button" role="menuitemradio" aria-checked={r === rate}
              onClick={() => { onRate(r); setOpen(false); button.current?.focus(); }}
              className={cn("flex min-h-11 w-full items-center justify-between gap-3 rounded px-3 text-sm tabular-nums text-white hover:bg-white/15 focus-visible:bg-white/15 focus-visible:outline-none",
                r === rate && "font-semibold")}>
              {fmt(r)}
              {r === rate && <span aria-hidden="true">✓</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export function VideoControls({
  playing, current, duration, buffered, rate, rates, muted, captions, captionsOn, fullscreen, disabled, visible = true,
  onToggle, onSeek, onRate, onMute, onCaptions, onFullscreen, onHold,
}: {
  playing: boolean;
  current: number;
  duration: number;
  /** the end of the buffered range around the current time (seconds) */
  buffered: number;
  rate: number;
  rates: readonly number[];
  muted: boolean;
  /** a captions track is there */
  captions: boolean;
  captionsOn: boolean;
  fullscreen: boolean;
  disabled: boolean;
  /** false: faded out (auto-hide while playing) */
  visible?: boolean;
  onToggle: () => void;
  onSeek: (time: number) => void;
  onRate: (rate: number) => void;
  onMute: () => void;
  onCaptions: () => void;
  onFullscreen: () => void;
  /** true while the mouse is over the bar or the speed menu is open: the player keeps it shown */
  onHold?: (hold: boolean) => void;
}) {
  const { t } = useTranslation();
  const [hover, setHover] = useState(false);
  const [menu, setMenu] = useState(false);
  const hold = hover || menu;
  useEffect(() => { onHold?.(hold); }, [hold, onHold]);
  return (
    <div role="group" aria-label={t("modules.lesson.video.controls")} data-visible={visible || undefined}
      onPointerEnter={(e) => { if (e.pointerType === "mouse") setHover(true); }}
      onPointerLeave={(e) => { if (e.pointerType === "mouse") setHover(false); }}
      className={cn("absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/75 via-black/45 to-transparent px-2 pb-1 pt-6 transition-opacity duration-300 sm:px-4 sm:pb-2",
        visible ? "opacity-100" : "opacity-0 has-[:focus-visible]:opacity-100 [@media(hover:none)]:pointer-events-none")}>
      <div className="px-1"><SeekBar current={current} duration={duration} buffered={buffered} disabled={disabled} onSeek={onSeek} /></div>
      <div className="flex items-center gap-0.5 sm:gap-1">
        <button type="button" disabled={disabled} onClick={onToggle} className={CONTROL}
          aria-label={playing ? t("modules.lesson.video.pause") : t("modules.lesson.video.play")}>
          {playing ? <Pause aria-hidden="true" className="h-5 w-5 fill-current" /> : <Play aria-hidden="true" className="h-5 w-5 fill-current" />}
        </button>
        <button type="button" disabled={disabled} onClick={onMute} className={CONTROL} aria-pressed={muted}
          aria-label={muted ? t("modules.lesson.video.unmute") : t("modules.lesson.video.mute")}>
          {muted ? <VolumeX aria-hidden="true" className="h-5 w-5" /> : <Volume2 aria-hidden="true" className="h-5 w-5" />}
        </button>
        <span className="min-w-0 truncate px-1 text-xs tabular-nums text-white sm:text-sm" aria-hidden="true">
          {formatClock(current)} / {formatClock(duration)}
        </span>
        <span className="ml-auto" />
        <SpeedMenu rate={rate} rates={rates} disabled={disabled} onRate={onRate} onOpenChange={setMenu} />
        {captions && (
          <button type="button" disabled={disabled} onClick={onCaptions} className={CONTROL} aria-pressed={captionsOn}
            aria-label={captionsOn ? t("modules.lesson.video.captionsOff") : t("modules.lesson.video.captionsOn")}>
            {captionsOn ? <Captions aria-hidden="true" className="h-5 w-5" /> : <CaptionsOff aria-hidden="true" className="h-5 w-5" />}
          </button>
        )}
        <button type="button" onClick={onFullscreen} className={CONTROL}
          aria-label={fullscreen ? t("modules.lesson.video.exitFullscreen") : t("modules.lesson.video.fullscreen")}>
          {fullscreen ? <Minimize aria-hidden="true" className="h-5 w-5" /> : <Maximize aria-hidden="true" className="h-5 w-5" />}
        </button>
      </div>
    </div>
  );
}
