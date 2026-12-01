"""The source label goes after an article range (« Art. 63 à 71 »), never inside it."""
import re
from pathlib import Path

import pytest

from app.marches import emplacements, gabarits


SOURCES = [{"article": "63", "etiquette": "Réglementaire"}]


@pytest.mark.parametrize("langue,texte,attendu", [
    ("fr", "relève de la commission (Art. 63 à 71), puis", "(Art. 63 à 71) [Réglementaire]"),
    ("en", "evaluated by the committee (Art. 63 to 71), then", "(Art. 63 to 71) [Regulatory]"),
    ("ar", "التقييم (الفصول من 63 إلى 71)، ثم", "(الفصول من 63 إلى 71) [ترتيبي]"),
    ("derja_ar", "التقييم الفصل 63 إلى 71، ثم", "الفصل 63 إلى 71 [ترتيبي]"),
    ("fr", "voir Art. 63-71 et la suite", "Art. 63-71 [Réglementaire]"),
])
def test_etiquette_apres_la_plage(langue, texte, attendu):
    assert attendu in emplacements.etiqueter(texte, SOURCES, langue)


@pytest.mark.parametrize("langue,texte", [("fr", "(Art. 63 à 71) [Réglementaire]"), ("ar", "(الفصول من 63 إلى 71) [ترتيبي]"),
                                          ("fr", "Art. 63-71 [Réglementaire]")])
def test_etiquette_deja_presente_apres_la_plage_pas_dupliquee(langue, texte):
    assert emplacements.etiqueter(texte, SOURCES, langue) == texte


@pytest.mark.parametrize("langue", ["fr", "ar", "derja_ar", "en"])
def test_aucune_etiquette_au_milieu_d_une_plage_dans_les_gabarits(langue):
    mauvais = re.compile(r"(?:Art\. ?|الفصل ?|الفصول من )63 ?\[[^\]]+\] ?(?:à|to|إلى|-)")
    src = [{"article": str(n), "etiquette": "Réglementaire"} for n in range(63, 72)]
    fichier = Path(gabarits.__file__).parent / "templates" / f"{gabarits.FICHIERS[langue]}.yaml"
    for texte in re.findall(r"(?:Art\. |الفصل |الفصول من )63[^\"\n]*", fichier.read_text(encoding="utf-8")):
        assert not mauvais.search(emplacements.etiqueter(texte, src, langue)), texte


