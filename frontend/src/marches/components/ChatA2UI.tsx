import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router";
import {
  Calculator,
  CalendarDays,
  CheckCircle2,
  ExternalLink,
  FilePlus2,
  FileSearch,
  FileSignature,
  FileText,
  Loader2,
  Scale,
  ShieldAlert,
} from "lucide-react";
import { api, type CalculPenalites, type DemandeAvenant, type Nature, type Procedure, type ReponseChat, type ResultatRegle } from "@/api/client";
import { Button } from "@/components/ui/button";
import { fmtDT, fmtNumber } from "@/lib/format";
import { cn } from "@/lib/utils";
import { useGenerateDocument } from "../documents";
import { docLang } from "@/i18n";
import { LockedActions } from "./LockedActions";
import { ErrorBoundary } from "./ErrorBoundary";
import { ActionCard } from "./ActionCard";
import { StatutSeuil } from "./StatutSeuil";
import { EtiquetteBadge } from "./badges";
import { ZoneCritiqueBadge } from "./ZoneCritiqueBadge";
import { CreneauCard } from "./CreneauCard";
import { Skeleton } from "@/components/ui/skeleton";

// Recharts is heavy: loaded only when an answer carries a chart.
const ChatChart = lazy(() => import("./ChatChart"));

const NATURES: Nature[] = ["travaux", "tic", "fournitures_services", "etudes"];
const PROCS: Procedure[] = ["consultation", "simplifiee", "appel_offres"];
/** Contract reference « NN/AAAA », never the « mm/aaaa » tail of a « jj/mm/aaaa » date (09/12/2026 is not 12/2026). */
const REF_RE = /(?<![/\d])\d{2}\/\d{4}(?![/\d])/g;

function toNum(v: unknown): number | null {
  if (typeof v === "number" && Number.isFinite(v)) return v;
  if (typeof v === "string" && v.trim()) {
    const n = Number(v.replace(/\s/g, "").replace(",", "."));
    return Number.isFinite(n) ? n : null;
  }
  return null;
}

function toStr(v: unknown): string | null {
  return typeof v === "string" && v.trim() ? v.trim() : null;
}

function findOutil(res: ReponseChat, nom: string): Record<string, unknown> | null {
  const outils = Array.isArray(res.outils) ? res.outils : [];
  const found = outils.find((o) => o?.nom === nom);
  return found?.entrees && typeof found.entrees === "object" ? found.entrees : null;
}

