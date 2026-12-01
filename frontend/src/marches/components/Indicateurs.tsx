/** The 4 official indicators (CDC BF16) from `kpis.indicateurs`: value at a glance, definition on hover, full detail on click. */
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useLocalized } from "@/lib/localized";
import { Link } from "react-router";
import { CalendarCheck2, CalendarX2, CircleSlash, Rocket, Sigma, type LucideIcon } from "lucide-react";
import type { Indicateur, Indicateurs as IndicateursT } from "@/api/client";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { CountUp, Stagger, StaggerItem } from "@/components/motion";
import { AutoText, EtiquetteBadge } from "./badges";
import { fmtNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

const META: Record<keyof IndicateursT, { icon: LucideIcon; tone: string }> = {
  programmes: { icon: CalendarCheck2, tone: "text-afi-navy" },
  realises: { icon: Rocket, tone: "text-status-green" },
  infructueux: { icon: CircleSlash, tone: "text-status-red" },
  non_programmes: { icon: CalendarX2, tone: "text-status-orange" },
};
const ORDER: (keyof IndicateursT)[] = ["programmes", "realises", "infructueux", "non_programmes"];
const isRef = (s: string) => /^\d{2}\/\d{4}$/.test(s);

function Chips({ items }: { items: string[] }) {
  const { t } = useTranslation();
  // Plan lines arrive as « plan n° 3 » (French only in the API).
  const label = (e: string) => e.replace(/^plan n° (\d+)$/, (_m, n: string) => t("ind.plan_n", { n }));
  return (
    <div className="flex flex-wrap gap-1.5">
      {items.map((e) =>
        isRef(e) ? (
          <Link key={e} to={`/pilot/marche?ref=${encodeURIComponent(e)}`} className="num rounded-full bg-afi-sky/10 px-2 py-0.5 font-mono text-[11px] font-semibold text-afi-blue hover:underline">
            {e}
          </Link>
        ) : (
          <span key={e} dir="auto" className="rounded-full bg-muted px-2 py-0.5 text-[11px] text-secondary-foreground">
            {label(e)}
          </span>
        ),
      )}
    </div>
  );
}

function Detail({ ind, open, onOpenChange }: { ind: Indicateur; open: boolean; onOpenChange: (o: boolean) => void }) {
  const { t, i18n } = useTranslation();
  const loc = useLocalized();
  const fr = i18n.language === "fr";
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent side="end" className="gap-5">
        <DialogHeader>
          <div className="flex flex-wrap items-center gap-2">
            <EtiquetteBadge etiquette={ind.etiquette} />
            <span className="font-mono text-[11px] text-muted-foreground">BF16</span>
          </div>
          <DialogTitle>{loc(ind.libelles, t(`ind.${ind.code}`, ind.libelle))}</DialogTitle>
          <DialogDescription className="sr-only">{loc(ind.definitions, ind.definition)}</DialogDescription>
          <div className="num text-3xl font-bold text-afi-navy">
            {ind.valeur ?? "—"}
            {ind.taux_pct != null && <span className="ms-2 text-lg text-muted-foreground">({fmtNumber(ind.taux_pct, 1)} %)</span>}
          </div>
        </DialogHeader>
        <section>
          <h4 className="mb-1 text-xs font-bold uppercase tracking-wide text-muted-foreground">{t("ind.definition")}</h4>
          <AutoText as="p" className="text-sm leading-relaxed">
            {loc(ind.definitions, ind.definition)}
          </AutoText>
        </section>
        {fr && (
          <>
        <section>
          <h4 className="mb-1 flex items-center gap-1 text-xs font-bold uppercase tracking-wide text-muted-foreground">
            <Sigma className="size-3" /> {t("ind.formule")}
          </h4>
          <p dir="auto" className="rounded-xl bg-afi-mist/60 px-3 py-2 font-mono text-[12.5px] text-afi-navy">
            {ind.formule}
          </p>
        </section>
        <section>
          <h4 className="mb-1 text-xs font-bold uppercase tracking-wide text-muted-foreground">{t("ind.source")}</h4>
          <AutoText as="p" className="text-xs text-muted-foreground">
            {ind.source}
          </AutoText>
        </section>
          </>
        )}
        {ind.elements.length > 0 && (
          <section>
            <h4 className="mb-2 text-xs font-bold uppercase tracking-wide text-muted-foreground">
              {t("ind.elements")} ({ind.elements.length})
            </h4>
            <Chips items={ind.elements} />
          </section>
        )}
        {(ind.partiellement?.length ?? 0) > 0 && (
          <section>
            <h4 className="mb-2 text-xs font-bold uppercase tracking-wide text-muted-foreground">{t("ind.partiellement")}</h4>
            <Chips items={ind.partiellement!} />
          </section>
        )}
        {(ind.sans_rapprochement_a_verifier?.length ?? 0) > 0 && (
          <section>
            <h4 className="mb-2 text-xs font-bold uppercase tracking-wide text-status-orange">{t("ind.sans_rapprochement")}</h4>
            <Chips items={ind.sans_rapprochement_a_verifier!} />
          </section>
        )}
        {ind.consultations_hors_indicateur != null && (
          <p className="text-xs text-muted-foreground">{t("ind.consultations", { n: ind.consultations_hors_indicateur })}</p>
        )}
      </DialogContent>
    </Dialog>
  );
}

