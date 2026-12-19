"use client";

import React, { useEffect, useRef, useState } from "react";
import { useTranslation } from "@/lib/i18n/context";
import { PageHeader } from "@/components/ui";
import { useOrg } from "@/components/lms/org/OrgShell";
import { RosterImportWizard } from "@/components/lms/org/RosterImportWizard";
import { RosterImportHistory, type RosterImportHistoryHandle } from "@/components/lms/org/RosterImportHistory";
import { listDepartments } from "@/lib/lms/organizations";

/** Phase 9 (PHASE_9_DESIGN 4.4, 8.1): roster import in the org area; teacher imports may target a department of the
 * subtree. R8: the import history under the form (reloaded after each check or apply). */
export default function OrgRosterImportPage() {
  const { t } = useTranslation();
  const { org, readOnly, crumbs } = useOrg();
  const [departments, setDepartments] = useState<{ id: string; name: string }[]>([]);
  const history = useRef<RosterImportHistoryHandle>(null);
  useEffect(() => {
    let alive = true;
    // The list starts with the organization itself; the wizard offers it as its default ("this organization").
    listDepartments(org.id)
      .then((rows) => { if (alive) setDepartments(rows.filter((d) => d.id !== org.id).map((d) => ({ id: d.id, name: d.name }))); })
      .catch(() => { if (alive) setDepartments([]); });
    return () => { alive = false; };
  }, [org.id]);
  return (
    <div>
      <PageHeader title={t("organizations.org.rosterImport")} breadcrumbs={crumbs({ label: t("organizations.org.rosterImport") })} />
      <RosterImportWizard orgId={org.id} readOnly={readOnly} departments={departments} onChange={() => history.current?.reload()} />
      <RosterImportHistory ref={history} orgId={org.id} />
    </div>
  );
}
