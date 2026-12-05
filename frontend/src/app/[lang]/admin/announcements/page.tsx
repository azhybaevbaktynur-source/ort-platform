"use client";

// Admin review 2026-12 #14: platform announcements. A banner on every student's home and, optionally, an email sent in
// daily-budgeted batches by the server's scheduled job (never in this request); progress «отправлено N из M».
import React, { useCallback, useEffect, useState } from "react";
import { Plus } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { fmtApiDateTimeShort } from "@/lib/format";
import { fromLocalInput, toLocalInput } from "@/components/lms/assessments/format";
import {
  archivePlatformAnnouncement, cancelAnnouncementEmail, createPlatformAnnouncement, getAnnouncementEstimate,
  listPlatformAnnouncements, startAnnouncementEmail, updatePlatformAnnouncement,
  type AnnouncementEstimateOut, type AnnouncementIn, type AnnouncementLevel, type PlatformAnnouncementOut,
} from "@/lib/lms/platformAnnouncements";
import {
  Badge, Button, Checkbox, ConfirmDialog, Dialog, EmptyState, Input, PageHeader, STAFF_WIDTH, Select, Table, Textarea, cn,
  toast, type BadgeTone, type TableColumn,
} from "@/components/ui";
import { apiErrorText } from "@/components/lms/org/OrgUi";
import { useAdminCrumbs } from "@/components/lms/admin/AdminShell";
import { useCursorList } from "@/components/lms/admin/useCursorList";
import { MoreError, useTableState } from "@/components/lms/admin/ListParts";

const K = "platformAnnouncements.admin";
const STATUS_TONE: Record<PlatformAnnouncementOut["status"], BadgeTone> = {
  scheduled: "info", active: "success", ended: "neutral", archived: "neutral",
};
const EMAIL_TONE: Record<PlatformAnnouncementOut["email_state"], BadgeTone> = {
  none: "neutral", queued: "info", sending: "info", done: "success", cancelled: "warning",
};

function useErrText() {
  const { t } = useTranslation();
  return (error: unknown): string => {
    const code = (error as { code?: string } | null)?.code;
    const key = `${K}.errors.${code}`;
    const own = code ? t(key) : key;
    return own !== key ? own : apiErrorText(t, error);
  };
}

type Pending =
  | { kind: "archive"; row: PlatformAnnouncementOut }
  | { kind: "cancel"; row: PlatformAnnouncementOut }
  | { kind: "email"; row: PlatformAnnouncementOut | null; estimate: AnnouncementEstimateOut | null; draft?: AnnouncementIn };

