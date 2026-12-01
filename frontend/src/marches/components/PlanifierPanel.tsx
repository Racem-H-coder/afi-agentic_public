/**
 * « Plan a new project »: the buyer's inputs go to POST /planifier, the three slots come back from the rule engine.
 * Empty optional fields are omitted (the back-end applies its own defaults). Nothing is written anywhere.
 */
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { AlertTriangle, CalendarPlus, Loader2, Scale } from "lucide-react";
import { api, ApiError, type DemandePlanification, type LangueUI, type Nature, type Planification } from "@/api/client";
import { Button } from "@/components/ui/button";
import { Disclosure } from "@/components/ui/disclosure";
import { Input, Select } from "@/components/ui/input";
import { fmtDT, fmtMonth } from "@/lib/format";
import { cn } from "@/lib/utils";
import { AskAssistantButton, plain } from "../ask";
import { AutoText, EtiquetteBadge } from "./badges";
import { ErrorBox, Field } from "./common";
import { CreneauCard } from "./CreneauCard";
import { Markdown } from "./Markdown";
import { ZoneCritiqueBadge } from "./ZoneCritiqueBadge";

const NATURES: Nature[] = ["travaux", "tic", "fournitures_services", "etudes"];
type Taxe = "ttc" | "ht" | "inconnu";
const TTC_VALUE: Record<Taxe, boolean | null> = { ttc: true, ht: false, inconnu: null };

type Form = { objet: string; nature: Nature | ""; montant: string; taxe: Taxe; preparation: string; mois: string };
const EMPTY: Form = { objet: "", nature: "", montant: "", taxe: "ttc", preparation: "", mois: "" };

const toNum = (s: string) => {
  const n = Number(plain(s));
  return s.trim() && Number.isFinite(n) ? n : null;
};

/** The request, or null while a required field is missing (the API asks for 3 characters and a positive amount). */
function demande(f: Form, langue: LangueUI): DemandePlanification | null {
  const montant = toNum(f.montant);
  if (f.objet.trim().length < 3 || montant === null || montant <= 0) return null;
  const prep = toNum(f.preparation);
  return {
    objet: f.objet.trim(),
    montant_estime_ttc: montant,
    ttc: TTC_VALUE[f.taxe],
    langue,
    ...(f.nature ? { nature: f.nature } : {}),
    ...(prep !== null ? { duree_preparation_mois: prep } : {}),
    ...(f.mois.trim() ? { mois_souhaite: f.mois.trim() } : {}),
  };
}

function Resultat({ p, selected, onSelect }: { p: Planification; selected?: number; onSelect: (rang: number) => void }) {
  const { t } = useTranslation();
  const c = p.creneaux.find((x) => x.rang === selected) ?? p.creneaux[0];
  const question = t("planning.ask_q", {
    objet: p.objet,
    montant: String(p.montant_estime_ttc),
    taxe: p.ttc === true ? t("passation.ttc") : p.ttc === false ? t("passation.ht") : "",
    nature: p.nature_libelle,
  });
  return (
    <div className="space-y-4" data-resultat>
      <section className="rounded-2xl bg-card p-4 shadow-sm ring-1 ring-black/5">
        <AutoText as="p" className="text-sm font-semibold text-afi-navy">
          {p.objet}
        </AutoText>
        <p className="num text-xs text-muted-foreground">
          {fmtDT(p.montant_estime_ttc, 0)} · {p.nature_libelle}
        </p>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <span className="rounded-full bg-afi-navy px-3 py-1 text-xs font-bold text-white" data-tranche={p.tranche}>
            {p.tranche_libelle}
          </span>
          <ZoneCritiqueBadge resultat={p} />
          <EtiquetteBadge etiquette={p.etiquette} />
        </div>
        {p.zone_critique && p.zone_critique_message && (
          <p dir="auto" className="mt-2 rounded-lg bg-status-orange/[0.08] px-3 py-2 text-xs text-status-orange">
            {p.zone_critique_message}
          </p>
        )}
        <dl className="mt-2 space-y-1 text-xs">
          <div className="flex flex-wrap gap-1.5">
            <dt className="text-muted-foreground">{t("planning.earliest")} :</dt>
            <dd className="font-bold text-afi-navy">{fmtMonth(p.lancement_au_plus_tot)}</dd>
          </div>
          {p.reserve_ttc && <p className="text-status-orange">{t("planning.reserve_ttc")}</p>}
        </dl>
        {p.mois_souhaite_ecarte && (
          <p className="mt-2 flex items-start gap-1.5 text-xs font-semibold text-status-orange" data-ecarte={p.mois_souhaite_ecarte}>
            <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
            {t(`planning.rejected_${p.mois_souhaite_ecarte}`, { mois: fmtMonth(p.mois_souhaite) })}
          </p>
        )}
      </section>

      {p.tous_en_tension && (
        <section className="rounded-2xl bg-status-orange/[0.08] p-4 ring-1 ring-status-orange/30" data-tous-en-tension>
          <h3 className="mb-2 flex items-center gap-2 text-sm font-bold text-status-orange">
            <AlertTriangle className="size-4" /> {t("planning.all_tension")}
          </h3>
          <p dir="auto" className="text-xs leading-6">
            {p.tous_en_tension_message}
          </p>
        </section>
      )}

      <div className="grid items-start gap-3 md:grid-cols-3">
        {p.creneaux.map((x) => (
          <CreneauCard key={x.rang} c={x} selected={x.rang === c?.rang} onSelect={() => onSelect(x.rang)} />
        ))}
      </div>

      <p className="flex items-center gap-2 rounded-xl bg-tag-interne/5 p-3 text-xs font-bold text-tag-interne" data-mention>
        <Scale className="size-4 shrink-0" /> {t("planning.proposes")}
      </p>
      <Disclosure title={t("planning.summary")} size="sm">
        <Markdown text={p.message} className="text-xs leading-6" />
      </Disclosure>
      <AskAssistantButton className="w-full sm:w-auto" label={t("planning.ask_btn")} question={question} />
    </div>
  );
}

