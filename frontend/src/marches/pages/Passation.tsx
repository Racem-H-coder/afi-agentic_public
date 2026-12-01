import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useLocation } from "react-router";
import { AnimatePresence, motion } from "motion/react";
import { ZoneCritiqueBadge } from "../components/ZoneCritiqueBadge";
import { AlertOctagon, AlertTriangle, ArrowRight, BadgeCheck, BookOpenText, CircleHelp, ClipboardList, FilePlus2, Landmark, Loader2, Lock, Scale, Search, Users } from "lucide-react";
import { api, type Message, type Nature, type Procedure, type SimulationSeuilReponse } from "@/api/client";
import { useLocalized } from "@/lib/localized";
import { useMutation } from "@/hooks/useAsync";
import { Button } from "@/components/ui/button";
import { Input, Select, Textarea } from "@/components/ui/input";
import { Disclosure } from "@/components/ui/disclosure";
import { Tabs } from "@/components/ui/tabs";
import { EASE } from "@/components/motion";
import { ArticleButton } from "../components/ArticleDialog";
import { AutoText, EtiquetteBadge } from "../components/badges";
import { ErrorBox, Field, PageHeader } from "../components/common";
import { RegleDetails } from "../components/RegleDetails";
import { asText, MentionText } from "../components/MentionText";
import { num as pnum, str, useScenario } from "../scenario";
import { useGenerateDocument } from "../documents";
import { AskAssistantButton, plain } from "../ask";
import { isRtl } from "@/i18n";
import { keepDigitGroups } from "@/lib/format";
import { cn } from "@/lib/utils";

const NATURES: Nature[] = ["travaux", "tic", "fournitures_services", "etudes"];
const PROCS: Procedure[] = ["consultation", "simplifiee", "appel_offres"];

/** Shape of `organes.resultat.organes` — the API types `resultat` as unknown (free dict). */
type Organe = { role: string; denomination: string; denomination_ar?: string; article?: string; etiquette?: string; details?: string };
type Base = "estimee" | "contrat";
type Taxe = "ttc" | "ht" | "inconnu";
const TTC_VALUE: Record<Taxe, boolean | null> = { ttc: true, ht: false, inconnu: null };

