"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useTranslation } from "@/lib/i18n/context";
import { STAFF_TEST_VIEWS, deleteAssessment, listAssessments, restoreAssessment, type StaffTestView } from "@/lib/lms/assessments";
import type { AssessmentStaffSummaryOut } from "@/lib/lms/assessmentTypes";
import { pickLocalized } from "@/lib/lms/localized";
import { withFrom } from "@/lib/lms/nav"; // Phase 8c S2
import { useCourse } from "@/components/lms/CourseContext";
import { Pager } from "@/components/lms/Pager";
import { useCanEditContent } from "@/components/lms/content/StaffGate";
import { AssessmentStatusBadge, useListCount } from "@/components/lms/course/StaffCourseUi";
import {
  Badge, Button, ConfirmDialog, EmptyState, LoadingState, OverflowMenu, PageHeader, SearchInput, Table, cn, focusRing, type MenuGroup, type TableColumn,
} from "@/components/ui";
import { AssessmentError } from "./AssessmentError";
import { CreateAssessmentDialog } from "./CreateAssessmentDialog";
import { IssueList } from "./IssueList";
import { fmtDateTime, fmtPoints } from "./format";
import { usePublishFlow } from "./usePublishFlow";
import { KeyRound } from "lucide-react"; // Phase 7a S5

/**
 * Staff assessment list. Phase 6b S5c: design-system PageHeader (one primary: "New assessment"), status Badges,
 * EmptyState with its own button (UX T24), action row under the text on phones (T6), unpublish through a
 * confirmation that names the assessment and its attempts (T6). `?new=1` opens the create dialog (course home link).
 */
