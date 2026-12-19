"use client";

// Staff redesign R5 (staff-ui-redesign.md §5-§6, owner 2026-12-20 answer 2): «На проверке», the work waiting for grading
// in every course the teacher teaches (`GET /me/to-grade`, oldest first, paginated). Each row opens the assignment's
// hand-ins filtered to "to grade". Rows divided by hairlines (no cards); the empty state when nothing waits.
import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useTranslation } from "@/lib/i18n/context";
import { fmtApiDate } from "@/lib/format";
import { pickLocalized } from "@/lib/lms/localized";
import { withFrom } from "@/lib/lms/nav";
import { put } from "@/lib/lms/swr";
import { getMyToGrade, type MyToGradeItem } from "@/lib/lms/todo";
import { useErrorText } from "@/components/lms/home/useErrorText";
import { TeachingShell, TO_GRADE_COUNT_KEY } from "@/components/lms/teaching/TeachingShell";
import { EmptyState, ErrorState, LinkButton, LoadingState, PageHeader, Pagination, cn, focusRing } from "@/components/ui";

export default function ToGradePage() {
  return <TeachingShell><ToGradeList /></TeachingShell>;
}

function ToGradeList() {
  const { lang, t } = useTranslation();
  const errorText = useErrorText();
  const [items, setItems] = useState<MyToGradeItem[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [total, setTotal] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(async (next?: string | null) => {
    setLoading(true);
    setError(null);
    try {
      const page = await getMyToGrade({ cursor: next ?? null });
      setItems((prev) => (next ? [...prev, ...page.items] : page.items));
      setCursor(page.next_cursor);
      setTotal(page.total);
      if (!next) put(TO_GRADE_COUNT_KEY, { items: [], next_cursor: null, total: page.total }, { ttl: 60_000 }); // the menu count
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const here = `/${lang}/courses/to-grade`;
  return (
    <div className="max-w-[1200px]">
      <PageHeader title={t("teachingNav.toGrade")} />
      {error && items.length === 0 ? <ErrorState message={errorText(error)} onRetry={() => void load()} retrying={loading} /> : null}
      {error && items.length > 0 ? <ErrorState variant="inline" message={errorText(error)} onRetry={() => void load(cursor)} /> : null}
      {loading && items.length === 0 && !error && <LoadingState rows={3} />}
      {!loading && !error && items.length === 0 && (
        <EmptyState mascot="celebrating" title={t("toGradePage.empty")} description={t("toGradePage.emptyHint")} />
      )}
      {items.length > 0 && (
        <>
          <p className="mb-2 text-sm text-slate-600">{t("toGradePage.count", { n: total ?? items.length })}</p>
          <ul className="border-t border-slate-200" data-testid="to-grade-list">
            {items.map((it) => {
              const course = pickLocalized(it.course_title, lang, it.course_default_language) || t("courses.list.untitled");
              const title = pickLocalized(it.title, lang, it.course_default_language) || t("assignments.untitled");
              const href = withFrom(`/${lang}/courses/${it.course_id}/assignments/${it.assignment_id}?tab=submissions&filter=to_grade`, here);
              const since = fmtApiDate(it.oldest_submitted_at, lang);
              return (
                <li key={it.assignment_id} className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-slate-200 px-1 py-3">
                  <div className="min-w-0 flex-1 basis-56">
                    <Link href={href} className={cn("break-words rounded font-semibold text-slate-900 hover:text-brand-700 hover:underline", focusRing)}>
                      {title}
                    </Link>
                    <p className="mt-0.5 break-words text-sm text-slate-600">
                      {course}
                      {" · "}{t("todo.waiting", { n: it.needs_grading })}
                      {since ? <>{" · "}{t("toGradePage.since", { date: since })}</> : null}
                    </p>
                  </div>
                  <LinkButton href={href} variant="secondary" size="sm">{t("toGradePage.open")}</LinkButton>
                </li>
              );
            })}
          </ul>
        </>
      )}
      <Pagination nextCursor={cursor} loading={loading} onLoadMore={() => void load(cursor)} />
    </div>
  );
}
