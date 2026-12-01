import pytest

from app.marches.legal.search import articles_cites, lire_article, normaliser, rechercher

CAS = [
    ("seuil procédure simplifiée travaux", "50"),
    ("commission d'achats spécifique procédure simplifiée", "51"),
    ("شكون يحل العروض في الإجراءات المبسطة؟", "51"),
    ("avenant variation dans la masse 20%", "85"),
    ("délai avis commission de contrôle rapport d'évaluation", "72"),
    ("règlement définitif 90 jours réception définitive", "104"),
    ("intérêts moratoires mandatement 30 jours", "103"),
    ("ملحق الزيادة أو النقصان في حجم الطلبات", "84"),
    ("الاستشارة للطلبات التي تقل قيمتها", "5"),
    ("fractionnement artificiel des commandes", "9"),
    ("convocation commission d'ouverture des offres jours ouvrables", "58"),
    ("pénalités de retard plafond 5%", "171"),
]


@pytest.mark.parametrize("q,attendu", CAS)
def test_top3(q, attendu):
    assert attendu in [r["numero"] for r in rechercher(q, k=3)]


@pytest.mark.parametrize("q,n", [("Que dit l'article 163 ?", "163"), ("art. 85", "85"),
                                 ("شنوة يقول الفصل ٨٧", "87"), ("el fasl 50", "50")])
def test_lookup_direct(q, n):
    r = rechercher(q, k=3)
    assert r[0]["numero"] == n and r[0]["mode"] == "lookup"


def test_normalisation_arabe():
    assert normaliser("الإجراءاتُ المبسّطة") == normaliser("الاجراءات المبسطة")
    assert normaliser("لجنة") == "لجنه" and normaliser("٢٠") == "20"
    assert articles_cites("الفصل 51 و Art. 58") == ["51", "58"]


def test_lire_article():
    a = lire_article(85, "ar")
    assert "20%" in a["texte"] and a["source"]["texte"] == "Décret 2014-1039" and a["etiquette"] == "Réglementaire"
    assert lire_article(999) is None
