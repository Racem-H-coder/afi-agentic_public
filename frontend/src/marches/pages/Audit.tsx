import { Fragment, useState } from "react";
import { useTranslation } from "react-i18next";
import { AnimatePresence, motion } from "motion/react";
import { ChevronDown, ChevronLeft, ChevronRight, DatabaseZap, Flag, Search } from "lucide-react";
import { api, type EntreeAudit } from "@/api/client";
import { useAsync } from "@/hooks/useAsync";
import { useRole } from "@/lib/role";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EASE } from "@/components/motion";
import { AutoText, EtiquetteBadge } from "../components/badges";
import { ModeBadge } from "../components/ModeBadge";
import { ErrorBox, LoadingRows, PageHeader } from "../components/common";
import { fmtDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

const TAILLE = 15;

function Row({ e }: { e: EntreeAudit }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const { sources, signalements } = e;
  return (
    <Fragment>
      <TableRow onClick={() => setOpen((o) => !o)} className={cn("cursor-pointer", open && "bg-accent/50")}>
        <TableCell className="num whitespace-nowrap font-mono text-xs">{fmtDateTime(e.horodatage)}</TableCell>
        <TableCell className="min-w-[240px]">
          <AutoText as="div" className="line-clamp-2 text-xs font-medium">
            {e.question}
          </AutoText>
          <div className="mt-1 flex flex-wrap gap-1">
            {e.from_cache && (
              <Badge variant="secondary" className="gap-1 font-normal">
                <DatabaseZap /> {t("assistant.from_cache")}
              </Badge>
            )}
            {signalements.length > 0 && (
              <Badge variant="rouge" className="gap-1 font-normal">
                <Flag /> {t("audit.signalements_n", { n: signalements.length })}
              </Badge>
            )}
          </div>
        </TableCell>
        <TableCell>
          <Badge variant="outline">{t(`langue_detectee.${e.langue}`, e.langue)}</Badge>
        </TableCell>
        <TableCell className="font-mono text-[11px]">{e.intention ?? "—"}</TableCell>
        <TableCell>
          <div className="flex flex-wrap gap-1">
            {(e.outils?.appels ?? []).map((a, i) => (
              <span key={i} className="rounded bg-muted px-1.5 py-0.5 font-mono text-[10px]">
                {a.nom}
              </span>
            ))}
          </div>
        </TableCell>
        <TableCell>
          <div className="flex flex-wrap gap-1">
            {sources
              .filter((s, i, all) => all.findIndex((x) => x.texte === s.texte && x.article === s.article) === i)
              .map((s, i) => (
                <span key={i} className="whitespace-nowrap rounded-full bg-muted/60 px-1.5 py-0.5 text-[10px] font-semibold text-afi-blue">
                  {s.article && /^\d+$/.test(s.article) ? t("article.short", { n: s.article }) : (s.article ?? s.texte ?? "").slice(0, 22)}
                </span>
              ))}
          </div>
        </TableCell>
        <TableCell>
          <ModeBadge mode={e.mode_llm} />
        </TableCell>
        <TableCell>
          <ChevronDown className={cn("size-4 text-muted-foreground transition-transform", open && "rotate-180")} />
        </TableCell>
      </TableRow>
      <AnimatePresence>
        {open && (
          <tr>
            <td colSpan={8} className="p-0">
              <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={{ duration: 0.25, ease: EASE }} className="overflow-hidden">
                <div className="grid gap-4 bg-muted/30 px-4 py-4 md:grid-cols-[2fr_1fr]">
                  <div>
                    <div className="mb-1 text-[11px] font-bold uppercase text-muted-foreground">{t("audit.reponse")}</div>
                    <AutoText as="p" className="whitespace-pre-line text-sm leading-relaxed">
                      {e.reponse}
                    </AutoText>
                  </div>
                  <div className="space-y-3">
                    <div className="flex flex-wrap gap-1">
                      {[...new Set(sources.map((s) => s.etiquette).filter(Boolean))].map((et) => (
                        <EtiquetteBadge key={et} etiquette={et} />
                      ))}
                    </div>
                    {signalements.length > 0 && (
                      <div>
                        <div className="mb-1 text-[11px] font-bold uppercase text-status-red">{t("audit.signalements")}</div>
                        <ul className="space-y-1 text-xs">
                          {signalements.map((s, i) => (
                            <li key={i} className="rounded-lg bg-status-red/5 px-2 py-1">
                              <span className="num me-2 font-mono text-[10px] text-muted-foreground">{fmtDateTime(s.horodatage)}</span>
                              <AutoText>{s.motif}</AutoText>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    {e.avertissements.length > 0 && (
                      <div>
                        <div className="mb-1 text-[11px] font-bold uppercase text-muted-foreground">{t("audit.warnings")}</div>
                        <ul className="space-y-0.5 text-xs text-muted-foreground">
                          {e.avertissements.map((a, i) => (
                            <li key={i}>
                              <AutoText>{a}</AutoText>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    <div dir="ltr" className="break-all text-start font-mono text-[10px] text-muted-foreground">
                      #{e.id} · {e.mode_llm}
                    </div>
                  </div>
                </div>
              </motion.div>
            </td>
          </tr>
        )}
      </AnimatePresence>
    </Fragment>
  );
}

export default function Audit() {
  const { t } = useTranslation();
  const role = useRole();
  const [page, setPage] = useState(1);
  const { data, error, loading, reload } = useAsync(() => api.audit({ page, taille: TAILLE, role }), [page, role]);
  const [q, setQ] = useState("");
  const pages = data ? Math.max(1, Math.ceil(data.total / data.taille)) : 1;
  // Text filter applies to the page on screen (the API paginates; it has no search parameter).
  const rows = (data?.items ?? []).filter((e) => !q || `${e.question} ${e.reponse} ${e.intention ?? ""}`.toLowerCase().includes(q.toLowerCase()));

  return (
    <div className="pb-20">
      <PageHeader
        title={t("audit.title")}
        subtitle={t("audit.subtitle")}
        actions={
          <div className="relative">
            <Search className="pointer-events-none absolute start-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("audit.search")} className="h-9 w-56 ps-8" />
          </div>
        }
      />
      {error && <ErrorBox error={error} onRetry={reload} />}
      <Card className="py-0">
        <CardContent className="px-0">
          {loading && !data ? (
            <div className="p-4">
              <LoadingRows rows={6} />
            </div>
          ) : rows.length === 0 ? (
            <p className="p-8 text-center text-sm text-muted-foreground">{t("audit.empty")}</p>
          ) : (
            <Table className={cn(loading && "opacity-60 transition-opacity")}>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead>{t("audit.col_date")}</TableHead>
                  <TableHead>{t("audit.col_question")}</TableHead>
                  <TableHead>{t("audit.col_langue")}</TableHead>
                  <TableHead>{t("audit.col_intention")}</TableHead>
                  <TableHead>{t("audit.col_outils")}</TableHead>
                  <TableHead>{t("audit.col_sources")}</TableHead>
                  <TableHead>{t("audit.col_mode")}</TableHead>
                  <TableHead className="w-6" />
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((e) => (
                  <Row key={e.id} e={e} />
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
      {data && data.total > 0 && (
        <div className="mt-4 flex items-center justify-between gap-3 text-xs text-muted-foreground">
          <span className="num">{t("audit.total", { n: data.total })}</span>
          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm" disabled={page <= 1 || loading} onClick={() => setPage((p) => p - 1)} aria-label={t("audit.prev")}>
              <ChevronLeft className="rtl:-scale-x-100" />
            </Button>
            <span className="num">{t("audit.page", { p: data.page, n: pages })}</span>
            <Button variant="outline" size="sm" disabled={page >= pages || loading} onClick={() => setPage((p) => p + 1)} aria-label={t("audit.next")}>
              <ChevronRight className="rtl:-scale-x-100" />
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
