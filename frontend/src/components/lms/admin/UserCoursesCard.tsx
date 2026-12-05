"use client";

// Admin fix round #9: the person page's «Курсы» card. Every enrollment of the person (course, since, status, role),
// ten at a time; «Добавить в курс» (search a published course by title, the person joins as a student) and «Убрать из
// курса» per active row. The server keeps the enrollment rules (limit, open course, one enrollment, teachers are never
// students) and audits each change.
import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useTranslation } from "@/lib/i18n/context";
import {
  adminEnrollUser, adminUnenrollUser, listAdminCourses, listUserEnrollments, type AdminUserEnrollmentOut,
} from "@/lib/lms/admin";
import type { AdminCourseOut } from "@/lib/lms/types";
import { pickLocalized } from "@/lib/lms/localized";
import { fmtApiDate } from "@/lib/format";
import { Badge, Button, Card, ConfirmDialog, Input, Skeleton, Textarea, cn, toast, type BadgeTone } from "@/components/ui";
import { OrgError, apiErrorText } from "@/components/lms/org/OrgUi";

const STATE_TONE: Record<string, BadgeTone> = { active: "success", requested: "warning", invited: "info", declined: "neutral", removed: "neutral" };
const MIN_CHARS = 2;

/** An error of these endpoints in words: `platformAdmin.userCourses.errors.<code>` first, then the shared texts. */
function useErrorText() {
  const { t } = useTranslation();
  return (error: unknown) => {
    const code = (error as { code?: string } | null)?.code;
    const key = `platformAdmin.userCourses.errors.${code}`;
    const text = code ? t(key) : key;
    return text !== key ? text : apiErrorText(t, error);
  };
}

function ErrorBox({ error }: { error: unknown }) {
  const text = useErrorText();
  return <p role="alert" className="rounded-xl border border-danger-200 bg-danger-50 px-3.5 py-3 text-sm text-danger-800">{text(error)}</p>;
}

