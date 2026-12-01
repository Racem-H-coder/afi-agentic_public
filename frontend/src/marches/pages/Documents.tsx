/** « Documents & offres »: document analysis (POST /documents/analyser) and informative bid comparison. */
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Columns3, ScanSearch } from "lucide-react";
import { Tabs } from "@/components/ui/tabs";
import { AnalyseDocuments } from "../components/AnalyseDocuments";
import { ComparateurOffres } from "../components/ComparateurOffres";
import { PageHeader } from "../components/common";
import { useScenario } from "../scenario";

type Tab = "analyse" | "offres";

export default function Documents() {
  const { t } = useTranslation();
  const [tab, setTab] = useState<Tab>("analyse");
  // Scenarios 21 / 22 switch to the right tab; the panel inside (always mounted) runs them.
  useScenario("analyse_document", () => setTab("analyse"), "docs-tab-analyse");
  useScenario("comparatif_offres", () => setTab("offres"), "docs-tab-offres");
  return (
    <div className="space-y-6 pb-20">
      <PageHeader title={t("docs.page_title")} subtitle={t("docs.page_sub")} />
      <Tabs<Tab>
        value={tab}
        onChange={setTab}
        items={[
          { value: "analyse", label: t("docs.tab_analyse"), icon: ScanSearch },
          { value: "offres", label: t("docs.tab_offres"), icon: Columns3 },
        ]}
      />
      <div hidden={tab !== "analyse"}>
        <AnalyseDocuments />
      </div>
      <div hidden={tab !== "offres"}>
        <ComparateurOffres />
      </div>
    </div>
  );
}
