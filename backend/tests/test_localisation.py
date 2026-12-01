"""Decree articles endpoint, rule messages in fr / ar / tn, article label rendered by the code (synthetic data, no LLM)."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import agent, api, emplacements
from app.marches.rules import seuils
from tests.test_agent import FauxLLM

c = TestClient(app)
M = "/api/marches"


# ---------------------------------------------------------------- 1. GET /articles/{n}
@pytest.mark.parametrize("langue,mot", [("fr", "procédure simplifiée"), ("ar", "المبسطة")])
def test_article_du_decret(langue, mot):
    a = c.get(f"{M}/articles/51?langue={langue}").json()
    assert a["numero"] == "51" and a["langue"] == langue and mot in a["titre"] + a["texte"]
    assert a["version"].startswith("consolidée") and a["lien"].startswith("https://")


def test_article_introuvable_ou_invalide():
    assert c.get(f"{M}/articles/999").status_code == 404
    assert c.get(f"{M}/articles/AFI-PEN-1").status_code == 422  # internal AFI notes are not served here
    assert c.get(f"{M}/articles/51?langue=en").status_code == 422


# ---------------------------------------------------------------- 2. message {fr, ar, tn}
def _seuil(**p):
    return c.post(f"{M}/simuler-seuil", json=p).json()


@pytest.mark.parametrize("payload,statut,mots", [
    ({"nature": "travaux", "montant": 350000, "procedure_choisie": "appel_offres"}, "non_recommande",  # heavier than the tranche (rule change 29/11)
     ("Non recommandé", "غير موصى به", "موش موصى بيه")),
    ({"nature": "travaux", "montant": 350000, "procedure_choisie": "consultation"}, "anomalie",
     ("Anomalie", "إخلال", "إخلال")),
    ({"nature": "tic", "montant": 250000, "procedure_choisie": "simplifiee", "valeur_estimee": False, "ttc": None},
     "a_verifier", ("À vérifier", "التثبت", "يثبّت")),
])
def test_message_seuil_trois_langues(payload, statut, mots):
    v = _seuil(**payload)["verification"]
    assert v["resultat"]["statut"] == statut and v["resultat"]["message"]  # French field kept
    msg = v["message"]
    for cle, mot in zip(("fr", "ar", "tn"), mots):
        assert mot in msg[cle], (cle, msg[cle])
    assert "350 000 DT" in msg["fr"] or "250 000 DT" in msg["fr"]
    assert "Art. 5" in msg["fr"] or "Art. 41" in msg["fr"]
    assert "الفصل" in msg["ar"] and "الفصل" in msg["tn"] and " د" in msg["ar"]


def test_message_seuil_nature_a_confirmer():
    v = seuils.verifier_procedure("travaux", 250000, "simplifiee")
    r = api._loc(v, "seuil_procedure", "verifier_procedure", statut_ligne="nature_a_confirmer")
    assert "Nature à confirmer" in r.message.fr and r.message.ar and r.message.tn
    assert "Procédure conforme" not in r.message.fr  # the line status wins over the nature's own verdict


def test_message_organes_penalites_avenant():
    s = _seuil(nature="travaux", montant=350000, procedure_choisie="consultation")
    assert "Art. 51" in s["organes"]["message"]["fr"] and "الفصل 51" in s["organes"]["message"]["tn"]
    p = c.post(f"{M}/penalites", json={"montant_ht": 1000000, "taux": "1/1000", "jours_retard": 80}).json()["message"]
    assert "80 000 DT" in p["fr"] and "50 000 DT" in p["fr"] and "50 000 د" in p["ar"] and "(الفصل 171) [ترتيبي]" in p["ar"]
    a = c.post(f"{M}/avenant", json={"montant_initial": 1000000, "montant_nouveau": 1230000}).json()["message"]
    assert "+23 %" in a["fr"] and "Art. 85" in a["fr"] and "الفصل 85" in a["ar"] and a["tn"]


def test_message_alertes():
    al = c.get(f"{M}/alertes?aujourdhui=2026-11-27").json()
    assert al and all(a["message"] for a in al)  # French field kept
    ev = next(a for a in al if a["code"] == "EVALUATION_VALIDITE_OFFRES")
    m = ev["messages"]
    assert m["fr"].startswith(ev["reference"]) and "jours" in m["fr"] and "يوم" in m["tn"] and "صلاحية العروض" in m["ar"]
    assert all(a["messages"]["fr"] for a in al)


# ---------------------------------------------------------------- 5. article label rendered by the code
@pytest.mark.parametrize("texte,langue,attendu", [
    ("({{art.51}})", "fr", "(Art. 51)"),
    ("({{art.51}})", "arabizi", "(Art. 51)"),
    ("({{art.51}})", "ar", "(الفصل 51)"),
    ("({{ art.51 }})", "derja_ar", "(الفصل 51)"),
    ("Art. {{art.58}}", "ar", "الفصل 58"),  # label written before the marker: not doubled
    ("selon l'article 85 et el fasl 9", "arabizi", "selon l'Art. 85 et Art. 9"),
    ("حسب المادة 72 و Art. 51", "derja_ar", "حسب الفصل 72 و الفصل 51"),
    ("الفصل 63 et الفصول 63", "fr", "Art. 63 et Art. 63"),
    ("articles 63 à 71", "ar", "الفصول 63 à 71"),
])
def test_libeller_articles(texte, langue, attendu):
    assert emplacements.libeller_articles(texte, langue) == attendu


def test_prompts_ne_demandent_plus_le_libelle():
    for gabarit in (agent.REDACTION, agent.REDACTION_EMPL):
        assert "{{{{art.N}}}}" in gabarit and "« Art. N »" not in gabarit
    assert all("{{art." in ex for ex in agent.FEW_SHOT.values())


Q72 = "قداش عندها لجنة المراقبة باش تعطي رأيها في تقرير التقييم؟"


@pytest.mark.parametrize("brouillon", ["تعطي رأيها في أجل أقصاه 20 يوم ({{art.72}}).",
                                       "تعطي رأيها في أجل أقصاه 20 يوم (Art. 72)."])
def test_reponse_llm_libellee_par_le_code(brouillon):
    out = agent.repondre(Q72, aujourdhui=date(2026, 11, 27), llm=FauxLLM(textes=[brouillon]))
    assert out["langue"] == "derja_ar" and "الفصل 72" in out["reponse"]
    assert "Art." not in out["reponse"] and "{{" not in out["reponse"]
