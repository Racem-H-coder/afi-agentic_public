"""Admin actions: a field enters a proposal only if the request targets it, whatever the extractor (regex or LLM) says.
The LLM is simulated with the EXACT faulty extractions observed with gpt-oss-20b, and with a « talkative » model that
fills every field with the request itself."""
import json

import pytest

from app.marches import actions, gardes

from tests.test_actions_admin import FauxLLM, c, chat, ref_existante  # noqa: F401  (fixtures)


def champs(type_, texte, llm=None):
    texte = gardes.normaliser_montants(texte, "en")  # the agent does it before any extraction (« 60,000 » -> 60 000)
    p, _ = actions.extraire(type_, texte, llm)
    return {k: v for k, v in p.items() if v is not None and k != "reference"}


# ---------------------------------------------------------------- the observed bugs
def test_observation_n_ecrase_pas_l_objet():
    llm = FauxLLM({"objet": "marché 05/2026", "observations": "relance prévue"})
    assert champs("modifier_marche", "Ajoute une observation au marché 05/2026 : relance prévue", llm) == \
        {"observations": "relance prévue"}


def test_modification_objet_commande_recopie():
    llm = FauxLLM({"objet": "Modifie le marché 11/2026", "observations": "à revoir avant le 05/12/2026", "montant_estime": 11,
                   "date_limite_prevue": "2026-12-05"})
    assert champs("modifier_marche", "Modifie le marché 11/2026 : observations « à revoir avant le 05/12/2026 »", llm) == \
        {"observations": "à revoir avant le 05/12/2026"}


def test_ajout_arabe_sans_observation():
    texte = "أضف صفقة « اقتناء 20 حاسوب » بكلفة تقديرية 60 000 دينار باعتبار جميع الأداءات، بالإجراءات المبسطة"
    llm = FauxLLM({"objet": "اقتناء 20 حاسوب", "montant_estime": 60000, "observations": "أضف صفقة اقتناء 20 حاسوب"})
    assert champs("ajouter_marche", texte, llm) == champs("ajouter_marche", texte)
    assert "observations" not in champs("ajouter_marche", texte, llm)


@pytest.mark.parametrize("objet", ["05/2026", "marché 05/2026", "Ajoute le marché X",
                                   "أضف صفقة", "Change the tender"])
def test_objet_jamais_reference_ni_commande(objet):
    assert "objet" not in champs("ajouter_marche", f"Ajoute le marché 05/2026 : {objet}", FauxLLM({"objet": objet}))


def test_modification_objet_exige_guillemets():
    assert "objet" not in champs("modifier_marche", "Modifie l'objet du marché 11/2026 : Nouveaux travaux",
                                 FauxLLM({"objet": "Nouveaux travaux"}))
    assert champs("modifier_marche", "Modifie l'objet du marché 11/2026 : « Nouveaux travaux »",
                  FauxLLM({"objet": "Nouveaux travaux"})) == {"objet": "Nouveaux travaux"}


def test_champs_non_cibles_retires_a_la_modification():
    llm = FauxLLM({"objet": "Modifie la date", "montant_estime": 2026, "date_publication_prevue": "2026-12-01",
                   "date_limite_prevue": "2027-01-05", "observations": "Modifie la date limite"})
    assert champs("modifier_marche", "Modifie la date limite du marché 11/2026 : 05/01/2027", llm) == \
        {"date_limite_prevue": "2027-01-05"}


def test_modification_sans_champ_est_incomplete(c):  # noqa: F811
    r = chat(c, f"Modifie le marché {ref_existante()}")
    assert r["intention"] == "action_incomplete" and ("?" in r["reponse"] or "؟" in r["reponse"])


