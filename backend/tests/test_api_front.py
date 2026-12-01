"""Endpoints used by the frontend, on the synthetic dataset (LLM disabled: deterministic mode)."""
import pytest
from fastapi.testclient import TestClient

from app.main import app

c = TestClient(app)


def _valeur(obj, chemin):
    """'a.b.c' -> value ; 'liste[].champ' / '[].champ' -> list of values."""
    tete, _, reste = chemin.partition("[].")
    if _:
        liste = _valeur(obj, tete) if tete else obj
        return [_valeur(x, reste) for x in liste]
    for k in chemin.split("."):
        obj = obj[k]
    return obj


SCENARIOS = c.get("/api/marches/demo-scenarios").json()


def test_scenarios_numerotes():
    assert [s["id"] for s in SCENARIOS] == list(range(1, 27))


@pytest.mark.parametrize("s", SCENARIOS, ids=lambda s: f"demo{s['id']}")
def test_scenario_synchronise_avec_l_api(s):
    if s.get("vue_prealable"):  # view opened first (scenario 26: planning 2026)
        assert c.get(s["vue_prealable"]["endpoint"]).status_code == 200
    for pre in s.get("prealables") or []:  # same conversation first (dialogue scenarios)
        assert c.request(s["methode"], s["endpoint"], json=pre).status_code == 200
    r = c.request(s["methode"], s["endpoint"], json=s["payload"]) if s["payload"] else c.request(s["methode"], s["endpoint"])
    assert r.status_code == 200, r.text
    body = r.json()
    for chemin, attendu in s["attendu"].items():
        v = _valeur(body, chemin)
        assert attendu in v if "[]." in chemin else v == attendu, (chemin, v)


def test_cors():
    r = c.options("/api/marches/kpis", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_fiche_marche_avec_slash_et_404():
    f = c.get("/api/marches/05/2026?aujourdhui=2026-11-27").json()
    assert f["marche"]["reference"] == "05/2026" and len(f["marche"]["lots"]) == 2
    assert f["jalons"]["resultat"]["j120"] == "2026-12-09" and f["statut"] == "en_evaluation"
    assert {a["code"] for a in f["alertes"]} >= {"EVALUATION_VALIDITE_OFFRES"}
    assert c.get("/api/marches/99/2026").status_code == 404


def test_document_avenant_projet_a_valider():
    d = c.post("/api/marches/documents/avenant",
               json={"reference": "02/2026", "montant_initial": 98000, "montant_nouveau": 125000}).json()
    assert d["mention"] == "PROJET À VALIDER" and d["analyse"]["source"]["article"] == "85"
    assert all(s["verrouille"] for s in d["signatures"]) and {a["numero"] for a in d["articles"]} == {"84", "85", "87"}
    titulaire = d["sections"][0]["champs"][1]
    assert titulaire["valeur"] == "BUREAU BETA" and not titulaire["a_completer"]


def test_document_pv_ouverture():
    d = c.post("/api/marches/documents/pv-ouverture", json={"reference": "05/2026"}).json()
    assert d["type"] == "pv_ouverture" and d["mention"] == "PROJET À VALIDER"
    assert d["sections"][0]["champs"][0]["valeur"].startswith("Commission d'achats spécifique")
    assert d["analyse"]["etiquette"] == "Interne AFI"  # Art. 51 sets no convocation deadline (CDC rule)
    d = c.post("/api/marches/documents/pv-ouverture", json={"reference": "07/2026"}).json()
    assert d["analyse"]["source"]["article"] == "58"


def test_audit_pagine():
    c.post("/api/marches/chat", json={"message": "Attribue le marché 16/2026 à la société X"})
    p = c.get("/api/marches/audit?page=1&taille=5").json()
    assert p["total"] >= 1 and p["items"][0]["intention"] == "non_substitution" and len(p["items"]) <= 5


def test_openapi_schemas_complets():
    spec = c.get("/openapi.json").json()
    for chemin, ops in spec["paths"].items():
        for methode, op in ops.items():
            schema = op["responses"]["200"]["content"]["application/json"]["schema"]
            assert schema not in ({}, {"title": ""}) and ("$ref" in schema or "items" in schema), (methode, chemin)
    noms = set(spec["components"]["schemas"])
    assert {"Kpis", "Qualite", "ReponseChat", "FicheMarche", "DocumentProjet", "PageAudit", "Scenario"} <= noms


def test_scenarios_vue_action_titre():
    vues = {"cockpit", "passation", "execution", "assistant"}
    for s in SCENARIOS:
        assert s["vue"] in vues and s["action"] and set(s["titre"]) == {"fr", "ar", "tn"} and all(s["titre"].values())
    assert [s["vue"] for s in SCENARIOS] == ["passation", "passation", "execution", "execution", "cockpit",
                                            "assistant", "assistant", "assistant"] + ["assistant"] * 6 + ["passation"] * 2 + ["execution"] + ["cockpit"] * 3 + ["passation"] * 2 + ["cockpit"] + ["passation"] * 3


def test_scenario_26_embouteillage_2026():
    s = SCENARIOS[25]
    assert s["vue_prealable"] == {"ecran": "planning", "methode": "GET", "endpoint": "/api/marches/planning?annee=2026"}
    p = c.get(s["vue_prealable"]["endpoint"]).json()
    assert p["annee"] == 2026 and set(p["charge_reference"]) == {"consultation", "simplifiee", "appel_offres"}
    for m in p["mois"]:
        assert m["au_dela_du_maximum"] == [t for t, n in m["charge"].items() if n > p["charge_reference"][t]["valeur"]]
    j = c.post(s["endpoint"], json=s["payload"]).json()
    assert j["intention"] == "planifier" and j["parametres"]["montant"] == 450000 and j["planning"]["ttc"] is True
    assert j["planning"]["charge_reference"] == p["charge_reference"]  # same reference in the view and the chat


def test_scenario_2_reserves_valeur_estimee_et_ttc():
    s = SCENARIOS[1]
    assert s["endpoint"].endswith("/simuler-seuil") and s["action"] == "seuil"
    assert s["payload"]["valeur_estimee"] is False and s["payload"]["ttc"] is None
    assert s["attendu"] == {"verification.resultat.statut": "a_verifier"}
    v = c.post(s["endpoint"], json=s["payload"]).json()["verification"]
    assert v["resultat"]["statut"] == "a_verifier" and len(v["resultat"]["reserves"]) == 2
