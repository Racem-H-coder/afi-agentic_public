/**
 * « PROJET À VALIDER » documents: built by the backend (POST /documents/avenant, /pv-ouverture, /preparation, /synthese-dg),
 * kept in localStorage under a local tab key, and rendered as a printable A4 page in a new tab.
 */
import { useTranslation } from "react-i18next";
import { docLang } from "@/i18n";
import { api, type DemandeAvenant, type DemandePreparation, type DemandePV, type DemandeSynthese, type DocumentProjet } from "@/api/client";

const PREFIX = "afi.doc.";

export function loadDocument(key: string): DocumentProjet | null {
  const raw = localStorage.getItem(PREFIX + key);
  return raw ? (JSON.parse(raw) as DocumentProjet) : null;
}

/** The document language follows the interface (the API accepts fr / ar: derja maps to Arabic). */
type SansLangue<T> = Omit<T, "langue">;

export function useGenerateDocument() {
  const { i18n } = useTranslation();
  const langue = () => docLang(i18n.language);
  const open = async (make: () => Promise<DocumentProjet>) => {
    // Open the tab synchronously (popup blockers), then point it at the document once the API answers.
    const win = window.open("about:blank", "_blank");
    try {
      const doc = await make();
      const key = `${doc.type}-${Date.now().toString(36)}`; // local storage key only, not a business identifier
      localStorage.setItem(PREFIX + key, JSON.stringify(doc));
      const url = `/projet/${key}?lang=${i18n.language}`;
      if (win) win.location.href = url;
      else window.location.href = url;
      return doc;
    } catch (e) {
      win?.close();
      throw e;
    }
  };
  return {
    /** A « PROJET À VALIDER » already returned by the API (analysis report, bid comparison). */
    show: (doc: DocumentProjet) => open(() => Promise.resolve(doc)),
    avenant: (b: SansLangue<DemandeAvenant>) => open(() => api.documentAvenant({ ...b, langue: langue() })),
    pv: (b: SansLangue<DemandePV>) => open(() => api.documentPV({ ...b, langue: langue() })),
    synthese: (b: DemandeSynthese) => open(() => api.documentSynthese(b)),
    preparation: (b: SansLangue<DemandePreparation>, aujourdhui?: string) => open(() => api.documentPreparation({ ...b, langue: langue() }, aujourdhui)),
  };
}
