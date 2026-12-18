"use client";

// LESSON_VIDEOS V4: the player of a platform-hosted lesson video (`video` item). The file sits in the private bucket;
// `GET …/items/{i}/play` gives a short-lived address (R2 presigned, or the dev stream with a token) that is used as the
// <video> source as is (no auth header needed). Not DRM: no download button, no context menu, no shareable link.
// - Address refresh: a timer fires 60 s before `expires_at`; while playing it fetches `/play` again and swaps the
//   source, resuming at the same time (paused players refresh on the next play). A playback error also refetches
//   (at most 3 times in a row, then an error card with "Повторить").
// - Position: remembered per item in localStorage (try/catch) and restored once the metadata is in.
// - View fact: `onWatched` once, when playback reaches 90 % of the duration (the lesson page sends `viewed`).
// - Captions: `captions_url` is an API route; it is fetched with the auth header and given to <track> as a blob URL.
// Student step 1 S4 (STUDENT_STEP1_DESIGN §6.3): no native controls; our bar (`VideoControls`) sits inside the frame
// (play / pause, sound, time, seek, speed, captions, full screen on the frame). «Просмотрено» is a state chip under
// the frame (`watched`), never a button: the view fact is sent at 90 % only.
// Auto-hide (owner 2026-12-18, as on YouTube): while the video plays, the bar (and the mouse cursor) fade out
// `HIDE_AFTER_MS` after the last mouse move, at once when the mouse leaves the frame; a move or a keyboard focus brings
// them back. Paused, ended or loading: always shown; the mouse over the bar or an open speed menu keeps it. Touch: a tap
// on a playing video shows the bar (or hides it when shown) instead of pausing; a tap on a paused video plays it.
import React, { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2 } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { getAuthHeader } from "@/lib/api";
import { API_BASE_URL } from "@/lib/apiBase";
import { getItemPlay } from "@/lib/lms/modules";
import type { VideoPlayOut } from "@/lib/lms/modulesTypes";
import { Button, Spinner, cn } from "@/components/ui";
import { useModuleErrorText } from "./moduleUi";
import { VideoControls } from "./VideoControls";
import {
  VIDEO_RATES, isStale, positionToSave, reachedWatched, refreshDelay, resolveApiUrl, restorablePosition, storedRate,
} from "./videoPlayback";

const MAX_ERRORS = 3;
const HIDE_AFTER_MS = 2500;
const POS_KEY = (itemId: string) => `ort_video_pos:${itemId}`;
const RATE_KEY = "ort_video_rate";
const toAbsolute = (url: string) => resolveApiUrl(url, window.location.origin, API_BASE_URL);

function readNumber(key: string): number | null {
  try {
    const raw = window.localStorage.getItem(key);
    const n = raw === null ? NaN : Number(raw);
    return Number.isFinite(n) ? n : null;
  } catch {
    return null;
  }
}
function writeValue(key: string, value: string | null) {
  try {
    if (value === null) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, value);
  } catch {
    // private mode or blocked storage: the player works without memory
  }
}

/** The captions file as a blob URL (the auth header goes only to the API origin). */
async function captionsBlobUrl(url: string, signal: AbortSignal): Promise<string | null> {
  const target = toAbsolute(url);
  const api = new URL(API_BASE_URL.replace(/\/?$/, "/"), window.location.origin);
  const headers = new URL(target).origin === api.origin ? await getAuthHeader() : {};
  const res = await fetch(target, { headers, cache: "no-store", signal });
  if (!res.ok) return null;
  const text = await res.text();
  return URL.createObjectURL(new Blob([text], { type: "text/vtt" }));
}

type FsVideo = HTMLVideoElement & { webkitEnterFullscreen?: () => void; webkitExitFullscreen?: () => void; webkitDisplayingFullscreen?: boolean };

