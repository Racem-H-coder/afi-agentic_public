/**
 * One launch slot proposed by the rule engine (POST /planifier, or `ReponseChat.planning`). Every date, figure, status,
 * label and point comes from the response; the front only lays them out. `compact` is the chat version.
 */
import { useTranslation } from "react-i18next";
import { AlertTriangle, CalendarSearch, CheckCircle2 } from "lucide-react";
import type { Creneau } from "@/api/client";
import { Disclosure } from "@/components/ui/disclosure";
import { fmtDate, fmtMonth, fmtRef } from "@/lib/format";
import { cn } from "@/lib/utils";
import { ArticleButton } from "./ArticleDialog";
import { EtiquetteBadge } from "./badges";
import { KV } from "./common";
import { MarchesCharge } from "./MarchesCharge";

type Contrainte = Creneau["contraintes"][number];

const date = (iso: string | null | undefined) => <span className="num">{fmtDate(iso)}</span>;

/** « nombre / maximum » of the slot's commission; its colour follows the back-end's own `charge` constraint. */
function Charge({ c }: { c: Creneau }) {
  const { t } = useTranslation();
  const tension = c.contraintes.some((x) => x.code === "charge" && x.statut === "tension");
  const { nombre, maximum, au_dela } = c.charge;
  return (
    <div data-charge>
      <div className="flex items-baseline justify-between gap-2 text-xs">
        <span className="text-muted-foreground">{t("planning.load")}</span>
        <bdi dir="ltr" className={cn("num text-[13px] font-bold", tension ? "text-status-orange" : "text-afi-navy")}>
          {nombre} / {fmtRef(maximum)}
        </bdi>
      </div>
      <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-muted">
        <div className={cn("h-full rounded-full", tension ? "bg-status-orange" : "bg-afi-blue")} style={{ width: `${maximum > 0 ? Math.min(nombre / maximum, 1) * 100 : nombre ? 100 : 0}%` }} />
      </div>
      <p className="mt-1 text-[11px] text-muted-foreground" data-deux-charges>
        {t("planning.two_loads", { mois: c.charge_mois_ouverture, fenetre: c.charge_fenetre })}
      </p>
      {au_dela > 0 && <p className="num mt-1 text-[11px] font-semibold text-status-orange">{t("planning.over_by", { n: au_dela })}</p>}
    </div>
  );
}

function Regle({ x }: { x: Contrainte }) {
  const { t } = useTranslation();
  const ok = x.statut === "satisfaite";
  const Icon = ok ? CheckCircle2 : AlertTriangle;
  // The figures the engine attaches to the constraint, as sent.
  const valeurs = [
    x.maximum != null ? `⁦${x.nombre ?? 0} / ${fmtRef(x.maximum)}⁩` : "", // LTR isolate: kept in order in ar / tn
    x.mois ? t("planning.n_months", { n: x.mois }) : "",
    x.jours ? t("planning.n_days", { n: x.jours }) : "",
  ].filter(Boolean);
  return (
    <li className="flex items-start gap-2" data-contrainte={x.code} data-statut={x.statut}>
      <Icon className={cn("mt-0.5 size-3.5 shrink-0", ok ? "text-status-green" : "text-status-orange")} aria-label={t(`planning.${x.statut}`)} />
      <div className="min-w-0 flex-1">
        <span dir="auto" className={cn("text-xs", !ok && "font-semibold text-status-orange")}>
          {x.libelle}
        </span>
        {valeurs.length > 0 && <span className="num text-xs text-muted-foreground"> · {valeurs.join(" · ")}</span>}
        <span className="mt-0.5 flex flex-wrap items-center gap-1.5">
          <EtiquetteBadge etiquette={x.etiquette} className="scale-90 ltr:origin-left rtl:origin-right" />
          {x.article && <ArticleButton numero={x.article} className="text-[11px] font-semibold" />}
        </span>
      </div>
    </li>
  );
}

