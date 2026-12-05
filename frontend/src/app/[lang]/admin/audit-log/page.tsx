"use client";

import React, { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useTranslation } from "@/lib/i18n/context";
import { getUser, listAuditActions, listAuditLog, listUsers } from "@/lib/lms/admin";
import { Button, EmptyState, Input, PageHeader, STAFF_WIDTH, Select, UserPicker, type PickedUser } from "@/components/ui";
import { AuditTable } from "@/components/lms/admin/AuditTable";
import { useAdminCrumbs } from "@/components/lms/admin/AdminShell";
import { useCursorList } from "@/components/lms/admin/useCursorList";
import { MoreError, useTableState } from "@/components/lms/admin/ListParts";

// Phase 7b S5: + every target type of the audit CHECK (organizations, invitations, exam templates, assessments)
const TARGET_TYPES = ["", "user", "course", "teacher_request", "enrollment", "organization", "invitation", "exam_template", "assessment"];

const ACTING_AS = ["", "org_admin", "platform_admin"] as const;
type ActingAs = (typeof ACTING_AS)[number];
const DAY_RE = /^\d{4}-\d{2}-\d{2}$/;

// Admin fix round #10: the filters live in the URL (`person`, `action`, `from`, `to`, `target_type`, `acting_as`), so a
// link opens the same entries (the person page's «История» is `?person=<user id>`).
interface Filters { person: string; action: string; from: string; to: string; targetType: string; actingAs: ActingAs }

function fromParams(p: URLSearchParams): Filters {
  const day = (v: string | null) => (v && DAY_RE.test(v) ? v : "");
  const acting = p.get("acting_as") ?? "";
  return {
    person: p.get("person") ?? "", action: p.get("action") ?? "", from: day(p.get("from")), to: day(p.get("to")),
    targetType: TARGET_TYPES.includes(p.get("target_type") ?? "") ? (p.get("target_type") ?? "") : "",
    actingAs: (ACTING_AS as readonly string[]).includes(acting) ? (acting as ActingAs) : "",
  };
}

function toQuery(f: Filters): string {
  const sp = new URLSearchParams();
  if (f.person) sp.set("person", f.person);
  if (f.action) sp.set("action", f.action);
  if (f.from) sp.set("from", f.from);
  if (f.to) sp.set("to", f.to);
  if (f.targetType) sp.set("target_type", f.targetType);
  if (f.actingAs) sp.set("acting_as", f.actingAs);
  const qs = sp.toString();
  return qs ? `?${qs}` : "";
}

/** Every account, disabled ones too (their history matters), by name or email. */
const searchPeople = async (q: string): Promise<PickedUser[]> =>
  (await listUsers({ q, limit: 10 })).items.map((u) => ({ id: u.id, display_name: u.display_name, email: u.email }));

