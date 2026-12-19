"use client";

// Staff redesign R8 (R1 linkage gap): the organization's roster import history (`GET /org/{id}/roster-imports`, cursor
// pages, newest first) under the import form. Hidden while there is none (UI contract §5.2). A row opens the import's
// masked report (`GET /org/{id}/roster-imports/{importId}`).
import React, { useCallback, useImperativeHandle } from "react";
import Link from "next/link";
import { useTranslation } from "@/lib/i18n/context";
import { fmtApiDateTimeShort } from "@/lib/format";
import { listRosterImports, type RosterImport } from "@/lib/lms/invitations";
import { Badge, Table, type TableColumn } from "@/components/ui";
import { useCursorList } from "@/components/lms/admin/useCursorList";
import { MoreError, useTableState } from "@/components/lms/admin/ListParts";

export interface RosterImportHistoryHandle { reload: () => void }

/** Rows that reached people (invited or added) and rows that did not (invalid or failed); a check sends nothing. */
export const rosterDone = (r: RosterImport) => r.status === "dry_run" ? null : (r.counts.invited ?? 0) + (r.counts.added ?? 0);
export const rosterProblems = (r: RosterImport) => (r.counts.invalid ?? 0) + (r.counts.failed ?? 0);

/** The state of an import: a chip only for the exceptions (partial, failed). */
export function RosterStatus({ status }: { status: RosterImport["status"] }) {
  const { t } = useTranslation();
  const label = t(`rosterImport.history.status.${status}`);
  if (status === "partial") return <Badge tone="warning">{label}</Badge>;
  if (status === "failed") return <Badge tone="danger">{label}</Badge>;
  return <span className="text-slate-700">{label}</span>;
}

export const RosterImportHistory = React.forwardRef<RosterImportHistoryHandle, { orgId: string }>(function RosterImportHistory({ orgId }, ref) {
  const { lang, t } = useTranslation();
  const list = useCursorList(useCallback((cursor: string | null) => listRosterImports(orgId, { cursor }), [orgId]));
  useImperativeHandle(ref, () => ({ reload: () => void list.reload() }), [list]);
  const state = useTableState(list);
  if (!list.error && !list.loading && list.items.length === 0) return null;
  if (list.loading && list.items.length === 0) return null; // no skeleton for a section that may stay hidden

  const dash = <span className="text-slate-500">—</span>;
  const columns: TableColumn<RosterImport>[] = [
    {
      key: "file", header: t("rosterImport.history.file"), primary: true,
      cell: (r) => (
        <Link href={`/${lang}/org/${orgId}/roster-import/${r.id}`} className="break-all font-semibold text-brand-700 hover:underline">
          {r.file_name}
        </Link>
      ),
    },
    { key: "date", header: t("rosterImport.history.date"), nowrap: true, cell: (r) => fmtApiDateTimeShort(r.created_at, lang) },
    { key: "kind", header: t("rosterImport.history.kind"), cell: (r) => t(`rosterImport.history.kinds.${r.kind}`) },
    { key: "rows", header: t("rosterImport.history.rows"), align: "right", nowrap: true, cell: (r) => r.row_count },
    { key: "done", header: t("rosterImport.history.done"), align: "right", nowrap: true, cell: (r) => rosterDone(r) ?? dash },
    { key: "problems", header: t("rosterImport.history.problems"), align: "right", nowrap: true, cell: (r) => rosterProblems(r) || dash },
    { key: "status", header: t("rosterImport.history.state"), cell: (r) => <RosterStatus status={r.status} /> },
    {
      key: "who", header: t("rosterImport.history.who"),
      cell: (r) => r.created_by ? <span className="break-words">{r.created_by.display_name || r.created_by.email}</span> : dash,
    },
  ];
  return (
    <section aria-labelledby="roster-history" className="mt-10" data-testid="roster-history">
      <h2 id="roster-history" className="mb-2 text-base font-semibold text-slate-900">{t("rosterImport.history.title")}</h2>
      <Table caption={t("rosterImport.history.title")} density="compact" columns={columns} rows={list.items} rowKey={(r) => r.id} {...state} />
      <MoreError list={list} />
    </section>
  );
});
