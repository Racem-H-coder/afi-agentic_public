/** What the assistant wrote on a contract (overlay of the tracking file), after an administrator's confirmation. */
import { useTranslation } from "react-i18next";
import { ClipboardPen } from "lucide-react";
import type { Marche } from "@/api/client";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { fmtDate, fmtDT } from "@/lib/format";
import { AutoText } from "./badges";
import { KV } from "./common";

const SOURCE = "saisie assistant";
const CHAMPS = ["objet", "nature", "procedure_prevue", "montant_estime", "ttc", "date_publication_prevue", "date_limite_prevue", "date_ouverture_prevue", "observations"] as const;

/** Display of one entered field value (labels and formats only). `null` when empty. */
export function useValeurChamp() {
  const { t } = useTranslation();
  return (c: string, v: unknown): React.ReactNode => {
    if (v === null || v === undefined || v === "") return null;
    if (c === "nature") return t(`nature.${v}`, String(v));
    if (c === "procedure_prevue") return t(`procedure.${v}`, String(v));
    if (c === "montant_estime") return fmtDT(Number(v));
    if (c === "ttc") return t(v ? "passation.ttc" : "passation.ht");
    if (c.startsWith("date_")) return fmtDate(String(v));
    return <AutoText className="whitespace-pre-line">{String(v)}</AutoText>;
  };
}

/** Created by the assistant, or an official contract with fields it corrected. */
export const estSaisi = (m: Marche) => m.source === SOURCE || !!m.badge;

export function SaisieBadge() {
  const { t } = useTranslation();
  return <span className="whitespace-nowrap rounded-full bg-tag-interne/10 px-2.5 py-0.5 text-[11px] font-bold text-tag-interne ring-1 ring-tag-interne/25">{t("action.badge")}</span>;
}

export function SaisieAssistant({ m }: { m: Marche }) {
  const { t } = useTranslation();
  const valeur = useValeurChamp();
  const offres = m.offres ?? [];
  // A contract created by the assistant: every field it has. A corrected one: only the corrected fields.
  const champs = (m.source === SOURCE ? [...CHAMPS] : CHAMPS.filter((c) => m.champs_saisis?.includes(c))).filter((c) => m[c] !== null && m[c] !== undefined && m[c] !== "");
  if (!estSaisi(m) && !offres.length) return null;

  return (
    <Card className="gap-3 ring-1 ring-tag-interne/25">
      <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
        <CardTitle className="flex items-center gap-2">
          <ClipboardPen className="size-4" /> {t("action.fiche_title")}
        </CardTitle>
        <SaisieBadge />
      </CardHeader>
      <CardContent className="space-y-4">
        {champs.length > 0 && (
          <dl>
            {champs.map((c) => (
              <KV key={c} k={t(`action.champ.${c}`)} v={<span className="num">{valeur(c, m[c])}</span>} />
            ))}
          </dl>
        )}
        {offres.length > 0 && (
          <div>
            <div className="mb-1 text-xs font-bold text-afi-navy">{t("action.offres")}</div>
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead>{t("docs.col_soumissionnaire")}</TableHead>
                  <TableHead>{t("action.offre_montant")}</TableHead>
                  <TableHead>{t("action.offre_date")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {offres.map((o) => (
                  <TableRow key={o.id}>
                    <TableCell>
                      <AutoText className="font-semibold">{o.soumissionnaire}</AutoText>
                    </TableCell>
                    <TableCell className="num whitespace-nowrap">{fmtDT(o.montant)}</TableCell>
                    <TableCell className="num">{fmtDate(o.date_depot)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
