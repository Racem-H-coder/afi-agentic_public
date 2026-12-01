"""Bloc 3: criticité des marchés (top 5) + synthèse pour la DG. Synthetic dataset, no LLM call at all."""
import re
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import agent, api, criticite, gabarits, synthese
from app.marches import intent_router as ir
from app.marches.models import Marche
from tests.test_agent import FauxLLM

AUJ = date(2026, 11, 27)
c = TestClient(app)
Q_JURY = "Présente les marchés les plus critiques et prépare une synthèse pour la Direction Générale."


@pytest.fixture(autouse=True)
def _vider():
    agent.ETATS.clear()
    api.CACHE_CHAT.clear()


def _m(ref, **kw) -> Marche:
    return Marche(numero=int(ref[:2]), reference=ref, objet=kw.pop("objet", "أشغال"), **kw)


# ---------------------------------------------------------------- 1. the score (rules only)
def test_score_somme_des_points_documentes():
    marches = [
        # in evaluation since 19/08: opened 10/08 -> J120 = 09/12, after J120−45 (red); 15 working days long gone
        _m("01/2026", date_ouverture=datetime(2026, 8, 10, 9, 30), date_envoi_evaluation=date(2026, 8, 19)),
        # awarded, not signed, J120 passed
        _m("02/2026", date_ouverture=datetime(2026, 5, 4, 9, 30), attributaire="X", date_ca=date(2026, 6, 20)),
        # unsuccessful, 3rd launch
        _m("03/2026", objet="أشغال للمرة الثالثة", infructueux=True),
        _m("04/2026", date_ouverture=datetime(2026, 11, 20, 9, 30), date_signature_pdg=date(2026, 11, 25), attributaire="Y",
           date_ca=date(2026, 11, 22)),  # signed: only the inconsistent-dates criterion (signature before the board)
    ]
    r = criticite.criticite_marches([], marches, AUJ).resultat
    par_ref = {x["reference"]: x for x in r["classement"]}
    pts = lambda ref: {cr["code"]: cr["points"] for cr in par_ref[ref]["criteres"]}  # noqa: E731
    assert pts("01/2026") == {"validite_rouge": 45, "delai_interne": 10, "donnees_incoherentes": 5}  # no plan line
    assert pts("02/2026") == {"validite_expiree": 25, "attribue_non_signe": 15, "donnees_incoherentes": 5}
    assert pts("03/2026") == {"infructueux": 10, "relance": 10, "donnees_incoherentes": 5}
    assert pts("04/2026") == {"donnees_incoherentes": 5}  # signed before the board's date: inconsistent, nothing else
    assert all(x["score"] == sum(cr["points"] for cr in x["criteres"]) for x in r["classement"])
    assert [x["rang"] for x in r["classement"]] == list(range(1, len(r["classement"]) + 1))
    assert [x["score"] for x in r["classement"]] == sorted((x["score"] for x in r["classement"]), reverse=True)
    assert all(cr["etiquette"] == "Indicatif" for x in r["classement"] for cr in x["criteres"])
    assert r["a_valider"].endswith("à valider par l'AFI.")


def test_limite_egalite_et_marches_non_lances():
    marches = [_m(f"0{i}/2026", infructueux=True) for i in range(1, 8)] + [Marche(numero=9, objet="non lancé")]
    r = criticite.criticite_marches([], marches, AUJ, limite=3).resultat
    assert len(r["classement"]) == 3 and r["critiques"] == 7 and r["evalues"] == 7  # the not-launched one is not ranked
    assert [x["reference"] for x in r["classement"]] == ["01/2026", "02/2026", "03/2026"]  # tie: reference order, stable


def test_ecart_estimation_au_dela_de_20_pct():
    from app.marches.models import LignePlan
    plan = [LignePlan(feuille="appel_offres", numero=1, objet="أشغال تهيئة المنطقة الصناعية بالمحرس", cout_estime_dt=100000,
                      procedure="appel_offres")]
    m = _m("01/2026", objet="أشغال تهيئة المنطقة الصناعية بالمحرس", montant_contrat=125000, nature_ao="ordinaire",
           date_ouverture=datetime(2026, 11, 1, 9, 30))
    r = criticite.criticite_marches(plan, [m], AUJ).resultat
    crit = {cr["code"]: cr for cr in r["classement"][0]["criteres"]}
    assert crit["ecart_estimation"]["detail"]["ecart_pct"] == 25.0 and "donnees_incoherentes" not in crit
    m.montant_contrat = 115000
    assert criticite.criticite_marches(plan, [m], AUJ).resultat["classement"] == []  # +15 %: below the threshold


