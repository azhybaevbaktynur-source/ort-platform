"use client";

// Phase 8a S4a (PHASE_8A_DESIGN 8.1 `AddItemMenu`): add an existing page, file or assignment to a module (with a way to
// create one). Optional: the title shown in the module, visibility and a completion requirement (types allowed by the
// kind).
// Phase 8c S2 (PHASE_8C_DESIGN §3.3, §3.4): "New page" leads to `/pages/new?module=&from=`; "Upload" and "New assignment"
// open their dialogs over this one and add the new target to the module; the assignment page gets `from` (back to the
// module). `PlaceInModuleDialog` puts an unsorted target into a module at a chosen position.
// UX rework D: new pages, quizzes, assignments, links and headers are added inline in the outline (`InlineForm`). This
// dialog stays for what needs a picker: a file (`initialKind`, kind radios hidden) and "Add existing".
import React, { useCallback, useEffect, useId, useState } from "react";
import { useRouter } from "next/navigation";
import { Plus, Upload } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { cleanLocalized, pickLocalized } from "@/lib/lms/localized";
import { listAssignments } from "@/lib/lms/assignments";
import type { AssignmentStaffOut, AssignmentStaffSummaryOut } from "@/lib/lms/assignmentTypes";
import { addItem, listCourseFilesForPicker, listPagesForPicker, uploadCourseVideo } from "@/lib/lms/modules";
import type { ItemIn, ItemStaffOut, ModuleStaffOut, RequirementType } from "@/lib/lms/modulesTypes";
import { withFrom } from "@/lib/lms/nav";
import type { CourseFileStaffOut } from "@/lib/lms/pagesTypes";
import type { Lang, LocalizedText } from "@/lib/lms/types";
import { parseVideo } from "@/lib/lms/video";
import { Badge, Button, Dialog, Input, LinkButton, Pagination, Select, Skeleton, Switch } from "@/components/ui";
import { LocalizedTextInput } from "@/components/lms/LocalizedTextInput";
import { AssignmentEditorDialog } from "@/components/lms/assignments/AssignmentEditorDialog";
import { UploadFileDialog } from "@/components/lms/courseFiles/UploadFileDialog";
import { ItemKindIcon, useItemKindText, useModuleErrorText } from "./moduleUi";
import { RequirementFields, requirementBody, type CourseLangs } from "./OutlineDialogs";
import { parseMinutes } from "./EditorParts";

export type AddKind = "page" | "file" | "assignment";
const ADD_KINDS: AddKind[] = ["page", "file", "assignment"];

/** The Course page fragment of a module: the `from` of every object opened from the outline (§5.3). */
export const moduleAnchor = (base: string, moduleId: string) => `${base}#m-${moduleId}`;

interface Pick { id: string; title: string; meta?: string; draft: boolean; icon: React.ReactNode }

