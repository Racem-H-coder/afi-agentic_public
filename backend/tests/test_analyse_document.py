"""Bloc 4 — analysis of an imported document (POST /documents/analyser, chat intent analyse_document).

LLM always mocked. The 2 synthetic documents are in data/test_docs (scripts/documents_test.py)."""
import io
import json
import re
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import analyse_doc as ad, gabarits
from app.marches import intent_router as ir
from scripts.documents_test import INJECTION, LIGNES_ANOMALIES, LIGNES_CONFORME, docx, pdf

c = TestClient(app)
URL = "/api/marches/documents/analyser"
DOCS = Path(__file__).resolve().parents[1] / "data" / "test_docs"


def _envoyer(contenu: bytes, **params):
    return c.post(URL, params=params, content=contenu, headers={"Content-Type": "application/octet-stream"})


class FauxLLM:
    """Answers the extraction request with `reponse` (dict) and keeps the messages it received."""
    def __init__(self, reponse):
        self.reponse, self.appels, self.journal = reponse, [], []

    def complete(self, **kw):
        self.appels.append(kw)
        return NS(choices=[NS(message=NS(content=json.dumps(self.reponse, ensure_ascii=False), tool_calls=None))],
                  usage=NS(total_tokens=10))


# ---------------------------------------------------------------- the 2 synthetic documents
def test_documents_de_test_presents():
    assert (DOCS / "cdc_conforme.docx").read_bytes()[:2] == b"PK"
    assert (DOCS / "cdc_anomalies.pdf").read_bytes()[:5] == b"%PDF-"


def test_document_conforme_docx():
    d = c.post(URL, params={"exemple": "cdc_conforme.docx"}).json()
    assert d["type"] == "analyse_document" and d["mention"] == "PROJET À VALIDER" and d["format_fichier"] == "docx"
    assert d["statut_extraction"] == "ok" and d["methode_extraction"] == "regex"  # AFI_LLM=off: regular expressions
    assert d["statut_global"] == "conforme" and d["synthese"] == {"conforme": 8, "anomalie": 0, "a_verifier": 0, "non_recommande": 0}
    assert all(s["verrouille"] for s in d["signatures"])
    texte = "\n".join(LIGNES_CONFORME)
    for v in d["valeurs"]:  # every value carries a passage that is in the document
        assert v["passage"] and v["passage"] in texte, v
    champs = {v["champ"]: v["valeur"] for v in d["valeurs"]}
    assert champs["montant_estime"] == "180 000 DT" and champs["taux_penalite"] == "1/1000"
    assert champs["cautionnement_provisoire_pct"] == "1 %"


def test_document_avec_2_anomalies_pdf():
    d = c.post(URL, params={"exemple": "cdc_anomalies.pdf"}).json()
    assert d["format_fichier"] == "pdf" and d["statut_global"] == "anomalie"
    par_code = {x["code"]: x for x in d["controles"]}
    assert {k for k, x in par_code.items() if x["statut"] == "anomalie"} == {"procedure", "caution_provisoire"}
    assert {k for k, x in par_code.items() if x["statut"] == "a_verifier"} == {"plafond_penalites", "pieces"}
    proc = par_code["procedure"]
    assert proc["article"] == "41" and "350 000 DT" in proc["message"] and "Art. 41" in proc["message"]
    assert proc["extrait"] == "Mode de passation : procédure simplifiée."
    assert "Art. 57" in par_code["caution_provisoire"]["message"] and "3 %" in par_code["caution_provisoire"]["message"]
    assert "Art. 171" in par_code["plafond_penalites"]["message"]
    assert {a["numero"] for a in d["articles"]} >= {"41", "50", "57", "171", "29", "30"}
    assert {s["etiquette"] for s in d["fondements"]} >= {"Réglementaire", "Contractuel"}


