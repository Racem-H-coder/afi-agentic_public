import { useTranslation } from "react-i18next";
import { AlertTriangle, Info, RotateCw } from "lucide-react";
import { ApiError, type DocumentProjet } from "@/api/client";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

export function PageHeader({ title, subtitle, actions, mark, note }: { title: string; subtitle?: string; actions?: React.ReactNode; mark?: React.ReactNode; note?: string }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3 pb-5 pt-5 sm:pt-6">
      <div className="flex min-w-0 items-center gap-3">
        {mark}
        <div className="min-w-0">
          <h1 className="text-xl font-bold tracking-tight text-afi-navy sm:text-2xl">{title}</h1>
          {subtitle && <p className="mt-1 text-sm text-muted-foreground">{subtitle}</p>}
          {note && <p className="mt-0.5 text-[11px] text-muted-foreground/80">{note}</p>}
        </div>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function ErrorBox({ error, onRetry, className }: { error: Error; onRetry?: () => void; className?: string }) {
  const { t } = useTranslation();
  const down = (error instanceof ApiError && error.status === 0) || /50[23]/.test(error.message);
  return (
    <div className={cn("flex flex-wrap items-center gap-3 rounded-xl border border-status-red/25 bg-status-red/5 p-4 text-sm text-status-red", className)}>
      <AlertTriangle className="size-5 shrink-0" />
      <span className="min-w-0 flex-1" dir="auto">
        {down ? t("common.backend_down") : `${t("common.error")} : ${error.message}`}
      </span>
      {onRetry && (
        <Button size="sm" variant="outline" onClick={onRetry}>
          <RotateCw /> {t("common.retry")}
        </Button>
      )}
    </div>
  );
}

export function LoadingRows({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-2">
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-9 w-full" />
      ))}
    </div>
  );
}

export function Field({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) {
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-xs font-semibold text-secondary-foreground">
        {label} {hint && <span className="font-normal text-muted-foreground">({hint})</span>}
      </span>
      {children}
    </div>
  );
}

/** The backend's « draft » mention and warning of a document, as is, in the language of the answer. Same discreet
 *  style as the chat warnings. */
export function MentionsDocument({ doc, langue }: { doc: Pick<DocumentProjet, "mentions" | "avertissements">; langue: string }) {
  const lignes = [doc.mentions?.[langue], doc.avertissements?.[langue]].filter(Boolean);
  if (!lignes.length) return null;
  return (
    <ul data-avertissements className="space-y-0.5 px-1 text-[11px] text-muted-foreground">
      {lignes.map((x, i) => (
        <li key={i} className="flex items-start gap-1" dir="auto">
          <Info className="mt-0.5 size-3 shrink-0" /> {x}
        </li>
      ))}
    </ul>
  );
}

/** Key / value row used in fiches. */
export function KV({ k, v, className }: { k: string; v: React.ReactNode; className?: string }) {
  return (
    <div className={cn("flex items-baseline justify-between gap-3 border-b border-dashed py-1.5 last:border-0", className)}>
      <dt className="shrink-0 text-xs text-muted-foreground">{k}</dt>
      <dd className="min-w-0 text-end text-[13px] font-semibold">{v ?? "—"}</dd>
    </div>
  );
}