/** A paged radio list of existing targets (pages, files or assignments). */
function PickList({ load, picked, onPick, emptyText, create, label, disabled }: {
  load: (cursor: string | null) => Promise<{ items: Pick[]; next: string | null }>;
  picked: string | null;
  onPick: (id: string) => void;
  emptyText: string;
  /** The way to create a new target (a link or a button). */
  create?: React.ReactNode;
  label: string;
  disabled?: boolean;
}) {
  const { t } = useTranslation();
  const errorText = useModuleErrorText();
  const name = useId();
  const [items, setItems] = useState<Pick[] | null>(null);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const fetchPage = useCallback(async (c: string | null) => {
    setLoading(true);
    setError(null);
    try {
      const page = await load(c);
      setItems((prev) => (c && prev ? [...prev, ...page.items] : page.items));
      setCursor(page.next);
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, [load]);
  useEffect(() => { void fetchPage(null); }, [fetchPage]);

  return (
    <fieldset className="space-y-2">
      <legend className="text-sm font-medium leading-6 text-slate-800">{label}</legend>
      {error ? (
        <div className="flex flex-wrap items-center gap-3 text-sm text-danger-800">
          <span role="alert">{errorText(error)}</span>
          <Button size="sm" variant="secondary" onClick={() => void fetchPage(cursor)}>{t("lms.common.retry")}</Button>
        </div>
      ) : null}
      {!items && !error ? (
        <div aria-hidden="true" className="space-y-2"><Skeleton className="h-10 w-full" /><Skeleton className="h-10 w-full" /></div>
      ) : items && items.length === 0 ? (
        <p className="rounded-xl bg-slate-50 px-3 py-3 text-sm text-slate-700">{emptyText}</p>
      ) : (
        <div className="max-h-72 overflow-y-auto rounded-xl border border-slate-200">
          <ul className="divide-y divide-slate-100">
            {(items ?? []).map((p) => (
              <li key={p.id}>
                <label className="flex min-h-11 cursor-pointer items-start gap-3 px-3 py-2.5 hover:bg-slate-50">
                  <input type="radio" name={name} className="mt-1 h-4 w-4 shrink-0 accent-brand-600" checked={picked === p.id}
                    disabled={disabled} onChange={() => onPick(p.id)} />
                  <span className="mt-0.5 text-slate-500">{p.icon}</span>
                  <span className="min-w-0 flex-1">
                    <span className="block break-words text-base leading-6 text-slate-900 sm:text-sm">{p.title}</span>
                    {(p.meta || p.draft) && (
                      <span className="mt-0.5 flex flex-wrap items-center gap-2 text-sm text-slate-600">
                        {p.meta && <span>{p.meta}</span>}
                        {p.draft && <Badge>{t("modules.editor.draft")}</Badge>}
                      </span>
                    )}
                  </span>
                </label>
              </li>
            ))}
          </ul>
          <Pagination nextCursor={cursor} loading={loading} onLoadMore={() => void fetchPage(cursor)} className="pb-2" />
        </div>
      )}
      {create}
    </fieldset>
  );
}

export function AddItemDialog({ open, module, courseId, base, langs, initialKind, allowNewAssignment = true, onAdded, onClose }: {
  open: boolean;
  module: ModuleStaffOut;
  courseId: string;
  base: string;
  langs: CourseLangs;
  /** Phase 8c S2: the kind chosen in the "+ Add" menu; the kind radios are then hidden. */
  initialKind?: AddKind;
  /** Phase 8c S2: false in ORT courses (non-quiz assignments stay out of them, 7a). */
  allowNewAssignment?: boolean;
  onAdded: () => void;
  onClose: () => void;
}) {
  const { lang, t } = useTranslation();
  const router = useRouter();
  const kindText = useItemKindText();
  const errorText = useModuleErrorText();
  const formId = useId();
  const kindName = useId();
  const [kind, setKind] = useState<AddKind>(initialKind ?? "page");
  const [target, setTarget] = useState<string | null>(null);
  const [title, setTitle] = useState<LocalizedText>({});
  const [visible, setVisible] = useState(true);
  const [req, setReq] = useState<{ type: RequirementType | null; threshold: string }>({ type: null, threshold: "" });
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  // Phase 8c S2: "Upload" and "New assignment" open their own dialog over this one
  const [sub, setSub] = useState<null | "upload" | "assignment">(null);
  const from = moduleAnchor(base, module.id);
  const moduleName = pickLocalized(module.title, lang, langs.defaultLanguage) || t("modules.untitledModule");

  const chooseKind = (k: AddKind) => {
    setKind(k);
    setTarget(null);
    setReq({ type: null, threshold: "" });
    setTouched(false);
    setError(null);
  };

  const loadPages = useCallback(async (c: string | null) => {
    const page = await listPagesForPicker(courseId, c);
    return {
      items: page.items.filter((p) => !p.deleted_at).map((p) => ({
        id: p.id, title: p.title || t("modules.untitledItem"), meta: t(`courses.languages.${p.language}`), draft: !p.published,
        icon: <ItemKindIcon kind="page" />,
      })),
      next: page.next_cursor,
    };
  }, [courseId, t]);
  const loadFiles = useCallback(async (c: string | null) => {
    const page = await listCourseFilesForPicker(courseId, c);
    return {
      items: page.items.filter((f) => !f.deleted_at).map((f) => ({
        id: f.id, title: f.title || t("modules.untitledItem"), meta: f.folder || undefined, draft: !f.published, icon: <ItemKindIcon kind="file" />,
      })),
      next: page.next_cursor,
    };
  }, [courseId, t]);
  const loadAssignments = useCallback(async (c: string | null) => {
    const page = await listAssignments(courseId, { cursor: c, limit: 50 });
    return {
      items: (page.items as AssignmentStaffSummaryOut[]).filter((a) => !a.deleted_at).map((a) => ({
        id: a.id, title: pickLocalized(a.title, lang, langs.defaultLanguage) || t("assignments.untitled"), meta: t(`assignments.kinds.${a.kind}`),
        draft: !a.published, icon: <ItemKindIcon kind="assignment" assignmentKind={a.kind} />,
      })),
      next: page.next_cursor,
    };
  }, [courseId, lang, langs.defaultLanguage, t]);

  const cleaned = cleanLocalized(title, langs.languages);
  const hasTitle = Object.keys(cleaned).length > 0;
  const reqBody = requirementBody(req);
  const valid = !!target && reqBody !== undefined;

  const submit = async (ev: React.FormEvent) => {
    ev.preventDefault();
    setTouched(true);
    if (!valid) return;
    setBusy(true);
    setError(null);
    try {
      const body: ItemIn = { kind, published: visible };
      if (kind === "page") body.page_id = target!;
      if (kind === "file") body.file_id = target!;
      if (kind === "assignment") body.assignment_id = target!;
      if (hasTitle) body.title_override = cleaned;
      if (reqBody) body.requirement = reqBody;
      await addItem(courseId, module.id, body);
      onAdded();
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  };

  /** Phase 8c S2: a target created in a nested dialog goes straight into the module (visible, no requirement). */
  const addCreated = async (body: ItemIn, next?: string) => {
    setSub(null);
    setBusy(true);
    setError(null);
    try {
      await addItem(courseId, module.id, body);
      if (next) { router.push(next); return; }
      onAdded();
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  };
  const onFileUploaded = (f?: CourseFileStaffOut) => {
    if (!f) { setSub(null); return; }
    void addCreated({ kind: "file", file_id: f.id, published: true });
  };
  const onAssignmentCreated = (a: AssignmentStaffOut) => {
    const next = a.kind === "quiz" && a.assessment_id
      ? withFrom(`${base}/assessments/${a.assessment_id}/edit`, from)
      : withFrom(`${base}/assignments/${a.id}?tab=settings`, from);
    void addCreated({ kind: "assignment", assignment_id: a.id, published: true }, next);
  };

  const plus = <Plus aria-hidden="true" className="h-4 w-4" />;

  return (
    <Dialog open={open} onClose={onClose} busy={busy} size="lg" title={t("modules.add.title")}
      description={initialKind
        ? t("coursePage.addDescription", { kind: kindText(initialKind), module: moduleName })
        : moduleName}
      footer={(
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>{t("lms.common.cancel")}</Button>
          <Button type="submit" form={formId} loading={busy}>{t("modules.add.submit")}</Button>
        </>
      )}>
      <form id={formId} onSubmit={(e) => void submit(e)} noValidate className="space-y-5">
        {!initialKind && (
          <fieldset>
            <legend className="mb-1 text-sm font-medium leading-6 text-slate-800">{t("modules.add.kindLabel")}</legend>
            <div className="grid grid-cols-1 gap-1 sm:grid-cols-3">
              {ADD_KINDS.map((k) => (
                <label key={k} className="flex min-h-11 cursor-pointer items-center gap-3 rounded-xl border border-slate-200 px-3 py-2 has-[:checked]:border-brand-600 has-[:checked]:bg-brand-50">
                  <input type="radio" name={kindName} className="h-4 w-4 shrink-0 accent-brand-600" checked={kind === k} disabled={busy} onChange={() => chooseKind(k)} />
                  <ItemKindIcon kind={k} className="h-5 w-5 text-slate-600" />
                  <span className="text-base leading-6 text-slate-900 sm:text-sm">{kindText(k)}</span>
                </label>
              ))}
            </div>
          </fieldset>
        )}

        {kind === "page" && (
          <PickList key="page" load={loadPages} picked={target} onPick={setTarget} label={t("modules.add.pickPage")} disabled={busy}
            emptyText={t("modules.add.noPages")}
            create={(
              <LinkButton variant="link" href={withFrom(`${base}/pages/new?module=${encodeURIComponent(module.id)}`, from)} leftIcon={plus}>
                {t("modules.add.createPage")}
              </LinkButton>
            )} />
        )}
        {kind === "file" && (
          <PickList key="file" load={loadFiles} picked={target} onPick={setTarget} label={t("modules.add.pickFile")} disabled={busy}
            emptyText={t("modules.add.noFiles")}
            create={(
              <Button variant="link" disabled={busy} onClick={() => setSub("upload")} leftIcon={<Upload aria-hidden="true" className="h-4 w-4" />}>
                {t("modules.add.uploadFile")}
              </Button>
            )} />
        )}
        {kind === "assignment" && (
          <PickList key="assignment" load={loadAssignments} picked={target} onPick={setTarget} label={t("modules.add.pickAssignment")} disabled={busy}
            emptyText={t("modules.add.noAssignments")}
            create={allowNewAssignment ? (
              <Button variant="link" disabled={busy} onClick={() => setSub("assignment")} leftIcon={plus}>{t("modules.add.createAssignment")}</Button>
            ) : undefined} />
        )}
        {touched && !target && (
          <p role="alert" className="text-sm text-danger-700">{t("modules.add.pickRequired")}</p>
        )}

        <LocalizedTextInput label={t("modules.add.titleOverride")} languages={langs.languages} defaultLanguage={langs.defaultLanguage}
          value={title} onChange={setTitle} maxLength={200} disabled={busy} />
        <p className="-mt-3 text-sm text-slate-600">{t("modules.add.titleOverrideHint")}</p>
        <Switch label={t("modules.add.visible")} hint={t("modules.add.visibleHint")} checked={visible} disabled={busy} onChange={setVisible} />
        <RequirementFields kind={kind} value={req} onChange={setReq} disabled={busy} />
        {touched && reqBody === undefined && <p role="alert" className="text-sm text-danger-700">{t("modules.reqPicker.thresholdInvalid")}</p>}
        {error ? <p role="alert" className="rounded-xl border border-danger-200 bg-danger-50 px-3 py-2 text-sm text-danger-800">{errorText(error)}</p> : null}
      </form>
      {sub === "upload" && (
        <UploadFileDialog open courseId={courseId} folders={[]} onClose={() => setSub(null)} onDone={onFileUploaded} />
      )}
      {sub === "assignment" && (
        <AssignmentEditorDialog open onCreated={onAssignmentCreated} onCancel={() => setSub(null)} />
      )}
    </Dialog>
  );
}

// ---------------------------------------------------------------- Phase 8c S2: put an unsorted target into a module

export interface PlaceTarget {
  kind: "page" | "file" | "assignment";
  id: string;
  title: string;
}

/** "Move to module…" of the Unsorted group (§3.4): pick a module and a position, then `POST …/modules/{mid}/items`. */
export function PlaceInModuleDialog({ open, target, modules, courseId, defaultLang, onPlaced, onClose }: {
  open: boolean;
  target: PlaceTarget;
  modules: ModuleStaffOut[];
  courseId: string;
  defaultLang: Lang;
  onPlaced: (moduleId: string) => void;
  onClose: () => void;
}) {
  const { lang, t } = useTranslation();
  const errorText = useModuleErrorText();
  const live = modules.filter((m) => !m.deleted_at);
  const [to, setTo] = useState(live[0]?.id ?? "");
  const mod = live.find((m) => m.id === to);
  const items = mod ? [...mod.items].sort((a, b) => a.position - b.position) : [];
  const [pos, setPos] = useState("end");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const itemTitle = (i: ItemStaffOut) =>
    pickLocalized(i.title_override, lang, defaultLang) || pickLocalized(i.target?.title, lang, defaultLang) || i.url || t("modules.untitledItem");

  const place = async () => {
    if (!mod) return;
    setBusy(true);
    setError(null);
    try {
      const body: ItemIn = { kind: target.kind, published: true };
      if (target.kind === "page") body.page_id = target.id;
      if (target.kind === "file") body.file_id = target.id;
      if (target.kind === "assignment") body.assignment_id = target.id;
      if (pos !== "end") body.position = Number(pos);
      await addItem(courseId, mod.id, body);
      onPlaced(mod.id);
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onClose={onClose} busy={busy} size="md" title={t("coursePage.unsorted.placeTitle")} description={target.title}
      footer={(
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>{t("lms.common.cancel")}</Button>
          <Button onClick={() => void place()} loading={busy} disabled={!mod}>{t("modules.move.submit")}</Button>
        </>
      )}>
      <div className="space-y-4">
        {live.length === 0 ? (
          <p className="text-sm text-slate-700">{t("coursePage.unsorted.noModules")}</p>
        ) : (
          <>
            <Select label={t("modules.move.target")} value={to} disabled={busy} onChange={(e) => { setTo(e.target.value); setPos("end"); }}
              options={live.map((m) => ({ value: m.id, label: pickLocalized(m.title, lang, defaultLang) || t("modules.untitledModule") }))} />
            <Select label={t("coursePage.unsorted.position")} value={pos} disabled={busy} onChange={(e) => setPos(e.target.value)}
              options={[
                ...(items.length > 0 ? [{ value: "1", label: t("coursePage.unsorted.atStart") }] : []),
                ...items.slice(0, -1).map((i, n) => ({ value: String(n + 2), label: t("coursePage.unsorted.after", { title: itemTitle(i) }) })),
                { value: "end", label: t("coursePage.unsorted.atEnd") },
              ]} />
          </>
        )}
        {error ? <p role="alert" className="rounded-xl border border-danger-200 bg-danger-50 px-3 py-2 text-sm text-danger-800">{errorText(error)}</p> : null}
      </div>
    </Dialog>
  );
}

// ---------------------------------------------------------------- F5c: "+ Видео" (COURSE_LESSONS_DESIGN §6)

const PROVIDER_NAME = { youtube: "YouTube", vimeo: "Vimeo" } as const;
/** LESSON_VIDEOS V2: the server refuses bigger files (413); this check only saves a long upload. */
export const VIDEO_MAX_BYTES = 50 * 1024 * 1024;
const isMp4 = (f: File) => f.type === "video/mp4" || /\.mp4$/i.test(f.name);

/** LESSON_VIDEOS V4: "Файл MP4" (default) uploads the file with a progress bar (`POST /courses/{c}/videos`), then adds a
 * `video` item; the server reads the duration. "YouTube или Vimeo" is the U7 `url` item: address, optional title (in
 * the language the teacher works in) and minutes; the hint under the address is a client-side guess (`parseVideo`), the
 * server decides whether students get the player.
 * Teacher outline 2026-12-13: `lessonItemId` (the lesson editor's «Добавить видео») attaches the new video to that
 * lesson page; only an uploaded file can be a lesson's video (the server's rule), so the link source is not offered. */
export function VideoDialog({ open, module, courseId, editLang, defaultLang, lessonItemId, onAdded, onClose }: {
  open: boolean;
  module: ModuleStaffOut;
  lessonItemId?: string;
  courseId: string;
  editLang: Lang;
  defaultLang: Lang;
  onAdded: () => void;
  onClose: () => void;
}) {
  const { lang, t } = useTranslation();
  const errorText = useModuleErrorText();
  const formId = useId();
  const sourceName = useId();
  const fileId = useId();
  // LESSON_VIDEOS V4: an MP4 stored on the platform (default) or a YouTube / Vimeo link (U7)
  const [source, setSource] = useState<"file" | "link">("file");
  const [file, setFile] = useState<File | null>(null);
  const [progress, setProgress] = useState(0);
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState("");
  const [minutes, setMinutes] = useState("");
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const moduleName = pickLocalized(module.title, lang, defaultLang) || t("modules.untitledModule");

  const address = url.trim();
  const urlOk = /^https?:\/\/\S+$/i.test(address);
  const video = parseVideo(address);
  const seconds = parseMinutes(minutes);
  const urlError = touched && !urlOk ? t("modules.errors.url_invalid") : undefined;
  const minutesError = touched && seconds === undefined ? t("modules.editor.durationInvalid") : undefined;
  const hint = !address || !urlOk
    ? t("modules.editor.video.urlHint")
    : video ? t("modules.editor.video.detected", { provider: PROVIDER_NAME[video.provider] }) : t("modules.editor.video.notDetected");
  const fileProblem = !file ? "fileRequired" : !isMp4(file) ? "notMp4" : file.size > VIDEO_MAX_BYTES ? "tooBig" : null;
  const fileError = touched && source === "file" && fileProblem ? t(`modules.editor.video.${fileProblem}`) : undefined;
  // sux-p1: an uploaded video needs a name (the raw file name once reached a student page)
  const fileName = title.trim().slice(0, 300);
  const nameError = touched && source === "file" && !fileName ? t("modules.editor.video.nameRequired") : undefined;

  const submitLink = async () => {
    if (!urlOk || seconds === undefined) return;
    setBusy(true);
    setError(null);
    try {
      const body: ItemIn = { kind: "url", url: address, published: true };
      if (title.trim()) body.title_override = { [editLang]: title.trim() } as LocalizedText;
      if (seconds !== null) body.duration_s = seconds;
      await addItem(courseId, module.id, body);
      onAdded();
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  };
  const submitFile = async () => {
    if (!file || fileProblem || !fileName) return;
    setBusy(true);
    setError(null);
    setProgress(0);
    try {
      const name = fileName;
      const out = await uploadCourseVideo(courseId, { file, title: name }, setProgress);
      // a file already in the course keeps its stored name: the name typed here still titles this item
      await addItem(courseId, module.id, {
        kind: "video", video_id: out.id, published: true, ...(lessonItemId ? { lesson_item_id: lessonItemId } : {}),
        ...(out.title !== name ? { title_override: { [editLang || defaultLang || lang]: name } } : {}),
      });
      onAdded();
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  };
  const submit = async (ev: React.FormEvent) => {
    ev.preventDefault();
    setTouched(true);
    await (source === "file" ? submitFile() : submitLink());
  };
  const shownError = error && (error as { code?: string }).code === "payload_too_large" ? t("modules.editor.video.tooBig") : error ? errorText(error) : null;

  return (
    <Dialog open={open} onClose={onClose} busy={busy} size="md" title={t("modules.editor.video.title")} description={moduleName}
      footer={(
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>{t("lms.common.cancel")}</Button>
          <Button type="submit" form={formId} loading={busy}>{source === "file" ? t("modules.editor.video.upload") : t("modules.add.submit")}</Button>
        </>
      )}>
      <form id={formId} onSubmit={(e) => void submit(e)} noValidate className="space-y-4">
        <fieldset hidden={!!lessonItemId}>
          <legend className="mb-1 text-sm font-medium leading-6 text-slate-800">{t("modules.editor.video.source")}</legend>
          <div className="grid grid-cols-1 gap-1 sm:grid-cols-2">
            {(["file", "link"] as const).map((k) => (
              <label key={k} className="flex min-h-11 cursor-pointer items-center gap-3 rounded-xl border border-slate-200 px-3 py-2 has-[:checked]:border-brand-600 has-[:checked]:bg-brand-50">
                <input type="radio" name={sourceName} className="h-4 w-4 shrink-0 accent-brand-600" checked={source === k} disabled={busy}
                  onChange={() => { setSource(k); setTouched(false); setError(null); }} />
                {k === "file" ? <Upload aria-hidden="true" className="h-5 w-5 shrink-0 text-slate-600" /> : <ItemKindIcon kind="url" className="h-5 w-5 text-slate-600" />}
                <span className="text-base leading-6 text-slate-900 sm:text-sm">{t(k === "file" ? "modules.editor.video.sourceFile" : "modules.editor.video.sourceLink")}</span>
              </label>
            ))}
          </div>
        </fieldset>
        {source === "file" ? (
          <>
            <div>
              <label htmlFor={fileId} className="text-sm font-medium text-slate-800">{t("modules.editor.video.file")}</label>
              <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1">
                <input id={fileId} type="file" accept="video/mp4,.mp4" disabled={busy} autoFocus
                  aria-describedby={`${fileId}-hint${file ? ` ${fileId}-name` : ""}`} aria-invalid={fileError ? true : undefined}
                  onChange={(ev) => { setFile(ev.target.files?.[0] ?? null); setError(null); }}
                  className="peer sr-only" />
                <label htmlFor={fileId} aria-hidden="true"
                  className="inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-xl border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-800 shadow-sm hover:bg-slate-50 peer-focus-visible:ring-2 peer-focus-visible:ring-brand-600 peer-focus-visible:ring-offset-2 peer-disabled:cursor-not-allowed peer-disabled:opacity-60">
                  <Upload aria-hidden="true" className="h-4 w-4" />{t("modules.editor.video.chooseFile")}
                </label>
                {file && <span id={`${fileId}-name`} className="min-w-0 break-all text-sm text-slate-700">{file.name}</span>}
              </div>
              <p id={`${fileId}-hint`} className="mt-1 text-sm leading-5 text-slate-600">{t("modules.editor.video.fileHint")}</p>
              {fileError && <p role="alert" className="mt-1 text-sm text-danger-700">{fileError}</p>}
            </div>
            <Input label={t("modules.editor.video.name")} hint={t("modules.editor.video.fileNameHint")} value={title} maxLength={300} disabled={busy}
              required error={nameError} onChange={(e) => setTitle(e.target.value)} />
            {busy && (
              <div>
                <p className="mb-1 text-sm leading-5 text-slate-700">{t("modules.editor.video.uploading", { percent: Math.round(progress * 100) })}</p>
                <div role="progressbar" aria-label={t("modules.editor.video.uploadingLabel")} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(progress * 100)}
                  className="h-2 overflow-hidden rounded-full bg-slate-200">
                  <div className="h-full bg-brand-600 transition-[width]" style={{ width: `${Math.round(progress * 100)}%` }} />
                </div>
              </div>
            )}
          </>
        ) : (
          <>
            <div>
              <Input type="url" inputMode="url" label={t("modules.editor.video.url")} placeholder="https://" value={url} disabled={busy}
                autoFocus error={urlError} onChange={(e) => setUrl(e.target.value)} />
              {!urlError && (
                <p aria-live="polite" data-video-hint={video ? video.provider : "none"}
                  className={video ? "mt-1 text-sm leading-5 text-success-700" : "mt-1 text-sm leading-5 text-slate-600"}>{hint}</p>
              )}
            </div>
            <Input label={t("modules.editor.video.name")} hint={t("modules.editor.video.nameHint")} value={title} maxLength={200} disabled={busy}
              onChange={(e) => setTitle(e.target.value)} />
            <Input type="number" inputMode="numeric" min={1} max={600} step={1} containerClassName="sm:w-48"
              label={t("modules.editor.video.minutes")} hint={t("modules.editor.video.minutesHint")} value={minutes} disabled={busy}
              error={minutesError} onChange={(e) => setMinutes(e.target.value)} />
          </>
        )}
        {shownError ? <p role="alert" className="rounded-xl border border-danger-200 bg-danger-50 px-3 py-2 text-sm text-danger-800">{shownError}</p> : null}
      </form>
    </Dialog>
  );
}