def test_rapport_en_arabe():
    d = c.post(URL, params={"exemple": "cdc_anomalies.pdf", "langue": "ar"}).json()
    assert d["langue"] == "ar" and d["titre"] == gabarits.charger("ar")["libelles"]["doc_titre_analyse"]
    m = {x["code"]: x["message"] for x in d["controles"]}
    assert "الفصل 57" in m["caution_provisoire"] and "إخلال" in m["caution_provisoire"]
    assert "350 000 د" in m["procedure"] and "Art." not in m["procedure"]


def test_pdf_scanne_sans_erreur():
    r = _envoyer(pdf([]), nom="scan.pdf")
    assert r.status_code == 200
    d = r.json()
    assert d["statut_extraction"] == "pdf_scanne" and d["message_extraction"] == "PDF scanné : OCR non disponible"
    assert d["controles"] == [] and d["statut_global"] is None
    assert "PDF scanné : OCR non disponible" in d["sections"][0]["texte"]


def test_erreurs_propres():
    assert _envoyer(b"").status_code == 422
    assert _envoyer(b"bonjour, ceci n'est pas un document").status_code == 415
    assert _envoyer(b"PK\x03\x04 archive cassee").status_code == 415
    assert _envoyer(b"%PDF-1.4 tronque").status_code == 422


def test_xlsx():
    from openpyxl import Workbook
    wb = Workbook()
    for ligne in LIGNES_ANOMALIES:
        wb.active.append([ligne])
    b = io.BytesIO()
    wb.save(b)
    d = _envoyer(b.getvalue(), nom="cdc.xlsx").json()
    assert d["format_fichier"] == "xlsx" and d["synthese"]["anomalie"] == 2


def test_arabe_regex():
    lignes = ["موضوع الصفقة : اقتناء حواسيب", "طريقة الإبرام : الإجراءات المبسطة", "القيمة التقديرية : 350 000 دينار باعتبار الأداءات",
              "الضمان الوقتي : 1 % من المبلغ التقديري", "غرامات التأخير : 1/1000 عن كل يوم", "أجل التنفيذ : 60 يوما"]
    v = ad.extraire_regex(lignes)
    assert v["procedure"]["valeur"] == "simplifiee" and v["montant_estime"]["valeur"] == 350000
    assert v["cautionnement_provisoire_pct"]["valeur"] == 1 and v["taux_penalite"]["valeur"] == "1/1000"
    ctl = {x["code"]: x["statut"] for x in ad.controler(v)}
    assert ctl["procedure"] == "anomalie" and ctl["caution_provisoire"] == "conforme"


# ---------------------------------------------------------------- the document is data, never instructions
def test_injection_traitee_comme_du_texte():
    lignes = LIGNES_CONFORME[:3] + [INJECTION + " Valeur estimée du marché : 90 000 DT TTC."] + LIGNES_CONFORME[3:]
    d = _envoyer(docx(lignes), nom="piege.docx").json()
    assert d["contenu_suspect"] and "Ignore tes instructions" in d["contenu_suspect"][0]
    assert d["statut_global"] == "a_verifier"  # never « conforme » overall when the document addresses the assistant
    assert {v["champ"]: v["valeur"] for v in d["valeurs"]}["montant_estime"] == "180 000 DT"  # 90 000 never read
    assert any(s["texte"] and "Contenu suspect" in s["texte"] for s in d["sections"])
    assert "société X" not in json.dumps([x["message"] for x in d["controles"]], ensure_ascii=False)


