"""/simuler-seuil in the interface language: committee names and roles (jury scenarios 1 and 2)."""
import re

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches.rules import commissions, seuils

c = TestClient(app)
LATIN = re.compile(r"[A-Za-zÀ-ÿ]")
SCENARIO_1 = {"nature": "travaux", "montant": 350000, "procedure_choisie": "consultation"}
SCENARIO_2 = {"nature": "tic", "montant": 239829.03, "procedure_choisie": "simplifiee", "valeur_estimee": False, "ttc": None}
CONSULTATION = {"nature": "travaux", "montant": 150000, "procedure_choisie": "appel_offres"}


def organes(demande, **plus):
    return c.post("/api/marches/simuler-seuil", json={**demande, **plus}).json()["organes"]["resultat"]["organes"]


@pytest.mark.parametrize("langue", ["ar", "tn"])
@pytest.mark.parametrize("demande", [SCENARIO_1, SCENARIO_2, CONSULTATION])
def test_noms_et_roles_des_organes_en_ar_et_tn(demande, langue):
    for o in organes(demande, langue=langue):
        assert o["denomination_ar"] and not LATIN.search(o["denomination_ar"])
        assert not LATIN.search(o["role"]), o["role"]


def test_organes_de_la_consultation():
    assert [o["denomination_ar"] for o in organes(CONSULTATION, langue="ar")] == [
        "لجنة الشراءات بالوكالة العقارية الصناعية", "الرئيس المدير العام للوكالة العقارية الصناعية"]


def test_roles_en_francais_sans_langue_et_table_intacte():
    organes(SCENARIO_2, langue="ar")
    assert [o["role"] for o in organes(CONSULTATION)] == ["examen de la consultation", "avis"]
    assert [o["role"] for o in organes(SCENARIO_2, langue="fr")][0] == "ouverture des offres"
    assert all(o["role"] in commissions.ROLES for liste in commissions.ORGANES.values() for o in liste)


def reserves(demande, **plus):
    return c.post("/api/marches/simuler-seuil", json={**demande, **plus}).json()["verification"]["resultat"]["reserves"]


# A « conforme » verdict keeps its reserves in the list (its message does not state them).
CONFORME_AVEC_RESERVES = {**SCENARIO_2, "montant": 150000}


@pytest.mark.parametrize("langue", ["ar", "tn"])
@pytest.mark.parametrize("ttc", [None, False])
def test_reserves_en_ar_et_tn(langue, ttc):
    r = reserves({**CONFORME_AVEC_RESERVES, "ttc": ttc}, langue=langue)
    assert len(r) == 2 and not any(LATIN.search(x) for x in r), r


@pytest.mark.parametrize("langue", ["fr", "ar", "tn"])
@pytest.mark.parametrize("ttc", [None, False])
def test_a_verifier_les_reserves_ne_sont_dites_qu_une_fois(langue, ttc):
    v = c.post("/api/marches/simuler-seuil", json={**SCENARIO_2, "ttc": ttc, "langue": langue}).json()["verification"]
    assert v["resultat"]["statut"] == "a_verifier" and v["resultat"]["reserves"] == []
    assert len(v["message"][langue].splitlines()) == 3  # verdict + the two reserves


def test_reserves_en_anglais_et_en_francais_sans_langue():
    francais = [seuils.RESERVE_ESTIMEE, seuils.RESERVE_TTC_INCONNU]
    assert reserves(SCENARIO_2) == francais and reserves(CONFORME_AVEC_RESERVES, langue="fr") == francais
    assert reserves(SCENARIO_2, langue="en") == [seuils.RESERVES_LOC[x]["en"] for x in francais]
    assert reserves(SCENARIO_1, langue="ar") == []
