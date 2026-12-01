import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useLocation } from "react-router";
import { AnimatePresence, motion } from "motion/react";
import { AlertTriangle, BookOpenText, Calculator, CheckCircle2, FilePlus2, FileSignature, Loader2, ShieldAlert, TimerReset } from "lucide-react";
import { api, type CalculPenalites, type DemandeAvenant, type ResultatRegle, type Variation } from "@/api/client";
import { useMutation } from "@/hooks/useAsync";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";
import { Tabs } from "@/components/ui/tabs";
import { Disclosure } from "@/components/ui/disclosure";
import { CountUp, EASE } from "@/components/motion";
import { AutoText, EtiquetteBadge } from "../components/badges";
import { ErrorBox, Field, PageHeader } from "../components/common";
import { RegleDetails } from "../components/RegleDetails";
import { asText, MentionText } from "../components/MentionText";
import { LockedActions } from "../components/LockedActions";
import { num as pnum, str as pstr, useScenario } from "../scenario";
import { useGenerateDocument } from "../documents";
import { AskAssistantButton, plain } from "../ask";
import { fmtDT, fmtNumber, fmtPct } from "@/lib/format";
import { cn } from "@/lib/utils";

const num = (s: string) => Number(String(s).replace(/\s/g, "").replace(",", "."));
const TAUX = ["1/400", "1/600", "1/1000"];

/** Pre-fill sent by a contract sheet (`location.state`); scenarios use `state.scenario` and are not concerned. */
type DepuisMarche = { tab?: "penalites" | "avenant"; montant_ht?: number; montant_initial?: number; reference?: string | null; objet?: string | null };
const useDepuisMarche = () => (useLocation().state ?? {}) as DepuisMarche;

/** Two-column workspace: form on the inline start, live result on the inline end. */
function Workspace({ form, result }: { form: React.ReactNode; result: React.ReactNode }) {
  return (
    <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,360px)_minmax(0,1fr)]">
      <div className="rounded-2xl bg-card p-5 shadow-[0_1px_2px_rgba(15,35,56,0.04),0_10px_30px_-18px_rgba(23,89,139,0.25)] lg:sticky lg:top-[calc(var(--hdr)+1.25rem)]">{form}</div>
      <div className="min-w-0">{result}</div>
    </div>
  );
}

function EmptyResult() {
  const { t } = useTranslation();
  return <div className="grid min-h-64 place-items-center rounded-2xl bg-muted/40 text-sm text-muted-foreground">{t("execution.result_empty")}</div>;
}

/* ------------------------------------------------------------------ Pénalités */
interface PenRes {
  penalites_calculees: number;
  plafond: number;
  penalites_retenues: number;
  plafonnees: boolean;
  plafond_pct: number;
  fondements: { texte: unknown; etiquette: string; contenu: unknown }[];
  rappels: unknown[];
}

