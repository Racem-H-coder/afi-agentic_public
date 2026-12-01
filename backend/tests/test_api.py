from fastapi.testclient import TestClient

from app.main import app

c = TestClient(app)


def test_docs():
    assert c.get("/docs").status_code == 200
    assert c.get("/api/health").json()["status"] == "ok"  # richer since the checkpoint: tests/test_securite.py checks the rest


def test_simuler_seuil_demo1():
    r = c.post("/api/marches/simuler-seuil",
               json={"nature": "travaux", "montant": 350000, "procedure_choisie": "consultation"}).json()
    assert r["verification"]["resultat"]["statut"] == "anomalie"
    assert r["recommandation"]["resultat"]["procedure"] == "simplifiee"
    assert r["organes"]["source"]["article"] == "51"


def test_simuler_seuil_par_objet():
    r = c.post("/api/marches/simuler-seuil", json={"objet": "دراسة تهيئة المنطقة الصناعية", "montant": 80000}).json()
    assert r["classification"]["resultat"]["nature"] == "etudes"
    assert r["recommandation"]["resultat"]["procedure"] == "simplifiee"


def test_penalites_demo3():
    r = c.post("/api/marches/penalites", json={"montant_ht": 1_000_000, "taux": "1/1000", "jours_retard": 80}).json()
    assert r["resultat"]["penalites_retenues"] == 50_000 and r["etiquette"] == "Contractuel"


def test_avenant_demo4():
    r = c.post("/api/marches/avenant", json={"montant_initial": 1_000_000, "montant_nouveau": 1_230_000}).json()
    assert r["resultat"]["avis_prealable_requis"] and r["source"]["article"] == "85"


def test_validation_entrees():
    assert c.post("/api/marches/penalites", json={"montant_ht": -1, "taux": "1/1000", "jours_retard": 1}).status_code == 422
    assert c.post("/api/marches/simuler-seuil", json={"montant": 1000}).status_code == 422
