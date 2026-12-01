"""One strong arabizi marker beats the French words around it."""
import pytest

from app.marches import gardes


@pytest.mark.parametrize("q", ["aamali tableau fih el les travaux eli fehom machekl",
                               "chnowa les marchés en retard", "9addech de pénalités pour ce marché ?",
                               "n7eb la liste des marchés signés"])
def test_un_marqueur_arabizi_l_emporte(q):
    assert gardes.detecter_langue(q) == "arabizi"


@pytest.mark.parametrize("q", ["Le fil conducteur du dossier est-il à jour ?", "Quel est le seuil pour la consultation el Greco ?",
                               "Donne-moi la liste des marchés en retard dans le fil de discussion"])
def test_le_francais_avec_fil_ou_el_reste_francais(q):
    assert gardes.detecter_langue(q) == "fr"


