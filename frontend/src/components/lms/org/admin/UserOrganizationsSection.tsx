"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useTranslation } from "@/lib/i18n/context";
import {
  addOrganizationMember, listOrganizations, listUserOrganizations, type OrganizationAdminRowOut, type OrgRole,
  type UserOrganizationOut,
} from "@/lib/lms/organizations";
import { fmtApiDate } from "@/lib/format";
import { Button, Dialog, EmptyState, LoadingState, Select, Table, toast, type TableColumn } from "@/components/ui";
import { useCursorList } from "@/components/lms/admin/useCursorList";
import { MoreError, useTableState } from "@/components/lms/admin/ListParts";
import { OrgBadge, OrgError } from "../OrgUi";

const ROLES: OrgRole[] = ["teacher", "org_admin"];

/**
 * Phase 6 S4b, admin user detail (design §3): "Organizations and roles" (GET /platform/users/{id}/organizations)
 * and "Add to organization" (POST /platform/organizations/{id}/members). `readOnly` for system accounts.
 * Admin review #17: "Add to organization" is a dialog opened from the person page's «…» menu (`addOpen`); `defaultRole`
 * is "" for a student account, so a staff role is always an explicit choice.
 */
export function UserOrganizationsSection({ user, readOnly, addOpen = false, onAddClose, defaultRole = "teacher" }: {
  user: { id: string; display_name: string | null; email: string }; readOnly: boolean;
  addOpen?: boolean; onAddClose?: () => void; defaultRole?: OrgRole | "";
}) {
  const { lang, t } = useTranslation();
  const fetchPage = useCallback((cursor: string | null) => listUserOrganizations(user.id, { cursor }), [user.id]);
  const list = useCursorList(fetchPage);
  const state = useTableState(list);
  const [orgs, setOrgs] = useState<OrganizationAdminRowOut[] | null>(null);
  const [orgsError, setOrgsError] = useState<unknown>(null);
  const [orgId, setOrgId] = useState("");
  const [role, setRole] = useState<OrgRole | "">(defaultRole);
  const [busy, setBusy] = useState(false);
  const [dialogError, setDialogError] = useState<unknown>(null);

  const loadOrgs = useCallback(async () => {
    setOrgsError(null);
    try {
      setOrgs((await listOrganizations({ status: "active", limit: 100 })).items);
    } catch (e) {
      setOrgsError(e);
    }
  }, []);
  const open = addOpen && !readOnly;
  useEffect(() => { if (open && orgs === null) void loadOrgs(); }, [open, orgs, loadOrgs]);
  useEffect(() => { if (open) { setOrgId(""); setRole(defaultRole); setDialogError(null); } }, [open, defaultRole]);
  const close = () => { if (!busy) onAddClose?.(); };

  const name = user.display_name || user.email;
  const org = orgs?.find((o) => o.id === orgId) ?? null;
  const add = async () => {
    if (!org || !role) return;
    setBusy(true);
    setDialogError(null);
    try {
      await addOrganizationMember(org.id, user.id, role);
      toast.success(t("organizations.adminUser.added", { name, org: org.name }));
      onAddClose?.();
      await list.reload();
    } catch (e) {
      setDialogError(e);
    } finally {
      setBusy(false);
    }
  };

  const columns: TableColumn<UserOrganizationOut>[] = [
    {
      key: "org", header: t("organizations.fields.organization"), primary: true,
      cell: (m) => <Link href={`/${lang}/admin/organizations/${m.organization_id}`} className="break-words font-semibold text-brand-700 hover:underline">{m.organization_name}</Link>,
    },
    {
      key: "role", header: t("organizations.adminUser.role"),
      cell: (m) => (
        <span className="inline-flex flex-wrap items-center justify-end gap-2 sm:justify-start">
          {t(`organizations.roles.${m.role}`)}
          {m.organization_status !== "active" && <OrgBadge tone={m.organization_status} labelKey={`organizations.status.${m.organization_status}`} />}
        </span>
      ),
    },
    { key: "since", header: t("organizations.members.sinceColumn"), nowrap: true, cell: (m) => fmtApiDate(m.created_at, lang) },
  ];
  return (
    <section aria-labelledby="uo-title" className="mb-6">
      <h2 id="uo-title" className="mb-3 text-lg font-semibold leading-7 text-slate-900">{t("organizations.adminUser.orgsTitle")}</h2>
      {/* step 3b S3: an independent teacher's own space is not an organization (the «Преподавание» card says it) */}
      <Table caption={t("organizations.adminUser.orgsTitle")} columns={columns} rows={list.items.filter((m) => m.organization_kind !== "personal")} rowKey={(m) => m.organization_id}
        {...state} countText={undefined} empty={<EmptyState title={t("organizations.adminUser.orgsEmpty")} />} />
      <MoreError list={list} />

      <Dialog open={open} onClose={close} busy={busy} title={t("organizations.adminUser.addToOrg")} description={name}
        footer={<>
          <Button variant="secondary" disabled={busy} onClick={close}>{t("ui.cancel")}</Button>
          <Button disabled={!org || !role} loading={busy} onClick={() => void add()}>{t("organizations.adminUser.addToOrg")}</Button>
        </>}>
        {orgsError ? <OrgError error={orgsError} onRetry={loadOrgs} /> : orgs === null ? <LoadingState label={t("lms.common.loading")} rows={1} /> : (
          <div className="flex flex-col gap-4">
            <Select label={t("organizations.fields.organization")} value={orgId} onChange={(e) => setOrgId(e.target.value)}
              placeholder={t("organizations.fields.organizationPick")} options={orgs.map((o) => ({ value: o.id, label: o.name }))} />
            <Select label={t("organizations.adminUser.role")} value={role} onChange={(e) => setRole(e.target.value as OrgRole | "")}
              placeholder={defaultRole ? undefined : t("organizations.adminUser.rolePick")}
              hint={defaultRole ? undefined : t("organizations.adminUser.studentRoleHint")}
              options={ROLES.map((r) => ({ value: r, label: t(`organizations.roles.${r}`) }))} />
            {org && role && <p className="text-sm leading-6 text-slate-700">{t("organizations.adminUser.addBody", { name, org: org.name, role: t(`organizations.roles.${role}`) })}</p>}
            {dialogError ? <OrgError error={dialogError} /> : null}
          </div>
        )}
      </Dialog>
    </section>
  );
}
