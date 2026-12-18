"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, ShieldOff, X, XCircle } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { LmsApiError } from "@/lib/lms/client";
import { getDiagnosticGate, type DiagnosticGate } from "@/lib/lms/diagnosticGate";
import {
  findUserByEmail, getRollout, putRollout, type GateFailure, type RolloutFeature, type RolloutFlag, type RolloutIn, type RolloutMode,
} from "@/lib/lms/features";
import { OrgError } from "@/components/lms/org/OrgUi";
import { Badge, Button, Card, ConfirmDialog, Input, LoadingState, cn, focusRing } from "@/components/ui";

const MODES: RolloutMode[] = ["off", "allowlist", "on"];
const FEATURES: RolloutFeature[] = ["diagnostic", "payments"];
const ENV: Record<RolloutFeature, string> = { diagnostic: "LMS_DIAGNOSTIC", payments: "LMS_PAYMENTS" };

/** Admin -> Services: «Включение функций» (E5, docs/designs/e5-rollout.md). One row per staged feature (the diagnostic;
 *  the exam space flag was removed with one course per exam): who sees it (Выкл. · Только список · Для всех), the server's kill switch, the test list as chips
 *  with «Добавить по email». «Для всех» asks first; for the diagnostic the server refuses (409) while the go-live gate
 *  is not green, and a second confirmation turns it on anyway (`force`, audited). */
export function RolloutCard() {
  const { t } = useTranslation();
  return (
    <Card data-testid="rollout" title={t("infra.rollout.title")} description={t("infra.rollout.subtitle")}>
      <div className="divide-y divide-slate-100">
        {FEATURES.map((f) => <FeatureRow key={f} feature={f} />)}
      </div>
    </Card>
  );
}

