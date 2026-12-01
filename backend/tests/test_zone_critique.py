"""Critical zone (AFI practice, [Interne AFI]): an estimate within zone_critique_pct % (20) below the upper bound of its
tranche -> warning. Bounds of the zone included; consultation tranche upper bound = Art. 5 threshold (strict), procédure
simplifiée = Art. 50 upper bound (included); an appel d'offres has no upper bound."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import agent, api
from app.marches.rules import seuils

c = TestClient(app)
M = "/api/marches"


def zone(nature, montant, procedure):
    return seuils.zone_critique(nature, montant, procedure)["zone_critique"]


@pytest.mark.parametrize("nature,montant,attendu", [
    # travaux: consultation < 200 000, simplifiée 200 000-500 000
    ("travaux", 159_999, False), ("travaux", 160_000, True), ("travaux", 199_999.999, True),
    ("travaux", 200_000, False),  # lower bound of the simplified tranche, far from 500 000
    ("travaux", 399_999, False), ("travaux", 400_000, True), ("travaux", 500_000, True),
    ("travaux", 500_001, False),  # appel d'offres: no upper bound
    # études: 50 000 / 100 000
    ("etudes", 39_999, False), ("etudes", 40_000, True), ("etudes", 80_000, True), ("etudes", 79_999, False),  # simplified tranche 50 000-100 000: zone from 80 000
   
    ("etudes", 100_000, True),
])
def test_bornes_de_la_zone(nature, montant, attendu):
    proc = seuils.recommander_procedure(nature, montant).resultat
    assert proc["zone_critique"] is attendu, (nature, montant, proc["procedure"])


def test_champ_structure_complet():
    r = seuils.recommander_procedure("travaux", 450_000).resultat
    assert r["zone_critique"] is True and r["zone_critique_borne"] == 500_000 and r["zone_critique_pct"] == 20
    assert r["zone_critique_etiquette"] == "Interne AFI" and "commission supérieure" in r["zone_critique_message"]
    v = seuils.verifier_procedure("travaux", 450_000, "simplifiee").resultat
    assert v["zone_critique"] is True and v["statut"] == "conforme"  # a warning, never a verdict
    h = seuils.recommander_procedure("travaux", 300_000).resultat
    assert h["zone_critique"] is False and h["zone_critique_borne"] is None and h["zone_critique_message"] is None


def test_montant_attribue_pas_de_zone():
    """A contract amount (offers known, valeur_estimee=False): « si les offres le dépassent » no longer applies."""
    assert seuils.verifier_procedure("travaux", 450_000, "simplifiee", valeur_estimee=False).resultat["zone_critique"] is False


def test_parametre_zone_critique_pct(monkeypatch):
    monkeypatch.setattr(seuils, "zone_critique_pct", lambda: 10.0)
    assert zone("travaux", 450_000, "simplifiee") is True and zone("travaux", 449_999, "simplifiee") is False
    assert zone("travaux", 399_999, "simplifiee") is False


def test_parametre_lu_dans_config_yaml(monkeypatch, tmp_path):
    f = tmp_path / "config.yaml"
    f.write_text("zone_critique_pct: 5\n", encoding="utf-8")
    monkeypatch.setattr(seuils, "CONFIG", f)
    assert seuils.zone_critique_pct() == 5 and zone("travaux", 475_000, "simplifiee") and not zone("travaux", 474_999, "simplifiee")
    f.write_text("autre: 1\n", encoding="utf-8")
    assert seuils.zone_critique_pct() == 20  # default


def test_config_du_depot_a_20():
    assert seuils.zone_critique_pct() == 20


def test_simulateur_champ_et_messages():
    r = c.post(f"{M}/simuler-seuil", json={"nature": "travaux", "montant": 450000, "procedure_choisie": "simplifiee"}).json()
    assert r["recommandation"]["resultat"]["zone_critique"] is True and r["verification"]["resultat"]["zone_critique"] is True
    for cle, mot in (("fr", "Zone critique [Interne AFI]"), ("ar", "منطقة حرجة [داخلي]"), ("tn", "منطقة حرجة [داخلي]")):
        assert mot in r["recommandation"]["message"][cle] or mot in r["verification"]["message"][cle], cle
    fr = r["verification"]["message"]["fr"] + r["recommandation"]["message"]["fr"]
    assert "commission supérieure" in fr and "500 000 DT" in fr and "20 %" in fr
    loin = c.post(f"{M}/simuler-seuil", json={"nature": "travaux", "montant": 300000, "procedure_choisie": "simplifiee"}).json()
    assert not loin["verification"]["resultat"]["zone_critique"]
    assert "Zone critique" not in loin["verification"]["message"]["fr"] + loin["recommandation"]["message"]["fr"]


@pytest.fixture(autouse=True)
def propre():
    api.CACHE_CHAT.update(empreinte=None, items={})
    agent.ETATS.clear()


QUESTIONS = {
    "fr": ("Quelle procédure pour des travaux de 450 000 DT TTC ?", "Zone critique"),
    "ar": ("أي إجراء لأشغال قيمتها 450 ألف دينار بجميع الأداءات ؟", "منطقة حرجة"),
    "en": ("Which procedure for works estimated at 450,000 DT including taxes?", "Critical zone"),
}


@pytest.mark.parametrize("langue", QUESTIONS)
def test_chat_zone_critique(langue):
    q, mot = QUESTIONS[langue]
    out = agent.repondre(q, llm=None)
    assert out["intention"] == "seuil_procedure" and mot in out["reponse"], out["reponse"]


def test_chat_hors_zone_sans_avertissement():
    out = agent.repondre("Quelle procédure pour des travaux de 300 000 DT TTC ?", llm=None)
    assert "Zone critique" not in out["reponse"]


def _fiche(montant, langue="fr"):
    return c.post(f"{M}/documents/preparation", json={"objet": "Acquisition de 50 ordinateurs", "montant_estime_ttc": montant,
                                                       "langue": langue}).json()


def test_preparation_fiche_et_chat():
    fr, ar = str(_fiche(190_000)), str(_fiche(190_000, "ar"))
    assert "Zone critique [Interne AFI]" in fr and "200 000 DT" in fr and "20 %" in fr and "commission supérieure" in fr
    assert "منطقة حرجة [داخلي]" in ar and "200 000 د" in ar
    assert "Zone critique" not in str(_fiche(120_000)) and "منطقة حرجة" not in str(_fiche(120_000, "ar"))
    out = agent.repondre("Aide-moi à préparer l'acquisition de 50 ordinateurs à 190 000 DT TTC", llm=None)
    assert out["intention"] == "preparer_marche" and "Zone critique" in out["reponse"]
    assert "Zone critique" not in agent.repondre("Aide-moi à préparer l'acquisition de 50 ordinateurs à 120 000 DT TTC",
                                                 llm=None)["reponse"]


def test_message_de_zone_critique_dans_la_langue_de_la_requete():
    from app.marches import gardes
    textes = {lg: seuils.message_zone_critique(lg) for lg in ("fr", "ar", "derja_ar", "tn", "arabizi", "en")}
    assert textes["fr"] == seuils.MESSAGE_ZONE_CRITIQUE and "[Interne AFI]" in textes["fr"]
    assert "[داخلي]" in textes["ar"] and "[داخلي]" in textes["derja_ar"] and "[AFI internal]" in textes["en"]
    assert textes["tn"] == textes["arabizi"] == textes["derja_ar"] != textes["ar"]  # arabizi: derja in Arabic script
    assert not gardes.marqueurs_non_tunisiens(textes["derja_ar"])
    r = c.post(f"{M}/simuler-seuil", json={"nature": "travaux", "montant": 450000, "procedure_choisie": "simplifiee"}).json()
    for cle in ("recommandation", "verification"):
        res = r[cle]["resultat"]
        assert res["zone_critique_message"] == textes["fr"]  # French field kept
        assert res["zone_critique_messages"] == {"fr": textes["fr"], "ar": textes["ar"], "tn": textes["derja_ar"]}
    loin = c.post(f"{M}/simuler-seuil", json={"nature": "travaux", "montant": 300000}).json()
    assert "zone_critique_messages" not in loin["recommandation"]["resultat"]
