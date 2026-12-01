import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import fr from "./locales/fr.json";
import ar from "./locales/ar.json";
import tn from "./locales/tn.json";

export const LANGS = ["fr", "ar", "tn"] as const;
export type Lang = (typeof LANGS)[number];

/** AR and Tunisian derja (Arabic script) are right-to-left. */
export const isRtl = (l: string) => l === "ar" || l === "tn";
/** Language used for decree texts and generated documents (the decree exists in FR and AR). */
export const docLang = (l: string): "fr" | "ar" => (isRtl(l) ? "ar" : "fr");
/** Document analysis and bid comparison: the API also writes them in derja. */
export const reportLang = (l: string): "fr" | "ar" | "tn" => (l === "tn" ? "tn" : docLang(l));

const KEY = "afi.lang";
/** `?lang=ar` in the URL wins (handy for demo links), then the last choice. */
const fromUrl = new URLSearchParams(location.search).get("lang") as Lang | null;
const saved = fromUrl ?? ((typeof localStorage !== "undefined" && localStorage.getItem(KEY)) as Lang | null);

function applyDocument(l: string) {
  const html = document.documentElement;
  html.lang = l === "tn" ? "ar-TN" : l;
  html.dir = isRtl(l) ? "rtl" : "ltr";
}

i18n.use(initReactI18next).init({
  resources: { fr: { translation: fr }, ar: { translation: ar }, tn: { translation: tn } },
  lng: saved && LANGS.includes(saved) ? saved : "fr",
  fallbackLng: "fr",
  interpolation: { escapeValue: false },
  returnNull: false,
});

applyDocument(i18n.language);
i18n.on("languageChanged", (l) => {
  applyDocument(l);
  localStorage.setItem(KEY, l);
});

export default i18n;
