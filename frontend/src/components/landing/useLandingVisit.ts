"use client";

import { useEffect, useState } from "react";
import { API_BASE_URL } from "@/lib/apiBase";
import { useAuth } from "@/lib/auth-context";
import { useTranslation } from "@/lib/i18n/context";

// Step 3c D5 (LANDING_DESIGN §6): one first-party count per landing page load, signed-out visitors only. No cookie,
// no id, no third party: the body is `{kind, lang}` and nothing else. The answer carries the lowest Pro price the owner
// has set (null while unset). Module state: once per page load, also across a language switch.
let sent = false;
let price: number | null = null;

export function useLandingVisit(): number | null {
  const { lang } = useTranslation();
  const { user, loading } = useAuth();
  const [from, setFrom] = useState<number | null>(price);
  useEffect(() => {
    if (loading || user || sent) return;
    sent = true;
    fetch(`${API_BASE_URL}/public/visit`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ kind: "landing_view", lang }),
      credentials: "omit", cache: "no-store", keepalive: true,
    })
      .then((r) => (r.ok ? r.json() : null))
      .then((d: { pro_from_kgs?: number | null } | null) => {
        if (d && typeof d.pro_from_kgs === "number") { price = d.pro_from_kgs; setFrom(price); }
      })
      .catch(() => { /* a count is never worth an error on the page */ });
  }, [loading, user, lang]);
  return from;
}
