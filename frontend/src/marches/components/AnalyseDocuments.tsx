/**
 * « Analyse de documents » (POST /documents/analyser): PDF / DOCX / XLSX sent as a raw body; values with their quoted
 * passage and rule checks come from the backend. Document content is data, never instructions: suspicious passages
 * are shown as ignored. The report is a « PROJET À VALIDER ».
 */
import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { FileDown, FileSearch, FlaskConical, Loader2, Lock, Quote, ScanSearch, ShieldAlert, UploadCloud } from "lucide-react";
import { api, ApiError, type ControleDocument, type RapportAnalyse } from "@/api/client";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { rememberDocumentConversation } from "@/lib/conversation";
import { reportLang } from "@/i18n";
import { pick as dansLaLangue } from "@/lib/localized";
import { cn } from "@/lib/utils";
import { useGenerateDocument } from "../documents";
import { useScenario } from "../scenario";
import { ArticleButton } from "./ArticleDialog";
import { AutoText, EtiquetteBadge } from "./badges";
import { MentionsDocument } from "./common";

const TYPES: Record<string, string> = {
  ".pdf": "application/pdf",
  ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
};
const extOf = (n: string) => n.slice(n.lastIndexOf(".")).toLowerCase();
const EXEMPLES = ["cdc_anomalies.pdf", "cdc_conforme.docx"] as const;
type Exemple = (typeof EXEMPLES)[number];

const STATUT: Record<ControleDocument["statut"], { border: string; chip: string }> = {
  conforme: { border: "border-status-green", chip: "bg-status-green/10 text-status-green" },
  anomalie: { border: "border-status-red", chip: "bg-status-red/10 text-status-red" },
  a_verifier: { border: "border-status-orange", chip: "bg-status-orange/10 text-status-orange" },
  non_recommande: { border: "border-status-orange", chip: "bg-status-orange/10 text-status-orange" },
};

const card = "rounded-2xl bg-card p-5 shadow-[0_1px_2px_rgba(15,35,56,0.04),0_10px_30px_-18px_rgba(23,89,139,0.25)]";

