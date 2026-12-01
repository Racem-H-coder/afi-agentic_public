"""Session B2 — business journeys of the jury guide. Synthetic dataset, LLM mocked (FauxLLM) or off.

1. preparing a marché (« L'AFI souhaite acquérir 50 ordinateurs. Aide-moi à préparer ce marché. »).
"""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import agent, api
from app.marches import intent_router as ir
from app.marches.rules import preparation
from tests.test_agent import FauxLLM

AUJ = date(2026, 11, 27)
c = TestClient(app)
Q_PREP = "L'AFI souhaite acquérir 50 ordinateurs. Aide-moi à préparer ce marché."


@pytest.fixture(autouse=True)
def _vider():
    agent.ETATS.clear()
    api.CACHE_CHAT.clear()


# ---------------------------------------------------------------- 1. preparing a marché: rules
def test_nature_du_besoin():
    assert preparation.classer_besoin("50 ordinateurs").resultat["nature"] == "tic"
    assert preparation.classer_besoin("اقتناء 50 حاسوب").resultat["nature"] == "tic"  # « اقتناء » alone = supplies
    assert preparation.classer_besoin("اقتناء معدات الإعلامية").resultat["nature"] == "tic"
    assert preparation.classer_besoin("اقتناء أثاث المكاتب").resultat["nature"] == "fournitures_services"


def test_quantite_et_designation():
    assert preparation.quantite_designation("acquérir 50 ordinateurs pour 180 000 DT") == (50, "ordinateurs")
    assert preparation.quantite_designation("plan 2026 : 3 imprimantes laser") == (3, "imprimantes laser")
    assert preparation.quantite_designation("180 000 DT TTC")[0] != 180  # an amount is never a quantity
    assert preparation.quantite_designation("en 2026")[0] is None


def test_calendrier_indicatif():
    ao = preparation.calendrier_indicatif("appel_offres", date(2026, 12, 1)).resultat["jalons"]
    d = {j["jalon"]: j["date"] for j in ao}
    assert d["date_limite_offres_ao"] == "2026-12-31"  # publication + 30 days (Art. 53), at the earliest
    assert d["convocation"] == "2026-12-28"  # 3 working days before (Art. 58)
    assert d["validite_offres"] == "2027-05-01"  # J120 = deadline + 1 + 120 days
    simp = preparation.calendrier_indicatif("simplifiee", date(2026, 12, 1)).resultat["jalons"]
    assert [j["date"] for j in simp][1:] == [None] * 4  # no duration in the decree: no made-up date
    fixe = preparation.calendrier_indicatif("simplifiee", date(2026, 12, 1), date(2026, 12, 21)).resultat["jalons"]
    assert {j["jalon"]: j["date"] for j in fixe}["convocation"] == "2026-12-16"
    assert {j["etiquette"] for j in simp} <= {"Indicatif", "Interne AFI"}


def test_rapprochement_et_fractionnement():
    plan, marches = agent.charger()
    r = preparation.rapprocher_besoin("50 ordinateurs", "tic", plan, marches, lambda m: "x").resultat
    assert r["non_programme"] and r["fractionnement_a_verifier"]  # synthetic plan: no TIC line; 04/2026 = TIC licences
    assert [x["reference"] for x in r["meme_nature"]] == ["04/2026"] and r["rapproches"] == []
    r = preparation.rapprocher_besoin("licences de logiciels bureautiques", "tic", plan, marches, lambda m: "x").resultat
    assert [x["reference"] for x in r["rapproches"]] == ["04/2026"]  # same family of objects: « à confirmer »


# ---------------------------------------------------------------- 1. chat: no amount -> thresholds table + question
def test_preparer_sans_montant():
    r = agent.repondre(Q_PREP, aujourdhui=AUJ, llm=None, conversation_id="p1")
    assert r["intention"] == "preparer_marche" and r["parametres"]["quantite"] == 50
    assert r["parametres"]["nature"] == "tic" and r["parametres"]["montant"] is None
    t = r["reponse"]
    assert "| moins de 100 000 DT | consultation (Art. 5)" in t and "de 100 000 DT à 200 000 DT" in t
    assert "plus de 200 000 DT | appel d'offres (Art. 41)" in t and "indiquez la valeur estimée TTC" in t
    assert "non programmé" in t and "04/2026" in t and "(Art. 9)" in t
    assert any("manquant" in a for a in r["avertissements"])
    assert {"5", "9", "50"} <= {s["article"] for s in r["sources"] if s.get("article")}


