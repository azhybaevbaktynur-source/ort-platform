"use client";

import React from "react";
import { useTranslation } from "@/lib/i18n/context";
import { AdminNotFound } from "@/components/lms/admin/AdminNotFound";

/** Admin fix round #7: an unknown admin URL keeps the admin navigation and links back to the overview. */
export default function AdminNotFoundPage() {
  const { lang, t } = useTranslation();
  return (
    <div className="pt-6">
      <AdminNotFound title={t("platformAdmin.notFound.page")} backHref={`/${lang}/admin`} backLabel={t("platformAdmin.notFound.backOverview")} />
    </div>
  );
}
