"""« طابعة » (printer) is TIC as a whole word; « طابعها » (its character) is not (no stem match)."""
import pytest

from app.marches import actions
from app.marches import intent_router as ir
from app.marches.rules.preparation import classer_besoin


@pytest.mark.parametrize("texte", ["اقتناء 20 طابعة", "تعويض الطابعة", "للطابعة", "اقتناء طابعتين"])
def test_imprimante_est_tic(texte):
    assert ir.nature_texte(texte) == "tic" and classer_besoin(texte).resultat["nature"] == "tic"


@pytest.mark.parametrize("texte", ["طابعها", "حسب طابعها الاستعجالي", "طابعتها الخاصة"])
def test_son_caractere_n_est_pas_tic(texte):
    assert ir.nature_texte(texte) is None


def test_ajout_de_marche_en_arabe():
    p, _ = actions.extraire("ajouter_marche", "أضف صفقة « اقتناء 20 طابعة » بكلفة تقديرية 60 000 دينار")
    assert p["objet"] == "اقتناء 20 طابعة"
    assert ir.nature_texte(p["objet"]) == "tic"


def test_pluriel_consommables_reste_fournitures():  # « consumables of printers » (genitive plural) is supplies, not TIC
    assert ir.nature_texte("اقتناء مواد مكتبية ومستهلكات الطابعات") == "fournitures_services"
