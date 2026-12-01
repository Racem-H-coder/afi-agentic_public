/**
 * « Comparateur d'offres » (POST /offres/comparer). STRICTLY INFORMATIVE (CDC BF18 / XI.1): deposit order by default;
 * the optional price order is the backend's [Indicatif] ranking of the offers the commission declared compliant.
 * No elimination, no award, no « best offer »: the decision belongs to the commission.
 */
import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { AlertTriangle, Calculator, Columns3, Download, FileDown, FlaskConical, Loader2, ShieldAlert, UploadCloud } from "lucide-react";
import { api, type DemandeComparaison, type DocumentProjet } from "@/api/client";
import { Button } from "@/components/ui/button";
import { Disclosure } from "@/components/ui/disclosure";
import { Input, Select } from "@/components/ui/input";
import { useLocalized } from "@/lib/localized";
import { fmtDT, fmtPct } from "@/lib/format";
import { reportLang } from "@/i18n";
import { cn } from "@/lib/utils";
import { exportCsv } from "@/lib/exportCsv";
import { useGenerateDocument } from "../documents";
import { useScenario } from "../scenario";
import { EtiquetteBadge } from "./badges";
import { ErrorBox, Field, MentionsDocument } from "./common";
import { LockedActions } from "./LockedActions";
import { Markdown } from "./Markdown";

/** `analyse.resultat` is a free dict in the API schema: the fields of `rules/offres.comparer_offres` displayed here. */
type Erreur = { code: "ligne" | "ligne_incomplete" | "total_ht" | "ttc"; ligne?: number; designation?: string | null; attendu?: number; lu?: number };
type Ligne = {
  ordre: number;
  soumissionnaire: string;
  montant_declare: number | null;
  montant_retenu: number | null;
  erreurs_calcul: Erreur[];
  conforme: boolean | null;
  rang: number | null;
  egalite: boolean;
  ecart_moyenne_pct: number | null;
  potentiellement_anormalement_basse: boolean;
};
/** Offers as submitted, echoed in `analyse.entrees` (JSON body or imported file). */
type Saisie = { ordre?: number | null; montant_ht?: number | null; tva_pct?: number | null; montant_ttc?: number | null };
type Resultat = { base: "ht" | "ttc"; offres: Ligne[]; classement_possible: boolean; seuil_bas_pct: number };

const FILES: Record<string, string> = {
  ".csv": "text/csv",
  ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  ".json": "application/json",
};
const card = "rounded-2xl bg-card p-5 shadow-[0_1px_2px_rgba(15,35,56,0.04),0_10px_30px_-18px_rgba(23,89,139,0.25)]";

