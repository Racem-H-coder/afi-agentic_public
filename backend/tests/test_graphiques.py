"""Charts in the chat (intent `statistique`): series recalculated independently (SQL on the synthetic table), routing in
5 languages, no LLM call, 2026 only, missing dates excluded and said."""
import re
import sqlite3
from collections import Counter
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import agent, api, kpis, statistiques
from app.marches import intent_router as ir
from app.marches.ingest_excel import charger, db_path
from app.marches.models import Marche
from app.marches.rules import preparation
from tests.test_agent import FauxLLM

AUJ = date(2026, 11, 27)
c = TestClient(app)


@pytest.fixture(autouse=True)
def _vider():
    agent.ETATS.clear()
    api.CACHE_CHAT.update(empreinte=None, items={})


def _sql(q):
    with sqlite3.connect(db_path()) as con:
        return con.execute(q).fetchall()


TETES = "SELECT {} FROM suivi WHERE rowid IN (SELECT min(rowid) FROM suivi GROUP BY numero)"


def _par_mois(points):
    """[(iso date or None, value)] -> ({month: total} for 2026, excluded)."""
    garde = [(d, v) for d, v in points if d and d.startswith("2026-")]
    out = Counter()
    for d, v in garde:
        out[int(d[5:7])] += v
    return out, len(points) - len(garde)


def _serie(base, periode="mois"):
    return statistiques.serie(base, periode, charger()[1], AUJ).resultat


def _valeurs_par_mois(r):
    return {int(d["x"][-2:]): d["valeur"] for d in r["donnees"]}


# ---------------------------------------------------------------- 1. each series, recalculated independently
def test_lances_par_mois():
    attendu, exclus = _par_mois([(t or o, 1) for t, o in _sql(TETES.format("date_insertion_tuneps, date_ouverture"))])
    r = _serie("lances")
    assert {m: v for m, v in _valeurs_par_mois(r).items() if v} == dict(attendu)
    assert r["exclus"] == exclus and exclus > 0 and r["total"] == sum(attendu.values())
    assert [d["x"] for d in r["donnees"]] == [f"stat_mois_{i:02d}" for i in range(1, len(r["donnees"]) + 1)]  # no gap
    assert len(r["donnees"]) >= AUJ.month and r["type"] == "bar"


def test_montants_attribues_par_mois():
    lignes = _sql("SELECT numero, rowid, attributaire, montant_contrat, date_ca FROM suivi ORDER BY numero, rowid")
    groupes = {}
    for n, _, att, mt, dca in lignes:
        g = groupes.setdefault(n, {"att": False, "mt": 0.0, "date": None})
        g["att"] |= bool(att) or bool(mt)
        g["mt"] += mt or 0
        g["date"] = g["date"] or dca
    attendu, exclus = _par_mois([(g["date"] if g["mt"] else None, g["mt"]) for g in groupes.values() if g["att"]])
    r = _serie("montants_attribues")
    assert {m: v for m, v in _valeurs_par_mois(r).items() if v} == {m: round(v, 3) for m, v in attendu.items()}
    assert r["exclus"] == exclus and r["type"] == "line" and r["mesure"] == "montant"


def test_lots_infructueux_par_mois():
    tetes = dict(_sql(TETES.format("numero, date_ouverture")))
    pts = [(o or tetes[n], 1) for n, o in _sql("SELECT numero, date_ouverture FROM suivi WHERE infructueux = 1")]
    attendu, exclus = _par_mois(pts)
    r = _serie("lots_infructueux")
    assert {m: v for m, v in _valeurs_par_mois(r).items() if v} == dict(attendu) and r["exclus"] == exclus
    assert r["total"] == len(pts) - exclus


def test_par_procedure():
    attendu = Counter(n for (n,) in _sql(TETES.format("nature_ao")) if n)
    r = _serie("par_procedure")
    assert {d["x"].removeprefix("stat_proc_"): d["valeur"] for d in r["donnees"]} == dict(attendu)
    assert r["exclus"] == sum(1 for (n,) in _sql(TETES.format("nature_ao")) if not n) and r["type"] == "pie"


def test_par_statut_et_par_nature():
    marches = charger()[1]
    r = _serie("par_statut")
    assert {d["x"]: d["valeur"] for d in r["donnees"]} == dict(Counter(kpis.statut_marche(m, AUJ) for m in marches))
    assert r["total"] == len(marches) == len(_sql(TETES.format("numero"))) and r["exclus"] == 0
    natures = Counter(preparation.classer_besoin(m.objet or "").resultat["nature"] for m in marches)
    r = _serie("par_nature")
    assert {d["x"].removeprefix("stat_nature_"): d["valeur"] for d in r["donnees"]} == {k: v for k, v in natures.items() if k}
    assert r["exclus"] == natures.get(None, 0)


def test_hors_2026_et_dates_manquantes_exclues_jamais_placees():
    marches = [Marche(numero=1, reference="01/2026", objet="أشغال", date_insertion_tuneps=date(2026, 3, 2)),
               Marche(numero=2, reference="02/2025", objet="أشغال", date_ouverture=datetime(2025, 12, 20, 9)),
               Marche(numero=3, objet="أشغال")]
    r = statistiques.serie("lances", "mois", marches, AUJ).resultat
    assert r["total"] == 1 and r["exclus"] == 2 and r["max_x"] == ["stat_mois_03"]
    assert len(r["donnees"]) == 11  # January .. November (today): nothing drawn after today, nothing invented
    a = statistiques.serie("lances", "annee", marches, AUJ).resultat
    assert a["donnees"] == [{"x": "2026", "valeur": 1}] and a["exclus"] == 2  # 2025 is never shown as another year


