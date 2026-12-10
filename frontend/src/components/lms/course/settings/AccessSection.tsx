"use client";

// FB8-5 S3 (STAFF_UX_AUDIT 5): Access / Pro: what Pro means for this course. Pro is owned by the
// server and the platform admin (Admin → Pro), so this section only explains and links; it changes nothing there.
// Fix round 2026-11-12 (1d): the settings page shows this section to platform admins on platform courses only (the
// server refuses everyone else anyway); the course status card moved to General. One course per exam S3: the exam link
// picker is gone (lessons live in the exam course; the server refuses a new link, `exam_link_retired`).
import React from "react";
import { useTranslation } from "@/lib/i18n/context";
import type { CourseStaffOut } from "@/lib/lms/types";
import { Card, LinkButton } from "@/components/ui";
import { SectionLayout } from "./shared";

// `course`, `onSaved`: kept for the settings page (the section changes nothing now)
export function AccessSection(_props: { course: CourseStaffOut; onSaved: (c: CourseStaffOut) => void }) {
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
        </div>
      </Card>
    </SectionLayout>
  );
}
