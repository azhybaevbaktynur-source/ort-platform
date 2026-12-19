"use client";

// Finik payments (docs/designs/finik-payments.md): the page Finik sends the student back to (`?id=<payment id>`).
// Only the caller's own payment is readable. It asks the server every 3 s for up to 2 minutes (Finik's webhook, not
// this page, grants Pro): paid → Pro until the new date and the shell refreshed; pending after 2 minutes → «still
// waiting» with a manual check (Pro opens by itself when the payment arrives); review → «we are checking it»; failed →
// try again on /pro.
import React, { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { CheckCircle2, Clock, SearchCheck, XCircle } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { fmtPassEnd } from "@/lib/lms/access";
import { reloadBootstrap } from "@/lib/lms/bootstrap";
import { getPayment, type PaymentOut } from "@/lib/lms/payments";
import { Button, Card, ErrorState, LinkButton, LoadingState } from "@/components/ui";
import { useErrorText } from "@/components/lms/home/useErrorText";
import { StudentPageHeader } from "@/components/lms/student/StudentPageHeader";

const EVERY_MS = 3000;
const MAX_TRIES = 40; // 2 minutes
// Finik appends "?paymentId=<id>&…" to our return link as-is, so `id` arrives as "<uuid>?paymentId=<uuid>":
// take the uuid at the start of `id`, else of `paymentId`.
const LEADING_UUID = /^([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})(?:\?|$)/i;

function paymentIdFrom(params: { get(key: string): string | null }): string | null {
  for (const key of ["id", "paymentId"]) {
    const m = LEADING_UUID.exec(params.get(key) ?? "");
    if (m) return m[1];
  }
  return null;
}

function Result() {
  const { lang, t } = useTranslation();
  const errorText = useErrorText();
  const id = paymentIdFrom(useSearchParams());
  const [payment, setPayment] = useState<PaymentOut | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [waitedLong, setWaitedLong] = useState(false);
  const [checking, setChecking] = useState(false);
  const refreshed = useRef(false);

  const check = useCallback(async (): Promise<PaymentOut | null> => {
    if (!id) return null;
    setChecking(true);
    try {
      const p = await getPayment(id);
      setPayment(p);
      setError(null);
      if (p.status === "paid" && !refreshed.current) {
        refreshed.current = true;
        void reloadBootstrap().catch(() => undefined); // the header's Pro pill
      }
      return p;
    } catch (e) {
      setError(e);
      return null;
    } finally {
      setChecking(false);
    }
  }, [id]);

  useEffect(() => {
    if (!id) return;
    let stop = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let tries = 0;
    const tick = async () => {
      const p = await check();
      if (stop) return;
      if (p && p.status !== "pending") return;
      tries += 1;
      if (tries >= MAX_TRIES) { setWaitedLong(true); return; }
      timer = setTimeout(() => void tick(), EVERY_MS);
    };
    void tick();
    return () => { stop = true; if (timer) clearTimeout(timer); };
  }, [id, check]);

  const title = <StudentPageHeader title={t("access.payment.title")} className="mb-6" />;
  const toPro = <LinkButton variant="secondary" href={`/${lang}/pro`}>{t("access.payment.toPro")}</LinkButton>;

  if (!id) {
    return (
      <div className="w-full max-w-[40rem]">
        {title}
        <Card><p className="text-base leading-6 text-slate-700">{t("access.payment.noId")}</p><div className="mt-4">{toPro}</div></Card>
      </div>
    );
  }
  if (!payment) {
    return (
      <div className="w-full max-w-[40rem]">
        {title}
        {error ? <ErrorState message={errorText(error)} onRetry={() => void check()} /> : <LoadingState label={t("access.payment.checking")} />}
      </div>
    );
  }

  const view = {
    paid: { icon: <CheckCircle2 aria-hidden="true" className="h-6 w-6 shrink-0 text-success-600" />, head: t("access.payment.paidTitle"),
      body: payment.access.ends_at ? t("access.payment.paidBody", { date: fmtPassEnd(payment.access.ends_at, lang, false) }) : "" },
    pending: { icon: <Clock aria-hidden="true" className="h-6 w-6 shrink-0 text-brand-600" />, head: t("access.payment.pendingTitle"),
      body: waitedLong ? t("access.payment.pendingLong") : t("access.payment.pendingBody") },
    review: { icon: <SearchCheck aria-hidden="true" className="h-6 w-6 shrink-0 text-warning-600" />, head: t("access.payment.reviewTitle"),
      body: t("access.payment.reviewBody") },
    failed: { icon: <XCircle aria-hidden="true" className="h-6 w-6 shrink-0 text-danger-600" />, head: t("access.payment.failedTitle"),
      body: t("access.payment.failedBody") },
  }[payment.status];

  return (
    <div className="w-full max-w-[40rem]">
      {title}
      <Card>
        <div className="flex items-start gap-3" role="status" aria-live="polite">
          {view.icon}
          <div className="min-w-0 flex-1">
            <h2 className="text-lg font-semibold leading-7 text-slate-900">{view.head}</h2>
            {view.body && <p className="mt-1 text-base leading-6 text-slate-700">{view.body}</p>}
            <div className="mt-5 flex flex-wrap gap-3">
              {payment.status === "paid" && <LinkButton variant="primary" href={`/${lang}/home`}>{t("access.payment.toHome")}</LinkButton>}
              {payment.status === "pending" && waitedLong && (
                <Button variant="primary" loading={checking} onClick={() => void check()}>{t("access.payment.checkAgain")}</Button>
              )}
              {toPro}
            </div>
          </div>
        </div>
      </Card>
    </div>
  );
}

export default function ProPaymentPage() {
  return (
    <Suspense fallback={null}>
      <Result />
    </Suspense>
  );
}