def test_preparer_completion_puis_correction_du_montant():
    agent.repondre(Q_PREP, aujourdhui=AUJ, llm=None, conversation_id="p2")
    r = agent.repondre("180 000 DT TTC", aujourdhui=AUJ, llm=None, conversation_id="p2")
    assert r["intention"] == "preparer_marche" and r["routage"] == "correction"
    assert r["parametres"]["montant"] == 180000 and r["parametres"]["quantite"] == 50
    assert {"parametre": "montant", "ancien": None, "nouveau": 180000} in r["correction"]
    t = r["reponse"]
    assert t.startswith("J'ai pris en compte : ") and "base TTC" in t
    assert "la procédure simplifiée (Art. 50)" in t and "Commission d'achats spécifique" in t
    assert "(Art. 29)" in t and "Art. 30" in t and "Calendrier indicatif [Indicatif]" in t and "27/11/2026" in t
    assert "programmation → besoin" in t and "PROJET À VALIDER" in t
    r = agent.repondre("non, 250 000", aujourdhui=AUJ, llm=None, conversation_id="p2")
    assert r["parametres"]["montant"] == 250000 and r["correction"] == [
        {"parametre": "montant", "ancien": 180000, "nouveau": 250000}]
    assert "au lieu de 180 000 DT" in r["reponse"] and "l'appel d'offres (Art. 41)" in r["reponse"]
    assert "Commission d'ouverture des offres" in r["reponse"] and "27/12/2026" in r["reponse"]  # +30 days (Art. 53)


@pytest.mark.parametrize("q,langue", [
    (Q_PREP, "fr"),
    ("الوكالة ترغب في اقتناء 50 حاسوب، ساعدني على إعداد الصفقة", "ar"),
    ("نحب نشريو 50 حاسوب، حضرلي الصفقة", "derja_ar"),
    ("n7eb nechri 50 ordinateur, 7adharli el marché", "arabizi"),
    ("AFI wants to buy 50 computers. Help me prepare this tender.", "en"),
])
def test_preparer_cinq_langues_sans_llm(q, langue):
    """Same intent, nature, quantity and articles in 5 languages; the answer is a template: the LLM is never called."""
    llm = FauxLLM()
    r = agent.repondre(q, aujourdhui=AUJ, llm=llm)
    assert (r["langue"], r["intention"], r["parametres"]["nature"], r["parametres"]["quantite"]) == (
        langue, "preparer_marche", "tic", 50)
    assert llm.appels == []
    assert {"5", "9", "50"} <= {s["article"] for s in r["sources"] if s.get("article")}
    assert "200 000" in r["reponse"] and "04/2026" in r["reponse"]


def test_preparer_lexique_ne_capte_pas_une_question_de_seuil():
    assert ir.router("Des fournitures de 150 000 DT peuvent-elles être passées par consultation ?")["intention"] == \
        "seuil_procedure"


# ---------------------------------------------------------------- 1. document
def test_document_preparation():
    d = c.post("/api/marches/documents/preparation?aujourdhui=2026-11-27",
               json={"objet": "50 ordinateurs", "montant_estime_ttc": 250000, "date_publication": "2026-12-01"}).json()
    assert d["type"] == "preparation" and d["mention"] == "PROJET À VALIDER"
    assert all(s["verrouille"] for s in d["signatures"])
    titres = [s["titre"] for s in d["sections"]]
    assert titres[1] == "Procédure et organes" and any(t.startswith("Fractionnement (Art. 9)") for t in titres)
    cal = next(s for s in d["sections"] if s["titre"].startswith("Calendrier"))
    assert [ch["valeur"] for ch in cal["champs"]][:3] == ["01/12/2026", "31/12/2026", "28/12/2026"]
    assert d["analyse"]["resultat"]["procedure"] == "appel_offres" and {"9", "29", "30", "41"} <= {
        a["numero"] for a in d["articles"]}
    sans = c.post("/api/marches/documents/preparation", json={"objet": "50 ordinateurs"}).json()
    assert sans["sections"][1]["titre"] == "Procédure selon la valeur estimée TTC"
    assert sans["sections"][0]["champs"][3]["a_completer"]
    assert c.post("/api/marches/documents/preparation", json={"objet": "xyz abc"}).status_code == 422


