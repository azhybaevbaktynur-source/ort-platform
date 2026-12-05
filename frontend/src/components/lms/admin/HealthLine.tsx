"use client";

// FB8-5 S4 (STAFF_UX_AUDIT §6): the system health for the overview. ADMIN_REVIEW_2026-12 #24: a problem shows once, as
// a row of "Needs attention" (linking to /admin/health); the separate status line is gone.
import { useCallback, useEffect, useState } from "react";
import { getPlatformHealth, type PlatformHealth } from "@/lib/lms/security";

/** Failed checks of a health answer (database, migrations, email, storage). */
export const failedHealthChecks = (h: PlatformHealth) =>
  [h.database.ok, h.migrations.ok, h.email.ok, h.storage.ok].filter((ok) => !ok).length;

/** One `GET /platform/health` for the overview's attention list. `failed`: the check did not answer. */
export function usePlatformHealth(enabled = true) {
  const [health, setHealth] = useState<PlatformHealth | null>(null);
  const [failed, setFailed] = useState(false);
  const load = useCallback(async () => {
    setFailed(false);
    try { setHealth(await getPlatformHealth()); } catch { setHealth(null); setFailed(true); }
  }, []);
  useEffect(() => { if (enabled) void load(); }, [enabled, load]);
  return { health, failed };
}
