"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Plus } from "lucide-react";
import { useParams, useRouter } from "next/navigation";
import { useTranslation } from "@/lib/i18n/context";
import { deleteQuestion, getBank, listQuestions, moveQuestion, restoreQuestion } from "@/lib/lms/content";
import { QUESTION_TYPES, type BankOut, type QuestionSummaryOut, type QuestionType } from "@/lib/lms/contentTypes";
import { useCourse } from "@/components/lms/CourseContext";
import { Pager } from "@/components/lms/Pager";
import { BankFilters, EMPTY_FILTERS, type BankFilterState } from "@/components/lms/content/BankFilters";
import { BankHeader } from "@/components/lms/content/BankHeader";
import { ContentError } from "@/components/lms/content/ContentError";
import { QuestionRow } from "@/components/lms/content/QuestionRow";
import { useCanEditBank } from "@/components/lms/content/StaffGate";
import { ShareBankHint, ShareBankToggle, shareHintVisible, shareToggleVisible } from "@/components/lms/content/ShareBankToggle";
import { getBankSharing, type BankSharingOut } from "@/lib/lms/organizations"; // Phase 9 S2
import { Button, ConfirmDialog, EmptyState, LoadingState, MenuButton } from "@/components/ui";
import { MoveToBankDialog } from "@/components/lms/content/MoveToBankDialog";
import { isOrtFamily, useTemplateUi } from "@/lib/lms/templates";
import { MathRenderer } from "@/components/math/MathRenderer";
import { useQuestionTypes } from "@/components/lms/content/useQuestionTypes"; // Phase 10

export default function BankQuestionsPage() {
  const { lang, t } = useTranslation();
  const router = useRouter();
  const { bankId } = useParams<{ bankId: string }>();
  const { course } = useCourse();
  const questionTypes = useQuestionTypes();
  const isOrt = isOrtFamily(useTemplateUi());
  const [toMove, setToMove] = useState<QuestionSummaryOut | null>(null);
  const [bank, setBank] = useState<BankOut | null>(null);
  const canEdit = useCanEditBank(bank); // Phase 9 S2: `bank.can_edit` (org admins on shared banks)
  // --- Phase 9 S2 --- sharing state for the "⋯" menu (never asked in ORT courses)
  const [sharing, setSharing] = useState<BankSharingOut | null>(null);
  useEffect(() => {
    if (isOrt) return;
    let alive = true;
    getBankSharing(course.id).then((s) => { if (alive) setSharing(s); }).catch(() => { if (alive) setSharing(null); });
    return () => { alive = false; };
  }, [course.id, isOrt]);
  const [filters, setFilters] = useState<BankFilterState>(EMPTY_FILTERS);
  const [applied, setApplied] = useState<BankFilterState>(EMPTY_FILTERS);
  const [items, setItems] = useState<QuestionSummaryOut[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [rowBusy, setRowBusy] = useState(false);
  const [toDelete, setToDelete] = useState<QuestionSummaryOut | null>(null);
  const [actionError, setActionError] = useState<unknown>(null);

  // Debounce filters (300 ms) before hitting the API.
  useEffect(() => {
    const id = setTimeout(() => setApplied(filters), 300);
    return () => clearTimeout(id);
  }, [filters]);

  useEffect(() => {
    getBank(course.id, bankId).then(setBank).catch(setError);
  }, [course.id, bankId]);

  const load = useCallback(async (next?: string | null) => {
    setLoading(true);
    setError(null);
    try {
      const page = await listQuestions(course.id, bankId, {
        q: applied.q, type: applied.type, language: applied.language, section: applied.section, topic: applied.topic,
        difficulty: applied.difficulty, tag: applied.tag, deleted: applied.deleted || undefined, cursor: next, limit: 50,
      });
      setItems((p) => (next ? [...p, ...page.items] : page.items));
      setCursor(page.next_cursor);
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, [course.id, bankId, applied]);
  useEffect(() => { void load(); }, [load]);

  const act = async (fn: () => Promise<unknown>) => {
    setRowBusy(true);
    setActionError(null);
    try {
      await fn();
      await load();
    } catch (e) {
      setActionError(e);
    } finally {
      setRowBusy(false);
      setToDelete(null);
    }
  };

  const newQuestion = (type?: QuestionType) => router.push(`/${lang}/courses/${course.id}/bank/${bankId}/new${type ? `?type=${type}` : ""}`);

  return (
    <div className="space-y-4">
      {/* Phase 6b S11b (UX 1): "New question" is the page's primary button with a menu of the same question types. */}
      <BankHeader courseId={course.id} bank={bank} active="questions"
        primaryAction={canEdit ? (!isOrt ? (
          <Button leftIcon={<Plus aria-hidden="true" className="h-4 w-4" />} onClick={() => newQuestion()}>{t("bank.questions.new")}</Button>
        ) : (
          <MenuButton label={t("bank.questions.new")} leftIcon={<Plus aria-hidden="true" className="h-4 w-4" />}
            items={questionTypes.map((ty) => ({ id: ty, label: t(`bank.types.${ty}.name`), description: t(`bank.types.${ty}.hint`) }))}
            onSelect={(ty) => newQuestion(ty as QuestionType)} />
        )) : undefined}
        secondaryActions={!isOrt && bank && canEdit && shareToggleVisible(bank, sharing) ? (
          <ShareBankToggle courseId={course.id} bank={bank} sharing={sharing} onChanged={setBank} />
        ) : !isOrt && shareHintVisible(bank, sharing, !!course.my_enrollment.read_only) ? <ShareBankHint /> : undefined} />
      <BankFilters value={filters} onChange={setFilters} />
      <ContentError error={error || actionError} onRetry={error ? () => load() : undefined} />
      {loading && items.length === 0 && !error && <LoadingState rows={3} />}
      {!loading && !error && items.length === 0 && <EmptyState title={t("bank.questions.empty")} />}
      {items.length > 0 && (
        <ul className="divide-y divide-slate-100 rounded-2xl border border-slate-200 bg-white">
          {items.map((q) => (
            <QuestionRow key={q.id} courseId={course.id} q={q} busy={rowBusy} canEdit={canEdit}
              onMove={(d) => void act(() => moveQuestion(course.id, q.id, d))}
              onDelete={() => setToDelete(q)}
              onMoveToBank={bank?.assessment ? () => setToMove(q) : undefined}
              onRestore={() => void act(() => restoreQuestion(course.id, q.id))} />
          ))}
        </ul>
      )}
      <Pager nextCursor={cursor} loading={loading} onMore={() => load(cursor)} />
      <MoveToBankDialog open={!!toMove} courseId={course.id} questionId={toMove?.id ?? null} banksHref={`/${lang}/courses/${course.id}/bank`}
        onCancel={() => setToMove(null)} onDone={() => { setToMove(null); void load(); }} />
      <ConfirmDialog open={!!toDelete} tone="danger" busy={rowBusy} title={t("bank.questions.deleteTitle")}
        object={toDelete ? (toDelete.stem_excerpt ? <MathRenderer content={toDelete.stem_excerpt} className="!text-sm line-clamp-3" /> : t("bank.questions.noStem")) : undefined}
        effect={t("bank.questions.deleteBody")}
        confirmLabel={t("bank.questions.delete")} onConfirm={() => toDelete && void act(() => deleteQuestion(course.id, toDelete.id))}
        onCancel={() => setToDelete(null)} />
    </div>
  );
}
