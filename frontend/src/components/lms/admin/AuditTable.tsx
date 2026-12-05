"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useTranslation } from "@/lib/i18n/context";
import type { AuditEntryOut, AuditRefOut, Lang } from "@/lib/lms/types";
import { pickLocalized } from "@/lib/lms/localized";
import { fmtApiDate, fmtApiDateTimeShort } from "@/lib/format";
import { Badge, Button, Dialog, Table, type PaginationProps, type TableColumn } from "@/components/ui";
import { focusRing } from "@/components/ui";

/** `t(key)` or null when the dictionary has no such key (the i18n context returns the key itself then). */
function useMaybeT() {
  const { t } = useTranslation();
  return (key: string): string | null => {
    const v = t(key);
    return v === key ? null : v;
  };
}

/** Admin review #1: the label of an audited action; an unknown one reads «Другое действие» (never a crash). */
export function useAuditActionLabel() {
  const { t } = useTranslation();
  const maybe = useMaybeT();
  return (action: string) => maybe(`platformAdmin.auditActions.${action.replace(/\./g, "_")}`) ?? t("platformAdmin.audit.otherAction");
}

function ActionLabel({ action }: { action: string }) {
  const maybe = useMaybeT();
  const { t } = useTranslation();
  const known = maybe(`platformAdmin.auditActions.${action.replace(/\./g, "_")}`);
  if (known) return <>{known}</>;
  return <>{t("platformAdmin.audit.otherAction")} <code className="break-all text-xs font-normal text-slate-500">{action}</code></>;
}

// Admin review #2: the admin page a reference links to
const ADMIN_PATH: Record<string, string> = {
  user: "users", course: "courses", organization: "organizations", access_batch: "access/batches",
};

function refText(ref: AuditRefOut, lang: Lang): string {
  return (ref.title ? pickLocalized(ref.title, lang) : "") || ref.name || "";
}

/** A named object with a link to its admin page; «удалено» when it no longer exists. */
function RefView({ ref_, fallback }: { ref_: AuditRefOut; fallback?: string }) {
  const { t, lang } = useTranslation();
  if (ref_.missing) {
    return <span className="text-slate-500">{fallback ? `${fallback} · ` : ""}{t("platformAdmin.audit.deleted")}</span>;
  }
  const text = refText(ref_, lang) || fallback || "—";
  const path = ref_.link_kind ? ADMIN_PATH[ref_.link_kind] : undefined;
  if (path && ref_.link_id) {
    return (
      <Link href={`/${lang}/admin/${path}/${encodeURIComponent(ref_.link_id)}`}
        className={`break-words font-medium text-brand-700 hover:underline ${focusRing} rounded`}>{text}</Link>
    );
  }
  return <span className="break-words">{text}</span>;
}

function useTargetTypeLabel() {
  const { t } = useTranslation();
  const maybe = useMaybeT();
  // step 3b S3 (CATALOG_AND_TEACHERS_DESIGN 3.2): an independent teacher's personal organization is named as their own
  // space, never as an organization
  return (e: AuditEntryOut) =>
    e.target_type === "organization" && e.target_kind === "personal"
      ? t("platformAdmin.audit.personalSpace")
      : maybe(`platformAdmin.audit.targetTypes.${e.target_type}`) ?? t("platformAdmin.audit.target");
}

/** The object of an entry: its kind (small) and its name with a link. */
function Target({ e }: { e: AuditEntryOut }) {
  const typeLabel = useTargetTypeLabel();
  return (
    <span className="flex min-w-0 flex-col">
      <span className="text-xs text-slate-500">{typeLabel(e)}</span>
      {e.target_ref ? <RefView ref_={e.target_ref} /> : <span className="break-words text-slate-700">{e.target_id}</span>}
    </span>
  );
}

const DATE_ONLY = /^\d{4}-\d{2}-\d{2}$/;
const DATE_TIME = /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}/;

const isEmpty = (v: unknown): boolean =>
  v === null || v === undefined || v === "" ||
  (Array.isArray(v) && v.length === 0) ||
  (typeof v === "object" && !Array.isArray(v) && Object.keys(v as object).length === 0);

