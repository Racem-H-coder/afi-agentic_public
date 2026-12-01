import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useLocation, useNavigate } from "react-router";
import { AlertTriangle, ChevronLeft, ChevronRight, MessagesSquare } from "lucide-react";
import { api, type LangueUI, type Planification, type PlanningAnnuel, type Scenario } from "@/api/client";
import { useAsync } from "@/hooks/useAsync";
import { useLocalized } from "@/lib/localized";
import { Button } from "@/components/ui/button";
import { fmtRef } from "@/lib/format";
import { ErrorBox, LoadingRows, PageHeader } from "../components/common";
import { PlanifierPanel } from "../components/PlanifierPanel";
import { scenarioPath } from "../scenario";
import { PlanningCalendar, TRANCHES } from "../components/PlanningCalendar";

/** July to December of the response: lowest and highest monthly figure per tranche, nothing else. */
function Synthese({ data }: { data: PlanningAnnuel }) {
  const { t } = useTranslation();
  const periode = data.mois.filter((m) => Number(m.mois.slice(5)) >= 7);
  const lignes = TRANCHES.map((tr) => {
    const v = periode.map((m) => m.charge[tr] ?? 0);
    return { tr, min: Math.min(...v), max: Math.max(...v), above: periode.some((m) => m.au_dela_du_maximum.includes(tr)) };
  });
  if (!periode.length || !lignes.some((l) => l.max > 0)) return null;
  return (
    <section className="rounded-2xl bg-card p-4 shadow-sm ring-1 ring-black/5" data-synthese>
      <h2 className="text-sm font-bold text-afi-navy">{t("planning.synth_title", { annee: data.annee })}</h2>
      <dl className="mt-2 grid gap-2 sm:grid-cols-3">
        {lignes.map((l) => (
          <div key={l.tr} className="rounded-xl bg-muted/40 px-3 py-2">
            <dt className="text-xs text-muted-foreground">{t(`planning.tranches.${l.tr}`)}</dt>
            <dd className="num flex items-center gap-1.5 text-lg font-bold text-afi-navy">
              {t("planning.synth_range", { min: l.min, max: l.max })}
              {l.above && <AlertTriangle className="size-4 text-status-orange" aria-label={t("planning.above")} />}
            </dd>
            <dd className="num text-[11px] text-muted-foreground">{t("planning.ref_short", { n: fmtRef(data.charge_max_commission[l.tr]) })}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

/** Jury scenario that opens this view first (`vue_prealable`): the chat part is started from here, on a click. */
function SuiteScenario({ s }: { s: Scenario }) {
  const { t } = useTranslation();
  const loc = useLocalized();
  const navigate = useNavigate();
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-afi-navy/5 p-3 ring-1 ring-afi-navy/15" data-suite={s.id}>
      <p className="text-sm font-semibold text-afi-navy" dir="auto">
        {loc(s.titre)}
      </p>
      <Button size="sm" variant="brand" onClick={() => navigate(scenarioPath(s), { state: { scenario: s, nonce: Date.now() } })}>
        <MessagesSquare /> {t("planning.continue_chat")}
      </Button>
    </div>
  );
}

export default function Planning() {
  const { t, i18n } = useTranslation();
  const langue = i18n.language as LangueUI;
  // Opened from a chat answer (« Voir dans le planning »): its slots are shown straight away.
  const state = useLocation().state as { planification?: Planification; suite?: Scenario } | null;
  const depuisChat = state?.planification;
  const [result, setResult] = useState<Planification | undefined>(depuisChat);
  const [rang, setRang] = useState<number | undefined>(depuisChat?.creneaux[0]?.rang);
  const choisi = result?.creneaux.find((c) => c.rang === rang);
  const [annee, setAnnee] = useState(choisi ? Number(choisi.mois.slice(0, 4)) : 2026);
  const calendrier = useRef<HTMLDivElement>(null);

  /** Highlights a slot: the calendar moves to its year. */
  const montrer = (p: Planification | undefined, n: number | undefined) => {
    setRang(n);
    const c = p?.creneaux.find((x) => x.rang === n);
    if (c) setAnnee(Number(c.mois.slice(0, 4)));
  };
  const { data, error, loading, reload } = useAsync(() => api.planning(annee, langue), [annee, langue]);
  // A response for another year is not shown under the new heading.
  const shown = data?.annee === annee ? data : undefined;

  return (
    <div className="space-y-4 pb-20">
      <PageHeader
        title={t("planning.title")}
        subtitle={t("planning.subtitle")}
        actions={
          <div className="flex items-center gap-1 rounded-full bg-card p-1 ring-1 ring-black/5" role="group" aria-label={t("planning.year")}>
            {/* 2020 and 2100: the bounds the API accepts */}
            <Button variant="ghost" size="icon" className="size-8" aria-label={t("planning.prev")} disabled={annee <= 2020} onClick={() => setAnnee((a) => a - 1)}>
              <ChevronLeft className="rtl:-scale-x-100" />
            </Button>
            <span className="num px-2 text-sm font-bold text-afi-navy" data-annee>
              {annee}
            </span>
            <Button variant="ghost" size="icon" className="size-8" aria-label={t("planning.next")} disabled={annee >= 2100} onClick={() => setAnnee((a) => a + 1)}>
              <ChevronRight className="rtl:-scale-x-100" />
            </Button>
          </div>
        }
      />
      {state?.suite && <SuiteScenario s={state.suite} />}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {!shown && loading && <LoadingRows rows={5} />}
      {shown && (
        <>
          <Synthese data={shown} />
          {shown.non_places > 0 && (
            <div className="flex items-start gap-2 rounded-xl bg-status-orange/[0.08] p-3 text-sm ring-1 ring-status-orange/25" data-non-places>
              <AlertTriangle className="mt-0.5 size-4 shrink-0 text-status-orange" />
              <p>
                <b className="text-status-orange">{t("planning.unplaced", { n: shown.non_places })}</b>
                <span className="block text-xs text-muted-foreground">{t("planning.unplaced_sub")}</span>
              </p>
            </div>
          )}
          <div ref={calendrier} className="scroll-mt-32">
            <PlanningCalendar data={shown} selected={choisi && result ? { mois: choisi.mois, tranche: result.tranche } : undefined} />
          </div>
        </>
      )}
      <PlanifierPanel
        result={result}
        onResult={(p) => {
          setResult(p);
          montrer(p, p?.creneaux[0]?.rang);
        }}
        selected={rang}
        onSelect={(n) => {
          montrer(result, n);
          calendrier.current?.scrollIntoView({ behavior: "smooth", block: "start" });
        }}
      />
    </div>
  );
}
