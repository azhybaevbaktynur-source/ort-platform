"use client";

/*
 * Student redesign slice 3 (docs/designs/student-khan-layout.md §2.1, §3, §8.3, §8.5): the one top bar of the student
 * frame. It replaces the 264 px sidebar and the phone bottom bar of 2026-11-07 (owner Q1, 2026-12-13).
 * - from 1024 px, 64 px: logo + wordmark → /home · «Обзор» (the catalog by exam family) · search field · the page's one
 *   language switcher (UI_CONTRACT §8.2) · Pro pill · avatar → account menu;
 * - 640–1023 px, 56 px: the same row; below 768 px the search field is an icon that opens the search sheet;
 * - below 640 px, 48 px (§8.3: logo 28, icons 20, avatar 30): logo mark · search icon · avatar. The search icon opens a
 *   sheet with the search field and the «Обзор» catalog; the language switcher moves into the account sheet.
 * «Обзор» reads `GET /catalog/exams` (families with listed open platform courses; empty families never come back,
 * UI_CONTRACT §5.2). Search covers courses (lessons and tests later): the student's own courses and the families'
 * courses at once, then the catalog's own search (`GET /catalog/courses?q=`). The test student (Student view) has no
 * «Обзор», search, Pro or install, as before. Everything the sidebar held keeps a place (§8.5): the course rows are on
 * /home and tagged «Вы учитесь» here; «Продолжить» is the home card; the rest is in the account menu.
 */
import React, { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, ChevronDown, CircleHelp, Download, House, Info, KeyRound, Lock, LogOut, Search } from "lucide-react";
import { useTranslation, type Language } from "@/lib/i18n/context";
import { fmtPassEnd } from "@/lib/lms/access";
import { CATALOG_EXAMS_KEY, CATALOG_EXAMS_OPTIONS, listCatalog, listExams, type CatalogCourseOut, type ExamCourseOut, type ExamFamilyOut } from "@/lib/lms/catalog";
import { CourseMark } from "@/lib/lms/courseIcon";
import type { CourseMarkInput } from "@/lib/lms/courseMarkKey";
import type { HomeCourseOut } from "@/lib/lms/homeTypes";
import { pickLocalized } from "@/lib/lms/localized";
import { useCached } from "@/lib/lms/swr";
import type { LocalizedText } from "@/lib/lms/types";
import { usePwa } from "@/components/pwa/PwaProvider";
import { LogoMark } from "@/components/ui/Logo";
import { Sheet } from "@/components/ui/Sheet";
import { cn, focusRing } from "@/components/ui/utils";
import type { StudentShellProps } from "./StudentShell";
import type { StudentShellData } from "./useStudentShellData";
import { GettingStartedSheet, ProgressRing, useGettingStarted, type GettingStartedState } from "./gettingStarted";

const LANGS: Language[] = ["en", "ky", "ru"];
/** The «Обзор» families: one answer per token, kept 5 minutes (and across reloads of this tab). */
const EXPLORE_KEY = CATALOG_EXAMS_KEY;
const EXPLORE_OPTIONS = CATALOG_EXAMS_OPTIONS;
/** Courses per family in the dropdown; the rest is one «Ещё N» link to the family in the catalog. */
const FAMILY_ROWS = 6;
const SEARCH_MAX = 8;

const RING = cn(focusRing, "focus-visible:ring-offset-0");
const PANEL = "rounded-2xl border border-slate-200 bg-white shadow-[0_24px_60px_-20px_rgba(8,40,70,0.35)]";
const ROW = cn("flex min-h-11 w-full items-center gap-3 rounded-xl px-3 text-left text-[14px] font-medium leading-5 text-slate-800 hover:bg-brand-50", RING);

function initials(name: string): string {
  const parts = name.replace(/@.*/, "").split(/[\s._-]+/).filter(Boolean);
  const s = (parts[0]?.[0] ?? "") + (parts.length > 1 ? parts[parts.length - 1][0] : "");
  return (s || name[0] || "?").toUpperCase();
}

const norm = (s: string) => s.toLocaleLowerCase().replace(/ё/g, "е").trim();

/** One popover open at a time; closes on a tap outside, Esc (focus back on its button) and every navigation. */
type Pop = "explore" | "lang" | "account" | null;

