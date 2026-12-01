"""Front fix A2 — the commission shown follows the procedure CHOSEN when the verdict is « conforme » (a heavier
procedure is compliant), the REQUIRED one (flagged) when the verdict is anomalie / à vérifier."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import agent, api
from app.marches.rules import commissions

c = TestClient(app)
# (nature, montant, procedure choisie) -> (statut, procedure de la commission affichée, pour_procedure_requise)
CAS = [
    ("travaux", 300_000, "appel_offres", "non_recommande", "simplifiee", False),  # heavier: commission of the TRANCHE (initial estimate), flagged
    ("travaux", 300_000, "simplifiee", "conforme", "simplifiee", False),
    ("travaux", 300_000, "consultation", "anomalie", "simplifiee", True),      # too light: required procedure's commission
    ("tic", 150_000, "appel_offres", "non_recommande", "simplifiee", False),  # 150 k TIC = simplifiée band
    ("tic", 150_000, "simplifiee", "conforme", "simplifiee", False),
    ("tic", 150_000, "consultation", "anomalie", "simplifiee", True),
    ("travaux", 600_000, "simplifiee", "anomalie", "appel_offres", True),      # above Art. 50 band
]


@pytest.fixture(autouse=True)
def propre():
    api.CACHE_CHAT.update(empreinte=None, items={})
    agent.ETATS.clear()


@pytest.mark.parametrize("nature,montant,choisie,statut,commission,requise", CAS)
def test_simuler_seuil(nature, montant, choisie, statut, commission, requise):
    r = c.post("/api/marches/simuler-seuil", json={"montant": montant, "nature": nature, "procedure_choisie": choisie}).json()
    assert r["verification"]["resultat"]["statut"] == statut
    o = r["organes"]["resultat"]
    assert o["procedure"] == commission and o["pour_procedure_requise"] is requise
    assert o["commission_de_la_tranche"] is (statut == "non_recommande")


def test_sans_procedure_choisie_commission_de_la_procedure_requise_sans_mention():
    r = c.post("/api/marches/simuler-seuil", json={"montant": 300_000, "nature": "travaux"}).json()
    assert r["organes"]["resultat"]["procedure"] == "simplifiee" and r["organes"]["resultat"]["pour_procedure_requise"] is False


def test_ao_600k_travaux_commission_ouverture_art_58():
    r = c.post("/api/marches/simuler-seuil", json={"montant": 600_000, "nature": "travaux",
                                                   "procedure_choisie": "appel_offres"}).json()
    assert r["organes"]["source"]["article"] == "58"
    assert any("ouverture" in o["denomination"].lower() for o in r["organes"]["resultat"]["organes"])


def test_ao_300k_travaux_commission_de_la_tranche_art_51():  # AFI expert: assignment on the initial estimate
    r = c.post("/api/marches/simuler-seuil", json={"montant": 300_000, "nature": "travaux",
                                                   "procedure_choisie": "appel_offres"}).json()
    assert r["organes"]["source"]["article"] == "51"
    assert not any("ouverture" in o["denomination"].lower() for o in r["organes"]["resultat"]["organes"])
    assert "Interne AFI" in r["verification"]["resultat"]["message"]  # heavier than the tranche: not recommended


def test_mention_dans_les_messages_localises():
    r = c.post("/api/marches/simuler-seuil", json={"montant": 300_000, "nature": "travaux",
                                                   "procedure_choisie": "consultation"}).json()
    m = r["organes"]["message"]
    assert "procédure requise" in m["fr"] and "الإجراء المطلوب" in m["ar"] and "الإجراء المطلوب" in m["tn"]
    ok = c.post("/api/marches/simuler-seuil", json={"montant": 300_000, "nature": "travaux",
                                                    "procedure_choisie": "appel_offres"}).json()["organes"]["message"]
    assert "pour la procédure requise" not in ok["fr"] and "commission de la tranche d'estimation [interne afi]" in ok["fr"].lower()
    assert "شريحة التقدير [داخلي]" in ok["ar"] and "شريحة التقدير [داخلي]" in ok["tn"]
    ao = c.post("/api/marches/simuler-seuil", json={"montant": 600_000, "nature": "travaux",
                                                    "procedure_choisie": "appel_offres"}).json()["organes"]["message"]
    assert "tranche d'estimation" not in ao["fr"] and "Commission d'ouverture" in ao["fr"]


QUESTIONS = [
    ("Des travaux de 300 000 DT TTC peuvent-ils être passés par appel d'offres ?", "Commission d'achats spécifique", "tranche d'estimation"),
    ("Des travaux de 300 000 DT TTC peuvent-ils être passés par consultation ?", "Commission d'achats spécifique", "procédure requise"),
    ("Des travaux de 300 000 DT TTC peuvent-ils être passés en procédure simplifiée ?", "Commission d'achats spécifique", None),
    ("Une acquisition TIC de 150 000 DT TTC peut-elle être passée par appel d'offres ?", "Commission d'achats spécifique", "tranche d'estimation"),
    ("Des travaux de 600 000 DT TTC peuvent-ils être passés par appel d'offres ?", "ouverture des offres", None),
]


@pytest.mark.parametrize("q,presente,mention", QUESTIONS)
def test_chat_commission_de_la_procedure_suivie(q, presente, mention):
    out = agent.repondre(q, llm=None)
    cc = next(o for o in out["outils"] if o["nom"] == "commission_competente")
    assert presente in out["reponse"], out["reponse"]
    if mention:
        assert mention in out["reponse"]
    else:
        assert "procédure requise ({{" not in out["reponse"] and "pour la procédure requise" not in out["reponse"]
    assert cc["entrees"]["procedure"] in ("appel_offres", "simplifiee")


def test_chat_ao_300k_montre_la_commission_de_la_tranche_art_51():
    out = agent.repondre("Des travaux de 300 000 DT TTC peuvent-ils être passés par appel d'offres ?", llm=None)
    assert "Art. 51" in out["reponse"] and "Art. 58" not in out["reponse"] and "tranche d'estimation [interne afi]" in out["reponse"].lower()
    assert {s["article"] for s in out["sources"]} >= {"51"}


def test_helper_regles():
    v = {"statut": "a_verifier", "procedure_choisie": "simplifiee"}
    assert commissions.organes_selon_verdict("appel_offres", v).resultat["procedure"] == "appel_offres"
    assert commissions.organes_selon_verdict("appel_offres", v).resultat["pour_procedure_requise"] is True
    v = {"statut": "conforme", "procedure_choisie": "appel_offres"}
    assert commissions.organes_selon_verdict("simplifiee", v).resultat["procedure"] == "appel_offres"
    v = {"statut": "non_recommande", "procedure_choisie": "appel_offres"}
    r = commissions.organes_selon_verdict("simplifiee", v).resultat
    assert r["procedure"] == "simplifiee" and r["commission_de_la_tranche"] is True and r["pour_procedure_requise"] is False


def test_fiche_de_preparation_commission_de_la_procedure_requise():
    d = c.post("/api/marches/documents/preparation", json={"objet": "acquisition de 50 ordinateurs", "montant_estime_ttc": 150000,
                                                           "ttc": True}).json()
    txt = str(d)
    assert "Commission d'achats spécifique" in txt and "pour_procedure_requise" not in txt
