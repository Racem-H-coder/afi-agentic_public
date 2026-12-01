/** Display formatting only (no business computation). Latin digits in every language, as used in Tunisia. */
import i18n from "@/i18n";

const locale = () => (i18n.language === "fr" ? "fr-FR" : "ar-TN-u-nu-latn");

export function fmtNumber(n: number | null | undefined, digits = 0) {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return new Intl.NumberFormat("fr-FR", { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(n);
}

/** A reference load as sent by the back-end: 3 -> « 3 », 5.5 -> « 5,5 ». */
export const fmtRef = (n: number | null | undefined) => fmtNumber(n, n != null && n % 1 ? 1 : 0);

/** Amounts in DT, French style "1 234 567,890" like the backend. */
export function fmtDT(n: number | null | undefined, digits = 3) {
  if (n === null || n === undefined) return "—";
  return `${fmtNumber(n, digits)} ${i18n.t("common.dt")}`;
}

/** Compact amount for KPI cards: 30,9 M DT */
export function fmtDTCompact(n: number | null | undefined) {
  if (n === null || n === undefined) return "—";
  if (Math.abs(n) >= 1e6) return `${fmtNumber(n / 1e6, 1)} ${i18n.t("common.mdt")}`;
  if (Math.abs(n) >= 1e3) return `${fmtNumber(n / 1e3, 0)} ${i18n.t("common.kdt")}`;
  return fmtDT(n, 0);
}

export function fmtPct(n: number | null | undefined, digits = 1, signed = false) {
  if (n === null || n === undefined) return "—";
  const s = fmtNumber(Math.abs(n), digits);
  return `${signed ? (n > 0 ? "+" : n < 0 ? "−" : "") : n < 0 ? "−" : ""}${s} %`;
}

export function fmtDate(iso: string | null | undefined) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(locale(), { day: "2-digit", month: "2-digit", year: "numeric" });
}

/** "2027-04" -> « avril 2027 » (`short` and `year: false` for a column header). */
export function fmtMonth(ym: string | null | undefined, month: "long" | "short" = "long", year = true) {
  const m = ym?.match(/^(\d{4})-(\d{1,2})/);
  if (!m) return ym || "—";
  return new Date(Number(m[1]), Number(m[2]) - 1, 1).toLocaleDateString(locale(), { month, ...(year ? { year: "numeric" } : {}) });
}

export function fmtDateTime(iso: string | null | undefined) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(locale(), { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

/** "51" / "Art. 51" / "colonnes J60…" -> "51" when it is a decree article number, else null */
export function articleNumber(article: string | null | undefined): string | null {
  if (!article) return null;
  const m = article.match(/^\s*(?:art(?:icle)?\.?\s*)?(\d{1,3})(?:\s*(?:bis|ter))?\s*$/i);
  return m ? m[1] : null;
}

/** Display only: « 200 000 » from the back stays in that order inside right-to-left text. */
export const keepDigitGroups = (s: string) => s.replace(/(\d) (?=\d{3}(?!\d))/g, "$1\u00a0"); // thousands only
