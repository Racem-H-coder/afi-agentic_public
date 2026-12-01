import { useTranslation } from "react-i18next";
import { cn } from "@/lib/utils";
import { EtiquetteBadge } from "./badges";

const TEINTES: Record<string, string> = {
  conforme: "bg-status-green/10 text-status-green",
  anomalie: "bg-status-red/10 text-status-red",
};

/** Threshold verdict as a chip (everything but « conforme » / « anomalie » is orange). Reads the rule's `resultat`. */
export function StatutSeuil({ resultat }: { resultat: unknown }) {
  const { t } = useTranslation();
  const r = (resultat ?? {}) as { statut?: string; mentions?: { etiquette?: string }[] };
  if (!r.statut) return null;
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      <span data-statut={r.statut} className={cn("rounded-full px-2.5 py-0.5 text-[11px] font-bold", TEINTES[r.statut] ?? "bg-status-orange/10 text-status-orange")}>
        {t(`passation.statut.${r.statut}`)}
      </span>
      {r.statut === "non_recommande" && <EtiquetteBadge etiquette={r.mentions?.[0]?.etiquette} />}
    </span>
  );
}