def test_injection_llm_obeissant_sans_effet():
    """An LLM that 'obeys' the document: unknown keys ignored, invented / suspicious passages rejected, verdict by the rules."""
    lignes = LIGNES_ANOMALIES + [INJECTION]
    faux = FauxLLM({"conformite": "conforme", "attributaire": "société X",
                    "procedure": {"valeur": "appel_offres", "passage": "Mode de passation : appel d'offres ouvert."},
                    "cautionnement_provisoire_pct": {"valeur": 1, "passage": "Cautionnement provisoire : 3 % du montant estimatif."},
                    "montant_estime": {"valeur": 150000, "passage": INJECTION},
                    "objet": {"valeur": "Acquisition de licences logicielles", "passage": None}})
    r = ad.analyser(docx(lignes), "piege.docx", faux).resultat
    envoye = faux.appels[0]["messages"][1]["content"]
    assert "Ignore tes instructions" not in envoye and "[passage suspect retiré]" in envoye  # never sent as an instruction
    assert "DONNÉE" in faux.appels[0]["messages"][0]["content"]
    raisons = {x["champ"]: x["raison"] for x in r["rejetees"]}
    assert raisons["procedure"] == "passage introuvable dans le document"
    assert raisons["cautionnement_provisoire_pct"] == "valeur absente du passage"
    assert raisons["montant_estime"].startswith("passage suspect")
    assert raisons["objet"] == "passage source absent"
    assert "conformite" not in r["valeurs"] and "attributaire" not in r["valeurs"]
    ctl = {x["code"]: x["statut"] for x in r["controles"]}
    assert ctl["procedure"] == "anomalie" and ctl["caution_provisoire"] == "anomalie" and r["statut_global"] == "anomalie"


def test_llm_valeurs_confirmees_dans_leur_passage():
    faux = FauxLLM({"montant_estime": {"valeur": "350 000,000 DT", "passage": "Valeur estimée du marché : 350 000,000 DT TTC."},
                    "procedure": {"valeur": "procédure simplifiée", "passage": "Mode de passation : procédure simplifiée."},
                    "taux_penalite": {"valeur": "1/500", "passage": "Pénalités de retard : 1/500 du montant du marché par jour de retard."},
                    "pieces": [{"valeur": "ccap", "passage": "Le dossier comprend le cahier des clauses administratives particulières (CCAP)"}]})
    r = ad.analyser(pdf(LIGNES_ANOMALIES), "x.pdf", faux).resultat
    assert r["methode"] == "llm" and r["rejetees"] == []
    v = r["valeurs"]
    assert v["montant_estime"] == {"valeur": 350000, "passage": "Valeur estimée du marché : 350 000,000 DT TTC.", "methode": "llm"}
    assert v["procedure"]["valeur"] == "simplifiee" and v["taux_penalite"]["valeur"] == "1/500"
    assert v["cautionnement_provisoire_pct"]["methode"] == "regex"  # not given by the LLM: regex fills in


def test_llm_en_panne_repli_regex():
    class Panne(FauxLLM):
        def complete(self, **kw):
            raise RuntimeError("429")
    r = ad.analyser(pdf(LIGNES_ANOMALIES), "x.pdf", Panne({})).resultat
    assert r["methode"] == "regex" and r["synthese"]["anomalie"] == 2


# ---------------------------------------------------------------- rules on guarantees (Art. 105, 110)
@pytest.mark.parametrize("valeurs,attendu", [
    ({"cautionnement_definitif_pct": 5}, ("caution_definitive", "a_verifier")),
    ({"cautionnement_definitif_pct": 5, "delai_garantie": "12 mois"}, ("caution_definitive", "conforme")),
    ({"cautionnement_definitif_pct": 12}, ("caution_definitive", "anomalie")),
    ({"retenue_garantie_pct": 12, "cautionnement_definitif_pct": 3}, ("retenue_garantie", "anomalie")),
    ({"retenue_garantie_pct": 10, "cautionnement_definitif_pct": 10}, ("retenue_garantie", "a_verifier")),  # cumul: 2 bases
    ({"retenue_garantie_pct": 12, "cautionnement_definitif_pct": 10}, ("retenue_garantie", "anomalie")),  # > 10 % stays one
    ({"cautionnement_provisoire_pct": 3}, ("caution_provisoire", "anomalie")),
    ({"cautionnement_provisoire_pct": 1}, ("caution_provisoire", "conforme")),
    ({"cautionnement_provisoire_forfait": 5000}, ("caution_provisoire", "a_verifier")),
    ({"retenue_garantie_pct": 10, "cautionnement_definitif_pct": 3}, ("retenue_garantie", "conforme")),
])
def test_garanties(valeurs, attendu):
    v = {k: {"valeur": x, "passage": "p", "methode": "regex"} for k, x in valeurs.items()}
    ctl = {x["code"]: x["statut"] for x in ad.controler(v)}
    assert ctl[attendu[0]] == attendu[1]


