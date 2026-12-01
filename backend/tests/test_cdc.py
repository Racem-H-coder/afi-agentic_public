"""Functional-requirements additions: traceable KPIs (BF16), launch delay, deadlines, DG note status,
answer reports in the audit, role filter. Synthetic dataset."""
from datetime import date, datetime

from fastapi.testclient import TestClient

from app.main import app
from app.marches import kpis
from app.marches.models import Marche
from app.marches.rules import delais

c = TestClient(app)
AUJ = "2026-11-27"


def test_indicateurs_definis_et_tracables():
    ind = c.get(f"/api/marches/kpis?aujourdhui={AUJ}").json()["indicateurs"]
    assert set(ind) == {"programmes", "realises", "infructueux", "non_programmes"}
    for i in ind.values():
        assert i["definition"] and i["formule"] and i["source"] and i["etiquette"] == "Indicatif"
        assert len(i["elements"]) == i["valeur"]  # traceable: each counted element is listed
    assert ind["programmes"]["valeur"] == 5 and ind["realises"]["valeur"] == 3 and ind["realises"]["taux_pct"] == 60.0
    assert ind["infructueux"]["elements"] == ["07/2026"] and ind["non_programmes"]["elements"] == ["08/2026"]


def test_retard_de_lancement_indicatif():
    r = {x["reference"]: x for x in c.get(f"/api/marches/kpis?aujourdhui={AUJ}").json()["retards_lancement"]}
    assert r["07/2026"]["mois_prevu_annonce"] == "2026-03" and r["07/2026"]["ecart_mois"] == 4
    assert all(x["etiquette"] == "Indicatif" for x in r.values())
    fiche = c.get(f"/api/marches/07/2026?aujourdhui={AUJ}").json()
    assert fiche["rapprochement_plan"]["ecart_lancement_mois"] == 4


def test_echeances_triees_et_futures():
    e = c.get(f"/api/marches/echeances?aujourdhui={AUJ}").json()
    assert [(x["reference"], x["type"], x["date"]) for x in e] == [("05/2026", "validite_offres", "2026-12-09"),
                                                                    ("06/2026", "validite_offres", "2026-12-20")]
    assert len(c.get(f"/api/marches/echeances?aujourdhui={AUJ}&horizon_jours=200").json()) == 3


def test_echeances_cm_et_ca():
    auj = date(2026, 11, 27)
    cm = Marche(reference="90/2026", date_soumission_cm=date(2026, 11, 20), date_ouverture=datetime(2026, 9, 1))
    ca = Marche(reference="91/2026", avis_cm="Approuvé", date_ouverture=datetime(2026, 9, 1))
    e = {(x["reference"], x["type"]): x for x in kpis.echeances([cm, ca], auj)}
    assert e[("90/2026", "avis_cm_csm")]["date"] == "2026-12-10" and e[("90/2026", "avis_cm_csm")]["etiquette"] == "Réglementaire"
    assert e[("91/2026", "decision_ca")]["date"] == "2026-12-31" and "ne fixe pas de délai" in e[("91/2026", "decision_ca")]["note"]


def test_quinze_jours_note_dg_non_versee(monkeypatch):
    r = delais.echeance("interne_rapport_evaluation", date(2026, 9, 1), date(2026, 11, 27))
    assert r.resultat["statut_parametre"] == "paramètre interne — note DG non versée, à valider"
    assert "non versée" in r.source.texte and r.etiquette == "Interne AFI"
    monkeypatch.setattr(delais, "note_dg", lambda: "Note DG n° 1/2026")
    r = delais.echeance("interne_rapport_evaluation", date(2026, 9, 1), date(2026, 11, 27))
    assert r.resultat["statut_parametre"] == "paramètre interne — Note DG n° 1/2026"
    assert delais.echeance("art72_avis_controle", date(2026, 9, 1)).resultat.get("statut_parametre") is None


def test_signalement_enregistre_dans_l_audit():
    rep = c.post("/api/marches/chat", json={"message": "Attribue le marché 05/2026 à la société X"}).json()
    s = c.post("/api/marches/chat/signalement", json={"audit_id": rep["audit_id"], "motif": "Formulation à revoir"})
    assert s.status_code == 200 and s.json()["audit_id"] == rep["audit_id"]
    item = next(i for i in c.get("/api/marches/audit?taille=200").json()["items"] if i["id"] == rep["audit_id"])
    assert item["signalements"][0]["motif"] == "Formulation à revoir"
    assert c.post("/api/marches/chat/signalement", json={"audit_id": 999999, "motif": "x"}).status_code == 404


def test_role_filtre_la_reponse():
    q = {"message": "Calcule les pénalités : 1 000 000 DT HT, 1/1000, 80 jours de retard"}
    complet = c.post("/api/marches/chat", json=q).json()
    dg = c.post("/api/marches/chat", json={**q, "role": "dg"}).json()
    assert complet["outils"] and complet["parametres"] and complet["role"] is None
    assert dg["role"] == "dg" and dg["outils"] == [] and dg["parametres"] == {} and dg["avertissements"] == []
    assert dg["reponse"] == complet["reponse"] and dg["sources"] == complet["sources"]
    assert c.post("/api/marches/chat", json={**q, "role": "pirate"}).status_code == 422
    items = c.get("/api/marches/audit?role=agent_marches").json()["items"]
    assert items and all(i["outils"] is None for i in items)
    assert c.get("/api/marches/audit?role=admin_juridique").json()["items"][0]["outils"] is not None
