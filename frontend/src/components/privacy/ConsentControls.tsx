"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ShieldCheck } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { Button, Card, ConfirmDialog } from "@/components/ui";
import { BOOTSTRAP_KEY, BOOTSTRAP_OPTIONS, fetchBootstrap, type BootstrapOut } from "@/lib/lms/bootstrap";
import { useCached } from "@/lib/lms/swr";
import { allAccepted, NO_ACCEPTS, PolicyAccept, type Accepts } from "./PolicyAccept";
import { getPolicies, giveConsents, withdrawConsent, type PrivacyState } from "./privacyApi";
import { PrivacyError } from "./privacyErrors";

/** legal-l1: `Withdraw consent` for a person of 14 or more, with what it does said before it is done. */
export function WithdrawConsent({ onDone }: { onDone: (s: PrivacyState) => void }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const confirm = async () => {
    setBusy(true);
    setError(null);
    try {
      const next = await withdrawConsent();
      setOpen(false);
      onDone(next);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="mt-3 border-t border-slate-100 pt-3">
      <p className="text-sm text-slate-600">{t("privacy.withdraw.hint")}</p>
      <Button className="mt-2" variant="dangerOutline" onClick={() => { setError(null); setOpen(true); }}>{t("privacy.withdraw.button")}</Button>
      <ConfirmDialog open={open} tone="danger" busy={busy} title={t("privacy.withdraw.confirmTitle")} effect={t("privacy.withdraw.effect")}
        confirmLabel={t("privacy.withdraw.button")} error={error ? <PrivacyError error={error} /> : undefined}
        onConfirm={() => void confirm()} onCancel={() => setOpen(false)} />
    </div>
  );
}

/** The account after a withdrawal: what still works, and the consent box to give it again. */
export function WithdrawnCard({ state, onDone }: { state: PrivacyState; onDone: (s: PrivacyState) => void }) {
  const { t } = useTranslation();
  const [accepted, setAccepted] = useState<Accepts>({ terms: true, consent: false });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const give = async () => {
    setBusy(true);
    setError(null);
    try {
      onDone(await giveConsents(state.needs.map((n) => n.policy_version_id)));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card title={t("privacy.withdrawn.title")}>
      <p className="text-base text-slate-700">{t("privacy.withdrawn.body")}</p>
      <div className="mt-3 border-t border-slate-100 pt-3">
        <PolicyAccept only="consent" value={accepted} onChange={setAccepted} />
        <PrivacyError error={error} className="mt-2" />
        <Button className="mt-2" loading={busy} disabled={!accepted.consent || busy || state.needs.length === 0} onClick={() => void give()}>
          {t("privacy.withdrawn.give")}
        </Button>
      </div>
    </Card>
  );
}

/** The changed documents, once, over the page: both boxes, then the page itself. Data can be managed meanwhile. */
function ReconsentScreen({ onDone }: { onDone: () => Promise<void> }) {
  const { lang, t } = useTranslation();
  const [accepted, setAccepted] = useState<Accepts>(NO_ACCEPTS);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const accept = async () => {
    setBusy(true);
    setError(null);
    try {
      // the current versions at the moment of accepting, so a text changed meanwhile is never accepted unseen
      const ids = (await getPolicies(lang)).filter((p) => p.kind !== "guardian_consent").map((p) => p.id);
      await giveConsents(ids);
      await onDone();
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  };
  return (
    <div className="mx-auto max-w-xl py-4 sm:py-10" data-testid="reconsent">
      <Card>
        <div className="flex items-start gap-3">
          <ShieldCheck className="mt-0.5 h-6 w-6 shrink-0 text-brand-700" aria-hidden="true" />
          <div className="min-w-0">
            <h1 className="text-xl font-semibold text-slate-900">{t("privacy.reconsent.title")}</h1>
            <p className="mt-1 text-base text-slate-700">{t("privacy.reconsent.body")}</p>
          </div>
        </div>
        <div className="mt-4">
          <PolicyAccept value={accepted} onChange={setAccepted} />
        </div>
        <PrivacyError error={error} className="mt-2" />
        <Button className="mt-3" fullWidth loading={busy} disabled={!allAccepted(accepted) || busy} onClick={() => void accept()}>
          {t("privacy.reconsent.accept")}
        </Button>
        <Link href={`/${lang}/privacy`} className="mt-3 inline-flex min-h-11 items-center text-sm font-medium text-brand-700 underline underline-offset-2">
          {t("privacy.reconsent.manage")}
        </Link>
      </Card>
    </div>
  );
}

/**
 * legal-l1: a person of 14 or more who holds older documents than the current ones (a version with
 * `requires_reconsent`) sees the re-consent screen instead of the page until both boxes are accepted. The state is
 * asked again once before the screen shows, so an answer given a moment ago on `/privacy` never brings it back.
 */
export function ReconsentGate({ enabled, children }: { enabled: boolean; children: React.ReactNode }) {
  const boot = useCached<BootstrapOut>(enabled ? BOOTSTRAP_KEY : null, fetchBootstrap, BOOTSTRAP_OPTIONS);
  const p = boot.data?.privacy ?? null;
  const due = enabled && !!p && (p.age_band === "14_17" || p.age_band === "18_plus")
    && (p.consent_state === "ok" || p.consent_state === "legacy") && p.needs.length > 0;
  const [checked, setChecked] = useState(false);
  const refresh = boot.refresh;
  useEffect(() => {
    if (!due || checked) return;
    let alive = true;
    void refresh().finally(() => { if (alive) setChecked(true); });
    return () => { alive = false; };
  }, [due, checked, refresh]);
  if (!due || !checked) return <>{children}</>;
  return <ReconsentScreen onDone={refresh} />;
}
