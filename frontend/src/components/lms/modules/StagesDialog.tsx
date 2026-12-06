"use client";

// STUDENT_STEP1 S5 (design 6.4): the course's stages: list, add, rename (trilingual title), reorder, delete.
import React, { useEffect, useState } from "react";
import { ArrowDown, ArrowUp, Pencil, Trash2 } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { cleanLocalized, pickLocalized } from "@/lib/lms/localized";
import type { LocalizedText } from "@/lib/lms/types";
import {
  createStage, deleteStage, listStages, renameStage, reorderStages, useLessonErrorText, type StageOut,
} from "@/lib/lms/stages";
import { Button, ConfirmDialog, Dialog } from "@/components/ui";
import { LocalizedTextInput } from "@/components/lms/LocalizedTextInput";
import { useModuleErrorText } from "./moduleUi";
import type { CourseLangs } from "./OutlineDialogs";

export function StagesDialog({ open, courseId, langs, onChanged, onClose }: {
  open: boolean;
  courseId: string;
  langs: CourseLangs;
  /** called after any successful write so the outline can reload */
  onChanged: () => void;
  onClose: () => void;
}) {
  const { lang, t } = useTranslation();
  const errorText = useLessonErrorText(useModuleErrorText());
  const [stages, setStages] = useState<StageOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // editing: null = none, "new" = add form, otherwise a stage id
  const [editing, setEditing] = useState<string | null>(null);
  const [title, setTitle] = useState<LocalizedText>({});
  const [confirm, setConfirm] = useState<StageOut | null>(null);

  const load = async () => {
    try {
      setStages(await listStages(courseId));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { if (open) void load(); }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  const run = async (fn: () => Promise<unknown>): Promise<boolean> => {
    setBusy(true);
    setError(null);
    try {
      await fn();
      await load();
      onChanged();
      return true;
    } catch (e) {
      setError(errorText(e));
      return false;
    } finally {
      setBusy(false);
    }
  };

  const name = (s: StageOut) => pickLocalized(s.title, lang, langs.defaultLanguage);
  const cleaned = cleanLocalized(title, langs.languages);
  const titleOk = Object.keys(cleaned).length > 0;

  const startEdit = (s: StageOut | null) => {
    setError(null);
    setEditing(s ? s.id : "new");
    setTitle(s ? s.title : {});
  };
  const save = async (ev: React.FormEvent) => {
    ev.preventDefault();
    if (!titleOk || !editing) return;
    const ok = await run(() => (editing === "new" ? createStage(courseId, cleaned) : renameStage(courseId, editing, cleaned)));
    if (ok) setEditing(null);
  };
  const moveStage = (from: number, to: number) => {
    if (to < 0 || to >= stages.length) return;
    const ids = stages.map((s) => s.id);
    ids.splice(to, 0, ids.splice(from, 1)[0]);
    void run(() => reorderStages(courseId, ids));
  };

  const form = editing && (
    <form onSubmit={save} noValidate data-stage-form className="space-y-3 rounded-xl border border-brand-300 bg-white p-3">
      <LocalizedTextInput label={t("modules.stages.titleLabel")} languages={langs.languages} defaultLanguage={langs.defaultLanguage}
        value={title} onChange={setTitle} maxLength={200} required disabled={busy} />
      <div className="flex justify-end gap-2">
        <Button type="button" variant="secondary" onClick={() => setEditing(null)} disabled={busy}>{t("lms.common.cancel")}</Button>
        <Button type="submit" loading={busy} disabled={!titleOk}>{t("lms.common.save")}</Button>
      </div>
    </form>
  );

  const iconBtn = "inline-flex h-11 w-11 items-center justify-center rounded-xl text-slate-600 hover:bg-slate-100 disabled:opacity-40";
  return (
    <>
      <Dialog open={open} onClose={onClose} busy={busy} size="lg" title={t("modules.stages.title")} description={t("modules.stages.hint")}
        footer={(
          <>
            <Button variant="secondary" onClick={onClose} disabled={busy}>{t("modules.stages.close")}</Button>
            <Button onClick={() => startEdit(null)} disabled={busy || editing === "new"}>{t("modules.stages.add")}</Button>
          </>
        )}>
        <div className="space-y-3">
          {!loading && stages.length === 0 && editing !== "new" && (
            <p className="rounded-xl bg-slate-50 px-3 py-2 text-sm text-slate-700">{t("modules.stages.empty")}</p>
          )}
          <ul className="divide-y divide-slate-200">
            {stages.map((s, i) => (
              <li key={s.id} className="py-1">
                {editing === s.id ? form : (
                  <div className="flex items-center gap-1">
                    <div className="min-w-0 flex-1">
                      <p className="break-words text-base text-slate-900 sm:text-sm">{name(s)}</p>
                      <p className="text-sm text-slate-600">{t("modules.stages.modulesCount", { n: s.modules_count })}</p>
                    </div>
                    <button type="button" className={iconBtn} disabled={busy || i === 0} onClick={() => moveStage(i, i - 1)}
                      aria-label={t("modules.stages.up", { title: name(s) })} title={t("modules.stages.up", { title: name(s) })}>
                      <ArrowUp aria-hidden="true" className="h-4 w-4" /></button>
                    <button type="button" className={iconBtn} disabled={busy || i === stages.length - 1} onClick={() => moveStage(i, i + 1)}
                      aria-label={t("modules.stages.down", { title: name(s) })} title={t("modules.stages.down", { title: name(s) })}>
                      <ArrowDown aria-hidden="true" className="h-4 w-4" /></button>
                    <button type="button" className={iconBtn} disabled={busy} onClick={() => startEdit(s)}
                      aria-label={t("modules.stages.rename", { title: name(s) })} title={t("modules.stages.rename", { title: name(s) })}>
                      <Pencil aria-hidden="true" className="h-4 w-4" /></button>
                    <button type="button" className={iconBtn} disabled={busy} onClick={() => { setError(null); setConfirm(s); }}
                      aria-label={t("modules.stages.delete", { title: name(s) })} title={t("modules.stages.delete", { title: name(s) })}>
                      <Trash2 aria-hidden="true" className="h-4 w-4" /></button>
                  </div>
                )}
              </li>
            ))}
          </ul>
          {editing === "new" && form}
          {error && !confirm && <p role="alert" className="rounded-xl border border-danger-200 bg-danger-50 px-3 py-2 text-sm text-danger-800">{error}</p>}
        </div>
      </Dialog>
      {confirm && (
        <ConfirmDialog open tone="danger" busy={busy} title={t("modules.stages.deleteTitle")} object={name(confirm)}
          effect={t("modules.stages.deleteBody")} confirmLabel={t("modules.stages.deleteConfirm")} error={error ?? undefined}
          onConfirm={() => void run(() => deleteStage(courseId, confirm.id)).then((ok) => { if (ok) setConfirm(null); })}
          onCancel={() => setConfirm(null)} />
      )}
    </>
  );
}
