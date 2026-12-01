"""Ingestion, KPIs, alerts and data quality on the synthetic dataset (same traps as the real files)."""
from datetime import date

from fastapi.testclient import TestClient

from app.main import app
from app.marches import ingest_excel, kpis

AUJ = date(2026, 11, 27)
plan, marches = ingest_excel.charger()
M = {m.reference: m for m in marches}


def test_parsers():
    assert ingest_excel.to_montant("1250000,500") == 1250000.5
    assert ingest_excel.to_montant("غير مثمر ") is None
    assert ingest_excel.to_datetime("09/06/2026  09:30").hour == 9
    assert ingest_excel.to_datetime("#NUM!") is None
    assert ingest_excel.mois_arabe("حانفي 2027") == "2027-01"
    assert ingest_excel.mois_arabe("جويلية وأوت 2026") == "2026-07"


def test_structure():
    assert len(marches) == 9 and len(plan) == 7
    assert sum(p.cout_estime_dt for p in plan if p.feuille == "appel_offres") == 2_230_000
    assert len(M["03/2026"].lots) == 4 and M["03/2026"].montant_contrat == 25_000
    assert M["03/2026"].lots[1].objet == M["03/2026"].objet  # lot rows inherit the parent's objet
    assert M["08/2026"].non_programme


def test_statuts_et_cockpit():
    k = kpis.kpis(plan, marches, AUJ)
    assert k["en_evaluation"] == ["05/2026", "06/2026"]
    assert k["attribues_non_signes"] == ["01/2025", "02/2026", "03/2026", "04/2026"]
    assert k["taux_infructuosite"]["valeur_pct"] == 25.0
    al = {(a.code, a.reference): a for a in kpis.alertes(marches, AUJ)}
    assert al[("EVALUATION_VALIDITE_OFFRES", "05/2026")].regle.resultat["j120"] == "2026-12-09"
    assert al[("EVALUATION_VALIDITE_OFFRES", "06/2026")].niveau == "rouge"
    assert al[("INFRUCTUEUX", "07/2026")].message.endswith("(lancement n° 3).")


def test_controle_plan_et_ecarts():
    k = kpis.kpis(plan, marches, AUJ)
    assert k["controle_plan"] == {"lignes": 7, "anomalies": 0, "natures_a_confirmer": ["appel_offres n° 4"]}
    e = {x["reference"]: x for x in k["ecarts_estimation_attribution"]}
    assert e["01/2025"]["ecart_pct"] == 25.0
    assert e["02/2026"]["procedure_plan"] == "simplifiee" and e["02/2026"]["procedure_suivi"] == "appel_offres"


def test_correspondance_manuelle_ne_s_applique_pas_ailleurs():
    rap = {r["numero"]: r for r in kpis.rapprochement(plan, marches)}
    assert rap[9]["plan_numero"] == 5 and rap[9]["statut_rapprochement"] == "automatique"


def test_qualite():
    q = kpis.qualite(plan, marches, ingest_excel.charger_qualite())
    codes = {c["code"] for c in q["constats_ingestion"]}
    assert {"REFERENCE_ANNEE", "ERREUR_EXCEL", "DATE_ZERO", "QUINZE_JOURS"} <= codes
    assert [p["numero"] for p in q["lignes_plan_non_rapprochees"]] == [4]


def test_api_donnees():
    c = TestClient(app)
    assert len(c.get("/api/marches").json()) == 9
    assert c.get("/api/marches/alertes?aujourdhui=2026-11-27").json()[0]["niveau"] == "rouge"
    assert c.get("/api/marches/kpis?aujourdhui=2026-11-27").json()["taux_infructuosite"]["valeur_pct"] == 25.0
    assert c.get("/api/marches/qualite").status_code == 200
