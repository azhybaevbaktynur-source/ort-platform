"use client";

// Teacher outline 2026-12-13 (owner, PRODUCT_DECISIONS «Owner 2026-12-13»): one lesson editor for a lesson row of the
// teacher outline (`/modules/{m}/items/{page item}` for staff). Three sections in the student's order: Video (the
// attached video's preview, «Изменить» = the item dialog, or «Добавить видео» = the upload dialog attached to this
// lesson), Text (the page editor, embedded as on the page object) and Check (the attached lesson check with a link to
// its quiz editor, or «Добавить проверку»: a lesson-placement quiz attached here, then its editor). The editors are
// the existing ones; this screen only places them. The server decides every permission (a locked course refuses).
import React, { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ListChecks, PlayCircle, Plus, FileText } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { pickLocalized } from "@/lib/lms/localized";
import { createQuizItem, getModules, updateItem } from "@/lib/lms/modules";
import type { ItemStaffOut, ItemUpdateIn, ModuleStaffOut, ModulesStaffOut } from "@/lib/lms/modulesTypes";
import { withFrom } from "@/lib/lms/nav";
import { useLessonErrorText } from "@/lib/lms/stages";
import { useCourse } from "@/components/lms/CourseContext";
import { BackLink, useObjectNav } from "@/components/lms/assignments/objectNav";
import { PageEditor } from "@/components/lms/pages/PageEditor";
import { Badge, Button, ErrorState, LinkButton, LoadingState, PageHeader, toast } from "@/components/ui";
import { VideoDialog, moduleAnchor } from "./AddItemDialog";
import { useDurationText } from "./EditorParts";
import { LessonVideo } from "./LessonVideo";
import { ItemEditDialog } from "./OutlineDialogs";
import { isLessonPage, lessonCheck, lessonRows, lessonVideo } from "./lessonRows";
import { useModuleErrorText } from "./moduleUi";

function Section({ id, icon, title, state, children }: {
  id: string; icon: React.ReactNode; title: string; state?: React.ReactNode; children: React.ReactNode;
}) {
  return (
    <section aria-labelledby={id} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <span aria-hidden="true" className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-brand-50 text-brand-700 [&>svg]:h-4 [&>svg]:w-4">{icon}</span>
        <h2 id={id} className="text-lg font-semibold leading-7 text-slate-900">{title}</h2>
        {state}
      </div>
      {children}
    </section>
  );
}

