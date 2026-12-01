"""Corpus: no word may mix Arabic and Latin letters (an extraction typo such as « الصfقة » would break the search
and the cited text)."""
import json
import re
from pathlib import Path

import pytest

CORPUS = Path(__file__).resolve().parents[1] / "app" / "marches" / "legal" / "corpus"
ARABE = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
LATIN = re.compile(r"[A-Za-zÀ-ɏ]")


@pytest.mark.parametrize("nom", ["decret_2014_1039_ar.json", "decret_2014_1039_fr.json"])
def test_aucun_mot_melange_arabe_latin(nom):
    mots = [(a["numero"], m) for a in json.loads((CORPUS / nom).read_text(encoding="utf-8"))
            for t in (a["titre"], a["texte"]) for m in t.split() if ARABE.search(m) and LATIN.search(m)]
    assert mots == []
