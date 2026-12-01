import { useTranslation } from "react-i18next";
import { Cloud, Cpu, Lock, ShieldCheck } from "lucide-react";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

/** `mode_llm` string from the backend -> readable engine badge (Cloud / Local confidential / Local fallback / Deterministic). */
export function modeOf(mode: string) {
  if (mode.includes("local-fallback")) return { key: "mode_fallback", icon: Cpu, cls: "bg-status-orange/10 text-status-orange" };
  if (mode.startsWith("ollama")) return { key: "mode_local", icon: Lock, cls: "bg-tag-interne/10 text-tag-interne" };
  if (mode.startsWith("aucun")) return { key: "mode_det", icon: ShieldCheck, cls: "bg-tag-indicatif/10 text-tag-indicatif" };
  return { key: "mode_cloud", icon: Cloud, cls: "bg-afi-sky/10 text-afi-blue" };
}

export function ModeBadge({ mode, className }: { mode: string; className?: string }) {
  const { t } = useTranslation();
  const m = modeOf(mode);
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span className={cn("inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-semibold", m.cls, className)}>
          <m.icon className="size-3" /> {t(`assistant.${m.key}`)}
        </span>
      </TooltipTrigger>
      <TooltipContent>
        <span dir="ltr" className="font-mono">
          {mode}
        </span>
      </TooltipContent>
    </Tooltip>
  );
}
