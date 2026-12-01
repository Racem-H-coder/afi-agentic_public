"""PLAN_NON_LANCE [Interne AFI]: the launch month of a plan line (column « للإعلان عن المنافسة », key `annonce`) is over and no
tracked marché matched to the line is launched. Cockpit (/alertes), chat (intention alertes_delais)."""
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import agent, api, kpis
from app.marches.ingest_excel import charger
from app.marches.models import LignePlan, Marche

c = TestClient(app)
OBJET = "أشغال تهيئة المنطقة الصناعية بسبيخة"


def ligne(n=1, annonce="2026-03", cdc="2026-02", feuille="appel_offres", **kw):
    return LignePlan(feuille=feuille, numero=n, objet=OBJET, cout_estime_dt=300_000, procedure="simplifiee",
                     dates_prevues={"preparation_cdc": cdc, "annonce": annonce}, **kw)


def marche(**kw):
    return Marche(numero=1, reference="01/2026", objet=OBJET, **kw)


def plan_non_lance(plan, marches, auj):
    return [a for a in kpis.alertes_plan(plan, marches, auj)]


def test_mois_revolu_sans_marche_lance():
    a, = plan_non_lance([ligne()], [], date(2026, 4, 1))
    assert a.code == "PLAN_NON_LANCE" and a.niveau == "orange" and a.reference is None and a.plan_numero == 1
    assert a.regle.etiquette == "Interne AFI" and a.regle.resultat["mois_lancement_prevu"] == "2026-03"
    assert a.regle.resultat["mois_cdc_prevu"] == "2026-02" and a.regle.resultat["mois_de_retard"] == 1
    assert "lancement prévu en mars 2026 non réalisé" in a.message and "cahier des charges prévu en février 2026" in a.message
    assert "[Interne AFI]" in a.message and a.regle.source.article.endswith("للإعلان عن المنافسة »")


@pytest.mark.parametrize("auj,attendu", [
    (date(2026, 2, 28), False), (date(2026, 3, 1), False),  # before / during the planned month
    (date(2026, 3, 31), False),                              # last day of the planned month: not yet late
    (date(2026, 4, 1), True), (date(2026, 12, 31), True),    # the month is over
])
def test_bornes_du_mois(auj, attendu):
    assert bool(plan_non_lance([ligne()], [], auj)) is attendu


def test_marche_rapproche_et_lance_pas_d_alerte():
    plan = [ligne()]
    assert not plan_non_lance(plan, [marche(date_insertion_tuneps=date(2026, 3, 10))], date(2026, 6, 1))
    assert not plan_non_lance(plan, [marche(date_ouverture=datetime(2026, 4, 20))], date(2026, 6, 1))  # opened = launched
    assert plan_non_lance(plan, [marche()], date(2026, 6, 1))  # matched but not launched: still late


def test_cas_ignores():
    assert not plan_non_lance([ligne(feuille="consultation")], [], date(2026, 6, 1))  # consultations are not in the suivi
    assert not plan_non_lance([ligne(annonce=None)], [], date(2026, 6, 1))
    assert not plan_non_lance([ligne(annonce="حانفي")], [], date(2026, 6, 1))  # unparsed text
    a, = plan_non_lance([ligne(cdc=None)], [], date(2026, 6, 1))
    assert a.regle.resultat["mois_cdc_prevu"] is None and "cahier des charges" not in a.message


def test_alertes_marches_inchangees():
    plan, marches = charger()
    assert kpis.alertes(marches, date(2026, 11, 27)) == [x for x in kpis.toutes_alertes(plan, marches, date(2026, 11, 27))
                                                         if x.code != "PLAN_NON_LANCE"]


def test_jeu_synthetique_de_bout_en_bout():
    plan, marches = charger()
    n = len(kpis.alertes_plan(plan, marches, date(2027, 12, 31)))
    assert n >= 1  # every launch month of the synthetic plan is over: the unmatched lines alert
    r = c.get("/api/marches/alertes", params={"aujourdhui": "2027-12-31"}).json()
    pl = [a for a in r if a["code"] == "PLAN_NON_LANCE"]
    assert len(pl) == n and all(a["reference"] is None and a["plan_numero"] for a in pl)
    m = pl[0]["messages"]
    assert "lancement prévu en" in m["fr"] and "[Interne AFI]" in m["fr"] and "Plan n° " in m["fr"]
    assert "الإعلان عن المنافسة المبرمج في" in m["ar"] and "[داخلي]" in m["ar"] and "الخطة عدد" in m["ar"]
    assert "[داخلي]" in m["tn"] and "ما تمّش" in m["tn"]
    assert not any("{{" in x for x in m.values())


@pytest.fixture(autouse=True)
def propre():
    api.CACHE_CHAT.update(empreinte=None, items={})
    agent.ETATS.clear()


@pytest.mark.parametrize("question,mot", [
    ("Quelles sont les alertes en cours ?", "lancement prévu en"),
    ("ما هي التنبيهات الحالية ؟", "الإعلان عن المنافسة المبرمج في"),
    ("What are the current alerts?", "launch planned in"),
])
def test_chat_alertes_inclut_plan_non_lance(question, mot):
    out = agent.repondre(question, aujourdhui=date(2027, 12, 31), llm=None)
    assert out["intention"] == "alertes_delais", out["intention"]
    assert mot in out["reponse"], out["reponse"]
    assert "{{" not in out["reponse"]


def test_alertes_rouges_sans_plan_non_lance():
    out = agent.repondre("Quels marchés sont en alerte rouge ?", aujourdhui=date(2027, 12, 31), llm=None)
    assert "lancement prévu en" not in out["reponse"]


def test_meme_numero_dans_les_deux_feuilles():
    """Plan sheets number their lines separately: AO n° 5 (April 2026, late) and consultation n° 5 (January 2027). Only the
    AO one is alerted at 27/11/2026, and the message says which sheet it is (a reader looking up « plan 5 » in the
    consultations sheet would find 2027-01)."""
    plan = [ligne(n=5, annonce="2026-04"), ligne(n=5, annonce="2027-01", feuille="consultation")]
    a, = plan_non_lance(plan, [], date(2026, 11, 27))
    assert a.plan_numero == 5 and a.regle.resultat["mois_lancement_prevu"] == "2026-04"
    assert "feuille appels d'offres" in a.message
    assert not plan_non_lance(plan[1:], [], date(2026, 11, 27))
