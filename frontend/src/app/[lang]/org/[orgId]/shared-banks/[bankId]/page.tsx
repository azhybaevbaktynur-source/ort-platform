"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { useTranslation } from "@/lib/i18n/context";
import { fmtApiDate } from "@/lib/format";
import { pickLocalized } from "@/lib/lms/localized";
import { getSharedBank, listSharedBankPassages, listSharedBankQuestions } from "@/lib/lms/organizations";
import { staffToStudentQuestion } from "@/lib/lms/staffQuestion";
import type { SharedBankRowOut } from "@/lib/lms/types";
import type { QuestionStaffOut } from "@/lib/lms/contentTypes";
import { Button, EmptyState, LinkButton, LoadingState, PageHeader } from "@/components/ui";
import { QuestionView } from "@/components/lms/question/QuestionView";
import { useOrg } from "@/components/lms/org/OrgShell";
import { LoadError } from "@/components/lms/org/OrgUi";
import { useCursorList } from "@/components/lms/admin/useCursorList";

const errCode = (e: unknown) => (e as { code?: string } | null)?.code;
const errStatus = (e: unknown) => (e as { status?: number } | null)?.status;

/**
 * Staff redesign R8 (R1 linkage gap): one bank shared in the organization's tree, read-only. The questions in the one
 * question card (`QuestionView`, preview) and the bank's passages; both paginated. CP-1: an org admin who teaches in no
 * organization of the tree gets the title and counts only (`shared_bank_content_forbidden`), and edits the bank in
 * its course as before (`can_edit_bank`).
 */
export default function OrgSharedBankPage() {
  const { lang, t } = useTranslation();
  const { org, crumbs } = useOrg();
  const { bankId } = useParams<{ bankId: string }>();
  const [bank, setBank] = useState<SharedBankRowOut | null>(null);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      setBank(await getSharedBank(org.id, bankId));
    } catch (e) {
      setError(e);
    }
  }, [org.id, bankId]);
  useEffect(() => { void load(); }, [load]);

  const listCrumb = { label: t("sharedBanks.nav"), href: `/${lang}/org/${org.id}/shared-banks` };
  if (!bank) {
    return (
      <div>
        <PageHeader title={t("sharedBanks.nav")} breadcrumbs={crumbs(listCrumb)} />
        {errStatus(error) === 404 ? <EmptyState title={t("sharedBanks.detail.notFound")} />
          : error ? <LoadError error={error} onRetry={load} /> : <LoadingState label={t("lms.common.loading")} />}
      </div>
    );
  }
  const course = pickLocalized(bank.course_title, lang) || "—";
  return (
    <div>
      <PageHeader title={bank.title} breadcrumbs={crumbs(listCrumb, { label: bank.title })}
        secondaryActions={org.my_role === "org_admin" ? (
          <LinkButton variant="secondary" href={`/${lang}/courses/${bank.course_id}/bank/${bank.id}`}>{t("sharedBanks.detail.edit")}</LinkButton>
        ) : undefined}>
        <p className="mt-1 break-words text-sm text-slate-600">
          {t("sharedBanks.from", { course, org: bank.organization_name })}
          {bank.shared_by ? ` · ${t("sharedBanks.sharedBy", { name: bank.shared_by.display_name || bank.shared_by.email })}` : ""}
          {bank.shared_at ? ` · ${fmtApiDate(bank.shared_at, lang)}` : ""}
        </p>
        {bank.description && <p className="mt-1 max-w-prose break-words text-sm text-slate-700">{bank.description}</p>}
      </PageHeader>
      {bank.question_count > 0 && <Questions orgId={org.id} bank={bank} />}
      {bank.passage_count > 0 && <Passages orgId={org.id} bank={bank} />}
    </div>
  );
}

function SectionTitle({ id, title, count }: { id: string; title: string; count: number }) {
  return (
    <h2 id={id} className="flex items-baseline gap-2 text-base font-semibold text-slate-900">
      {title}<span className="text-sm font-normal tabular-nums text-slate-600">{count}</span>
    </h2>
  );
}

function Questions({ orgId, bank }: { orgId: string; bank: SharedBankRowOut }) {
  const { t } = useTranslation();
  const list = useCursorList(useCallback((cursor: string | null) => listSharedBankQuestions(orgId, bank.id, { cursor }), [orgId, bank.id]));
  const forbidden = errCode(list.error) === "shared_bank_content_forbidden";
  return (
    <section aria-labelledby="sb-questions" className="mt-6" data-testid="shared-bank-questions">
      <SectionTitle id="sb-questions" title={t("sharedBanks.detail.questions")} count={bank.question_count} />
      {forbidden ? (
        <p role="status" className="mt-2 text-sm text-slate-600">{t("sharedBanks.detail.teachersOnly")}</p>
      ) : list.error && list.items.length === 0 ? (
        <LoadError error={list.error} onRetry={list.reload} />
      ) : (
        <>
          <ol className="mt-2 divide-y divide-slate-200 border-y border-slate-200">
            {list.items.map((q: QuestionStaffOut, i) => (
              <li key={q.id} className="py-4" data-testid="shared-bank-question">
                <p className="mb-2 text-sm font-medium text-slate-600">{t("sharedBanks.detail.questionN", { n: i + 1 })}</p>
                <QuestionView question={staffToStudentQuestion(q)} choiceOrder={null} mode="preview" density="compact" response={null} />
              </li>
            ))}
          </ol>
          {list.loading && <LoadingState label={t("lms.common.loading")} rows={list.items.length ? 1 : 2} />}
          {list.cursor && !list.loading && (
            <Button variant="secondary" onClick={list.loadMore} className="mt-3 w-full sm:w-auto">{t("sharedBanks.more")}</Button>
          )}
        </>
      )}
    </section>
  );
}

function Passages({ orgId, bank }: { orgId: string; bank: SharedBankRowOut }) {
  const { t } = useTranslation();
  const list = useCursorList(useCallback((cursor: string | null) => listSharedBankPassages(orgId, bank.id, { cursor }), [orgId, bank.id]));
  // CP-1: the questions section already says why the content is closed
  if (errCode(list.error) === "shared_bank_content_forbidden") return null;
  return (
    <section aria-labelledby="sb-passages" className="mt-8" data-testid="shared-bank-passages">
      <SectionTitle id="sb-passages" title={t("sharedBanks.detail.passages")} count={bank.passage_count} />
      {list.error && list.items.length === 0 ? <LoadError error={list.error} onRetry={list.reload} /> : (
        <>
          <ul className="mt-2 divide-y divide-slate-200 border-y border-slate-200">
            {list.items.map((p) => (
              <li key={p.id} className="py-3">
                <p className="break-words font-medium text-slate-900">{p.title || t("bank.passages.untitled")}</p>
                <p className="mt-0.5 line-clamp-2 break-words text-sm text-slate-600">{p.body_excerpt}</p>
                <p className="mt-0.5 text-sm text-slate-600">{t("bank.passages.questionCount", { n: p.question_count })}</p>
              </li>
            ))}
          </ul>
          {list.loading && <LoadingState label={t("lms.common.loading")} rows={1} />}
          {list.cursor && !list.loading && (
            <Button variant="secondary" onClick={list.loadMore} className="mt-3 w-full sm:w-auto">{t("sharedBanks.more")}</Button>
          )}
        </>
      )}
    </section>
  );
}
