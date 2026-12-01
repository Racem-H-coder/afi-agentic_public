/**
 * Current user role (agent_marches | dg | admin_juridique), shared by the whole app and kept in localStorage.
 * Sent to /chat and /audit (the backend applies its own masks); in the UI it only sets how much
 * technical detail is shown by default — it never grants or removes a business right.
 */
import { useSyncExternalStore } from "react";
import type { Role } from "@/api/client";

export const ROLES: Role[] = ["agent_marches", "dg", "admin_juridique"];
const KEY = "afi.role";
const listeners = new Set<() => void>();

function read(): Role {
  const v = localStorage.getItem(KEY) as Role | null;
  return v && ROLES.includes(v) ? v : "agent_marches";
}

export function setRole(r: Role) {
  localStorage.setItem(KEY, r);
  listeners.forEach((l) => l());
}

export function useRole(): Role {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    read,
    () => "agent_marches",
  );
}

/** DG: decision view (technical details hidden). Legal admin: everything unfolded. */
export const techDetails = (r: Role): "hidden" | "folded" | "open" => (r === "dg" ? "hidden" : r === "admin_juridique" ? "open" : "folded");
