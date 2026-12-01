import { lazy, Suspense, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { motion } from "motion/react";
import { AlarmClock, Ban, Banknote, BellRing, ChevronLeft, ChevronRight, DatabaseZap, FileClock, RefreshCcw, RotateCw, TrendingUp } from "lucide-react";
import { api, type Alerte, type Kpis, type Marche } from "@/api/client";
import { useAsync } from "@/hooks/useAsync";
import { useLocalized } from "@/lib/localized";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs } from "@/components/ui/tabs";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { CountUp, EASE, Reveal } from "@/components/motion";
import { AlertDetail, AlertsPanel } from "../components/AlertsPanel";
import { QualitePanel } from "../components/QualitePanel";
import { IndicateursOfficiels } from "../components/Indicateurs";
import { EcheancesFrise } from "../components/Echeances";
import { RetardsLancement } from "../components/RetardsLancement";
import { AutoText, EtiquetteBadge } from "../components/badges";
import { estSaisi, SaisieBadge } from "../components/SaisieAssistant";
import { ErrorBox, PageHeader } from "../components/common";
import { AminePortrait } from "../components/AmineAvatar";
import { PlanRetards } from "../components/PlanRetards";
import { useScenario } from "../scenario";
import { SyntheseDirection, TOP } from "../components/SyntheseDirection";
import { fmtDateTime, fmtDate, fmtDTCompact, fmtNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

// Recharts is heavy: loaded only when the budget tab is rendered.
const EcartChart = lazy(() => import("../components/EcartChart").then((m) => ({ default: m.EcartChart })));

const HORIZON = 90; // days, GET /echeances?horizon_jours= (UI setting, not a business value)
const ficheUrl = (ref: string) => `/pilot/marche?ref=${encodeURIComponent(ref)}`;

/* ------------------------------------------------------------------ Zone 1 : urgences immédiates */
type ValiditeRes = { j120?: string; jours_avant_j120?: number };

const PAGE_SIZE = 3; // rows per urgency card, so both cards stay compact

function usePages<T>(items: T[]) {
  const [wanted, setPage] = useState(0);
  const page = Math.min(wanted, Math.max(0, Math.ceil(items.length / PAGE_SIZE) - 1)); // data may shrink on reload
  const from = page * PAGE_SIZE;
  const shown = items.slice(from, from + PAGE_SIZE);
  return { shown, page, setPage, from, total: items.length };
}

/** « ‹ 1–3 / 11 › » at the bottom of a card; hidden when everything fits on one page. */
function Pager({ page, setPage, from, total }: Omit<ReturnType<typeof usePages>, "shown">) {
  const { t } = useTranslation();
  if (total <= PAGE_SIZE) return null;
  const to = Math.min(from + PAGE_SIZE, total);
  const arrow = "grid size-8 place-items-center rounded-lg bg-card text-afi-navy shadow-xs transition hover:shadow-md disabled:opacity-40 disabled:hover:shadow-xs";
  return (
    <div className="mt-auto flex items-center justify-between gap-3 pt-3">
      <button type="button" className={arrow} disabled={page === 0} onClick={() => setPage(page - 1)} aria-label={t("audit.prev")}>
        <ChevronLeft className="size-4 rtl:-scale-x-100" />
      </button>
      <span dir="ltr" aria-live="polite" className="num text-xs text-muted-foreground">
        {from + 1}–{to} / {total}
      </span>
      <button type="button" className={arrow} disabled={to >= total} onClick={() => setPage(page + 1)} aria-label={t("audit.next")}>
        <ChevronRight className="size-4 rtl:-scale-x-100" />
      </button>
    </div>
  );
}

function UrgentEvaluation({ alertes, highlight, onOpen }: { alertes: Alerte[]; highlight: string[]; onOpen: (a: Alerte) => void }) {
  const { t } = useTranslation();
  const rows = alertes.filter((a) => a.code === "EVALUATION_VALIDITE_OFFRES");
  const { shown, ...pager } = usePages(rows);
  return (
    <div className="flex h-full flex-col rounded-2xl bg-status-red/[0.05] p-5 ring-1 ring-status-red/15">
      <div className="mb-4 flex items-start gap-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-status-red/10 text-status-red">
          <AlarmClock className="size-5" />
        </span>
        <div className="min-w-0">
          <h3 className="flex items-center gap-2 font-bold text-status-red">
            {t("cockpit.urgent_eval")}
            <span className="num rounded-full bg-status-red px-2 text-xs text-white">{rows.length}</span>
          </h3>
          <p className="text-xs text-muted-foreground">{t("cockpit.urgent_eval_sub")}</p>
        </div>
      </div>
      {rows.length === 0 && <p className="text-sm text-muted-foreground">{t("cockpit.none_urgent")}</p>}
      <ul className="space-y-2">
        {shown.map((a, i) => {
          const r = (a.regle?.resultat ?? {}) as ValiditeRes;
          const hl = !!a.reference && highlight.includes(a.reference);
          return (
            <motion.li key={`${a.reference}-${i}`} animate={hl ? { scale: [1, 1.02, 1] } : {}} transition={{ duration: 0.6, repeat: hl ? 2 : 0 }}>
              <button
                onClick={() => onOpen(a)}
                className={cn("group flex w-full items-center gap-3 rounded-xl bg-card px-3.5 py-3 text-start shadow-xs transition hover:shadow-md", hl && "ring-2 ring-status-red/50")}
              >
                <span className="min-w-0 flex-1">
                  <span className="num block font-mono text-sm font-bold text-afi-blue">{a.reference}</span>
                  <AutoText as="span" className="block truncate text-xs text-muted-foreground">
                    {a.objet}
                  </AutoText>
                  {r.j120 && <span className="num mt-0.5 block text-[11px] text-muted-foreground">{t("cockpit.expire_on", { date: fmtDate(r.j120) })}</span>}
                </span>
                {r.jours_avant_j120 !== undefined && (
                  <span className="num shrink-0 rounded-lg bg-status-red/10 px-2.5 py-1 text-sm font-bold text-status-red">{t("cockpit.days_left", { n: r.jours_avant_j120 })}</span>
                )}
                <ChevronRight className="size-4 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5 rtl:-scale-x-100" />
              </button>
            </motion.li>
          );
        })}
      </ul>
      <Pager {...pager} />
    </div>
  );
}

function UrgentSignature({ refs, marches }: { refs: string[]; marches: Marche[] }) {
  const { t } = useTranslation();
  const byRef = new Map(marches.map((m) => [m.reference, m]));
  const { shown, ...pager } = usePages(refs);
  return (
    <div className="flex h-full flex-col rounded-2xl bg-status-orange/[0.06] p-5 ring-1 ring-status-orange/15">
      <div className="mb-4 flex items-start gap-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-status-orange/10 text-status-orange">
          <FileClock className="size-5" />
        </span>
        <div className="min-w-0">
          <h3 className="flex items-center gap-2 font-bold text-status-orange">
            {t("cockpit.urgent_sign")}
            <span className="num rounded-full bg-status-orange px-2 text-xs text-white">{refs.length}</span>
          </h3>
          <p className="text-xs text-muted-foreground">{t("cockpit.urgent_sign_sub")}</p>
        </div>
      </div>
      {/* min-h = 3 rows: the card does not shrink on a short last page */}
      <ul className={cn("space-y-1.5", refs.length > PAGE_SIZE && "min-h-30")}>
        {shown.map((r) => {
          const m = byRef.get(r);
          return (
            <li key={r}>
              <Link to={ficheUrl(r)} className="group flex items-center gap-3 rounded-xl bg-card px-3.5 py-2.5 shadow-xs transition hover:shadow-md">
                <span className="num w-16 shrink-0 font-mono text-xs font-bold text-afi-blue">{r}</span>
                <span className="min-w-0 flex-1 truncate text-xs">{m?.attributaire ?? "—"}</span>
                {m && estSaisi(m) && <SaisieBadge />}
                <span className="num shrink-0 text-xs font-semibold text-secondary-foreground">{m?.montant_contrat ? fmtDTCompact(m.montant_contrat) : ""}</span>
                <ChevronRight className="size-4 shrink-0 text-muted-foreground rtl:-scale-x-100" />
              </Link>
            </li>
          );
        })}
      </ul>
      <Pager {...pager} />
    </div>
  );
}

/* ------------------------------------------------------------------ Zone 2 : pilotage budgétaire & écarts */
function BudgetStats({ k }: { k: Kpis }) {
  const { t } = useTranslation();
  const ti = k.taux_infructuosite;
  const stat = "rounded-2xl bg-card p-5 shadow-[0_1px_2px_rgba(15,35,56,0.04),0_10px_30px_-18px_rgba(23,89,139,0.25)]";
  return (
    <div className="grid gap-4 sm:grid-cols-2 [&>*]:min-w-0">
      <div className={stat}>
        <div className="flex items-center gap-2 text-sm font-semibold text-muted-foreground">
          <Banknote className="size-4 text-afi-teal" /> {t("cockpit.kpi_montant")}
        </div>
        <div className="mt-2 text-3xl font-bold tracking-tight text-afi-teal">
          <CountUp value={k.montant_attribue_dt} format={fmtDTCompact} />
        </div>
        <div className="mt-1 text-xs text-muted-foreground">{t("cockpit.kpi_montant_sub")}</div>
      </div>
      <div className={stat}>
        <div className="flex items-center gap-2 text-sm font-semibold text-muted-foreground">
          <Ban className="size-4 text-tag-interne" /> {t("cockpit.kpi_infructuosite")}
        </div>
        <div className="mt-2 text-3xl font-bold tracking-tight text-tag-interne">
          <CountUp value={ti.valeur_pct ?? 0} format={(n) => `${fmtNumber(n, 1)} %`} />
        </div>
        <Tooltip>
          <TooltipTrigger asChild>
            <span className="mt-2 inline-flex cursor-help">
              <EtiquetteBadge etiquette={ti.etiquette} />
            </span>
          </TooltipTrigger>
          <TooltipContent>
            <span dir="ltr" className="font-mono">
              {ti.formule}
            </span>
          </TooltipContent>
        </Tooltip>
      </div>
    </div>
  );
}

function Relances({ k, alertes }: { k: Kpis; alertes: Alerte[] }) {
  const { t } = useTranslation();
  const loc = useLocalized();
  const relance = new Set(k.relances_multiples.map((r) => r.reference));
  const autres = alertes.filter((a) => a.code === "INFRUCTUEUX" && !relance.has(a.reference));
  return (
    <Card className="gap-3">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <RefreshCcw className="size-4 text-tag-interne" /> {t("cockpit.infructueux")}
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-1.5">
        {k.relances_multiples.map((r) => (
          <Link key={r.reference} to={ficheUrl(r.reference ?? "")} className="flex items-center gap-3 rounded-xl bg-muted/40 px-3 py-2.5 transition-colors hover:bg-accent">
            <span className="num w-16 font-mono text-xs font-bold text-afi-blue">{r.reference}</span>
            <span className="min-w-0 flex-1 text-xs">
              {t("cockpit.lancement", { n: r.lancement })}
              {r.infructueux && <span className="ms-1.5 text-status-red">· {t("cockpit.still_infructueux")}</span>}
            </span>
            <span className="flex gap-0.5">
              {Array.from({ length: r.lancement }, (_, i) => (
                <span key={i} className={cn("h-3 w-1.5 rounded-sm", i === r.lancement - 1 && r.infructueux ? "bg-status-red" : "bg-tag-interne/40")} />
              ))}
            </span>
          </Link>
        ))}
        {autres.map((a, i) => (
          <Link key={i} to={ficheUrl(a.reference ?? "")} className="block rounded-xl px-3 py-2 text-xs text-muted-foreground transition-colors hover:bg-accent">
            {/* localized messages already start with the reference */}
            {!(a.reference && loc(a.messages, a.message).startsWith(a.reference)) && <span className="num me-2 font-mono font-bold text-afi-blue">{a.reference}</span>}
            <AutoText>{loc(a.messages, a.message)}</AutoText>
          </Link>
        ))}
      </CardContent>
    </Card>
  );
}

type Tab = "pilotage" | "alertes" | "qualite";

/** Short introduction of the assistant, with the link to the chat. */
function PresentationAssistant() {
  const { t } = useTranslation();
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-2xl bg-card p-3 ring-1 ring-black/5">
      <AminePortrait className="h-28 max-[389px]:hidden" />
      <div className="min-w-0 flex-1 basis-52">
        <p className="text-sm font-bold text-afi-navy">{t("assistant.tagline")}</p>
        <p className="text-xs text-muted-foreground">{t("assistant.intro")}</p>
      </div>
      <Button asChild variant="outline" size="sm">
        <Link to="/pilot/assistant">{t("assistant.ask_name")}</Link>
      </Button>
    </div>
  );
}