export function PlanifierPanel({
  result,
  onResult,
  selected,
  onSelect,
}: {
  result?: Planification;
  onResult: (p: Planification | undefined) => void;
  selected?: number;
  onSelect: (rang: number) => void;
}) {
  const { t, i18n } = useTranslation();
  const langue = i18n.language as LangueUI;
  const [f, setF] = useState<Form>(EMPTY);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error>();
  const sent = useRef<DemandePlanification>(null);
  const seq = useRef(0);
  const body = demande(f, langue);
  const set = (k: keyof Form) => (v: string) => setF((x) => ({ ...x, [k]: v }));

  const run = async (b: DemandePlanification) => {
    const id = ++seq.current;
    sent.current = b;
    setBusy(true);
    setError(undefined);
    try {
      const p = await api.planifier(b);
      if (id === seq.current) onResult(p);
    } catch (e) {
      if (id !== seq.current) return;
      onResult(undefined);
      setError(e as Error);
    } finally {
      if (id === seq.current) setBusy(false);
    }
  };

  // The labels of the result are written by the back-end: ask again when the interface language changes.
  useEffect(() => {
    if (sent.current && sent.current.langue !== langue) void run({ ...sent.current, langue });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [langue]);

  const natureInconnue = error instanceof ApiError && error.status === 422 && /nature/i.test(error.message);

  return (
    <section className="space-y-4" data-planifier>
      <form
        className="space-y-4 rounded-2xl bg-card p-5 shadow-[0_1px_2px_rgba(15,35,56,0.04),0_10px_30px_-18px_rgba(23,89,139,0.25)]"
        onSubmit={(e) => {
          e.preventDefault();
          if (body) void run(body);
        }}
      >
        <h2 className="flex items-center gap-2 font-bold text-afi-navy">
          <CalendarPlus className="size-4 text-afi-teal" /> {t("planning.form_title")}
        </h2>
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          <Field label={t("planning.objet")}>
            <Input dir="auto" name="objet" value={f.objet} placeholder={t("planning.objet_ph")} onChange={(e) => set("objet")(e.target.value)} />
          </Field>
          <Field label={t("planning.amount")}>
            <Input dir="ltr" name="montant" inputMode="decimal" className="num text-start font-semibold" value={f.montant} onChange={(e) => set("montant")(e.target.value)} />
          </Field>
          <Field label={t("passation.taxe")}>
            <div className="flex gap-1 rounded-lg bg-muted/70 p-1">
              {(["ttc", "ht", "inconnu"] as const).map((v) => (
                <button
                  key={v}
                  type="button"
                  aria-pressed={f.taxe === v}
                  onClick={() => set("taxe")(v)}
                  className={cn("flex-1 rounded-md px-2 py-1.5 text-xs font-semibold transition-colors", f.taxe === v ? "bg-white text-afi-navy shadow-sm" : "text-muted-foreground hover:text-afi-navy")}
                >
                  {t(`passation.${v}`)}
                </button>
              ))}
            </div>
          </Field>
          <Field label={t("planning.nature")} hint={t("common.optional")}>
            <Select name="nature" value={f.nature} aria-invalid={natureInconnue && !f.nature ? true : undefined} onChange={(e) => set("nature")(e.target.value)}>
              <option value="">{t("planning.nature_auto")}</option>
              {NATURES.map((n) => (
                <option key={n} value={n}>
                  {t(`nature.${n}`)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t("planning.preparation")} hint={t("common.optional")}>
            <Input dir="ltr" name="preparation" type="number" min={0} max={24} step={1} className="num text-start" value={f.preparation} onChange={(e) => set("preparation")(e.target.value)} />
          </Field>
          <Field label={t("planning.wanted")} hint={t("common.optional")}>
            {/* Browsers without a month picker show a text field: the same AAAA-MM format applies. */}
            <Input dir="ltr" name="mois" type="month" placeholder="2027-04" className="num text-start" value={f.mois} onChange={(e) => set("mois")(e.target.value)} />
          </Field>
        </div>
        <Button type="submit" variant="brand" className="w-full sm:w-auto" disabled={busy || !body}>
          {busy ? <Loader2 className="animate-spin" /> : <CalendarPlus />} {t("planning.submit")}
        </Button>
      </form>

      {natureInconnue ? (
        <p role="alert" className="flex items-center gap-2 rounded-xl border border-status-orange/30 bg-status-orange/[0.08] p-4 text-sm font-semibold text-status-orange">
          <AlertTriangle className="size-5 shrink-0" /> {t("planning.err_nature")}
        </p>
      ) : (
        error && <ErrorBox error={error} />
      )}
      {result && <Resultat p={result} selected={selected} onSelect={onSelect} />}
    </section>
  );
}
