"""AFI practice (29/11): a procedure HEAVIER than the one of the tranche is « non_recommande » [Interne AFI], never an
anomaly (the decree does not forbid it: Art. 50 FR « peuvent être passés », Art. 41). Simulator, chat (4 languages),
document analysis."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import agent, api
from app.marches.rules import seuils
from scripts.documents_test import LIGNES_CONFORME, docx

c = TestClient(app)
M = "/api/marches"


def test_regle_tous_les_cas():
    v = lambda *a: seuils.verifier_procedure(*a).resultat["statut"]  # noqa: E731
    assert v("travaux", 300_000, "simplifiee") == "conforme"
    assert v("travaux", 300_000, "appel_offres") == "non_recommande"
    assert v("travaux", 150_000, "simplifiee") == "non_recommande"  # consultation tranche
    assert v("travaux", 150_000, "appel_offres") == "non_recommande"
    assert v("travaux", 150_000, "consultation") == "conforme"
    assert v("travaux", 300_000, "consultation") == "anomalie"  # lighter than required: still an anomaly
    assert v("travaux", 600_000, "appel_offres") == "conforme"


def test_simulateur_messages_4_langues():
    r = c.post(f"{M}/simuler-seuil", json={"nature": "travaux", "montant": 350000, "procedure_choisie": "appel_offres"}).json()
    m = r["verification"]["message"]
    assert r["verification"]["resultat"]["statut"] == "non_recommande" and r["verification"]["etiquette"] == "Réglementaire"
    assert "Non recommandé [Interne AFI] : le texte arabe du décret, qui fait foi" in m["fr"] and "« peuvent »" in m["fr"]
    assert "غير موصى به [داخلي]" in m["ar"] and "المعتمد" in m["ar"] and "peuvent" in m["ar"]
    assert "موش موصى بيه [داخلي]" in m["tn"] and "peuvent" in m["tn"]
    assert all("interdit" not in m["fr"] and "يمنع" not in m[lg] for lg in ("ar", "tn"))
    for lg in ("fr", "ar", "tn"):
        assert "anomalie" not in m[lg].lower() and "إخلال" not in m[lg] and "مخالفة" not in m[lg]


QUESTIONS = {
    "fr": ("Des travaux à 350 000 DT TTC en appel d'offres : est-ce conforme aux seuils ?", "Non recommandé [Interne AFI]"),
    "ar": ("أشغال بـ 350 ألف دينار بجميع الأداءات بطلب عروض : هل هو مطابق للعتبات ؟", "غير موصى به"),
    "derja_ar": ("أشغال بـ 350 ألف دينار بجميع الأداءات بطلب عروض : تنجم تعدي ؟ مطابقة للعتبات ؟", "موش موصى بيه"),
    "en": ("Works estimated at 350,000 DT including taxes through a call for tenders: compliant with the thresholds?",
           "Not recommended [AFI internal]"),
}


@pytest.fixture(autouse=True)
def propre():
    api.CACHE_CHAT.update(empreinte=None, items={})
    agent.ETATS.clear()


@pytest.mark.parametrize("langue", QUESTIONS)
def test_chat_non_recommande(langue):
    q, mot = QUESTIONS[langue]
    out = agent.repondre(q, llm=None)
    assert out["intention"] == "seuil_procedure", out["intention"]
    assert mot in out["reponse"], out["reponse"]
    assert "Anomalie" not in out["reponse"] and "إخلال :" not in out["reponse"]


def _analyser(lignes, langue="fr"):
    r = c.post(f"{M}/documents/analyser", params={"langue": langue}, content=docx(lignes),
               headers={"Content-Type": "application/octet-stream"})
    assert r.status_code == 200, r.text
    return r.json()


def test_analyse_document_non_recommande():
    lignes = [l.replace("procédure simplifiée (article 50 du décret n° 2014-1039)", "appel d'offres (article 41)")
              for l in LIGNES_CONFORME]
    assert lignes != LIGNES_CONFORME
    for langue in ("fr", "ar"):
        rap = _analyser(lignes, langue)
        proc = next(x for x in rap["controles"] if x["code"] == "procedure")
        assert proc["statut"] == "non_recommande", proc
        assert rap["synthese"]["anomalie"] == 0 and rap["synthese"]["non_recommande"] == 1
        assert rap["statut_global"] == "non_recommande"
        assert ("non recommandé" in proc["message"].lower()) if langue == "fr" else ("غير موصى به" in proc["message"])


def test_analyse_document_conforme_inchange():
    rap = _analyser(LIGNES_CONFORME)
    assert rap["statut_global"] == "conforme" and rap["synthese"]["non_recommande"] == 0


def test_aucune_phrase_ce_n_est_pas_une_anomalie():
    """The tool does not tell a reader that a heavier procedure « is not an anomaly » (it says only: not recommended)."""
    import pathlib
    app = pathlib.Path(__file__).parent.parent / "app" / "marches"
    interdits = ("pas une anomalie", "ليس في ذلك إخلال", "موش مخالفة", "not an anomaly", "NI une anomalie")
    for f in [*app.glob("*.py"), *app.glob("rules/*.py"), *app.glob("templates/*.yaml")]:
        t = f.read_text(encoding="utf-8")
        assert not [x for x in interdits if x in t], f.name
