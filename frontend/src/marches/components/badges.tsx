import { useTranslation } from "react-i18next";
import { Scale, FileSignature, Building, Compass } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import { keepDigitGroups } from "@/lib/format";

const ETIQ = {
  Réglementaire: { variant: "reg", icon: Scale },
  "Interne AFI": { variant: "interne", icon: Building },
  Contractuel: { variant: "contrat", icon: FileSignature },
  Indicatif: { variant: "indicatif", icon: Compass },
} as const;

/** [Réglementaire] blue · [Interne AFI] violet · [Contractuel] green · [Indicatif] grey */
export function EtiquetteBadge({ etiquette, className }: { etiquette?: string | null; className?: string }) {
  const { t } = useTranslation();
  if (!etiquette) return null;
  const e = ETIQ[etiquette as keyof typeof ETIQ] ?? ETIQ.Indicatif;
  const Icon = e.icon;
  return (
    <Badge variant={e.variant} className={className}>
      <Icon />[{t(`etiquette.${etiquette}`, etiquette)}]
    </Badge>
  );
}

export type Niveau = "rouge" | "orange" | "info";
const NIV = { rouge: "rouge", orange: "orange", info: "vert" } as const;

export function NiveauBadge({ niveau, className }: { niveau: Niveau; className?: string }) {
  const { t } = useTranslation();
  return (
    <Badge variant={NIV[niveau]} className={className}>
      <span className={cn("size-1.5 rounded-full", niveau === "rouge" ? "bg-status-red animate-pulse" : niveau === "orange" ? "bg-status-orange" : "bg-status-green")} />
      {t(`niveau.${niveau}`)}
    </Badge>
  );
}

/** Text that may be Arabic (marché objects, backend messages): let the browser pick the direction. */
export function AutoText({ children, className, as: As = "span" }: { children: React.ReactNode; className?: string; as?: "span" | "p" | "div" | "h1" | "h2" }) {
  return (
    <As dir="auto" className={cn("[unicode-bidi:plaintext]", className)}>
      {typeof children === "string" ? keepDigitGroups(children) : children}
    </As>
  );
}
