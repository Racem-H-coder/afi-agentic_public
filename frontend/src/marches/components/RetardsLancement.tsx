/**
 * « Retards de lancement » (kpis.retards_lancement): TUNEPS insertion later than the month planned in the plan.
 * Only positive gaps are shown — a negative gap (launched before the planned month) most likely comes from a
 * plan ↔ suivi matching error, so it is not put forward. Always [Indicatif] + « rapprochement à vérifier ».
 */
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { CalendarArrowUp } from "lucide-react";
import type { RetardLancement } from "@/api/client";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { AutoText, EtiquetteBadge } from "./badges";
import { fmtDate } from "@/lib/format";

export function RetardsLancement({ retards }: { retards: RetardLancement[] }) {
  const { t } = useTranslation();
  const rows = retards.filter((r) => r.ecart_mois > 0).sort((a, b) => b.ecart_mois - a.ecart_mois);
  const formule = retards[0]?.formule;
  return (
    <Card className="gap-3">
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2">
          <CalendarArrowUp className="size-4 text-status-orange" /> {t("ret.title")}
          <EtiquetteBadge etiquette="Indicatif" className="ms-auto" />
        </CardTitle>
        <CardDescription>
          {t("ret.sub")} · <span className="font-semibold text-status-orange">{t("ret.verify")}</span>
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-1.5">
        {rows.length === 0 && <p className="text-sm text-muted-foreground">{t("ret.none")}</p>}
        {rows.map((r) => (
          <Tooltip key={`${r.reference}-${r.plan_numero}`}>
            <TooltipTrigger asChild>
              <Link to={`/pilot/marche?ref=${encodeURIComponent(r.reference ?? "")}`} className="flex items-center gap-3 rounded-xl bg-muted/40 px-3 py-2.5 transition-colors hover:bg-accent">
                <span className="num w-16 shrink-0 font-mono text-xs font-bold text-afi-blue">{r.reference}</span>
                <span className="min-w-0 flex-1 text-xs text-muted-foreground">
                  {t("ret.prevu", { m: r.mois_prevu_annonce })} → <span className="num">{fmtDate(r.date_insertion_tuneps)}</span>
                </span>
                <span className="num shrink-0 rounded-lg bg-status-orange/10 px-2 py-0.5 text-xs font-bold text-status-orange">{t("ret.months", { n: r.ecart_mois })}</span>
              </Link>
            </TooltipTrigger>
            <TooltipContent>
              <span className="block">
                {t("marche.plan_numero")} {r.plan_numero}
              </span>
              <AutoText as="span" className="block text-[11px] text-white/80">
                {r.statut_rapprochement ?? ""}
              </AutoText>
            </TooltipContent>
          </Tooltip>
        ))}
        {formule && (
          <p dir="auto" className="pt-1 text-[11px] italic text-muted-foreground">
            {formule}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
