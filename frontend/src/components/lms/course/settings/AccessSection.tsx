"use client";

// FB8-5 S3 (STAFF_UX_AUDIT 5): Access / Pro: what Pro means for this course, and the exam link. Pro is owned by the
// server and the platform admin (Admin → Pro), so this section only explains and links; it changes nothing there.
// Fix round 2026-11-12 (1d): the settings page shows this section to platform admins on platform courses only (the
// server refuses everyone else anyway); the course status card moved to General.
import React, { useEffect, useState } from "react";
import { useTranslation } from "@/lib/i18n/context";
import { getAdminCourse } from "@/lib/lms/admin";
import { updateCourse } from "@/lib/lms/courses";
import { pickLocalized } from "@/lib/lms/localized";
import type { CourseStaffOut, LocalizedText } from "@/lib/lms/types";
import { ErrorMessage } from "@/components/lms/ErrorMessage";
import { Button, Card, LinkButton, Select } from "@/components/ui";
import { SavedNote, SectionLayout, useSave } from "./shared";

// --- TEACHER_TO_STUDENT_MAP §2.6 begin --- (the exam link of a platform lesson course; the server checks every rule)
interface ExamChoice { id: string; title: LocalizedText }

/** One course per exam (owner 2026-12-10): no new link is made (the server answers `exam_link_retired`); an existing
 * link stays readable and can be cleared, so the only choices are the linked exam and «Not linked». */
async function loadExamChoices(course: CourseStaffOut): Promise<ExamChoice[]> {
  const linked = course.exam_course_id;
  if (!linked) return [];
  const c = await getAdminCourse(linked).catch(() => null);
  return [{ id: linked, title: c?.title ?? {} }];
}

function ExamLinkField({ course, onSaved }: { course: CourseStaffOut; onSaved: (c: CourseStaffOut) => void }) {
  const { lang, t } = useTranslation();
  const s = useSave();
  const linked = course.exam_course_id ?? "";
  const [value, setValue] = useState(linked);
  const [choices, setChoices] = useState<ExamChoice[] | null>(null);
  const [loadError, setLoadError] = useState(false);
  useEffect(() => { setValue(course.exam_course_id ?? ""); }, [course.exam_course_id]);
  useEffect(() => {
    let live = true;
    loadExamChoices(course).then((c) => { if (live) setChoices(c); }).catch(() => { if (live) { setChoices([]); setLoadError(true); } });
    return () => { live = false; };
    // the choices are read once per course
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [course.id]);
  const save = () => s.run(async () => onSaved(await updateCourse(course.id, { exam_course_id: value || null })));
  const options = [
    { value: "", label: t("courses.settings.examLink.none") },
    ...(choices ?? []).map((c) => ({ value: c.id, label: pickLocalized(c.title, lang) || t("courses.list.untitled") })),
  ];
  return (
    <div className="space-y-2 border-t border-slate-100 pt-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <Select id="s-exam-link" containerClassName="min-w-0 sm:w-80" label={t("courses.settings.examLink.label")}
          value={value} disabled={s.busy || choices === null} onChange={(e) => { setValue(e.target.value); s.setSaved(false); }}
          aria-describedby="s-exam-link-help" options={options} />
        <Button variant="secondary" loading={s.busy} disabled={value === linked || choices === null} onClick={() => void save()}
          className="self-start sm:self-auto">
          {t("common.save")}
        </Button>
      </div>
      <p id="s-exam-link-help" className="text-sm leading-5 text-slate-600">{t("courses.settings.examLink.help")}</p>
      {loadError && <p className="text-sm text-danger-700">{t("courses.settings.examLink.loadFailed")}</p>}
      <SavedNote show={s.saved} />
      <ErrorMessage error={s.error} />
    </div>
  );
}
// --- TEACHER_TO_STUDENT_MAP §2.6 end ---

export function AccessSection({ course, onSaved }: { course: CourseStaffOut; onSaved: (c: CourseStaffOut) => void }) {
  const { lang, t } = useTranslation();
  return (
    <SectionLayout>
      <Card title={t("courses.settings.access.title")}>
        <div className="space-y-3 text-sm leading-6 text-slate-700">
          <p>{t("courses.settings.access.platformPro")}</p>
          <p>{t("courses.settings.access.practiceFree")}</p>
          <div className="flex flex-wrap gap-2 pt-1">
            <LinkButton size="sm" variant="secondary" href={`/${lang}/admin/access/exams`}>{t("courses.settings.access.paidExamsLink")}</LinkButton>
            <LinkButton size="sm" variant="secondary" href={`/${lang}/admin/access`}>{t("courses.settings.access.proLink")}</LinkButton>
          </div>
          {/* TEACHER_TO_STUDENT_MAP §2.6: the exam a platform lesson course belongs to */}
          {/* one course per exam: shown only while a link exists (to read or clear it) */}
          {!course.template && !course.sandbox_for_template_id && course.exam_course_id && <ExamLinkField course={course} onSaved={onSaved} />}
        </div>
      </Card>
    </SectionLayout>
  );
}