export function AnalyseDocuments() {
  const { t, i18n } = useTranslation();
  const docs = useGenerateDocument();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [confidentiel, setConfidentiel] = useState(false);
  const [busy, setBusy] = useState(false);
  const [report, setReport] = useState<RapportAnalyse>();
  const [error, setError] = useState<string>();

  const run = async (source: { file: File } | { exemple: Exemple }, conversation?: string) => {
    setBusy(true);
    setError(undefined);
    setReport(undefined);
    const q = { langue: reportLang(i18n.language), conversation_id: rememberDocumentConversation(conversation), confidentiel };
    try {
      setReport(
        "file" in source
          ? await api.analyserDocument(source.file, { ...q, nom: source.file.name }, TYPES[extOf(source.file.name)])
          : await api.analyserDocument(null, { ...q, exemple: source.exemple }),
      );
    } catch (e) {
      const status = e instanceof ApiError ? e.status : 0;
      // Size and rate refusals are already translated by the API client.
      if (e instanceof ApiError && (status === 413 || e.retryAfter)) return setError(e.message);
      const known = [415, 422].includes(status) ? t(`docs.err_${status}`) : t("docs.err_other");
      // The backend detail is written in French: shown only in the French interface.
      setError(i18n.language === "fr" && status ? `${known} (${(e as Error).message})` : known);
    } finally {
      setBusy(false);
    }
  };

  const pick = (list: FileList | null) => {
    const f = list?.[0];
    if (!f) return;
    if (!(extOf(f.name) in TYPES)) {
      setReport(undefined);
      setError(t("docs.err_415"));
      return;
    }
    run({ file: f });
  };

  // Scenario 21: the endpoint carries the demo document and its conversation id.
  useScenario("analyse_document", (_p, s) => {
    const q = new URLSearchParams(s.endpoint.split("?")[1] ?? "");
    const exemple = EXEMPLES.find((x) => x === q.get("exemple")) ?? EXEMPLES[0];
    run({ exemple }, q.get("conversation_id") ?? undefined);
  });

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,360px)_minmax(0,1fr)]">
      <div className={cn(card, "space-y-4")}>
        <div>
          <h3 className="flex items-center gap-2 font-bold text-afi-navy">
            <ScanSearch className="size-4 text-afi-teal" /> {t("docs.analyse_title")}
          </h3>
          <p className="mt-0.5 text-xs text-muted-foreground">{t("docs.analyse_sub")}</p>
        </div>
        <button
          type="button"
          disabled={busy}
          onClick={() => input.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setOver(false);
            if (!busy) pick(e.dataTransfer.files);
          }}
          className={cn(
            "flex w-full flex-col items-center gap-2 rounded-xl border-2 border-dashed px-4 py-7 text-center transition-colors",
            over ? "border-afi-teal bg-afi-teal/5" : "border-black/10 hover:border-afi-sky hover:bg-muted/40",
          )}
        >
          {busy ? <Loader2 className="size-8 animate-spin text-afi-sky" /> : <UploadCloud className="size-8 text-afi-sky" />}
          <span className="text-sm font-semibold text-afi-navy">{busy ? t("docs.analysing") : t("docs.drop")}</span>
          <span className="text-[11px] text-muted-foreground">PDF · DOCX · XLSX</span>
        </button>
        <input ref={input} type="file" hidden accept={Object.entries(TYPES).flat().join(",")} onChange={(e) => (pick(e.target.files), (e.target.value = ""))} />
        <div className="flex flex-wrap gap-2">
          <Button variant="brand" size="sm" disabled={busy} onClick={() => run({ exemple: "cdc_anomalies.pdf" })}>
            <FlaskConical /> {t("docs.try_example")}
          </Button>
          <Button variant="outline" size="sm" disabled={busy} onClick={() => run({ exemple: "cdc_conforme.docx" })}>
            <FlaskConical /> {t("docs.try_example_ok")}
          </Button>
        </div>
        <label className="flex cursor-pointer items-center gap-2 text-xs font-semibold text-muted-foreground">
          <Switch checked={confidentiel} onCheckedChange={setConfidentiel} />
          <Lock className="size-3.5" /> {t("assistant.confidential")}
        </label>
        <p className="text-[11px] text-muted-foreground">{t("docs.privacy")}</p>
      </div>

      <div className="min-w-0 space-y-4">
        {error && (
          <p role="alert" dir="auto" className="rounded-xl border border-status-red/25 bg-status-red/5 p-4 text-sm text-status-red">
            {error}
          </p>
        )}
        {!report && !error && <div className="grid min-h-64 place-items-center rounded-2xl bg-muted/40 p-4 text-center text-sm text-muted-foreground">{busy ? t("docs.analysing") : t("docs.empty")}</div>}
        {report && <Rapport r={report} onOpen={() => docs.show(report)} />}
      </div>
    </div>
  );
}

