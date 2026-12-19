"use client";

import React, { useCallback, useEffect, useState } from "react";
import { PlusIcon } from "@phosphor-icons/react/dist/csr/Plus";
import { useTranslation } from "@/lib/i18n/context";
import { deleteDepartment, listDepartments, type DepartmentOut } from "@/lib/lms/organizations";
import { Button, ConfirmDialog, LoadingState, PageHeader, toast } from "@/components/ui";
import { useOrg } from "@/components/lms/org/OrgShell";
import { DepartmentDialog, type DepartmentDialogMode } from "@/components/lms/org/DepartmentDialog";
import { DepartmentTree, type DepartmentAction } from "@/components/lms/org/DepartmentTree";
import { LoadError, OrgError } from "@/components/lms/org/OrgUi";

/** Phase 9 S2 (PHASE_9_DESIGN 4.1, 8.1): the department tree of the organization (or of a department). */
export default function OrgDepartmentsPage() {
  const { t } = useTranslation();
  const { org, readOnly, crumbs, reload } = useOrg();
  const [rows, setRows] = useState<DepartmentOut[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [dialog, setDialog] = useState<DepartmentDialogMode | null>(null);
  const [toDelete, setToDelete] = useState<DepartmentOut | null>(null);
  const [busy, setBusy] = useState(false);
  const [deleteError, setDeleteError] = useState<unknown>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      setRows(await listDepartments(org.id));
    } catch (e) {
      setError(e);
    }
  }, [org.id]);
  useEffect(() => { void load(); }, [load]);

  const personal = org.kind === "personal";
  const canCreate = !readOnly && !personal && org.depth < 2;
  const onAction = (action: DepartmentAction, d: DepartmentOut) => {
    if (action === "create") setDialog({ kind: "create", parentId: d.id });
    else if (action === "rename") setDialog({ kind: "rename", dept: d });
    else if (action === "move") setDialog({ kind: "move", dept: d });
    else { setDeleteError(null); setToDelete(d); }
  };
  const remove = async () => {
    if (!toDelete) return;
    setBusy(true);
    setDeleteError(null);
    try {
      await deleteDepartment(org.id, toDelete.id);
      setToDelete(null);
      toast.success(t("departments.deleted"));
      await load();
      void reload();
    } catch (e) {
      setDeleteError(e);
    } finally {
      setBusy(false);
    }
  };

  const createButton = (
    <Button disabled={!canCreate} leftIcon={<PlusIcon aria-hidden="true" className="h-4 w-4" />}
      onClick={() => setDialog({ kind: "create", parentId: org.id })}>{t("departments.create")}</Button>
  );
  return (
    <div>
      <PageHeader title={t("departments.title")}
        breadcrumbs={crumbs({ label: t("departments.nav") })} primaryAction={personal ? undefined : createButton} />
      {error && !rows ? <LoadError error={error} onRetry={load} /> : !rows ? <LoadingState label={t("lms.common.loading")} /> : (
        // R8 (O3): the list starts with the organization itself; alone it is no list, so the page shows just the
        // create action (in the header), or one status line where nothing can be created here
        rows.length > 1 ? <DepartmentTree rows={rows} readOnly={readOnly || personal} onAction={onAction} />
          : canCreate ? null : <p className="text-sm text-slate-600">{t("departments.empty")}</p>
      )}
      <DepartmentDialog mode={dialog} orgId={org.id} rows={rows ?? []} onClose={() => setDialog(null)}
        onDone={(kind) => {
          setDialog(null);
          toast.success(t(kind === "create" ? "departments.created" : "departments.saved"));
          void load();
        }} />
      <ConfirmDialog open={!!toDelete} tone="danger" busy={busy} title={t("departments.deleteTitle")} object={toDelete?.name}
        effect={t("departments.deleteBody")} confirmLabel={t("departments.delete")} onConfirm={() => void remove()}
        onCancel={() => setToDelete(null)} error={deleteError ? <OrgError error={deleteError} /> : undefined} />
    </div>
  );
}
