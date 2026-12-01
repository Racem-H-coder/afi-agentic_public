/** Picks the backend's localized text ({fr, ar, tn}) for the UI language, falling back to French, then to `fallback`. */
import { useTranslation } from "react-i18next";
import type { Message } from "@/api/client";

export function pick(m: Message | null | undefined, lang: string, fallback?: string | null): string {
  const l = (lang === "ar" || lang === "tn" ? lang : "fr") as keyof Message;
  return m?.[l] ?? m?.fr ?? fallback ?? "";
}

export function useLocalized() {
  const { i18n } = useTranslation();
  return (m: Message | null | undefined, fallback?: string | null) => pick(m, i18n.language, fallback);
}