/** Admin review #2: the details of an entry as labelled rows in the UI language; raw JSON only for developers. */
function DetailRows({ e }: { e: AuditEntryOut }) {
  const { t, lang } = useTranslation();
  const maybe = useMaybeT();
  const keyLabel = (k: string) => maybe(`platformAdmin.audit.detailKeys.${k}`);
  const value = (k: string, v: unknown): React.ReactNode => {
    const ref = e.detail_refs?.[k];
    if (ref) return <RefView ref_={ref} />;
    if (typeof v === "boolean") return v ? t("platformAdmin.yes") : t("platformAdmin.no");
    if (typeof v === "number") return v.toLocaleString(lang);
    if (typeof v === "string") {
      if (k === "acting_as") return maybe(`platformAdmin.audit.actingAsOptions.${v}`) ?? v;
      if (k === "role") return maybe(`organizations.roles.${v}`) ?? v;
      if (DATE_TIME.test(v)) return fmtApiDateTimeShort(v, lang) || v;
      if (DATE_ONLY.test(v)) return fmtApiDate(v, lang) || v;
      return v;
    }
    if (Array.isArray(v)) {
      return v.every((x) => typeof x !== "object" || x === null)
        ? v.filter((x) => !isEmpty(x)).map((x) => value("", x)).reduce<React.ReactNode[]>((a, x, i) => (i ? [...a, ", ", x] : [x]), [])
        : <code className="break-all text-xs">{JSON.stringify(v)}</code>;
    }
    if (v && typeof v === "object") {
      const rows = Object.entries(v as Record<string, unknown>).filter(([, x]) => !isEmpty(x));
      return (
        <ul className="space-y-0.5">
          {rows.map(([kk, x]) => (
            <li key={kk}><span className="text-slate-500">{keyLabel(kk) ?? kk}:</span> {value(kk, x)}</li>
          ))}
        </ul>
      );
    }
    return String(v);
  };
  const rows = Object.entries(e.details ?? {}).filter(([, v]) => !isEmpty(v));
  return (
    <>
      <dl className="grid grid-cols-1 gap-x-4 gap-y-0.5 text-sm sm:gap-y-2 sm:grid-cols-[minmax(8rem,auto)_1fr]">
        <dt className="mt-2 font-medium text-slate-500 first:mt-0 sm:mt-0">{t("platformAdmin.audit.target")}</dt>
        <dd className="min-w-0"><Target e={e} /></dd>
        {e.reason && (<>
          <dt className="mt-2 font-medium text-slate-500 first:mt-0 sm:mt-0">{t("platformAdmin.audit.reason")}</dt>
          <dd className="min-w-0 break-words text-slate-800">{e.reason}</dd>
        </>)}
        {rows.map(([k, v]) => (
          <React.Fragment key={k}>
            <dt className="mt-2 font-medium text-slate-500 first:mt-0 sm:mt-0">{keyLabel(k) ?? <code className="text-xs">{k}</code>}</dt>
            <dd className="min-w-0 break-words text-slate-800">{value(k, v)}</dd>
          </React.Fragment>
        ))}
      </dl>
      {rows.length === 0 && <p className="mt-2 text-sm text-slate-500">{t("platformAdmin.audit.noDetails")}</p>}
      <details className="mt-4">
        <summary className={`inline-flex min-h-11 cursor-pointer items-center rounded text-xs font-medium text-slate-500 sm:min-h-0 ${focusRing}`}>
          {t("platformAdmin.audit.devToggle")}
        </summary>
        <pre className="mt-2 max-h-[40vh] overflow-auto whitespace-pre-wrap break-all rounded-lg bg-slate-50 p-3 text-xs leading-5 text-slate-700">
          {JSON.stringify({ action: e.action, target_type: e.target_type, target_id: e.target_id, details: e.details ?? null }, null, 2)}
        </pre>
      </details>
    </>
  );
}

/**
 * Audit entries as a `Table` (Phase 6b S5b): stacked cards on phones (action, when, who, reason). Admin review 2026-12:
 * every action has a label, the object is named with a link to its admin page, and «Детали» opens labelled rows.
 */
export function AuditTable({ entries, loading, error, empty, pagination, countText, caption }: {
  entries: AuditEntryOut[];
  loading?: boolean;
  error?: React.ReactNode;
  empty?: React.ReactNode;
  pagination?: PaginationProps;
  countText?: string;
  caption?: string;
}) {
  const { t, lang } = useTranslation();
  const label = useAuditActionLabel();
  const [open, setOpen] = useState<AuditEntryOut | null>(null);
  const detailsButton = (e: AuditEntryOut) => (
    <Button variant="link" size="sm" aria-haspopup="dialog" onClick={() => setOpen(e)}>{t("platformAdmin.audit.details")}</Button>
  );
  const columns: TableColumn<AuditEntryOut>[] = [
    {
      // Item 4 (ADMIN_ORGS_DESIGN §2.4): a platform admin acting inside an organization gets a small neutral badge
      key: "action", header: t("platformAdmin.audit.action"), primary: true,
      cell: (e) => (
        <>
          <ActionLabel action={e.action} />
          {e.details?.acting_as === "platform_admin" && (
            <Badge tone="neutral" className="ml-2 align-middle font-normal">{t("platformAdmin.audit.actingAs")}</Badge>
          )}
        </>
      ),
    },
    { key: "when", header: t("platformAdmin.audit.when"), nowrap: true, cell: (e) => fmtApiDateTimeShort(e.created_at, lang) },
    { key: "actor", header: t("platformAdmin.audit.actor"), cell: (e) => <span className="break-words">{e.actor.display_name || e.actor.email}</span> },
    { key: "target", header: t("platformAdmin.audit.target"), cell: (e) => <Target e={e} /> },
    { key: "reason", header: t("platformAdmin.audit.reason"), hideInCard: (e) => !e.reason, cell: (e) => <span className="break-words">{e.reason || "—"}</span> },
    {
      // Phase 6b S11b (UX 7): the details open in a dialog from a "Details" button instead of a blob in the row.
      key: "details", header: t("platformAdmin.audit.details"), nowrap: true, actions: true,
      cell: (e) => detailsButton(e),
    },
  ];
  return (
    <>
    <Table
      caption={caption ?? t("platformAdmin.audit.title")}
      columns={columns}
      rows={entries}
      rowKey={(e) => e.id}
      loading={loading}
      error={error}
      empty={empty}
      pagination={pagination}
      countText={countText}
    />
    <Dialog open={!!open} onClose={() => setOpen(null)} size="lg"
      title={open ? label(open.action) : ""}
      description={open ? `${fmtApiDateTimeShort(open.created_at, lang)} · ${open.actor.display_name || open.actor.email}` : undefined}
      footer={<Button variant="secondary" onClick={() => setOpen(null)}>{t("ui.close")}</Button>}>
      {open && <DetailRows e={open} />}
    </Dialog>
    </>
  );
}