# ---------------------------------------------------------------- 2. progress analysis (40 % done, 65 % of the time)
from app.marches.rules import avancement  # noqa: E402

Q_AV = "Le marché est réalisé à 40 %, alors que 65 % du délai contractuel est écoulé. Analyse la situation."


def test_regle_avancement():
    r = avancement.analyser_avancement(40, 65).resultat
    assert (r["ecart_points"], r["indice"], r["duree_projetee_pct"], r["niveau_risque"]) == (25, 0.62, 162.5, "eleve")
    assert r["penalites"] is None and r["manquants"] == ["delai_contractuel_jours", "montant_ht", "taux"]
    assert {a["code"] for a in r["actions"]} >= {"ordre_service", "planning_rattrapage", "verifier_suspension",
                                                 "avenant_delai"}
    assert {a["article"] for a in r["actions"]} - {None} == {"83", "86", "171"}
    r = avancement.analyser_avancement(40, 65, 300, 1_200_000, "1/1000").resultat
    assert (r["jours_ecoules"], r["duree_projetee_jours"], r["retard_projete_jours"]) == (195, 488, 188)  # 487,5 -> 488
    p = r["penalites"]["resultat"]
    assert (p["penalites_calculees"], p["plafond"], p["penalites_retenues"], p["plafonnees"]) == (225600, 60000, 60000, True)
    assert avancement.analyser_avancement(60, 65).resultat["niveau_risque"] == "faible"  # index 0,92
    assert avancement.analyser_avancement(55, 65).resultat["niveau_risque"] == "modere"  # index 0,85
    assert avancement.analyser_avancement(90, 110).resultat["niveau_risque"] == "eleve"  # period exceeded
    ok = avancement.analyser_avancement(70, 65, 300).resultat
    assert not ok["en_retard"] and ok["retard_projete_jours"] == 0 and [a["code"] for a in ok["actions"]] == ["suivi_normal"]
    assert avancement.analyser_avancement(0, 30).resultat["duree_projetee_pct"] is None  # no pace, no projection
    with pytest.raises(ValueError):
        avancement.analyser_avancement(120, 65)


@pytest.mark.parametrize("q", [
    Q_AV,
    "65 % du délai contractuel est écoulé et le marché est réalisé à 40 %",  # order reversed
    "الصفقة منجزة بنسبة 40% في حين مضى 65% من الأجل التعاقدي",
    "الخدمة تقدمت 40% أما فات 65% من الآجال، شنوة نعملو؟",
    "el marché t9addem b 40% w fet 65% mel delai, chnowa na3mlou?",
    "The contract is 40% complete while 65% of the contractual time has elapsed.",
])
def test_extraction_avancement(q):
    assert ir.router(q)["intention"] == "analyse_avancement"
    p = ir.extraire_parametres("analyse_avancement", q)[0]
    assert (p["pct_realise"], p["pct_delai_ecoule"]) == (40, 65)


def test_avancement_routage_sans_pourcentage():
    assert ir.router("Pénalités pour 500 000 DT, 1/1000, 30 jours de retard")["intention"] == "penalites"
    assert ir.router("Où en est l'avancement du 11/2026 ?")["intention"] == "marches_statut"


