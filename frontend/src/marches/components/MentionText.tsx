/**
 * Several rule outputs mix plain strings and objects ({etiquette, texte}, {fr, ar, tn}, {code, etiquette, article})
 * in lists such as `reserves`, `mentions`, `rappels`, `actions`. React crashes on a raw object child: every such
 * value goes through `asText` / <MentionText>.
 */
import { AutoText, EtiquetteBadge } from "./badges";
import { useLocalized } from "@/lib/localized";
import type { Message } from "@/api/client";

export function asText(v: unknown, loc?: (m: Message) => string): string {
  if (v === null || v === undefined) return "";
  if (typeof v !== "object") return String(v);
  if (Array.isArray(v)) return v.map((x) => asText(x, loc)).filter(Boolean).join(", ");
  const o = v as Record<string, unknown>;
  if (typeof o.fr === "string") return loc ? loc(o as unknown as Message) : o.fr;
  for (const k of ["texte", "libelle", "message", "code"]) if (o[k] != null) return asText(o[k], loc);
  return JSON.stringify(v);
}

export function MentionText({ item }: { item: unknown }) {
  const loc = useLocalized();
  const etiquette = item && typeof item === "object" ? (item as { etiquette?: unknown }).etiquette : null;
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      <AutoText>{asText(item, loc)}</AutoText>
      {typeof etiquette === "string" && <EtiquetteBadge etiquette={etiquette} />}
    </span>
  );
}
