"use client";

import React, { Suspense, useCallback, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useTranslation } from "@/lib/i18n/context";
import { listAdminCourses } from "@/lib/lms/admin";
import type { AdminCourseOut } from "@/lib/lms/types";
import { pickLocalized } from "@/lib/lms/localized";
import { isSystemAccount } from "@/lib/lms/organizations";
import { Badge, Checkbox, EmptyState, FilterBar, PageHeader, STAFF_WIDTH, Select, Table, type TableColumn } from "@/components/ui";
import { useAdminCrumbs } from "@/components/lms/admin/AdminShell";
import { useCursorList, useDebounced } from "@/components/lms/admin/useCursorList";
import { MoreError, useTableState } from "@/components/lms/admin/ListParts";
import { CourseStatusBadge, SystemAccountBadge } from "@/components/lms/org/OrgUi";
import { LISTING_TONE } from "@/lib/lms/listing";

const STATUSES = ["draft", "published", "concluded"];

export default function AdminCoursesPage() {
  return (
    <Suspense fallback={null}>
      <AdminCourses />
    </Suspense>
  );
}

function AdminCourses() {
  const { lang, t } = useTranslation();
  const crumbs = useAdminCrumbs();
  const [input, setInput] = useState("");
  const q = useDebounced(input);
  const [deleted, setDeleted] = useState(false);
  // step 3b S3: the person page's «Преподавание» card links here with `?owner_id=` (one teacher's courses)
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const ownerId = params.get("owner_id") || undefined;
  // admin review #13: the status and catalog filters live in the URL query
  const rawStatus = params.get("status");
  const status = rawStatus && STATUSES.includes(rawStatus) ? rawStatus : "";
  const rawCatalog = params.get("catalog");
  const catalog = rawCatalog === "in" || rawCatalog === "out" ? rawCatalog : "";
  const replaceQuery = (next: URLSearchParams) => {
    const qs = next.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname);
  };
  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(params.toString());
    if (value) next.set(key, value); else next.delete(key);
    replaceQuery(next);
  };
  const fetchPage = useCallback((cursor: string | null) => listAdminCourses({
    q, deleted: deleted ? true : undefined, owner_id: ownerId, status: status || undefined,
    catalog: catalog === "in" ? true : catalog === "out" ? false : undefined, cursor,
  }), [q, deleted, ownerId, status, catalog]);
  const list = useCursorList(fetchPage);
  const state = useTableState(list);

  const columns: TableColumn<AdminCourseOut>[] = [
    {
      key: "course", header: t("platformAdmin.courses.course"), primary: true,
      cell: (c) => <Link href={`/${lang}/admin/courses/${c.id}`} className="break-words font-semibold text-brand-700 hover:underline">{pickLocalized(c.title, lang, "en") || c.id}</Link>,
    },
    {
      key: "owner", header: t("platformAdmin.courses.owner"),
      cell: (c) => (
        <span className="inline-flex flex-wrap items-center justify-end gap-1.5 sm:justify-start">
          <span className="break-words">{c.owner.display_name || c.owner.email}</span>
          {isSystemAccount(c.owner) && <SystemAccountBadge />}
        </span>
      ),
    },
    {
      key: "org", header: t("platformAdmin.courses.organization"),
      cell: (c) => c.organization
        ? <Link href={`/${lang}/admin/organizations/${c.organization.id}`} className="break-words text-brand-700 hover:underline">{c.organization.name}</Link>
        : <span className="text-slate-500">—</span>,
    },
    // R8 (A3): a chip only on exceptions; a published course is plain text
    {
      key: "status", header: t("platformAdmin.courses.status"),
      cell: (c) => c.status === "published" ? <span className="text-slate-700">{t("courses.status.published")}</span> : <CourseStatusBadge status={c.status} />,
    },
    { key: "students", header: t("platformAdmin.courses.students"), align: "right", cell: (c) => c.active_student_count },
    {
      key: "flags", header: t("platformAdmin.courses.flags"),
      // step 3b S2: the catalog listing state (anything but `off`) next to the trash flag
      cell: (c) => {
        const listing = c.listing && c.listing.state !== "off" ? c.listing.state : null;
        return (!c.deleted_at && !listing) ? <span className="text-slate-500">—</span> : (
          <span className="inline-flex flex-wrap justify-end gap-1 sm:justify-start">
            {c.deleted_at && <Badge tone="danger">{t("platformAdmin.courses.deleted")}</Badge>}
            {/* admin review #19: a listed draft is in the catalog only after it is published */}
            {/* R8 (A3): the normal "listed" states are quiet text; pending, declined and blocked keep their chip */}
            {listing && (listing === "listed"
              ? <span className="text-sm text-slate-700">{c.status !== "published" ? t("platformAdmin.catalog.listedAfterPublish") : t(`catalog.listing.states.${listing}`)}</span>
              : <Badge tone={LISTING_TONE[listing]}>{t(`catalog.listing.states.${listing}`)}</Badge>)}
          </span>
        );
      },
    },
  ];
  const filtered = !!(q || deleted || status || catalog);
  return (
    <div className={`w-full ${STAFF_WIDTH.list}`}>
      <PageHeader title={t("platformAdmin.courses.title")} breadcrumbs={crumbs({ label: t("platformAdmin.courses.title") })} />
      {ownerId && (
        <p className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-slate-700">
          {t("platformAdmin.courses.ownerFilter")}
          <Link href={`/${lang}/admin/users/${encodeURIComponent(ownerId)}`} className="inline-flex min-h-11 items-center font-medium text-brand-700 hover:underline sm:min-h-0">{t("platformAdmin.courses.ownerFilterPerson")}</Link>
          <Link href={`/${lang}/admin/courses`} className="inline-flex min-h-11 items-center font-medium text-brand-700 hover:underline sm:min-h-0">{t("platformAdmin.courses.ownerFilterReset")}</Link>
        </p>
      )}
      <Table
        caption={t("platformAdmin.courses.title")}
        density="compact"
        columns={columns}
        rows={list.items}
        rowKey={(c) => c.id}
        {...state}
        search={
          <FilterBar
            search={{ value: input, onChange: setInput, label: t("lms.common.search"), placeholder: t("platformAdmin.courses.searchPlaceholder") }}
            canReset={filtered} onReset={() => { setInput(""); setDeleted(false); const next = new URLSearchParams(params.toString()); next.delete("status"); next.delete("catalog"); replaceQuery(next); }}
          >
            <Select label={t("platformAdmin.courses.status")} value={status} onChange={(e) => setParam("status", e.target.value)}
              options={[{ value: "", label: t("platformAdmin.courses.anyStatus") }, ...STATUSES.map((v) => ({ value: v, label: t(`courses.status.${v}`) }))]} />
            <Select label={t("platformAdmin.courses.listing")} value={catalog} onChange={(e) => setParam("catalog", e.target.value)}
              options={[{ value: "", label: t("platformAdmin.courses.anyCatalog") }, { value: "in", label: t("platformAdmin.courses.inCatalog") }, { value: "out", label: t("platformAdmin.courses.notInCatalog") }]} />
            <Checkbox label={t("platformAdmin.courses.deletedOnly")} checked={deleted} onChange={(e) => setDeleted(e.target.checked)} />
          </FilterBar>
        }
        empty={<EmptyState title={t("platformAdmin.courses.empty")} />}
      />
      <MoreError list={list} />
    </div>
  );
}