export default function AdminAnnouncementsPage() {
  const { lang, t } = useTranslation();
  const crumbs = useAdminCrumbs();
  const errText = useErrText();
  const fetchPage = useCallback((cursor: string | null) => listPlatformAnnouncements(cursor), []);
  const list = useCursorList(fetchPage);
  const state = useTableState(list);
  const [editing, setEditing] = useState<PlatformAnnouncementOut | "new" | null>(null);
  const [pending, setPending] = useState<Pending | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const replace = (row: PlatformAnnouncementOut) =>
    list.setItems((items) => items.some((i) => i.id === row.id) ? items.map((i) => (i.id === row.id ? row : i)) : [row, ...items]);

  const askEmail = (row: PlatformAnnouncementOut | null, draft?: AnnouncementIn) => {
    setError(null);
    setPending({ kind: "email", row, estimate: null, draft });
    getAnnouncementEstimate()
      .then((estimate) => setPending((p) => (p && p.kind === "email" ? { ...p, estimate } : p)))
      .catch((e) => setError(e));
  };

  const confirm = async () => {
    if (!pending) return;
    setBusy(true);
    setError(null);
    try {
      if (pending.kind === "archive") {
        replace(await archivePlatformAnnouncement(pending.row.id));
        toast.success(t(`${K}.toastArchived`));
      } else if (pending.kind === "cancel") {
        replace(await cancelAnnouncementEmail(pending.row.id));
        toast.success(t(`${K}.toastEmailCancelled`));
      } else if (pending.draft) {
        replace(await createPlatformAnnouncement({ ...pending.draft, send_email: true }));
        setEditing(null);
        toast.success(t(`${K}.toastEmailStarted`));
      } else if (pending.row) {
        replace(await startAnnouncementEmail(pending.row.id));
        toast.success(t(`${K}.toastEmailStarted`));
      }
      setPending(null);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  const shown = (a: PlatformAnnouncementOut) => a.ends_at
    ? t(`${K}.window`, { from: fmtApiDateTimeShort(a.starts_at, lang), to: fmtApiDateTimeShort(a.ends_at, lang) })
    : t(`${K}.windowOpen`, { from: fmtApiDateTimeShort(a.starts_at, lang) });

  const columns: TableColumn<PlatformAnnouncementOut>[] = [
    {
      key: "text", header: t(`${K}.colText`), primary: true,
      cell: (a) => (
        <span className="flex min-w-0 items-start gap-2">
          {a.level === "warning" && <span aria-hidden="true" className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-warning-500" />}
          <span className="line-clamp-3 min-w-0 whitespace-pre-line break-words font-medium text-slate-900">{a.text_ru}</span>
        </span>
      ),
    },
    { key: "status", header: t(`${K}.colStatus`), cell: (a) => <Badge tone={STATUS_TONE[a.status]}>{t(`${K}.status.${a.status}`)}</Badge> },
    { key: "shown", header: t(`${K}.colShown`), hideOnMobile: true, cell: (a) => <span className="text-sm text-slate-700">{shown(a)}</span> },
    {
      key: "email", header: t(`${K}.colEmail`),
      cell: (a) => (
        <span className="flex flex-col items-start gap-1">
          <Badge tone={EMAIL_TONE[a.email_state]}>{t(`${K}.email.${a.email_state}`)}</Badge>
          {a.email_state !== "none" && (
            <span className="text-xs text-slate-600">
              {t(`${K}.progress`, { sent: a.email_sent, total: a.email_total })}
              {a.email_failed > 0 && <> · {t(`${K}.failed`, { n: a.email_failed })}</>}
            </span>
          )}
        </span>
      ),
    },
    {
      key: "actions", header: t(`${K}.colActions`), actions: true,
      cell: (a) => a.status === "archived" ? null : (
        <span className="flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" onClick={() => setEditing(a)}>{t(`${K}.edit`)}</Button>
          {a.email_state === "none" && a.status !== "ended" && (
            <Button size="sm" variant="secondary" onClick={() => askEmail(a)}>{t(`${K}.startEmail`)}</Button>
          )}
          {(a.email_state === "queued" || a.email_state === "sending") && (
            <Button size="sm" variant="secondary" onClick={() => { setError(null); setPending({ kind: "cancel", row: a }); }}>{t(`${K}.cancelEmail`)}</Button>
          )}
          <Button size="sm" variant="secondary" onClick={() => { setError(null); setPending({ kind: "archive", row: a }); }}>{t(`${K}.archive`)}</Button>
        </span>
      ),
    },
  ];

  const est = pending?.kind === "email" ? pending.estimate : null;
  return (
    <div className={cn("w-full", STAFF_WIDTH.list)}>
      <PageHeader
        title={t(`${K}.title`)}
        description={t(`${K}.intro`)}
        breadcrumbs={crumbs({ label: t(`${K}.nav`) })}
        primaryAction={<Button leftIcon={<Plus aria-hidden="true" className="h-4 w-4" />} onClick={() => setEditing("new")}>{t(`${K}.create`)}</Button>}
      />
      <Table
        caption={t(`${K}.title`)}
        columns={columns}
        rows={list.items}
        rowKey={(a) => a.id}
        {...state}
        empty={<EmptyState title={t(`${K}.empty`)} action={<Button variant="secondary" onClick={() => setEditing("new")}>{t(`${K}.create`)}</Button>} />}
      />
      <MoreError list={list} />
      <AnnouncementDialog
        row={editing}
        onClose={() => setEditing(null)}
        onSaved={(row) => { replace(row); setEditing(null); toast.success(t(`${K}.toastSaved`)); }}
        onWantsEmail={(draft) => askEmail(null, draft)}
      />
      <ConfirmDialog
        open={pending?.kind === "archive"}
        title={t(`${K}.confirmArchiveTitle`)}
        effect={t(`${K}.confirmArchiveBody`)}
        confirmLabel={t(`${K}.archive`)}
        cancelLabel={t("lms.common.cancel")}
        tone="danger"
        busy={busy}
        error={error ? errText(error) : undefined}
        onConfirm={() => void confirm()}
        onCancel={() => setPending(null)}
      />
      <ConfirmDialog
        open={pending?.kind === "cancel"}
        title={t(`${K}.confirmCancelTitle`)}
        effect={pending?.kind === "cancel" ? t(`${K}.confirmCancelBody`, { sent: pending.row.email_sent, total: pending.row.email_total }) : ""}
        confirmLabel={t(`${K}.cancelEmail`)}
        cancelLabel={t("lms.common.cancel")}
        tone="danger"
        busy={busy}
        error={error ? errText(error) : undefined}
        onConfirm={() => void confirm()}
        onCancel={() => setPending(null)}
      />
      <ConfirmDialog
        open={pending?.kind === "email"}
        title={t(`${K}.confirmEmailTitle`)}
        effect={!est ? t(`${K}.estimateLoading`) : est.recipients === 0 ? t(`${K}.confirmEmailNone`)
          : t(`${K}.confirmEmailBody`, { n: est.recipients, limit: est.daily_limit, days: est.days })}
        confirmLabel={t(`${K}.confirmEmailAction`)}
        cancelLabel={t("lms.common.cancel")}
        busy={busy || (!est && !error)}
        error={error ? errText(error) : undefined}
        onConfirm={() => void confirm()}
        onCancel={() => setPending(null)}
      />
    </div>
  );
}

function AnnouncementDialog({ row, onClose, onSaved, onWantsEmail }: {
  row: PlatformAnnouncementOut | "new" | null;
  onClose: () => void;
  onSaved: (row: PlatformAnnouncementOut) => void;
  onWantsEmail: (draft: AnnouncementIn) => void;
}) {
  const { t } = useTranslation();
  const errText = useErrText();
  const open = row !== null;
  const existing = row && row !== "new" ? row : null;
  const [ru, setRu] = useState("");
  const [ky, setKy] = useState("");
  const [en, setEn] = useState("");
  const [level, setLevel] = useState<AnnouncementLevel>("info");
  const [starts, setStarts] = useState("");
  const [ends, setEnds] = useState("");
  const [email, setEmail] = useState(false);
  const [checked, setChecked] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    if (!open) return;
    setRu(existing?.text_ru ?? "");
    setKy(existing?.text_ky ?? "");
    setEn(existing?.text_en ?? "");
    setLevel(existing?.level ?? "info");
    setStarts(existing ? toLocalInput(existing.starts_at) : "");
    setEnds(existing ? toLocalInput(existing.ends_at) : "");
    setEmail(false);
    setChecked(false);
    setError(null);
  }, [open, existing]);

  const ruOk = ru.trim().length > 0;
  const startsIso = fromLocalInput(starts);
  const endsIso = fromLocalInput(ends);
  const windowOk = !endsIso || new Date(endsIso).getTime() > (startsIso ? new Date(startsIso).getTime() : Date.now());
  const submit = async (e?: React.FormEvent) => {
    e?.preventDefault();
    setChecked(true);
    if (!ruOk || !windowOk) return;
    const body: AnnouncementIn = {
      text_ru: ru.trim(), text_ky: ky.trim() || null, text_en: en.trim() || null, level,
      starts_at: startsIso ?? (existing ? existing.starts_at : null), ends_at: endsIso,
    };
    if (!existing && email) {
      onWantsEmail(body); // the confirm names the number of students and the days, then creates
      return;
    }
    setBusy(true);
    setError(null);
    try {
      onSaved(existing ? await updatePlatformAnnouncement(existing.id, body) : await createPlatformAnnouncement({ ...body, send_email: false }));
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };
  const formId = "platform-announcement-form";
  return (
    <Dialog open={open} size="lg" title={existing ? t(`${K}.editTitle`) : t(`${K}.create`)} onClose={onClose} busy={busy}
      footer={
        <>
          <Button variant="secondary" disabled={busy} onClick={onClose}>{t("lms.common.cancel")}</Button>
          <Button type="submit" form={formId} loading={busy}>{existing ? t(`${K}.save`) : t(`${K}.publish`)}</Button>
        </>
      }>
      <form id={formId} onSubmit={submit} noValidate className="space-y-4">
        <Textarea label={t(`${K}.textRu`)} value={ru} rows={4} maxLength={1000} disabled={busy}
          error={checked && !ruOk ? t(`${K}.textRuMissing`) : undefined} onChange={(e) => setRu(e.target.value)} />
        <Textarea label={t(`${K}.textKy`)} value={ky} rows={3} maxLength={1000} disabled={busy} optional
          hint={t(`${K}.textHint`)} onChange={(e) => setKy(e.target.value)} />
        <Textarea label={t(`${K}.textEn`)} value={en} rows={3} maxLength={1000} disabled={busy} optional
          hint={t(`${K}.textHint`)} onChange={(e) => setEn(e.target.value)} />
        <Select label={t(`${K}.level`)} value={level} disabled={busy} onChange={(e) => setLevel(e.target.value as AnnouncementLevel)}
          options={[{ value: "info", label: t(`${K}.levelInfo`) }, { value: "warning", label: t(`${K}.levelWarning`) }]} />
        <div className="grid gap-4 sm:grid-cols-2">
          <Input type="datetime-local" label={t(`${K}.startsAt`)} hint={t(`${K}.startsHint`)} value={starts} disabled={busy}
            onChange={(e) => setStarts(e.target.value)} />
          <Input type="datetime-local" label={t(`${K}.endsAt`)} hint={checked && !windowOk ? undefined : t(`${K}.endsHint`)} value={ends} disabled={busy}
            error={checked && !windowOk ? t(`${K}.errors.announcement_window_invalid`) : undefined} onChange={(e) => setEnds(e.target.value)} />
        </div>
        {!existing && (
          <Checkbox label={t(`${K}.sendEmail`)} hint={t(`${K}.sendEmailHint`)} checked={email} disabled={busy}
            onChange={(e) => setEmail(e.target.checked)} />
        )}
        {!!error && <p role="alert" className="text-sm text-danger-700">{errText(error)}</p>}
      </form>
    </Dialog>
  );
}