export function IndicateursOfficiels({ indicateurs }: { indicateurs: IndicateursT }) {
  const { t, i18n } = useTranslation();
  const loc = useLocalized();
  const fr = i18n.language === "fr";
  const [open, setOpen] = useState<Indicateur | null>(null);
  return (
    <>
      <Stagger className="grid grid-cols-2 gap-4 lg:grid-cols-4 [&>*]:min-w-0">
        {ORDER.map((code) => {
          const ind = indicateurs[code];
          const { icon: Icon, tone } = META[code];
          return (
            <StaggerItem key={code}>
              <Tooltip>
                <TooltipTrigger asChild>
                  <button
                    onClick={() => setOpen(ind)}
                    className="group h-full w-full rounded-2xl bg-card p-5 text-start shadow-[0_1px_2px_rgba(15,35,56,0.04),0_10px_30px_-18px_rgba(23,89,139,0.25)] transition-transform duration-300 hover:-translate-y-0.5"
                  >
                    <div className="flex items-center gap-2 text-sm font-semibold text-muted-foreground">
                      <Icon className={cn("size-4 shrink-0", tone)} />
                      <span className="truncate">{loc(ind.libelles, t(`ind.${code}`, ind.libelle))}</span>
                    </div>
                    <div className={cn("mt-3 flex items-baseline gap-2 text-3xl font-bold tracking-tight", tone)}>
                      <CountUp value={Number(ind.valeur ?? 0)} format={(n) => fmtNumber(n)} />
                      {ind.taux_pct != null && <span className="num text-sm font-semibold text-muted-foreground">{fmtNumber(ind.taux_pct, 1)} %</span>}
                    </div>
                    <div className="mt-2 flex items-center justify-between gap-2">
                      <EtiquetteBadge etiquette={ind.etiquette} />
                      <span className="text-[11px] font-semibold text-afi-blue opacity-0 transition-opacity group-hover:opacity-100">{t("common.details")}</span>
                    </div>
                  </button>
                </TooltipTrigger>
                <TooltipContent className="max-w-sm">
                  <span dir="auto" className="block">
                    {loc(ind.definitions, ind.definition)}
                  </span>
                  {fr && (
                    <span dir="auto" className="mt-1 block font-mono text-[11px] text-white/80">
                      {ind.formule}
                    </span>
                  )}
                </TooltipContent>
              </Tooltip>
            </StaggerItem>
          );
        })}
      </Stagger>
      {open && <Detail ind={open} open={!!open} onOpenChange={(o) => !o && setOpen(null)} />}
    </>
  );
}
