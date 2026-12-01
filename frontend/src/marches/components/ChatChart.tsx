/**
 * Explanatory chart of a chat answer (`ReponseChat.graphique`). Series, labels, explanation and source come from the
 * backend in the language of the answer; the front only draws them. Lazy-loaded (recharts is heavy).
 */
import { useTranslation } from "react-i18next";
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { GraphiqueChat } from "@/api/client";
import { isRtl } from "@/i18n";
import { fmtNumber, keepDigitGroups } from "@/lib/format";
import { EtiquetteBadge } from "./badges";

const COLORS = ["#17598b", "#2c89aa", "#e94e1b", "#008d36", "#ce651b"];
const TICK = { fontSize: 11, fill: "#5b6b7c" };
const color = (i: number) => COLORS[i % COLORS.length];
const fmt = (v: unknown) => (typeof v === "number" ? fmtNumber(v, Number.isInteger(v) ? 0 : 3) : String(v ?? "—"));
const compact = (v: number) => new Intl.NumberFormat("fr-FR", { notation: "compact", maximumFractionDigits: 1 }).format(v);

type Payload = readonly { name?: unknown; value?: unknown; payload?: { x?: unknown } }[];

export default function ChatChart({ graphique: g }: { graphique: GraphiqueChat }) {
  const { i18n } = useTranslation();
  // Axes follow the interface direction; texts pick their own with dir="auto".
  const rtl = isRtl(i18n.language);
  const data = g.donnees;
  const unite = g.unite ? ` ${g.unite}` : "";
  // Long category names (statuses, natures) read better on horizontal bars.
  const horizontal = g.type === "bar" && data.some((d) => String(d.x).length > 12);

  const tooltip = (
    <Tooltip
      cursor={{ fill: "rgba(4,180,227,0.08)" }}
      content={({ active, payload }) => {
        const rows = payload as unknown as Payload | undefined;
        if (!active || !rows?.length) return null;
        return (
          <div dir={rtl ? "rtl" : "ltr"} className="rounded-xl bg-card p-2.5 text-xs shadow-xl ring-1 ring-black/5">
            <div dir="auto" className="mb-1 font-bold text-afi-navy">
              {String(rows[0].payload?.x ?? "")}
            </div>
            {rows.map((r, i) => (
              <div key={i} className="flex justify-between gap-3">
                {g.type !== "pie" && <span>{String(r.name)}</span>}
                <b className="num">
                  {fmt(r.value)}
                  {unite}
                </b>
              </div>
            ))}
          </div>
        );
      }}
    />
  );
  const grid = <CartesianGrid vertical={horizontal} horizontal={!horizontal} strokeDasharray="3 3" stroke="#dde5ec" />;
  const category = { dataKey: "x", type: "category" as const, tick: TICK, axisLine: false, tickLine: false };
  const number = { type: "number" as const, tick: TICK, tickFormatter: compact, allowDecimals: false, axisLine: false, tickLine: false };
  const margin = { top: 8, right: 12, left: 4, bottom: 0 };

  return (
    <figure dir={rtl ? "rtl" : "ltr"} className="mt-3 w-[min(640px,68vw)] max-w-full rounded-xl bg-muted/30 p-3 ring-1 ring-black/5">
      <figcaption className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <div dir="auto" className="text-sm font-bold text-afi-navy">
            {keepDigitGroups(g.titre)}
          </div>
          {g.sous_titre && (
            <div dir="auto" className="text-[11px] text-muted-foreground">
              {keepDigitGroups(g.sous_titre)}
            </div>
          )}
        </div>
        <EtiquetteBadge etiquette={g.etiquette} />
      </figcaption>

      {g.type !== "pie" && (
        <div dir="auto" className="mt-2 text-[11px] font-semibold text-muted-foreground">
          {horizontal ? g.axe_x : g.axe_y}
        </div>
      )}
      <div dir="ltr" style={{ height: horizontal ? data.length * 32 + 40 : 240 }}>
        <ResponsiveContainer width="100%" height="100%">
          {g.type === "pie" ? (
            <PieChart>
              {tooltip}
              <Pie data={data} dataKey={g.series[0]?.cle ?? ""} nameKey="x" innerRadius={50} outerRadius={95} paddingAngle={2}>
                {data.map((_, i) => (
                  <Cell key={i} fill={color(i)} />
                ))}
              </Pie>
            </PieChart>
          ) : g.type === "line" ? (
            <LineChart data={data} margin={margin}>
              {grid}
              <XAxis {...category} reversed={rtl} />
              <YAxis {...number} orientation={rtl ? "right" : "left"} width={48} />
              {tooltip}
              {g.series.map((s, i) => (
                <Line key={s.cle} dataKey={s.cle} name={s.libelle} stroke={color(i)} strokeWidth={2.5} dot={{ r: 3 }} />
              ))}
            </LineChart>
          ) : (
            <BarChart data={data} layout={horizontal ? "vertical" : "horizontal"} margin={margin}>
              {grid}
              {horizontal ? <XAxis {...number} reversed={rtl} /> : <XAxis {...category} reversed={rtl} />}
              {horizontal ? <YAxis {...category} orientation={rtl ? "right" : "left"} width={130} interval={0} /> : <YAxis {...number} orientation={rtl ? "right" : "left"} width={40} />}
              {tooltip}
              {g.series.map((s, i) => (
                <Bar key={s.cle} dataKey={s.cle} name={s.libelle} fill={color(i)} radius={4} />
              ))}
            </BarChart>
          )}
        </ResponsiveContainer>
      </div>
      {g.type !== "pie" && (
        <div dir="auto" className="text-center text-[11px] font-semibold text-muted-foreground">
          {horizontal ? g.axe_y : g.axe_x}
        </div>
      )}

      {/* Legend: the slices of a pie, or the series when there are several */}
      {(g.type === "pie" || g.series.length > 1) && (
        <ul className="mt-2 flex flex-wrap justify-center gap-x-4 gap-y-1 text-[11px]">
          {(g.type === "pie" ? data.map((d) => `${d.x} : ${fmt(d[g.series[0]?.cle ?? ""])}${unite}`) : g.series.map((s) => s.libelle)).map((label, i) => (
            <li key={i} className="flex items-center gap-1.5">
              <span className="size-2.5 rounded-full" style={{ background: color(i) }} />
              <span dir="auto">{label}</span>
            </li>
          ))}
        </ul>
      )}

      <p dir="auto" className="mt-2 border-t border-black/5 pt-2 text-xs leading-relaxed">
        {keepDigitGroups(g.explication)}
      </p>
      <p dir="auto" className="mt-1 text-[11px] italic text-muted-foreground">
        {keepDigitGroups(g.source)}
      </p>
    </figure>
  );
}
