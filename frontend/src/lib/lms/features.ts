import { lmsFetch } from "./client";
import { listUsers } from "./admin";

/** E5 rollout switches (docs/designs/e5-rollout.md): `GET/PUT /admin/features/{diagnostic|payments}` (platform admin, audited; payments: docs/designs/finik-payments.md). The effective mode is `off` when the server's env
 *  says `off` (kill switch), else the stored mode, else the env value. */
export type RolloutMode = "off" | "allowlist" | "on";
export type RolloutFeature = "diagnostic" | "payments";

export interface RolloutUser {
  id: string;
  email: string;
  display_name: string | null;
}

export interface RolloutFlag {
  mode: RolloutMode;
  env_mode: RolloutMode;
  stored_mode: RolloutMode | null;
  kill_switch: boolean;
  user_ids: string[];
  users: RolloutUser[];
}

export interface RolloutIn {
  mode?: RolloutMode;
  user_ids?: string[];
  /** Diagnostic only: turn on although the go-live gate is not green (audited with the failing checks). */
  force?: boolean;
}

/** The 409 `diagnostic_gate_not_green` details: the exam courses that fail, with the failing check keys. */
export interface GateFailure {
  course_id: string | null;
  language: string | null;
  checks: string[];
}

const PATH: Record<RolloutFeature, string> = { diagnostic: "/admin/features/diagnostic", payments: "/admin/features/payments" };

export const getRollout = (f: RolloutFeature) => lmsFetch<RolloutFlag>(PATH[f]);
export const putRollout = (f: RolloutFeature, body: RolloutIn) => lmsFetch<RolloutFlag>(PATH[f], { method: "PUT", body });

/** The account with exactly this email (case-insensitive), through the admin user search (`GET /platform/users?q=`). */
export async function findUserByEmail(email: string): Promise<RolloutUser | null> {
  const want = email.trim().toLowerCase();
  if (!want) return null;
  const page = await listUsers({ q: want, limit: 10 });
  const u = page.items.find((x) => x.email.toLowerCase() === want);
  return u ? { id: u.id, email: u.email, display_name: u.display_name ?? null } : null;
}
