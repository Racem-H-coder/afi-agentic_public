import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router";
import { ArrowLeft, BookOpenText, CalendarClock, FilePlus2, FileText, GitCompareArrows, Gavel, Landmark, Layers, Loader2, ScrollText, ShieldAlert, TimerReset } from "lucide-react";
import { StatutSeuil } from "../components/StatutSeuil";
import { ZoneCritiqueBadge } from "../components/ZoneCritiqueBadge";
import { api, ApiError, type Alerte, type FicheMarche, type LigneSuivi, type ResultatRegle } from "@/api/client";
import { useAsync } from "@/hooks/useAsync";
import { useLocalized } from "@/lib/localized";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Disclosure } from "@/components/ui/disclosure";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Reveal, Stagger, StaggerItem } from "@/components/motion";
import { asText } from "../components/MentionText";
import { AutoText, EtiquetteBadge, NiveauBadge } from "../components/badges";
import { AlertDetail } from "../components/AlertsPanel";
import { ErrorBox, KV } from "../components/common";
import { LockedActions } from "../components/LockedActions";
import { RegleDetails } from "../components/RegleDetails";
import { estSaisi, SaisieAssistant, SaisieBadge } from "../components/SaisieAssistant";
import { useGenerateDocument } from "../documents";
import { fmtDate, fmtDateTime, fmtDT, fmtPct } from "@/lib/format";
import { cn } from "@/lib/utils";

type Jalons = { date_limite_plus1?: string; j60?: string; j90?: string; j120_45?: string; j120?: string; niveau?: string };

/** DL+1 → J120 milestones from `fiche.jalons` (rules engine). Past = before the engine's reference date. */
function Validite({ jalons }: { jalons: ResultatRegle }) {
  const r = (jalons.resultat ?? {}) as Jalons;
  const today = (jalons.entrees as { aujourdhui?: string })?.aujourdhui ?? "";
  const steps = [
    { k: "DL+1", d: r.date_limite_plus1 },
    { k: "J60", d: r.j60 },
    { k: "J90", d: r.j90 },
    { k: "J120−45", d: r.j120_45 },
    { k: "J120", d: r.j120 },
  ].filter((s) => s.d);
  return (
    <ol className="relative grid gap-3 sm:grid-cols-5 sm:gap-0">
      <span className="absolute inset-x-4 top-[11px] hidden h-0.5 bg-gradient-to-r from-afi-sky via-afi-teal to-status-red/70 sm:block rtl:bg-gradient-to-l" />
      {steps.map((s) => {
        const past = !!today && (s.d ?? "") < today;
        return (
          <li key={s.k} className="relative flex items-center gap-3 sm:flex-col sm:gap-1 sm:text-center">
            <span className={cn("relative z-10 grid size-6 place-items-center rounded-full border-2 bg-card text-[9px] font-bold", past ? "border-status-red text-status-red" : "border-afi-teal text-afi-teal")}>
              {past ? "!" : "•"}
            </span>
            <span className="font-mono text-xs font-bold text-afi-navy">{s.k}</span>
            <span className={cn("num text-xs", past ? "text-status-red" : "text-muted-foreground")}>{fmtDate(s.d)}</span>
          </li>
        );
      })}
    </ol>
  );
}

