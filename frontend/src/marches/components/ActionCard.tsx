/**
 * Write PROPOSED by the assistant (`ReponseChat.action_proposee`): nothing is recorded until an administrator confirms.
 * The front only ever sends the action id back, never the data. The PIN is asked when « Confirm » or « Undo » is
 * clicked, held in memory for that single request and never stored. Titles, summary (« before → after »), rule checks
 * and messages come from the backend.
 */
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { AlertTriangle, ArrowRight, CalendarDays, Check, ClipboardPen, ExternalLink, Loader2, Undo2, X } from "lucide-react";
import { api, ApiError, type ActionProposee, type ResultatAction } from "@/api/client";
import { Button } from "@/components/ui/button";
import { fmtDateTime, keepDigitGroups } from "@/lib/format";
import { useRole } from "@/lib/role";
import { cn } from "@/lib/utils";
import { Markdown } from "./Markdown";
import { PinDialog } from "./PinDialog";
import { useValeurChamp } from "./SaisieAssistant";

type Geste = "executer" | "annuler" | "revenir";

/** One translated message per refusal of the admin routes. */
function errorKey(e: unknown, isAdmin: boolean) {
  const status = e instanceof ApiError ? e.status : 0;
  const detail = e instanceof Error ? e.message : "";
  if (e instanceof ApiError && e.retryAfter) return null; // rate limit: the client's message says how long to wait
  if (status === 403) return isAdmin ? "action.err_403_pin" : "action.err_403_role";
  // 409 covers three cases, told apart by the backend's own wording.
  if (status === 409) return /expir/i.test(detail) ? "action.err_409_expired" : /chang/i.test(detail) ? "action.err_409_changed" : "action.err_409_done";
  return [401, 404, 429, 503].includes(status) ? `action.err_${status}` : null;
}

