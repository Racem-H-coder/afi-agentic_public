import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { ChevronDown, DatabaseZap, FileWarning, Link2, ListX } from "lucide-react";
import type { Kpis, Qualite } from "@/api/client";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { AutoText } from "./badges";
import { cn } from "@/lib/utils";

function Block({ icon: Icon, title, count, children, defaultOpen = false }: { icon: typeof ListX; title: string; count: number; children: React.ReactNode; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="min-w-0 rounded-xl bg-muted/40">
      <button onClick={() => setOpen((o) => !o)} className="flex w-full items-center gap-2 px-3 py-2.5 text-start">
        <Icon className="size-4 shrink-0 text-afi-teal" />
        <span className="flex-1 text-[13px] font-semibold">{title}</span>
        <Badge variant="secondary" className="num">
          {count}
        </Badge>
        <ChevronDown className={cn("size-4 text-muted-foreground transition-transform", open && "rotate-180")} />
      </button>
      {open && <div className="border-t px-3 py-2">{children}</div>}
    </div>
  );
}

const fiche = (ref: string | null, numero: number | null) => `/pilot/marche?ref=${encodeURIComponent(ref ?? String(numero))}`;

export function QualitePanel({ qualite, controle }: { qualite: Qualite; controle: Kpis["controle_plan"] }) {
  const { t } = useTranslation();
  const natures = (controle.natures_a_confirmer as string[] | undefined) ?? [];
  return (
    <Card className="gap-3">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <DatabaseZap className="size-4 text-afi-teal" /> {t("cockpit.qualite")}
        </CardTitle>
        <CardDescription>{t("cockpit.qualite_sub")}</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-2 lg:grid-cols-2 [&>*]:min-w-0">
        <Block icon={FileWarning} title={t("cockpit.constats")} count={qualite.constats_ingestion.length} defaultOpen>
          <ul className="space-y-2">
            {qualite.constats_ingestion.map((c) => (
              <li key={c.code} className="text-xs leading-relaxed">
                <span className="me-1.5 rounded bg-muted px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">{c.code}</span>
                <AutoText>{c.message}</AutoText>
              </li>
            ))}
            {natures.length > 0 && (
              <li className="text-xs">
                <span className="me-1.5 rounded bg-afi-yellow/30 px-1.5 py-0.5 font-mono text-[10px] text-afi-orange">{t("cockpit.code_nature")}</span>
                {t("cockpit.kpi_plan_sub", { lignes: controle.lignes, anomalies: controle.anomalies })} — {natures.join(", ")}
              </li>
            )}
          </ul>
        </Block>
        <Block icon={Link2} title={t("cockpit.rapprochements")} count={qualite.rapprochements_manuels_a_valider.length} defaultOpen>
          <ul className="space-y-2">
            {qualite.rapprochements_manuels_a_valider.map((r) => (
              <li key={r.numero} className="text-xs">
                <Link to={fiche(r.reference, r.numero)} className="font-mono font-bold text-afi-blue hover:underline">
                  {r.reference}
                </Link>{" "}
                ↔ <b className="num">{t("cockpit.plan_num", { n: r.plan_numero })}</b>
                <AutoText as="div" className="truncate text-muted-foreground">
                  {r.objet}
                </AutoText>
                <AutoText as="div" className="text-[11px] italic text-tag-interne">
                  {r.statut_rapprochement}
                </AutoText>
              </li>
            ))}
          </ul>
        </Block>
        <Block icon={ListX} title={t("cockpit.absents")} count={qualite.marches_absents_du_plan.length}>
          <ul className="divide-y">
            {qualite.marches_absents_du_plan.map((m) => (
              <li key={m.numero ?? m.reference} className="flex items-baseline gap-2 py-1.5 text-xs">
                <Link to={fiche(m.reference, m.numero)} className="num w-16 shrink-0 font-mono font-bold text-afi-blue hover:underline">
                  {m.reference ?? `#${m.numero}`}
                </Link>
                <AutoText className="min-w-0 flex-1 truncate">{m.objet}</AutoText>
              </li>
            ))}
          </ul>
          {qualite.marches_absents_du_plan[0]?.note && (
            <AutoText as="p" className="mt-1 text-[11px] italic text-muted-foreground">
              {qualite.marches_absents_du_plan[0].note}
            </AutoText>
          )}
        </Block>
        {qualite.lignes_plan_non_rapprochees.length > 0 && (
          <Block icon={ListX} title={t("cockpit.bloc_plan")} count={qualite.lignes_plan_non_rapprochees.length}>
            <ul className="space-y-1 text-xs">
              {qualite.lignes_plan_non_rapprochees.map((l) => (
                <li key={l.numero}>
                  <b className="num">{l.numero}</b> <AutoText>{l.objet}</AutoText>
                </li>
              ))}
            </ul>
          </Block>
        )}
      </CardContent>
    </Card>
  );
}