export function LessonEditor({ moduleId, itemId }: { moduleId: string; itemId: string }) {
  const { lang, t } = useTranslation();
  const { course } = useCourse();
  const router = useRouter();
  const base = `/${lang}/courses/${course.id}`;
  const nav = useObjectNav(moduleAnchor(base, moduleId));
  const errorText = useLessonErrorText(useModuleErrorText());
  const durationText = useDurationText();
  const canEdit = course.status !== "concluded";
  const editLang = course.languages.includes(lang) ? lang : course.default_language;
  const [module, setModule] = useState<ModuleStaffOut | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [dialog, setDialog] = useState<null | "video" | { edit: ItemStaffOut }>(null);
  const [busy, setBusy] = useState(false);
  const [dialogError, setDialogError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const out = (await getModules(course.id)) as ModulesStaffOut;
      setModule((out.modules ?? []).find((m) => m.id === moduleId && !m.deleted_at) ?? null);
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, [course.id, moduleId]);
  useEffect(() => { void load(); }, [load]);

  // not a lesson page: an attached video or check opens its lesson; any other item, the outline (as before 2026-12-13)
  const target = (() => {
    if (loading || error) return null;
    const all = module ? [...module.items].sort((a, b) => a.position - b.position) : [];
    const rows = lessonRows(all);
    if (rows.some((r) => r.item.id === itemId && isLessonPage(r.item) && r.item.page_id)) return null;
    const ownerRow = rows.find((r) => r.parts.some((p) => p.id === itemId));
    const q = nav.from ? `?from=${encodeURIComponent(nav.from)}` : "";
    return ownerRow ? `${base}/modules/${moduleId}/items/${ownerRow.item.id}${q}` : moduleAnchor(base, moduleId);
  })();
  useEffect(() => { if (target) router.replace(target); }, [target, router]);

  const name = (i: ItemStaffOut | null | undefined) => (i
    ? pickLocalized(i.title_override, lang, course.default_language) || pickLocalized(i.target?.title, lang, course.default_language) || t("modules.untitledItem")
    : "");

  if (error && !module) return <ErrorState message={errorText(error)} onRetry={() => void load()} retrying={loading} />;
  if (loading && !module) return <LoadingState rows={3} />;
  const items = module ? [...module.items].sort((a, b) => a.position - b.position) : [];
  const row = lessonRows(items).find((r) => r.item.id === itemId);
  if (target || !module || !row || !isLessonPage(row.item) || !row.item.page_id) return <LoadingState label={t("lms.common.loading")} />;
  const owner = row.item;
  const pageId = row.item.page_id;
  const video = lessonVideo(row);
  const check = lessonCheck(row);
  const title = name(owner);
  const here = `${base}/modules/${module.id}/items/${owner.id}${nav.from ? `?from=${encodeURIComponent(nav.from)}` : ""}`;
  const draftBadge = (published: boolean) => (
    <Badge tone={published ? "success" : "neutral"}>{published ? t("modules.editor.published") : t("modules.editor.draft")}</Badge>
  );

  const addCheck = async () => {
    setBusy(true);
    try {
      const out = await createQuizItem(course.id, module.id, {
        kind: "quiz", title: { [editLang]: t("modules.lessonRow.checkTitle", { title }) },
        quiz: { preset: "none", languages: [editLang], placement: "lesson" },
      });
      await updateItem(course.id, module.id, out.item.id, { lesson_item_id: owner.id });
      router.push(withFrom(`${base}/assessments/${out.assessment_id}/edit`, here));
    } catch (e) {
      toast.error(errorText(e));
      setBusy(false);
      void load();
    }
  };
  const saveItem = (it: ItemStaffOut, v: ItemUpdateIn) => {
    setBusy(true);
    setDialogError(null);
    updateItem(course.id, module.id, it.id, v)
      .then(() => { setDialog(null); return load(); })
      .catch((e) => setDialogError(errorText(e)))
      .finally(() => setBusy(false));
  };
  const lessonPages = items.filter(isLessonPage).map((x) => ({ id: x.id, label: name(x) }));

  return (
    <div className="max-w-4xl space-y-4">
      <BackLink nav={nav} />
      <PageHeader title={title} className="mb-2" badge={draftBadge(owner.published)}
        description={pickLocalized(module.title, lang, course.default_language) || t("modules.untitledModule")} />

      <Section id="lesson-video" icon={<PlayCircle />} title={t("modules.lessonRow.video")}
        state={video ? draftBadge(video.published) : undefined}>
        {video ? (
          <div className="space-y-3">
            <p className="break-words text-sm leading-6 text-slate-700">
              {name(video)}{video.duration_s ? ` · ${durationText(video.duration_s)}` : ""}
            </p>
            <LessonVideo courseId={course.id} moduleId={module.id} itemId={video.id} title={name(video)} durationS={video.duration_s} remember={false} />
            {canEdit && (
              <Button variant="secondary" onClick={() => { setDialogError(null); setDialog({ edit: video }); }}>{t("modules.lessonRow.editVideo")}</Button>
            )}
          </div>
        ) : canEdit ? (
          <Button variant="secondary" leftIcon={<Plus aria-hidden="true" className="h-4 w-4" />} onClick={() => setDialog("video")}>
            {t("modules.lessonRow.addVideo")}
          </Button>
        ) : null}
      </Section>

      <Section id="lesson-text" icon={<FileText />} title={t("modules.lessonRow.text")}
        state={owner.duration_s ? <span className="text-sm text-slate-600">{durationText(owner.duration_s)}</span> : undefined}>
        <PageEditor pageId={pageId} embedded stickySave={false} />
      </Section>

      <Section id="lesson-check" icon={<ListChecks />} title={t("modules.lessonRow.check")}
        state={check ? draftBadge(check.published && check.target?.published !== false) : undefined}>
        {check ? (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="min-w-0 break-words text-sm leading-6 text-slate-700">{name(check)}</p>
            {check.target?.assessment_id && (
              <LinkButton variant="secondary" href={withFrom(`${base}/assessments/${check.target.assessment_id}/edit`, here)}>
                {t("modules.editor.editQuiz")}
              </LinkButton>
            )}
          </div>
        ) : canEdit ? (
          <Button variant="secondary" loading={busy} leftIcon={<Plus aria-hidden="true" className="h-4 w-4" />} onClick={() => void addCheck()}>
            {t("modules.lessonRow.addCheck")}
          </Button>
        ) : null}
      </Section>

      {dialog === "video" && (
        <VideoDialog open module={module} courseId={course.id} editLang={editLang} defaultLang={course.default_language} lessonItemId={owner.id}
          onAdded={() => { setDialog(null); void load(); }} onClose={() => setDialog(null)} />
      )}
      {dialog && typeof dialog === "object" && (
        <ItemEditDialog open item={dialog.edit} langs={{ languages: course.languages, defaultLanguage: course.default_language }}
          lessonPages={lessonPages} busy={busy} error={dialogError}
          onSave={(v) => saveItem(dialog.edit, v as ItemUpdateIn)} onClose={() => setDialog(null)} />
      )}
    </div>
  );
}
