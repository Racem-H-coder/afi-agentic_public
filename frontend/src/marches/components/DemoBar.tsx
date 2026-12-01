/**
 * « Scénarios jury » launcher. It lives in the navigation (sidebar on desktop, nav pills on mobile), so it never
 * covers page content; scenarios open in a side drawer. Data: GET /demo-scenarios — on error or empty list the
 * launcher simply does not render (the app is never blocked).
 */
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { BotMessageSquare, FileText, Gauge, Hammer, Landmark, Play, Sparkles } from "lucide-react";
import { api, type Scenario } from "@/api/client";
import { useAsync } from "@/hooks/useAsync";
import { useLocalized } from "@/lib/localized";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { joueDansLeChat, useRunScenario } from "../scenario";
import { cn } from "@/lib/utils";

const ICON: Record<Scenario["vue"], typeof Gauge> = {
  cockpit: Gauge,
  passation: Landmark,
  execution: Hammer,
  assistant: BotMessageSquare,
};
const GROUPS: Scenario["vue"][] = ["cockpit", "passation", "execution", "assistant"];
const DOT: Record<Scenario["vue"], string> = {
  cockpit: "bg-afi-coral",
  passation: "bg-afi-blue",
  execution: "bg-afi-orange",
  assistant: "bg-tag-interne",
};

export function DemoLauncher({ variant }: { variant: "sidebar" | "pill" }) {
  const { t, i18n } = useTranslation();
  const loc = useLocalized();
  const { data, error } = useAsync(() => api.demoScenarios());
  const run = useRunScenario();
  const [open, setOpen] = useState(false);
  if (error || !data?.length) return null;

  return (
    <>
      <button
        onClick={() => setOpen(true)}
        className={cn(
          "flex items-center gap-2 font-semibold transition-colors",
          variant === "sidebar"
            ? "w-full rounded-lg px-3 py-2.5 text-sm text-afi-navy hover:bg-muted/70"
            : "shrink-0 rounded-full bg-afi-navy/5 px-3 py-1.5 text-xs text-afi-navy",
        )}
      >
        <Sparkles className="size-4 text-afi-orange" />
        <span className="flex-1 text-start">{t("demo.button")}</span>
        <span className="num rounded-full bg-muted px-1.5 text-[11px]">{data.length}</span>
      </button>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent side="end" className="gap-3">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <Sparkles className="size-5 text-afi-orange" /> {t("demo.title")}
            </DialogTitle>
            <DialogDescription>{t("demo.hint")}</DialogDescription>
          </DialogHeader>
          {/* 16 scenarios: grouped by journey, in the API's order inside each group */}
          <div className="space-y-4">
            {GROUPS.map((vue) => {
              const items = data.filter((s) => s.vue === vue);
              if (!items.length) return null;
              const Icon = ICON[vue];
              return (
                <section key={vue}>
                  <h3 className="mb-1 flex items-center gap-1.5 px-2.5 text-[11px] font-bold uppercase tracking-wider text-muted-foreground">
                    <Icon className="size-3.5" /> {t(`nav.${vue}`)}
                  </h3>
                  <ul className="space-y-0.5">
                    {items.map((s) => {
                      const turns = (s.prealables?.length ?? 0) + 1;
                      const opensChat = joueDansLeChat(s) && s.vue !== "assistant";
                      // Where it lands, when that is not the group's own page: the chat (n° 15) or a printable document.
                      const Target = opensChat ? BotMessageSquare : s.ecran === "document" ? FileText : null;
                      return (
                        <li key={s.id}>
                          <button
                            onClick={() => {
                              run(s);
                              setOpen(false);
                            }}
                            className="group flex w-full items-start gap-3 rounded-xl px-2.5 py-2 text-start transition-colors hover:bg-muted/70"
                          >
                            <span className={cn("num mt-0.5 grid size-7 shrink-0 place-items-center rounded-lg text-xs font-bold text-white", DOT[s.vue] ?? "bg-afi-navy")}>{s.id}</span>
                            <span className="min-w-0 flex-1">
                              <span className="block text-[13px] font-semibold" dir="auto">
                                {loc(s.titre)}
                              </span>
                              <span className="line-clamp-2 text-[11px] text-muted-foreground" dir="auto">
                                {loc(s.descriptions, i18n.language === "fr" ? s.description : "")}
                              </span>
                              {(turns > 1 || Target) && (
                                <span className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
                                  {Target && (
                                    <span className="inline-flex items-center gap-1">
                                      <Target className="size-3" /> {joueDansLeChat(s) ? t("nav.assistant") : t("demo.document")}
                                    </span>
                                  )}
                                  {turns > 1 && <span className="rounded-full bg-afi-orange/10 px-1.5 font-semibold text-afi-orange">{t("assistant.turns", { n: turns })}</span>}
                                </span>
                              )}
                            </span>
                            <Play className="mt-1 size-3.5 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100 rtl:-scale-x-100" />
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </section>
              );
            })}
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