/** Small segmented control for the two regulatory switches. */
function Seg<T extends string>({ value, options, onChange }: { value: T; options: { v: T; label: string }[]; onChange: (v: T) => void }) {
  return (
    <div className="flex gap-1 rounded-lg bg-muted/70 p-1">
      {options.map((o) => (
        <button
          key={o.v}
          type="button"
          onClick={() => onChange(o.v)}
          className={cn("flex-1 rounded-md px-2 py-1.5 text-xs font-semibold transition-colors", value === o.v ? "bg-white text-afi-navy shadow-sm" : "text-muted-foreground hover:text-afi-navy")}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

type Statut = "conforme" | "non_recommande" | "anomalie" | "a_verifier" | "nature_a_confirmer";
const STATUT_UI: Record<Statut, { icon: typeof BadgeCheck; text: string; bg: string }> = {
  conforme: { icon: BadgeCheck, text: "text-status-green", bg: "bg-status-green/[0.07] ring-status-green/20" },
  non_recommande: { icon: AlertTriangle, text: "text-status-orange", bg: "bg-status-orange/[0.07] ring-status-orange/20" },
  anomalie: { icon: AlertOctagon, text: "text-status-red", bg: "bg-status-red/[0.06] ring-status-red/20" },
  a_verifier: { icon: CircleHelp, text: "text-status-orange", bg: "bg-status-orange/[0.07] ring-status-orange/20" },
  nature_a_confirmer: { icon: CircleHelp, text: "text-status-orange", bg: "bg-status-orange/[0.07] ring-status-orange/20" },
};

type Verif = { statut: Statut; message: string; reserves: unknown[]; mentions: { etiquette?: string }[] };
type Reco = { procedure: Procedure; libelle: string };

/** 1. Verdict + required procedure, readable in 3 seconds. */
function Verdict({ r }: { r: SimulationSeuilReponse }) {
  const { t, i18n } = useTranslation();
  const loc = useLocalized();
  const v = r.verification?.resultat as Verif | undefined;
  const reco = r.recommandation?.resultat as Reco | undefined;
  const nonRecommande = v?.statut === "non_recommande";
  const ui = v ? (STATUT_UI[v.statut] ?? STATUT_UI.a_verifier) : null;
  const Icon = ui?.icon ?? BadgeCheck;
  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.98 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.4, ease: EASE }}
      className={cn("rounded-2xl p-6 ring-1", ui ? ui.bg : "bg-card ring-black/5")}
    >
      {v && ui && (
        <div className="flex items-center gap-3">
          <motion.span initial={{ rotate: -20, scale: 0.6 }} animate={{ rotate: 0, scale: 1 }} transition={{ type: "spring", stiffness: 300, damping: 14 }}>
            <Icon className={cn("size-9", ui.text)} />
          </motion.span>
          <div>
            <div className="text-[11px] font-bold uppercase tracking-wider text-muted-foreground">{t("passation.verdict")}</div>
            <div className={cn("text-2xl font-bold", ui.text)}>{t(`passation.statut.${v.statut}`)}</div>
            {nonRecommande && <EtiquetteBadge etiquette={v.mentions[0]?.etiquette} className="mt-1" />}
          </div>
        </div>
      )}
      <ZoneCritiqueBadge resultat={(r.verification ?? r.recommandation)?.resultat} className="mt-3" />
      {v && (
        <AutoText as="p" className="mt-3 whitespace-pre-line text-sm leading-relaxed text-foreground">
          {loc(r.verification?.message, asText(v.message))}
        </AutoText>
      )}

      {/* Backend wording (null when the commission is not that of the tranche); the same label in the other
          languages keeps it right if the interface language changes after the computation. */}
      {r.commission_de_la_tranche_libelle && (
        <p data-commission dir="auto" className="mt-3 flex items-start gap-2 text-xs font-semibold text-afi-navy [unicode-bidi:plaintext]">
          <Users className="mt-0.5 size-3.5 shrink-0" />
          {r.commission_de_la_tranche_libelles?.[i18n.language] ?? r.commission_de_la_tranche_libelle}
        </p>
      )}

      {reco && (
        <div className={cn("flex flex-wrap items-center gap-x-3 gap-y-1", v && "mt-5 border-t border-black/5 pt-4")}>
          <span className="text-xs font-semibold text-muted-foreground">{t("passation.recommandee")}</span>
          <ArrowRight className="size-3.5 text-muted-foreground rtl:-scale-x-100" />
          <span className="text-base font-bold text-afi-navy">{t(`procedure.${reco.procedure}`)}</span>
          {/* Backend wording of the range of this procedure, in the four languages. */}
          {r.tranche && (
            <span data-tranche className="num text-xs text-muted-foreground">
              (<bdi>{keepDigitGroups(r.tranche.libelles[i18n.language] ?? r.tranche.libelle)}</bdi>)
            </span>
          )}
        </div>
      )}

      {v && v.reserves?.length > 0 && (
        <ul className="mt-3 list-disc space-y-1 ps-5 text-xs text-foreground">
          {v.reserves.map((x, i) => (
            <li key={i}>
              <MentionText item={x} />
            </li>
          ))}
        </ul>
      )}
      {v && !nonRecommande && v.mentions?.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {v.mentions.map((x, i) => (
            <span key={i} className="rounded-full bg-background/70 px-2.5 py-0.5 text-[11px] text-muted-foreground">
              <MentionText item={x} />
            </span>
          ))}
        </div>
      )}
    </motion.div>
  );
}

/** 2. Competent bodies, as a light list (details folded). */
function Organes({ organes, requise }: { organes: Organe[]; requise?: Procedure }) {
  const { t, i18n } = useTranslation();
  const ar = isRtl(i18n.language);
  return (
    <div className="rounded-2xl bg-card p-5 shadow-[0_1px_2px_rgba(15,35,56,0.04),0_10px_30px_-18px_rgba(23,89,139,0.25)]">
      <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-afi-navy">
        <Users className="size-4" /> {t("passation.organes")}
      </h3>
      {requise && (
        <p className="mb-3 flex items-start gap-2 rounded-lg bg-status-orange/[0.08] px-3 py-2 text-xs font-semibold text-status-orange">
          <CircleHelp className="mt-0.5 size-3.5 shrink-0" />
          {t("passation.pour_requise", { procedure: t(`procedure.${requise}`) })}
        </p>
      )}
      <ul className="divide-y divide-black/5">
        {organes.map((o, i) => (
          <motion.li
            key={i}
            initial={{ opacity: 0, x: ar ? -10 : 10 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ duration: 0.3, delay: 0.1 + i * 0.06, ease: EASE }}
            className="py-3 first:pt-0 last:pb-0"
          >
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0">
                <AutoText as="div" className="text-sm font-semibold">
                  {ar && o.denomination_ar ? o.denomination_ar : o.denomination}
                </AutoText>
                <AutoText as="div" className="text-xs text-muted-foreground">
                  {o.role}
                </AutoText>
              </div>
              <div className="flex items-center gap-2">
                {o.article && <ArticleButton numero={o.article} className="text-xs font-semibold" />}
                <EtiquetteBadge etiquette={o.etiquette} />
              </div>
            </div>
            {o.details && (
              <Disclosure title={t("common.details")} size="sm" className="mt-2 bg-muted/30">
                <AutoText as="p" className="text-xs leading-relaxed text-muted-foreground">
                  {o.details}
                </AutoText>
                {/* The French name stays out of the Arabic interface; the Arabic one is a reference in French. */}
                {!ar && o.denomination_ar && (
                  <AutoText as="p" className="mt-2 text-xs text-muted-foreground">
                    {o.denomination_ar}
                  </AutoText>
                )}
              </Disclosure>
            )}
          </motion.li>
        ))}
      </ul>
    </div>
  );
}

function Seuils() {
  const { t, i18n } = useTranslation();
  const loc = useLocalized();
  const location = useLocation();
  const [nature, setNature] = useState<Nature | "">("travaux");
  const [objet, setObjet] = useState("");
  const [montant, setMontant] = useState("");
  const [procedure, setProcedure] = useState<Procedure | "">("");
  const [base, setBase] = useState<Base>("estimee");
  const [taxe, setTaxe] = useState<Taxe>("ttc");
  const sim = useMutation(api.simulerSeuil);
  /** Last input sent: roles, details and reserves come in one language, so a language change asks again. */
  const sent = useRef<Parameters<typeof api.simulerSeuil>[0]>(undefined);
  useEffect(() => {
    if (sent.current) sim.run(sent.current);
  }, [i18n.language, sim.run]);
  const appliedStateKey = useRef<string | null>(null);

  type Form = { nature: Nature | ""; montant: string; procedure: Procedure | ""; objet: string; base: Base; taxe: Taxe };
  const run = (p?: Form) => {
    const v = p ?? { nature, montant, procedure, objet, base, taxe };
    const m = Number(String(v.montant).replace(/\s/g, "").replace(",", "."));
    if (!m || m <= 0) return;
    sim.run((sent.current = {
      montant: m,
      nature: v.nature || null,
      // The free-text object is only sent when the nature is unknown.
      objet: v.nature ? null : v.objet || null,
      procedure_choisie: v.procedure || null,
      valeur_estimee: v.base === "estimee",
      ttc: TTC_VALUE[v.taxe],
    }));
  };

  useEffect(() => {
    const st = location.state as { montant?: number; nature?: string; procedure_choisie?: string; ttc?: boolean | null; valeur_estimee?: boolean } | null;
    if (!st || typeof st.montant !== "number" || st.montant <= 0) return;
    if (appliedStateKey.current === location.key) return;
    appliedStateKey.current = location.key;
    const nat = st.nature && NATURES.includes(st.nature as Nature) ? (st.nature as Nature) : "travaux";
    const proc = st.procedure_choisie && PROCS.includes(st.procedure_choisie as Procedure) ? (st.procedure_choisie as Procedure) : "";
    const v: Form = {
      nature: nat,
      montant: String(st.montant),
      procedure: proc,
      objet: "",
      base: st.valeur_estimee === false ? "contrat" : "estimee",
      taxe: st.ttc === false ? "ht" : st.ttc === null ? "inconnu" : "ttc",
    };
    setNature(v.nature);
    setMontant(v.montant);
    setProcedure(v.procedure);
    setObjet("");
    setBase(v.base);
    setTaxe(v.taxe);
    run(v);
  }, [location.key, location.state]);

  useScenario("seuil", (p) => {
    const n = str(p, "nature");
    const pr = str(p, "procedure_choisie");
    const v: Form = {
      nature: n && NATURES.includes(n as Nature) ? (n as Nature) : "",
      montant: typeof p.montant === "number" ? String(p.montant) : "",
      procedure: pr && PROCS.includes(pr as Procedure) ? (pr as Procedure) : "",
      objet: "",
      base: p.valeur_estimee === false ? "contrat" : "estimee",
      taxe: !("ttc" in p) || p.ttc === true ? "ttc" : p.ttc === false ? "ht" : "inconnu",
    };
    setNature(v.nature);
    setMontant(v.montant);
    setProcedure(v.procedure);
    setObjet("");
    setBase(v.base);
    setTaxe(v.taxe);
    run(v);
  });

  const r = sim.data;
  const organes = (r?.organes?.resultat as { organes?: Organe[] } | undefined)?.organes ?? [];
  const cls = r?.classification.resultat as
    | { libelle?: string; libelles?: unknown; confiance?: string; methode?: string; confiances?: Message; methodes?: Message }
    | undefined;

  return (
    <div>
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,360px)_minmax(0,1fr)]">
        <div className="rounded-2xl bg-card p-5 shadow-[0_1px_2px_rgba(15,35,56,0.04),0_10px_30px_-18px_rgba(23,89,139,0.25)] lg:sticky lg:top-[calc(var(--hdr)+1.25rem)]">
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              run();
            }}
          >
            <h3 className="flex items-center gap-2 font-bold text-afi-navy">
              <Landmark className="size-4" /> {t("passation.title")}
            </h3>
            <Field label={t("passation.nature")}>
              <Select value={nature} onChange={(e) => setNature(e.target.value as Nature | "")}>
                {NATURES.map((n) => (
                  <option key={n} value={n}>
                    {t(`nature.${n}`)}
                  </option>
                ))}
                <option value="">— ? —</option>
              </Select>
            </Field>
            <AnimatePresence initial={false}>
              {!nature && (
                <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
                  <Field label={t("passation.objet")}>
                    <Textarea dir="auto" rows={3} value={objet} placeholder={t("passation.objet_ph")} onChange={(e) => setObjet(e.target.value)} />
                  </Field>
                </motion.div>
              )}
            </AnimatePresence>
            <Field label={t("passation.montant")}>
              <Input dir="ltr" inputMode="decimal" className="num text-start text-base font-semibold" value={montant} onChange={(e) => setMontant(e.target.value)} />
            </Field>
            <Field label={t("passation.base")}>
              <Seg<Base>
                value={base}
                onChange={setBase}
                options={[
                  { v: "estimee", label: t("passation.base_estimee") },
                  { v: "contrat", label: t("passation.base_contrat") },
                ]}
              />
            </Field>
            <Field label={t("passation.taxe")}>
              <Seg<Taxe>
                value={taxe}
                onChange={setTaxe}
                options={[
                  { v: "ttc", label: t("passation.ttc") },
                  { v: "ht", label: t("passation.ht") },
                  { v: "inconnu", label: t("passation.inconnu") },
                ]}
              />
            </Field>
            <Field label={t("passation.procedure")}>
              <Select value={procedure} onChange={(e) => setProcedure(e.target.value as Procedure | "")}>
                {PROCS.map((p) => (
                  <option key={p} value={p}>
                    {t(`procedure.${p}`)}
                  </option>
                ))}
                <option value="">{t("procedure.none")}</option>
              </Select>
            </Field>
            <Button type="submit" variant="brand" className="w-full" disabled={sim.loading}>
              {sim.loading ? <Loader2 className="animate-spin" /> : <Search />} {t("passation.submit")}
            </Button>
          </form>
        </div>

        <div className="min-w-0 space-y-5">
          {sim.error && <ErrorBox error={sim.error} />}
          {!r && !sim.loading && !sim.error && <div className="grid min-h-64 place-items-center rounded-2xl bg-muted/40 text-sm text-muted-foreground">{t("passation.empty")}</div>}
          <AnimatePresence mode="wait">
            {r && (
              <motion.div key={JSON.stringify(r.verification?.entrees ?? r.recommandation?.entrees)} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="space-y-5">
                {r.message && <ErrorBox error={new Error(r.message)} />}
                {(r.verification || r.recommandation) && <Verdict r={r} />}
                {(r.verification || r.recommandation) && (
                  <AskAssistantButton
                    className="w-full sm:w-auto"
                    label={t("passation.ask_btn")}
                    question={t("passation.ask_q", {
                      nature: nature ? t(`nature.${nature}`) : objet || "—",
                      montant: plain(montant),
                      base: t(base === "estimee" ? "passation.base_estimee" : "passation.base_contrat"),
                      taxe: t(`passation.${taxe}`),
                      procedure: procedure ? t(`procedure.${procedure}`) : t("procedure.none"),
                    })}
                  />
                )}
                {organes.length > 0 && (
                  <Organes
                    organes={organes}
                    requise={r.organes?.resultat.pour_procedure_requise === true ? (r.organes.resultat.procedure as Procedure) : undefined}
                  />
                )}
                {(r.verification ?? r.recommandation) && (
                  <Disclosure title={t("passation.justification")} icon={BookOpenText}>
                    <RegleDetails regle={(r.verification ?? r.recommandation)!} />
                  </Disclosure>
                )}
                {cls && (
                  <p className="flex flex-wrap items-center gap-x-2 gap-y-1 px-1 text-[11px] text-muted-foreground">
                    <span>{t("passation.meta")} :</span>
                    <span className="font-semibold text-secondary-foreground">{asText(cls.libelles ?? cls.libelle, loc)}</span>
                    <span>· {loc(cls.methodes, cls.methode)}</span>
                    <span>
                      · {t("passation.confiance")} {loc(cls.confiances, cls.confiance)}
                    </span>
                    <EtiquetteBadge etiquette={r.classification.etiquette} className="scale-90" />
                  </p>
                )}
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ Préparation de marché (POST /documents/preparation)
 * The sheet (need, procedure, bodies, 9 steps, file pieces, indicative calendar, plan match, Art. 9) is built by the
 * rule engine; the front only collects the buyer's inputs. Empty fields are omitted: the backend applies its defaults
 * (thresholds table when the estimate is missing, publication date = today). */
type PrepForm = { objet: string; quantite: string; montant: string; taxe: Taxe; nature: Nature | ""; datePub: string; dateLimite: string };
const EMPTY_PREP: PrepForm = { objet: "", quantite: "", montant: "", taxe: "ttc", nature: "", datePub: "", dateLimite: "" };
const toNum = (s: string) => {
  const n = Number(String(s).replace(/\s/g, "").replace(",", "."));
  return s.trim() && Number.isFinite(n) && n > 0 ? n : null;
};

function Preparation() {
  const { t } = useTranslation();
  const docs = useGenerateDocument();
  const [f, setF] = useState<PrepForm>(EMPTY_PREP);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error>();
  const [done, setDone] = useState(false);
  const set = (k: keyof PrepForm) => (v: string) => {
    setF((x) => ({ ...x, [k]: v }));
    setDone(false);
  };

  const generate = async (v: PrepForm = f) => {
    if (!v.objet.trim()) return;
    setBusy(true);
    setError(undefined);
    setDone(false);
    try {
      await docs.preparation({
        objet: v.objet.trim(),
        quantite: toNum(v.quantite),
        montant_estime_ttc: toNum(v.montant),
        ttc: TTC_VALUE[v.taxe],
        nature: v.nature || null,
        date_publication: v.datePub || null,
        date_limite_offres: v.dateLimite || null,
      });
      setDone(true);
    } catch (e) {
      setError(e as Error);
    } finally {
      setBusy(false);
    }
  };

  // Scenario 16: the sheet is filled in from the payload and generated (« PROJET À VALIDER », locked signature).
  useScenario("preparation", (p) => {
    const n = str(p, "nature");
    const q = pnum(p, "quantite");
    const m = pnum(p, "montant_estime_ttc");
    const v: PrepForm = {
      ...EMPTY_PREP,
      objet: str(p, "objet") ?? "",
      quantite: q !== undefined ? String(q) : "",
      montant: m !== undefined ? String(m) : "",
      taxe: !("ttc" in p) || p.ttc === true ? "ttc" : p.ttc === false ? "ht" : "inconnu",
      nature: n && NATURES.includes(n as Nature) ? (n as Nature) : "",
    };
    setF(v);
    generate(v);
  });

  const askQ = t("prep.ask_q", {
    objet: f.objet.trim() || "—",
    montant: f.montant.trim() ? t("prep.ask_montant", { montant: plain(f.montant), taxe: t(`passation.${f.taxe}`) }) : "",
  });

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,420px)_minmax(0,1fr)]">
      <div className="rounded-2xl bg-card p-5 shadow-[0_1px_2px_rgba(15,35,56,0.04),0_10px_30px_-18px_rgba(23,89,139,0.25)]">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            generate();
          }}
        >
          <div>
            <h3 className="flex items-center gap-2 font-bold text-afi-navy">
              <ClipboardList className="size-4 text-afi-teal" /> {t("prep.title")}
            </h3>
            <p className="mt-0.5 text-xs text-muted-foreground">{t("prep.sub")}</p>
          </div>
          <Field label={t("prep.objet")}>
            <Textarea dir="auto" rows={2} value={f.objet} placeholder={t("prep.objet_ph")} onChange={(e) => set("objet")(e.target.value)} />
          </Field>
          <div className="grid grid-cols-[2fr_3fr] gap-3">
            <Field label={t("prep.quantite")} hint={t("common.optional")}>
              <Input dir="ltr" inputMode="numeric" className="num" value={f.quantite} onChange={(e) => set("quantite")(e.target.value)} />
            </Field>
            <Field label={t("prep.nature")}>
              <Select value={f.nature} onChange={(e) => set("nature")(e.target.value)}>
                <option value="">{t("prep.nature_auto")}</option>
                {NATURES.map((n) => (
                  <option key={n} value={n}>
                    {t(`nature.${n}`)}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
          <Field label={t("prep.montant")} hint={t("common.optional")}>
            <Input dir="ltr" inputMode="decimal" className="num text-start font-semibold" value={f.montant} placeholder={t("prep.montant_ph")} onChange={(e) => set("montant")(e.target.value)} />
          </Field>
          <Field label={t("passation.taxe")}>
            <Seg<Taxe>
              value={f.taxe}
              onChange={(v) => set("taxe")(v)}
              options={[
                { v: "ttc", label: t("passation.ttc") },
                { v: "ht", label: t("passation.ht") },
                { v: "inconnu", label: t("passation.inconnu") },
              ]}
            />
          </Field>
          <Disclosure title={t("prep.calendar")} size="sm">
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label={t("prep.date_pub")}>
                <Input type="date" dir="ltr" className="num" value={f.datePub} onChange={(e) => set("datePub")(e.target.value)} />
              </Field>
              <Field label={t("prep.date_limite")}>
                <Input type="date" dir="ltr" className="num" value={f.dateLimite} onChange={(e) => set("dateLimite")(e.target.value)} />
              </Field>
            </div>
            <p className="mt-2 text-[11px] text-muted-foreground">{t("prep.calendar_hint")}</p>
          </Disclosure>
          <Button type="submit" variant="brand" className="w-full" disabled={busy || !f.objet.trim()}>
            {busy ? <Loader2 className="animate-spin" /> : <FilePlus2 />} {t("prep.generate")}
          </Button>
        </form>
      </div>

      <div className="min-w-0 space-y-4">
        {error && <ErrorBox error={error} />}
        <div className="rounded-2xl bg-card p-5 shadow-[0_1px_2px_rgba(15,35,56,0.04),0_10px_30px_-18px_rgba(23,89,139,0.25)]">
          <h4 className="mb-3 text-sm font-bold text-afi-navy">{t("prep.contents")}</h4>
          <ol className="space-y-2">
            {(["c1", "c2", "c3", "c4", "c5", "c6"] as const).map((k, i) => (
              <li key={k} className="flex gap-2.5 text-[13px] leading-relaxed">
                <span className="num grid size-5 shrink-0 place-items-center rounded-full bg-afi-navy/10 text-[10px] font-bold text-afi-navy">{i + 1}</span>
                {t(`prep.${k}`)}
              </li>
            ))}
          </ol>
          <p className="mt-4 flex items-start gap-2 rounded-lg bg-tag-interne/5 p-3 text-xs text-tag-interne">
            <Lock className="mt-0.5 size-3.5 shrink-0" /> {t("prep.non_sub")}
          </p>
          {done && <p className="mt-3 text-xs font-semibold text-status-green">{t("prep.generated")}</p>}
        </div>
        {f.objet.trim() && <AskAssistantButton className="w-full sm:w-auto" label={t("prep.ask_btn")} question={askQ} />}
      </div>
    </div>
  );
}

type Tab = "seuils" | "prep";

export default function Passation() {
  const { t } = useTranslation();
  const [tab, setTab] = useState<Tab>("seuils");
  // Scenarios switch to the right tab; the panel inside (always mounted) fills itself in.
  useScenario("seuil", () => setTab("seuils"), "passation-tab-seuil");
  useScenario("preparation", () => setTab("prep"), "passation-tab-prep");
  return (
    <div className="space-y-6 pb-20">
      <PageHeader title={t("passation.title")} subtitle={t("passation.subtitle")} />
      <Tabs<Tab>
        value={tab}
        onChange={setTab}
        items={[
          { value: "seuils", label: t("passation.tab_seuils"), icon: Scale },
          { value: "prep", label: t("passation.tab_prep"), icon: ClipboardList },
        ]}
      />
      <div hidden={tab !== "seuils"}>
        <Seuils />
      </div>
      <div hidden={tab !== "prep"}>
        <Preparation />
      </div>
    </div>
  );
}
