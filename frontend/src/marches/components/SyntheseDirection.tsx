/**
 * Cockpit « Synthèse de direction »: Top 5 critical contracts (GET /criticite) with the transparent score breakdown,
 * and the DG note (POST /documents/synthese-dg, « PROJET À VALIDER »). Ranking, points and details come from the
 * backend; the front only lays them out.
 */
import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { TFunction } from "i18next";
import { Link } from "react-router";
import { ChevronDown, ChevronRight, Download, FileBarChart2, Flame, Loader2 } from "lucide-react";
import type { Criticite, CritereCriticite, MarcheCritique } from "@/api/client";
import { Disclosure } from "@/components/ui/disclosure";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useLocalized } from "@/lib/localized";
import { fmtDate, fmtPct } from "@/lib/format";
import { cn } from "@/lib/utils";
import { exportCsv } from "@/lib/exportCsv";
import { useGenerateDocument } from "../documents";
import { useScenario } from "../scenario";
import { docLang } from "@/i18n";
import { EtiquetteBadge } from "./badges";
import { ErrorBox } from "./common";

export const TOP = 5;

function detailParts(c: CritereCriticite, t: TFunction) {
  const d = c.detail;
  return [
    d.expiration && t("top5.expiration", { date: fmtDate(d.expiration) }),
    d.jours_restants != null && t("cockpit.days_left", { n: d.jours_restants }),
    d.jours_depasses != null && t("top5.depasses", { n: d.jours_depasses }),
    d.echeance && t("top5.echeance", { date: fmtDate(d.echeance) }),
    d.lots_infructueux != null && t("top5.lots", { n: d.lots_infructueux, total: d.lots ?? "—" }),
    d.lancement != null && t("top5.lancement", { n: d.lancement }),
    d.ecart_pct != null && t("top5.ecart", { pct: fmtPct(d.ecart_pct, 1, true) }),
    ...(d.motifs ?? []).map((m) => t(`top5.motif_${m}`)),
  ].filter(Boolean);
}

function Detail({ c }: { c: CritereCriticite }) {
  const { t } = useTranslation();
  const parts = detailParts(c, t);
  return parts.length ? <span className="num block text-[11px] text-muted-foreground">{parts.join(" · ")}</span> : null;
}

