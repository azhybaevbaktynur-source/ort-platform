"use client";

import React, { useCallback, useState } from "react";
import Link from "next/link";
import { useTranslation } from "@/lib/i18n/context";
import { listUsers } from "@/lib/lms/admin";
import type { AdminUserOut, TeacherStatus } from "@/lib/lms/types";
import { isSystemAccount } from "@/lib/lms/organizations";
import { fmtApiDate } from "@/lib/format";
import { Checkbox, EmptyState, FilterBar, PageHeader, STAFF_WIDTH, Select, Table, type TableColumn } from "@/components/ui";
import { UserStatusBadge } from "@/components/lms/admin/UserStatusBadge";
import { SystemAccountBadge } from "@/components/lms/org/OrgUi";
import { useAdminCrumbs } from "@/components/lms/admin/AdminShell";
import { useCursorList, useDebounced } from "@/components/lms/admin/useCursorList";
import { MoreError, useTableState } from "@/components/lms/admin/ListParts";

const STATUSES: (TeacherStatus | "")[] = ["", "none", "pending", "approved", "revoked"];

/**
 * Users (admin M2): a `Table` that becomes cards on phones (name + email, teacher status, account badges,
 * created). Block / unblock moved to the user's page so the list stays calm.
 */
export default function AdminUsersPage() {
  const { lang, t } = useTranslation();
  const crumbs = useAdminCrumbs();
  const [input, setInput] = useState("");
  const q = useDebounced(input);
  const [status, setStatus] = useState<TeacherStatus | "">("");
  const [disabledOnly, setDisabledOnly] = useState(false);
  // S4 filters: never-confirmed accounts, platform admins, people with exam access now
  const [unverified, setUnverified] = useState(false);
  const [adminsOnly, setAdminsOnly] = useState(false);
  const [withAccess, setWithAccess] = useState(false);
  const fetchPage = useCallback(
    (cursor: string | null) => listUsers({
      q, teacher_status: status, disabled: disabledOnly ? true : undefined, cursor,
      email_unverified: unverified || undefined, platform_admin: adminsOnly || undefined, has_access: withAccess || undefined,
    }),
    [q, status, disabledOnly, unverified, adminsOnly, withAccess],
  );
  const list = useCursorList(fetchPage);
  const state = useTableState(list);

  const dash = <span className="text-slate-500">—</span>;
  const columns: TableColumn<AdminUserOut>[] = [
    {
      key: "user", header: t("platformAdmin.users.user"), primary: true,
      cell: (u) => (
        <>
          <Link href={`/${lang}/admin/users/${u.id}`} className="break-words font-semibold text-brand-700 hover:underline max-sm:after:absolute max-sm:after:inset-0 max-sm:after:rounded-2xl max-sm:after:content-['']">{u.display_name || u.email}</Link>
          <span className="block break-all text-sm font-normal text-slate-600">{u.email}</span>
        </>
      ),
    },
    // R8 (A3): a chip only on exceptions; an approved teacher is plain text, no teacher role and an active account show
    // nothing
    {
      key: "teacher", header: t("platformAdmin.users.teacherStatus"),
      cell: (u) => u.teacher_status === "none" ? dash
        : u.teacher_status === "approved" ? <span className="text-slate-700">{t("platformAdmin.teacherStatus.approved")}</span>
        : <UserStatusBadge kind="teacher" status={u.teacher_status} />,
    },
    {
      key: "account", header: t("platformAdmin.users.account"),
      cell: (u) => {
        const system = isSystemAccount(u); // Phase 6 S4 (admin M5)
        if (!system && !u.is_platform_admin && !u.disabled_at) return dash;
        return (
          <span className="inline-flex flex-wrap items-center justify-end gap-1 sm:justify-start">
            {system && <SystemAccountBadge />}
            {u.is_platform_admin && <UserStatusBadge kind="account" status="admin" />}
            {u.disabled_at && <UserStatusBadge kind="account" status="disabled" />}
          </span>
        );
      },
    },
    { key: "created", header: t("platformAdmin.users.created"), nowrap: true, cell: (u) => fmtApiDate(u.created_at, lang) },
    { key: "login", header: t("platformAdmin.users.lastLogin"), nowrap: true, cell: (u) => u.last_login_at ? fmtApiDate(u.last_login_at, lang) : <span className="text-slate-500">{t("platformAdmin.users.neverLoggedIn")}</span> },
  ];
  const filtered = !!(q || status || disabledOnly || unverified || adminsOnly || withAccess);
  return (
    <div className={`w-full ${STAFF_WIDTH.list}`}>
      <PageHeader title={t("platformAdmin.users.title")} breadcrumbs={crumbs({ label: t("platformAdmin.users.title") })} />
      <Table
        caption={t("platformAdmin.users.title")}
        density="compact"
        columns={columns}
        rows={list.items}
        rowKey={(u) => u.id}
        // phones: the whole stacked card opens the person (the name link stretches over it)
        rowClassName={() => "max-sm:relative"}
        {...state}
        search={
          <FilterBar
            search={{ value: input, onChange: setInput, label: t("lms.common.search"), placeholder: t("platformAdmin.users.searchPlaceholder") }}
            canReset={filtered} onReset={() => { setInput(""); setStatus(""); setDisabledOnly(false); setUnverified(false); setAdminsOnly(false); setWithAccess(false); }}
          >
            <Select label={t("platformAdmin.users.teacherStatus")} value={status} onChange={(e) => setStatus(e.target.value as TeacherStatus | "")}
              options={STATUSES.map((s) => ({ value: s, label: s ? t(`platformAdmin.teacherStatus.${s}`) : t("platformAdmin.users.anyStatus") }))} />
            {/* phones: the four filters two per row; from `sm` the wrapper is gone and they sit in the bar as before */}
            <div className="grid grid-cols-2 gap-x-3 sm:contents sm:[&>*]:min-w-[12rem]">
              <Checkbox label={t("platformAdmin.users.disabledOnly")} checked={disabledOnly} onChange={(e) => setDisabledOnly(e.target.checked)} />
              <Checkbox label={t("platformAdmin.users.filterUnverified")} checked={unverified} onChange={(e) => setUnverified(e.target.checked)} />
              <Checkbox label={t("platformAdmin.users.filterAdmins")} checked={adminsOnly} onChange={(e) => setAdminsOnly(e.target.checked)} />
              <Checkbox label={t("platformAdmin.users.filterAccess")} checked={withAccess} onChange={(e) => setWithAccess(e.target.checked)} />
            </div>
          </FilterBar>
        }
        empty={<EmptyState title={t("platformAdmin.users.empty")} />}
      />
      <MoreError list={list} />
    </div>
  );
}