/** A modification, field by field: « before → after ». A change of the official subject is flagged in red. */
function Changements({ avant, donnees }: { avant: Record<string, unknown>; donnees: Record<string, unknown> }) {
  const { t } = useTranslation();
  const valeur = useValeurChamp();
  const vide = <span className="italic text-muted-foreground">{t("action.vide")}</span>;
  // `avant` lists exactly the modified fields; the subject comes first.
  const champs = Object.keys(avant).sort((x, y) => Number(y === "objet") - Number(x === "objet"));
  return (
    <ul className="space-y-2">
      {champs.map((c) => {
        const officiel = c === "objet";
        return (
          <li key={c} data-champ={c} className={cn("rounded-lg p-2.5 ring-1", officiel ? "bg-status-red/[0.07] ring-status-red/40" : "bg-card ring-black/5")}>
            {officiel && (
              <p className="mb-1.5 flex items-center gap-1.5 text-xs font-bold text-status-red">
                <AlertTriangle className="size-4 shrink-0" /> {t("action.objet_officiel")}
              </p>
            )}
            <div className="text-[11px] font-bold text-muted-foreground">{t(`action.champ.${c}`, c)}</div>
            <div className="num mt-0.5 flex flex-wrap items-center gap-2">
              <span className="text-muted-foreground">{valeur(c, avant[c]) ?? vide}</span>
              <ArrowRight className="size-3.5 shrink-0 text-muted-foreground rtl:-scale-x-100" />
              <span className={cn("font-semibold", officiel && "text-status-red")}>{valeur(c, donnees[c]) ?? vide}</span>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

export function ActionCard({ proposition }: { proposition: ActionProposee }) {
  const { t } = useTranslation();
  const role = useRole();
  const isAdmin = role === "admin_juridique";
  const [result, setResult] = useState<ResultatAction>();
  const [busy, setBusy] = useState<Geste>();
  const [error, setError] = useState<string>();
  const [asking, setAsking] = useState<"executer" | "revenir">();
  // After a confirmation the backend may have completed the action (reference of a new contract).
  const a = result?.action ?? proposition;
  const statut = result?.statut ?? "proposee";
  const reference = typeof a.donnees.reference === "string" ? a.donnees.reference : null;

  const run = async (geste: Geste, pin?: string) => {
    setError(undefined);
    setBusy(geste);
    try {
      setResult(await api.action[geste](a.id, { role, pin }));
    } catch (e) {
      const key = errorKey(e, isAdmin);
      const message = (e as Error).message;
      setError(key ? t(key) : e instanceof ApiError && e.retryAfter ? message : `${t("action.err_other")} ${message}`);
    } finally {
      setBusy(undefined);
    }
  };
  // Writes need the PIN. Other roles are sent as they are: the backend refuses them.
  const write = (geste: "executer" | "revenir") => (isAdmin ? setAsking(geste) : void run(geste));

  const icon = (geste: Geste, Icon: typeof Check) => (busy === geste ? <Loader2 className="animate-spin" /> : <Icon />);

  return (
    <section className={cn("mt-2 w-[min(640px,68vw)] max-w-full rounded-xl p-3 ring-1", statut === "executee" ? "bg-status-green/[0.05] ring-status-green/25" : "bg-muted/30 ring-black/10")}>
      <header className="flex flex-wrap items-start justify-between gap-2">
        <h4 dir="auto" className="flex min-w-0 items-center gap-1.5 text-sm font-bold text-afi-navy">
          <ClipboardPen className="size-4 shrink-0 text-afi-teal" /> {keepDigitGroups(a.titre)}
        </h4>
        {statut === "executee" && <span className="rounded-full bg-tag-interne/10 px-2.5 py-0.5 text-[11px] font-bold text-tag-interne ring-1 ring-tag-interne/25">{t("action.badge")}</span>}
      </header>

      <div dir="auto" className={cn("mt-2 text-[13px]", (statut === "annulee" || statut === "revenue") && "text-muted-foreground line-through")}>
        {a.type === "modifier_marche" && a.avant ? <Changements avant={a.avant} donnees={a.donnees} /> : <Markdown text={a.resume} />}
      </div>

      {a.controles.length > 0 && (
        <div className="mt-3 rounded-lg bg-status-orange/[0.09] p-3 ring-1 ring-status-orange/30">
          <div className="mb-1.5 flex items-center gap-1.5 text-xs font-bold text-status-orange">
            <AlertTriangle className="size-4" /> {t("action.controls")}
          </div>
          <ul className="list-disc space-y-1 ps-5 text-xs text-foreground">
            {a.controles.map((c, i) => (
              <li key={i} dir="auto">
                {keepDigitGroups(c)}
              </li>
            ))}
          </ul>
        </div>
      )}

      {statut === "proposee" && (
        <p className="mt-2 text-[11px] text-muted-foreground">
          {t("action.pending")} <span className="num">{fmtDateTime(a.expire_a)}</span>
        </p>
      )}
      {result && (
        <p dir="auto" role="status" className="mt-2 text-xs font-semibold">
          {keepDigitGroups(result.message)}
        </p>
      )}
      {error && (
        <p dir="auto" role="alert" className="mt-2 text-xs font-semibold text-status-red">
          {error}
        </p>
      )}

      <div className="mt-3 flex flex-wrap gap-2">
        {statut === "proposee" && (
          <>
            <Button size="sm" variant="brand" disabled={!!busy} onClick={() => write("executer")}>
              {icon("executer", Check)} {t("action.confirm")}
            </Button>
            <Button size="sm" variant="outline" disabled={!!busy} onClick={() => run("annuler")}>
              {icon("annuler", X)} {t("action.cancel")}
            </Button>
          </>
        )}
        {statut === "executee" && (
          <>
            <Button size="sm" variant="outline" disabled={!!busy} onClick={() => write("revenir")}>
              {icon("revenir", Undo2)} {t("action.undo")}
            </Button>
            {a.type === "ajouter_plan" && (
              <Button asChild size="sm" variant="ghost">
                <Link to="/planning" target="_blank">
                  <CalendarDays /> {t("planning.open")}
                </Link>
              </Button>
            )}
            {reference && (
              <Button asChild size="sm" variant="ghost">
                <Link to={`/pilot/marche?ref=${encodeURIComponent(reference)}`} target="_blank">
                  <ExternalLink /> {t("cockpit.open_fiche")}
                </Link>
              </Button>
            )}
          </>
        )}
      </div>

      <PinDialog
        open={!!asking}
        onClose={() => setAsking(undefined)}
        onSubmit={(pin) => {
          const geste = asking;
          setAsking(undefined);
          if (geste) void run(geste, pin);
        }}
      />
    </section>
  );
}
