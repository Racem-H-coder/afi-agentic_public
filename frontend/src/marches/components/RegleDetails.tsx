import { useTranslation } from "react-i18next";
import { Cpu, ExternalLink, Sigma } from "lucide-react";
import type { ResultatRegle } from "@/api/client";
import { articleNumber, keepDigitGroups } from "@/lib/format";
import { isRtl } from "@/i18n";
import { useLocalized } from "@/lib/localized";
import { ArticleButton } from "./ArticleDialog";
import { AutoText, EtiquetteBadge } from "./badges";
import { cn } from "@/lib/utils";

const fmtVal = (v: unknown) =>
  v === null || v === undefined ? "—" : typeof v === "boolean" ? (v ? "✓" : "✗") : typeof v === "object" ? JSON.stringify(v) : String(v);

/** The standard rule block: label, formula, inputs, source (article clickable). Every value comes from the API. */
export function RegleDetails({ regle, className, showInputs = true }: { regle: ResultatRegle; className?: string; showInputs?: boolean }) {
  const { t, i18n } = useTranslation();
  const loc = useLocalized();
  const dir = isRtl(i18n.language) && regle.formules ? "rtl" : "ltr";
  const src = regle.source;
  const n = src.texte.startsWith("Décret") ? articleNumber(src.article) : null;
  const note = (regle.resultat as { note?: string } | null)?.note;

  return (
    <div className={cn("space-y-3 text-sm", className)}>
      <div className="flex flex-wrap items-center gap-2">
        <EtiquetteBadge etiquette={regle.etiquette} />
        <span className="inline-flex items-center gap-1 text-[11px] text-muted-foreground">
          <Cpu className="size-3" /> {t("regle.computed_by")}
        </span>
      </div>

      <div>
        <div className="mb-1 flex items-center gap-1 text-[11px] font-bold uppercase tracking-wide text-muted-foreground">
          <Sigma className="size-3" /> {t("regle.formule")}
        </div>
        <pre dir={dir} className="overflow-x-auto whitespace-pre-wrap rounded-xl bg-afi-mist/60 px-3.5 py-2.5 text-start font-mono text-[12.5px] leading-relaxed text-afi-navy">
          {keepDigitGroups(loc(regle.formules, regle.formule))}
        </pre>
      </div>

      {showInputs && Object.keys(regle.entrees ?? {}).length > 0 && (
        <div>
          <div className="mb-1 text-[11px] font-bold uppercase tracking-wide text-muted-foreground">{t("regle.entrees")}</div>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 rounded-xl bg-muted/40 px-3.5 py-2.5 text-xs">
            {Object.entries(regle.entrees).map(([k, v]) => (
              <div key={k} className="contents">
                <dt className="text-muted-foreground" dir="auto">
                  {loc(regle.libelles_entrees?.[k], k)}
                </dt>
                <dd className="num break-all text-start font-semibold" dir="auto">
                  {loc(regle.valeurs_entrees?.[k], fmtVal(v))}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      )}

      {note && (
        <p className="rounded-lg bg-afi-yellow/15 px-3 py-2 text-xs text-secondary-foreground">
          <b>{t("regle.note")} : </b>
          <AutoText>{note}</AutoText>
        </p>
      )}

      <div className="rounded-xl bg-muted/40 px-3.5 py-2.5 text-xs">
        <div className="mb-1 text-[11px] font-bold uppercase tracking-wide text-muted-foreground">{t("regle.source")}</div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <AutoText className="font-semibold">{loc(src.textes, src.texte)}</AutoText>
          {src.article &&
            (n ? (
              <ArticleButton numero={n} className="text-xs font-semibold" />
            ) : (
              <AutoText className="text-muted-foreground">{loc(src.articles_libelles, src.article)}</AutoText>
            ))}
          {src.version && <AutoText className="text-muted-foreground">{loc(src.versions, src.version)}</AutoText>}
          {src.lien && (
            <a href={src.lien} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-afi-blue hover:underline">
              <ExternalLink className="size-3" /> {t("regle.lien")}
            </a>
          )}
        </div>
      </div>
    </div>
  );
}