export default function Cockpit() {
  const { t } = useTranslation();
  const kpis = useAsync(() => api.kpis());
  const alertes = useAsync(() => api.alertes());
  const echeances = useAsync(() => api.echeances(HORIZON));
  const qualite = useAsync(() => api.qualite());
  const marches = useAsync(() => api.marches());
  const criticite = useAsync(() => api.criticite(TOP));
  const [highlight, setHighlight] = useState<string[]>([]);
  const [open, setOpen] = useState<Alerte | null>(null);
  const [tab, setTab] = useState<Tab>("pilotage");

  const synthese = useRef<HTMLElement>(null);
  const showSynthese = () => setTimeout(() => synthese.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 400);
  useScenario("cockpit", (p, s) => {
    setHighlight(Array.isArray(p.references) ? (p.references as unknown[]).filter((r): r is string => typeof r === "string") : []);
    if (s.endpoint.includes("/criticite")) showSynthese(); // scenario 19: the Top 5
    else window.scrollTo({ top: 0, behavior: "smooth" });
  });
  useScenario("synthese", showSynthese, "cockpit-synthese");

  const reloadAll = () => [kpis, alertes, echeances, qualite, marches, criticite].forEach((s) => s.reload());
  const err = kpis.error ?? alertes.error;
  const k = kpis.data;

  return (
    <div className="space-y-8 pb-20">
      <PageHeader
        title={t("cockpit.title")}
        subtitle={k ? `${t("cockpit.subtitle", { date: fmtDate(k.date_reference) })} · ${k.marches_suivis} ${t("cockpit.kpi_marches").toLowerCase()}` : undefined}
        note={k?.ingeree_le ? t("cockpit.donnees_du", { date: fmtDateTime(k.ingeree_le) }) : undefined}
        actions={
          <Button variant="ghost" size="sm" onClick={reloadAll}>
            <RotateCw className={cn(kpis.loading && "animate-spin")} /> {t("common.retry")}
          </Button>
        }
      />
      {err && <ErrorBox error={err} onRetry={reloadAll} />}
      <PresentationAssistant />

      {/* Zone 1 — urgences immédiates */}
      <section className="space-y-3">
        <div>
          <h2 className="text-xs font-bold uppercase tracking-wider text-muted-foreground">{t("cockpit.zone_urgences")}</h2>
          <p className="text-xs text-muted-foreground/80">{t("cockpit.zone_urgences_sub")}</p>
        </div>
        <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.45, ease: EASE }} className="grid gap-4 lg:grid-cols-2 [&>*]:min-w-0">
          {alertes.data ? <UrgentEvaluation alertes={alertes.data} highlight={highlight} onOpen={setOpen} /> : !err && <Skeleton className="h-56 rounded-2xl" />}
          {k && marches.data ? <UrgentSignature refs={k.attribues_non_signes.filter((r): r is string => !!r)} marches={marches.data} /> : !err && <Skeleton className="h-56 rounded-2xl" />}
        </motion.div>
        {echeances.data ? <EcheancesFrise echeances={echeances.data} horizon={HORIZON} /> : echeances.loading && <Skeleton className="h-40 rounded-2xl" />}
        {echeances.error && <ErrorBox error={echeances.error} onRetry={echeances.reload} />}
      </section>

      {/* Synthèse de direction: GET /criticite + POST /documents/synthese-dg */}
      <section ref={synthese} className="scroll-mt-24 space-y-3">
        <h2 className="text-xs font-bold uppercase tracking-wider text-muted-foreground">{t("top5.section")}</h2>
        <SyntheseDirection data={criticite.data} error={criticite.error} onRetry={criticite.reload} />
      </section>

      {/* Indicateurs officiels BF16 */}
      <section className="space-y-3">
        <h2 className="text-xs font-bold uppercase tracking-wider text-muted-foreground">{t("ind.title")}</h2>
        {k ? (
          <IndicateursOfficiels indicateurs={k.indicateurs} />
        ) : (
          !err && (
            <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              {[0, 1, 2, 3].map((i) => (
                <Skeleton key={i} className="h-32 rounded-2xl" />
              ))}
            </div>
          )
        )}
      </section>

      {/* Zone 2/3 — onglets (panneaux gardés montés : état et scénarios préservés) */}
      <Reveal className="space-y-4">
        <Tabs<Tab>
          value={tab}
          onChange={setTab}
          items={[
            { value: "pilotage", label: t("cockpit.tab_suivi"), icon: TrendingUp },
            { value: "alertes", label: t("cockpit.tab_alertes"), icon: BellRing, count: alertes.data?.length },
            { value: "qualite", label: t("cockpit.tab_sante"), icon: DatabaseZap },
          ]}
        />
        <div hidden={tab !== "pilotage"} className="space-y-4">
          {alertes.data && <PlanRetards alertes={alertes.data} onOpen={setOpen} />}
          {k && <BudgetStats k={k} />}
          <div className="grid gap-4 xl:grid-cols-3 [&>*]:min-w-0">
            <div className="xl:col-span-2">
              {k && tab === "pilotage" ? (
                <Suspense fallback={<Skeleton className="h-80 rounded-2xl" />}>
                  <EcartChart ecarts={k.ecarts_estimation_attribution} reserve={k.reserve_ecarts} />
                </Suspense>
              ) : (
                <Skeleton className="h-80 rounded-2xl" />
              )}
            </div>
            <div className="space-y-4">
              {k && alertes.data && <Relances k={k} alertes={alertes.data} />}
              {k && <RetardsLancement retards={k.retards_lancement} />}
            </div>
          </div>
        </div>
        <div hidden={tab !== "alertes"}>{alertes.data && <AlertsPanel alertes={alertes.data} highlight={highlight} />}</div>
        <div hidden={tab !== "qualite"}>
          {qualite.data && k && <QualitePanel qualite={qualite.data} controle={k.controle_plan} />}
          {qualite.error && <ErrorBox error={qualite.error} onRetry={qualite.reload} />}
        </div>
      </Reveal>

      <AlertDetail alerte={open} onClose={() => setOpen(null)} />
    </div>
  );
}