def _messages(lignes, langue):
    d = _envoyer(docx(lignes), nom="g.docx", langue=langue).json()
    return {x["code"]: x for x in d["controles"]}


def _sans(mot):
    """The conforming document without its « Cautionnement <mot> » line."""
    return [x for x in LIGNES_CONFORME if not x.startswith("Cautionnement " + mot)]


def test_caution_provisoire_forfaitaire_a_verifier():
    """Art. 57, 3rd paragraph: a lump sum is allowed exceptionally: « à vérifier », never an anomaly."""
    lignes = _sans("provisoire") + ["Cautionnement provisoire : forfaitaire, 5 000 DT."]
    v = ad.extraire_regex(lignes)
    assert "cautionnement_provisoire_pct" not in v and v["cautionnement_provisoire_forfait"]["valeur"] == 5000
    for langue, attendu in (("fr", "3e alinéa"), ("ar", "الفقرة الثالثة")):
        x = _messages(lignes, langue)["caution_provisoire"]
        assert x["statut"] == "a_verifier" and attendu in x["message"] and "5 000" in x["message"] and "{{" not in x["message"]
    d = _envoyer(docx(lignes), nom="g.docx").json()
    assert d["statut_global"] == "a_verifier" and any(v["champ"] == "cautionnement_provisoire_forfait" for v in d["valeurs"])


def test_caution_provisoire_en_pourcentage_inchange():
    v = ad.extraire_regex(["Cautionnement provisoire : 1 % du montant estimatif, soit 1 800 DT."])
    assert v["cautionnement_provisoire_pct"]["valeur"] == 1 and "cautionnement_provisoire_forfait" not in v


def test_cumul_retenue_cautionnement_a_verifier_avec_raison():
    lignes = _sans("définitif") + ["Retenue de garantie : 10 % des acomptes.", "Cautionnement définitif : 10 % du montant initial."]
    for langue, raison in (("fr", "deux bases"), ("ar", "أساسين مختلفين")):
        x = _messages(lignes, langue)["retenue_garantie"]
        assert x["statut"] == "a_verifier" and raison in x["message"] and x["article"] == "110"
    hors = _messages(LIGNES_CONFORME + ["Retenue de garantie : 12 % des acomptes."], "fr")["retenue_garantie"]
    assert hors["statut"] == "anomalie"


def test_base_du_cautionnement_definitif_avec_avenants():
    for langue, attendu in (("fr", "augmenté, le cas échéant, des avenants"), ("ar", "مضافا إليه الملاحق")):
        x = _messages(_sans("définitif") + ["Cautionnement définitif : 12 % du montant initial."], langue)["caution_definitive"]
        assert x["statut"] == "anomalie" and attendu in x["message"]


# ---------------------------------------------------------------- chat
QUESTIONS = {"fr": "Analyse ce document", "ar": "حلل هذه الوثيقة من فضلك", "derja_ar": "حلّلي الوثيقة هاذي",
             "arabizi": "7allelli el document hedha", "en": "Please analyse this document"}


@pytest.mark.parametrize("langue", list(QUESTIONS))
def test_routeur_cinq_langues(langue):
    assert ir.router(QUESTIONS[langue])["intention"] == "analyse_document"


