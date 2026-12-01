/**
 * « Prochaines échéances » (GET /echeances?horizon_jours=90): horizontal timeline, most imminent first.
 * The colour follows `niveau`, computed by the back end from its configuration [Indicatif]; no threshold here.
 */
import { useTranslation } from "react-i18next";
import { useLocalized } from "@/lib/localized";
import { Link } from "react-router";
import { motion } from "motion/react";
import { CalendarClock, FileCheck2, Gavel, Hourglass, TimerOff, type LucideIcon } from "lucide-react";
import type { Echeance } from "@/api/client";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { EASE } from "@/components/motion";
import { AutoText, EtiquetteBadge } from "./badges";
import { fmtDate } from "@/lib/format";
import { cn } from "@/lib/utils";

const ICON: Record<Echeance["type"], LucideIcon> = {
  avis_cm_csm: Gavel,
  decision_ca: FileCheck2,
  j120_45: Hourglass,
  validite_offres: TimerOff,
};

const NIVEAUX = ["critique", "attention", "normal"] as const;
const FOND: Record<Echeance["niveau"], string> = { critique: "bg-status-red", attention: "bg-status-orange", normal: "bg-afi-navy" };

export function EcheancesFrise({ echeances, horizon }: { echeances: Echeance[]; horizon: number }) {
  const { t } = useTranslation();
  const loc = useLocalized();
  const rows = [...echeances].sort((a, b) => a.jours_restants - b.jours_restants);
  const seuils = rows[0]?.niveau_seuils;
  return (
    <div className="rounded-2xl bg-card p-5 shadow-[0_1px_2px_rgba(15,35,56,0.04),0_10px_30px_-18px_rgba(23,89,139,0.25)]">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 font-bold text-afi-navy">
          <CalendarClock className="size-4 text-afi-teal" /> {t("ech.title", { n: horizon })}
        </h3>
        <span className="text-[11px] text-muted-foreground">{t("ech.sub")}</span>
      </div>
      {seuils && (
        <ul data-legende className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-muted-foreground">
          {NIVEAUX.map((n) => (
            <li key={n} className="flex items-center gap-1.5">
              <span className={cn("size-2.5 rounded-full", FOND[n])} aria-hidden />
              {t(`ech.niveau.${n}`, { n: n === "critique" ? seuils.critique_jours : seuils.attention_jours })}
            </li>
          ))}
          <li>
            <EtiquetteBadge etiquette="Indicatif" />
          </li>
        </ul>
      )}
      {rows.length === 0 ? (
        <p className="py-4 text-center text-sm text-muted-foreground">{t("ech.empty")}</p>
      ) : (
        <div className="scrollbar-none -mx-1 overflow-x-auto px-1 pb-1">
          <ol className="relative flex min-w-max gap-3">
            <span className="absolute inset-x-6 top-[22px] h-0.5 bg-afi-navy/20" aria-hidden />
            {rows.map((e, i) => {
              const Icon = ICON[e.type] ?? CalendarClock;
              return (
                <motion.li
                  key={`${e.reference}-${e.type}-${i}`}
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.35, delay: i * 0.05, ease: EASE }}
                  className="relative w-52 shrink-0"
                  data-niveau={e.niveau}
                >
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <Link to={`/pilot/marche?ref=${encodeURIComponent(e.reference ?? "")}`} className="group block">
                        <span className={cn("num relative z-10 mx-auto flex h-11 w-fit min-w-11 items-center justify-center gap-1 rounded-full px-3 text-sm font-bold text-white shadow-sm", FOND[e.niveau])}>
                          <Icon className="size-3.5" />
                          {t("ech.days", { n: e.jours_restants })}
                        </span>
                        <div className="mt-2 rounded-xl bg-muted/40 p-3 text-center transition-colors group-hover:bg-accent">
                          <div className="num font-mono text-sm font-bold text-afi-blue">{e.reference ?? "—"}</div>
                          <div className="text-[11px] font-semibold">{t(`ech.type.${e.type}`, loc(e.libelles, e.libelle))}</div>
                          <div className="num text-[11px] text-muted-foreground">{fmtDate(e.date)}</div>
                          <AutoText as="div" className="mt-1 truncate text-[11px] text-muted-foreground">
                            {e.objet}
                          </AutoText>
                        </div>
                      </Link>
                    </TooltipTrigger>
                    <TooltipContent className="max-w-xs">
                      <span dir="auto" className="block font-semibold">
                        {loc(e.libelles, e.libelle)}
                      </span>
                      <span dir="auto" className="block font-mono text-[11px] text-white/80">
                        {loc(e.regles, e.regle)}
                      </span>
                      {e.note && (
                        <span dir="auto" className="mt-1 block text-[11px] text-white/80">
                          {loc(e.notes, e.note)}
                        </span>
                      )}
                      <span className="mt-1 inline-block">
                        <EtiquetteBadge etiquette={e.etiquette} className="bg-white" />
                      </span>
                    </TooltipContent>
                  </Tooltip>
                </motion.li>
              );
            })}
          </ol>
        </div>
      )}
    </div>
  );
}