function PenalitesResult({ r }: { r: ResultatRegle }) {
  const { t } = useTranslation();
  const p = r.resultat as unknown as PenRes;
  // The gauge only visualises the two API values (calculated vs cap).
  const max = Math.max(p.penalites_calculees, p.plafond) || 1;
  return (
    <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4, ease: EASE }} className="space-y-5">
      <div className="rounded-2xl bg-card p-6 shadow-[0_1px_2px_rgba(15,35,56,0.04),0_10px_30px_-18px_rgba(23,89,139,0.25)]">
        <div className="text-xs font-semibold text-muted-foreground">{t("execution.retenues")}</div>
        <div className="num mt-1 text-4xl font-bold tracking-tight text-afi-navy">
          <CountUp value={p.penalites_retenues} format={(n) => fmtDT(n)} />
        </div>

        <div className="mt-5 grid grid-cols-2 gap-4 text-sm">
          <div>
            <div className="text-xs text-muted-foreground">{t("execution.calculees")}</div>
            <div className={cn("num font-semibold", p.plafonnees && "text-muted-foreground line-through decoration-status-red/60")}>{fmtDT(p.penalites_calculees)}</div>
          </div>
          <div>
            <div className="text-xs text-muted-foreground">
              {t("execution.plafond")} ({fmtNumber(p.plafond_pct)} %)
            </div>
            <div className="num font-semibold text-status-orange">{fmtDT(p.plafond)}</div>
          </div>
        </div>

        <div className="relative mt-4 h-2.5 overflow-hidden rounded-full bg-muted">
          <motion.div
            className={cn("absolute inset-y-0 start-0 rounded-full", p.plafonnees ? "bg-gradient-to-r from-status-orange to-status-red" : "bg-gradient-to-r from-afi-teal to-afi-navy")}
            initial={{ width: 0 }}
            animate={{ width: `${(p.penalites_calculees / max) * 100}%` }}
            transition={{ duration: 0.9, ease: EASE }}
          />
          <div className="absolute inset-y-0 w-0.5 bg-afi-navy" style={{ insetInlineStart: `${(p.plafond / max) * 100}%` }} />
        </div>

        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.5 }}
          className={cn("mt-4 flex items-center gap-2 rounded-xl px-3 py-2.5 text-sm font-bold", p.plafonnees ? "bg-status-red/10 text-status-red" : "bg-status-green/10 text-status-green")}
        >
          {p.plafonnees ? <ShieldAlert className="size-4" /> : <CheckCircle2 className="size-4" />}
          {t(p.plafonnees ? "execution.plafonnees" : "execution.non_plafonnees", { pct: fmtNumber(p.plafond_pct) })}
        </motion.div>
      </div>

      <Disclosure title={t("execution.fondements_sources")} icon={BookOpenText}>
        <div className="space-y-5">
          <RegleDetails regle={r} />
          <div>
            <div className="mb-2 text-xs font-bold text-afi-navy">{t("execution.fondements")}</div>
            <ul className="space-y-2.5">
              {p.fondements.map((f, i) => (
                <li key={i} className="text-xs">
                  <div className="mb-0.5 flex flex-wrap items-center gap-2">
                    <AutoText className="font-semibold">{asText(f.texte)}</AutoText>
                    <EtiquetteBadge etiquette={f.etiquette} />
                  </div>
                  <AutoText as="p" className="text-muted-foreground">
                    {asText(f.contenu)}
                  </AutoText>
                </li>
              ))}
            </ul>
          </div>
          <div>
            <div className="mb-2 text-xs font-bold text-afi-navy">{t("execution.rappels")}</div>
            <ul className="list-disc space-y-1 ps-5 text-xs text-muted-foreground">
              {p.rappels.map((x, i) => (
                <li key={i}>
                  <MentionText item={x} />
                </li>
              ))}
            </ul>
          </div>
        </div>
      </Disclosure>
    </motion.div>
  );
}

