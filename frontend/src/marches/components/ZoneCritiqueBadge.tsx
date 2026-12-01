import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Gauge } from "lucide-react";
import type { Message } from "@/api/client";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useLocalized } from "@/lib/localized";
import { cn } from "@/lib/utils";
import { EtiquetteBadge } from "./badges";

/**
 * « Proche du seuil » ([Interne AFI]): shown only when the rule result says `zone_critique`. Text and label come from
 * the backend (`zone_critique_messages` in the interface language when present, else `zone_critique_message`;
 * `zone_critique_etiquette`). Opens on hover, focus and tap.
 */
export function ZoneCritiqueBadge({ resultat, className }: { resultat: unknown; className?: string }) {
  const { t } = useTranslation();
  const loc = useLocalized();
  const [open, setOpen] = useState(false);
  const r = (resultat ?? {}) as { zone_critique?: boolean; zone_critique_message?: string | null; zone_critique_messages?: Message; zone_critique_etiquette?: string };
  if (r.zone_critique !== true) return null;
  return (
    <Tooltip open={open} onOpenChange={setOpen}>
      <TooltipTrigger asChild>
        <button
          type="button"
          data-zone-critique
          // Radix closes a tooltip on press: preventDefault keeps the tap as an open / close toggle.
          onPointerDown={(e) => e.preventDefault()}
          onClick={(e) => {
            e.preventDefault();
            e.stopPropagation();
            setOpen((o) => !o);
          }}
          className={cn("inline-flex items-center gap-1 rounded-full border border-status-orange/40 bg-status-orange/10 px-2.5 py-0.5 text-[11px] font-bold text-status-orange", className)}
        >
          <Gauge className="size-3" /> {t("seuil.proche")}
        </button>
      </TooltipTrigger>
      <TooltipContent className="space-y-1.5">
        <p dir="auto">{loc(r.zone_critique_messages, r.zone_critique_message)}</p>
        <EtiquetteBadge etiquette={r.zone_critique_etiquette} className="bg-white" />
      </TooltipContent>
    </Tooltip>
  );
}
