import { useState } from "react";
import { useTranslation } from "react-i18next";
import { ShieldCheck } from "lucide-react";
import type { ReponseChat } from "@/api/client";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

/** « Réponse déterministe »: why the answer is a template (ReponseChat.repli). Opens on hover, focus and tap. */
export function RepliBadge({ repli }: { repli: NonNullable<ReponseChat["repli"]> }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  return (
    <Tooltip open={open} onOpenChange={setOpen}>
      <TooltipTrigger asChild>
        <button
          type="button"
          data-repli={repli}
          onPointerDown={(e) => e.preventDefault()}
          onClick={(e) => {
            e.preventDefault();
            setOpen((o) => !o);
          }}
          className="inline-flex items-center gap-1 rounded-full border border-status-orange/40 bg-status-orange/10 px-2 py-0.5 text-[11px] font-semibold text-status-orange"
        >
          <ShieldCheck className="size-3" /> {t("assistant.repli.titre")}
        </button>
      </TooltipTrigger>
      <TooltipContent>{t(`assistant.repli.${repli}`)}</TooltipContent>
    </Tooltip>
  );
}