function Penalites() {
  const { t } = useTranslation();
  const depuis = useDepuisMarche();
  const [montant, setMontant] = useState(() => String(depuis.montant_ht ?? ""));
  const [taux, setTaux] = useState("");
  const [custom, setCustom] = useState("");
  const [jours, setJours] = useState("");
  const [final, setFinal] = useState("");
  const [plafond, setPlafond] = useState("");
  const pen = useMutation(api.penalites);

  const tauxEffectif = taux === "autre" ? custom : taux;
  const ready = !!montant && !!tauxEffectif && jours !== "";
  const run = (v = { montant, taux: tauxEffectif, jours, final, plafond }) => {
    if (!v.montant || !v.taux || v.jours === "") return;
    // Empty cap = the backend applies its own rule (Art. 171): no business default lives in the front.
    const body = {
      montant_ht: num(v.montant),
      taux: v.taux.replace(/\s/g, ""),
      jours_retard: Math.round(num(v.jours)),
      montant_final_ht: v.final ? num(v.final) : null,
      ...(v.plafond ? { plafond_pct: num(v.plafond) } : {}),
    } as CalculPenalites;
    return pen.run(body);
  };

  useScenario("penalites", (p) => {
    const v = { montant: String(pnum(p, "montant_ht") ?? ""), taux: pstr(p, "taux") ?? "", jours: String(pnum(p, "jours_retard") ?? ""), final: "", plafond: "" };
    setMontant(v.montant);
    setTaux(TAUX.includes(v.taux) ? v.taux : "autre");
    if (!TAUX.includes(v.taux)) setCustom(v.taux);
    setJours(v.jours);
    setFinal("");
    setPlafond(v.plafond);
    run(v);
  });

  return (
    <Workspace
      form={
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            run();
          }}
        >
          <div>
            <h3 className="flex items-center gap-2 font-bold text-afi-navy">
              <TimerReset className="size-4 text-afi-coral" /> {t("execution.pen_title")}
            </h3>
            <p className="mt-0.5 text-xs text-muted-foreground">{t("execution.pen_sub")}</p>
          </div>
          <Field label={t("execution.montant_ht")}>
            <Input dir="ltr" inputMode="decimal" className="num" value={montant} onChange={(e) => setMontant(e.target.value)} />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label={t("execution.taux")}>
              <Select value={taux} onChange={(e) => setTaux(e.target.value)}>
                <option value="" disabled>
                  —
                </option>
                {TAUX.map((x) => (
                  <option key={x} value={x}>
                    {x}
                  </option>
                ))}
                <option value="autre">{t("execution.taux_custom")}</option>
              </Select>
            </Field>
            <Field label={t("execution.jours")}>
              <Input dir="ltr" inputMode="numeric" className="num" value={jours} onChange={(e) => setJours(e.target.value)} />
            </Field>
          </div>
          {taux === "autre" && <Input dir="ltr" placeholder="1/500" value={custom} onChange={(e) => setCustom(e.target.value)} />}
          <Disclosure title={`${t("execution.montant_final")} · ${t("execution.plafond_pct")}`} size="sm">
            <div className="space-y-3">
              <Field label={t("execution.montant_final")} hint={t("common.optional")}>
                <Input dir="ltr" inputMode="decimal" className="num" value={final} onChange={(e) => setFinal(e.target.value)} />
              </Field>
              <Field label={t("execution.plafond_pct")}>
                <Input dir="ltr" inputMode="decimal" className="num" value={plafond} placeholder={t("execution.backend_default")} onChange={(e) => setPlafond(e.target.value)} />
              </Field>
            </div>
          </Disclosure>
          <Button type="submit" variant="brand" className="w-full" disabled={pen.loading || !ready}>
            {pen.loading ? <Loader2 className="animate-spin" /> : <Calculator />} {t("execution.compute")}
          </Button>
        </form>
      }
      result={
        <>
          {pen.error && <ErrorBox error={pen.error} className="mb-4" />}
          <AnimatePresence mode="wait">{pen.data ? <PenalitesResult key={pen.data.formule} r={pen.data} /> : <EmptyResult />}</AnimatePresence>
          {pen.data && (
            <AskAssistantButton
              className="mt-4 w-full sm:w-auto"
              label={t("execution.ask_pen_btn")}
              question={t("execution.ask_pen_q", { montant: plain(montant), taux: tauxEffectif, jours: plain(jours) })}
            />
          )}
        </>
      }
    />
  );
}