function usePopovers(rest: string) {
  const [open, setOpen] = useState<Pop>(null);
  const roots = useRef<Partial<Record<Exclude<Pop, null>, HTMLElement | null>>>({});
  const buttons = useRef<Partial<Record<Exclude<Pop, null>, HTMLButtonElement | null>>>({});
  useEffect(() => { setOpen(null); }, [rest]);
  useEffect(() => {
    if (!open) return;
    const onDown = (e: PointerEvent) => { if (!roots.current[open]?.contains(e.target as Node)) setOpen(null); };
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      buttons.current[open]?.focus();
      setOpen(null);
    };
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("pointerdown", onDown); document.removeEventListener("keydown", onKey); };
  }, [open]);
  const bind = (key: Exclude<Pop, null>) => ({
    root: (el: HTMLElement | null) => { roots.current[key] = el; },
    button: (el: HTMLButtonElement | null) => { buttons.current[key] = el; },
    onBlur: (e: React.FocusEvent) => {
      const next = e.relatedTarget as Node | null;
      if (next && !roots.current[key]?.contains(next)) setOpen((cur) => (cur === key ? null : cur));
    },
    open: open === key,
    toggle: () => setOpen((cur) => (cur === key ? null : key)),
    close: () => setOpen((cur) => (cur === key ? null : cur)),
  });
  return { bind, closeAll: () => setOpen(null) };
}

// ------------------------------------------------------------------------------------------------- catalog data

/** A course as «Обзор» and the search draw it: display title, one meta line, «Вы учитесь», where it leads. */
interface CourseEntry {
  id: string;
  title: string;
  meta: string;
  enrolled: boolean;
  href: string;
  mark: CourseMarkInput;
  /** every language's title, normalised, for the search */
  haystack: string;
}

function useEntryBuilder(mine: Set<string>) {
  const { lang, t } = useTranslation();
  return useCallback((c: {
    id: string; title: LocalizedText; default_language: string; subject?: string | null; exam_family?: string | null;
    lessons_count?: number; tests_count?: number; enrolled?: boolean;
  }): CourseEntry => {
    const title = pickLocalized(c.title, lang, c.default_language as Language) || t("courses.list.untitled");
    const counts = [
      c.lessons_count ? t("courses.card.lessons", { count: c.lessons_count }) : null,
      c.tests_count ? t("courses.card.tests", { count: c.tests_count }) : null,
    ].filter(Boolean);
    const meta = [
      c.subject ? t(`exam.subject.${c.subject}`) : null,
      ...(counts.length ? counts : [t(`courses.languages.${c.default_language}`)]),
    ].filter(Boolean).join(" · ");
    const enrolled = !!c.enrolled || mine.has(c.id);
    return {
      id: c.id, title, meta, enrolled,
      href: enrolled ? `/${lang}/courses/${c.id}` : `/${lang}/courses/catalog/${c.id}`,
      mark: { exam_family: c.exam_family ?? null, subject: c.subject ?? null },
      haystack: norm(Object.values(c.title ?? {}).filter((v): v is string => typeof v === "string").join(" ")),
    };
  }, [lang, t, mine]);
}

function useExplore(wanted: boolean, data: StudentShellData) {
  const families = useCached<ExamFamilyOut[]>(wanted ? EXPLORE_KEY : null, listExams, EXPLORE_OPTIONS);
  const mine = useMemo(() => new Set(data.courses.map((c) => c.id)), [data.courses]);
  const build = useEntryBuilder(mine);
  const groups = useMemo(() => (families.data ?? []).map((f) => ({
    family: f.family,
    courses: f.courses.map((c: ExamCourseOut) => build({ ...c, exam_family: f.family })),
  })).filter((g) => g.courses.length > 0), [families.data, build]);
  const own = useMemo(() => data.courses.map((c: HomeCourseOut) => build({ ...c, enrolled: true })), [data.courses, build]);
  return { groups, own, build, loading: wanted && !families.data && !families.error, error: !families.data ? families.error : null, retry: families.refresh };
}
type Explore = ReturnType<typeof useExplore>;

// ------------------------------------------------------------------------------------------------- «Обзор»

function EnrolledTag() {
  const { t } = useTranslation();
  return (
    <span className="inline-flex shrink-0 items-center rounded-full bg-brand-100 px-2 text-[11px] font-semibold leading-[18px] text-brand-800">
      {t("student.top.enrolled")}
    </span>
  );
}

function CourseLink({ c, onNavigate }: { c: CourseEntry; onNavigate: () => void }) {
  return (
    <Link href={c.href} onClick={onNavigate} className={cn("flex flex-col gap-0.5 rounded-xl px-2.5 py-2 hover:bg-brand-50", RING)}>
      <span className="flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-0.5 text-[14px] font-semibold leading-5 text-slate-900">
        <span className="min-w-0 break-words">{c.title}</span>
        {c.enrolled && <EnrolledTag />}
      </span>
      {c.meta && <span className="text-[12px] leading-4 text-slate-600">{c.meta}</span>}
    </Link>
  );
}

function familyName(t: (k: string) => string, family: string, key: "name" | "sub"): string {
  const k = key === "name" ? `exam.family.${family}` : `student.top.family.${family}`;
  const s = t(k);
  return s && s !== k ? s : key === "name" ? family.toUpperCase() : "";
}

