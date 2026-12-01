/**
 * Month × tranche calendar of the evaluation windows (GET /planning). Everything shown comes from the response: the
 * count per cell, the reference load of each tranche (`charge_reference`), the « above the reference » flag, the excluded months,
 * the slow-down periods and the board meetings. The shade only draws the ratio count / reference.
 */
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { AlertTriangle, Diamond } from "lucide-react";
import type { MoisPlanning, Occupation, PlanningAnnuel, Tranche } from "@/api/client";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { fmtDate, fmtMonth, fmtRef } from "@/lib/format";
import { cn } from "@/lib/utils";
import { EtiquetteBadge } from "./badges";
import { MarchesCharge } from "./MarchesCharge";

export const TRANCHES: Tranche[] = ["consultation", "simplifiee", "appel_offres"];

const HATCH = "repeating-linear-gradient(135deg, color-mix(in srgb, var(--tag-indicatif) 24%, transparent) 0 3px, transparent 3px 8px)";
const CROSS = "linear-gradient(to top right, transparent calc(50% - 1px), var(--tag-indicatif) 50%, transparent calc(50% + 1px))";

/** Background of a cell: darker as the count gets closer to the reference returned by the back-end. */
function shade(n: number, reference: number, above: boolean) {
  if (!n) return undefined;
  const ratio = reference > 0 ? Math.min(n / reference, 1) : 1;
  const color = above ? "var(--status-orange)" : "var(--afi-blue)";
  return `color-mix(in srgb, ${color} ${Math.round(8 + ratio * (above ? 30 : 26))}%, white)`;
}

export interface Selection {
  mois: string;
  tranche: Tranche;
}