/* ------------------------------------------------------------------ Avenants */
function Avenant() {
  const { t, i18n } = useTranslation();
  const depuis = useDepuisMarche();
  const [initial, setInitial] = useState(() => String(depuis.montant_initial ?? ""));
  const [nouveau, setNouveau] = useState("");
  const [nature, setNature] = useState(false);
  const [limite, setLimite] = useState("");
  const av = useMutation(api.avenant);
  const docs = useGenerateDocument();
  const [docBusy, setDocBusy] = useState(false);
  const [docError, setDocError] = useState<Error>();

  const avBody = (v = { initial, nouveau, nature, limite }) =>
    // Empty limit = the backend applies the CDC default: no business default lives in the front.
    ({ montant_initial: num(v.initial), montant_nouveau: num(v.nouveau), changement_nature: v.nature, ...(v.limite ? { limite_cdc_pct: num(v.limite) } : {}) });
  const run = (v = { initial, nouveau, nature, limite }) => {
    if (!v.initial || !v.nouveau) return;
    return av.run(avBody(v) as Variation);
  };

  useScenario("avenant", (p) => {
    const v = { initial: String(pnum(p, "montant_initial") ?? ""), nouveau: String(pnum(p, "montant_nouveau") ?? ""), nature: false, limite: "" };
    setInitial(v.initial);
    setNouveau(v.nouveau);
    setNature(false);
    setLimite(v.limite);
    run(v);
  });

  // `actions_messages` = the next steps worded by the backend in each language (`actions` is French only).
  const r = av.data?.resultat as
    | { statut: string; variation_pct: number; avis_prealable_requis: boolean; actions: unknown[]; actions_messages?: Record<string, string[]> }
    | undefined;

  return (
    <Workspace
      form={
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            run();
          }}
        >
          <div>
            <h3 className="flex items-center gap-2 font-bold text-afi-navy">
              <FileSignature className="size-4 text-afi-teal" /> {t("execution.av_title")}
            </h3>
            <p className="mt-0.5 text-xs text-muted-foreground">{t("execution.av_sub")}</p>
          </div>
          <Field label={t("execution.montant_initial")}>
            <Input dir="ltr" inputMode="decimal" className="num" value={initial} onChange={(e) => setInitial(e.target.value)} />
          </Field>
          <Field label={t("execution.montant_nouveau")}>
            <Input dir="ltr" inputMode="decimal" className="num" value={nouveau} onChange={(e) => setNouveau(e.target.value)} />
          </Field>
          <Disclosure title={`${t("execution.limite")} · ${t("execution.changement_nature")}`} size="sm">
            <div className="space-y-3">
              <Field label={t("execution.limite")}>
                <Input dir="ltr" inputMode="decimal" className="num" value={limite} placeholder={t("execution.backend_default")} onChange={(e) => setLimite(e.target.value)} />
              </Field>
              <label className="flex items-center gap-2 text-xs font-semibold">
                <input type="checkbox" className="size-4 accent-[var(--afi-navy)]" checked={nature} onChange={(e) => setNature(e.target.checked)} />
                {t("execution.changement_nature")}
              </label>
            </div>
          </Disclosure>
          <Button type="submit" variant="brand" className="w-full" disabled={av.loading || !initial || !nouveau}>
            {av.loading ? <Loader2 className="animate-spin" /> : <Calculator />} {t("execution.compute")}
          </Button>
        </form>
      }
      result={
        <>
          {av.error && <ErrorBox error={av.error} className="mb-4" />}
          <AnimatePresence mode="wait">
            {av.data && r ? (
              <motion.div key={av.data.formule} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.4, ease: EASE }} className="space-y-5">
                <div className="rounded-2xl bg-card p-6 shadow-[0_1px_2px_rgba(15,35,56,0.04),0_10px_30px_-18px_rgba(23,89,139,0.25)]">
                  <div className="flex flex-wrap items-end justify-between gap-3">
                    <div>
                      <div className="text-xs font-semibold text-muted-foreground">{t("execution.variation")}</div>
                      <div className={cn("num text-4xl font-bold tracking-tight", r.avis_prealable_requis ? "text-status-red" : "text-status-green")}>
                        <CountUp value={r.variation_pct} format={(n) => fmtPct(n, 2, true)} />
                      </div>
                    </div>
                    <span className={cn("rounded-full px-3 py-1 text-xs font-bold", r.avis_prealable_requis ? "bg-status-red/10 text-status-red" : "bg-status-green/10 text-status-green")}>
                      {t(`execution.av_statut.${r.statut}`, r.statut)}
                    </span>
                  </div>

                  {r.avis_prealable_requis && (
                    <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.2 }} className="mt-5 rounded-xl bg-status-red/[0.06] p-4">
                      <div className="flex items-start gap-3">
                        <AlertTriangle className="mt-0.5 size-5 shrink-0 text-status-red" />
                        <div className="space-y-3">
                          <p className="text-sm font-semibold text-status-red">{t("execution.av_alert")}</p>
                          <Button
                            variant="destructive"
                            disabled={docBusy}
                            onClick={async () => {
                              setDocBusy(true);
                              setDocError(undefined);
                              try {
                                await docs.avenant(avBody() as Omit<DemandeAvenant, "langue">);
                              } catch (e) {
                                setDocError(e as Error);
                              } finally {
                                setDocBusy(false);
                              }
                            }}
                          >
                            {docBusy ? <Loader2 className="animate-spin" /> : <FilePlus2 />} {t("execution.generate")}
                          </Button>
                          {docError && <p className="text-xs text-status-red">{docError.message}</p>}
                        </div>
                      </div>
                    </motion.div>
                  )}

                  <div className="mt-5">
                    <div className="mb-2 text-xs font-bold text-afi-navy">{t("execution.actions")}</div>
                    <ol className="space-y-2">
                      {(r.actions_messages?.[i18n.language] ?? r.actions).map((a, i) => (
                        <li key={i} className="flex gap-2.5 text-xs leading-relaxed">
                          <span className="num grid size-5 shrink-0 place-items-center rounded-full bg-afi-navy text-[10px] font-bold text-white">{i + 1}</span>
                          <MentionText item={a} />
                        </li>
                      ))}
                    </ol>
                  </div>
                </div>

                <Disclosure title={t("execution.fondements_sources")} icon={BookOpenText}>
                  <RegleDetails regle={av.data} />
                </Disclosure>
                <AskAssistantButton
                  className="w-full sm:w-auto"
                  label={t("execution.ask_av_btn")}
                  question={t("execution.ask_av_q", {
                    initial: plain(initial),
                    nouveau: plain(nouveau),
                    variation: fmtPct(r.variation_pct, 2, true),
                    statut: t(`execution.av_statut.${r.statut}`, r.statut),
                  })}
                />
              </motion.div>
            ) : (
              <EmptyResult />
            )}
          </AnimatePresence>
        </>
      }
    />
  );
}

