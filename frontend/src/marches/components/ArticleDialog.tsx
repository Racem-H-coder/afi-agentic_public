import { lazy, Suspense } from "react";
import { useTranslation } from "react-i18next";
import { BookOpen } from "lucide-react";
import { type Source, type SourceEtiquetee } from "@/api/client";
import { articleNumber } from "@/lib/format";
import { useLocalized } from "@/lib/localized";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

const ArticleBody = lazy(() => import("./ArticleBody"));

/** Same title and rough shape as the article, so the dialog does not jump while its code arrives. */
function ArticleSquelette({ numero }: { numero: string }) {
  const { t } = useTranslation();
  return (
    <>
      <DialogHeader>
        <DialogTitle>{t("article.title", { n: numero })}</DialogTitle>
        <DialogDescription>{t("article.decree")}</DialogDescription>
      </DialogHeader>
      <div className="space-y-2">
        <Skeleton className="h-4 w-3/4" />
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-4 w-5/6" />
      </div>
    </>
  );
}

/** Clickable "Art. 51" that opens the article text. */
export function ArticleButton({ numero, className, children }: { numero: string; className?: string; children?: React.ReactNode }) {
  const { t } = useTranslation();
  return (
    <Dialog>
      <DialogTrigger asChild>
        <button
          className={cn(
            "inline-flex items-center gap-1 rounded-md text-afi-blue underline decoration-afi-sky/40 underline-offset-4 transition hover:decoration-afi-blue",
            className,
          )}
        >
          {children ?? (
            <>
              <BookOpen className="size-3.5" /> {t("article.title", { n: numero })}
            </>
          )}
        </button>
      </DialogTrigger>
      <DialogContent className="max-w-2xl">
        <Suspense fallback={<ArticleSquelette numero={numero} />}>
          <ArticleBody numero={numero} />
        </Suspense>
      </DialogContent>
    </Dialog>
  );
}

/** A source as a coloured, clickable badge (opens the decree article when there is one). */
export function SourceBadge({ source, etiquette }: { source: Source | SourceEtiquetee; etiquette?: string | null }) {
  const { t } = useTranslation();
  const loc = useLocalized();
  const texte = loc(source.textes, source.texte);
  const article = source.article ? loc(source.articles_libelles, source.article) : null;
  const etq = etiquette ?? ("etiquette" in source ? source.etiquette : null) ?? null;
  const n = (source.texte ?? "").startsWith("Décret") ? articleNumber(source.article) : null;
  const tone =
    etq === "Interne AFI"
      ? "border-tag-interne/30 bg-tag-interne/8 text-tag-interne"
      : etq === "Contractuel"
        ? "border-tag-contrat/30 bg-tag-contrat/8 text-tag-contrat"
        : etq === "Indicatif"
          ? "border-tag-indicatif/30 bg-tag-indicatif/8 text-tag-indicatif"
          : "border-tag-reg/30 bg-tag-reg/8 text-tag-reg";
  const base = cn("inline-flex max-w-full items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] font-semibold transition", tone);
  if (n)
    return (
      <ArticleButton numero={n} className={cn(base, "no-underline hover:shadow-sm hover:brightness-95")}>
        <BookOpen className="size-3" /> {t("article.short", { n })}
        {etq && <span className="opacity-70">· {t(`etiquette.${etq}`, etq)}</span>}
      </ArticleButton>
    );
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span className={cn(base, "cursor-help")}>
          <span className="truncate" dir="auto">
            {article ?? texte}
          </span>
          {etq && <span className="shrink-0 opacity-70">· {t(`etiquette.${etq}`, etq)}</span>}
        </span>
      </TooltipTrigger>
      <TooltipContent>
        <span dir="auto">{[texte, article, source.version ? loc(source.versions, source.version) : null].filter(Boolean).join(" — ")}</span>
      </TooltipContent>
    </Tooltip>
  );
}