function LotsTable({ lots }: { lots: LigneSuivi[] }) {
  const { t } = useTranslation();
  return (
    <Table>
      <TableHeader>
        <TableRow className="hover:bg-transparent">
          <TableHead>{t("marche.lot")}</TableHead>
          <TableHead>{t("marche.attributaire")}</TableHead>
          <TableHead>{t("marche.montant")}</TableHead>
          <TableHead>{t("marche.etat")}</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {lots.map((l, i) => (
          <TableRow key={i}>
            <TableCell>
              <AutoText className="whitespace-nowrap font-semibold">{l.lot ?? `#${i + 1}`}</AutoText>
            </TableCell>
            <TableCell>
              <AutoText className="text-xs">{l.attributaire ?? "—"}</AutoText>
            </TableCell>
            <TableCell className="num whitespace-nowrap text-xs">{fmtDT(l.montant_contrat)}</TableCell>
            <TableCell>{l.infructueux ? <Badge variant="rouge">{t("marche.infructueux")}</Badge> : <AutoText className="text-xs text-muted-foreground">{l.progression ?? "—"}</AutoText>}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

function Rapprochement({ f }: { f: FicheMarche }) {
  const { t } = useTranslation();
  const r = f.rapprochement_plan;
  if (!r) return <p className="text-sm text-muted-foreground">{t("marche.rapprochement_none")}</p>;
  return (
    <dl>
      <KV k={t("marche.plan_numero")} v={<span className="num">{r.plan_numero ?? "—"}</span>} />
      <KV k={t("marche.statut_rapprochement")} v={<AutoText>{r.statut_rapprochement ?? "—"}</AutoText>} />
      <KV k={t("marche.estime")} v={<span className="num">{fmtDT(r.estime_dt)}</span>} />
      <KV k={t("marche.ecart")} v={<span className={cn("num", (r.ecart_pct ?? 0) > 0 && "text-status-red")}>{fmtPct(r.ecart_pct, 1, true)}</span>} />
      <KV k={t("marche.mois_prevu")} v={<span className="num">{r.mois_prevu_annonce ?? "—"}</span>} />
      <KV k={t("marche.insertion_tuneps")} v={<span className="num">{fmtDate(r.date_insertion_tuneps)}</span>} />
    </dl>
  );
}

export default function MarcheDetail() {
  const { t } = useTranslation();
  const loc = useLocalized();
  const [params] = useSearchParams();
  const ref = (params.get("ref") ?? "").trim();
  // No API call at all without a reference.
  const fiche = useAsync(() => (ref ? api.marche(ref) : Promise.resolve(null)), [ref]);
  const [open, setOpen] = useState<Alerte | null>(null);
  const [pvBusy, setPvBusy] = useState(false);
  const [pvError, setPvError] = useState<Error>();
  const docs = useGenerateDocument();

  const f = fiche.data;
  const m = f?.marche;
  const notFound = !ref || (fiche.error instanceof ApiError && fiche.error.status === 404) || (!fiche.loading && !fiche.error && !f);
  const nature = m?.nature_ao ? t(`nature_ao.${m.nature_ao}`) : "—";

  const generatePV = async () => {
    if (!m?.reference) return;
    setPvBusy(true);
    setPvError(undefined);
    try {
      await docs.pv({ reference: m.reference, membres: [] });
    } catch (e) {
      setPvError(e as Error);
    } finally {
      setPvBusy(false);
    }
  };

  return (
    <div className="space-y-6 pb-20 pt-5">
      <Button asChild variant="ghost" size="sm">
        <Link to="/pilot">
          <ArrowLeft className="rtl:-scale-x-100" /> {t("nav.cockpit")}
        </Link>
      </Button>

      {fiche.loading && <Skeleton className="h-40 rounded-2xl" />}
      {notFound && !fiche.loading && <ErrorBox error={new Error(t("marche.not_found"))} />}
      {fiche.error && !notFound && <ErrorBox error={fiche.error} onRetry={fiche.reload} />}

      {f && m && (
        <>
          {/* Hero */}
          <Reveal>
            <div className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-afi-navy via-afi-blue to-afi-teal p-5 text-white shadow-lg sm:p-6">
              <div className="afi-arcs absolute -bottom-32 -end-24 size-80 opacity-50" aria-hidden />
              <div className="relative flex flex-wrap items-center gap-2">
                <span className="num rounded-md bg-white/15 px-2 py-0.5 font-mono text-sm font-bold">{m.reference ?? `#${m.numero}`}</span>
                <Badge className="border-white/30 bg-white/10 text-white">{t(`statut.${f.statut}`, f.statut)}</Badge>
                <Badge className="border-white/30 bg-white/10 text-white">{nature}</Badge>
                {estSaisi(m) && <span className="rounded-full bg-white"><SaisieBadge /></span>}
                {m.non_programme && <Badge className="border-afi-yellow/50 bg-afi-yellow/20 text-afi-yellow">{t("marche.non_programme")}</Badge>}
              </div>
              <AutoText as="h1" className="relative mt-3 text-lg font-bold leading-relaxed sm:text-xl">
                {m.objet}
              </AutoText>
              {m.progression && (
                <AutoText as="p" className="relative mt-2 text-sm text-white/80">
                  {m.progression}
                </AutoText>
              )}
              {m.reference && (
                <div className="relative mt-4 flex flex-wrap items-center gap-2">
                  <Button variant="secondary" size="sm" onClick={generatePV} disabled={pvBusy}>
                    {pvBusy ? <Loader2 className="animate-spin" /> : <FileText />} {t("marche.generate_pv")}
                  </Button>
                  {pvError && <span className="text-xs text-afi-yellow">{pvError.message}</span>}
                </div>
              )}
            </div>
          </Reveal>

          <SaisieAssistant m={m} />

          {/* Alerts first: they are what the reader acts on */}
          {f.alertes.length > 0 && (
            <Reveal>
              <div className="space-y-2">
                {f.alertes.map((a, i) => (
                  <button key={i} onClick={() => setOpen(a)} className="flex w-full items-start gap-3 rounded-2xl bg-card p-4 text-start shadow-xs ring-1 ring-black/5 transition hover:shadow-md">
                    <ShieldAlert className={cn("mt-0.5 size-5 shrink-0", a.niveau === "rouge" ? "text-status-red" : a.niveau === "orange" ? "text-status-orange" : "text-status-green")} />
                    <span className="min-w-0 flex-1">
                      <span className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold">{t(`alert_code.${a.code}`, a.code)}</span>
                        <NiveauBadge niveau={a.niveau} />
                      </span>
                      <AutoText as="span" className="mt-1 block text-xs leading-relaxed text-muted-foreground">
                        {loc(a.messages, a.message)}
                      </AutoText>
                    </span>
                  </button>
                ))}
              </div>
              <AlertDetail alerte={open} onClose={() => setOpen(null)} />
            </Reveal>
          )}

          {f.jalons && (
            <Reveal>
              <Card className="gap-4">
                <CardHeader className="flex-row items-center justify-between gap-2">
                  <CardTitle className="flex items-center gap-2">
                    <CalendarClock className="size-4" /> {t("marche.validite")}
                  </CardTitle>
                  <EtiquetteBadge etiquette={f.jalons.etiquette} />
                </CardHeader>
                <CardContent className="space-y-4">
                  <Validite jalons={f.jalons} />
                  <Disclosure title={t("regle.title")} icon={BookOpenText} size="sm">
                    <RegleDetails regle={f.jalons} />
                  </Disclosure>
                </CardContent>
              </Card>
            </Reveal>
          )}

          <Stagger className="grid gap-5 lg:grid-cols-3 [&>*]:min-w-0">
            <StaggerItem>
              <Card className="h-full gap-3">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <ScrollText className="size-4" /> {t("marche.identification")}
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <dl>
                    <KV k={t("marche.numero")} v={<span className="num">{m.numero}</span>} />
                    <KV k={t("marche.reference")} v={<span className="num font-mono">{m.reference}</span>} />
                    <KV k={t("marche.nature_ao")} v={nature} />
                    <KV k={t("marche.nature_marche")} v={<AutoText>{asText(f.nature.resultat.libelles ?? f.nature.resultat.libelle, loc) || "—"}</AutoText>} />
                    <KV k={t("marche.delai")} v={m.delai_contractuel ? `${m.delai_contractuel} ${t("common.days")}` : "—"} />
                    <KV k={t("marche.autorisation_dg")} v={m.autorisation_dg === null || m.autorisation_dg === undefined ? "—" : m.autorisation_dg ? t("common.yes") : t("common.no")} />
                  </dl>
                </CardContent>
              </Card>
            </StaggerItem>
            <StaggerItem>
              <Card className="h-full gap-3">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <CalendarClock className="size-4" /> {t("marche.calendrier")}
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <dl>
                    <KV k={t("marche.insertion_plan")} v={<span className="num">{fmtDate(m.date_insertion_plan)}</span>} />
                    <KV k={t("marche.insertion_tuneps")} v={<span className="num">{fmtDate(m.date_insertion_tuneps)}</span>} />
                    <KV k={t("marche.ouverture")} v={<span className="num">{fmtDateTime(m.date_ouverture)}</span>} />
                    <KV k={t("marche.envoi_eval")} v={<span className="num">{fmtDate(m.date_envoi_evaluation)}</span>} />
                    <KV k={t("marche.reception_rapport")} v={<span className="num">{fmtDate(m.date_reception_rapport)}</span>} />
                  </dl>
                </CardContent>
              </Card>
            </StaggerItem>
            <StaggerItem>
              <Card className="h-full gap-3">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <Landmark className="size-4" /> {t("marche.controle")}
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <dl>
                    <KV k={t("marche.num_cm")} v={m.num_cm ?? "—"} />
                    <KV k={t("marche.date_cm")} v={<span className="num">{fmtDate(m.date_soumission_cm)}</span>} />
                    <KV k={t("marche.avis_cm")} v={<AutoText>{m.avis_cm ?? "—"}</AutoText>} />
                    <KV k={t("marche.num_ca")} v={<span className="num">{m.num_ca ?? "—"}</span>} />
                    <KV k={t("marche.date_ca")} v={<span className="num">{fmtDate(m.date_ca)}</span>} />
                    <KV k={t("marche.obs_ca")} v={<AutoText>{m.observation_ca ?? "—"}</AutoText>} />
                  </dl>
                </CardContent>
              </Card>
            </StaggerItem>
          </Stagger>

          <div className="grid gap-5 lg:grid-cols-3 [&>*]:min-w-0">
            <Reveal className="lg:col-span-2">
              <Card className="h-full gap-3">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <GitCompareArrows className="size-4" /> {t("marche.rapprochement")}
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <Rapprochement f={f} />
                  {f.controle_procedure && (
                    <div className="rounded-xl bg-muted/40 p-3 text-xs">
                      <div className="mb-1 flex flex-wrap items-center gap-2 font-semibold">
                        {t("marche.controle_procedure")} <EtiquetteBadge etiquette={f.controle_procedure.etiquette} />
                        <StatutSeuil resultat={f.controle_procedure.resultat} />
                        <ZoneCritiqueBadge resultat={f.controle_procedure.resultat} />
                      </div>
                      <AutoText as="p" className="whitespace-pre-line leading-relaxed text-muted-foreground">
                        {loc(f.controle_procedure.message, f.controle_procedure.formule)}
                      </AutoText>
                    </div>
                  )}
                </CardContent>
              </Card>
            </Reveal>
            <Reveal delay={0.05}>
              <Card className="h-full gap-3">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <Gavel className="size-4" /> {t("marche.contrat")}
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <dl>
                    <KV k={t("marche.attributaire")} v={<AutoText>{m.attributaire ?? "—"}</AutoText>} />
                    <KV k={t("marche.montant")} v={<span className="num">{fmtDT(m.montant_contrat)}</span>} />
                    <KV k={t("marche.signature")} v={<span className={cn("num", !m.date_signature_pdg && m.attributaire && "text-status-orange")}>{fmtDate(m.date_signature_pdg)}</span>} />
                    <KV k={t("marche.enregistrement")} v={<span className="num">{fmtDate(m.date_enregistrement)}</span>} />
                  </dl>
                  {!!m.montant_contrat && m.montant_contrat > 0 && (
                    <div className="mt-4 flex flex-wrap gap-2">
                      <Button asChild variant="outline" size="sm">
                        <Link to="/pilot/execution" state={{ tab: "penalites", montant_ht: m.montant_contrat, reference: m.reference, objet: m.objet }}>
                          <TimerReset className="text-afi-coral" /> {t("marche.sim_penalites")}
                        </Link>
                      </Button>
                      <Button asChild variant="outline" size="sm">
                        <Link to="/pilot/execution" state={{ tab: "avenant", montant_initial: m.montant_contrat, reference: m.reference, objet: m.objet }}>
                          <FilePlus2 className="text-afi-teal" /> {t("marche.sim_avenant")}
                        </Link>
                      </Button>
                    </div>
                  )}
                  <LockedActions className="mt-4" />
                </CardContent>
              </Card>
            </Reveal>
          </div>

          {m.lots.length > 0 && (
            <Reveal>
              <Card className="gap-3">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <Layers className="size-4" /> {t("marche.lots")} <Badge variant="secondary" className="num">{m.lots.length}</Badge>
                  </CardTitle>
                </CardHeader>
                <CardContent className="px-0">
                  <LotsTable lots={m.lots} />
                </CardContent>
              </Card>
            </Reveal>
          )}
        </>
      )}
    </div>
  );
}