export function UserCoursesCard({ userId, name, readOnly = false }: { userId: string; name: string; readOnly?: boolean }) {
  const { lang, t } = useTranslation();
  const [items, setItems] = useState<AdminUserEnrollmentOut[] | null>(null);
  const [cursor, setCursor] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(false);
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState<AdminUserEnrollmentOut | null>(null);
  const [busy, setBusy] = useState(false);
  const [dialogError, setDialogError] = useState<unknown>(null);
  const [reason, setReason] = useState("");

  const load = useCallback(async (after: string | null) => {
    setLoading(true);
    setError(null);
    try {
      const page = await listUserEnrollments(userId, after);
      setItems((prev) => (after && prev ? [...prev, ...page.items] : page.items));
      setCursor(page.next_cursor ?? null);
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, [userId]);
  useEffect(() => { void load(null); }, [load]);

  const title = (e: { course_title: AdminUserEnrollmentOut["course_title"]; course_default_language: AdminUserEnrollmentOut["course_default_language"] }) =>
    pickLocalized(e.course_title, lang, e.course_default_language);

  const remove = async () => {
    if (!removing) return;
    setBusy(true);
    setDialogError(null);
    try {
      await adminUnenrollUser(userId, removing.enrollment_id, reason.trim() || undefined);
      toast.success(t("platformAdmin.userCourses.removed", { name, course: title(removing) }));
      setRemoving(null);
      await load(null);
    } catch (e) {
      setDialogError(e);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card className="mb-6" title={t("platformAdmin.userCourses.title")} description={t("platformAdmin.userCourses.hint")} padding="none"
      actions={!readOnly ? <Button size="sm" variant="secondary" onClick={() => { setDialogError(null); setAdding(true); }}>{t("platformAdmin.userCourses.add")}</Button> : undefined}>
      <div className="px-4 pb-4 sm:px-6" data-testid="user-courses">
        {error && !items ? <OrgError error={error} onRetry={() => void load(null)} /> : !items ? <Skeleton className="h-6 w-1/2" /> : items.length === 0 ? (
          <p className="text-sm text-slate-600">{t("platformAdmin.userCourses.empty")}</p>
        ) : (
          <>
            <ul className="divide-y divide-slate-100 border-y border-slate-100">
              {items.map((e) => (
                <li key={e.enrollment_id} className="flex flex-col gap-2 py-3 text-sm sm:flex-row sm:items-center sm:justify-between sm:gap-4">
                  <div className="min-w-0">
                    <Link href={`/${lang}/admin/courses/${e.course_id}`} className="break-words font-medium text-brand-700 hover:underline">{title(e)}</Link>
                    <span className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-slate-700">
                      <Badge tone={STATE_TONE[e.state] ?? "neutral"}>{t(`courses.people.states.${e.state}`)}</Badge>
                      {e.role !== "student" && <span>{t(`courses.roles.${e.role}`)}{e.is_owner ? ` (${t("platformAdmin.courses.ownerTag")})` : ""}</span>}
                      {e.course_deleted && <Badge tone="neutral">{t("platformAdmin.userCourses.deletedCourse")}</Badge>}
                      <span className="text-slate-600">{t("platformAdmin.userCourses.since")}: {fmtApiDate(e.since, lang)}</span>
                    </span>
                  </div>
                  {!readOnly && e.state === "active" && !e.is_owner && (
                    <Button size="sm" variant="secondary" className="self-start sm:self-center" onClick={() => { setDialogError(null); setReason(""); setRemoving(e); }}>
                      {t("platformAdmin.userCourses.remove")}
                    </Button>
                  )}
                </li>
              ))}
            </ul>
            {error ? <OrgError error={error} className="mt-3" /> : null}
            {cursor && (
              <Button className="mt-3" variant="secondary" size="sm" loading={loading} disabled={loading} onClick={() => void load(cursor)}>
                {t("platformAdmin.userCourses.more")}
              </Button>
            )}
          </>
        )}
      </div>

      <AddToCourseDialog open={adding} userId={userId} name={name} onClose={() => setAdding(false)}
        onDone={(course) => { setAdding(false); toast.success(t("platformAdmin.userCourses.added", { name, course })); void load(null); }} />

      <ConfirmDialog open={!!removing} title={t("platformAdmin.userCourses.removeTitle")}
        object={removing ? `${title(removing)} · ${name}` : undefined} effect={t("platformAdmin.userCourses.removeBody")}
        confirmLabel={t("platformAdmin.userCourses.remove")} tone="danger" busy={busy}
        error={dialogError ? <ErrorBox error={dialogError} /> : undefined}
        onConfirm={() => void remove()} onCancel={() => setRemoving(null)}>
        <Textarea label={t("platformAdmin.userCourses.reason")} value={reason} maxLength={500} rows={2} onChange={(ev) => setReason(ev.target.value)} />
      </ConfirmDialog>
    </Card>
  );
}

/** Search a published course by title (2+ characters), pick one, add the person as a student. */
function AddToCourseDialog({ open, userId, name, onClose, onDone }: {
  open: boolean; userId: string; name: string; onClose: () => void; onDone: (courseTitle: string) => void;
}) {
  const { lang, t } = useTranslation();
  const [q, setQ] = useState("");
  const [results, setResults] = useState<AdminCourseOut[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<unknown>(null);
  const [picked, setPicked] = useState<AdminCourseOut | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [missing, setMissing] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!open) return;
    setQ(""); setResults(null); setPicked(null); setReason(""); setError(null); setMissing(false); setSearchError(null);
  }, [open]);

  useEffect(() => {
    const term = q.trim();
    if (term.length < MIN_CHARS) { setResults(null); setSearching(false); return; }
    let alive = true;
    setSearching(true);
    const h = setTimeout(() => {
      listAdminCourses({ q: term, status: "published", deleted: false, limit: 8 })
        .then((page) => { if (alive) { setResults(page.items); setSearchError(null); } })
        .catch((e) => { if (alive) { setResults([]); setSearchError(e); } })
        .finally(() => { if (alive) setSearching(false); });
    }, 300);
    return () => { alive = false; clearTimeout(h); };
  }, [q]);

  const courseTitle = (c: AdminCourseOut) => pickLocalized(c.title, lang);
  const confirm = async () => {
    if (!picked) { setMissing(true); inputRef.current?.focus(); return; }
    setBusy(true);
    setError(null);
    try {
      await adminEnrollUser(userId, picked.id, reason.trim() || undefined);
      onDone(courseTitle(picked));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  return (
    <ConfirmDialog open={open} title={t("platformAdmin.userCourses.addTitle")} object={name}
      effect={t("platformAdmin.userCourses.addBody", { name })} confirmLabel={t("platformAdmin.userCourses.confirmAdd")}
      tone="primary" busy={busy} initialFocusRef={inputRef}
      error={error ? <ErrorBox error={error} /> : undefined}
      onConfirm={() => void confirm()} onCancel={onClose}>
      <div className="flex flex-col gap-3">
        <Input ref={inputRef} type="search" label={t("platformAdmin.userCourses.search")} value={q} autoComplete="off"
          placeholder={t("platformAdmin.userCourses.searchPlaceholder")}
          hint={q.trim().length < MIN_CHARS ? t("platformAdmin.userCourses.minChars") : undefined}
          error={missing && !picked ? t("platformAdmin.userCourses.pickFirst") : undefined}
          onChange={(e) => setQ(e.target.value)} />
        {searching && <p className="text-sm text-slate-600" aria-live="polite">{t("platformAdmin.userCourses.searching")}</p>}
        {!searching && searchError ? <OrgError error={searchError} /> : null}
        {!searching && results && results.length === 0 && !searchError && <p className="text-sm text-slate-600">{t("platformAdmin.userCourses.noResults")}</p>}
        {!searching && results && results.length > 0 && (
          <fieldset>
            <legend className="mb-1 text-sm font-medium text-slate-900">{t("platformAdmin.userCourses.results")}</legend>
            <ul className="max-h-60 divide-y divide-slate-100 overflow-y-auto rounded-xl border border-slate-200">
              {results.map((c) => (
                <li key={c.id}>
                  <label className={cn("flex min-h-11 cursor-pointer items-start gap-3 px-3 py-2 text-sm", picked?.id === c.id && "bg-brand-50")}>
                    <input type="radio" name="admin-add-course" className="mt-1" checked={picked?.id === c.id} onChange={() => { setPicked(c); setMissing(false); }} />
                    <span className="min-w-0">
                      <span className="block break-words font-medium text-slate-900">{courseTitle(c)}</span>
                      <span className="block break-all text-slate-600">{c.owner.display_name || c.owner.email}</span>
                    </span>
                  </label>
                </li>
              ))}
            </ul>
          </fieldset>
        )}
        <Textarea label={t("platformAdmin.userCourses.reason")} value={reason} maxLength={500} rows={2} onChange={(e) => setReason(e.target.value)} />
      </div>
    </ConfirmDialog>
  );
}
