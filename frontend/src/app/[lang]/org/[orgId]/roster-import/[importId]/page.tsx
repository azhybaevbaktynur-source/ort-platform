"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { useTranslation } from "@/lib/i18n/context";
import { fmtApiDateTimeShort } from "@/lib/format";
import { getRosterImport, type RosterImport } from "@/lib/lms/invitations";
import { EmptyState, LoadingState, PageHeader, Table } from "@/components/ui";
import { useOrg } from "@/components/lms/org/OrgShell";
import { LoadError } from "@/components/lms/org/OrgUi";
import { RosterCountsList, useRosterReportColumns } from "@/components/lms/org/RosterImportWizard";
import { RosterStatus } from "@/components/lms/org/RosterImportHistory";

/** Staff redesign R8: one roster import of the history (`GET /org/{id}/roster-imports/{importId}`): when, who, what
 * kind, its state and counts, and the masked per-row report (the raw addresses are never stored). Read-only. */
export default function OrgRosterImportDetailPage() {
  const { lang, t } = useTranslation();
  const { org, crumbs } = useOrg();
  const { importId } = useParams<{ importId: string }>();
  const columns = useRosterReportColumns();
  const [row, setRow] = useState<RosterImport | null>(null);
  const [error, setError] = useState<unknown>(null);
  const load = useCallback(async () => {
    setError(null);
    try {
      setRow(await getRosterImport(org.id, importId));
    } catch (e) {
      setError(e);
    }
  }, [org.id, importId]);
  useEffect(() => { void load(); }, [load]);

  const listCrumb = { label: t("organizations.org.rosterImport"), href: `/${lang}/org/${org.id}/roster-import` };
  if (!row) {
    return (
      <div>
        <PageHeader title={t("rosterImport.history.title")} breadcrumbs={crumbs(listCrumb)} />
        {(error as { status?: number } | null)?.status === 404 ? <EmptyState title={t("rosterImport.history.notFound")} />
          : error ? <LoadError error={error} onRetry={load} /> : <LoadingState label={t("lms.common.loading")} />}
      </div>
    );
  }
  const who = row.created_by ? row.created_by.display_name || row.created_by.email : null;
  return (
    <div>
      <PageHeader title={row.file_name} breadcrumbs={crumbs(listCrumb, { label: row.file_name })}>
        <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-slate-600" data-testid="roster-import-meta">
          <span>{fmtApiDateTimeShort(row.created_at, lang)}</span>
          {who && <span>· {who}</span>}
          <span>· {t(`rosterImport.history.kinds.${row.kind}`)}</span>
          <span>· {t("rosterImport.history.rowsN", { n: row.row_count })}</span>
          <span>·</span><RosterStatus status={row.status} />
        </p>
      </PageHeader>
      <RosterCountsList counts={row.counts} applied={row.status !== "dry_run"} />
      {row.report.length > 0 && (
        <Table caption={t("rosterImport.rows.caption")} columns={columns} rows={row.report} rowKey={(r) => String(r.line)} className="mt-4" />
      )}
    </div>
  );
}