export function ComparateurOffres() {
  const { t, i18n } = useTranslation();
  const docs = useGenerateDocument();
  const input = useRef<HTMLInputElement>(null);
  const [base, setBase] = useState<"" | "ht" | "ttc">("");
  const [seuil, setSeuil] = useState("");
  const [busy, setBusy] = useState(false);
  const [doc, setDoc] = useState<DocumentProjet>();
  const [error, setError] = useState<Error>();
  /** Language asked for the displayed comparison (the answer carries no `langue` field). */
  const [langue, setLangue] = useState<"fr" | "ar" | "tn">("fr");
  const [tri, setTri] = useState<"depot" | "prix">("depot");

  const run = async (call: () => Promise<DocumentProjet>) => {
    setBusy(true);
    setError(undefined);
    setDoc(undefined);
    setTri("depot");
    setLangue(reportLang(i18n.language));
    try {
      setDoc(await call());
    } catch (e) {
      setError(e as Error);
    } finally {
      setBusy(false);
    }
  };

  const compare = (body: DemandeComparaison) => run(() => api.comparerOffres({ ...body, langue: reportLang(i18n.language) }));

  const pick = (list: FileList | null) => {
    const f = list?.[0];
    if (!f) return;
    const ext = f.name.slice(f.name.lastIndexOf(".")).toLowerCase();
    if (!(ext in FILES)) return setError(new Error(t("docs.err_415")));
    const pct = Number(seuil.replace(",", "."));
    if (ext === ".json") return run(async () => api.comparerOffres({ ...(JSON.parse(await f.text()) as DemandeComparaison), langue: reportLang(i18n.language) }));
    // Empty base / threshold are omitted: the backend deduces the base and applies its own default threshold.
    return run(() => api.comparerOffres({ file: f, contentType: FILES[ext] }, { langue: reportLang(i18n.language), base: base || null, ...(pct > 0 ? { seuil_bas_pct: pct } : {}) }));
  };

  // Demo offers = the payload of scenario 22, read from the API (no business data in the front).
  const example = async () => {
    const s = (await api.demoScenarios()).find((x) => x.action === "comparatif_offres");
    if (s?.payload) compare(s.payload as unknown as DemandeComparaison);
  };
  useScenario("comparatif_offres", (p) => void compare(p as unknown as DemandeComparaison));

  return (
    <div className="space-y-5">
      <div className="flex items-start gap-3 rounded-xl bg-tag-interne/5 p-4 text-sm text-tag-interne ring-1 ring-tag-interne/20">
        <ShieldAlert className="mt-0.5 size-5 shrink-0" />
        <p>
          <b className="block">{t("docs.cmp_decision")}</b>
          {t("docs.cmp_non_sub")}
        </p>
      </div>

      <div className={cn(card, "space-y-3")}>
        <h3 className="flex items-center gap-2 font-bold text-afi-navy">
          <Columns3 className="size-4 text-afi-teal" /> {t("docs.cmp_title")}
        </h3>
        <div className="flex flex-wrap items-end gap-3">
          <Field label={t("docs.cmp_base")}>
            <Select value={base} onChange={(e) => setBase(e.target.value as "" | "ht" | "ttc")} className="w-40">
              <option value="">{t("docs.cmp_base_auto")}</option>
              <option value="ttc">{t("passation.ttc")}</option>
              <option value="ht">{t("passation.ht")}</option>
            </Select>
          </Field>
          <Field label={t("docs.cmp_seuil")}>
            <Input dir="ltr" inputMode="decimal" className="num w-32" placeholder={t("execution.backend_default")} value={seuil} onChange={(e) => setSeuil(e.target.value)} />
          </Field>
          <Button variant="brand" disabled={busy} onClick={() => input.current?.click()}>
            {busy ? <Loader2 className="animate-spin" /> : <UploadCloud />} {t("docs.cmp_file")}
          </Button>
          <Button variant="outline" disabled={busy} onClick={example}>
            <FlaskConical /> {t("docs.try_example")}
          </Button>
        </div>
        <input ref={input} type="file" hidden accept={Object.entries(FILES).flat().join(",")} onChange={(e) => (pick(e.target.files), (e.target.value = ""))} />
        <p className="text-[11px] text-muted-foreground">{t("docs.cmp_file_hint")}</p>
      </div>

      {error && <ErrorBox error={error} />}
      {!doc && !error && <div className="grid min-h-40 place-items-center rounded-2xl bg-muted/40 p-4 text-center text-sm text-muted-foreground">{t("docs.cmp_empty")}</div>}
      {doc?.analyse && <Tableau doc={doc} langue={langue} tri={tri} setTri={setTri} onOpen={() => docs.show(doc)} />}
      {doc?.analyse && <MentionsDocument doc={doc} langue={langue} />}

      <LockedActions />
    </div>
  );
}

