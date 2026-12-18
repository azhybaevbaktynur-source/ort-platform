import { lmsFetch } from "./client";
import type { OfferOut, PlanId } from "./access";

/** Finik QR payments (docs/designs/finik-payments.md): `POST /me/pro/checkout`, `GET /me/pro/payments/{id}`. */
export type PaymentStatus = "pending" | "paid" | "failed" | "review";

export interface CheckoutOut {
  payment_id: string;
  checkout_url: string;
}

export interface PaymentOut {
  id: string;
  plan: PlanId;
  amount_kgs: number;
  status: PaymentStatus;
  created_at: string;
  paid_at: string | null;
  access: OfferOut["status"];
}

export const startCheckout = (plan: PlanId, lang: string) =>
  lmsFetch<CheckoutOut>("/me/pro/checkout", { method: "POST", body: { plan, lang } });

export const getPayment = (id: string) => lmsFetch<PaymentOut>(`/me/pro/payments/${encodeURIComponent(id)}`);

/** The browser goes only to an https page on a Finik domain (the server checks the same before answering). */
export function isFinikCheckoutUrl(url: string): boolean {
  try {
    const u = new URL(url);
    const host = u.hostname.toLowerCase();
    return u.protocol === "https:" && (host === "finik.kg" || host.endsWith(".finik.kg"));
  } catch {
    return false;
  }
}
