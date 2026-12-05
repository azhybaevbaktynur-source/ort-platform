"use client";

import React from "react";
import { useTranslation } from "@/lib/i18n/context";
import { LmsApiError } from "@/lib/lms/client";
import { EmptyState, LinkButton } from "@/components/ui";

/** Admin fix round #5: the API answered 404 (wrong or old id). Retrying cannot help, so the page shows `AdminNotFound`. */
export function isNotFoundError(error: unknown): boolean {
  return error instanceof LmsApiError && error.status === 404;
}

/** Admin not-found empty state: what was not found, why, and one link back to its list (no Retry). */
export function AdminNotFound({ title, backHref, backLabel }: { title: string; backHref: string; backLabel: string }) {
  const { t } = useTranslation();
  return (
    <EmptyState
      mascot="thinking"
      title={<span role="heading" aria-level={2} data-testid="admin-not-found">{title}</span>}
      description={t("platformAdmin.notFound.body")}
      action={<LinkButton href={backHref} variant="secondary">{backLabel}</LinkButton>}
    />
  );
}
