import { useTranslation } from "react-i18next";
import { motion } from "motion/react";
import { Languages } from "lucide-react";
import { LANGS } from "@/i18n";
import { cn } from "@/lib/utils";

/** Always-visible segmented control FR / العربية / تونسي. */
export function LanguageSwitcher({ className }: { className?: string }) {
  const { t, i18n } = useTranslation();
  return (
    <div
      role="radiogroup"
      aria-label={t("app.language")}
      className={cn("flex items-center gap-0.5 rounded-full border bg-card/80 p-0.5 shadow-xs backdrop-blur", className)}
    >
      <Languages className="mx-1.5 size-3.5 text-muted-foreground max-sm:hidden" aria-hidden />
      {LANGS.map((l) => {
        const active = i18n.language === l;
        return (
          <button
            key={l}
            role="radio"
            aria-checked={active}
            onClick={() => i18n.changeLanguage(l)}
            className={cn(
              "relative rounded-full px-2.5 py-1 text-xs font-semibold transition-colors",
              active ? "text-white" : "text-muted-foreground hover:text-afi-navy",
            )}
          >
            {active && (
              <motion.span
                layoutId="lang-pill"
                className="absolute inset-0 rounded-full bg-afi-navy"
                transition={{ type: "spring", stiffness: 500, damping: 38 }}
              />
            )}
            <span className="relative" lang={l === "fr" ? "fr" : "ar"}>
              {l === "fr" ? "FR" : t(`lang.${l}`)}
            </span>
          </button>
        );
      })}
    </div>
  );
}
