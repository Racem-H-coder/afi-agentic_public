/**
 * Printable « PROJET À VALIDER » page. Content = the backend's DocumentProjet (sections, analysis, cited articles,
 * locked signatures); the front only lays it out on A4 with the red banner and the diagonal watermark.
 */
import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router";
import { ArrowLeft, Lock, Printer, ShieldAlert } from "lucide-react";
import type { DocumentProjet } from "@/api/client";
import { Button } from "@/components/ui/button";
import { loadDocument } from "../documents";
import { Markdown } from "../components/Markdown";
import { AmineMark } from "../components/AmineMark";
import { ZoneCritiqueBadge } from "../components/ZoneCritiqueBadge";
import { articleNumber, fmtDateTime, keepDigitGroups } from "@/lib/format";

type ArticleCite = { numero?: string; titre?: string; extrait?: string; texte?: string; langue?: string; etiquette?: string };

/** Document content language: Arabic when its title is Arabic, French otherwise (the backend builds it). */
const isArabic = (s: string) => /[؀-ۿ]/.test(s);

export default function ProjetAValider() {
  const { id = "" } = useParams();
  const { t, i18n } = useTranslation();
  const doc: DocumentProjet | null = loadDocument(id);
  const ar = !!doc && isArabic(doc.titre);
  const td = i18n.getFixedT(ar ? "ar" : "fr"); // printed labels follow the document's language, not the UI's
  const mention = doc?.mention ?? td("projet.banner"); // banner and watermark stay « PROJET À VALIDER »
  const tn = (doc as { langue?: string } | null)?.langue === "tn"; // analysis report asked in derja
  const avertissement = doc?.avertissements?.[tn ? "tn" : ar ? "ar" : "fr"] ?? doc?.avertissement;

  useEffect(() => {
    if (doc) document.title = `${mention} — ${doc.titre}${doc.reference ? ` ${doc.reference}` : ""}`;
  }, [doc, mention]);

  if (!doc)
    return (
      <div className="grid min-h-dvh place-items-center p-6 text-center">
        <div>
          <p className="mb-4 text-sm text-muted-foreground">{t("projet.missing")}</p>
          <Button asChild variant="outline">
            <Link to="/pilot">{t("common.back")}</Link>
          </Button>
        </div>
      </div>
    );

  const articles = (doc.articles ?? []) as ArticleCite[];
  const analyse = doc.analyse;
  const nAnalyse = analyse ? articleNumber(analyse.source.article) : null; // the source text is localised by the back

  return (
    <div dir={ar ? "rtl" : "ltr"} lang={ar ? "ar" : "fr"} className="min-h-dvh bg-[#eef2f6] py-6 print:bg-white print:py-0">
      <div className="no-print mx-auto mb-4 flex max-w-[210mm] flex-wrap items-center justify-between gap-2 px-3">
        <Button variant="ghost" size="sm" onClick={() => (history.length > 1 ? history.back() : (location.href = "/pilot"))}>
          <ArrowLeft className="rtl:-scale-x-100" /> {t("common.back")}
        </Button>
        <Button variant="brand" onClick={() => window.print()}>
          <Printer /> {t("common.print")}
        </Button>
      </div>

      <div className="watermark" aria-hidden>
        <span>{mention}</span>
      </div>

      <article className="print-sheet relative z-10 mx-auto max-w-[210mm] bg-white px-[14mm] py-[12mm] text-[12.5px] leading-relaxed text-[#0f2338] shadow-xl">
        <div className="mb-6 flex items-center justify-center gap-2 rounded-md border-2 border-[var(--status-red)] bg-[color-mix(in_srgb,var(--status-red)_8%,white)] py-2 text-center font-bold tracking-[0.18em] text-[var(--status-red)]">
          <ShieldAlert className="size-4" />
          {mention}
        </div>

        <header className="mb-6 flex items-start justify-between gap-6 border-b-2 border-[var(--afi-navy)] pb-4">
          <div className="flex items-center gap-3">
            <img src="/logo-afi.png" alt="AFI" className="h-16 w-auto" />
            <div>
              <div className="text-sm font-bold text-[var(--afi-navy)]">{td("app.agency")}</div>
              <div className="text-[11px] text-[#5b6b7c]">AFI-Pilot</div>
            </div>
          </div>
          <div className="num text-end text-[11px] text-[#5b6b7c]">{td("projet.generated", { date: fmtDateTime(doc.genere_le) })}</div>
        </header>

        <h1 className="mb-4 text-xl font-bold text-[var(--afi-navy)]">{doc.titre}</h1>

        {(doc.reference || doc.objet) && (
          <table className="mb-6 w-full border-collapse text-[12px]">
            <tbody>
              {doc.reference && (
                <tr>
                  <th className="w-36 border border-[#cfd9e2] bg-[#f3f6f9] px-3 py-2 text-start font-semibold">{td("projet.reference")}</th>
                  <td className="num border border-[#cfd9e2] px-3 py-2 font-mono">{doc.reference}</td>
                </tr>
              )}
              {doc.objet && (
                <tr>
                  <th className="border border-[#cfd9e2] bg-[#f3f6f9] px-3 py-2 text-start font-semibold">{td("projet.objet")}</th>
                  <td dir="auto" className="border border-[#cfd9e2] px-3 py-2">
                    {doc.objet}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        )}

        {doc.sections.map((s, i) => (
          <section key={i} className="mb-5 break-inside-avoid">
            <h2 className="mb-2 border-s-4 border-[var(--afi-teal)] ps-2 text-[13px] font-bold text-[var(--afi-navy)]">
              {i + 1}. <span dir="auto">{s.titre}</span>
            </h2>
            {s.texte &&
              (/^\s*\|.*\|\s*$/m.test(s.texte) ? (
                <div dir="auto" className="mb-2">
                  <Markdown text={s.texte} />
                </div>
              ) : (
                <p dir="auto" className="mb-2 whitespace-pre-line">
                  {keepDigitGroups(s.texte)}
                </p>
              ))}
            {(s.champs ?? []).length > 0 && (
              <table className="w-full border-collapse text-[12px]">
                <tbody>
                  {(s.champs ?? []).map((c, j) => (
                    <tr key={j}>
                      <th dir="auto" className="w-[38%] border border-[#cfd9e2] bg-[#f3f6f9] px-3 py-1.5 text-start align-top font-semibold">
                        {c.libelle}
                      </th>
                      <td dir="auto" className="border border-[#cfd9e2] px-3 py-1.5">
                        {c.a_completer || !c.valeur ? <span className="inline-block min-w-40 border-b border-dotted border-[#9aa8b5] text-[#9aa8b5]">{td("projet.a_completer")}</span> : <span className="num">{keepDigitGroups(c.valeur)}</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        ))}

        {analyse && (
          <section className="mb-5 break-inside-avoid rounded-md border border-dashed border-[#cfd9e2] p-3 text-[11.5px]">
            <div className="mb-1 font-bold text-[var(--afi-navy)]">{td("projet.regle")}</div>
            <ZoneCritiqueBadge resultat={analyse.resultat} className="mb-1.5" />
            <p dir={ar ? "rtl" : "ltr"} className="mb-1 text-start font-mono text-[11px]">
              {keepDigitGroups(analyse.formule)}
            </p>
            <div>
              [{td(`etiquette.${analyse.etiquette}`)}] {analyse.source.texte}
              {nAnalyse ? `, ${ar ? "الفصل" : "Art."} ${nAnalyse}` : analyse.source.article ? ` — ${analyse.source.article}` : ""}
              {analyse.source.version ? ` (${analyse.source.version})` : ""}
            </div>
          </section>
        )}

        {(doc.fondements.length > 0 || articles.length > 0) && (
          <section className="mb-5 break-inside-avoid text-[11.5px]">
            <h2 className="mb-2 text-[13px] font-bold text-[var(--afi-navy)]">{td("projet.fondements")}</h2>
            <ul className="mb-2 list-disc space-y-0.5 ps-5">
              {doc.fondements.map((f, i) => (
                <li key={i}>
                  [{td(`etiquette.${f.etiquette}`)}] {f.texte}
                  {f.article ? (/^\d/.test(f.article) ? `, ${ar ? "الفصل" : "Art."} ${f.article}` : ` — ${f.article}`) : ""}
                  {f.version ? ` (${f.version})` : ""}
                  {f.lien && <span className="block break-all text-[10px] text-[#5b6b7c]">{f.lien}</span>}
                </li>
              ))}
            </ul>
            {articles.map((a, i) => (
              <div key={i} className="mb-2 break-inside-avoid rounded-md bg-[#f3f6f9] p-2.5" dir={a.langue === "ar" ? "rtl" : "ltr"}>
                <div className="font-semibold">
                  {a.langue === "ar" ? "الفصل" : "Article"} {a.numero}
                </div>
                <p className="whitespace-pre-line text-[11px] leading-relaxed">{a.extrait ?? a.texte}</p>
              </div>
            ))}
          </section>
        )}

        <section className="mt-8 break-inside-avoid">
          <h2 className="mb-3 text-[13px] font-bold text-[var(--afi-navy)]">{td("projet.signatures")}</h2>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
            {doc.signatures.map((s, i) => (
              <div key={i} className="flex min-h-28 flex-col rounded-md border border-[#cfd9e2] p-2.5">
                <div dir="auto" className="text-[11px] font-semibold">
                  {s.role}
                </div>
                {s.nom && <div className="text-[11px]">{s.nom}</div>}
                <div className="mt-auto flex items-center gap-1 border-t border-dotted border-[#9aa8b5] pt-1 text-[10px] text-[#9aa8b5]">
                  {s.verrouille && <Lock className="size-3" />}
                  {td("projet.date_signature")}
                </div>
              </div>
            ))}
          </div>
        </section>

        <footer className="mt-8 border-t pt-3 text-[10.5px] text-[#5b6b7c]">
          {avertissement && <p className="mb-2 italic">{avertissement}</p>}
          <p className="flex items-center gap-2">
            <AmineMark size="sm" />
            {td("projet.footer")}
          </p>
        </footer>
      </article>
    </div>
  );
}