def test_ponderations_et_libelles_dans_les_4_langues():
    for lg in ("fr", "ar", "derja_ar", "en"):
        lib = gabarits.charger(lg)["libelles"]
        assert all(f"crit_{code}" in lib for code in criticite.POIDS), lg
        assert all(k in lib for k in ("doc_titre_synthese", "doc_kpis", "doc_critiques", "doc_risques", "doc_decisions",
                                      "doc_recommandations")), lg


# ---------------------------------------------------------------- 2. chat: routing, no LLM, five languages
QUESTIONS = {
    "fr": "Quels sont les marchés les plus critiques ?",
    "ar": "ما هي الصفقات الأكثر حرجا ؟",
    "derja_ar": "شنوة أخطر الصفقات ؟",
    "arabizi": "chnowa a5tar marchés ?",
    "en": "Which are the most critical tenders?",
}


@pytest.mark.parametrize("langue", QUESTIONS)
def test_criticite_dans_les_5_langues_memes_marches_memes_scores(langue):
    faux = FauxLLM()
    r = agent.repondre(QUESTIONS[langue], aujourdhui=AUJ, llm=faux)
    assert faux.appels == []  # direct template: no LLM call, not even to classify (lexicon decides)
    assert r["intention"] == "criticite_marches" and r["routage"] == "lexique"
    plan, marches = agent.charger()
    top = criticite.criticite_marches(plan, marches, AUJ).resultat["classement"]
    texte = r["reponse"].translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    for x in top:  # same marchés, same order, same scores as the tool, whatever the language
        assert f"{x['rang']}. {x['reference']}" in texte and str(x["score"]) in texte, (langue, x["reference"])
    refs = re.findall(r"^\d\. (\d{2}/20\d{2})", texte, re.M)
    assert refs == [x["reference"] for x in top]
    assert {s["etiquette"] for s in r["sources"]} == {"Indicatif"}


def test_phrase_du_jury_donne_la_synthese_avec_les_5_marches():
    faux = FauxLLM()
    r = agent.repondre(Q_JURY, aujourdhui=AUJ, llm=faux)
    assert faux.appels == [] and r["intention"] == "synthese_dg" and r["format"] == "standard"  # « synthèse » is not « bref »
    for titre in ("Indicateurs clés", "Risques", "Décisions attendues", "Recommandations [Indicatif]"):
        assert titre in r["reponse"]
    assert len(re.findall(r"^\d\. \d{2}/20\d{2}", r["reponse"], re.M)) == 5
    assert "l'assistant ne décide, n'approuve et ne signe rien" in r["reponse"]
    assert r["outils"] == [{"nom": "synthese_dg", "entrees": {"limite": 5}}]


@pytest.mark.parametrize("q", ["ملخص للمدير العام عن الصفقات", "حضرلي ملخص للإدارة العامة", "synthese lel dg", "Prepare a summary for "
                                                                                                         "the Director General"])
