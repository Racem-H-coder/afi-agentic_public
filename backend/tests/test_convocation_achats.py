"""Convocation delay of the purchasing commission: AFI CDC rule [Interne AFI], never the decree (LLM mocked)."""
from datetime import date

import pytest

from app.marches import agent, gardes
from tests.test_agent import FauxLLM

AUJ = date(2026, 11, 27)


SANS_ETIQUETTE = {
    "fr": "La commission d'achats est convoquée 3 jours ouvrables avant l'ouverture (Art. 51).",
    "fr_cle": "La commission est convoquée {{commission.convocation_jours_ouvrables_cdc}} ouvrables avant l'ouverture.",
    "ar": "تستدعى لجنة الشراءات قبل 3 أيام عمل من تاريخ الفتح.",
    "derja": "لجنة الشراءات تتدعى قبل 3 أيام عمل من الفتح.",
    "derja_cle": "تتدعى اللجنة قبل {{commission.convocation_jours_ouvrables_cdc}} عمل.",
    "en": "The purchasing committee is convened 3 working days before the opening.",
}
AVEC_ETIQUETTE = {
    "fr": "La commission d'achats est convoquée 3 jours ouvrables avant l'ouverture [Interne AFI].",
    "ar": "تستدعى لجنة الشراءات قبل 3 أيام عمل من تاريخ الفتح [داخلي].",
    "derja": "لجنة الشراءات تتدعى قبل 3 أيام عمل من الفتح [داخلي].",
    "en": "The purchasing committee is convened 3 working days before the opening [AFI internal].",
}


@pytest.mark.parametrize("cle", list(SANS_ETIQUETTE))
def test_garde_refuse_le_delai_sans_etiquette_interne(cle):
    assert "[Interne AFI]" in (gardes.convocation_achats_non_interne(SANS_ETIQUETTE[cle]) or "")


@pytest.mark.parametrize("cle", list(AVEC_ETIQUETTE))
def test_garde_accepte_le_delai_etiquete(cle):
    assert gardes.convocation_achats_non_interne(AVEC_ETIQUETTE[cle]) is None


@pytest.mark.parametrize("texte", [
    "Le décret impose de convoquer la commission d'achats 3 jours ouvrables avant [Interne AFI].",
    "La commission d'achats est convoquée 3 jours ouvrables avant l'ouverture [Interne AFI] (Art. 51).",
    "يفرض الأمر دعوة لجنة الشراءات قبل 3 أيام عمل [داخلي].",
])
def test_garde_refuse_le_delai_attribue_au_decret(texte):
    assert "décret" in (gardes.convocation_achats_non_interne(texte) or "")


@pytest.mark.parametrize("texte", [
    "Le décret ne fixe aucun délai de convocation pour la commission d'achats ; le CDC AFI applique 3 jours ouvrables [Interne AFI].",
    "لا يضبط الأمر أجلا لدعوة لجنة الشراءات ؛ ويعتمد كراس الشروط 3 أيام عمل [داخلي].",
    "Pour un appel d'offres, la commission d'ouverture est convoquée 3 jours ouvrables avant (Art. 58).",  # regulatory
    "La commission d'achats compte 4 membres (Art. 51).",
])
def test_garde_laisse_passer_le_reste(texte):
    assert gardes.convocation_achats_non_interne(texte) is None


QUESTIONS = {"fr": "Qui ouvre et évalue les offres dans la procédure simplifiée ?",
             "derja": "شكون يحل العروض في الإجراءات المبسطة؟"}
BROUILLONS = {  # (mauvais, bon)
    "fr": ("La commission d'achats {{art.51}} est convoquée {{commission.convocation_jours_ouvrables_cdc}} ouvrables avant.",
           "La commission d'achats {{art.51}} compte {{commission.membres_min_commission_achats}} membres ; le CDC AFI la convoque "
           "{{commission.convocation_jours_ouvrables_cdc}} ouvrables avant [Interne AFI]."),
    "derja": ("لجنة الشراءات {{art.51}} تتدعى قبل {{commission.convocation_jours_ouvrables_cdc}} عمل.",
              "لجنة الشراءات {{art.51}} فيها {{commission.membres_min_commission_achats}} أعضاء ؛ كراس الشروط يتدعاها قبل "
              "{{commission.convocation_jours_ouvrables_cdc}} عمل [داخلي]."),
}


@pytest.mark.parametrize("langue", ["fr", "derja"])
def test_brouillon_sans_etiquette_regenere_et_garde_l_etiquette(langue):
    mauvais, bon = BROUILLONS[langue]
    llm = FauxLLM(textes=[mauvais, bon])
    out = agent.repondre(QUESTIONS[langue], aujourdhui=AUJ, llm=llm)
    assert out["intention"] == "commission" and len(llm.appels) == 2
    assert any("convocation" in a and "régénération" in a for a in out["avertissements"]), out["avertissements"]
    etiq = "[Interne AFI]" if langue == "fr" else "[داخلي]"
    assert etiq in out["reponse"]  # the LLM's label survived finaliser
    assert gardes.convocation_achats_non_interne(out["reponse"]) is None


@pytest.mark.parametrize("langue", ["fr", "derja"])
def test_deux_brouillons_fautifs_donnent_le_gabarit(langue):
    mauvais = BROUILLONS[langue][0]
    out = agent.repondre(QUESTIONS[langue], aujourdhui=AUJ, llm=FauxLLM(textes=[mauvais, mauvais]))
    assert any(a.startswith("Toujours") and "convocation" in a for a in out["avertissements"])
    assert gardes.convocation_achats_non_interne(out["reponse"]) is None  # the template labels the delay itself


