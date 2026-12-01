import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useLocation } from "react-router";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import {
  AlignLeft,
  Check,
  ChevronDown,
  DatabaseZap,
  Flag,
  Info,
  Languages,
  Lightbulb,
  ListCollapse,
  Loader2,
  Lock,
  MessageSquarePlus,
  PencilLine,
  Rows3,
  ScrollText,
  SendHorizontal,
  ShieldCheck,
  Sparkles,
  Wrench,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";
import { ApiError, MESSAGE_MAX, api, type CorrectionChat, type FormatReponse, type ReponseChat, type Scenario, type Role } from "@/api/client";
import { useAsync } from "@/hooks/useAsync";
import { useLocalized } from "@/lib/localized";
import { ROLES, setRole, techDetails, useRole } from "@/lib/role";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { EASE } from "@/components/motion";
import { SourceBadge } from "../components/ArticleDialog";
import { ModeBadge, modeOf } from "../components/ModeBadge";
import { ChatA2UI } from "../components/ChatA2UI";
import { AmineAccueil } from "../components/AmineAccueil";
import { AmineAvatar } from "../components/AmineAvatar";
import { RepliBadge } from "../components/RepliBadge";
import { Markdown } from "../components/Markdown";
import { VoiceButton } from "../components/VoiceButton";
import { PageHeader } from "../components/common";
import { scenarioMessage, str, useScenario } from "../scenario";
import { documentConversation, forgetDocumentConversation, newConversationId } from "@/lib/conversation";
import { fmtNumber, fmtPct, keepDigitGroups } from "@/lib/format";
import { cn } from "@/lib/utils";

interface Msg {
  id: number;
  role: "user" | "assistant";
  /** What the user typed (displayed). */
  content: string;
  format?: FormatReponse;
  res?: ReponseChat;
  error?: boolean;
  confidentiel?: boolean;
}

/* ------------------------------------------------------------------ answer format (`format` field of POST /chat) */
const FORMATS: { v: FormatReponse; icon: typeof AlignLeft }[] = [
  { v: "standard", icon: AlignLeft },
  { v: "tableau", icon: Rows3 },
  { v: "bref", icon: ListCollapse },
  { v: "detaille", icon: ScrollText },
];
const sameText = (a: string, b: string) => a.replace(/\s+/g, " ").trim() === b.replace(/\s+/g, " ").trim();

/* ------------------------------------------------------------------ correction badges */

function useCorrectionValue() {
  const { t } = useTranslation();
  return (parametre: string, v: string | null | undefined): string => {
    if (v === null || v === undefined || v === "") return "—";
    if (v === "true" || v === "false") {
      const yes = v === "true";
      return parametre === "ttc" ? t(yes ? "passation.ttc" : "passation.ht") : t(yes ? "common.yes" : "common.no");
    }
    if (parametre === "nature") return t(`nature.${v}`, v);
    if (parametre === "procedure") return t(`procedure.${v}`, v);
    const numeric = parametre.startsWith("montant") || parametre.endsWith("pct") || parametre.startsWith("pct_") || parametre.includes("jours") || parametre === "quantite";
    if (numeric && Number.isFinite(Number(v))) {
      const n = Number(v);
      if (parametre.startsWith("montant")) return `${fmtNumber(n, n % 1 ? 3 : 0)} ${t("common.dt")}`;
      if (parametre.endsWith("pct")) return fmtPct(n, 2, true);
      if (parametre.startsWith("pct_")) return fmtPct(n, n % 1 ? 1 : 0);
      if (parametre.includes("jours")) return `${fmtNumber(n)} ${t("common.days")}`;
      return fmtNumber(n, n % 1 ? 3 : 0);
    }
    return v;
  };
}

function Corrections({ items }: { items: CorrectionChat[] }) {
  const { t } = useTranslation();
  const val = useCorrectionValue();
  const loc = useLocalized();
  return (
    <div className="mb-2.5 flex flex-wrap gap-1.5">
      {items.map((c, i) => {
        const a = c.affichage;
        const name = loc(a?.parametre, t(`assistant.param.${c.parametre}`, c.parametre));
        const nouveau = keepDigitGroups(loc(a?.nouveau, val(c.parametre, c.nouveau)));
        const ancien = keepDigitGroups(loc(a?.ancien, val(c.parametre, c.ancien)));
        const completed = c.ancien === null || c.ancien === undefined;
        return (
          <span
            key={i}
            dir="auto"
            className={cn(
              "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ring-1",
              completed ? "bg-afi-teal/10 text-afi-teal ring-afi-teal/25" : "bg-afi-orange/10 text-afi-orange ring-afi-orange/25",
            )}
          >
            {completed ? <Check className="size-3" /> : <PencilLine className="size-3" />}
            {completed ? t("assistant.completed") : t("assistant.corrected")} · {name} :{" "}
            {completed ? (
              <b className="num">{nouveau}</b>
            ) : (
              <>
                <span className="num line-through opacity-70">{ancien}</span>
                <span aria-hidden className="rtl:-scale-x-100">→</span>
                <b className="num">{nouveau}</b>
              </>
            )}
          </span>
        );
      })}
    </div>
  );
}

/* ------------------------------------------------------------------ « 🚨 Signaler » */
function SignalerDialog({ auditId, open, onOpenChange, prefixe = "", onEnvoye }: { auditId: number; open: boolean; onOpenChange: (o: boolean) => void; prefixe?: string; onEnvoye?: () => void }) {
  const { t } = useTranslation();
  const [motif, setMotif] = useState("");
  const [state, setState] = useState<"idle" | "busy" | "done" | "error">("idle");
  const submit = async () => {
    if (!motif.trim()) return;
    setState("busy");
    try {
      await api.signaler({ audit_id: auditId, motif: (prefixe + motif.trim()).slice(0, 2000) });
      setState("done");
      onEnvoye?.();
      setTimeout(() => onOpenChange(false), 900);
    } catch {
      setState("error");
    }
  };
  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        onOpenChange(o);
        if (!o) {
          setMotif("");
          setState("idle");
        }
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Flag className="size-4 text-status-red" /> {t("assistant.signal_title")}
          </DialogTitle>
          <DialogDescription>{t("assistant.signal_sub")}</DialogDescription>
        </DialogHeader>
        <Textarea dir="auto" rows={4} value={motif} onChange={(e) => setMotif(e.target.value)} placeholder={t("assistant.signal_ph")} />
        {state === "error" && <p className="text-xs text-status-red">{t("assistant.error")}</p>}
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            {t("common.close")}
          </Button>
          <Button variant="destructive" onClick={submit} disabled={!motif.trim() || state === "busy" || state === "done"}>
            {state === "busy" ? <Loader2 className="animate-spin" /> : state === "done" ? <Check /> : <Flag />}
            {state === "done" ? t("assistant.signal_ok") : t("assistant.signal_send")}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/* ------------------------------------------------------------------ assistant bubble */
function AssistantBubble({ m, onEnvoyer }: { m: Msg; onEnvoyer?: (question: string) => void }) {
  const { t } = useTranslation();
  const role = useRole();
  const tech = techDetails(role);
  const [details, setDetails] = useState(tech === "open");
  const [signal, setSignal] = useState(false);
  // 👍 / 👎 go to the same report table as « Signaler »; 👎 opens its comment field. No personal data.
  const [avis, setAvis] = useState<"oui" | "non" | null>(null);
  const [pouce, setPouce] = useState(false);
  useEffect(() => setDetails(tech === "open"), [tech]);
  const r = m.res;
  if (m.error || !r)
    return (
      <div className="rounded-2xl rounded-ss-sm bg-status-red/5 px-4 py-3 text-sm text-status-red ring-1 ring-status-red/20" dir="auto">
        {keepDigitGroups(m.content)}
      </div>
    );
  const refus = r.intention === "non_substitution";
  const sources = r.sources.filter((s, i, all) => all.findIndex((x) => x.texte === s.texte && x.article === s.article) === i);
  const corrections = r.correction ?? [];
  const ModeIcon = modeOf(r.mode_llm).icon;
  return (
    <div className={cn("rounded-2xl rounded-ss-sm bg-card px-4 py-3 shadow-sm ring-1 ring-black/5", refus && "bg-tag-interne/5 ring-tag-interne/25")}>
      {refus && (
        <div className="mb-2 flex items-center gap-1.5 text-xs font-bold text-tag-interne">
          <ShieldCheck className="size-4" /> {t("gov.locked")}
        </div>
      )}
      {corrections.length > 0 && <Corrections items={corrections} />}

      {/* Print once: a chart repeats its explanation, an action card repeats the whole proposal. */}
      {!r.action_proposee && !(r.graphique && sameText(r.graphique.explication, r.reponse)) && (
        <div dir="auto" className="text-sm leading-7">
          <Markdown text={r.reponse} />
        </div>
      )}

      {/* A2UI: the UI the answer calls for, never an act the AI would perform itself */}
      <ChatA2UI res={r} />

      {/* Buttons of the precision asked, only on the last answer: one click sends the value */}
      {onEnvoyer && (r.choix?.length ?? 0) > 0 && (
        <div role="group" aria-label={t("assistant.choose")} className="mt-3 flex flex-wrap gap-2">
          {r.choix!.map((c) => (
            <button
              key={c.valeur}
              type="button"
              dir="auto"
              onClick={() => onEnvoyer(c.valeur)}
              className="rounded-xl border-2 border-afi-teal/60 px-3 py-1.5 text-start text-xs font-bold text-afi-navy transition-colors hover:bg-afi-teal hover:text-white"
            >
              {keepDigitGroups(c.libelle)}
            </button>
          ))}
        </div>
      )}

      {/* Legal sources stay visible: they are the proof */}
      {sources.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {sources.map((s, i) => (
            <SourceBadge key={`${s.article}-${i}`} source={s} />
          ))}
        </div>
      )}

      {/* Transparency (criteria 1.x): engine and cache always readable, the rest folded */}
      <div className="mt-3 flex flex-wrap items-center gap-1.5">
        {r.repli && <RepliBadge repli={r.repli} />}
        {/* the repli pill already says « deterministic » */}
        {!(r.repli && modeOf(r.mode_llm).key === "mode_det") && <ModeBadge mode={r.mode_llm} />}
        {r.from_cache && (
          <span className="inline-flex items-center gap-1 rounded-full bg-muted px-2 py-0.5 text-[11px] font-semibold text-muted-foreground">
            <DatabaseZap className="size-3" /> {t("assistant.from_cache")}
          </span>
        )}
        {tech !== "hidden" && (
          <button
            onClick={() => setDetails((x) => !x)}
            aria-expanded={details}
            className="inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-semibold text-muted-foreground transition-colors hover:bg-muted hover:text-afi-navy"
          >
            <Info className="size-3" /> {t("assistant.tech")}
            <ChevronDown className={cn("size-3 transition-transform", details && "rotate-180")} />
          </button>
        )}
        {r.audit_id != null && (
          <span className="ms-auto inline-flex items-center gap-0.5">
            {avis ? (
              <span role="status" className="px-1 text-[11px] font-semibold text-muted-foreground">{t("assistant.thanks")}</span>
            ) : (
              <>
                <button
                  type="button"
                  aria-label={t("assistant.useful")}
                  title={t("assistant.useful")}
                  onClick={() => {
                    setAvis("oui");
                    api.signaler({ audit_id: r.audit_id!, motif: "👍 Réponse utile" }).catch(() => setAvis(null));
                  }}
                  className="rounded-full p-1 text-muted-foreground transition-colors hover:bg-muted hover:text-afi-navy"
                >
                  <ThumbsUp className="size-3.5" />
                </button>
                <button
                  type="button"
                  aria-label={t("assistant.not_useful")}
                  title={t("assistant.not_useful")}
                  onClick={() => setPouce(true)}
                  className="rounded-full p-1 text-muted-foreground transition-colors hover:bg-status-red/10 hover:text-status-red"
                >
                  <ThumbsDown className="size-3.5" />
                </button>
              </>
            )}
          </span>
        )}
        {r.audit_id != null && (
          <button
            onClick={() => setSignal(true)}
            className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold text-muted-foreground transition-colors hover:bg-status-red/10 hover:text-status-red"
          >
            <Flag className="size-3" /> {t("assistant.signal")}
          </button>
        )}
      </div>

      <AnimatePresence>
        {details && tech !== "hidden" && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
            <div className="mt-2 space-y-2 rounded-xl bg-muted/40 p-3 text-[11px]">
              <div className="flex flex-wrap items-center gap-1.5">
                <Badge variant="outline" className="gap-1">
                  <Languages /> {t("assistant.detected")} : {t(`langue_detectee.${r.langue}`, r.langue)}
                </Badge>
                <Badge variant="secondary" className="font-mono">
                  {t("assistant.intention")} : {r.intention}
                </Badge>
                <Badge variant="outline" className="font-mono">
                  {t("assistant.routage")} : {r.routage}
                </Badge>
                {r.format !== "standard" && (
                  <Badge variant="outline" className="font-mono">
                    {t("assistant.format")} : {r.format}
                  </Badge>
                )}
                <Badge variant="outline" className="gap-1 font-mono">
                  <ModeIcon /> {r.mode_llm}
                </Badge>
                {r.audit_id != null && <Badge variant="outline" className="font-mono">#{r.audit_id}</Badge>}
              </div>
              {r.outils.length > 0 && (
                <ul className="space-y-1">
                  {r.outils.map((o, i) => (
                    <li key={i} dir="ltr" className="flex items-start gap-1.5 text-start font-mono">
                      <Wrench className="mt-0.5 size-3 shrink-0 text-muted-foreground" />
                      <span className="break-all">
                        <b className="text-afi-blue">{o.nom}</b>({Object.entries(o.entrees ?? {}).map(([k, v]) => `${k}=${typeof v === "string" ? v : JSON.stringify(v)}`).join(", ")})
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              {r.avertissements.length > 0 && (
                <ul data-avertissements className="space-y-0.5 text-muted-foreground">
                  {r.avertissements.map((a, i) => (
                    <li key={i} className="flex items-start gap-1" dir="auto">
                      <Info className="mt-0.5 size-3 shrink-0" /> {a}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
      {/* Follow-up questions chosen by the back end (Python), only under the last answer */}
      {onEnvoyer && (r.suggestions?.length ?? 0) > 0 && (
        <div role="group" aria-label={t("assistant.followups")} className="mt-3 flex flex-wrap gap-1.5 border-t border-black/5 pt-2.5">
          {r.suggestions!.map((s) => (
            <button
              key={s}
              type="button"
              dir="auto"
              onClick={() => onEnvoyer(s)}
              className="rounded-full bg-muted px-3 py-1 text-start text-xs font-semibold text-afi-navy transition-colors hover:bg-afi-navy hover:text-white"
            >
              {keepDigitGroups(s)}
            </button>
          ))}
        </div>
      )}
      {r.audit_id != null && <SignalerDialog auditId={r.audit_id} open={signal} onOpenChange={setSignal} />}
      {r.audit_id != null && <SignalerDialog auditId={r.audit_id} open={pouce} onOpenChange={setPouce} prefixe="👎 " onEnvoye={() => setAvis("non")} />}
    </div>
  );
}

function Typing() {
  const { t } = useTranslation();
  return (
    <div className="flex items-center gap-2 text-xs text-muted-foreground">
      <span className="flex gap-1">
        {[0, 1, 2].map((i) => (
          <motion.span key={i} className="size-2 rounded-full bg-afi-teal" animate={{ y: [0, -4, 0], opacity: [0.5, 1, 0.5] }} transition={{ duration: 0.9, repeat: Infinity, delay: i * 0.15 }} />
        ))}
      </span>
      <b className="text-afi-navy">{t("assistant.name")}</b> · {t("assistant.thinking")}
    </div>
  );
}

/* ------------------------------------------------------------------ page */

export default function Assistant() {
  const { t } = useTranslation();
  const loc = useLocalized();
  const role = useRole();
  const location = useLocation();
  const [msgs, setMsgsState] = useState<Msg[]>([]);
  const msgsRef = useRef<Msg[]>([]);
  const setMsgs = (f: (x: Msg[]) => Msg[]) => {
    msgsRef.current = f(msgsRef.current);
    setMsgsState(msgsRef.current);
  };
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  // Seconds left before /chat accepts a new message (429 + Retry-After).
  const [attente, setAttente] = useState(0);
  const attenteRef = useRef(0);
  attenteRef.current = attente;
  const [confidentiel, setConfidentiel] = useState(false);
  const [format, setFormat] = useState<FormatReponse>("standard");
  const [voiceNote, setVoiceNote] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const conversationId = useRef(documentConversation() ?? newConversationId());
  const bottom = useRef<HTMLDivElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const seq = useRef(0);
  const scenarios = useAsync(() => api.demoScenarios());
  const suggestions = (scenarios.data ?? []).filter((s) => s.action === "chat" && scenarioMessage(s, loc));
  // Example questions: folded until asked for, so that the empty chat shows Amine alone.
  const [exemples, setExemples] = useState(false);
  const sansMouvement = useReducedMotion();
  const accueil = msgs.length === 0;

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [msgs, busy]);

  useEffect(() => {
    if (attente <= 0) return;
    const id = setTimeout(() => setAttente((n) => n - 1), 1000);
    return () => clearTimeout(id);
  }, [attente]);

  // Contextual buttons (Passation / Exécution) arrive with a pre-formulated question: filled in, never auto-sent.
  useEffect(() => {
    const prefill = (location.state as { prefill?: string } | null)?.prefill;
    if (prefill) {
      setInput(prefill);
      setTimeout(() => field.current?.focus(), 50);
    }
  }, [location.key, location.state]);

  const reset = (id = newConversationId()) => {
    setMsgs(() => []);
    forgetDocumentConversation();
    conversationId.current = id;
    setVoiceNote(null);
    setExemples(false);
  };

  /** One turn of the conversation. Resolves once the answer (or the error) is in the thread. */
  const ask = async (text: string, opts: { conf?: boolean; fmt?: FormatReponse; as?: Role } = {}) => {
    const q = text.trim();
    if (!q || attenteRef.current > 0) return;
    const conf = opts.conf ?? confidentiel;
    const fmt = opts.fmt ?? format;
    const history = msgsRef.current
      .filter((m) => !m.error)
      .slice(-6)
      .map((m) => ({ role: m.role, content: m.role === "user" ? m.content : (m.res?.reponse ?? "") }));
    setMsgs((x) => [...x, { id: ++seq.current, role: "user", content: q, format: fmt, confidentiel: conf }]);
    busyRef.current = true;
    setBusy(true);
    try {
      // `format` is only sent when the user picked one; « standard » leaves the backend detect it from the words.
      const res = await api.chat({ message: q, history, confidentiel: conf, role: opts.as ?? role, conversation_id: conversationId.current, ...(fmt !== "standard" ? { format: fmt } : {}) });
      if (res.conversation_id) conversationId.current = res.conversation_id;
      setMsgs((x) => [...x, { id: ++seq.current, role: "assistant", content: res.reponse, res }]);
    } catch (e) {
      const limite = e instanceof ApiError ? e.retryAfter : undefined;
      if (limite) {
        attenteRef.current = limite; // also stops the remaining turns of a scripted scenario
        setAttente(limite);
        setInput((x) => x || q); // the refused question stays ready to send
      }
      const connu = limite || (e instanceof ApiError && (e.status === 413 || e.message === t("err.422_message")));
      setMsgs((x) => [...x, { id: ++seq.current, role: "assistant", content: connu ? (e as Error).message : `${t("assistant.error")} ${(e as Error).message}`, error: true }]);
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  };

  // Counted like the server does (code points, not UTF-16 units).
  const longueur = [...input.trim()].length;
  const tropLong = longueur > MESSAGE_MAX;

  const send = (text: string) => {
    if ([...text.trim()].length > MESSAGE_MAX) return; // refused here, without waiting for the 422
    if (busyRef.current || attenteRef.current > 0) {
      setInput(text.trim()); // a suggestion clicked during an answer is kept, ready to send
      return;
    }
    setInput("");
    setVoiceNote(null);
    return ask(text);
  };

  // Jury scenarios: `prealables` are earlier turns of the same conversation (e.g. n° 15: need first, amount second).
  const runScenario = async (s: Scenario) => {
    const p = s.payload ?? {};
    const m = scenarioMessage(s, loc);
    if (!m || busyRef.current) return;
    const pre = (s.prealables ?? []).map((x) => loc(x.messages, x.message)).filter(Boolean);
    if (pre.length) reset(str(p, "conversation_id") ?? newConversationId());
    // A scenario may name its role (n° 24, admin): the selector follows, and writing still asks for the PIN.
    const as = ROLES.find((r) => r === p.role);
    if (as) setRole(as);
    for (const q of pre) await ask(q, { fmt: "standard", as });
    await ask(m, { fmt: "standard", as });
  };
  useScenario("chat", (_p, s) => void runScenario(s));
  useScenario("graphique", (_p, s) => void runScenario(s));

  return (
    <div className="flex min-h-[calc(100dvh-var(--hdr)-2rem)] flex-col">
      <PageHeader
        mark={<AmineAvatar size="lg" />}
        title={t("assistant.tagline")}
        subtitle={t("assistant.subtitle")}
        actions={
          <>
            <label
              className={cn(
                "flex cursor-pointer items-center gap-2 rounded-full px-3 py-1.5 text-xs font-semibold ring-1 transition-colors",
                confidentiel ? "bg-tag-interne/10 text-tag-interne ring-tag-interne/30" : "bg-card text-muted-foreground ring-black/5",
              )}
            >
              <Switch checked={confidentiel} onCheckedChange={setConfidentiel} />
              <Lock className="size-3.5" /> {t("assistant.confidential")}
            </label>
            {msgs.length > 0 && (
              <Button variant="ghost" size="sm" onClick={() => reset()} disabled={busy}>
                <MessageSquarePlus /> {t("assistant.clear")}
              </Button>
            )}
          </>
        }
      />
      <AnimatePresence>
        {confidentiel && (
          <motion.p initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} className="-mt-3 mb-3 text-xs text-tag-interne">
            {t("assistant.confidential_hint")}
          </motion.p>
        )}
      </AnimatePresence>

      <div className="flex-1 space-y-4 pb-4">
        {accueil && (
          <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, ease: EASE }} className="relative mx-auto mt-6 max-w-xl overflow-hidden rounded-2xl bg-card p-6 text-center shadow-sm ring-1 ring-black/5">
            <div className="afi-arcs pointer-events-none absolute -bottom-28 -start-28 size-64 opacity-60" aria-hidden />
            <AmineAccueil />
            <p className="relative mb-2 mt-1 text-sm font-bold text-afi-teal">{t("assistant.name")}</p>
            <p className="relative mt-1 text-sm text-muted-foreground">{t("assistant.empty_sub")}</p>
          </motion.div>
        )}
        <AnimatePresence initial={false}>
          {msgs.map((m) => (
            <motion.div
              key={m.id}
              initial={{ opacity: 0, y: 10, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              transition={{ duration: 0.3, ease: EASE }}
              className={cn("flex gap-2.5", m.role === "user" && "flex-row-reverse")}
            >
              {m.role === "user" ? (
                <div className="mt-1 grid size-8 shrink-0 place-items-center rounded-full bg-afi-teal text-white">
                  <span className="text-xs font-bold">AFI</span>
                </div>
              ) : (
                <AmineAvatar size="md" className="mt-1" />
              )}
              <div className={cn("min-w-0 max-w-[min(760px,88%)]", m.role === "user" && "flex flex-col items-end")}>
                {m.role !== "user" && <div className="mb-0.5 text-[11px] font-bold text-afi-navy">{t("assistant.name")}</div>}
                {m.role === "user" ? (
                  <div className="rounded-2xl rounded-se-sm bg-afi-navy px-4 py-2.5 text-sm leading-relaxed text-white shadow-sm">
                    <span dir="auto" className="block whitespace-pre-wrap [unicode-bidi:plaintext]">
                      {keepDigitGroups(m.content)}
                    </span>
                    {(m.confidentiel || (m.format && m.format !== "standard")) && (
                      <span className="mt-1 flex flex-wrap justify-end gap-1">
                        {m.format && m.format !== "standard" && <span className="rounded-full bg-white/15 px-1.5 text-[10px]">{t(`assistant.fmt.${m.format}`)}</span>}
                        {m.confidentiel && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-white/15 px-1.5 text-[10px]">
                            <Lock className="size-2.5" /> {t("assistant.mode_local")}
                          </span>
                        )}
                      </span>
                    )}
                  </div>
                ) : (
                  <AssistantBubble m={m} onEnvoyer={!busy && attente <= 0 && m.id === msgs[msgs.length - 1]?.id ? send : undefined} />
                )}
              </div>
            </motion.div>
          ))}
        </AnimatePresence>
        {busy && (
          <div className="flex gap-2.5">
            <AmineAvatar size="md" />
            <div className="rounded-2xl rounded-ss-sm bg-card px-4 py-3 ring-1 ring-black/5">
              <Typing />
            </div>
          </div>
        )}
        <div ref={bottom} className="scroll-mb-40" />
      </div>

      <div className="sticky bottom-3 z-10 rounded-2xl bg-card/95 p-2 shadow-lg ring-1 ring-black/5 backdrop-blur">
        {accueil && suggestions.length > 0 && (
          <>
            <AnimatePresence initial={false}>
              {exemples && (
                <motion.div
                  initial={sansMouvement ? false : { height: 0, opacity: 0 }}
                  animate={{ height: "auto", opacity: 1 }}
                  exit={{ height: 0, opacity: 0 }}
                  transition={{ duration: sansMouvement ? 0 : 0.25, ease: EASE }}
                  className="overflow-hidden"
                >
                  {/* Capped so that Amine stays on screen: the list scrolls inside */}
                  <div id="exemples-questions" className="mb-1.5 grid max-h-[min(13rem,26dvh)] gap-2 overflow-y-auto p-1 md:grid-cols-2">
                    {suggestions.map((s) => (
                      <button key={s.id} type="button" onClick={() => runScenario(s)} dir="auto" className="rounded-xl bg-muted/40 px-3 py-2 text-start text-sm transition hover:bg-accent">
                        {keepDigitGroups(scenarioMessage(s, loc))}
                        <span className="mt-0.5 flex items-center gap-1 text-[11px] text-muted-foreground">
                          {(s.prealables?.length ?? 0) > 0 && <Sparkles className="size-3 text-afi-orange" />}
                          <bdi>{keepDigitGroups(loc(s.titre))}</bdi>
                          {(s.prealables?.length ?? 0) > 0 && <span>· {t("assistant.turns", { n: (s.prealables?.length ?? 0) + 1 })}</span>}
                        </span>
                      </button>
                    ))}
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
            {/* Inline start: left, and right in Arabic */}
            <div className="mb-1 flex px-1">
              <button
                type="button"
                onClick={() => setExemples((x) => !x)}
                aria-expanded={exemples}
                aria-controls={exemples ? "exemples-questions" : undefined}
                className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-semibold text-muted-foreground transition-colors hover:bg-muted hover:text-afi-navy"
              >
                <Lightbulb className="size-3" /> {t("assistant.examples")}
                <ChevronDown className={cn("size-3 transition-transform motion-reduce:transition-none", !exemples && "rotate-180")} />
              </button>
            </div>
          </>
        )}
        <div className="scrollbar-none mb-1.5 flex items-center gap-1 overflow-x-auto px-1">
          <span className="me-1 shrink-0 text-[11px] font-semibold text-muted-foreground">{t("assistant.format")} :</span>
          {FORMATS.map(({ v, icon: Icon }) => (
            <button
              key={v}
              type="button"
              aria-pressed={format === v}
              onClick={() => setFormat(v)}
              className={cn(
                "inline-flex shrink-0 items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-semibold transition-colors",
                format === v ? "bg-afi-navy text-white" : "text-muted-foreground hover:bg-muted hover:text-afi-navy",
              )}
            >
              <Icon className="size-3" /> {t(`assistant.fmt.${v}`)}
            </button>
          ))}
        </div>
        {voiceNote && (
          <p className={cn("mb-1 px-2 text-[11px]", voiceNote.kind === "error" ? "text-status-red" : "text-afi-teal")} dir="auto">
            {voiceNote.text}
          </p>
        )}
        {(attente > 0 || longueur > 0) && (
          <div className="mb-1 flex items-center justify-between gap-2 px-2 text-[11px]">
            <span className="text-status-red">{tropLong ? t("err.422_message") : attente > 0 ? t("err.attente", { n: attente }) : ""}</span>
            <bdi dir="ltr" className={cn("num shrink-0", tropLong ? "font-bold text-status-red" : "text-muted-foreground")}>
              {longueur} / {MESSAGE_MAX}
            </bdi>
          </div>
        )}
        <form
          className="flex items-end gap-1.5"
          onSubmit={(e) => {
            e.preventDefault();
            send(input);
          }}
        >
          <Textarea
            ref={field}
            dir="auto"
            rows={1}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send(input);
              }
            }}
            placeholder={t("assistant.placeholder")}
            className="max-h-40 min-h-10 resize-none border-0 shadow-none focus-visible:ring-0"
          />
          <VoiceButton
            disabled={confidentiel}
            onError={(msg) => setVoiceNote(msg ? { kind: "error", text: msg } : null)}
            onText={(texte) => {
              // Placed in the field for review and correction; the user sends it themselves.
              setInput((x) => (x.trim() ? `${x.trim()} ${texte}` : texte));
              setVoiceNote({ kind: "ok", text: t("assistant.voice_review") });
              setTimeout(() => field.current?.focus(), 30);
            }}
          />
          <Button type="submit" variant="brand" size="icon" disabled={busy || attente > 0 || tropLong || !input.trim()} aria-label={attente > 0 ? t("err.attente", { n: attente }) : t("assistant.send")}>
            {attente > 0 ? <span className="num text-xs font-bold">{attente}</span> : <SendHorizontal className="rtl:-scale-x-100" />}
          </Button>
        </form>
      </div>
    </div>
  );
}
