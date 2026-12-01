import { useTranslation } from "react-i18next";
import type { Occupation } from "@/api/client";
import { fmtDate } from "@/lib/format";
import { AutoText } from "./badges";
import { SaisieBadge } from "./SaisieAssistant";

/** The marchés behind a load figure. A bare id is shown when the back-end sends no detail for it. */
export function MarchesCharge({ items }: { items: (Occupation | string)[] }) {
  const { t } = useTranslation();
  if (!items.length) return <p className="text-xs text-muted-foreground">{t("planning.list_empty")}</p>;
  return (
    <ul className="divide-y divide-black/5">
      {items.map((o, i) =>
        typeof o === "string" ? (
          <li key={o} className="py-2 text-xs font-semibold">
            {o}
          </li>
        ) : (
          <li key={`${o.id}-${i}`} className="py-2 text-start text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <bdi className="num font-bold text-afi-navy">{o.id_libelle ?? o.id}</bdi>
              <span className="rounded-full bg-muted px-2 py-0.5 text-[10px] font-semibold text-muted-foreground">{t(`planning.src.${o.source}`)}</span>
              {o.source === "saisie" && <SaisieBadge />}
            </div>
            <AutoText as="p" className="mt-0.5">
              {o.objet}
            </AutoText>
            <p className="num mt-0.5 text-[11px] text-muted-foreground">
              {t("planning.window", { debut: fmtDate(o.ouverture), fin: fmtDate(o.fin) })}
              {o.estimee && ` · ${t("planning.estimated")}`}
            </p>
          </li>
        ),
      )}
    </ul>
  );
}