// Phase 8c S2 (PHASE_8C_DESIGN §3.7, P8C-7): the Tests list is gone; this list lives on the ORT teacher Course page
// (`embedded`: the course title is the page `<h1>`, so the list title is an `<h2>`; `?new=1` is cleared on the page
// itself instead of the old `/assessments` route, which is now a redirect stub). The list content is unchanged.
// FB8-5 S1 (STAFF_UX_AUDIT §2, D-FB8-5-7): a compact `Table` (Title with a second line of counts / version / badges,
// Status, Attempts, Available, "⋯" per row: Edit, Publish or Unpublish, Delete last and red; Restore in the trash).
// The header keeps one primary ("New assessment"); Show / Hide trash moved into its "⋯".
// Teacher outline 2026-12-13 (owner): the ORT «Тесты» page (`/assignments`, its own sidebar link). Filter chips in the
// URL (`?view=`, server-side `view`): published tests by default; drafts, lesson checks, the diagnostic and everything
// behind chips. Rows show the display title (`display_title`, UI_CONTRACT §3); the code stays a small second line.
export function StaffAssessmentList({ embedded = false }: { embedded?: boolean } = {}) {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const canEdit = useCanEditContent();
  const router = useRouter();
  const search = useSearchParams();
  const pathname = usePathname() || "";
  const base = `/${lang}/courses/${course.id}/assessments`;
  const viewParam = search.get("view") ?? "";
  const view: StaffTestView = (STAFF_TEST_VIEWS as string[]).includes(viewParam) ? (viewParam as StaffTestView) : "published";
  const listQuery = (() => {
    const p = new URLSearchParams(search.toString());
    p.delete("new");
    return p.toString();
  })();
  const here = `${pathname}${listQuery ? `?${listQuery}` : ""}`;
  // Phase 8c S2: the builder's Back leads to this list with its filter (`from`, §5.3)
  const editHref = (id: string) => withFrom(`${base}/${id}/edit`, embedded ? `/${lang}/courses/${course.id}` : here);
  const setView = (v: StaffTestView) => {
    const p = new URLSearchParams(listQuery);
    if (v === "published") p.delete("view");
    else p.set("view", v);
    const qs = p.toString();
    router.replace(`${pathname}${qs ? `?${qs}` : ""}`, { scroll: false });
  };
  const [trash, setTrash] = useState(false);
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  useEffect(() => {
    const id = window.setTimeout(() => setQuery(q.trim()), 300);
    return () => window.clearTimeout(id);
  }, [q]);
  const [items, setItems] = useState<AssessmentStaffSummaryOut[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [creating, setCreating] = useState(false);
  const [toDelete, setToDelete] = useState<AssessmentStaffSummaryOut | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const countText = useListCount();

  useEffect(() => {
    if (search.get("new") === "1" && canEdit) {
      setCreating(true);
      router.replace(here, { scroll: false });
    }
  }, [search, canEdit, router, here]);

  const load = useCallback(async (next?: string | null) => {
    setLoading(true);
    setError(null);
    try {
      const page = await listAssessments(course.id, { deleted: trash, cursor: next, limit: 50, q: query, view: trash ? undefined : view });
      const rows = page.items as AssessmentStaffSummaryOut[];
      setItems((p) => (next ? [...p, ...rows] : rows));
      setCursor(page.next_cursor);
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, [course.id, trash, query, view]);
  useEffect(() => { void load(); }, [load]);

  const flow = usePublishFlow(course.id, () => load());

  const remove = async () => {
    if (!toDelete) return;
    setBusy(true);
    setActionError(null);
    try {
      await deleteAssessment(course.id, toDelete.id);
      setToDelete(null);
      await load();
    } catch (e) {
      setActionError(e);
    } finally {
      setBusy(false);
    }
  };
  const restore = async (a: AssessmentStaffSummaryOut) => {
    setActionError(null);
    try {
      await restoreAssessment(course.id, a.id);
      await load();
    } catch (e) {
      setActionError(e);
    }
  };

  const titleOf = (a: AssessmentStaffSummaryOut) => pickLocalized(a.display_title ?? a.title, lang, course.default_language)
    || pickLocalized(a.title, lang, course.default_language) || t("assessments.untitled");
  const listTitle = embedded ? t("assessments.list.title") : t("courseNav.tests");
  const createKey = embedded ? "assessments.list.create" : "assessments.list.createTest";
  const create = canEdit && !trash ? <Button onClick={() => setCreating(true)}>{t(createKey)}</Button> : undefined;
  const trashLabel = trash ? t("assessments.list.hideTrash") : t("assessments.list.showTrash");
  const headerMenu: MenuGroup[] = [{ id: "view", items: [{ id: "trash", label: trashLabel }] }];
  const onHeaderMenu = (id: string) => { if (id === "trash") setTrash((s) => !s); };

  const rowMenu = (a: AssessmentStaffSummaryOut): MenuGroup[] => (a.deleted_at
    ? [{ id: "row", items: [{ id: "restore", label: t("assessments.list.restore") }] }]
    : [{ id: "row", items: [
      { id: "edit", label: t("assessments.list.edit") },
      a.status === "published"
        ? { id: "unpublish", label: t("assessments.publish.unpublish"), disabled: flow.busyId === a.id }
        : { id: "publish", label: t("assessments.publish.publish"), disabled: flow.busyId === a.id },
      { id: "delete", label: t("assessments.list.delete"), danger: true },
    ] }]);
  const onRowMenu = (a: AssessmentStaffSummaryOut, id: string) => {
    if (id === "restore") void restore(a);
    else if (id === "edit") router.push(editHref(a.id));
    else if (id === "unpublish") flow.requestUnpublish(a.id, titleOf(a), a.attempt_counts);
    else if (id === "publish") void flow.publish(a.id);
    else if (id === "delete") { setActionError(null); setToDelete(a); }
  };

  const available = (a: AssessmentStaffSummaryOut) => {
    if (a.available_from && a.available_until) return `${fmtDateTime(a.available_from)} – ${fmtDateTime(a.available_until)}`;
    if (a.available_from) return t("assessments.list.from", { date: fmtDateTime(a.available_from) });
    if (a.available_until) return t("assessments.list.until", { date: fmtDateTime(a.available_until) });
    return t("assessments.list.always");
  };

  const columns: TableColumn<AssessmentStaffSummaryOut>[] = [
    {
      key: "title", header: t("assessments.list.colTitle"), primary: true,
      cell: (a) => {
        const title = titleOf(a);
        const changes = a.has_unpublished_changes && a.status === "published";
        return (
          <div className="min-w-0">
            {a.deleted_at ? <span className="break-words font-semibold text-slate-900">{title}</span>
              : <Link href={`${base}/${a.id}`} className="break-words font-semibold text-slate-900 hover:text-brand-700">{title}</Link>}
            {a.code && <p className="break-all font-mono text-xs leading-5 text-slate-500" data-testid="assessment-code">{a.code}</p>}
            <p className="mt-0.5 text-xs font-normal leading-5 text-slate-600">
              {t("assessments.list.counts", { items: a.item_count, points: fmtPoints(a.points_possible) })}
              {a.languages.length > 0 && <>{" · "}{a.languages.map((l) => l.toUpperCase()).join(", ")}</>}
              {a.current_version_no !== null && <>{" · "}{t("assessments.list.version", { n: a.current_version_no })}</>}
            </p>
            {(changes || a.has_access_code) && (
              <div className="mt-1 flex flex-wrap gap-1.5">
                {changes && <Badge tone="warning">{t("assessments.list.unpublishedChanges")}</Badge>}
                {a.has_access_code && <Badge tone="info" icon={<KeyRound aria-hidden="true" />}>{t("accommodations.accessCode.badge")}</Badge> /* Phase 7a S5 */}
              </div>
            )}
          </div>
        );
      },
    },
    { key: "status", header: t("assessments.list.colStatus"), nowrap: true, cell: (a) => <AssessmentStatusBadge status={a.status} /> },
    {
      key: "attempts", header: t("assessments.list.colAttempts"), nowrap: true,
      cell: (a) => t("assessments.list.attempts", { inProgress: a.attempt_counts.in_progress, submitted: a.attempt_counts.submitted }),
    },
    { key: "available", header: t("assessments.list.colAvailable"), nowrap: true, hideOnMobile: true, cell: available },
    ...(canEdit ? [{
      key: "actions", header: "", actions: true, align: "right" as const,
      cell: (a: AssessmentStaffSummaryOut) => (
        <OverflowMenu label={t("assessments.list.actionsFor", { title: titleOf(a) })} groups={rowMenu(a)} onSelect={(id) => onRowMenu(a, id)} />
      ),
    }] : []),
  ];

  return (
    <div className="space-y-4">
      {embedded ? (
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="text-xl font-semibold leading-7 text-slate-900">{t("assessments.list.title")}</h2>
          </div>
          <div className="flex items-center gap-2">
            {canEdit && !trash && <Button onClick={() => setCreating(true)}>{t(createKey)}</Button>}
            <OverflowMenu groups={headerMenu} onSelect={onHeaderMenu} />
          </div>
        </div>
      ) : (
        <PageHeader title={listTitle} className="mb-2"
          primaryAction={canEdit && !trash ? <Button onClick={() => setCreating(true)}>{t(createKey)}</Button> : undefined}
          overflow={headerMenu} onOverflow={onHeaderMenu} />
      )}
      <AssessmentError error={error} onRetry={error ? () => load() : undefined} />
      {!toDelete && <AssessmentError error={actionError} />}
      <AssessmentError error={flow.error} />
      <IssueList issues={flow.issues} kind="error" />
      {!trash && (
        <div role="group" aria-label={t("assessments.list.views.label")} data-testid="test-views" className="flex flex-wrap gap-2">
          {STAFF_TEST_VIEWS.map((v) => (
            <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)}
              className={cn("min-h-10 rounded-full border px-3.5 text-sm font-semibold leading-5 transition-colors", focusRing,
                view === v ? "border-navy-800 bg-navy-800 text-white" : "border-slate-200 bg-white text-slate-700 hover:bg-slate-100")}>
              {t(`assessments.list.views.${v}`)}
            </button>
          ))}
        </div>
      )}
      {(items.length > 0 || query) && (
        <SearchInput label={t("assessments.list.search")} value={q} onChange={setQ} containerClassName="w-full sm:max-w-sm" />
      )}
      {loading && items.length === 0 && !error && <LoadingState rows={3} />}
      {!loading && !error && items.length === 0 && query && (
        <EmptyState variant="plain" title={t("assessments.list.noMatches")} />
      )}
      {!loading && !error && items.length === 0 && !query && (trash || view === "all") && (
        <EmptyState mascot="working" title={trash ? t("assessments.list.emptyTrash") : t("assessments.list.empty")}
          description={trash ? undefined : t("teaching.assessmentsEmptyHint")} action={create} />
      )}
      {!loading && !error && items.length === 0 && !query && !trash && view !== "all" && (
        <EmptyState variant="plain" title={t("assessments.list.viewEmpty")} action={view === "published" || view === "drafts" ? create : undefined} />
      )}
      {items.length > 0 && (
        <Table caption={listTitle} density="compact"
          columns={columns} rows={items} rowKey={(a) => a.id} countText={countText(items.length, !!cursor)} />
      )}
      <Pager nextCursor={cursor} loading={loading} onMore={() => load(cursor)} />
      <CreateAssessmentDialog open={creating} courseId={course.id} courseLanguages={course.languages} defaultLanguage={course.default_language}
        onCreated={(a) => { setCreating(false); router.push(editHref(a.id)); }} onCancel={() => setCreating(false)} />
      <ConfirmDialog open={!!toDelete} tone="danger" busy={busy} title={t("assessments.list.deleteTitle")}
        object={toDelete ? titleOf(toDelete) : undefined} effect={t("assessments.list.deleteBody")}
        confirmLabel={t("assessments.list.delete")} onConfirm={() => void remove()} onCancel={() => setToDelete(null)}
        error={actionError ? <AssessmentError error={actionError} /> : undefined} />
      {flow.dialog}
    </div>
  );
}
