"""Reading the planning in the chat (planning_lecture): same function as GET /planning, Python text. No LLM."""
from datetime import date

import pytest

from app.marches import agent, planning_chat
from app.marches import intent_router as ir
from app.marches.ingest_excel import charger
from app.marches.rules import ordonnancement

AUJ = date(2026, 11, 29)
LECTURES = {"fr": ("donner moi le planning de mois de aout", 8), "fr2": ("quelle est la charge des commissions en octobre ?", 10),
            "fr3": ("planning 2026", None), "ar": ("قداش من صفقة في التقييم في أوت ؟", 8),
            "arabizi": ("planning mta3 chhar 8", 8), "en": ("what is the workload in August?", 8)}


@pytest.mark.parametrize("cle", LECTURES)
def test_lecture_du_planning(cle):
    q, mois = LECTURES[cle]
    assert ir.router(q)["intention"] == "planning_lecture"
    r = agent.repondre(q, aujourdhui=AUJ, llm=None)
    assert r["intention"] == "planning_lecture" and r["parametres"]["mois"] == mois
    assert "(/planning)" in r["reponse"]


def test_memes_chiffres_que_la_vue_planning():
    r = agent.repondre("donner moi le planning de mois de aout", aujourdhui=AUJ, llm=None)
    vue = ordonnancement.planning(*charger(), 2026)["mois"][7]
    for t in ("consultation", "simplifiee", "appel_offres"):
        n = vue["charge"][t]
        assert f": {n} marché(s)" in r["reponse"]


def test_planifier_reste_planifier():
    r = agent.repondre("Planifie un projet de travaux à 450 000 DT TTC", aujourdhui=AUJ, llm=None)
    assert r["intention"] == "planifier" and r["planning"] is not None
    assert ir.router("Quand lancer le projet de travaux d'aménagement de 450 000 DT TTC ?")["intention"] == "planifier"


def test_statistique_par_mois_reste_statistique():
    assert ir.router("Montre-moi le graphique des marchés lancés par mois.")["intention"] == "statistique"


def test_graphique_du_planning():
    r = agent.repondre("planning 2026 en graphique", aujourdhui=AUJ, llm=None)
    g = r["graphique"]
    assert g and [s["cle"] for s in g["series"]] == ["consultation", "simplifiee", "appel_offres"] and len(g["donnees"]) == 12


def test_mois_et_annee():
    assert planning_chat.mois("planning de juillet 2027") == 7 and planning_chat.annee("planning de juillet 2027") == 2027
    assert planning_chat.annee("planning") == 2026