type Tab = "pen" | "av";

export default function Execution() {
  const { t } = useTranslation();
  const depuis = useDepuisMarche();
  const [tab, setTab] = useState<Tab>(depuis.tab === "avenant" ? "av" : "pen");
  // Scenarios switch to the right tab; the form inside (always mounted) fills itself in.
  useScenario("penalites", () => setTab("pen"), "execution-tab-pen");
  useScenario("avenant", () => setTab("av"), "execution-tab-av");

  return (
    <div className="space-y-6 pb-20">
      <PageHeader title={t("execution.title")} subtitle={t("execution.subtitle")} />
      {depuis.tab && (
        <div className="rounded-xl bg-status-orange/[0.07] p-3 text-xs ring-1 ring-status-orange/20">
          <div className="flex flex-wrap items-baseline gap-2">
            <span className="num font-mono font-bold text-afi-navy">{depuis.reference}</span>
            <AutoText className="font-semibold">{depuis.objet}</AutoText>
          </div>
          <p className="mt-1 text-muted-foreground">{t("execution.depuis_marche")}</p>
        </div>
      )}
      <Tabs<Tab>
        value={tab}
        onChange={setTab}
        items={[
          { value: "pen", label: t("execution.tab_pen"), icon: TimerReset },
          { value: "av", label: t("execution.tab_av"), icon: FileSignature },
        ]}
      />
      <div hidden={tab !== "pen"}>
        <Penalites />
      </div>
      <div hidden={tab !== "av"}>
        <Avenant />
      </div>
      <LockedActions />
    </div>
  );
}