/* ------------------------------------------------------------------ 2. Fiche de préparation */
function PreparationAction({ p }: { p: Record<string, unknown> }) {
  const { t } = useTranslation();
  const docs = useGenerateDocument();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string>();
  const objet = toStr(p.objet);
  if (!objet) return null;
  const montant = toNum(p.montant);
  const quantite = toNum(p.quantite);
  const natureRaw = toStr(p.nature);
  const nature = natureRaw && NATURES.includes(natureRaw as Nature) ? (natureRaw as Nature) : null;

  return (
    <div dir="auto" className="mt-3 rounded-xl border border-dashed border-afi-teal/40 bg-afi-teal/[0.04] p-3">
      <p className="mb-2 text-xs text-muted-foreground">{t("assistant.prep_hint")}</p>
      <Button
        size="sm"
        variant="outline"
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          setErr(undefined);
          try {
            await docs.preparation({
              objet,
              quantite,
              montant_estime_ttc: montant,
              nature,
              ttc: typeof p.ttc === "boolean" ? p.ttc : p.ttc === null ? null : true,
            });
          } catch (e) {
            setErr((e as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      >
        {busy ? <Loader2 className="animate-spin" /> : <FilePlus2 className="text-afi-teal" />} {t("assistant.prep_btn")}
      </Button>
      {err && <p className="mt-1.5 text-xs text-status-red">{err}</p>}
    </div>
  );
}

/* ------------------------------------------------------------------ 3. Projet d'avenant */
function AvenantAction({ entrees }: { entrees: Record<string, unknown> }) {
  const { t } = useTranslation();
  const docs = useGenerateDocument();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string>();

  const montantInitial = toNum(entrees.montant_initial);
  const montantNouveau = toNum(entrees.montant_nouveau);
  if (!montantInitial || montantInitial <= 0 || !montantNouveau || montantNouveau <= 0) return null;

  const changementNature = Boolean(entrees.changement_nature);
  // No limit in the conversation: the field is omitted and the backend applies the CDC default (no business value here).
  const limiteCdcPct = toNum(entrees.limite_cdc_pct);
  const reference = toStr(entrees.reference);
  const objet = toStr(entrees.objet);

  return (
    <div dir="auto" className="mt-3 rounded-xl border border-dashed border-afi-blue/35 bg-afi-blue/[0.04] p-3">
      <p className="mb-2 text-xs text-muted-foreground">{t("assistant.a2ui.avenant_hint")}</p>
      <Button
        size="sm"
        variant="outline"
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          setErr(undefined);
          try {
            await docs.avenant({
              reference,
              objet,
              montant_initial: montantInitial,
              montant_nouveau: montantNouveau,
              changement_nature: changementNature,
              ...(limiteCdcPct !== null ? { limite_cdc_pct: limiteCdcPct } : {}),
            } as Omit<DemandeAvenant, "langue">);
          } catch (e) {
            setErr((e as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      >
        {busy ? <Loader2 className="animate-spin" /> : <FileSignature className="text-afi-blue" />} {t("assistant.a2ui.avenant_btn")}
      </Button>
      {err && <p className="mt-1.5 text-xs text-status-red">{err}</p>}
    </div>
  );
}

/* ------------------------------------------------------------------ 4. Pénalités de retard */
interface PenRes {
  penalites_calculees: number;
  plafond: number;
  penalites_retenues: number;
  plafonnees: boolean;
  plafond_pct: number;
}

/**
 * The request key is a string built from primitive values: the parent rebuilds `entrees` on every render (typing in
 * the field, a new message…), which must neither restart nor cancel the call. Only a real change of the inputs (or
 * unmounting) discards a pending answer. Absent fields are omitted: the backend applies its own defaults (cap of
 * Art. 171 included) — no business value lives here.
 */
function PenalitesCard({ entrees }: { entrees: Record<string, unknown> }) {
  const { t } = useTranslation();
  const [state, setState] = useState<{ key: string; data?: ResultatRegle; err?: string } | null>(null);

  const montantHt = toNum(entrees.montant_ht);
  const taux = toStr(entrees.taux)?.replace(/\s/g, "") ?? null;
  const joursRetard = toNum(entrees.jours_retard);
  const plafondPct = toNum(entrees.plafond_pct);
  const montantFinalHt = toNum(entrees.montant_final_ht);
  const montantPartieHt = toNum(entrees.montant_partie_ht);
  const valid = !!montantHt && montantHt > 0 && !!taux && joursRetard !== null && joursRetard >= 0;
  const key = valid ? JSON.stringify([montantHt, taux, Math.round(joursRetard!), plafondPct, montantFinalHt, montantPartieHt]) : null;

  useEffect(() => {
    if (!key) return;
    const [m, tx, j, pl, fin, part] = JSON.parse(key) as [number, string, number, number | null, number | null, number | null];
    const body = {
      montant_ht: m,
      taux: tx,
      jours_retard: j,
      ...(pl !== null ? { plafond_pct: pl } : {}),
      ...(fin !== null ? { montant_final_ht: fin } : {}),
      ...(part !== null ? { montant_partie_ht: part } : {}),
    } as CalculPenalites;
    let alive = true;
    api
      .penalites(body)
      .then((data) => alive && setState({ key, data }))
      .catch((e: Error) => alive && setState({ key, err: e.message }));
    return () => {
      alive = false;
    };
  }, [key]);

  if (!key) return null;
  const current = state?.key === key ? state : null;
  const loading = !current;
  const err = current?.err;
  const data = current?.data;

  const p = data?.resultat as PenRes | undefined;
  const max = p ? Math.max(p.penalites_calculees, p.plafond) || 1 : 1;

  return (
    <div dir="auto" className="mt-3 rounded-xl border border-black/10 bg-muted/30 p-3">
      <div className="mb-2 flex items-center gap-1.5 text-xs font-bold text-afi-navy">
        <Calculator className="size-3.5 text-afi-coral" /> {t("assistant.a2ui.pen_title")}
      </div>

      {loading && (
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          <Loader2 className="size-3.5 animate-spin" /> {t("assistant.a2ui.pen_loading")}
        </div>
      )}

      {err && <p className="text-xs text-status-red">{err}</p>}

      {p && (
        <div className="space-y-2.5">
          <div className="grid grid-cols-3 gap-2 text-xs">
            <div className="rounded-lg bg-card p-2 ring-1 ring-black/5">
              <div className="text-[11px] text-muted-foreground">{t("execution.calculees")}</div>
              <div className={cn("num font-semibold", p.plafonnees && "text-muted-foreground line-through decoration-status-red/60")}>
                {fmtDT(p.penalites_calculees)}
              </div>
            </div>
            <div className="rounded-lg bg-card p-2 ring-1 ring-black/5">
              <div className="text-[11px] text-muted-foreground">
                {t("execution.plafond")} ({fmtNumber(p.plafond_pct)} %)
              </div>
              <div className="num font-semibold text-status-orange">{fmtDT(p.plafond)}</div>
            </div>
            <div className="rounded-lg bg-card p-2 ring-1 ring-black/5">
              <div className="text-[11px] text-muted-foreground">{t("execution.retenues")}</div>
              <div className="num font-bold text-afi-navy">{fmtDT(p.penalites_retenues)}</div>
            </div>
          </div>

          <div className="relative h-2 overflow-hidden rounded-full bg-muted">
            <div
              className={cn(
                "absolute inset-y-0 start-0 rounded-full transition-all duration-500",
                p.plafonnees ? "bg-gradient-to-r from-status-orange to-status-red" : "bg-gradient-to-r from-afi-teal to-afi-navy",
              )}
              style={{ width: `${Math.min(100, (p.penalites_calculees / max) * 100)}%` }}
            />
            <div className="absolute inset-y-0 w-0.5 bg-afi-navy" style={{ insetInlineStart: `${Math.min(100, (p.plafond / max) * 100)}%` }} />
          </div>

          <div
            className={cn(
              "flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-semibold",
              p.plafonnees ? "bg-status-red/10 text-status-red" : "bg-status-green/10 text-status-green",
            )}
          >
            {p.plafonnees ? <ShieldAlert className="size-3.5 shrink-0" /> : <CheckCircle2 className="size-3.5 shrink-0" />}
            {t(p.plafonnees ? "execution.plafonnees" : "execution.non_plafonnees", { pct: fmtNumber(p.plafond_pct) })}
          </div>
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ 5. Simulateur Passation (seuils / commission) */
function SeuilsAction({ params, contrat }: { params: Record<string, unknown>; contrat: boolean }) {

  const montant = toNum(params.montant ?? params.montant_ttc); // montant_ttc: entrees of recommander_procedure
  const natureRaw = toStr(params.nature);
  const nature = natureRaw && NATURES.includes(natureRaw as Nature) ? (natureRaw as Nature) : null;
  if (!montant || montant <= 0 || !nature) return null;
  return <Seuils montant={montant} nature={nature} params={params} contrat={contrat} />;
}

function Seuils({ montant, nature, params, contrat }: { montant: number; nature: Nature; params: Record<string, unknown>; contrat: boolean }) {
  const { t } = useTranslation();
  const navigate = useNavigate();

  const procRaw = toStr(params.procedure_choisie ?? params.procedure);
  const procedure_choisie = procRaw && PROCS.includes(procRaw as Procedure) ? (procRaw as Procedure) : undefined;
  // Same bases as the chat's own rule call, so the simulator cannot contradict it (ttc null = unknown).
  const ttc = typeof params.ttc === "boolean" || params.ttc === null ? params.ttc : undefined;
  // A check on an existing contract (by reference) is run by the backend on the contract amount.
  const valeur_estimee = contrat ? false : typeof params.valeur_estimee === "boolean" ? params.valeur_estimee : undefined;
  const state = { montant, nature, procedure_choisie, ...(ttc !== undefined ? { ttc } : {}), ...(valeur_estimee !== undefined ? { valeur_estimee } : {}) };

  return (
    <div dir="auto" className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-black/10 bg-muted/30 px-3 py-2.5">
      <span className="text-xs text-muted-foreground">
        {t("assistant.a2ui.seuils_hint", { montant: fmtNumber(montant, montant % 1 ? 3 : 0), nature: t(`nature.${nature}`) })}
      </span>
      <Button
        size="sm"
        variant="outline"
        onClick={() => navigate("/pilot/passation", { state })}
      >
        <Scale className="text-afi-navy" /> {t("assistant.a2ui.seuils_btn")}
      </Button>
    </div>
  );
}

/* ------------------------------------------------------------------ 6. Références de marché détectées */
function ReferencesActions({ refs }: { refs: string[] }) {
  const { t } = useTranslation();
  const docs = useGenerateDocument();
  const [busyRef, setBusyRef] = useState<string | null>(null);
  const [err, setErr] = useState<string>();

  if (refs.length === 0) return null;

  return (
    <div dir="auto" className="mt-3 space-y-1.5">
      <div className="flex flex-wrap gap-1.5">
        {refs.map((ref) => (
          <div
            key={ref}
            className="inline-flex items-center overflow-hidden rounded-lg border border-black/10 bg-muted/40 text-xs shadow-2xs"
          >
            <Link
              to={`/pilot/marche?ref=${encodeURIComponent(ref)}`}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 font-semibold text-afi-navy transition-colors hover:bg-afi-navy/10"
            >
              <ExternalLink className="size-3 text-afi-teal" />
              <span>{t("assistant.a2ui.voir_fiche", { ref })}</span>
            </Link>
            <button
              type="button"
              disabled={busyRef === ref}
              title={t("assistant.a2ui.pv_title", { ref })}
              onClick={async () => {
                setBusyRef(ref);
                setErr(undefined);
                try {
                  await docs.pv({ reference: ref, membres: [] });
                } catch (e) {
                  setErr((e as Error).message);
                } finally {
                  setBusyRef(null);
                }
              }}
              className="inline-flex items-center gap-1 border-s border-black/10 px-2 py-1 font-semibold text-muted-foreground transition-colors hover:bg-afi-blue/10 hover:text-afi-blue disabled:opacity-50"
            >
              {busyRef === ref ? <Loader2 className="size-3 animate-spin" /> : <FileText className="size-3" />}
              <span>{t("assistant.a2ui.pv_btn")}</span>
            </button>
          </div>
        ))}
      </div>
      {err && <p className="text-xs text-status-red">{err}</p>}
    </div>
  );
}

/* ------------------------------------------------------------------ 7. Synthèse DG (projet à valider) */
function SyntheseAction() {
  const { t, i18n } = useTranslation();
  const docs = useGenerateDocument();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string>();
  return (
    <div className="mt-3">
      <Button
        size="sm"
        variant="outline"
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          setErr(undefined);
          try {
            await docs.synthese({ limite: 5, langue: docLang(i18n.language) });
          } catch (e) {
            setErr((e as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      >
        {busy ? <Loader2 className="animate-spin" /> : <FilePlus2 className="text-afi-teal" />} {t("top5.synthese_btn")}
      </Button>
      {err && <p className="mt-1.5 text-xs text-status-red">{err}</p>}
    </div>
  );
}

/** Verdict of the thresholds rule behind the answer, exactly as the backend sends it (ReponseChat.seuil). */
function SeuilVerdict({ seuil }: { seuil: NonNullable<ReponseChat["seuil"]> }) {
  const { t } = useTranslation();
  return (
    <div data-seuil className="mt-3 flex flex-wrap items-center gap-2 text-xs">
      <StatutSeuil resultat={{ statut: seuil.statut }} />
      <EtiquetteBadge etiquette={seuil.etiquette} />
      <ZoneCritiqueBadge resultat={seuil} />
      <span className="text-muted-foreground">
        {t("passation.recommandee")} : <b className="text-afi-navy">{t(`procedure.${seuil.procedure_requise}`)}</b>
      </span>
      {/* Backend wording, in the language of the answer (null when the commission is not that of the tranche) */}
      {seuil.commission_de_la_tranche_libelle && (
        <p data-commission dir="auto" className="w-full text-muted-foreground [unicode-bidi:plaintext]">
          {seuil.commission_de_la_tranche_libelle}
        </p>
      )}
    </div>
  );
}

/** Slots proposed by the scheduling rule (ReponseChat.planning, same object as POST /planifier), in compact form. */
function PlanningCreneaux({ planning }: { planning: NonNullable<ReponseChat["planning"]> }) {
  const { t } = useTranslation();
  return (
    <div data-planning-chat className="mt-3 w-[min(720px,68vw)] max-w-full space-y-2">
      <div className="grid items-start gap-2 md:grid-cols-3">
        {planning.creneaux.map((c) => (
          <CreneauCard key={c.rang} c={c} compact />
        ))}
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-[11px] font-bold text-tag-interne">{t("planning.proposes")}</span>
        <Button asChild size="sm" variant="outline">
          <Link to="/planning" state={{ planification: planning }}>
            <CalendarDays className="text-afi-teal" /> {t("planning.open")}
          </Link>
        </Button>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ Root A2UI */
export function ChatA2UI({ res }: { res: ReponseChat }) {
  const { t } = useTranslation();
  const params = res.parametres && typeof res.parametres === "object" ? res.parametres : {};
  const intention = res.intention ?? "";

  // Tool names and intents exactly as the backend emits them (agent.flux / intent_router.INTENTIONS).
  const outilAvenant = findOutil(res, "verifier_avenant");
  const outilPenalites = findOutil(res, "calculer_penalites");
  const outilSeuils = findOutil(res, "verifier_procedure") ?? findOutil(res, "recommander_procedure");

  const showRefus = intention === "non_substitution";
  const showPrep = intention === "preparer_marche";
  const showAvenant = Boolean(outilAvenant) || intention === "avenant";
  const showPenalites = Boolean(outilPenalites) || intention === "penalites";
  const showSeuils = intention === "seuil_procedure" || intention === "commission";

  const refs = useMemo(() => {
    const found = new Set<string>();
    const paramRef = toStr(params.reference);
    if (paramRef) found.add(paramRef);
    const text = typeof res.reponse === "string" ? res.reponse : "";
    for (const m of text.matchAll(REF_RE)) {
      found.add(m[0]);
      if (found.size >= 3) break;
    }
    return Array.from(found).slice(0, 3);
  }, [params.reference, res.reponse]);

  return (
    <>
      {res.graphique && (
        <ErrorBoundary>
          <Suspense fallback={<Skeleton className="mt-3 h-60 w-[min(640px,68vw)] max-w-full rounded-xl" />}>
            <ChatChart graphique={res.graphique} />
          </Suspense>
        </ErrorBoundary>
      )}
      {res.action_proposee && <ActionCard key={res.action_proposee.id} proposition={res.action_proposee} />}
      {res.planning && <PlanningCreneaux planning={res.planning} />}
      {showRefus && <LockedActions className="mt-3" />}
      {showPrep && <PreparationAction p={params} />}
      {intention === "synthese_dg" && <SyntheseAction />}
      {intention === "analyse_document" && (
        <Button asChild size="sm" variant="outline" className="mt-3">
          <Link to="/pilot/documents">
            <FileSearch className="text-afi-teal" /> {t("docs.open_page")}
          </Link>
        </Button>
      )}
      {showAvenant && <AvenantAction entrees={{ ...params, ...(outilAvenant ?? {}) }} />}
      {showPenalites && <PenalitesCard entrees={{ ...params, ...(outilPenalites ?? {}) }} />}
      {res.seuil && <SeuilVerdict seuil={res.seuil} />}
      {showSeuils && <SeuilsAction params={{ ...(outilSeuils ?? {}), ...params }} contrat={Boolean(findOutil(res, "verifier_procedure")?.reference)} />}
      {/* no button for the references quoted in examples (greeting, refusal, clarification) */}
      {refs.length > 0 && !["salutation", "refus_securite", "precision", "hors_perimetre"].includes(intention) && <ReferencesActions refs={refs} />}
    </>
  );
}
