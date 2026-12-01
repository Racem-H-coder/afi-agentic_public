"""Ambiguous question (no procurement term, no relevant article): the agent asks for a precision, without LLM."""
import re
from datetime import date

import pytest

from app.marches import agent
from app.marches import intent_router as ir
from tests.test_agent import FauxLLM

AUJ = date(2026, 11, 27)


@pytest.mark.parametrize("q, langue", [
    ("aatini kdech dakhalt fi novembre", "arabizi"),
    ("Combien j'ai encaissé en novembre ?", "fr"),
    ("How much did I earn in November?", "en"),
    ("كم ربحت في نوفمبر", "ar"),
])
def test_precision_demandee_dans_la_langue_sans_llm(q, langue):
    f = FauxLLM(json_={"classer": {"intention": "alertes_delais"}})  # a wrong LLM class must not decide anything
    out = agent.repondre(q, aujourdhui=AUJ, llm=None)
    assert out["intention"] == "precision" and out["langue"] == langue and out["routage"] == "garde"
    assert out["reponse"] == agent.PRECISION[langue] and out["reponse"].count("\n- ") == 3
    assert out["outils"] == [] and out["sources"] == [] and out["mode_llm"].startswith("aucun")
    assert agent.repondre(q, aujourdhui=AUJ, llm=f)["intention"] == "precision"  # LLM wrongly classes it: still a question


def test_textes_de_precision_tous_differents_des_refus():
    assert set(agent.PRECISION) == set(agent.HORS_PERIMETRE)
    assert all(agent.PRECISION[l] != agent.HORS_PERIMETRE[l] for l in agent.PRECISION)


@pytest.mark.parametrize("q", [
    "c'est quoi l'article 85 ?", "شنوة الفصل 51", "c'est quoi la caution ?", "quel est le délai de paiement ?",
    "شنو معنى الاستشارة", "Où en est le 11/2026 ?", "Je veux acheter des licences antivirus",
])
def test_vraie_question_juridique_reste_en_juridique(q):
    assert not ir.a_preciser(q)
    assert agent.repondre(q, aujourdhui=AUJ, llm=None)["intention"] != "precision"


def test_precision_ne_prend_pas_le_pas_sur_le_hors_perimetre_llm():
    f = FauxLLM(json_={"classer": {"intention": "hors_perimetre"}})
    assert agent.repondre("Quelle est la capitale de l'Australie ?", aujourdhui=AUJ, llm=f)["intention"] == "hors_perimetre"


def test_complement_de_dialogue_non_intercepte():
    # a bare amount completing a critical intent is a correction, not an ambiguous question
    c = "conv-precision"
    agent.repondre("Des travaux de 350 000 DT TTC peuvent-ils être passés par consultation ?", aujourdhui=AUJ, llm=None,
                   conversation_id=c)
    out = agent.repondre("Non, 450 000 DT", aujourdhui=AUJ, llm=None, conversation_id=c)
    assert out["intention"] != "precision"


@pytest.mark.parametrize("q", ["Qu'est-ce qu'un accord-cadre ?", "what is a performance bond", "شنو هو الضمان", "c'est quoi le cautionnement"])
def test_concepts_du_decret_sans_autre_signal(q):
    assert not ir.a_preciser(q)


# ---------------------------------------------------------------- the 3 example questions offered in every language
@pytest.mark.parametrize("langue", ["fr", "en", "ar", "derja_ar", "arabizi"])
def test_exemples_proposes_routes_vers_la_bonne_intention(langue):
    exemples = re.findall(r"^- [«“](.+?)[»”]\s*$", agent.PRECISION[langue], re.M)
    assert len(exemples) == 3
    attendu = ["seuil_procedure", "etapes_procedure", "alertes_delais"]
    for q, intention in zip(exemples, attendu):
        out = agent.repondre(q, aujourdhui=AUJ, llm=None)
        assert out["intention"] == intention, (langue, q, out["intention"])
        assert out["intention"] != "precision" and not ir.a_preciser(q)