# ---------------------------------------------------------------- the demo sentences, 5 languages, exactly the fields asked
REF = "05/2026"
DEMOS = {
    "ajout": ("ajouter_marche", {
        "fr": ("Ajoute le marché « Acquisition de 20 imprimantes », montant estimé 60 000 DT TTC, procédure simplifiée",
               {"objet": "Acquisition de 20 imprimantes", "montant_estime": 60000.0, "ttc": True,
                "procedure_prevue": "simplifiee"}),
        "ar": ("أضف صفقة « اقتناء 20 حاسوب » بكلفة تقديرية 60 000 دينار باعتبار جميع الأداءات، بالإجراءات المبسطة",
               {"objet": "اقتناء 20 حاسوب", "montant_estime": 60000.0, "ttc": True, "procedure_prevue": "simplifiee"}),
        "derja_ar": ("سجّل صفقة جديدة متاع « اقتناء 20 حاسوب » بـ 60 000 دينار بالأداءات، بالإجراءات المبسطة",
                     {"objet": "اقتناء 20 حاسوب", "montant_estime": 60000.0, "ttc": True, "procedure_prevue": "simplifiee"}),
        "en": ("Add the tender “Purchase of 20 printers”, estimated amount 60,000 DT including taxes, simplified procedure",
               {"objet": "Purchase of 20 printers", "montant_estime": 60000.0, "ttc": True,
                "procedure_prevue": "simplifiee"}),
        "arabizi": ("sajel marché « Acquisition de 20 imprimantes », montant 60 000 DT TTC, procédure simplifiée",
                    {"objet": "Acquisition de 20 imprimantes", "montant_estime": 60000.0, "ttc": True,
                     "procedure_prevue": "simplifiee"})}),
    "montant": ("modifier_marche", {
        "fr": (f"Modifie le montant estimé du marché {REF} : 250 000 DT", {"montant_estime": 250000.0}),
        "ar": (f"عدّل الكلفة التقديرية للصفقة {REF} : 250 000 دينار", {"montant_estime": 250000.0}),
        "derja_ar": (f"بدّل المبلغ التقديري متاع الصفقة {REF} : 250 000 دينار", {"montant_estime": 250000.0}),
        "en": (f"Update the estimated amount of tender {REF}: 250,000 DT", {"montant_estime": 250000.0}),
        "arabizi": (f"baddel montant estimé mta3 marché {REF} : 250 000 DT", {"montant_estime": 250000.0})}),
    "observation": ("modifier_marche", {
        "fr": (f"Ajoute une observation au marché {REF} : relance prévue", {"observations": "relance prévue"}),
        "ar": (f"أضف ملاحظة إلى الصفقة {REF} : تذكير مبرمج", {"observations": "تذكير مبرمج"}),
        "derja_ar": (f"زيد ملاحظة في الصفقة {REF} : تذكير مبرمج", {"observations": "تذكير مبرمج"}),
        "en": (f"Add a note to tender {REF}: reminder planned", {"observations": "reminder planned"}),
        "arabizi": (f"zid observation fel marché {REF} : rappel prévu", {"observations": "rappel prévu"})}),
    "date": ("modifier_marche", {
        "fr": (f"Modifie la date limite du marché {REF} : 05/01/2027", {"date_limite_prevue": "2027-01-05"}),
        "ar": (f"عدّل آخر أجل لقبول العروض للصفقة {REF} : 05/01/2027", {"date_limite_prevue": "2027-01-05"}),
        "derja_ar": (f"بدّل آخر أجل متاع الصفقة {REF} : 05/01/2027", {"date_limite_prevue": "2027-01-05"}),
        "en": (f"Update the deadline of tender {REF}: 05/01/2027", {"date_limite_prevue": "2027-01-05"}),
        "arabizi": (f"baddel date limite mta3 marché {REF} : 05/01/2027", {"date_limite_prevue": "2027-01-05"})}),
}
CAS = [(k, lg, t, m, e) for k, (t, d) in DEMOS.items() for lg, (m, e) in d.items()]


def bavard(type_, texte):
    """A model that fills EVERY key with something plausible taken from the request."""
    return FauxLLM({"objet": texte, "observations": texte, "montant_estime": 2026, "date_publication_prevue": "2026-12-01",
                    "date_limite_prevue": "2027-01-05" if "05/01/2027" in texte else None, "date_ouverture_prevue": "2027-01-06"})


@pytest.mark.parametrize("demo,langue,type_,message,attendu", CAS)
def test_demos_exactement_les_champs_demandes(demo, langue, type_, message, attendu):
    sans_ref = {k: v for k, v in attendu.items()}
    assert champs(type_, message) == sans_ref  # regex alone
    assert champs(type_, message, bavard(type_, message)) == sans_ref  # a model that fills everything