export function CreneauCard({ c, compact, selected, onSelect }: { c: Creneau; compact?: boolean; selected?: boolean; onSelect?: () => void }) {
  const { t } = useTranslation();
  const first = c.rang === 1;
  const marge = c.marge_j120_jours;
  return (
    <article
      data-creneau={c.rang}
      data-selected={selected || undefined}
      className={cn(
        "flex min-w-0 flex-col rounded-2xl bg-card text-start ring-1",
        compact ? "gap-2 p-3" : "gap-3 p-4 shadow-sm",
        selected ? "ring-2 ring-afi-navy" : first ? "ring-2 ring-afi-teal/60" : "ring-black/10",
      )}
    >
      <header className="flex items-start justify-between gap-2">
        <div>
          <span className={cn("inline-block rounded-full px-2 py-0.5 text-[11px] font-bold", first ? "bg-afi-navy text-white" : "bg-muted text-muted-foreground")}>
            {t("planning.rank", { n: c.rang })}
          </span>
          <h4 className={cn("mt-1 font-bold text-afi-navy", compact ? "text-sm" : "text-lg")}>{fmtMonth(c.mois)}</h4>
        </div>
        <div className="text-end">
          <div className="text-[11px] text-muted-foreground">{t("planning.score")}</div>
          <div className={cn("num font-bold text-afi-navy", compact ? "text-base" : "text-2xl")}>{c.score}</div>
        </div>
      </header>

      <dl>
        <KV k={t("planning.publication")} v={date(c.publication)} />
        <KV k={t("planning.opening")} v={date(c.ouverture)} />
        {!compact && (
          <>
            <KV
              k={t("planning.eval_window")}
              v={
                <span className="num">
                  {fmtDate(c.fenetre_evaluation.debut)} <span aria-hidden className="inline-block rtl:-scale-x-100">→</span> {fmtDate(c.fenetre_evaluation.fin)}
                </span>
              }
            />
            <KV k={t("planning.report")} v={date(c.rapport)} />
            {c.avis_controle && <KV k={t("planning.control")} v={date(c.avis_controle)} />}
          </>
        )}
        <KV k={t("planning.board")} v={date(c.ca_vise)} />
        {!compact && <KV k={t("planning.decision")} v={date(c.decision)} />}
        <KV k={t("planning.margin")} v={<span className="num">{marge == null ? "—" : t("planning.n_days", { n: marge })}</span>} />
      </dl>

      <Charge c={c} />

      {compact ? (
        c.tensions.length > 0 && (
          <ul className="space-y-1">
            {c.contraintes
              .filter((x) => x.statut === "tension")
              .map((x) => (
                <li key={x.code} className="flex items-start gap-1.5 text-[11px] font-semibold text-status-orange">
                  <AlertTriangle className="mt-0.5 size-3 shrink-0" />
                  <span dir="auto">{x.libelle}</span>
                </li>
              ))}
          </ul>
        )
      ) : (
        <>
          {c.charge.marches.length > 0 && (
            <Disclosure title={t("planning.load_list", { n: c.charge.marches.length })} size="sm">
              <MarchesCharge items={c.charge.marches} />
            </Disclosure>
          )}
          {c.baisse.length > 0 && (
            <ul className="space-y-1.5 rounded-xl bg-muted/50 p-2.5">
              {c.baisse.map((b) => (
                <li key={`${b.code}-${b.debut}`} className="text-xs">
                  <span className="font-semibold" dir="auto">
                    {b.libelle ?? b.code}
                  </span>
                  <span className="num text-muted-foreground">
                    {b.jours != null && ` · ${t("planning.n_days", { n: b.jours })}`}
                    {b.estimee && ` · ${t("planning.estimated_dates")}`}
                  </span>
                  <EtiquetteBadge etiquette={b.etiquette} className="ms-1.5 scale-90" />
                </li>
              ))}
            </ul>
          )}
          <ul className="space-y-2 border-t pt-3">
            {c.contraintes.map((x) => (
              <Regle key={x.code} x={x} />
            ))}
          </ul>
          <Disclosure title={t("planning.score_detail")} size="sm">
            {c.score_detail.length ? (
              <ul className="space-y-1">
                {c.score_detail.map((d) => (
                  <li key={d.code} className="flex items-start justify-between gap-2 text-xs">
                    <span dir="auto">{d.libelle}</span>
                    <bdi dir="ltr" className="num shrink-0 font-bold">
                      {d.points}
                    </bdi>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-muted-foreground">{t("planning.score_full")}</p>
            )}
          </Disclosure>
        </>
      )}

      {onSelect && (
        <button
          type="button"
          onClick={onSelect}
          aria-pressed={selected}
          className={cn(
            "mt-auto inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold transition-colors",
            selected ? "bg-afi-navy text-white" : "bg-muted text-afi-navy hover:bg-accent",
          )}
        >
          <CalendarSearch className="size-3.5" /> {t("planning.show_calendar")}
        </button>
      )}
    </article>
  );
}
