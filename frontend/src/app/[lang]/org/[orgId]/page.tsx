"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { UserPlusIcon } from "@phosphor-icons/react/dist/csr/UserPlus";
import { useTranslation } from "@/lib/i18n/context";
import { listOrgInvitations, type InvitationOut } from "@/lib/lms/invitations";
import { listOrgCourses, type OrgCourseOut } from "@/lib/lms/organizations";
import { getOrgAnalytics } from "@/lib/lms/analytics";
import { pickLocalized } from "@/lib/lms/localized";
import { fmtApiDate } from "@/lib/format";
import { Button, LinkButton, PageHeader, Table, type TableColumn } from "@/components/ui";
import { useOrg } from "@/components/lms/org/OrgShell";
import { InviteDialog, toastInvitationSent } from "@/components/lms/org/InviteDialog";
import { OrgBadge, OrgError } from "@/components/lms/org/OrgUi";
import { UsageByDepartment } from "@/components/lms/org/UsageTiles";
import { FigureStrip, type Figure } from "@/components/lms/admin/FigureStrip";

const COURSES_SHOWN = 8;

/**
 * Organization overview (staff redesign R8, O1): the figures in one strip without icon tiles (work waiting for review
 * from the organization's analytics), the organization's courses with their teacher and students, the per-department
 * roll-up (hidden without departments) and the pending invitations (hidden when there are none).
 */
export default function OrgOverviewPage() {
  const { lang, t } = useTranslation();
  const { org, readOnly, reload } = useOrg();
  const [pending, setPending] = useState<InvitationOut[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [inviting, setInviting] = useState(false);
  const [courses, setCourses] = useState<{ items: OrgCourseOut[]; more: boolean } | null>(null);
  const [coursesError, setCoursesError] = useState<unknown>(null);
  const [waiting, setWaiting] = useState<number | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const page = await listOrgInvitations(org.id, { state: "pending", limit: 5 });
      setPending(page.items.filter((i) => i.state === "pending"));
    } catch (e) {
      setError(e);
    }
  }, [org.id]);
  useEffect(() => { void load(); }, [load]);

  const loadCourses = useCallback(async () => {
    setCoursesError(null);
    try {
      const page = await listOrgCourses(org.id, { limit: COURSES_SHOWN });
      setCourses({ items: page.items, more: !!page.next_cursor });
    } catch (e) {
      setCoursesError(e);
    }
  }, [org.id]);
  useEffect(() => { void loadCourses(); }, [loadCourses]);

  // the analytics aggregate is optional here: without it the strip shows three figures
  useEffect(() => {
    let alive = true;
    getOrgAnalytics(org.id).then((a) => { if (alive) setWaiting(a.submissions.pending_review); }).catch(() => { if (alive) setWaiting(null); });
    return () => { alive = false; };
  }, [org.id]);

  const c = org.usage;
  const base = `/${lang}/org/${org.id}`;
  const figures: Figure[] = [
    { key: "teachers", label: t("organizations.counts.teachers"), value: c.teachers, href: `${base}/teachers` },
    { key: "courses", label: t("organizations.counts.courses"), value: c.courses, href: `${base}/courses` },
    { key: "students", label: t("organizations.counts.students"), value: c.students },
    ...(waiting !== null ? [{ key: "waiting", label: t("analytics.pendingReview"), value: waiting, href: `${base}/analytics` }] : []),
  ];
  const courseColumns: TableColumn<OrgCourseOut>[] = [
    {
      key: "title", header: t("organizations.overview.course"), primary: true,
      cell: (x) => (
        <Link href={`${base}/courses/${x.id}`} className="break-words font-semibold text-brand-700 hover:underline">
          {pickLocalized(x.title, lang) || x.id}
        </Link>
      ),
    },
    { key: "teacher", header: t("organizations.overview.teacher"), cell: (x) => <span className="break-words">{x.owner.display_name || x.owner.email}</span> },
    { key: "students", header: t("organizations.counts.students"), align: "right", nowrap: true, cell: (x) => x.active_student_count },
  ];
  return (
    <div>
      <PageHeader
        title={org.name}
        badge={org.status === "suspended" ? <OrgBadge tone={org.status} labelKey={`organizations.status.${org.status}`} /> : undefined}
        secondaryActions={<LinkButton variant="secondary" href={`${base}/roster-import`}>{t("organizations.org.rosterImport")}</LinkButton>}
        primaryAction={
          <Button disabled={readOnly} leftIcon={<UserPlusIcon aria-hidden="true" className="h-4 w-4" />} onClick={() => setInviting(true)}>
            {t("invitations.inviteTeacher")}
          </Button>
        }
      />
      <FigureStrip items={figures} testId="org-figures" />

      {coursesError ? (
        <div className="mt-8"><OrgError error={coursesError} onRetry={loadCourses} /></div>
      ) : courses && courses.items.length > 0 ? (
        <section aria-labelledby="org-courses" className="mt-8" data-testid="org-overview-courses">
          <h2 id="org-courses" className="mb-2 flex items-baseline gap-2 text-base font-semibold text-slate-900">
            {t("organizations.counts.courses")}<span className="text-sm font-normal tabular-nums text-slate-600">{c.courses}</span>
          </h2>
          <Table caption={t("organizations.counts.courses")} density="compact" columns={courseColumns} rows={courses.items} rowKey={(x) => x.id} />
          {courses.more && (
            <Link href={`${base}/courses`} className="mt-1 inline-flex min-h-11 items-center text-sm font-semibold text-brand-700 hover:underline">
              {t("organizations.overview.allCourses")}
            </Link>
          )}
        </section>
      ) : null}

      {/* Phase 9 S2: per-department roll-up (hidden without departments). */}
      <UsageByDepartment orgId={org.id} />

      {error ? (
        <div className="mt-8"><OrgError error={error} onRetry={load} /></div>
      ) : pending && pending.length > 0 ? (
        <section aria-labelledby="org-invitations" className="mt-8" data-testid="org-overview-invitations">
          <h2 id="org-invitations" className="mb-2 flex items-baseline gap-2 text-base font-semibold text-slate-900">
            {t("invitations.pendingTitle")}<span className="text-sm font-normal tabular-nums text-slate-600">{pending.length}</span>
          </h2>
          <ul className="divide-y divide-slate-200 border-y border-slate-200">
            {pending.map((i) => (
              <li key={i.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-3">
                <span className="min-w-0 break-all font-medium text-slate-900">{i.email}</span>
                <span className="text-sm text-slate-600">{t("invitations.expiresOn", { date: fmtApiDate(i.expires_at, lang) })}</span>
              </li>
            ))}
          </ul>
          <Link href={`${base}/teachers`} className="mt-1 inline-flex min-h-11 items-center text-sm font-semibold text-brand-700 hover:underline">{t("invitations.allLink")}</Link>
        </section>
      ) : null}
      <InviteDialog open={inviting} orgId={org.id} orgName={org.name} onClose={() => setInviting(false)}
        onSent={(inv, email) => { setInviting(false); toastInvitationSent(t, inv, email); void load(); void reload(); }} />
    </div>
  );
}
