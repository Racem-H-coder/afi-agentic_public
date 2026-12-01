"""ReponseChat.seuil: verdict of the thresholds rule (from the tool outputs only) for seuil_procedure / preparer_marche."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import agent, api
from app.marches.rules import seuils
from tests.test_agent import AUJ

c = TestClient(app)
M = "/api/marches"

FR_AO = "Des travaux à 350 000 DT TTC en appel d'offres : est-ce conforme aux seuils ?"
FR_CONS = "Des travaux à 350 000 DT TTC en consultation : est-ce conforme aux seuils ?"
ZONE = {
    "fr": "Des travaux à 450 000 DT TTC en procédure simplifiée : est-ce conforme aux seuils ?",
    "ar": "أشغال بـ 450 ألف دينار بجميع الأداءات بالإجراءات المبسطة : هل هو مطابق للعتبات ؟",
    "derja_ar": "أشغال بـ 450 ألف دينار بجميع الأداءات بالإجراءات المبسطة : تنجم تعدي ؟ مطابقة للعتبات ؟",
    "en": "Works estimated at 450,000 DT including taxes through the simplified procedure: compliant with the thresholds?",
}


@pytest.fixture(autouse=True)
def propre():
    api.CACHE_CHAT.update(empreinte=None, items={})
    agent.ETATS.clear()


def chat(message, **kw):
    r = c.post(f"{M}/chat", json={"message": message, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def test_seuil_non_recommande_commission_de_la_tranche():
    s = chat(FR_AO)["seuil"]
    assert s == {"statut": "non_recommande", "procedure_requise": "simplifiee", "procedure_choisie": "appel_offres",
                 "montant": 350000, "nature": "travaux", "zone_critique": False, "zone_critique_message": None,
                 "commission_de_la_tranche": True, "etiquette": "Interne AFI",
                 "commission_de_la_tranche_libelle": agent.COMMISSION_TRANCHE_TXT["fr"]}  # fields added: label + tranche text


def test_seuil_anomalie_commission_de_la_procedure_requise():
    s = chat(FR_CONS)["seuil"]
    assert s["statut"] == "anomalie" and s["procedure_requise"] == "simplifiee" and s["procedure_choisie"] == "consultation"
    assert s["commission_de_la_tranche"] is False and s["montant"] == 350000 and s["nature"] == "travaux"


@pytest.mark.parametrize("langue", ZONE)
def test_seuil_zone_critique_message_dans_la_langue(langue):
    r = chat(ZONE[langue])
    assert r["langue"] == langue and r["intention"] == "seuil_procedure"
    s = r["seuil"]
    assert s["statut"] == "conforme" and s["zone_critique"] is True and s["montant"] == 450000
    assert s["zone_critique_message"] == seuils.message_zone_critique(langue)


def test_seuil_preparation_sans_procedure_choisie():
    r = chat("L'AFI souhaite acquérir 50 ordinateurs, estimés à 180 000 DT TTC. Aide-moi à préparer ce marché.")
    assert r["intention"] == "preparer_marche"
    s = r["seuil"]
    assert s["statut"] is None and s["procedure_choisie"] is None and s["procedure_requise"] == "simplifiee"
    assert s["montant"] == 180000 and s["nature"] == "tic"
    assert s["zone_critique"] is True and s["zone_critique_message"] == seuils.message_zone_critique("fr")  # 180 k: 160-200 k


def test_seuil_nul_sans_montant_et_hors_seuil():
    sans = chat("Quel est le seuil de la consultation pour des travaux ?")
    assert sans["intention"] == "seuil_procedure" and sans["seuil"] is None  # thresholds table only: no verdict
    assert chat("Qui ouvre les offres dans la procédure simplifiée ?")["seuil"] is None
    assert chat("Bonjour")["seuil"] is None


def test_seuil_conserve_par_le_cache():
    a, b = chat(FR_AO), chat(FR_AO)
    assert b["from_cache"] is True and a["seuil"] == b["seuil"] and b["seuil"]["statut"] == "non_recommande"


def test_seuil_d_un_marche_du_suivi():
    """Reference path: the nature comes from classer_nature, the contract amount is not an estimate (no critical zone)."""
    verif = seuils.verifier_procedure("tic", 239829.03, "simplifiee", valeur_estimee=False, ttc=None)
    appels = [agent._appel("classer_nature", {"objet": "x"}, seuils.classer_nature("اقتناء رخص ميكروسوفت", "tic")),
              agent._appel("verifier_procedure", {"reference": "06/2026", "montant": 239829.03, "procedure": "simplifiee"},
                           {**verif.model_dump(mode="json"), "statut_ligne": "a_verifier"})]
    s = agent.seuil_de(appels, "fr")
    assert s == {"statut": "a_verifier", "procedure_requise": "appel_offres", "procedure_choisie": "simplifiee",
                 "montant": 239829.03, "nature": "tic", "zone_critique": False, "zone_critique_message": None,
                 "commission_de_la_tranche": False, "commission_de_la_tranche_libelle": None, "etiquette": "Réglementaire"}
    assert agent.seuil_de([], "fr") is None


@pytest.mark.parametrize("langue", ["fr", "ar", "derja_ar", "en"])
def test_seuil_etiquette_et_libelle_de_tranche(langue):
    """non_recommande -> [Interne AFI] + tranche label in the answer language; other verdicts -> [Réglementaire], label null."""
    r = chat({"fr": FR_AO, "ar": "أشغال بـ 350 ألف دينار بجميع الأداءات بطلب عروض : هل هو مطابق للعتبات ؟",
              "derja_ar": "أشغال بـ 350 ألف دينار بجميع الأداءات بطلب عروض : تنجم تعدي ؟ مطابقة للعتبات ؟",
              "en": "Works estimated at 350,000 DT including taxes through an open tender: compliant with the thresholds?"}[langue])
    s = r["seuil"]
    assert r["langue"] == langue and s["statut"] == "non_recommande" and s["etiquette"] == "Interne AFI"
    assert s["commission_de_la_tranche_libelle"] == agent.COMMISSION_TRANCHE_TXT[langue]


def test_seuil_etiquette_reglementaire():
    s = chat(FR_CONS)["seuil"]  # anomalie
    assert s["etiquette"] == "Réglementaire" and s["commission_de_la_tranche_libelle"] is None
    p = chat("L'AFI souhaite acquérir 50 ordinateurs, estimés à 180 000 DT TTC. Aide-moi à préparer ce marché.")["seuil"]
    assert p["etiquette"] == "Réglementaire"  # preparation: no chosen procedure