# ---------------------------------------------------------------- 2. chat: 5 languages, no LLM call
QUESTIONS = [
    ("Montre-moi un graphique des marchés lancés par mois", "fr", "lances"),
    ("ما هو توزيع الصفقات حسب الشهر؟", "ar", "lances"),
    ("ورّيني رسم بياني للصفقات حسب الطبيعة", "derja_ar", "par_nature"),
    ("kadech men marché bel chhar ?", "arabizi", "lances"),
    ("Show me a chart of awarded amounts by month", "en", "montants_attribues"),
    ("Répartition des marchés par statut", "fr", "par_statut"),
    ("Répartition des marchés par procédure", "fr", "par_procedure"),
    ("How many unsuccessful lots per month?", "en", "lots_infructueux"),
]


@pytest.mark.parametrize("q,langue,base", QUESTIONS)
def test_routage_cinq_langues_sans_llm(q, langue, base):
    faux = FauxLLM()
    r = agent.repondre(q, aujourdhui=AUJ, llm=faux)
    assert faux.appels == [] and r["langue"] == langue
    assert r["intention"] == "statistique" and r["routage"] == "lexique" and r["parametres"]["serie"] == base
    g = r["graphique"]
    s = _serie(base)
    assert g["explication"] and g["source"] and g["etiquette"] and g["series"][0]["cle"] == s["mesure"]
    assert [row[s["mesure"]] for row in g["donnees"]] == [d["valeur"] for d in s["donnees"]]
    assert all(set(row) == {"x", s["mesure"]} and isinstance(row["x"], str) for row in g["donnees"])
    arabe = langue in ("ar", "derja_ar", "arabizi")  # arabizi: the reviewed derja template, in Arabic script
    assert bool(re.search(r"[؀-ۿ]", g["titre"] + g["explication"])) == arabe
    assert any(src["etiquette"] == "Indicatif" for src in r["sources"])


def test_explication_chiffres_de_la_serie():
    r = agent.repondre("Graphique des marchés lancés par mois", aujourdhui=AUJ, llm=None)
    s, g = _serie("lances"), r["graphique"]
    assert f"{s['total']} au total" in g["explication"] and f"Exclus : {s['exclus']}" in g["explication"]
    assert f"({s['max_valeur']})" in g["explication"] and "suivi AFI 2026" in g["explication"]
    mois = [row["x"] for row in g["donnees"] if row["marches"] == s["max_valeur"]]
    assert all(m in g["explication"] for m in mois)
    assert 2 <= len([p for p in re.split(r"(?<=\.)\s", g["explication"]) if p]) <= 3
    assert r["reponse"].split("\n") == [p for p in re.split(r"(?<=\.) (?=[A-ZÉ])", g["explication"])]  # same text


def test_montants_en_dt_et_une_seule_annee():
    r = agent.repondre("Combien de marchés lancés par année ?", aujourdhui=AUJ, llm=None)
    g = r["graphique"]
    assert r["parametres"]["periode"] == "annee" and [row["x"] for row in g["donnees"]] == ["2026"]
    assert "une seule année" in g["explication"] and "sans extrapolation" in g["explication"]
    g = agent.repondre("Évolution des montants attribués par mois", aujourdhui=AUJ, llm=None)["graphique"]
    assert g["type"] == "line" and g["unite"] == "DT" and " DT" in g["explication"]
    g = agent.repondre("Evolution of awarded amounts per year", aujourdhui=AUJ, llm=None)["graphique"]
    assert "a single year" in g["explication"] and g["axe_x"] == "Year"


@pytest.mark.parametrize("q,intention", [
    ("Des travaux de distribution d'eau de 350 000 DT TTC peuvent-ils être passés par consultation ?", "seuil_procedure"),
    ("Un marché TIC de 150 000 DT TTC peut-il être passé par procédure simplifiée ?", "seuil_procedure"),
    ("Le paragraphe 2 de l'article 51 : qui ouvre les offres ?", "commission"),
])
def test_mots_faibles_ne_detournent_pas_les_autres_questions(q, intention):
    assert ir.router(q)["intention"] == intention


@pytest.mark.parametrize("q", ["graphique de la météo", "رسم بياني للطقس", "chart of football scores"])
def test_graphique_sans_terme_du_domaine_hors_perimetre(q):
    faux = FauxLLM()
    r = agent.repondre(q, aujourdhui=AUJ, llm=faux)
    assert r["intention"] == "hors_perimetre" and r.get("graphique") is None and faux.appels == []


@pytest.mark.parametrize("q", ["Montre-moi un graphique", "chart by month", "رسم بياني حسب الشهر"])
def test_graphique_sans_terme_du_domaine_ni_hors_sujet_est_precise(q):
    r = agent.repondre(q, aujourdhui=AUJ, llm=FauxLLM())
    assert r["intention"] == "precision" and r.get("graphique") is None


def test_api_chat_graphique_type_et_absent_ailleurs():
    r = c.post("/api/marches/chat", json={"message": "Répartition des marchés par nature"}).json()
    assert r["intention"] == "statistique" and r["graphique"]["type"] == "pie"
    assert r["graphique"]["titre"] == "Marchés par nature" and r["graphique"]["source"] == "suivi AFI 2026"
    assert c.post("/api/marches/chat", json={"message": "Quelles sont les étapes d'une procédure simplifiée ?"}).json()["graphique"] is None
    spec = c.get("/openapi.json").json()["components"]["schemas"]
    assert {"GraphiqueChat", "SerieGraphique"} <= set(spec)
    assert set(spec["GraphiqueChat"]["properties"]["type"]["enum"]) == {"bar", "line", "pie"}