function Row({ m, first }: { m: MarcheCritique; first: boolean }) {
  const { t } = useTranslation();
  const loc = useLocalized();
  const [open, setOpen] = useState(first);
  return (
    <li className="py-2.5 first:pt-0 last:pb-0">
      <div className="flex items-start gap-3">
        <span className="num grid size-7 shrink-0 place-items-center rounded-lg bg-afi-coral text-xs font-bold text-white">{m.rang}</span>
        <button type="button" onClick={() => setOpen((x) => !x)} aria-expanded={open} className="min-w-0 flex-1 text-start">
          <span className="flex flex-wrap items-center gap-x-2">
            <span className="num font-mono text-sm font-bold text-afi-navy">{m.reference}</span>
            <span className="rounded-full bg-muted px-2 text-[11px] font-semibold text-muted-foreground">{t(`statut.${m.statut}`, m.statut)}</span>
            <ChevronDown className={cn("size-3.5 text-muted-foreground transition-transform", open && "rotate-180")} />
          </span>
          {m.objet && (
            <span dir="auto" className="block truncate text-xs text-muted-foreground">
              {m.objet}
            </span>
          )}
        </button>
        <span className="num shrink-0 rounded-lg bg-afi-navy/[0.06] px-2.5 py-1 text-sm font-bold text-afi-navy">{t("top5.score", { n: m.score })}</span>
        <Link to={`/pilot/marche?ref=${encodeURIComponent(m.reference)}`} className="self-center text-muted-foreground hover:text-afi-navy" aria-label={t("cockpit.open_fiche")}>
          <ChevronRight className="size-4 rtl:-scale-x-100" />
        </Link>
      </div>
      {open && (
        <ul className="ms-10 mt-1.5 space-y-1.5 rounded-xl bg-muted/40 p-2.5">
          {m.criteres.map((c) => (
            <li key={c.code} className="flex items-start gap-2 text-xs">
              <span className="num w-10 shrink-0 font-bold text-afi-navy">+{c.points}</span>
              <span className="min-w-0 flex-1">
                {loc(c.libelle)}
                <Detail c={c} />
              </span>
              <EtiquetteBadge etiquette={c.etiquette} />
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

/** Weighting grid sent with the ranking. Point keys: a contract status, « * » (any), or the launch rank « 2 » / « 3+ ». */
function Ponderations({ items }: { items: Criticite["ponderations"] }) {
  const { t } = useTranslation();
  const loc = useLocalized();
  const when = (k: string) => (k === "*" ? null : k === "2" ? t("top5.relance_2") : k === "3+" ? t("top5.relance_3") : t(`statut.${k}`, k));
  return (
    <Disclosure title={t("top5.ponderations")} size="sm" className="mt-2 bg-muted/30">
      <ul className="divide-y divide-black/5">
        {items.map((x) => (
          <li key={x.code} className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 py-1.5 text-[11px]">
            <span className="min-w-0 flex-1">{loc(x.libelle)}</span>
            <span className="flex flex-wrap justify-end gap-1">
              {Object.entries(x.points).map(([k, v]) => (
                <span key={k} className="rounded-full bg-card px-2 py-0.5 text-muted-foreground ring-1 ring-black/5">
                  {when(k) && <span>{when(k)} </span>}
                  <b className="num text-afi-navy">+{v}</b>
                </span>
              ))}
            </span>
          </li>
        ))}
      </ul>
    </Disclosure>
  );
}

export function SyntheseDirection({ data, error, onRetry }: { data?: Criticite; error?: Error; onRetry: () => void }) {
  const { t, i18n } = useTranslation();
  const loc = useLocalized();
  const docs = useGenerateDocument();
  const [busy, setBusy] = useState(false);
  const [docError, setDocError] = useState<Error>();

  const generate = async (limite = TOP, langue = docLang(i18n.language)) => {
    setBusy(true);
    setDocError(undefined);
    try {
      await docs.synthese({ limite, langue });
    } catch (e) {
      setDocError(e as Error);
    } finally {
      setBusy(false);
    }
  };
  const exporter = () => {
    if (!data) return;
    exportCsv(`top5-marches-critiques-${data.date_reference}.csv`, [
      [t("csv.rang"), t("csv.reference"), t("csv.objet"), t("csv.statut"), t("csv.score"), t("csv.criteres")],
      ...data.classement.map((m) => [
        m.rang,
        m.reference,
        m.objet,
        t(`statut.${m.statut}`, m.statut),
        m.score,
        m.criteres.map((c) => `${loc(c.libelle)} (+${c.points}) ${detailParts(c, t).join(" · ")} [${t(`etiquette.${c.etiquette}`)}]`).join(" | "),
      ]),
      [],
      [t("top5.disclaimer", { pct: data.seuil_ecart_pct })],
    ]);
  };
  // Scenario 20: the DG note, in the UI language.
  useScenario("synthese", (p) => void generate(typeof p.limite === "number" ? p.limite : TOP));

  return (
    <div className="rounded-2xl bg-card p-5 shadow-[0_1px_2px_rgba(15,35,56,0.04),0_10px_30px_-18px_rgba(23,89,139,0.25)]">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="flex flex-wrap items-center gap-2 text-sm font-bold text-afi-navy">
            <Flame className="size-4 text-status-red" /> {t("top5.title")}
            {data && <EtiquetteBadge etiquette={data.etiquette} />}
          </h3>
          <p className="mt-0.5 text-xs text-muted-foreground">
            {data ? t("top5.sub", { date: fmtDate(data.date_reference), critiques: data.critiques, evalues: data.evalues }) : t("common.loading")}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" disabled={!data?.classement.length} onClick={exporter}>
            <Download className="text-afi-teal" /> {t("csv.export")}
          </Button>
          <Button variant="outline" size="sm" disabled={busy} onClick={() => generate()}>
            {busy ? <Loader2 className="animate-spin" /> : <FileBarChart2 className="text-afi-teal" />} {t("top5.synthese_btn")}
          </Button>
        </div>
      </div>
      {docError && <ErrorBox error={docError} className="mb-3" />}
      {error && <ErrorBox error={error} onRetry={onRetry} />}
      {!data && !error && <Skeleton className="h-48 rounded-xl" />}
      {data && (
        <>
          {data.classement.length ? (
            <ol className="divide-y divide-black/5">
              {data.classement.map((m) => (
                <Row key={m.reference} m={m} first={m.rang === 1} />
              ))}
            </ol>
          ) : (
            <p className="py-4 text-center text-xs text-muted-foreground">{t("top5.none")}</p>
          )}
          <p className="mt-3 border-t pt-2.5 text-[11px] text-muted-foreground">{t("top5.disclaimer", { pct: data.seuil_ecart_pct })}</p>
          <Ponderations items={data.ponderations} />
        </>
      )}
    </div>
  );
}
