/**
 * Voice input (POST /voix/transcrire). Explicit consent before the first recording; the transcribed text is handed
 * back to the caller to be placed in the input field for review — it is NEVER sent to the chat automatically.
 * Disabled in confidential mode: the transcription runs on the cloud engine (Groq Whisper).
 */
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Loader2, Mic, ShieldCheck, Square } from "lucide-react";
import { api } from "@/api/client";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

const CONSENT_KEY = "afi.voix.consentement";
const MAX_SECONDS = 60;
const MIME = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"];

type State = "idle" | "recording" | "transcribing";

export function VoiceButton({ onText, onError, disabled }: { onText: (texte: string) => void; onError: (msg: string | null) => void; disabled?: boolean }) {
  const { t, i18n } = useTranslation();
  // Whisper language from the UI: French UI -> fr; Arabic and derja -> ar (with the domain vocabulary prompt)
  const sttLang = i18n.language.startsWith("fr") ? "fr" : i18n.language.startsWith("en") ? "en" : "ar";
  const [state, setState] = useState<State>("idle");
  const [consent, setConsent] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const rec = useRef<MediaRecorder | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const supported = typeof window !== "undefined" && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== "undefined";

  useEffect(
    () => () => {
      window.clearInterval(timer.current);
      rec.current?.stream.getTracks().forEach((tr) => tr.stop());
    },
    [],
  );

  const start = async () => {
    onError(null);
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      onError(t("assistant.voice_denied"));
      return;
    }
    const mimeType = MIME.find((m) => MediaRecorder.isTypeSupported(m));
    const r = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
    const chunks: Blob[] = [];
    r.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    r.onstop = async () => {
      window.clearInterval(timer.current);
      stream.getTracks().forEach((tr) => tr.stop());
      const blob = new Blob(chunks, { type: (r.mimeType || mimeType || "audio/webm").split(";")[0] });
      if (!blob.size) {
        setState("idle");
        return;
      }
      setState("transcribing");
      try {
        const res = await api.transcrire(blob, sttLang);
        if (res.texte.trim()) onText(res.texte.trim());
        else onError(t("assistant.voice_empty")); // raison « aucune_parole »: the field is left untouched
      } catch (e) {
        onError((e as Error).message || t("assistant.voice_error"));
      } finally {
        setState("idle");
      }
    };
    rec.current = r;
    r.start();
    setElapsed(0);
    setState("recording");
    const t0 = Date.now();
    timer.current = window.setInterval(() => {
      const s = Math.floor((Date.now() - t0) / 1000);
      setElapsed(s);
      if (s >= MAX_SECONDS && r.state === "recording") r.stop();
    }, 250);
  };

  const stop = () => rec.current?.state === "recording" && rec.current.stop();

  const click = () => {
    if (state === "recording") return stop();
    if (localStorage.getItem(CONSENT_KEY) === "1") return start();
    setConsent(true);
  };

  if (!supported) return null;
  const off = disabled && state === "idle";

  return (
    <>
      <Tooltip>
        <TooltipTrigger asChild>
          <span className="inline-flex">
            <Button
              type="button"
              size="icon"
              variant="ghost"
              onClick={click}
              disabled={off || state === "transcribing"}
              aria-label={state === "recording" ? t("assistant.voice_stop") : t("assistant.voice_start")}
              className={cn(state === "recording" && "bg-status-red/10 text-status-red hover:bg-status-red/15 hover:text-status-red")}
            >
              {state === "transcribing" ? <Loader2 className="animate-spin" /> : state === "recording" ? <Square className="fill-current" /> : <Mic />}
            </Button>
          </span>
        </TooltipTrigger>
        <TooltipContent>{off ? t("assistant.voice_confidential") : state === "recording" ? t("assistant.voice_stop") : t("assistant.voice_start")}</TooltipContent>
      </Tooltip>
      {state === "recording" && (
        <span className="num inline-flex items-center gap-1.5 self-center whitespace-nowrap text-[11px] font-semibold text-status-red">
          <span className="size-2 animate-pulse rounded-full bg-status-red" />
          {`0:${String(elapsed).padStart(2, "0")}`} / {`${MAX_SECONDS / 60}:00`}
        </span>
      )}
      {state === "transcribing" && <span className="self-center whitespace-nowrap text-[11px] text-muted-foreground">{t("assistant.voice_transcribing")}</span>}

      <Dialog open={consent} onOpenChange={setConsent}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <Mic className="size-4 text-afi-teal" /> {t("assistant.voice_consent_title")}
            </DialogTitle>
            <DialogDescription>{t("assistant.voice_consent_sub")}</DialogDescription>
          </DialogHeader>
          <ul className="space-y-1.5 text-sm">
            {(["voice_consent_1", "voice_consent_2", "voice_consent_3"] as const).map((k) => (
              <li key={k} className="flex items-start gap-2">
                <ShieldCheck className="mt-0.5 size-4 shrink-0 text-tag-interne" />
                <span>{t(`assistant.${k}`)}</span>
              </li>
            ))}
          </ul>
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setConsent(false)}>
              {t("assistant.voice_decline")}
            </Button>
            <Button
              variant="brand"
              onClick={() => {
                localStorage.setItem(CONSENT_KEY, "1");
                setConsent(false);
                start();
              }}
            >
              <Mic /> {t("assistant.voice_accept")}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
