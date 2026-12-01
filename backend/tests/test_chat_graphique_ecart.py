"""Gap chart (ecart_estimation + « graphique / رسم / chart »): bars computed in Python from the gap tool. No LLM."""
from datetime import date

import pytest

from app.marches import agent
from app.marches import intent_router as ir

AUJ = date(2026, 11, 29)
QUESTIONS = {"fr": "Donne-moi l'écart estimation / attribution dans un graphique",
             "ar": "أعطني الفارق بين الكلفة التقديرية والمبلغ المسند في رسم بياني",
             "tn": "عطيني الفرق بين الكلفة التقديرية والمبلغ في رسم",
             "arabizi": "a3tini el ecart estimation w attribution fi graphique",
             "en": "Show the estimation gap in a chart"}


@pytest.mark.parametrize("langue", QUESTIONS)
def test_graphique_ecart(langue):
    r = agent.repondre(QUESTIONS[langue], aujourdhui=AUJ, llm=None)
    assert r["intention"] == "ecart_estimation"
    g = r["graphique"]
    sortie = agent.t_ecart_estimation()
    if not sortie["ecarts"]:
        assert g is None
        return
    assert g["type"] == "bar" and [s["cle"] for s in g["series"]] == ["estime", "attribue"]
    assert [d["estime"] for d in g["donnees"]] == [e["estime_dt"] for e in sortie["ecarts"]]
    assert g["etiquette"] in ("Indicatif", "استرشادي", "Indicative") or g["etiquette"]


def test_ecart_sans_graphique_reste_sans_graphique():
    r = agent.repondre("Quel est l'écart entre estimation et attribution ?", aujourdhui=AUJ, llm=None)
    assert r["intention"] == "ecart_estimation" and r["graphique"] is None


def test_graphique_statistique_inchange():
    assert ir.router("Montre-moi le graphique des marchés lancés par mois.")["intention"] == "statistique"