export function PlanningCalendar({ data, selected }: { data: PlanningAnnuel; selected?: Selection }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState<{ m: MoisPlanning; tranche: Tranche }>();
  const byId = new Map<string, Occupation>(data.occupations.map((o) => [o.id, o]));
  const periodes = (m: MoisPlanning) => data.periodes_baisse.filter((p) => m.baisse.includes(p.code));
  const seances = (m: MoisPlanning) => data.ca.filter((d) => d.startsWith(`${m.mois}-`));
  const slow = [...new Map(data.periodes_baisse.map((p) => [p.code, p])).values()];
  const excluded = data.mois.filter((m) => m.exclu);

  return (
    <div className="space-y-3">
      <div className="overflow-x-auto rounded-2xl bg-card py-2 shadow-sm ring-1 ring-black/5" data-calendar>
        <table className="w-full min-w-[820px] table-fixed border-separate border-spacing-1 text-center">
          <thead>
            <tr>
              <th className="sticky start-0 z-10 w-28 bg-card shadow-[0_0_0_4px_var(--card)] text-start text-[11px] font-bold uppercase text-muted-foreground sm:w-44">{t("planning.tranche")}</th>
              {data.mois.map((m) => {
                const ca = seances(m);
                const baisse = periodes(m);
                const picked = selected?.mois === m.mois;
                return (
                  <th
                    key={m.mois}
                    data-mois={m.mois}
                    title={[m.exclu ? t("planning.excluded") : "", ...baisse.map((p) => p.libelle ?? p.code), ...ca.map((d) => `${t("planning.ca")} ${fmtDate(d)}`)].filter(Boolean).join(" · ") || undefined}
                    className={cn("rounded-md px-0.5 py-1.5 align-top text-xs font-bold text-afi-navy", picked && "bg-afi-navy text-white")}
                    style={baisse.length ? { backgroundImage: HATCH } : undefined}
                  >
                    <span className={cn("block truncate", m.exclu && "text-muted-foreground line-through")}>{fmtMonth(m.mois, "short", false)}</span>
                    <span className="flex h-3.5 items-center justify-center gap-0.5">
                      {ca.map((d) => (
                        <Diamond key={d} data-ca={d} aria-label={`${t("planning.ca")} ${fmtDate(d)}`} className={cn("size-3 fill-current", picked ? "text-afi-yellow" : "text-tag-interne")} />
                      ))}
                    </span>
                    {(m.exclu || baisse.length > 0) && (
                      <span className={cn("block text-[9px] font-semibold leading-tight", picked ? "text-white" : m.etiquette === "Interne AFI" ? "text-tag-interne" : "text-tag-indicatif")} data-mois-etiquette={m.etiquette}>
                        [{t(`etiquette.${m.etiquette}`, m.etiquette)}]
                      </span>
                    )}
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {TRANCHES.map((tr) => (
              <tr key={tr}>
                <th className="sticky start-0 z-10 bg-card pe-1 shadow-[0_0_0_4px_var(--card)] text-start text-xs font-semibold leading-tight text-secondary-foreground">
                  {t(`planning.tranches.${tr}`)}
                  <span className="num block text-[10px] font-normal text-muted-foreground" data-reference={tr}>
                    {t("planning.ref_short", { n: fmtRef(data.charge_max_commission[tr]) })}
                  </span>
                </th>
                {data.mois.map((m) => {
                  const n = m.charge[tr] ?? 0;
                  const above = m.au_dela_du_maximum.includes(tr);
                  const picked = selected?.mois === m.mois && selected.tranche === tr;
                  const label = t("planning.cell", { tranche: t(`planning.tranches.${tr}`), mois: fmtMonth(m.mois), n, max: fmtRef(data.charge_max_commission[tr]) });
                  return (
                    <td key={m.mois} className="p-0">
                      <button
                        type="button"
                        data-cell={`${tr}:${m.mois}`}
                        data-above={above || undefined}
                        data-selected={picked || undefined}
                        onClick={() => setOpen({ m, tranche: tr })}
                        title={[label, above ? t("planning.above") : "", m.exclu ? t("planning.excluded") : ""].filter(Boolean).join(" · ")}
                        aria-label={label}
                        className={cn(
                          "relative grid h-12 w-full place-items-center rounded-md bg-muted/40 text-base ring-inset transition hover:brightness-95",
                          picked ? "font-bold ring-4 ring-afi-navy" : above ? "font-bold ring-2 ring-status-orange" : "ring-1 ring-black/5",
                          !n && "text-muted-foreground/60",
                        )}
                        style={{ backgroundColor: shade(n, data.charge_max_commission[tr] ?? 0, above), backgroundImage: [m.exclu ? CROSS : "", m.baisse.length ? HATCH : ""].filter(Boolean).join(", ") || undefined }}
                      >
                        <span className="num">{n}</span>
                        {above && <AlertTriangle className="absolute end-0.5 top-0.5 size-3 text-status-orange" />}
                      </button>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {selected && <p className="text-[11px] text-muted-foreground" data-note-selection>{t("planning.selected_note")}</p>}

      <ul className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[11px] text-muted-foreground" aria-label={t("planning.legend")}>
        <li className="flex items-center gap-1.5">
          <span className="flex" aria-hidden>
            {[1, 2, 3].map((i) => (
              <span key={i} className="size-3.5 border border-black/5" style={{ backgroundColor: shade(i, 3, false) }} />
            ))}
          </span>
          {t("planning.legend_load")}
        </li>
        <li className="flex items-center gap-1.5">
          <span className="grid size-4 place-items-center rounded-sm ring-2 ring-status-orange" style={{ backgroundColor: shade(1, 1, true) }}>
            <AlertTriangle className="size-2.5 text-status-orange" />
          </span>
          {t("planning.above")}
        </li>
        <li className="flex items-center gap-1.5">
          <span className="size-4 rounded-sm bg-muted/40 ring-1 ring-black/10" style={{ backgroundImage: HATCH }} aria-hidden />
          <span data-baisses>
            {t("planning.slow")}
            {slow.length > 0 && " : "}
            {slow.map((p, i) => (
              <span key={p.code}>
                {i > 0 && " · "}
                {p.libelle ?? p.code}{" "}
                <span className="num">
                  ({fmtDate(p.debut)} <span aria-hidden className="inline-block rtl:-scale-x-100">→</span> {fmtDate(p.fin)})
                </span>
              </span>
            ))}
          </span>
          <EtiquetteBadge etiquette={slow[0]?.etiquette ?? data.etiquette} />
        </li>
        <li className="flex items-center gap-1.5">
          <Diamond className="size-3 fill-current text-tag-interne" /> {t("planning.ca")}
        </li>
        {excluded.length > 0 && (
          <li className="flex items-center gap-1.5">
            <span className="size-4 rounded-sm bg-muted/40 ring-1 ring-black/10" style={{ backgroundImage: CROSS }} aria-hidden />
            {t("planning.excluded")} : {excluded.map((m) => fmtMonth(m.mois, "long", false)).join(", ")}
            <EtiquetteBadge etiquette={data.mois_exclus_etiquette} />
          </li>
        )}
        <li className="flex items-center gap-1.5">
          <span className="size-4 rounded-sm ring-4 ring-inset ring-afi-navy" aria-hidden /> {t("planning.selected")}
        </li>
      </ul>

      {/* Where each reference comes from, with the label the back-end gives it */}
      <ul className="space-y-1 text-[11px] text-muted-foreground" data-references>
        {TRANCHES.map((tr) => {
          const r = data.charge_reference[tr];
          return (
            r && (
              <li key={tr} className="flex flex-wrap items-center gap-1.5">
                <b className="text-secondary-foreground">{t(`planning.tranches.${tr}`)}</b>
                <span>{t(`planning.origin_${r.origine}`, { n: fmtRef(r.valeur), annee: r.annee, mois: r.mois_au_dessus })}</span>
                <EtiquetteBadge etiquette={r.etiquette} className="scale-90" />
              </li>
            )
          );
        })}
      </ul>

      <Dialog open={!!open} onOpenChange={(o) => !o && setOpen(undefined)}>
        <DialogContent className="max-w-2xl">
          {open && (
            <>
              <DialogHeader>
                <DialogTitle>{t("planning.list_title", { tranche: t(`planning.tranches.${open.tranche}`), mois: fmtMonth(open.m.mois) })}</DialogTitle>
                <DialogDescription>
                  <bdi dir="ltr" className="num">
                    {open.m.charge[open.tranche] ?? 0} / {fmtRef(data.charge_max_commission[open.tranche])}
                  </bdi>
                  {open.m.au_dela_du_maximum.includes(open.tranche) && <span className="ms-2 font-semibold text-status-orange">{t("planning.above")}</span>}
                </DialogDescription>
              </DialogHeader>
              <MarchesCharge items={(open.m.marches[open.tranche] ?? []).map((id) => byId.get(id) ?? id)} />
            </>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