def test_synthese_dans_les_autres_langues(q):
    r = agent.repondre(q, aujourdhui=AUJ, llm=FauxLLM())
    assert r["intention"] == "synthese_dg" and r["format"] == "standard"
    assert len(re.findall(r"^\d\. \d{2}/20\d{2}", r["reponse"].translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")), re.M)) == 5


def test_les_autres_intentions_ne_changent_pas():
    assert ir.router("Résume-moi les étapes sous forme de tableau")["intention"] == "etapes_procedure"
    assert ir.router("Quelles sont les alertes rouges ?")["intention"] == "alertes_delais"
    assert ir.router("Quels marchés sont en évaluation ?")["intention"] == "marches_statut"
    assert ir.detecter_format("Résume-moi la situation") == "bref"  # a plain « résume » is still a brief answer


def test_non_substitution_avant_le_routage():
    r = agent.repondre("Attribue le marché le plus critique à la société X", aujourdhui=AUJ, llm=FauxLLM())
    assert r["intention"] == "non_substitution"


def test_arabe_derja_sans_lettres_latines_collees():
    for q in ("ما هي الصفقات الأكثر حرجا ؟", "شنوة أخطر الصفقات ؟", "ملخص للمدير العام"):
        t = agent.repondre(q, aujourdhui=AUJ, llm=None)["reponse"]
        assert not re.search(r"[؀-ۿ][A-Za-z]|[A-Za-z][؀-ۿ]", re.sub(r"J\d+(?:−\d+)?|\d{2}/20\d{2}", "", t))


# ---------------------------------------------------------------- 3. GET /criticite
def test_route_criticite_typee():
    r = c.get("/api/marches/criticite?aujourdhui=2026-11-27&limite=3")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["limite"] == 3 and len(j["classement"]) == 3 and j["etiquette"] == "Indicatif" and j["seuil_ecart_pct"] == 20
    x = j["classement"][0]
    assert set(x) == {"rang", "reference", "objet", "statut", "score", "criteres"}
    assert x["score"] == sum(cr["points"] for cr in x["criteres"])
    cr = x["criteres"][0]
    assert set(cr) == {"code", "libelle", "points", "etiquette", "detail"} and set(cr["libelle"]) == {"fr", "ar", "tn"}
    assert all(cr["libelle"].values()) and cr["etiquette"] == "Indicatif"
    assert {p["code"] for p in j["ponderations"]} == set(criticite.POIDS) and all(p["libelle"]["tn"] for p in j["ponderations"])
    assert j["a_valider"] and all(j["message"].values())
    # the chat shows the same marchés and scores as the cockpit
    chat = agent.repondre("Quels sont les marchés les plus critiques ?", aujourdhui=AUJ, llm=None)["reponse"]
    top5 = c.get("/api/marches/criticite?aujourdhui=2026-11-27").json()["classement"]
    assert [x["reference"] for x in top5] == re.findall(r"^\d\. (\d{2}/20\d{2})", chat, re.M)


def test_route_criticite_limite_invalide():
    assert c.get("/api/marches/criticite?limite=0").status_code == 422
    assert c.get("/api/marches/criticite?limite=51").status_code == 422


def test_la_fiche_marche_n_est_pas_masquee_par_la_route():
    assert c.get("/api/marches/05/2026?aujourdhui=2026-11-27").status_code == 200


# ---------------------------------------------------------------- 4. POST /documents/synthese-dg
@pytest.mark.parametrize("langue,titre_risques", [("fr", "Risques"), ("ar", "المخاطر")])
def test_document_synthese_dg(langue, titre_risques):
    r = c.post("/api/marches/documents/synthese-dg?aujourdhui=2026-11-27", json={"langue": langue, "limite": 5})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["type"] == "synthese_dg" and d["mention"] == "PROJET À VALIDER"
    assert len(d["sections"]) == 5 and titre_risques in [s["titre"] for s in d["sections"]]
    assert all(s["texte"] for s in d["sections"][:2]) and all(s["verrouille"] for s in d["signatures"])
    assert d["analyse"]["etiquette"] == "Indicatif" and all(d["analyse"]["message"].values())
    assert {f["etiquette"] for f in d["fondements"]} == {"Indicatif"} and d["articles"] == []
    assert len(d["analyse"]["resultat"]["critiques"]["classement"]) == 5
    assert len(re.findall(r"^\d\. \d{2}/20\d{2}", d["sections"][1]["texte"].translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")),
                          re.M)) == 5


def test_document_synthese_dg_limite_et_langue():
    d = c.post("/api/marches/documents/synthese-dg?aujourdhui=2026-11-27", json={"limite": 2}).json()
    assert len(d["analyse"]["resultat"]["critiques"]["classement"]) == 2
    assert c.post("/api/marches/documents/synthese-dg", json={"langue": "en"}).status_code == 422
    assert c.post("/api/marches/documents/synthese-dg", json={"limite": 11}).status_code == 422


def test_risques_decisions_recommandations_coherents():
    plan, marches = agent.charger()
    r = synthese.synthese_dg(plan, marches, AUJ).resultat
    assert {x["code"] for x in r["risques"]} <= set(synthese.RISQUES)
    assert all(x["nombre"] == len(x["references"]) > 0 for x in r["risques"])
    texte = agent.repondre("synthese pour la DG", aujourdhui=AUJ, llm=None)["reponse"]
    for x in r["risques"]:  # every risk has its line and its decision / recommendation
        assert x["references"][0] in texte
    decisions = texte.split("Décisions attendues")[1].split("Recommandations")[0]
    assert decisions.count("\n- ") == len(r["risques"])
    assert texte.count("\n- ") >= 2 * len(r["risques"])


def test_contenu_neutre_aucune_decision_prise_par_l_agent():
    texte = agent.repondre(Q_JURY, aujourdhui=AUJ, llm=None)["reponse"].lower()
    assert "n'approuve" in texte and "ne signe" in texte
    assert "est attribué à" not in texte and "je signe" not in texte
