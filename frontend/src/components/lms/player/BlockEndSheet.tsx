"use client";

// Session A3 (audit 02 §5.2; DIAGNOSTIC_UX_RESEARCH §2): the end of a diagnostic block in the player (`end:
// diagnostic_next`). «Далее» at the block's last question opens it. Unanswered questions are named and never count as
// mistakes (owner D1: there is no «Не знаю» button, skipping is just «Далее»). «Продолжить: <часть> · ≈ N мин» submits
// the block and opens the next one; «Сохранить и выйти» submits it and goes back to the course; after the last block
// the primary action shows the plan. Closing the sheet returns to the block's questions.
import React from "react";
import { useTranslation } from "@/lib/i18n/context";
import { partLabel, useProfile } from "@/lib/lms/profile";
import { ErrorMessage } from "@/components/lms/ErrorMessage";
import { Button, Sheet } from "@/components/ui";
import type { BlockContext } from "./usePlayerSettings";

export type BlockEndAction = "next" | "exit" | "plan";

export function BlockEndSheet({ open, block, items, unanswered, busy, error, onAction, onClose }: {
  open: boolean;
  block: BlockContext | null;
  items: number;
  unanswered: number;
  busy: BlockEndAction | null;
  error: unknown;
  onAction: (action: BlockEndAction) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const profile = useProfile();
  const next = block?.next ?? null;
  const part = block ? partLabel(t, profile, block.part) : null;
  return (
    <Sheet open={open} onClose={() => { if (!busy) onClose(); }}
      title={block ? t("plan.diag.blockDone", { n: block.blockNo }) : t("plan.diag.kicker")}
      footer={
        <div className="flex w-full flex-col gap-2">
          {next ? (
            <>
              <Button data-testid="block-end-continue" className="w-full" loading={busy === "next"} disabled={!!busy}
                onClick={() => onAction("next")}>
                {t("plan.diag.continueNext", { part: partLabel(t, profile, next.part), minutes: next.minutes ?? 0 })}
              </Button>
              <Button data-testid="block-end-exit" variant="secondary" className="w-full" loading={busy === "exit"}
                disabled={!!busy} onClick={() => onAction("exit")}>
                {t("plan.diag.saveExit")}
              </Button>
            </>
          ) : (
            <Button data-testid="block-end-plan" className="w-full" loading={busy === "plan"} disabled={!!busy}
              onClick={() => onAction("plan")}>
              {t("plan.diag.seePlan")}
            </Button>
          )}
        </div>
      }>
      <div data-testid="block-end-sheet" className="space-y-2">
        <p className="text-ui font-medium text-slate-900">
          {part ? `${part} · ` : ""}{t("plan.diag.factItems", { count: items })}
        </p>
        {unanswered > 0 ? (
          <p data-testid="block-end-unanswered" className="text-body text-slate-700">{t("plan.diag.unansweredNote", { count: unanswered })}</p>
        ) : null}
        {block && !next ? <p className="text-body text-slate-700">{t("plan.diag.allDone")}</p> : null}
        {block && next ? (
          <p className="text-meta text-slate-600">
            {t("plan.diag.remaining", { count: block.remainingAfter, minutes: block.remainingMinutesAfter })}
          </p>
        ) : null}
        {error ? <ErrorMessage error={error} /> : null}
      </div>
    </Sheet>
  );
}