export function LessonVideo({ courseId, moduleId, itemId, title, durationS, onWatched, watched: watchedState = false, remember = true }: {
  courseId: string;
  moduleId: string;
  itemId: string;
  title: string;
  /** the server's duration from the outline (until the metadata says better) */
  durationS?: number | null;
  /** once, at 90 % of the duration */
  onWatched?: () => void;
  /** the view fact is in (the «Просмотрено» chip) */
  watched?: boolean;
  /** keep the position in localStorage (off in the staff preview) */
  remember?: boolean;
}) {
  const { lang, t } = useTranslation();
  const errorText = useModuleErrorText();
  const video = useRef<HTMLVideoElement>(null);
  const frame = useRef<HTMLDivElement>(null);
  const [play, setPlay] = useState<VideoPlayOut | null>(null);
  const [src, setSrc] = useState<string | null>(null);
  // a new element per address: the same URL again (a real media error) still reloads, and counts towards MAX_ERRORS
  const [gen, setGen] = useState(0);
  const [captions, setCaptions] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [failed, setFailed] = useState(false);
  const [waiting, setWaiting] = useState(false);
  const [rate, setRate] = useState<number>(1);
  // the bar's view of the element
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [length, setLength] = useState(durationS ?? 0);
  const [buffered, setBuffered] = useState(0);
  const [muted, setMuted] = useState(false);
  const [captionsOn, setCaptionsOn] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);
  // auto-hide: `active` = shown by a recent move / tap / focus (only matters while playing)
  const [active, setActive] = useState(true);
  const hideTimer = useRef<number | null>(null);
  const hold = useRef(false);
  const pointerType = useRef<string>("mouse");

  // the time to seek to (and whether to play) once the next source's metadata is in
  const resume = useRef<{ time: number; play: boolean } | null>(null);
  const errors = useRef(0);
  const fetching = useRef(false);
  const watched = useRef(false);
  const lastSaved = useRef(0);
  // the last known time and duration (the element is gone on unmount and after a failure)
  const lastTime = useRef(0);
  const lastDuration = useRef(0);
  const live = useRef(true);
  const watchedCb = useRef(onWatched);
  watchedCb.current = onWatched;

  const fetchPlay = useCallback(async (next: { time: number; play: boolean } | null) => {
    if (fetching.current) return;
    fetching.current = true;
    setError(null);
    try {
      const out = await getItemPlay(courseId, moduleId, itemId);
      if (!live.current) return;
      if (next) resume.current = next;
      setPlay(out);
      setSrc(toAbsolute(out.url));
      setGen((g) => g + 1);
    } catch (e) {
      if (!live.current) return;
      setError(e);
      setFailed(true);
      setWaiting(false);
    } finally {
      fetching.current = false;
    }
  }, [courseId, moduleId, itemId]);

  // first address; the remembered position and rate are restored on the metadata
  useEffect(() => {
    live.current = true;
    watched.current = false;
    errors.current = 0;
    lastTime.current = 0;
    const saved = remember ? readNumber(POS_KEY(itemId)) : null;
    resume.current = saved !== null ? { time: saved, play: false } : null;
    const r = storedRate(readNumber(RATE_KEY));
    if (r !== null) setRate(r);
    void fetchPlay(null);
    return () => { live.current = false; };
  }, [itemId, remember, fetchPlay]);

  // refresh 60 s before expiry while playing; a paused player refreshes on its next "play"
  useEffect(() => {
    if (!play) return;
    const delay = refreshDelay(play.expires_at, Date.now());
    if (delay === null) return;
    const timer = window.setTimeout(() => {
      const v = video.current;
      if (v && !v.paused && !v.ended) void fetchPlay({ time: v.currentTime, play: true });
    }, delay);
    return () => window.clearTimeout(timer);
  }, [play, fetchPlay]);

  // captions once per address set (an API route: fetched with the auth header, handed to <track> as a blob)
  const captionsUrl = play?.captions_url ?? null;
  useEffect(() => {
    if (!captionsUrl) return;
    const ctrl = new AbortController();
    let made: string | null = null;
    captionsBlobUrl(captionsUrl, ctrl.signal)
      .then((u) => { made = u; if (u) setCaptions(u); })
      .catch(() => undefined); // the video plays without captions
    return () => {
      ctrl.abort();
      if (made) URL.revokeObjectURL(made);
      setCaptions(null);
    };
  }, [captionsUrl]);

  useEffect(() => { if (video.current) video.current.playbackRate = rate; }, [rate, src]);

  const savePosition = useCallback((force = false) => {
    if (!remember || lastTime.current <= 0) return;
    const now = Date.now();
    if (!force && now - lastSaved.current < 5_000) return;
    lastSaved.current = now;
    // near the end the next visit starts from the beginning
    const pos = positionToSave(lastTime.current, lastDuration.current);
    writeValue(POS_KEY(itemId), pos === null ? null : String(pos));
  }, [remember, itemId]);

  useEffect(() => {
    const onHide = () => savePosition(true);
    window.addEventListener("pagehide", onHide);
    return () => { window.removeEventListener("pagehide", onHide); savePosition(true); };
  }, [savePosition]);

  const onLoadedMetadata = () => {
    const v = video.current;
    if (!v) return;
    v.playbackRate = rate;
    v.muted = muted;
    setWaiting(false);
    if (Number.isFinite(v.duration) && v.duration > 0) setLength(v.duration);
    const r = resume.current;
    resume.current = null;
    if (!r) return;
    const at = restorablePosition(r.time, v.duration);
    if (at !== null) v.currentTime = at;
    if (r.play) v.play().catch(() => undefined);
  };

  const onTimeUpdate = () => {
    const v = video.current;
    if (!v) return;
    const duration = Number.isFinite(v.duration) && v.duration > 0 ? v.duration : (play?.duration_s || durationS || 0);
    lastTime.current = v.currentTime;
    lastDuration.current = duration;
    setTime(v.currentTime);
    if (duration > 0) setLength(duration);
    readBuffered();
    savePosition();
    if (!watched.current && !v.paused && reachedWatched(v.currentTime, duration)) {
      watched.current = true;
      watchedCb.current?.();
    }
  };

  const readBuffered = () => {
    const v = video.current;
    if (!v) return;
    const b = v.buffered;
    for (let i = 0; i < b.length; i += 1) {
      if (b.start(i) <= v.currentTime + 0.5 && b.end(i) >= v.currentTime) { setBuffered(b.end(i)); return; }
    }
    setBuffered(0);
  };

  // captions: the track is shown only when the student turns it on (the element's own default is off)
  useEffect(() => {
    const tracks = video.current?.textTracks;
    if (!tracks || tracks.length === 0) return;
    tracks[0].mode = captionsOn ? "showing" : "hidden";
  }, [captionsOn, captions, gen]);

  useEffect(() => {
    const onChange = () => setFullscreen(!!document.fullscreenElement && document.fullscreenElement === frame.current);
    document.addEventListener("fullscreenchange", onChange);
    return () => document.removeEventListener("fullscreenchange", onChange);
  }, []);

  const stopHideTimer = () => {
    if (hideTimer.current !== null) window.clearTimeout(hideTimer.current);
    hideTimer.current = null;
  };
  /** show the bar and start the hide countdown (a hold keeps it until released) */
  const wake = useCallback(() => {
    setActive(true);
    if (hideTimer.current !== null) window.clearTimeout(hideTimer.current);
    hideTimer.current = window.setTimeout(() => { hideTimer.current = null; if (!hold.current) setActive(false); }, HIDE_AFTER_MS);
  }, []);
  const onHold = useCallback((on: boolean) => {
    hold.current = on;
    if (!on) wake();
  }, [wake]);
  useEffect(() => () => stopHideTimer(), []);
  useEffect(() => { if (playing) wake(); }, [playing, wake]);

  const toggle = () => {
    const v = video.current;
    if (!v) return;
    if (v.paused || v.ended) v.play().catch(() => undefined);
    else v.pause();
  };
  const seek = (to: number) => {
    const v = video.current;
    if (!v) return;
    v.currentTime = to;
    setTime(to);
  };
  const changeRate = (r: number) => { setRate(r); writeValue(RATE_KEY, String(r)); };
  const toggleMute = () => {
    const v = video.current;
    const next = !muted;
    if (v) v.muted = next;
    setMuted(next);
  };
  const toggleFullscreen = () => {
    const el = frame.current;
    const v = video.current as FsVideo | null;
    if (document.fullscreenElement) { document.exitFullscreen().catch(() => undefined); return; }
    if (el && typeof el.requestFullscreen === "function") { el.requestFullscreen().catch(() => undefined); return; }
    // iOS Safari: only the element itself goes full screen (with the system's own controls)
    if (v?.webkitEnterFullscreen) v.webkitEnterFullscreen();
  };

  const onPlay = () => {
    setPlaying(true);
    const v = video.current;
    if (v && play && isStale(play.expires_at, Date.now())) void fetchPlay({ time: v.currentTime, play: true });
  };

  const onError = () => {
    const v = video.current;
    errors.current += 1;
    if (errors.current > MAX_ERRORS) { setFailed(true); setWaiting(false); return; }
    // an expired or broken address: a fresh one, at the same time
    void fetchPlay({ time: v?.currentTime || lastTime.current, play: !!v && !v.paused });
  };

  const retry = () => {
    errors.current = 0;
    setFailed(false);
    setSrc(null);
    void fetchPlay({ time: lastTime.current, play: false });
  };

  const code = (error as { code?: string } | null)?.code;
  // a spinner until the first address is in and while the element waits for data (never over an error)
  const busy = !failed && (!src || waiting);
  const shown = !playing || active || busy;

  /** a click or tap on the picture: a mouse plays / pauses; a touch on a playing video shows or hides the bar */
  const onPicture = () => {
    const v = video.current;
    if (pointerType.current !== "mouse" && v && !v.paused && !v.ended) {
      if (shown) { stopHideTimer(); setActive(false); } else wake();
      return;
    }
    toggle();
    wake();
  };

  return (
    <div className="flex min-w-0 flex-col gap-2">
      {/* phones (mobile fix): the video runs edge to edge (the page gutter is 16 px) */}
      <div ref={frame}
        // a mouse anywhere, or a finger on the bar (a button, the seek bar drag), keeps the bar up; a tap on the picture
        // itself is `onPicture`'s
        onPointerDown={(e) => { if (e.target !== video.current) wake(); }}
        onPointerMove={(e) => { if (e.pointerType === "mouse" || e.target !== video.current) wake(); }}
        onPointerLeave={(e) => { if (e.pointerType === "mouse" && !hold.current) { stopHideTimer(); setActive(false); } }}
        // a keyboard focus in the bar shows it (a tap focuses the picture itself before its click: not that)
        onFocusCapture={(e) => { if ((e.target as Node) !== video.current) wake(); }}
        className={cn("relative w-full overflow-hidden bg-navy-800", fullscreen ? "h-full" : "aspect-video rounded-card max-sm:-mx-4 max-sm:w-auto max-sm:rounded-none",
          !shown && "cursor-none")}>
        {src && !failed && (
          <video key={gen} ref={video} src={src} aria-label={title} tabIndex={-1}
            className={cn("absolute inset-0 h-full w-full bg-black object-contain", shown ? "cursor-pointer" : "cursor-none")}
            preload="metadata" playsInline controlsList="nodownload"
            onPointerDown={(e) => { pointerType.current = e.pointerType; }}
            onClick={onPicture}
            onContextMenu={(e) => e.preventDefault()}
            onLoadedMetadata={onLoadedMetadata} onTimeUpdate={onTimeUpdate} onPlay={onPlay}
            onPause={() => { setPlaying(false); savePosition(true); }} onEnded={() => { setPlaying(false); savePosition(true); }} onError={onError}
            onWaiting={() => setWaiting(true)} onCanPlay={() => setWaiting(false)} onProgress={readBuffered}
            onSeeked={() => { const v = video.current; if (v) setTime(v.currentTime); readBuffered(); }}
            onVolumeChange={() => { const v = video.current; if (v) setMuted(v.muted); }}
            onPlaying={() => { setPlaying(true); setWaiting(false); errors.current = 0; }} onLoadedData={() => setWaiting(false)}>
            {captions && <track kind="subtitles" src={captions} srcLang={lang} label={t("modules.lesson.video.captions")} />}
          </video>
        )}
        {busy && (
          <div aria-hidden="true" className="pointer-events-none absolute inset-0 flex items-center justify-center">
            <Spinner className="h-8 w-8 text-white" />
          </div>
        )}
        {busy && <span role="status" className="sr-only">{t("modules.lesson.video.loading")}</span>}
        {src && !failed && (
          <VideoControls playing={playing} current={time} duration={length} buffered={buffered} rate={rate} rates={VIDEO_RATES}
            muted={muted} captions={!!captions} captionsOn={captionsOn} fullscreen={fullscreen} disabled={!src} visible={shown}
            onHold={onHold} onToggle={toggle} onSeek={seek} onRate={changeRate} onMute={toggleMute} onCaptions={() => setCaptionsOn((c) => !c)}
            onFullscreen={toggleFullscreen} />
        )}
        {failed && (
          <div role="alert" className="absolute inset-0 flex flex-col items-center justify-center gap-3 px-6 text-center text-white">
            <AlertTriangle aria-hidden="true" className="h-8 w-8 text-white/80" />
            <p className="max-w-sm text-sm leading-5">
              {code === "item_locked" ? t("modules.errors.item_locked") : error ? errorText(error) : t("modules.lesson.video.error")}
            </p>
            {code !== "item_locked" && (
              <Button variant="secondary" size="sm" onClick={retry}>{t("lms.common.retry")}</Button>
            )}
          </div>
        )}
      </div>
      {watchedState && (
        <p className="inline-flex items-center gap-1.5 self-start rounded-full bg-success-50 px-2.5 py-0.5 text-sm font-medium leading-6 text-success-800">
          <CheckCircle2 aria-hidden="true" className="h-4 w-4" />{t("modules.lesson.video.watched")}
        </p>
      )}
    </div>
  );
}