function FeatureRow({ feature }: { feature: RolloutFeature }) {
  const { t } = useTranslation();
  const [flag, setFlag] = useState<RolloutFlag | null>(null);
  const [gate, setGate] = useState<DiagnosticGate | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [confirmOn, setConfirmOn] = useState(false);
  const [failing, setFailing] = useState<GateFailure[] | null>(null);
  const [email, setEmail] = useState("");
  const [emailError, setEmailError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      setFlag(await getRollout(feature));
      if (feature === "diagnostic") setGate(await getDiagnosticGate());
    } catch (e) {
      setError(e);
    }
  }, [feature]);
  useEffect(() => { void load(); }, [load]);

  const save = async (body: RolloutIn): Promise<boolean> => {
    setBusy(true);
    setError(null);
    try {
      setFlag(await putRollout(feature, body));
      return true;
    } catch (e) {
      if (e instanceof LmsApiError && e.code === "diagnostic_gate_not_green") {
        setFailing((e.details?.failing as GateFailure[] | undefined) ?? []);
      } else {
        setError(e);
      }
      return false;
    } finally {
      setBusy(false);
    }
  };

  const pick = (m: RolloutMode) => {
    if (!flag || busy || m === (flag.stored_mode ?? flag.env_mode)) return;
    if (m === "on") setConfirmOn(true);
    else void save({ mode: m });
  };

  const add = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!flag || busy) return;
    setEmailError(null);
    const want = email.trim();
    if (!want) return;
    setBusy(true);
    let id: string | null = null;
    try {
      const user = await findUserByEmail(want);
      if (!user) setEmailError(t("infra.rollout.notFound"));
      else if (flag.user_ids.includes(user.id)) setEmailError(t("infra.rollout.already"));
      else id = user.id;
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
    if (id && (await save({ user_ids: [...flag.user_ids, id] }))) setEmail("");
  };

  const name = t(`infra.rollout.feature.${feature}`);
  const selected = flag ? (flag.stored_mode ?? flag.env_mode) : null;
  const n = flag?.user_ids.length ?? 0;
  const published = gate ? gate.courses.filter((c) => c.blocks.some((b) => b.published)) : [];
  const gateGreen = published.length > 0 && published.every((c) => c.ready);
  const checkLabel = (k: string) => (k === "no_diagnostic" ? t("infra.rollout.force.noDiagnostic") : t(`infra.diagGate.check.${k}`));

  return (
    <section data-testid={`rollout-${feature}`} data-mode={flag?.mode ?? ""} aria-labelledby={`rollout-${feature}-h`}
      className="min-w-0 py-4 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 id={`rollout-${feature}-h`} className="break-words text-base font-semibold leading-6 text-slate-900">{name}</h3>
          <p className="text-sm leading-5 text-slate-600">{t(`infra.rollout.featureHint.${feature}`)}</p>
        </div>
        {flag ? (
          <Badge data-testid={`rollout-${feature}-state`} tone={flag.mode === "on" ? "success" : flag.mode === "allowlist" ? "info" : "neutral"}>
            {t(`infra.rollout.state.${flag.mode}`, { n })}
          </Badge>
        ) : null}
      </div>
      {error ? <OrgError error={error} onRetry={flag ? undefined : () => void load()} className="mt-3" /> : null}
      {!flag && !error ? <LoadingState label={t("lms.common.loading")} /> : null}
      {flag ? (
        <div className="mt-3 space-y-3">
          {flag.kill_switch ? (
            <p data-testid={`rollout-${feature}-kill`} role="note"
              className="flex items-start gap-2 rounded-xl bg-warning-50 px-3 py-2 text-sm leading-5 text-warning-900">
              <ShieldOff aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />
              <span className="min-w-0 break-words">{t("infra.rollout.killSwitch", { env: ENV[feature] })}</span>
            </p>
          ) : null}
          <div role="radiogroup" aria-label={t("infra.rollout.modeLabel", { feature: name })}
            className="grid w-full grid-cols-[auto_1fr_auto] gap-1 rounded-xl bg-slate-100 p-1 sm:inline-grid sm:w-auto sm:grid-cols-3">
            {MODES.map((m) => (
              <button key={m} type="button" role="radio" aria-checked={selected === m} disabled={busy}
                data-testid={`rollout-${feature}-${m}`} onClick={() => pick(m)}
                className={cn("min-h-11 whitespace-nowrap rounded-lg px-2.5 text-ui font-medium sm:px-3 transition-colors disabled:cursor-not-allowed sm:min-h-9", focusRing,
                  selected === m ? "bg-white text-slate-900 shadow-sm" : "text-slate-600 hover:text-slate-900")}>
                {t(`infra.rollout.mode.${m}`)}
              </button>
            ))}
          </div>
          {flag.stored_mode === null ? (
            <p className="text-meta text-slate-600">{t("infra.rollout.envDefault", { mode: t(`infra.rollout.mode.${flag.env_mode}`) })}</p>
          ) : null}
          {feature === "diagnostic" && gate ? (
            <p data-testid="rollout-diagnostic-gate" data-ready={gateGreen ? "1" : "0"} className="flex items-start gap-2 text-sm leading-5 text-slate-700">
              {gateGreen
                ? <CheckCircle2 aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-success-700" />
                : <XCircle aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-danger-700" />}
              <span className="min-w-0 break-words">
                {published.length === 0 ? t("infra.rollout.gate.none") : t(gateGreen ? "infra.rollout.gate.ready" : "infra.rollout.gate.notReady")}
              </span>
            </p>
          ) : null}
          <div>
            <h4 className="text-sm font-medium text-slate-800">{t("infra.rollout.list", { n })}</h4>
            {flag.mode !== "allowlist" && n > 0 ? <p className="text-meta text-slate-600">{t("infra.rollout.listKept")}</p> : null}
            {flag.users.length === 0 ? (
              <p className="mt-1 text-sm text-slate-600">{t("infra.rollout.listEmpty")}</p>
            ) : (
              <ul className="mt-2 flex flex-wrap gap-2" data-testid={`rollout-${feature}-list`}>
                {flag.users.map((u) => (
                  <li key={u.id} data-testid={`rollout-chip-${u.id}`}
                    className="inline-flex min-w-0 max-w-full items-center gap-1 rounded-full bg-slate-100 py-1 pl-3 pr-1 text-sm leading-5 text-slate-800">
                    <span className="min-w-0 truncate">
                      {u.display_name ? <span className="font-medium">{u.display_name}</span> : null}
                      {u.display_name ? " · " : ""}{u.email}
                    </span>
                    <button type="button" disabled={busy} aria-label={t("infra.rollout.remove", { email: u.email })}
                      onClick={() => void save({ user_ids: flag.user_ids.filter((i) => i !== u.id) })}
                      className={cn("inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-slate-500 hover:bg-slate-200 hover:text-slate-900 disabled:opacity-60 sm:h-7 sm:w-7", focusRing)}>
                      <X aria-hidden="true" className="h-4 w-4" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <form onSubmit={(e) => void add(e)} className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-start" noValidate>
              <Input type="email" inputMode="email" autoComplete="off" value={email} label={t("infra.rollout.add")}
                placeholder={t("infra.rollout.emailPlaceholder")} error={emailError ?? undefined}
                data-testid={`rollout-${feature}-email`} containerClassName="min-w-0 flex-1 sm:max-w-sm"
                onChange={(e) => { setEmail(e.currentTarget.value); setEmailError(null); }} />
              <Button type="submit" variant="secondary" loading={busy} disabled={!email.trim()} className="sm:mt-7"
                data-testid={`rollout-${feature}-add`}>{t("infra.rollout.addButton")}</Button>
            </form>
          </div>
        </div>
      ) : null}
      <ConfirmDialog open={confirmOn} title={t("infra.rollout.confirmOn.title")} object={name}
        effect={t("infra.rollout.confirmOn.effect")} confirmLabel={t("infra.rollout.confirmOn.confirm")} busy={busy}
        onCancel={() => setConfirmOn(false)}
        onConfirm={async () => { await save({ mode: "on" }); setConfirmOn(false); }} />
      <ConfirmDialog open={failing !== null} tone="danger" title={t("infra.rollout.force.title")} object={name}
        effect={
          <>
            <p>{t("infra.rollout.force.effect")}</p>
            <ul className="mt-2 list-disc space-y-1 pl-5" data-testid="rollout-force-list">
              {(failing ?? []).map((f, i) => (
                <li key={f.course_id ?? i} className="break-words">
                  {f.language
                    ? t("infra.rollout.force.course", { language: t(`courses.languages.${f.language}`), checks: f.checks.map(checkLabel).join(", ") })
                    : f.checks.map(checkLabel).join(", ")}
                </li>
              ))}
            </ul>
          </>
        }
        confirmLabel={t("infra.rollout.force.confirm")} busy={busy}
        onCancel={() => setFailing(null)}
        onConfirm={async () => { if (await save({ mode: "on", force: true })) setFailing(null); }} />
      <span className="sr-only" aria-live="polite">{flag ? t(`infra.rollout.state.${flag.mode}`, { n }) : ""}</span>
    </section>
  );
}