/** The catalog by exam family (the dropdown and the phone sheet), then «Весь каталог →» and «Войти по коду». */
function ExploreCatalog({ explore, onNavigate, inSheet = false }: { explore: Explore; onNavigate: () => void; inSheet?: boolean }) {
  const { lang, t } = useTranslation();
  const { groups } = explore;
  const cols = Math.min(Math.max(groups.length, 1), 3);
  return (
    <div className="flex flex-col gap-4">
      {explore.loading && (
        <div aria-hidden="true" className="grid gap-3 sm:grid-cols-2">
          {[0, 1].map((i) => <div key={i} className="h-24 animate-pulse rounded-xl bg-slate-100" />)}
        </div>
      )}
      {explore.error != null && (
        <p role="status" className="flex flex-wrap items-center gap-2 text-sm text-slate-700">
          {t("student.top.loadError")}
          <button type="button" onClick={() => void explore.retry()} className={cn("rounded-lg px-2 py-1 font-semibold text-brand-700 hover:bg-brand-50", RING)}>
            {t("lms.common.retry")}
          </button>
        </p>
      )}
      {groups.length > 0 && (
        <div className={cn("grid gap-x-5 gap-y-4", !inSheet && cols >= 2 && "sm:grid-cols-2", !inSheet && cols >= 3 && "lg:grid-cols-3")}>
          {groups.map((g) => {
            const sub = familyName(t, g.family, "sub");
            const extra = g.courses.length - FAMILY_ROWS;
            return (
              <section key={g.family} aria-labelledby={`explore-${g.family}`} className={cn("min-w-0", inSheet && "border-t border-slate-100 pt-3 first:border-0 first:pt-0")}>
                <div className="mb-1.5 flex items-center gap-2.5 px-1">
                  <span aria-hidden="true" className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-700 [&>svg]:h-5 [&>svg]:w-5">
                    <CourseMark course={{ exam_family: g.family, subject: null }} />
                  </span>
                  <div className="min-w-0">
                    <h3 id={`explore-${g.family}`} className="text-[15px] font-bold leading-5 text-slate-900">{familyName(t, g.family, "name")}</h3>
                    {sub && <p className="text-[12px] leading-4 text-slate-600">{sub}</p>}
                  </div>
                </div>
                <ul className="flex flex-col gap-0.5">
                  {g.courses.slice(0, FAMILY_ROWS).map((c) => <li key={c.id}><CourseLink c={c} onNavigate={onNavigate} /></li>)}
                  {extra > 0 && (
                    <li>
                      <Link href={`/${lang}/courses/catalog?exam=${g.family}`} onClick={onNavigate}
                        className={cn("inline-flex min-h-9 items-center rounded-lg px-2.5 text-[13px] font-semibold text-brand-700 hover:bg-brand-50", RING)}>
                        {t("student.top.more", { count: extra })}
                      </Link>
                    </li>
                  )}
                </ul>
              </section>
            );
          })}
        </div>
      )}
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-slate-100 pt-3">
        <Link href={`/${lang}/courses/catalog`} onClick={onNavigate}
          className={cn("inline-flex min-h-11 items-center gap-1.5 rounded-lg px-1 text-[14px] font-semibold text-brand-700 hover:text-brand-800 sm:min-h-9", RING)}>
          {t("student.top.allCatalog")}<ArrowRight aria-hidden="true" className="h-4 w-4" />
        </Link>
        <Link href={`/${lang}/courses/join`} onClick={onNavigate}
          className={cn("inline-flex min-h-11 items-center gap-1.5 rounded-lg px-1 text-[14px] font-semibold text-brand-700 hover:text-brand-800 sm:min-h-9", RING)}>
          <KeyRound aria-hidden="true" className="h-4 w-4" />{t("home.primary.join")}
        </Link>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------------------------------------- search

/** Courses matching the query: the student's own first, then the families' courses, then the catalog's search. */
function useCourseSearch(q: string, explore: Explore) {
  const query = norm(q);
  const [remote, setRemote] = useState<{ q: string; items: CatalogCourseOut[] } | null>(null);
  useEffect(() => {
    if (query.length < 2) return;
    let live = true;
    const timer = setTimeout(() => {
      listCatalog(null, SEARCH_MAX, { q: query }).then((page) => { if (live) setRemote({ q: query, items: page.items }); })
        .catch(() => { if (live) setRemote({ q: query, items: [] }); });
    }, 250);
    return () => { live = false; clearTimeout(timer); };
  }, [query]);
  const { build, own, groups } = explore;
  return useMemo(() => {
    if (!query) return { results: [] as CourseEntry[], pending: false };
    const seen = new Set<string>();
    const out: CourseEntry[] = [];
    const add = (c: CourseEntry) => { if (!seen.has(c.id) && c.haystack.includes(query)) { seen.add(c.id); out.push(c); } };
    own.forEach(add);
    groups.forEach((g) => g.courses.forEach(add));
    const fromServer = remote && remote.q === query ? remote.items : [];
    for (const c of fromServer) {
      if (seen.has(c.id)) continue;
      const e = build({ ...c, enrolled: c.my_enrollment?.state === "active" });
      seen.add(e.id);
      out.push(e);
    }
    return { results: out.slice(0, SEARCH_MAX), pending: query.length >= 2 && (!remote || remote.q !== query) };
  }, [query, own, groups, remote, build]);
}

function SearchResults({ id, results, pending, onNavigate, onKeyDown }: {
  id: string; results: CourseEntry[]; pending: boolean; onNavigate: () => void; onKeyDown: (e: React.KeyboardEvent<HTMLElement>) => void;
}) {
  const { lang, t } = useTranslation();
  return (
    <div id={id} className="flex flex-col gap-1" onKeyDown={onKeyDown}>
      <p role="status" className={cn("px-2 text-[12px] leading-4 text-slate-600", results.length > 0 && "sr-only")}>
        {results.length > 0 ? t("student.top.found", { count: results.length }) : pending ? "" : t("student.top.noResults")}
      </p>
      {results.length > 0 && (
        <ul className="flex flex-col gap-0.5">
          {results.map((c) => (
            <li key={c.id}>
              <Link href={c.href} onClick={onNavigate} data-search-result className={cn("flex items-center gap-3 rounded-xl px-2.5 py-2 hover:bg-brand-50", RING)}>
                <span aria-hidden="true" className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-700 [&>svg]:h-[18px] [&>svg]:w-[18px]">
                  <CourseMark course={c.mark} />
                </span>
                <span className="flex min-w-0 flex-1 flex-col">
                  <span className="flex min-w-0 flex-wrap items-center gap-x-1.5 text-[14px] font-semibold leading-5 text-slate-900">
                    <span className="min-w-0 break-words">{c.title}</span>
                    {c.enrolled && <EnrolledTag />}
                  </span>
                  {c.meta && <span className="text-[12px] leading-4 text-slate-600">{c.meta}</span>}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      <Link href={`/${lang}/courses/catalog`} onClick={onNavigate}
        className={cn("mt-1 inline-flex min-h-10 items-center gap-1.5 self-start rounded-lg px-2 text-[13px] font-semibold text-brand-700 hover:bg-brand-50", RING)}>
        {t("student.top.allCatalog")}<ArrowRight aria-hidden="true" className="h-4 w-4" />
      </Link>
    </div>
  );
}

/** Arrow keys move between the results; Esc goes back to the field. */
function useResultKeys(inputRef: React.RefObject<HTMLInputElement | null>, listId: string) {
  const links = () => Array.from(document.getElementById(listId)?.querySelectorAll<HTMLElement>("a[data-search-result]") ?? []);
  const onInputKey = (first: CourseEntry | undefined, go: (href: string) => void) => (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") { const l = links(); if (l[0]) { e.preventDefault(); l[0].focus(); } }
    else if (e.key === "Enter" && first) { e.preventDefault(); go(first.href); }
  };
  const onListKey = (e: React.KeyboardEvent<HTMLElement>) => {
    const l = links();
    const i = l.indexOf(document.activeElement as HTMLElement);
    if (i < 0) return;
    if (e.key === "ArrowDown") { e.preventDefault(); l[Math.min(i + 1, l.length - 1)].focus(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); if (i === 0) inputRef.current?.focus(); else l[i - 1].focus(); }
    else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); inputRef.current?.focus(); }
  };
  return { onInputKey, onListKey };
}

function SearchInput({ value, onChange, inputRef, onKeyDown, onFocus, big = false }: {
  value: string; onChange: (v: string) => void; inputRef: React.RefObject<HTMLInputElement | null>;
  onKeyDown: (e: React.KeyboardEvent<HTMLInputElement>) => void; onFocus?: () => void; big?: boolean;
}) {
  const { t } = useTranslation();
  return (
    <label className={cn("flex w-full items-center gap-2 rounded-xl border border-slate-200 bg-page px-3 text-slate-500 focus-within:border-brand-500 focus-within:ring-2 focus-within:ring-brand-100",
      big ? "h-11" : "h-10")}>
      <Search aria-hidden="true" className="h-[18px] w-[18px] shrink-0" />
      <input ref={inputRef} type="search" value={value} onChange={(e) => onChange(e.target.value)} onKeyDown={onKeyDown} onFocus={onFocus}
        placeholder={t("student.top.search")} aria-label={t("student.top.search")} autoComplete="off" enterKeyHint="search"
        className="min-w-0 flex-1 bg-transparent text-base text-slate-900 outline-none placeholder:text-slate-500 sm:text-[14px] [&::-webkit-search-cancel-button]:cursor-pointer" />
    </label>
  );
}

/** The bar's field (from 768 px): results drop down under it while it has focus and a query. */
function BarSearch({ explore, onWant }: { explore: Explore; onWant: () => void }) {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const listId = useId();
  const { results, pending } = useCourseSearch(q, explore);
  const keys = useResultKeys(inputRef, listId);
  const done = () => { setOpen(false); setQ(""); };
  useEffect(() => {
    if (!open) return;
    const onDown = (e: PointerEvent) => { if (!rootRef.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("pointerdown", onDown);
    return () => document.removeEventListener("pointerdown", onDown);
  }, [open]);
  const showing = open && norm(q).length > 0;
  return (
    <div ref={rootRef} className="relative hidden min-w-0 max-w-[420px] flex-1 md:block"
      onBlur={(e) => { const n = e.relatedTarget as Node | null; if (n && !rootRef.current?.contains(n)) setOpen(false); }}
      onKeyDown={(e) => { if (e.key === "Escape" && showing) { e.preventDefault(); setOpen(false); inputRef.current?.focus(); } }}>
      <SearchInput value={q} inputRef={inputRef} onFocus={() => { onWant(); setOpen(true); }}
        onChange={(v) => { setQ(v); setOpen(true); onWant(); }}
        onKeyDown={keys.onInputKey(results[0], (href) => { done(); router.push(href); })} />
      {showing && (
        <div className={cn(PANEL, "absolute left-0 right-0 top-full z-50 mt-2 max-h-[min(70vh,560px)] overflow-y-auto p-2")}>
          <SearchResults id={listId} results={results} pending={pending} onNavigate={done} onKeyDown={keys.onListKey} />
        </div>
      )}
    </div>
  );
}

/** Below 768 px: the search field and the «Обзор» catalog in one sheet; results replace the catalog while typing. */
function SearchSheet({ id, open, onClose, explore }: { id: string; open: boolean; onClose: () => void; explore: Explore }) {
  const { t } = useTranslation();
  const router = useRouter();
  const [q, setQ] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  const listId = useId();
  const { results, pending } = useCourseSearch(q, explore);
  const keys = useResultKeys(inputRef, listId);
  const done = () => { setQ(""); onClose(); };
  return (
    <Sheet id={id} open={open} onClose={done} title={t("student.top.searchAndExplore")} className="sm:max-w-xl">
      <div className="flex flex-col gap-4 pb-2">
        <SearchInput big value={q} onChange={setQ} inputRef={inputRef}
          onKeyDown={keys.onInputKey(results[0], (href) => { done(); router.push(href); })} />
        {norm(q).length > 0
          ? <SearchResults id={listId} results={results} pending={pending} onNavigate={done} onKeyDown={keys.onListKey} />
          : <ExploreCatalog explore={explore} onNavigate={done} inSheet />}
      </div>
    </Sheet>
  );
}

// ------------------------------------------------------------------------------------------------- account

function useLangNames(): Record<Language, string> {
  const { t } = useTranslation();
  return { en: t("common.english"), ky: t("common.kyrgyz"), ru: t("common.russian") };
}

/** The phone account sheet's language row (the page's one switcher below 640 px). */
function LanguageRow({ onChange }: { onChange: (l: Language) => void }) {
  const { lang, t } = useTranslation();
  const names = useLangNames();
  const labelId = useId();
  return (
    <div className="px-3">
      <p id={labelId} className="mb-1.5 text-[13px] font-medium text-slate-700">{t("student.top.language")}</p>
      <div role="group" aria-labelledby={labelId} className="grid grid-cols-3 gap-1 rounded-xl bg-slate-100 p-1">
        {LANGS.map((l) => (
          <button key={l} type="button" aria-pressed={l === lang} lang={l} title={names[l]} onClick={() => onChange(l)}
            className={cn("min-h-10 rounded-lg px-2 text-[14px] font-semibold", RING,
              l === lang ? "bg-white text-brand-800 shadow-sm" : "text-slate-700 hover:text-slate-900")}>
            {l.toUpperCase()}<span className="sr-only"> {names[l]}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

function proLabel(data: StudentShellData, lang: string, t: (k: string, v?: Record<string, string | number>) => string): string {
  if (data.access?.active) {
    const until = fmtPassEnd(data.access.ends_at, lang, false);
    return until ? t("access.pill.until", { date: until }) : t("access.pill.active");
  }
  return t("access.unlockPro");
}

/** The account menu's body: who is signed in, (phone) language, then Главная · Pro · account · areas · install ·
 * getting started · help · about / contacts; sign out is the caller's footer. */
function AccountBody({ props, phone, onNavigate, start, onStart }: {
  props: StudentShellProps; phone: boolean; onNavigate: () => void; start: GettingStartedState; onStart: () => void;
}) {
  const { lang, t } = useTranslation();
  const pwa = usePwa();
  const { user, data, testStudent, accountLinks, otherAreas, rest } = props;
  const pro = accountLinks.find((l) => l.href.endsWith("/pro"));
  const privacy = accountLinks.find((l) => l.href.endsWith("/privacy"));
  const link = (href: string, label: React.ReactNode, icon: React.ReactNode, opts: { active?: boolean; gold?: boolean } = {}) => (
    <li key={href}>
      <Link href={href} aria-current={opts.active ? "page" : undefined} onClick={onNavigate}
        className={cn(ROW, opts.active && "bg-brand-50 text-brand-800", opts.gold && "font-semibold text-gold-900 hover:bg-gold-100")}>
        <span aria-hidden="true" className={cn("inline-flex shrink-0 [&>svg]:h-5 [&>svg]:w-5", opts.gold ? "text-gold-700" : "text-slate-500")}>{icon}</span>
        <span className="min-w-0 flex-1 break-words">{label}</span>
      </Link>
    </li>
  );
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-3 px-3 pt-1">
        <span aria-hidden="true" className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-brand-500 to-navy-800 text-[14px] font-bold text-white">{initials(user.name)}</span>
        <div className="min-w-0">
          <p className="break-words text-[15px] font-semibold leading-5 text-slate-900">{user.name}</p>
          {user.email !== user.name && <p className="break-all text-[13px] leading-5 text-slate-600">{user.email}</p>}
        </div>
      </div>
      {phone && <div className="border-t border-slate-100 pt-3"><LanguageRow onChange={props.onLanguageChange} /></div>}
      <ul className="flex flex-col gap-0.5 border-t border-slate-100 pt-2">
        {link(`/${lang}/home`, t("student.nav.home"), <House />, { active: rest === "/home" })}
        {!testStudent && pro && link(pro.href, proLabel(data, lang, t), <KeyRound />, { active: pro.active, gold: !data.access?.active })}
        {privacy && link(privacy.href, t("student.top.account.privacy"), <Lock />, { active: privacy.active })}
        {otherAreas.map((a) => link(a.href, a.label, a.icon ?? <ArrowRight />))}
        {!testStudent && pwa.installKind && (
          <li>
            <button type="button" onClick={() => { onNavigate(); pwa.install(); }} className={ROW}>
              <Download aria-hidden="true" className="h-5 w-5 shrink-0 text-slate-500" />
              <span className="min-w-0 flex-1 break-words">{t("pwa.install.menu")}</span>
            </button>
          </li>
        )}
        {start.ready && !start.complete && (
          <li>
            <button type="button" onClick={onStart} className={ROW}>
              <span aria-hidden="true" className="inline-flex shrink-0"><ProgressRing done={start.done} total={start.total} /></span>
              <span className="min-w-0 flex-1 break-words">{t("student.nav.gettingStarted")}</span>
              <span className="text-[12px] tabular-nums text-slate-600">{start.done}/{start.total}</span>
            </button>
          </li>
        )}
      </ul>
      <ul className="flex flex-col gap-0.5 border-t border-slate-100 pt-2">
        {link(`/${lang}/help`, t("student.top.account.help"), <CircleHelp />)}
        <li className="flex items-center gap-1 px-3">
          <Info aria-hidden="true" className="mr-2 h-5 w-5 shrink-0 text-slate-500" />
          <Link href={`/${lang}/about`} onClick={onNavigate} className={cn("inline-flex min-h-11 items-center rounded-lg px-1 text-[14px] font-medium text-slate-800 hover:text-brand-700", RING)}>
            {t("student.top.account.about")}
          </Link>
          <span aria-hidden="true" className="text-slate-400">·</span>
          <Link href={`/${lang}/contacts`} onClick={onNavigate} className={cn("inline-flex min-h-11 items-center rounded-lg px-1 text-[14px] font-medium text-slate-800 hover:text-brand-700", RING)}>
            {t("student.top.account.contacts")}
          </Link>
        </li>
      </ul>
    </div>
  );
}

function LogoutRow({ props, onNavigate }: { props: StudentShellProps; onNavigate: () => void }) {
  const { t } = useTranslation();
  return (
    <button type="button" onClick={() => { onNavigate(); props.onLogout(); }} className={cn(ROW, "text-slate-700")}>
      <LogOut aria-hidden="true" className="h-5 w-5 shrink-0 text-slate-500" />
      {t("common.logout")}
    </button>
  );
}

// ------------------------------------------------------------------------------------------------- the bar

/** U8: the getting-started checklist (switched off since exam space E4; its place is the account menu). */
function useShellGettingStarted(props: StudentShellProps): GettingStartedState {
  const { data, rest } = props;
  const exam = data.courses.find((c) => c.student_layout === "exam_prep") ?? null;
  return useGettingStarted({
    courseId: exam?.id ?? null, practice: exam ? exam.features?.practice ?? null : null, pathKey: rest,
    enabled: false,
  });
}

function Wordmark() {
  const { t } = useTranslation();
  const name = t("common.appName");
  const cut = name.endsWith("Space") && name.length > 5 ? name.length - 5 : -1;
  return (
    <span className="truncate text-[19px] font-bold leading-6 tracking-[-0.01em] text-slate-900">
      {cut > 0 ? <>{name.slice(0, cut)}<span className="text-brand-600">{name.slice(cut)}</span></> : name}
    </span>
  );
}

export function StudentTopBar(props: StudentShellProps) {
  const { lang, t } = useTranslation();
  const { data, user, testStudent, rest } = props;
  const names = useLangNames();
  const pops = usePopovers(rest);
  const explorePop = pops.bind("explore");
  const langPop = pops.bind("lang");
  const accountPop = pops.bind("account");
  const [sheet, setSheet] = useState<"search" | "account" | "start" | null>(null);
  useEffect(() => { setSheet((s) => (s === "start" ? s : null)); }, [rest]);
  // the families are asked when the student shows interest (hover / focus on «Обзор», the search, the sheet)
  const [wanted, setWanted] = useState(false);
  const want = useCallback(() => setWanted(true), []);
  const explore = useExplore(wanted && !testStudent, data);
  const start = useShellGettingStarted(props);
  const exploreId = useId();
  const langId = useId();
  const accountId = useId();
  const searchSheetId = useId();
  const accountSheetId = useId();
  const startId = useId();
  const pro = props.accountLinks.find((l) => l.href.endsWith("/pro"));
  const closeSheet = () => setSheet(null);

  const iconBtn = cn("inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-slate-700 hover:bg-slate-100", RING);
  const avatar = (size: "sm" | "md") => (
    <span aria-hidden="true" className={cn("flex shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-brand-500 to-navy-800 font-bold text-white",
      size === "sm" ? "h-[30px] w-[30px] text-[12px]" : "h-9 w-9 text-[13px]")}>
      {initials(user.name)}
    </span>
  );

  return (
    <>
      <header data-student-topbar className="sticky top-0 z-40 border-b border-slate-200 bg-white">
        <nav aria-label={t("student.nav.label")}
          className="relative mx-auto flex h-12 w-full max-w-[1600px] items-center gap-1 pl-3 pr-2 sm:h-14 sm:gap-2 sm:px-5 lg:h-16 lg:gap-4 lg:px-7">
          <Link href={`/${lang}/home`} aria-label={`${t("common.appName")}, ${t("student.nav.home")}`}
            className={cn("inline-flex h-11 shrink-0 items-center gap-2 rounded-xl pr-1", RING)}>
            <LogoMark className="h-7 w-7 shrink-0 sm:h-8 sm:w-8 lg:h-[34px] lg:w-[34px]" />
            <span aria-hidden="true" className="hidden sm:inline"><Wordmark /></span>
          </Link>

          {!testStudent && (
            <div ref={explorePop.root} onBlur={explorePop.onBlur} className="hidden sm:block lg:relative">
              <button ref={explorePop.button} type="button" aria-expanded={explorePop.open} aria-controls={exploreId}
                onClick={() => { want(); explorePop.toggle(); }} onPointerEnter={want} onFocus={want}
                className={cn("inline-flex h-10 items-center gap-1.5 rounded-xl px-3 text-[15px] font-semibold text-slate-800 hover:bg-brand-50",
                  explorePop.open && "bg-brand-50 text-brand-700", RING)}>
                {t("student.top.explore")}
                <ChevronDown aria-hidden="true" className={cn("h-4 w-4 transition-transform", explorePop.open && "rotate-180")} />
              </button>
              {explorePop.open && (
                <div id={exploreId} role="region" aria-label={t("student.top.exploreTitle")}
                  className={cn(PANEL, "absolute left-3 top-full z-50 mt-2 max-h-[calc(100dvh-6rem)] overflow-y-auto p-5 lg:left-0",
                    // as wide as its families need (one family: one column)
                    explore.groups.length >= 3 ? "w-[calc(100%-1.5rem)] lg:w-[760px]"
                      : explore.groups.length === 2 ? "w-[min(560px,calc(100%-1.5rem))] lg:w-[560px]" : "w-[min(380px,calc(100%-1.5rem))] lg:w-[380px]")}>
                  <ExploreCatalog explore={explore} onNavigate={explorePop.close} />
                </div>
              )}
            </div>
          )}

          {!testStudent && <BarSearch explore={explore} onWant={want} />}

          <div className="ml-auto flex items-center gap-1 sm:gap-2 lg:gap-3">
            {!testStudent && (
              <button type="button" onClick={() => { want(); setSheet("search"); }} aria-haspopup="dialog" aria-expanded={sheet === "search"}
                aria-controls={searchSheetId} aria-label={t("student.top.searchAndExplore")} className={cn(iconBtn, "md:hidden")}>
                <Search aria-hidden="true" className="h-5 w-5" />
              </button>
            )}

            {/* the page's one language switcher from 640 px (UI_CONTRACT §8.2); below, in the account sheet */}
            <div ref={langPop.root} onBlur={langPop.onBlur} className="relative hidden sm:block">
              <button ref={langPop.button} type="button" aria-expanded={langPop.open} aria-controls={langId} onClick={langPop.toggle}
                aria-label={t("student.top.languageButton", { name: names[lang] })}
                className={cn("inline-flex h-9 items-center gap-1 rounded-[10px] border border-slate-200 bg-white px-2.5 text-[13px] font-semibold text-slate-800 hover:bg-slate-50", RING)}>
                {lang.toUpperCase()}
                <ChevronDown aria-hidden="true" className="h-3.5 w-3.5 text-slate-500" />
              </button>
              {langPop.open && (
                <div id={langId} className={cn(PANEL, "absolute right-0 top-full z-50 mt-2 w-48 p-1.5")}>
                  <ul role="group" aria-label={t("student.top.language")} className="flex flex-col gap-0.5">
                    {LANGS.map((l) => (
                      <li key={l}>
                        <button type="button" lang={l} aria-pressed={l === lang} onClick={() => { langPop.close(); props.onLanguageChange(l); }}
                          className={cn(ROW, "min-h-10", l === lang && "bg-brand-50 text-brand-800")}>
                          <span className="w-7 text-[12px] font-bold text-slate-500">{l.toUpperCase()}</span>
                          <span className="min-w-0 flex-1">{names[l]}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>

            {!testStudent && pro && data.loaded && (
              <Link href={pro.href} title={data.access?.active ? undefined : t("access.unlockPro")}
                aria-label={data.access?.active ? undefined : t("access.unlockPro")} aria-current={pro.active ? "page" : undefined}
                className={cn("hidden h-8 items-center whitespace-nowrap rounded-full border px-3 text-[13px] font-bold sm:inline-flex",
                  data.access?.active ? "border-slate-200 bg-white text-slate-800 hover:bg-slate-50"
                    : "border-gold-300 bg-gradient-to-r from-gold-100 to-gold-200 text-gold-900 hover:to-gold-300", RING)}>
                {data.access?.active ? proLabel(data, lang, t) : t("access.pro.menu")}
              </Link>
            )}

            {/* phone: the account sheet */}
            <button type="button" onClick={() => setSheet("account")} aria-haspopup="dialog" aria-expanded={sheet === "account"} aria-controls={accountSheetId}
              aria-label={t("shell.account.menu", { name: user.name })}
              className={cn("inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full sm:hidden", RING)}>
              {avatar("sm")}
            </button>
            {/* from 640 px: the account popover */}
            <div ref={accountPop.root} onBlur={accountPop.onBlur} className="relative hidden sm:block">
              <button ref={accountPop.button} type="button" aria-expanded={accountPop.open} aria-controls={accountId} onClick={accountPop.toggle}
                aria-label={t("shell.account.menu", { name: user.name })}
                className={cn("inline-flex h-11 w-11 items-center justify-center rounded-full", RING)}>
                {avatar("md")}
              </button>
              {accountPop.open && (
                <div id={accountId} className={cn(PANEL, "absolute right-0 top-full z-50 mt-2 flex max-h-[calc(100dvh-6rem)] w-[300px] flex-col p-2")}>
                  <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
                    <AccountBody props={props} phone={false} onNavigate={accountPop.close} start={start}
                      onStart={() => { accountPop.close(); setSheet("start"); }} />
                  </div>
                  <div className="mt-2 shrink-0 border-t border-slate-100 pt-2"><LogoutRow props={props} onNavigate={accountPop.close} /></div>
                </div>
              )}
            </div>
          </div>
        </nav>
      </header>

      {!testStudent && <SearchSheet id={searchSheetId} open={sheet === "search"} onClose={closeSheet} explore={explore} />}
      <Sheet id={accountSheetId} open={sheet === "account"} onClose={closeSheet} title={t("student.account.title")}
        footer={<LogoutRow props={props} onNavigate={closeSheet} />}>
        <AccountBody props={props} phone onNavigate={closeSheet} start={start} onStart={() => setSheet("start")} />
      </Sheet>
      <GettingStartedSheet id={startId} state={start} open={sheet === "start"} onClose={closeSheet} />
    </>
  );
}
