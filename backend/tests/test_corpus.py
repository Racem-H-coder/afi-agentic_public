import json
from pathlib import Path

import pytest

CORPUS = Path(__file__).resolve().parents[1] / "app" / "marches" / "legal" / "corpus"


@pytest.mark.parametrize("langue", ["fr", "ar"])
def test_corpus_complet(langue):
    arts = json.loads((CORPUS / f"decret_2014_1039_{langue}.json").read_text(encoding="utf-8"))
    nums = [a["numero"] for a in arts]
    assert nums == [str(i) for i in range(1, 195)]
    for a in arts:
        assert a["texte"] and a["lien"] and a["version"] and a["langue"] == langue
    clefs = {a["numero"]: a for a in arts}
    assert "2018-416" in clefs["53"]["modification"]


def test_textes_clefs():
    fr = {a["numero"]: a["texte"] for a in json.loads((CORPUS / "decret_2014_1039_fr.json").read_text(encoding="utf-8"))}
    ar = {a["numero"]: a["texte"] for a in json.loads((CORPUS / "decret_2014_1039_ar.json").read_text(encoding="utf-8"))}
    assert "supérieur ou égal à" in fr["5"] and "يساوي أو يفوق" in ar["5"]
    assert "De deux cent mille (200.000) dinars à cinq cent mille" in fr["50"]
    assert "dépassant le taux de 20%" in fr["85"] and "يفوق نسبة 20%" in ar["85"]
    assert "trois jours ouvrables" in fr["58"]
    assert "vingt (20) jours" in fr["72"]