function Tableau({ doc, langue, tri, setTri, onOpen }: { doc: DocumentProjet; langue: string; tri: "depot" | "prix"; setTri: (v: "depot" | "prix") => void; onOpen: () => void }) {
  const { t } = useTranslation();
  const loc = useLocalized();
  const r = doc.analyse!.resultat as unknown as Resultat;
  const message = loc(doc.analyse!.message);
  // Price order = the backend's ranking (compliant offers only); the others stay below, in deposit order.
  const parPrix = tri === "prix" && r.classement_possible;
  const rows = parPrix ? [...r.offres].sort((a, b) => (a.rang ?? Infinity) - (b.rang ?? Infinity) || a.ordre - b.ordre) : r.offres;
  const th = "px-3 py-2 text-start font-bold text-afi-navy";
  const conformite = (c: boolean | null) => t(c === true ? "docs.conforme_oui" : c === false ? "docs.conforme_non" : "docs.conforme_vide");
  const erreur = (e: Erreur) => t(`docs.erreur.${e.code}`, { ligne: e.ligne, attendu: fmtDT(e.attendu), lu: fmtDT(e.lu) });

  // Always in deposit order: the file is not a ranking.
  const exporter = () => {
    const saisies = (doc.analyse!.entrees as { offres?: Saisie[] }).offres ?? [];
    const saisie = new Map(saisies.map((s, i) => [s.ordre || i + 1, s]));
    exportCsv("comparatif-offres.csv", [
      [doc.mention],
      [t("docs.cmp_decision")],
      [doc.objet],
      [],
      [t("docs.col_ordre"), t("docs.col_soumissionnaire"), t("csv.ht"), t("csv.tva"), t("csv.ttc"), t("docs.col_commission"), t("docs.col_calcul"), t("docs.basse")],
      ...r.offres.map((o) => [
        o.ordre,
        o.soumissionnaire,
        saisie.get(o.ordre)?.montant_ht,
        saisie.get(o.ordre)?.tva_pct,
        saisie.get(o.ordre)?.montant_ttc,
        conformite(o.conforme),
        o.erreurs_calcul.length ? o.erreurs_calcul.map(erreur).join(" | ") : t("docs.calcul_ok"),
        t(o.potentiellement_anormalement_basse ? "common.yes" : "common.no"),
      ]),
    ]);
  };

  return (
    <div className={cn(card, "space-y-3")}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded-full bg-status-red/10 px-2 py-0.5 text-[10px] font-bold text-status-red">{doc.mentions?.[langue] ?? doc.mention}</span>
          {doc.objet && (
            <span dir="auto" className="text-sm font-semibold">
              {doc.objet}
            </span>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={exporter}>
            <Download className="text-afi-teal" /> {t("csv.export")}
          </Button>
          <Button variant="outline" size="sm" onClick={onOpen}>
            <FileDown className="text-afi-teal" /> {t("docs.open_report")}
          </Button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <div className="flex gap-1 rounded-lg bg-muted/70 p-1">
          {(["depot", "prix"] as const).map((k) => (
            <button
              key={k}
              type="button"
              aria-pressed={tri === k}
              disabled={k === "prix" && !r.classement_possible}
              onClick={() => setTri(k)}
              className={cn("rounded-md px-2.5 py-1.5 text-xs font-semibold disabled:opacity-40", tri === k ? "bg-white text-afi-navy shadow-sm" : "text-muted-foreground")}
            >
              {t(k === "depot" ? "docs.tri_depot" : "docs.tri_prix")}
            </button>
          ))}
        </div>
        {parPrix && <EtiquetteBadge etiquette="Indicatif" />}
        <span className="text-[11px] text-muted-foreground">{t(parPrix ? "docs.tri_prix_note" : "docs.tri_depot_note")}</span>
      </div>

      <div className="overflow-x-auto rounded-lg ring-1 ring-black/10">
        <table className="w-full min-w-max border-collapse text-[12.5px]">
          <thead className="bg-afi-navy/[0.06]">
            <tr>
              <th className={th}>{t(parPrix ? "docs.col_rang" : "docs.col_ordre")}</th>
              <th className={th}>{t("docs.col_soumissionnaire")}</th>
              <th className={th}>{t("docs.col_montant", { base: t(`passation.${r.base}`) })}</th>
              <th className={th}>{t("docs.col_commission")}</th>
              <th className={th}>{t("docs.col_calcul")}</th>
              <th className={th}>{t("docs.col_moyenne")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((o) => (
              <tr key={o.ordre} className="border-b border-black/5 align-top last:border-0 even:bg-muted/30">
                <td className="num px-3 py-2">{parPrix ? (o.rang != null ? `${o.rang}${o.egalite ? " =" : ""}` : <span className="text-muted-foreground">{t("docs.hors_classement")}</span>) : o.ordre}</td>
                <td dir="auto" className="px-3 py-2 font-semibold">
                  {o.soumissionnaire}
                </td>
                <td className="num px-3 py-2">
                  {fmtDT(o.montant_retenu)}
                  {o.montant_declare != null && o.montant_declare !== o.montant_retenu && <span className="block text-[11px] text-muted-foreground">{t("docs.declare", { v: fmtDT(o.montant_declare) })}</span>}
                </td>
                <td className="px-3 py-2">{conformite(o.conforme)}</td>
                <td className="px-3 py-2">
                  {o.erreurs_calcul.length === 0 ? (
                    <span className="text-status-green">{t("docs.calcul_ok")}</span>
                  ) : (
                    <ul className="space-y-0.5 text-status-red">
                      {o.erreurs_calcul.map((e, i) => (
                        <li key={i} className="flex items-start gap-1">
                          <Calculator className="mt-0.5 size-3 shrink-0" />
                          <span className="num">{erreur(e)}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </td>
                <td className="px-3 py-2">
                  <span className="num">{fmtPct(o.ecart_moyenne_pct, 1, true)}</span>
                  {o.potentiellement_anormalement_basse && (
                    <span className="mt-1 flex items-center gap-1 rounded-full bg-status-orange/10 px-2 py-0.5 text-[11px] font-semibold text-status-orange">
                      <AlertTriangle className="size-3" /> {t("docs.basse")}
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p className="text-[11px] text-muted-foreground">{t("docs.seuil_note", { pct: r.seuil_bas_pct })}</p>
      {!r.classement_possible && message && (
        <div dir="auto" className="rounded-xl bg-status-orange/[0.07] p-3 text-[13px]">
          <Markdown text={message} />
        </div>
      )}
      {r.classement_possible && message && (
        <Disclosure title={t("docs.cmp_message")} size="sm" className="bg-muted/30">
          <div dir="auto" className="text-[13px]">
            <Markdown text={message} />
          </div>
        </Disclosure>
      )}
      <p className="text-sm font-bold text-tag-interne">{t("docs.cmp_decision")}</p>
    </div>
  );
}
