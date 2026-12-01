import { useTranslation } from "react-i18next";
import { Bar, BarChart, CartesianGrid, Cell, LabelList, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { TrendingUp } from "lucide-react";
import type { Ecart } from "@/api/client";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EtiquetteBadge } from "./badges";
import { isRtl } from "@/i18n";
import { fmtDT, fmtPct } from "@/lib/format";

/** Horizontal bars of `ecart_pct` (from /kpis). Mirrors axes in RTL. */
export function EcartChart({ ecarts, reserve }: { ecarts: Ecart[]; reserve: string }) {
  const { t, i18n } = useTranslation();
  const rtl = isRtl(i18n.language);
  const data = ecarts.filter((e) => e.ecart_pct !== null).map((e) => ({ ...e, etiquette_ref: e.reference ?? `#${e.numero}` }));

  return (
    <Card className="gap-3">
      <CardHeader className="flex-row flex-wrap items-start justify-between gap-2">
        <div>
          <CardTitle className="flex items-center gap-2">
            <TrendingUp className="size-4 text-afi-teal" /> {t("cockpit.chart")}
          </CardTitle>
          <CardDescription>{t("cockpit.chart_sub")}</CardDescription>
        </div>
        <EtiquetteBadge etiquette="Indicatif" />
      </CardHeader>
      <CardContent>
        <div style={{ height: data.length * 34 + 40 }} dir="ltr">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} layout="vertical" margin={{ top: 4, right: rtl ? 8 : 48, left: rtl ? 48 : 8, bottom: 4 }} barCategoryGap={8}>
              <CartesianGrid horizontal={false} strokeDasharray="3 3" stroke="#dde5ec" />
              <XAxis
                type="number"
                reversed={rtl}
                /* round outer bounds to multiples of 20 with room for the labels */
                domain={[(min: number) => Math.floor((Math.min(min, 0) - 12) / 20) * 20, (max: number) => Math.ceil((Math.max(max, 0) + 12) / 20) * 20]}
                allowDecimals={false}
                tickFormatter={(v: number) => `${v > 0 ? "+" : ""}${v} %`}
                tick={{ fontSize: 11, fill: "#5b6b7c" }}
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                type="category"
                dataKey="etiquette_ref"
                orientation={rtl ? "right" : "left"}
                width={64}
                tick={{ fontSize: 11, fill: "#17598b", fontWeight: 700, fontFamily: "monospace" }}
                axisLine={false}
                tickLine={false}
              />
              <ReferenceLine x={0} stroke="#17598b" strokeOpacity={0.5} />
              <Tooltip
                cursor={{ fill: "rgba(4,180,227,0.08)" }}
                content={({ active, payload }) => {
                  if (!active || !payload?.length) return null;
                  const e = payload[0].payload as Ecart;
                  return (
                    <div dir={rtl ? "rtl" : "ltr"} className="max-w-xs rounded-xl bg-card p-3 text-xs shadow-xl ring-1 ring-black/5">
                      <div className="mb-1 font-mono font-bold text-afi-blue">{e.reference}</div>
                      <p dir="auto" className="mb-2 line-clamp-2 text-muted-foreground">
                        {e.objet}
                      </p>
                      <div className="grid grid-cols-2 gap-x-3 gap-y-0.5">
                        <span>{t("cockpit.chart_estime")}</span>
                        <b className="num text-end">{fmtDT(e.estime_dt)}</b>
                        <span>{t("cockpit.chart_attribue")}</span>
                        <b className="num text-end">{fmtDT(e.attribue_dt)}</b>
                        <span>{t("cockpit.chart_ecart")}</span>
                        <b className={`num text-end ${(e.ecart_pct ?? 0) > 0 ? "text-status-red" : "text-status-green"}`}>{fmtPct(e.ecart_pct, 1, true)}</b>
                      </div>
                      {e.procedure_plan && e.procedure_suivi && e.procedure_plan !== e.procedure_suivi && (
                        <p className="mt-2 rounded bg-afi-yellow/20 px-2 py-1 text-afi-orange">
                          {t(`procedure.${e.procedure_plan}`)} → {t(`procedure.${e.procedure_suivi}`)}
                        </p>
                      )}
                    </div>
                  );
                }}
              />
              <Bar dataKey="ecart_pct" radius={4} animationDuration={900} animationEasing="ease-out">
                {data.map((e, i) => (
                  <Cell key={i} fill={(e.ecart_pct ?? 0) > 0 ? "#e94e1b" : "#008d36"} fillOpacity={0.9} />
                ))}
                <LabelList
                  dataKey="ecart_pct"
                  content={(p) => {
                    // recharts 3 passes the bar geometry in `viewBox` (older versions: top-level x/y/width/height)
                    const vb = ((p as { viewBox?: Record<string, number> }).viewBox ?? p) as Record<string, unknown>;
                    const x = Number(vb.x), w = Number(vb.width), y = Number(vb.y), h = Number(vb.height), v = Number(p.value);
                    if (![x, w, y, h, v].every(Number.isFinite)) return null;
                    // Label sits past the bar's outer end, whatever the sign and the direction
                    const growsRight = v > 0 !== rtl;
                    const lx = growsRight ? Math.max(x, x + w) + 6 : Math.min(x, x + w) - 6;
                    return (
                      <text x={lx} y={y + h / 2} dy={4} textAnchor={growsRight ? "start" : "end"} fontSize={11} fontWeight={700} fill="#0f2338">
                        {fmtPct(v, 0, true)}
                      </text>
                    );
                  }}
                />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
        <p dir="auto" className="mt-2 text-[11px] italic text-muted-foreground">
          {reserve}
        </p>
      </CardContent>
    </Card>
  );
}
