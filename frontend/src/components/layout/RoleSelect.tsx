import { useTranslation } from "react-i18next";
import { UserRound } from "lucide-react";
import type { Role } from "@/api/client";
import { ROLES, setRole, useRole } from "@/lib/role";

/** User role selector (agent_marches | dg | admin_juridique): sets the technical detail level and is sent to /chat and /audit. */
export function RoleSelect() {
  const { t } = useTranslation();
  const role = useRole();
  return (
    <label className="relative flex items-center gap-1 rounded-full bg-muted/70 py-1 pe-1 ps-2 text-[11px] font-semibold text-secondary-foreground max-sm:p-1.5">
      <UserRound className="size-3.5 shrink-0 text-muted-foreground" />
      <span className="sr-only">{t("role.label")}</span>
      <select
        value={role}
        onChange={(e) => setRole(e.target.value as Role)}
        className="cursor-pointer truncate bg-transparent py-0.5 pe-1 outline-none max-sm:absolute max-sm:inset-0 max-sm:opacity-0"
        aria-label={t("role.label")}
      >
        {ROLES.map((r) => (
          <option key={r} value={r}>
            {t(`role.${r}`)}
          </option>
        ))}
      </select>
    </label>
  );
}
