/** Text of a decree article, inside the dialog: loaded on demand (see ArticleDialog). */
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { ExternalLink } from "lucide-react";
import { api } from "@/api/client";
import { useAsync } from "@/hooks/useAsync";
import { docLang } from "@/i18n";
import { DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { EtiquetteBadge } from "./badges";
import { cn } from "@/lib/utils";

export default function ArticleBody({ numero }: { numero: string }) {
  const { t, i18n } = useTranslation();
  const [lang, setLang] = useState<"fr" | "ar">(docLang(i18n.language));
  const { data, loading } = useAsync(() => api.article(numero, lang), [numero, lang]);
  return (
    <>
      <DialogHeader>
        <div className="flex flex-wrap items-center gap-2">
          <DialogTitle>{t("article.title", { n: numero })}</DialogTitle>
          <EtiquetteBadge etiquette="Réglementaire" />
        </div>
        <DialogDescription>{t("article.decree")}</DialogDescription>
      </DialogHeader>
      <div className="flex w-fit gap-1 rounded-full bg-muted p-0.5 text-xs font-semibold">
        {(["fr", "ar"] as const).map((l) => (
          <button
            key={l}
            onClick={() => setLang(l)}
            className={cn("rounded-full px-3 py-1 transition-colors", lang === l ? "bg-white text-afi-navy shadow-sm" : "text-muted-foreground")}
          >
            {t(`article.lang_${l}`)}
          </button>
        ))}
      </div>
      {loading ? (
        <div className="space-y-2">
          <Skeleton className="h-4 w-3/4" />
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-4 w-5/6" />
          <Skeleton className="h-4 w-2/3" />
        </div>
      ) : data ? (
        <div dir={lang === "ar" ? "rtl" : "ltr"} lang={lang} className={cn(lang === "ar" && "font-arabic")}>
          <p className="mb-3 text-[11px] leading-snug text-muted-foreground">{data.titre}</p>
          <p className="whitespace-pre-line text-sm leading-7">{data.texte}</p>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t pt-3 text-[11px] text-muted-foreground">
            <span>{data.versions?.[lang === "ar" && i18n.language === "tn" ? "tn" : lang] ?? data.version}</span>
            {data.lien && (
              <a href={data.lien} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-afi-blue hover:underline">
                <ExternalLink className="size-3" /> {t("common.open_source")}
              </a>
            )}
          </div>
          {lang === "fr" && <p className="mt-2 text-[11px] italic text-muted-foreground">{t("article.ar_authority")}</p>}
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">{t("article.not_found")}</p>
      )}
    </>
  );
}
