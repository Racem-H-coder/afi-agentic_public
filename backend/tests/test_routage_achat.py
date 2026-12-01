"""Plain purchase requests (no « préparer ») go to preparer_marche; sharper intentions keep priority."""
from datetime import date

import pytest

from app.marches import agent, api
from app.marches import intent_router as ir

AUJ = date(2026, 11, 27)


@pytest.fixture(autouse=True)
def _vider():
    agent.ETATS.clear()
    api.CACHE_CHAT.clear()


@pytest.mark.parametrize("q,objet", [
    ("Je veux acheter des licences antivirus", "licences antivirus"),
    ("Nous devons acquérir 10 véhicules", "10 véhicules"),
    ("نحب نشري 20 طابعة", "20 طابعة"),
    ("نريد اقتناء 5 سيارات", "5 سيارات"),
    ("n7eb nechri 20 imprimantes", "20 imprimantes"),
    ("We need to buy 30 laptops", "30 laptops"),
])
def test_achat_sans_preparer(q, objet):
    r = agent.repondre(q, aujourdhui=AUJ, llm=None)
    assert r["intention"] == "preparer_marche"
    assert r["parametres"]["objet"] == objet


def test_achat_non_regression_seuil():
    q = "Pour acheter 50 ordinateurs à 150 000 DT TTC en procédure simplifiée, c'est conforme ?"
    assert ir.router(q)["intention"] == "seuil_procedure"
    assert agent.repondre(q, aujourdhui=AUJ, llm=None)["intention"] == "seuil_procedure"


@pytest.mark.parametrize("q", [
    "Peut-on acheter sans appel d'offres ?",
    "Quel est le délai pour acheter ?",
    "هل يمكن شراء لوازم",
])
def test_question_juridique_sur_l_achat_reste_libre(q):
    assert ir.router(q)["intention"] == "juridique_libre"
