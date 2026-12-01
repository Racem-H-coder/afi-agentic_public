"""Derja / arabizi bridge: used only when the lexicon finds nothing; a routed question is never touched. No LLM."""
from datetime import date

import pytest
from batterie_chat import Q

from app.marches import agent
from app.marches import intent_router as ir
from app.marches.gardes import detecter_langue

AUJ = date(2026, 11, 29)
GAGNEES = [("chnowa el khtaya mta3 el ta5ir ?", "penalites"),
           ("9addech men talab 3roudh ghir mouthmer ?", "marches_statut"),
           ("chnowa el sfa9at elli wa7lin ?", "alertes_delais"),
           ("وقتاش يوفاو العروض ؟", "alertes_delais"),
           ("قداش من مرشي مازال ما تمضاش ؟", "marches_statut"),
           ("chnowa el dhaman el wa9ti ?", "juridique_libre"),
           ("شنوة الحكاية متاع الكوسيون ؟", "juridique_libre")]


@pytest.mark.parametrize("q,attendu", GAGNEES)
def test_question_derja_comprise(q, attendu):
    assert agent.repondre(q, aujourdhui=AUJ, llm=None)["intention"] == attendu


@pytest.mark.parametrize("q", [q for _, _, _, q, _, _ in Q])
def test_une_question_deja_comprise_n_est_pas_touchee(q):
    texte = agent.phonetique(q)
    if max(ir.scores_lexique(texte).values()) > 0:
        assert agent.passerelle(texte, detecter_langue(texte)) == texte


def test_francais_et_anglais_jamais_enrichis():
    assert agent.passerelle("le dossier est en retard", "fr") == "le dossier est en retard"
    assert agent.passerelle("the tender", "en") == "the tender"


def test_les_refus_restent_calcules_sur_les_mots_de_l_utilisateur():
    assert agent.repondre("سنيلي العقد متاع الصفقة 05/2026", aujourdhui=AUJ, llm=None)["intention"] == "non_substitution"
