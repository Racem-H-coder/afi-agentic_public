import { Link } from "react-router";
import { useTranslation } from "react-i18next";
import { Cloud, Lock, PlugZap } from "lucide-react";
import { api } from "@/api/client";
import { usePolling } from "@/hooks/usePolling";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { fmtDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

const COULEURS = {
  vert: ["bg-status-green", "text-afi-blue"],
  orange: ["bg-status-orange", "text-status-orange"],
  rouge: ["bg-status-red", "text-status-red"],
  attente: ["bg-muted-foreground/40", "text-muted-foreground"],
};

/**
 * Discreet state indicator (GET /api/health, polled every 30 s — no model call).
 * A click opens /securite.
 * Red: API unreachable. Orange: no LLM, no data, or confidential mode unavailable. Green otherwise.
 */
export function LlmStatus() {
  const { t } = useTranslation();
  const { data: h, down } = usePolling(api.health);

  const etat = down ? "rouge" : !h ? "attente" : h.status !== "ok" ? "rouge" : !h.llm.actif || !h.base.chargee || !h.confidentiel_disponible ? "orange" : "vert";
  const [point, texte] = COULEURS[etat];
  const local = h?.llm.provider === "ollama";
  const Icon = down || (h && !h.llm.actif) ? PlugZap : local ? Lock : Cloud;
  const label = down ? t("app.offline") : !h ? "…" : !h.llm.actif ? t("llm.off") : local ? t("llm.ollama") : t("llm.groq");

  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Link to="/securite" aria-label={`${label} — ${t("secu.title")}`} data-etat={etat} className={cn("flex items-center gap-1.5 rounded-full px-2 py-1 text-[11px] font-semibold transition-colors hover:bg-muted", texte)}>
          <span className="relative flex size-2">
            {etat === "vert" && <span className="absolute inline-flex size-full animate-ping rounded-full bg-status-green opacity-50" />}
            <span className={cn("relative inline-flex size-2 rounded-full", point)} />
          </span>
          <Icon className="size-3.5" />
          <span className="max-md:hidden">{label}</span>
        </Link>
      </TooltipTrigger>
      <TooltipContent>
        <b className="mb-0.5 block">{t("secu.title")}</b>
        {down ? (
          t("common.backend_down")
        ) : h ? (
          <span className="block space-y-0.5 text-start">
            <span className="block">
              {t("secu.engine")} :{" "}
              {h.llm.actif ? (
                <bdi dir="ltr">
                  <b>{h.llm.modele ?? "—"}</b> ({h.llm.provider}){h.llm.usage ? ` · ${h.llm.usage}` : ""}
                </bdi>
              ) : (
                t("llm.off")
              )}
            </span>
            <span className="block">
              {t("secu.confidential")} : {t(h.confidentiel_disponible ? "secu.yes" : "secu.no")}
            </span>
            <span className="block">
              {t("secu.ingestion")} : <bdi>{h.base.ingeree_le ? fmtDateTime(h.base.ingeree_le) : "—"}</bdi>
            </span>
          </span>
        ) : (
          "…"
        )}
      </TooltipContent>
    </Tooltip>
  );
}