def test_avancement_partiel_puis_complete():
    llm = FauxLLM()
    r = agent.repondre(Q_AV, aujourdhui=AUJ, llm=llm, conversation_id="av1")
    assert r["intention"] == "analyse_avancement" and llm.appels == []  # template rendering, no LLM call
    t = r["reponse"]
    assert "retard de 25 points" in t and "indice de performance 0,62" in t and "162,5 %" in t
    assert "Niveau de risque : élevé [Indicatif]" in t and "(Art. 83) [Réglementaire]" in t and "(Art. 86)" in t
    assert "ordre de service" in t and "planning de rattrapage" in t and "le délai contractuel (en jours)" in t
    assert any("manquant" in a for a in r["avertissements"])
    r = agent.repondre("Délai contractuel 300 jours, montant 1 200 000 DT HT, taux de pénalité 1/1000", aujourdhui=AUJ,
                       llm=llm, conversation_id="av1")
    assert r["intention"] == "analyse_avancement" and r["routage"] == "correction" and llm.appels == []
    assert r["parametres"]["pct_realise"] == 40 and r["parametres"]["delai_contractuel_jours"] == 300
    t = r["reponse"]
    assert t.startswith("J'ai pris en compte : délai contractuel 300 jours")
    assert "retard projeté de 188 jours" in t and "× 1/1000 × 188 jours = 225 600 DT" in t
    assert "pénalités plafonnées à 60 000 DT (Art. 171) [Réglementaire]" in t and "il me manque" not in t
    lab = {(s.get("article"), s["texte"][:8]) for s in r["sources"]}
    assert {("83", "Décret 2"), ("86", "Décret 2")} <= lab and any("Note AFI" in s["texte"] for s in r["sources"])


@pytest.mark.parametrize("q,langue,mot", [
    (Q_AV + " Délai de 300 jours.", "fr", "188 jours"),
    ("الصفقة منجزة بنسبة 40% في حين مضى 65% من الأجل التعاقدي، أجل التنفيذ 300 يوم", "ar", "188 يوم"),
    ("الخدمة تقدمت 40% أما فات 65% من الآجال، الأجل 300 يوم، شنوة نعملو؟", "derja_ar", "188 يوم"),
    ("el marché t9addem b 40% w fet 65% mel delai, 300 jours, chnowa na3mlou?", "arabizi", "188 يوم"),
    ("The contract is 40% complete while 65% of the 300 days contractual time has elapsed.", "en", "188 days"),
])
def test_avancement_cinq_langues(q, langue, mot):
    llm = FauxLLM()
    r = agent.repondre(q, aujourdhui=AUJ, llm=llm)
    assert (r["langue"], r["intention"], r["parametres"]["delai_contractuel_jours"]) == (langue, "analyse_avancement", 300)
    assert llm.appels == [] and mot in r["reponse"] and "{{" not in r["reponse"]
    assert {"83", "86", "171"} <= {s["article"] for s in r["sources"] if s.get("article")}


# ---------------------------------------------------------------- objet is the short noun phrase of the purchase
@pytest.mark.parametrize("q,objet", [
    (Q_PREP, "50 ordinateurs"),
    ("الوكالة ترغب في اقتناء 50 حاسوب، ساعدني على إعداد الصفقة", "50 حاسوب"),
    ("نحب نشريو 50 حاسوب، حضرلي الصفقة", "50 حاسوب"),
    ("n7eb nechri 50 ordinateur, 7adharli el marché", "50 ordinateur"),
    ("AFI wants to buy 50 computers. Help me prepare this tender.", "50 computers"),
    ("Je veux acheter des licences antivirus. Aide-moi à préparer ce marché.", "licences antivirus"),
])
def test_objet_court(q, objet):
    p = agent.repondre(q, aujourdhui=AUJ, llm=None)["parametres"]
    assert p["objet"] == objet and p["demande"] == q
    assert p["nature"] == "tic"


def test_objet_court_dans_la_fiche_et_le_gabarit():
    r = agent.repondre(Q_PREP, aujourdhui=AUJ, llm=None)
    assert "Besoin : 50 × ordinateurs" in r["reponse"] and "préparer ce marché" not in r["reponse"]
    d = TestClient(app).post("/api/marches/documents/preparation", json={"objet": "50 ordinateurs"}).json()
    assert "préparer ce marché" not in str(d)
