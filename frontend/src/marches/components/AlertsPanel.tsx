import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { AnimatePresence, motion } from "motion/react";
import { ArrowUpRight, BellRing, ChevronRight } from "lucide-react";
import type { Alerte } from "@/api/client";
import { useLocalized } from "@/lib/localized";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { alertRef } from "../alertRef";
import { AutoText, NiveauBadge, type Niveau } from "./badges";
import { RegleDetails } from "./RegleDetails";
import { EASE } from "@/components/motion";
import { cn } from "@/lib/utils";

const ROW_TINT: Record<Niveau, string> = {
  rouge: "before:bg-status-red",
  orange: "before:bg-status-orange",
  info: "before:bg-status-green",
};

export function AlertDetail({ alerte, onClose }: { alerte: Alerte | null; onClose: () => void }) {
  const { t } = useTranslation();
  const loc = useLocalized();
  return (
    <Dialog open={!!alerte} onOpenChange={(o) => !o && onClose()}>
      <DialogContent side="end">
        {alerte && (
          <>
            <DialogHeader>
              <div className="flex flex-wrap items-center gap-2">
                <NiveauBadge niveau={alerte.niveau} />
                <span className="font-mono text-xs text-muted-foreground">{alerte.code}</span>
              </div>
              <DialogTitle>
                {t(`alert_code.${alerte.code}`, alerte.code)} {alertRef(alerte, t) && <span className="num text-afi-blue">· {alertRef(alerte, t)}</span>}
              </DialogTitle>
              {alerte.objet && (
                <DialogDescription asChild>
                  <AutoText as="p" className="text-sm leading-relaxed">
                    {alerte.objet}
                  </AutoText>
                </DialogDescription>
              )}
            </DialogHeader>
            <AutoText as="p" className="rounded-lg border-s-4 border-afi-sky bg-accent px-3 py-2 text-sm leading-relaxed">
              {loc(alerte.messages, alerte.message)}
            </AutoText>
            <div>
              <h4 className="mb-2 text-sm font-bold text-afi-navy">{t("regle.title")}</h4>
              {alerte.regle ? <RegleDetails regle={alerte.regle} /> : <p className="text-sm text-muted-foreground">{t("regle.no_rule")}</p>}
            </div>
            {alerte.reference && (
              <Button asChild variant="outline" className="mt-auto">
                <Link to={`/pilot/marche?ref=${encodeURIComponent(alerte.reference)}`} onClick={onClose}>
                  {t("cockpit.open_fiche")} <ArrowUpRight className="rtl:-scale-x-100" />
                </Link>
              </Button>
            )}
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}

export function AlertsPanel({ alertes, highlight = [], className }: { alertes: Alerte[]; highlight?: string[]; className?: string }) {
  const { t } = useTranslation();
  const loc = useLocalized();
  const [filtre, setFiltre] = useState<Niveau | "all" | "plan">("all");
  const [open, setOpen] = useState<Alerte | null>(null);
  const counts = useMemo(
    () => ({
      all: alertes.length,
      rouge: alertes.filter((a) => a.niveau === "rouge").length,
      orange: alertes.filter((a) => a.niveau === "orange").length,
      info: alertes.filter((a) => a.niveau === "info").length,
      plan: alertes.filter((a) => a.code === "PLAN_NON_LANCE").length,
    }),
    [alertes],
  );
  const shown = filtre === "all" ? alertes : alertes.filter((a) => (filtre === "plan" ? a.code === "PLAN_NON_LANCE" : a.niveau === filtre));
  const hl = (a: Alerte) => !!a.reference && highlight.includes(a.reference);

  return (
    <Card className={cn("gap-3", className)} id="alertes">
      <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
        <div>
          <CardTitle className="flex items-center gap-2">
            <BellRing className="size-4 text-afi-coral" /> {t("cockpit.alerts")}
          </CardTitle>
          <CardDescription>{t("cockpit.alerts_sub")}</CardDescription>
        </div>
        <div className="flex flex-wrap gap-1">
          {(["all", "rouge", "orange", "info", "plan"] as const).map((f) => (
            <button
              key={f}
              onClick={() => setFiltre(f)}
              className={cn(
                "relative rounded-full px-2.5 py-1 text-[11px] font-semibold transition-colors",
                filtre === f ? "text-white" : "bg-muted text-muted-foreground hover:text-afi-navy",
              )}
            >
              {filtre === f && (
                <motion.span
                  layoutId="alert-filter"
                  className={cn(
                    "absolute inset-0 rounded-full",
                    f === "rouge" ? "bg-status-red" : f === "orange" ? "bg-status-orange" : f === "plan" ? "bg-tag-interne" : f === "info" ? "bg-status-green" : "bg-afi-navy",
                  )}
                  transition={{ type: "spring", stiffness: 500, damping: 38 }}
                />
              )}
              <span className="relative">
                {t(f === "plan" ? "cockpit.plan_filtre" : `niveau.${f}`)} <span className="num opacity-80">{counts[f]}</span>
              </span>
            </button>
          ))}
        </div>
      </CardHeader>
      <CardContent className="px-0">
        {shown.length === 0 ? (
          <p className="px-5 py-6 text-center text-sm text-muted-foreground">{t("cockpit.no_alert")}</p>
        ) : (
          <>
            {/* Desktop table */}
            <div className="hidden max-h-[440px] overflow-y-auto md:block">
              <Table>
                <TableHeader className="sticky top-0 z-10 backdrop-blur">
                  <TableRow className="hover:bg-transparent">
                    <TableHead className="w-28">{t("cockpit.col_niveau")}</TableHead>
                    <TableHead>{t("cockpit.col_type")}</TableHead>
                    <TableHead>{t("cockpit.col_ref")}</TableHead>
                    <TableHead>{t("cockpit.col_message")}</TableHead>
                    <TableHead className="w-6" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  <AnimatePresence initial={false}>
                    {shown.map((a, i) => (
                      <motion.tr
                        key={`${a.code}-${a.reference ?? a.plan_numero}-${i}`}
                        layout
                        initial={{ opacity: 0, y: 6 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0 }}
                        transition={{ duration: 0.25, ease: EASE, delay: Math.min(i * 0.02, 0.3) }}
                        onClick={() => setOpen(a)}
                        className={cn(
                          "cursor-pointer border-b transition-colors hover:bg-accent/70",
                          hl(a) && "bg-status-red/5 outline outline-2 -outline-offset-2 outline-status-red/40",
                        )}
                      >
                        <TableCell className={cn("relative ps-4", "before:absolute before:inset-y-1.5 before:start-0 before:w-[3px] before:rounded-full", ROW_TINT[a.niveau])}>
                          <NiveauBadge niveau={a.niveau} />
                        </TableCell>
                        <TableCell className="whitespace-nowrap text-xs font-semibold">{t(`alert_code.${a.code}`, a.code)}</TableCell>
                        <TableCell className="num whitespace-nowrap font-mono text-xs font-bold text-afi-blue">{alertRef(a, t) ?? "—"}</TableCell>
                        <TableCell className="w-full min-w-[240px] max-w-0 whitespace-normal">
                          <AutoText as="div" className="line-clamp-2 text-xs leading-relaxed">
                            {loc(a.messages, a.message)}
                          </AutoText>
                          {a.objet && (
                            <AutoText as="div" className="mt-0.5 truncate text-[11px] text-muted-foreground">
                              {a.objet}
                            </AutoText>
                          )}
                        </TableCell>
                        <TableCell>
                          <ChevronRight className="size-4 text-muted-foreground rtl:-scale-x-100" />
                        </TableCell>
                      </motion.tr>
                    ))}
                  </AnimatePresence>
                </TableBody>
              </Table>
            </div>
            {/* Mobile cards */}
            <ul className="space-y-2 px-3 md:hidden">
              {shown.map((a, i) => (
                <li key={`${a.code}-${a.reference ?? a.plan_numero}-${i}`}>
                  <button
                    onClick={() => setOpen(a)}
                    className={cn(
                      "relative w-full overflow-hidden rounded-xl bg-muted/40 p-3 text-start transition active:scale-[0.99]",
                      "before:absolute before:inset-y-0 before:start-0 before:w-1",
                      ROW_TINT[a.niveau],
                      hl(a) && "ring-2 ring-status-red/40",
                    )}
                  >
                    <div className="mb-1 flex items-center justify-between gap-2">
                      <NiveauBadge niveau={a.niveau} />
                      <span className="num font-mono text-xs font-bold text-afi-blue">{alertRef(a, t)}</span>
                    </div>
                    <div className="text-xs font-semibold">{t(`alert_code.${a.code}`, a.code)}</div>
                    <AutoText as="p" className="mt-1 line-clamp-3 text-xs text-muted-foreground">
                      {loc(a.messages, a.message)}
                    </AutoText>
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </CardContent>
      <AlertDetail alerte={open} onClose={() => setOpen(null)} />
    </Card>
  );
}