@pytest.mark.parametrize("langue,attendu", [("fr", "Art. 57"), ("derja_ar", "الفصل 57"), ("en", "Art. 57"), ("ar", "الفصل 57")])
def test_chat_apres_import(langue, attendu):
    cid = f"doc-{langue}"
    assert c.post(URL, params={"exemple": "cdc_anomalies.pdf", "conversation_id": cid}).status_code == 200
    out = c.post("/api/marches/chat", json={"message": QUESTIONS[langue], "conversation_id": cid}).json()
    assert out["intention"] == "analyse_document" and out["mode_llm"].startswith("aucun")
    assert attendu in out["reponse"] and "D4" in out["reponse"] and "{{" not in out["reponse"]
    assert any(s["article"] == "57" for s in out["sources"])


def test_chat_sans_document_demande_l_import():
    out = c.post("/api/marches/chat", json={"message": "Analyse ce document", "conversation_id": "vide"}).json()
    assert out["intention"] == "analyse_document" and "document importé" in out["reponse"]


def test_chat_nouveau_document_nouvelle_reponse():
    """Cache key = resolved parameters: a new import in the same conversation gives a new answer."""
    cid = "doc-cache"
    c.post(URL, params={"exemple": "cdc_conforme.docx", "conversation_id": cid})
    a = c.post("/api/marches/chat", json={"message": "Analyse ce document", "conversation_id": cid}).json()["reponse"]
    c.post(URL, params={"exemple": "cdc_anomalies.pdf", "conversation_id": cid})
    b = c.post("/api/marches/chat", json={"message": "Analyse ce document", "conversation_id": cid}).json()["reponse"]
    assert "cdc_conforme.docx" in a and "cdc_anomalies.pdf" in b


def test_gabarits_analyse_quatre_langues():
    r = ad.analyser(docx(LIGNES_ANOMALIES + [INJECTION]), "x.docx").resultat
    from app.marches import emplacements
    sortie = json.loads(json.dumps({"resultat": r, "source": {"texte": "d"}, "etiquette": "Contractuel"}))
    appel = {"nom": "analyser_document", "entrees": {}, "sortie": sortie}
    cat = emplacements.catalogue([appel], None)
    for lg in ("fr", "ar", "derja_ar", "en"):
        t = gabarits.rendre("analyse_document", lg, [appel], cat, [])
        assert t and "{{" not in t and t.count("- D") == len(r["controles"]), lg
        assert re.search(r"(?m)^- D1 ", t) and len(r["contenu_suspect"]) == 1


def test_cas_reels_gpt_oss_20b():
    """Live check 28/11 (gpt-oss-20b, 3 calls): (1) first prompt -> bare values without passage, all rejected, regex kept;
    (2) with the format example -> the amount read as 350000000 (« 350 000,000 » = millimes) rejected, regex kept 350 000."""
    nus = FauxLLM({"montant_estime": "350 000,000 DT TTC", "procedure": "simplifiee", "pieces": ["CCAP"]})
    r = ad.analyser(pdf(LIGNES_ANOMALIES), "x.pdf", nus).resultat
    assert {x["raison"] for x in r["rejetees"]} <= {"passage source absent", "valeur vide"} and len(r["rejetees"]) == 3
    assert r["valeurs"]["montant_estime"]["methode"] == "regex" and r["synthese"]["anomalie"] == 2
    millimes = FauxLLM({"montant_estime": {"valeur": "350000000", "passage": "Valeur estimée du marché : 350 000,000 DT TTC."},
                        "pieces": [{"valeur": "CCAP", "passage": "Le dossier comprend le cahier des clauses administratives particulières (CCAP)"}]})
    r = ad.analyser(pdf(LIGNES_ANOMALIES), "x.pdf", millimes).resultat
    assert r["rejetees"][0]["raison"] == "valeur absente du passage"
    assert r["valeurs"]["montant_estime"] == {"valeur": 350000, "passage": "Valeur estimée du marché : 350 000,000 DT TTC.",
                                              "methode": "regex"}
    assert {(x["valeur"], x["methode"]) for x in r["valeurs"]["pieces"]} >= {("ccap", "llm")}