function AuditLog() {
  const { lang, t } = useTranslation();
  const crumbs = useAdminCrumbs();
  const router = useRouter();
  const params = useSearchParams();
  const query = params.toString();
  const applied = useMemo(() => fromParams(new URLSearchParams(query)), [query]);
  // admin review #3: an organization's entries (its page links here); kept as it came, not a form field
  const organizationId = useMemo(() => new URLSearchParams(query).get("organization_id") ?? "", [query]);

  const [draft, setDraft] = useState<Filters>(applied);
  const [person, setPerson] = useState<PickedUser | null>(null);
  const [badRange, setBadRange] = useState(false);
  const [actions, setActions] = useState<string[]>([]);

  // the URL changed (a link, back/forward, Apply): the form shows it; the person's name is read once
  useEffect(() => {
    setDraft(applied);
    setBadRange(false);
    if (!applied.person) { setPerson(null); return; }
    let alive = true;
    setPerson((cur) => (cur?.id === applied.person ? cur : { id: applied.person, display_name: null, email: applied.person }));
    getUser(applied.person)
      .then((u) => { if (alive) setPerson({ id: u.id, display_name: u.display_name, email: u.email }); })
      .catch(() => { /* an unknown id stays shown as it is */ });
    return () => { alive = false; };
  }, [applied]);

  useEffect(() => {
    let alive = true;
    listAuditActions().then((r) => { if (alive) setActions(r.actions); }).catch(() => { if (alive) setActions([]); });
    return () => { alive = false; };
  }, []);

  const actionLabel = useCallback((a: string) => {
    const key = `platformAdmin.auditActions.${a.replace(/\./g, "_")}`;
    const text = t(key);
    return text === key ? a : text;
  }, [t]);
  const actionOptions = useMemo(() => {
    const list = actions.includes(applied.action) || !applied.action ? actions : [...actions, applied.action];
    return [
      { value: "", label: t("platformAdmin.audit.actionAny") },
      ...list.map((a) => ({ value: a, label: actionLabel(a) })).sort((x, y) => x.label.localeCompare(y.label, lang)),
    ];
  }, [actions, applied.action, actionLabel, lang, t]);

  const fetchPage = useCallback(
    (cursor: string | null) => listAuditLog({
      person_id: applied.person, action: applied.action, date_from: applied.from, date_to: applied.to,
      target_type: applied.targetType, acting_as: applied.actingAs, organization_id: organizationId, cursor,
    }),
    [applied, organizationId],
  );
  const list = useCursorList(fetchPage);
  const state = useTableState(list);

  const go = (f: Filters) => {
    const keepOrg = organizationId ? `${toQuery(f) ? "&" : "?"}organization_id=${encodeURIComponent(organizationId)}` : "";
    router.replace(`/${lang}/admin/audit-log${toQuery(f)}${keepOrg}`, { scroll: false });
  };
  const apply = (e: React.FormEvent) => {
    e.preventDefault();
    const next = { ...draft, person: person?.id ?? "" };
    if (next.from && next.to && next.from > next.to) { setBadRange(true); return; }
    setBadRange(false);
    go(next);
  };
  const filtered = !!(query && (Object.values(applied).some(Boolean) || organizationId));

  return (
    <div className={`w-full ${STAFF_WIDTH.list}`}>
      <PageHeader title={t("platformAdmin.audit.title")} description={t("platformAdmin.audit.subtitle")} breadcrumbs={crumbs({ label: t("platformAdmin.audit.title") })} />
      <form role="search" className="mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3 lg:items-start" onSubmit={apply}>
        <div className="sm:col-span-2 lg:col-span-1">
          <UserPicker label={t("platformAdmin.audit.person")} hint={t("platformAdmin.audit.personHint")} value={person} onChange={setPerson} search={searchPeople} />
        </div>
        <Select label={t("platformAdmin.audit.action")} value={draft.action} onChange={(e) => setDraft({ ...draft, action: e.target.value })} options={actionOptions} />
        <div className="grid grid-cols-2 gap-3">
          <Input type="date" label={t("platformAdmin.audit.dateFrom")} value={draft.from} max={draft.to || undefined}
            onChange={(e) => { setDraft({ ...draft, from: e.target.value }); setBadRange(false); }}
            error={badRange ? t("platformAdmin.audit.badRange") : undefined} />
          <Input type="date" label={t("platformAdmin.audit.dateTo")} value={draft.to} min={draft.from || undefined} hint={t("platformAdmin.audit.datesHint")}
            onChange={(e) => { setDraft({ ...draft, to: e.target.value }); setBadRange(false); }} />
        </div>
        <Select label={t("platformAdmin.audit.targetType")} value={draft.targetType} onChange={(e) => setDraft({ ...draft, targetType: e.target.value })}
          options={TARGET_TYPES.map((x) => ({ value: x, label: x ? t(`platformAdmin.audit.targetTypes.${x}`) : t("platformAdmin.audit.anyType") }))} />
        <Select label={t("platformAdmin.audit.actingAsFilter")} value={draft.actingAs} onChange={(e) => setDraft({ ...draft, actingAs: e.target.value as ActingAs })}
          options={ACTING_AS.map((x) => ({ value: x, label: x ? t(`platformAdmin.audit.actingAsOptions.${x}`) : t("platformAdmin.audit.actingAsAny") }))} />
        <div className="flex flex-wrap items-end gap-2 lg:pt-7">
          <Button type="submit" variant="secondary">{t("platformAdmin.audit.apply")}</Button>
          {filtered && (
            <Button type="button" variant="link" onClick={() => { setPerson(null); router.replace(`/${lang}/admin/audit-log`, { scroll: false }); }}>
              {t("platformAdmin.audit.reset")}
            </Button>
          )}
        </div>
      </form>
      <AuditTable entries={list.items} {...state} empty={<EmptyState title={t("platformAdmin.audit.empty")} />} />
      <MoreError list={list} />
    </div>
  );
}

export default function AuditLogPage() {
  return (
    <Suspense fallback={null}>
      <AuditLog />
    </Suspense>
  );
}
