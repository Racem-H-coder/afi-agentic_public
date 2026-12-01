import { useTranslation } from "react-i18next";
import { CalendarX2, ChevronRight } from "lucide-react";
import type { Alerte } from "@/api/client";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useLocalized } from "@/lib/localized";
import { alertRef } from "../alertRef";
import { AutoText, EtiquetteBadge } from "./badges";

/** PLAN_NON_LANCE alerts: plan lines whose launch month is over. No marché sheet to open (reference is null). */
export function PlanRetards({ alertes, onOpen }: { alertes: Alerte[]; onOpen: (a: Alerte) => void }) {
  const { t } = useTranslation();
  const loc = useLocalized();
  const rows = alertes.filter((a) => a.code === "PLAN_NON_LANCE");
  if (!rows.length) return null;
  return (
    <Card className="gap-3" data-plan-retards={rows.length}>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2">
          <CalendarX2 className="size-4 text-status-orange" /> {t("cockpit.plan_titre")}
          <span className="num rounded-full bg-status-orange px-2 text-xs text-white">{rows.length}</span>
          <EtiquetteBadge etiquette={rows[0].regle?.etiquette} />
        </CardTitle>
      </CardHeader>
      <CardContent>
        <ul className="grid max-h-[360px] gap-2 overflow-y-auto md:grid-cols-2">
          {rows.map((a, i) => (
            <li key={`${a.plan_numero}-${i}`} className="min-w-0">
              <button onClick={() => onOpen(a)} className="flex h-full w-full items-start gap-3 rounded-xl bg-muted/40 p-3 text-start transition-colors hover:bg-accent">
                <span className="min-w-0 flex-1">
                  <span className="num block text-xs font-bold text-afi-blue">{alertRef(a, t)}</span>
                  <AutoText as="span" className="mt-1 line-clamp-3 text-xs text-muted-foreground">
                    {loc(a.messages, a.message)}
                  </AutoText>
                </span>
                <ChevronRight className="size-4 shrink-0 text-muted-foreground rtl:-scale-x-100" />
              </button>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