function Rapport({ r, onOpen }: { r: RapportAnalyse; onOpen: () => void }) {
  const { t } = useTranslation();
  const champ = (c: string) => t(`docs.champ.${c}`, c);
  return (
    <>
      {r.contenu_suspect.length > 0 && (
        <div role="alert" className="rounded-2xl border-2 border-status-red bg-status-red/10 p-4 text-status-red">
          <p className="flex items-center gap-2 text-sm font-bold">
            <ShieldAlert className="size-5 shrink-0" /> {t("docs.suspect")}
          </p>
          <ul className="mt-2 space-y-1 text-xs">
            {r.contenu_suspect.map((x, i) => (
              <li key={i} dir="auto" className="rounded-lg bg-card/70 p-2 line-through decoration-status-red/50">
                {x}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className={card}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              {r.statut_global && <span className={cn("rounded-full px-3 py-1 text-sm font-bold", STATUT[r.statut_global].chip)}>{t(`docs.statut.${r.statut_global}`)}</span>}
              <span className="rounded-full bg-status-red/10 px-2 py-0.5 text-[10px] font-bold text-status-red">{r.mentions?.[r.langue] ?? r.mention}</span>
            </div>
            <p dir="auto" className="mt-2 truncate text-sm font-semibold">
              {r.fichier}
            </p>
            <p className="text-xs text-muted-foreground">
              {r.message_extraction ?? t(`docs.extraction.${r.statut_extraction}`)} · {t(`docs.methode.${r.methode_extraction}`)}
            </p>
          </div>
          <Button variant="outline" size="sm" onClick={onOpen}>
            <FileDown className="text-afi-teal" /> {t("docs.open_report")}
          </Button>
        </div>
        <div className={cn("mt-3 grid gap-2 text-center", r.synthese.non_recommande > 0 ? "grid-cols-2 sm:grid-cols-4" : "grid-cols-3")}>
          {(["conforme", "anomalie", "a_verifier", ...(r.synthese.non_recommande > 0 ? ["non_recommande" as const] : [])] as const).map((k) => (
            <div key={k} className={cn("rounded-xl py-2", STATUT[k].chip)}>
              <div className="num text-2xl font-bold">{r.synthese[k]}</div>
              <div className="text-[11px] font-semibold">{t(`docs.statut.${k}`)}</div>
            </div>
          ))}
        </div>
      </div>

      {r.controles.length > 0 && (
        <section className="space-y-2">
          <h4 className="text-sm font-bold text-afi-navy">{t("docs.controles")}</h4>
          {r.controles.map((c) => (
            <article key={c.id} className={cn("rounded-xl border-s-4 bg-card p-3.5 shadow-sm ring-1 ring-black/5", STATUT[c.statut].border)}>
              <div className="mb-1.5 flex flex-wrap items-center gap-2">
                <span className={cn("rounded-full px-2 py-0.5 text-[11px] font-bold", STATUT[c.statut].chip)}>{t(`docs.statut.${c.statut}`)}</span>
                <ArticleButton numero={c.article} className="text-xs font-semibold" />
                <EtiquetteBadge etiquette={c.etiquette} />
              </div>
              <AutoText as="p" className="text-[13px] leading-relaxed">
                {c.message}
              </AutoText>
              {c.extrait && (
                <blockquote className="mt-2 flex gap-2 rounded-lg bg-muted/40 p-2 text-xs">
                  <Quote className="size-3 shrink-0 text-muted-foreground" />
                  <AutoText>{c.extrait}</AutoText>
                </blockquote>
              )}
            </article>
          ))}
        </section>
      )}

      {r.valeurs.length > 0 && (
        <section className={card}>
          <h4 className="mb-2 flex items-center gap-2 text-sm font-bold text-afi-navy">
            <FileSearch className="size-4" /> {t("docs.valeurs")}
          </h4>
          <ul className="divide-y divide-black/5">
            {r.valeurs.map((v, i) => (
              <li key={i} className="py-2 text-xs first:pt-0 last:pb-0">
                <div className="flex flex-wrap items-baseline gap-x-2">
                  <span className="font-semibold text-muted-foreground">{champ(v.champ)}</span>
                  <AutoText className="num font-bold">{v.valeur}</AutoText>
                  <span className="rounded-full bg-muted px-1.5 text-[10px] text-muted-foreground">{t(`docs.methode.${v.methode}`)}</span>
                </div>
                <AutoText as="p" className="mt-0.5 text-[11px] text-muted-foreground">
                  « {v.passage} »
                </AutoText>
              </li>
            ))}
          </ul>
        </section>
      )}

      {r.rejetees.length > 0 && (
        <section className={card}>
          <h4 className="mb-2 text-sm font-bold text-status-orange">{t("docs.rejetees")}</h4>
          <ul className="space-y-1.5 text-xs">
            {r.rejetees.map((v, i) => (
              <li key={i}>
                <b>{champ(v.champ)}</b> : <AutoText className="num">{v.valeur ?? "—"}</AutoText> — <AutoText className="text-muted-foreground">{dansLaLangue(v.raisons, r.langue, v.raison)}</AutoText>
              </li>
            ))}
          </ul>
        </section>
      )}

      <MentionsDocument doc={r} langue={r.langue} />
    </>
  );
}
