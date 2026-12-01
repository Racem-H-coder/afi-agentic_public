"""Front fix A1 — format="tableau" sent with EVERY message (button left on) must not freeze the conversation on the
first answer. Synthetic data, AFI_LLM=off."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import agent, api

c = TestClient(app)
SCENARIO6 = "9addech men marché mazel fel évaluation w waqtech tetsakker les offres ?"


def chat(message, **kw):
    r = c.post("/api/marches/chat", json={"message": message, "conversation_id": "boucle", "format": "tableau", **kw})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(autouse=True)
def propre():
    api.CACHE_CHAT.update(empreinte=None, items={})
    agent.ETATS.clear()


def test_scenario_6_demo_message_exact():
    s6 = next(s for s in c.get("/api/marches/demo-scenarios").json() if s["id"] == 6)
    assert s6["payload"]["message"] == SCENARIO6


def test_enchainement_avec_format_tableau_a_chaque_message():
    a = chat(SCENARIO6)
    assert a["intention"] == "marches_statut"
    b = chat("salem")
    assert b["routage"] != "suivi_format" and b["from_cache"] is False
    assert b["reponse"] != a["reponse"] and b["intention"] in ("hors_perimetre", "salutation", "juridique_libre"), b
    d = chat("aatini kdech dakhalt fi novembre")
    assert d["routage"] != "suivi_format" and d["reponse"] not in (a["reponse"], b["reponse"]), d
    e = chat("aamali tableau fih el les travaux eli fehom machekl")
    assert e["routage"] != "suivi_format" and e["reponse"] not in (a["reponse"], b["reponse"], d["reponse"])
    assert e["format"] == "tableau" and e["intention"] in ("marches_statut", "alertes_delais"), e


def test_vrai_suivi_de_format_reste_un_suivi():
    chat(SCENARIO6, format=None)
    b = chat("wa9tha 7ottli en tableau")
    assert b["routage"] == "suivi_format" and b["format"] == "tableau"
    # and a second identical format request keeps being a follow-up, never another message's cached answer
    assert b["intention"] == "marches_statut"


def test_cache_jamais_la_reponse_d_un_autre_message():
    a = chat(SCENARIO6)
    b = chat("salem")
    assert b["from_cache"] is False and b["reponse"] != a["reponse"]


@pytest.mark.parametrize("q,attendu", [
    ("mets-le en tableau", True), ("en tableau", True), ("plus court", True), ("résume", True), ("Mets ça en tableau s'il te plaît", True),
    ("حطهالي في جدول", True), ("باختصار", True), ("wa9tha 7ottli en tableau", True), ("put it in a table", True),
    ("can you put that in a table please", True), ("shorter please, briefly", True), ("bel tafsil", True),
    ("aamali tableau fih el les travaux eli fehom machekl", False),
    ("Donne les alertes rouges des travaux en tableau", False), ("اعطيني الصفقات اللي فيها مشاكل في جدول", False),
    ("Quelles sont les étapes d'un appel d'offres sous forme de tableau", False), ("quelle est la date limite", False),
])
def test_reformat_seul(q, attendu):
    from app.marches import intent_router as ir
    assert ir.reformat_seul(q) is attendu


@pytest.mark.parametrize("q,langue", [("salem", "arabizi"), ("Bonjour", "fr"), ("hello", "en"), ("السلام عليكم", "ar"), ("aslema", "arabizi")])
def test_salutation_polie_avec_rappel_du_domaine(q, langue):
    b = chat(q)
    assert b["intention"] == "salutation" and b["sources"] == [] and "AFI-Pilot" in b["reponse"] and b["from_cache"] is False
