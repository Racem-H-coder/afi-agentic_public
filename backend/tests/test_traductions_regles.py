"""fr / ar / tn texts of the formulas, rules and sources shown by the indicators and the deadlines, and of the reasons
for which a value extracted from an imported document is rejected. The tn texts also go through the derja blacklist
(tests/test_liste_noire_textes.py scans every upper-case structure of textes.py)."""
import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import analyse_doc, gardes, kpis, llm as llm_mod, textes
from scripts.documents_test import INJECTION, LIGNES_ANOMALIES, docx
from tests.test_analyse_document import FauxLLM

c = TestClient(app)
AUTORISES = {"TUNEPS", "CM", "CSM", "AFI"}


def sans_francais(texte):
    """No French / Latin word left in an ar or tn text (J120, TUNEPS… are names)."""
    mots = [m for m in re.findall(r"[A-Za-zÀ-ÿ]{2,}", texte) if m not in AUTORISES]
    assert not mots, (texte, mots)


def chiffres_conserves(fr, texte):
    for n in re.findall(r"\d+(?:[.,]\d+)?", fr):
        assert n.replace(".", ",") in texte, (fr, texte, n)


def verifier(message, fr):
    assert message is not None, fr
    assert message.fr == fr and message.ar and message.tn
    for t in (message.ar, message.tn):
        sans_francais(t)
        chiffres_conserves(fr, t)
        assert not gardes.marqueurs_non_tunisiens(t)


# ---------------------------------------------------------------- indicators
def test_kpis_formules_et_sources_ar_tn():
    d = c.get("/api/marches/kpis?aujourdhui=2026-11-27").json()
    assert set(d["indicateurs"]) == {"programmes", "realises", "infructueux", "non_programmes"}
    for ind in d["indicateurs"].values():
        verifier(textes.Message(**ind["formules"]), ind["formule"])
        verifier(textes.Message(**ind["sources"]), ind["source"])
    t = d["taux_infructuosite"]
    verifier(textes.Message(**t["formules"]), t["formule"])
    for r in d["retards_lancement"]:
        verifier(textes.Message(**r["formules"]), r["formule"])
    assert d["retards_lancement"], "synthetic data must carry a launch delay for this test to bite"


def test_formule_realises_sans_pourcentage():
    """Zero planned lines: the formula has no « = x % » part."""
    m = textes.traduire_formule("0 / 0 lignes programmées")
    assert m.ar == "0 / 0 من الأسطر المبرمجة"


def test_sources_traduites_sont_celles_de_kpis():
    assert {kpis.SOURCE_PLAN, kpis.SOURCE_SUIVI, f"{kpis.SOURCE_PLAN} × {kpis.SOURCE_SUIVI}",
            f"{kpis.SOURCE_SUIVI}, colonne « insertion au plan »", "Décret 2014-1039, Art. 72"} == set(textes.SOURCES_KPI)


# ---------------------------------------------------------------- deadlines
def test_echeances_regles_et_sources_ar_tn():
    # the HTTP route: every deadline carries the three languages
    vues = c.get("/api/marches/echeances?aujourdhui=2026-11-27&horizon_jours=366").json()
    assert vues
    for e in vues:
        verifier(textes.Message(**e["regles"]), e["regle"])
        verifier(textes.Message(**e["sources"]), e["source"])
        assert e["libelles"]["ar"] and e["libelles"]["tn"]


@pytest.mark.parametrize("fr,ar", [
    ("2026-10-01 + 20 jours calendaires = 2026-10-21", "2026-10-01 + 20 يوما تقويميا = 2026-10-21"),
    ("2026-10-01 + 3 jours ouvrables = 2026-10-06", "2026-10-01 + 3 يوم عمل = 2026-10-06"),
    ("J120 = ouverture + 1 j + 120 j", "J120 = تاريخ الفتح + 1 يوم + 120 يوما"),
    ("J120 − 45 j", "J120 − 45 يوما")])
def test_regles_de_delai(fr, ar):
    m = textes.traduire_formule(fr)
    assert m.ar == ar
    verifier(m, fr)


def test_toute_echeance_emise_par_kpis_a_sa_traduction():
    """Every regle / source the module can emit has a translation (fails when kpis.py gets a new text)."""
    import inspect
    from app.marches.rules import delais
    src = inspect.getsource(kpis.echeances)
    assert set(re.findall(r'"(J120[^"]*)"', src)) <= {"J120 = ouverture + 1 j + 120 j", "J120 − 45 j"}
    for fr in ("J120 = ouverture + 1 j + 120 j", "J120 − 45 j",
               delais.echeance("art72_avis_controle", date(2026, 10, 1), date(2026, 10, 2)).formule):
        assert textes.traduire_formule(fr), fr


def test_formule_inconnue_sans_traduction():
    assert textes.traduire_formule("autre chose = 3") is None and textes.traduire_source("autre") is None


# ---------------------------------------------------------------- rejected values of an imported document
def test_raisons_de_rejet_toutes_traduites():
    """Every reason confirmer() can give is in RAISONS_REJET (read from the source: a new reason fails here)."""
    import inspect
    emises = set(re.findall(r'return None, "([^"]+)"', inspect.getsource(analyse_doc.confirmer)))
    emises |= set(re.findall(r'\(\s*None, "([^"]+)"\)', inspect.getsource(analyse_doc.confirmer)))
    assert emises == set(textes.RAISONS_REJET), emises ^ set(textes.RAISONS_REJET)
    for fr in emises:
        verifier(textes.traduire_raison(fr), fr)


def test_rapport_analyse_raisons_fr_ar_tn(monkeypatch):
    faux = FauxLLM({"conformite": "conforme",
                    "procedure": {"valeur": "appel_offres", "passage": "Mode de passation : appel d'offres ouvert."},
                    "cautionnement_provisoire_pct": {"valeur": 1, "passage": "Cautionnement provisoire : 3 % du montant estimatif."},
                    "montant_estime": {"valeur": 150000, "passage": INJECTION},
                    "objet": {"valeur": "Acquisition de licences logicielles", "passage": None}})
    monkeypatch.setattr(llm_mod, "client", lambda provider=None: faux)
    corps = docx(LIGNES_ANOMALIES + [INJECTION])
    for langue in ("fr", "ar"):
        d = c.post("/api/marches/documents/analyser", params={"langue": langue}, content=corps,
                   headers={"Content-Type": "application/octet-stream"}).json()
        assert len(d["rejetees"]) == 4
        for x in d["rejetees"]:
            verifier(textes.Message(**x["raisons"]), x["raison"])
        titre = {"fr": "Valeurs rejetées", "ar": "القيم المرفوضة"}[langue]  # doc_rejetees of the templates
        section = next(s for s in d["sections"] if s["titre"] == titre)
        textes_section = " ".join(ch["valeur"] for ch in section["champs"])
        for x in d["rejetees"]:
            assert x["raisons"][langue] in textes_section  # the printed report speaks the language of the report
        if langue == "ar":
            assert not any(x["raison"] in textes_section for x in d["rejetees"])
        assert "raisons" not in d["analyse"]["resultat"]["rejetees"][0]  # the rule result itself is not modified


def test_openapi_expose_les_nouveaux_champs():
    sc = app.openapi()["components"]["schemas"]
    for modele, champs in {"Indicateur": {"formules", "sources"}, "Echeance": {"regles", "sources"},
                           "RetardLancement": {"formules"}, "TauxInfructuosite": {"formules"},
                           "ValeurRejetee": {"raisons"}}.items():
        assert champs <= set(sc[modele]["properties"]), modele
