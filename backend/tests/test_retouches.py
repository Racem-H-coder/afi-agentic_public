"""Retouches (bloc G): neutral « standard » format, garbled labels replaced, avancement templates unchanged in structure."""
import re

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import agent, api, emplacements, gabarits

c = TestClient(app)


@pytest.fixture(autouse=True)
def _vider():
    agent.ETATS.clear()
    api.CACHE_CHAT.update(empreinte=None, items={})


def post(message, **extra):
    r = c.post("/api/marches/chat", json={"message": message, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def test_format_standard_veut_dire_pas_de_preference():
    q = "Résume-moi les étapes sous forme de tableau"
    assert post(q, format="standard")["format"] == "tableau"
    assert post(q)["format"] == "tableau"
    assert post(q, format="bref")["format"] == "bref"  # a real choice still wins over the text
    assert post("Quelle procédure pour 350 000 DT de travaux ?", format="standard")["format"] == "standard"


@pytest.mark.parametrize("langue,attendu", [("ar", "[ترتيبي]"), ("derja_ar", "[ترتيبي]"), ("fr", "[Réglementaire]"),
                                            ("en", "[Regulatory]"), ("arabizi", "[Réglementaire]")])
def test_etiquette_melangee_remplacee_par_la_plus_proche(langue, attendu):
    assert emplacements.sans_etiquettes("الفصل 51 [رéglementaire] يقول", langue) == f"الفصل 51 {attendu} يقول"
    assert emplacements.sans_etiquettes("x [رéglementaire]", langue) == f"x {attendu}"
    assert emplacements.sans_etiquettes("x [Réglementaire] y", langue) == "x y"  # LLM labels are still dropped
    assert emplacements.sans_etiquettes("voir [CSM] et [1]", langue) == "voir [CSM] et [1]"


def test_etiquette_melangee_sans_proche_supprimee():
    assert emplacements.sans_etiquettes("x [رabcdefgh] y", "ar") == "x y"


def test_finaliser_ne_double_pas_l_etiquette():
    src = [{"article": "51", "etiquette": "Réglementaire"}]
    t = emplacements.finaliser("(الفصل 51) [رéglementaire].", src, "ar")
    assert t == "(الفصل 51) [ترتيبي]."


def test_section_avancement_fragments_retouches():
    d, e = gabarits.charger("derja_ar")["analyse_avancement"], gabarits.charger("en")["analyse_avancement"]
    d, e = str(d), str(e)
    for ancien in ("مراجع الأداة", "التنفيذ باش ياخو'", "تبلّغ :", "حسب شروط كراس", "الغرامات تتحصر"):
        assert ancien not in d, ancien
    for nouveau in ("عتبات حطّتها المنظومة", "باش ياخذ", "تبلّغو :", "حسب ما يقول كراس الشروط", "ما يصيرش كان بملحق",
                    "الغرامات تتطبّق في حدود"):
        assert nouveau in d, nouveau
    for ancien in ("tool benchmarks", "performance is not complete", "notifies, extends and applies nothing"):
        assert ancien not in e, ancien
    for nouveau in ("thresholds set by the tool", "the work is not yet complete", "of the final contract amount",
                    "does not notify, extend or apply anything"):
        assert nouveau in e, nouveau
    assert re.findall(r"\{\{[^}]*\}\}", str(gabarits.charger("fr")["analyse_avancement"]))  # sanity: placeholders exist
