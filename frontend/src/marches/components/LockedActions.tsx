import { useTranslation } from "react-i18next";
import { motion } from "motion/react";
import { Award, Banknote, Lock, PenLine } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

/**
 * Non-substitution (CDC BF18 / XI.1): the acts exist in the UI but are locked.
 * The AI never awards, signs or pays — a qualified person does it in the official system.
 */
export function LockedActions({ className }: { className?: string }) {
  const { t } = useTranslation();
  const acts = [
    { key: "attribuer", icon: Award },
    { key: "signer", icon: PenLine },
    { key: "payer", icon: Banknote },
  ] as const;
  return (
    <div className={cn("rounded-lg border border-dashed border-tag-interne/40 bg-tag-interne/5 p-3", className)}>
      <p className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold text-tag-interne">
        <Lock className="size-3" /> {t("gov.reserved")}
      </p>
      <div className="flex flex-wrap gap-2">
        {acts.map(({ key, icon: Icon }) => (
          <Tooltip key={key}>
            <TooltipTrigger asChild>
              {/* span wrapper: disabled buttons emit no pointer events, the tooltip must still show */}
              <motion.span tabIndex={0} whileHover={{ x: [0, -2, 2, -2, 0] }} transition={{ duration: 0.3 }} className="inline-flex cursor-not-allowed rounded-md outline-none focus-visible:ring-2 focus-visible:ring-ring/50">
                <Button size="sm" variant="outline" disabled aria-disabled className="pointer-events-none gap-1.5 border-tag-interne/30 bg-card">
                  <Icon /> {t(`gov.${key}`)} <Lock className="size-3 text-tag-interne" />
                </Button>
              </motion.span>
            </TooltipTrigger>
            <TooltipContent className="bg-tag-interne">{t("gov.locked")}</TooltipContent>
          </Tooltip>
        ))}
      </div>
    </div>
  );
}
