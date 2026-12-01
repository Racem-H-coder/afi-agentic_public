"""Scheduling a new project (rules/ordonnancement.py, POST /planifier, GET /planning, chat intent `planifier`, admin action
ajouter_plan). Each constraint isolated on hand-made data; a case where every slot is under tension; 5 languages; no LLM."""
import re
import shutil
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import actions, agent, api, gabarits
from app.marches.ingest_excel import charger, db_path
from app.marches.models import LignePlan
from app.marches.rules import ordonnancement as o

AUJ = date(2026, 11, 29)
PIN = "4821"
ADMIN = {"x-role": "admin_juridique", "x-admin-pin": PIN}


def planifier(montant=450_000, nature="travaux", plan=(), **kw):
    return o.planifier_marche(list(plan), [], "Travaux d'aménagement", montant, nature, True,
                              aujourdhui=kw.pop("auj", AUJ), **kw).resultat


def contrainte(cr, code):
    return next(x for x in cr["contraintes"] if x["code"] == code)


def ligne(numero, mois_ouverture, procedure="simplifiee"):
    return LignePlan(feuille="appel_offres", numero=numero, objet=f"projet synthétique {numero}", cout_estime_dt=300_000,
                     procedure=procedure, dates_prevues={"annonce": None, "ouverture": mois_ouverture})


# ---------------------------------------------------------------- constraints, one by one
def test_janvier_jamais_propose_et_mois_souhaite_ecarte():
    r = planifier(auj=date(2026, 8, 10), surcharges={"horizon_mois": 12}, mois_souhaite="1")
    assert r["mois_souhaite_ecarte"] == "mois_exclu"
    assert all(not c["mois"].endswith("-01") for c in r["creneaux"])
    assert r["fondement_janvier"] == {"article": "8", "etiquette": "Interne AFI", "interdiction_dans_le_decret": False}
    assert contrainte(r["creneaux"][0], "mois_exclu")["etiquette"] == "Interne AFI"


def test_preparation_minimale():
    assert o.debut_au_plus_tot(AUJ, 4) == (2027, 4)  # 29/11 + 4 months = 29/03: first full month is April
    assert o.debut_au_plus_tot(date(2026, 12, 1), 4) == (2027, 4)
    r = planifier(mois_souhaite="2027-02")
    assert r["mois_souhaite_ecarte"] == "preparation" and r["lancement_au_plus_tot"] == "2027-04"
    assert min(c["mois"] for c in r["creneaux"]) >= "2027-04"
    r6 = planifier(duree_preparation_mois=6)
    assert r6["lancement_au_plus_tot"] == "2027-06" and r6["parametres"]["duree_preparation_mois"] == 6


def test_plan_publie_30_jours_avant_art8():
    r = planifier(duree_preparation_mois=0, surcharges={"horizon_mois": 1})  # December 2026, 2 days from now
    c = r["creneaux"][0]
    assert c["mois"] == "2026-12" and contrainte(c, "plan_art8") == {**contrainte(c, "plan_art8"), "statut": "tension",
                                                                      "article": "8", "etiquette": "Réglementaire"}


def test_publicite_art53_et_delai_raisonnable_parametre():
    ao = planifier(montant=900_000)
    c = ao["creneaux"][0]
    assert ao["tranche"] == "appel_offres"
    assert (date.fromisoformat(c["ouverture"]) - date.fromisoformat(c["publication"])).days >= 30
    assert contrainte(c, "publicite")["article"] == "53" and contrainte(c, "publicite")["etiquette"] == "Réglementaire"
    s = planifier(surcharges={"delai_publicite_simplifiee_jours": 10})["creneaux"][0]
    assert 10 <= (date.fromisoformat(s["ouverture"]) - date.fromisoformat(s["publication"])).days < 14
    assert contrainte(s, "publicite") | {"jours": 10, "article": "51", "etiquette": "Interne AFI"} == contrainte(s, "publicite")


def test_avis_commission_de_controle_seulement_en_ao():
    c = planifier(montant=900_000)["creneaux"][0]
    assert (date.fromisoformat(c["avis_controle"]) - date.fromisoformat(c["rapport"])).days == 20
    assert date.fromisoformat(c["ca_vise"]) >= date.fromisoformat(c["avis_controle"])
    s = planifier()["creneaux"][0]
    assert s["avis_controle"] is None and "avis_controle" not in [x["code"] for x in s["contraintes"]]


def test_ca_trimestriel_avant_j120():
    c = planifier(surcharges={"dates_ca": ["2027-06-25"], "horizon_mois": 1})["creneaux"][0]
    assert c["ca_vise"] == "2027-06-25" and c["decision"] == "2027-06-25"
    assert contrainte(c, "ca")["statut"] == contrainte(c, "validite_j120")["statut"] == "satisfaite"
    # weekend MM-DD dates move to the next working day
    assert date(2027, 12, 27) in o.dates_ca([2027], o.parametres())


def test_tous_les_creneaux_en_tension_sans_rien_inventer():
    r = planifier(surcharges={"dates_ca": []})
    assert r["tous_en_tension"] and len(r["creneaux"]) == 3
    for c in r["creneaux"]:
        assert c["ca_vise"] is None and c["decision"] is None  # no board meeting made up
        assert {"validite_j120", "ca"} <= set(c["tensions"])
    for lg in ("fr", "ar", "derja_ar", "en"):
        texte = agent.planning_de([appel(r)], lg, AUJ)["message"]
        assert gabarits.charger(lg)["planifier"] and texte
    assert "Les trois créneaux proposés sont en tension" in agent.planning_de([appel(r)], "fr", AUJ)["message"]


def appel(r):
    res = o.ResultatRegle(resultat=r, formule="f", entrees={}, source=o.SOURCE, etiquette="Indicatif")
    return {"nom": "planifier", "entrees": {}, "sortie": res.model_dump(mode="json")}


def test_charge_par_tranche():
    plan = [ligne(1, "2027-05"), ligne(2, "2027-05"), ligne(3, "2027-05", "appel_offres")]
    # nothing in 2026 here: reference load (median of 2026) = 0, both marchés are beyond it
    c = planifier(plan=plan, surcharges={"horizon_mois": 1})["creneaux"][0]  # April 2027, simplifiée
    assert c["charge"]["nombre"] == 2 and {x["id"] for x in c["charge"]["marches"]} == {"Plan n° 1 (AO)", "Plan n° 2 (AO)"}
    assert c["charge"]["maximum"] == 0 and c["charge"]["au_dela"] == 2
    assert contrainte(c, "charge")["statut"] == "tension" and contrainte(c, "charge")["etiquette"] == "Indicatif"
    assert {"code": "charge", "points": -10, "nombre": 2} in c["score_detail"]
    # a value set in config.yaml wins; only the marchés beyond it cost points
    c3 = planifier(plan=plan, surcharges={"horizon_mois": 1, "charge_max_commission": 3})["creneaux"][0]
    assert contrainte(c3, "charge")["statut"] == "satisfaite" and contrainte(c3, "charge")["etiquette"] == "Interne AFI"
    assert "charge" not in [d["code"] for d in c3["score_detail"]]
    c1 = planifier(plan=plan, surcharges={"horizon_mois": 1, "charge_max_commission": {"simplifiee": 1}})["creneaux"][0]
    assert contrainte(c1, "charge")["statut"] == "tension" and {"code": "charge", "points": -5, "nombre": 2} in c1["score_detail"]
    loin = planifier(plan=[ligne(1, "2026-06")], surcharges={"horizon_mois": 1})["creneaux"][0]  # window over by then
    assert loin["charge"]["nombre"] == 0


def test_charge_de_reference_mediane_2026():
    # simplifiée: 3 windows from mid-March 2026, 2 from mid-September (each lasts ~4 months): median over the months with activity only
    plan = [ligne(i, "2026-03") for i in range(1, 4)] + [ligne(i, "2026-09") for i in range(4, 6)]
    occ, _ = o.occupations(plan, [])
    serie = [sum(x["tranche"] == "simplifiee" for x in o._dans_mois(occ, 2026, m)) for m in range(1, 13)]
    ref = o.charge_reference(occ, o.parametres())
    import statistics
    actifs = [x for x in serie if x > 0]
    assert len(actifs) < 12 and statistics.median(actifs) > statistics.median(serie)  # empty months would lower it
    assert ref["simplifiee"]["valeur"] == statistics.median(actifs) and ref["simplifiee"]["origine"] == "mediane_suivi"
    assert ref["simplifiee"]["mois_au_dessus"] == sum(x > statistics.median(actifs) for x in serie)
    assert ref["appel_offres"]["valeur"] == 0 and ref["simplifiee"]["etiquette"] == "Indicatif"
    pl = o.planning(plan, [], 2026)
    assert [m["mois"] for m in pl["mois"] if "simplifiee" in m["au_dela_du_maximum"]] == \
        [f"2026-{m:02d}" for m, x in enumerate(serie, 1) if x > ref["simplifiee"]["valeur"]]
    assert pl["charge_reference"] == ref and pl["charge_max_commission"]["simplifiee"] == ref["simplifiee"]["valeur"]
    # the message gives the reference, its basis and the months above it, in every language
    r = planifier(plan=plan)
    assert r["charge_reference"] == ref and r["charge_max_commission"] == ref["simplifiee"]["valeur"]
    fr = agent.planning_de([appel(r)], "fr", AUJ)["message"]
    assert "médiane mensuelle des mois avec activité observée dans le suivi 2026 [Indicatif]" in fr and "à fixer par l'AFI" in fr
    for lg in ("ar", "derja_ar", "en"):
        assert "2026" in agent.planning_de([appel(r)], lg, AUJ)["message"]
    conf = planifier(plan=plan, surcharges={"charge_max_commission": 3})
    assert "fixée par l'AFI (config.yaml) [Interne AFI]" in agent.planning_de([appel(conf)], "fr", AUJ)["message"]


def test_baisse_ramadan_et_aout():
    r = planifier(surcharges={"ramadan": {"2027": ["2027-04-05", "2027-04-20"]}, "horizon_mois": 1})["creneaux"][0]
    assert contrainte(r, "baisse")["statut"] == "tension" and r["baisse"][0]["code"] == "ramadan"
    assert r["baisse"][0]["jours"] == 16 and {"code": "baisse", "points": -8, "jours": 16} in r["score_detail"]
    p = o.parametres()
    aout = o.creneau((2027, 8), "simplifiee", p, [], o.periodes_baisse([2027], p), o.dates_ca([2027], p), AUJ, (2027, 4), None)
    assert "aout" in [b["code"] for b in aout["baisse"]] and "baisse" in aout["tensions"]
    ram = [b for b in o.periodes_baisse([2027], o.parametres()) if b["code"] == "ramadan"][0]
    assert ram["estimee"] and ram["debut"] == "2027-02-07" and ram["fin"] == "2027-03-11"  # Eid 09/03/2027 (estimated)


@pytest.mark.parametrize("annee,debut,fin", [(2026, "2026-02-18", "2026-03-22"), (2027, "2027-02-07", "2027-03-11"),
                                             (2028, "2028-01-27", "2028-02-28")])
def test_ramadan_et_aout_2026_2027_2028(annee, debut, fin):
    b = {x["code"]: x for x in o.periodes_baisse([annee], o.parametres())}
    assert set(b) == {"ramadan", "aout"}
    assert (b["ramadan"]["debut"], b["ramadan"]["fin"]) == (debut, fin)
    assert (b["aout"]["debut"], b["aout"]["fin"]) == (f"{annee}-08-01", f"{annee}-08-31")


def test_aid_el_fitr_20_03_2026_deux_fetes_le_meme_jour():
    """20/03/2026: holidays returns « عيد الاستقلال; عيد الفطر (تقديري) » (two holidays, one day): the old startswith missed it,
    skipped Ramadan AND August (the `continue` came before the slow-down months)."""
    import holidays
    noms = holidays.country_holidays("TN", years=2026)[date(2026, 3, 20)]
    assert ";" in noms and "عيد الفطر" in noms and not noms.startswith("عيد الفطر")
    assert [b["code"] for b in o.periodes_baisse([2026], o.parametres())] == ["ramadan", "aout"]


def test_aout_sans_date_de_laid(monkeypatch):
    """No Eid date found at all: August stays (it no longer depends on the Ramadan branch)."""
    monkeypatch.setattr(o.holidays, "country_holidays", lambda *a, **k: {})
    assert [b["code"] for b in o.periodes_baisse([2027], o.parametres())] == ["aout"]


@pytest.mark.parametrize("objet,nature", [
    ("Étude d'aménagement de la zone industrielle", "etudes"),
    ("étude d’aménagement", "etudes"),
    ("Mission de supervision des travaux d'aménagement", "etudes"),
    ("Design study for the development of the zone", "etudes"),
    ("مهمة إدارة و تنسيق و مراقبة أشغال تهيئة المنطقة الصناعية بسبيخة", "etudes"),
    ("مهمة إدارة وتنسيق ومراقبة أشغال تهيئة", "etudes"),  # « و » attached (was travaux)
    ("مهمة مراقبة أشغال تهيئة المنطقة الصناعية", "etudes"),  # (was travaux)
    ("دراسة تهيئة المنطقة الصناعية", "etudes"),
    ("دراسة تهيئة", "etudes"),
    ("Travaux d'aménagement de la zone", "travaux"),
    ("Aménagement de la zone industrielle", "travaux"),
    ("أشغال تهيئة المنطقة الصناعية", "travaux"),
])
def test_amenagement_ne_bascule_pas_etude_ou_supervision_en_travaux(objet, nature):
    from app.marches import intent_router as ir
    from app.marches.rules.preparation import classer_besoin
    assert classer_besoin(objet).resultat["nature"] == nature
    assert o.planifier_marche([], [], objet, 80_000, aujourdhui=AUJ).resultat["nature"] == nature
    if nature == "etudes":
        assert ir.nature_texte(objet) == "etudes"


def test_zone_critique():
    assert planifier(450_000)["zone_critique"] is True
    assert planifier(300_000)["zone_critique"] is False


def test_score_explique_et_tri():
    r = planifier()
    assert [c["rang"] for c in r["creneaux"]] == [1, 2, 3]
    for c in r["creneaux"]:
        assert c["score"] == 100 + sum(d["points"] for d in c["score_detail"])
    assert r["creneaux"][0]["score"] >= r["creneaux"][1]["score"] >= r["creneaux"][2]["score"]


def test_nature_inconnue_et_montant():
    with pytest.raises(ValueError):
        o.planifier_marche([], [], "zzz", 100_000, aujourdhui=AUJ)
    with pytest.raises(ValueError):
        o.planifier_marche([], [], "travaux", 0, "travaux", aujourdhui=AUJ)


# ---------------------------------------------------------------- routes
@pytest.fixture
def c(tmp_path, monkeypatch):
    copie = tmp_path / "afi.db"
    shutil.copy(db_path(), copie)
    monkeypatch.setenv("AFI_DB", str(copie))
    monkeypatch.setenv("ADMIN_PIN", PIN)
    monkeypatch.setattr(api, "ECHECS_PIN", {"n": 0, "jusqua": 0.0})
    api.CACHE_CHAT.update(empreinte=None, items={})

    class SansAppel:  # an LLM is available, but the schedule (routing, figures, text) never calls it
        mode = "faux"

        def complete(self, **kw):
            raise AssertionError("LLM appelé")
    monkeypatch.setattr(agent, "_client_llm", lambda *a, **k: SansAppel())
    return TestClient(app)


@pytest.mark.parametrize("langue", ["fr", "ar", "tn", "en"])
def test_route_planifier(c, langue):
    r = c.post(f"/api/marches/planifier?aujourdhui={AUJ}", json={"objet": "Travaux d'aménagement de la zone",
                                                                 "montant_estime_ttc": 450000, "ttc": True, "langue": langue})
    assert r.status_code == 200, r.text
    j = r.json()
    assert len(j["creneaux"]) == 3 and j["tranche"] == "simplifiee" and j["zone_critique"] and j["etiquette"] == "Indicatif"
    arabe = sum("؀" <= ch <= "ۿ" for ch in j["message"]) > 100
    assert arabe == (langue in ("ar", "tn")) and "|---|" in j["message"]
    assert all(x["libelle"] for cr in j["creneaux"] for x in cr["contraintes"])


def test_route_planifier_422(c):
    r = c.post("/api/marches/planifier", json={"objet": "zzz qqq", "montant_estime_ttc": 100000})
    assert r.status_code == 422


def test_route_planning(c):
    r = c.get("/api/marches/planning?annee=2027&langue=ar")
    assert r.status_code == 200, r.text
    j = r.json()
    assert len(j["mois"]) == 12 and j["mois"][0]["exclu"] and j["mois"][7]["baisse"] == ["aout"]
    assert len(j["ca"]) == 4 and {b["code"] for b in j["periodes_baisse"]} == {"ramadan", "aout"}
    assert all(set(m["charge"]) == {"consultation", "simplifiee", "appel_offres"} for m in j["mois"])


# ---------------------------------------------------------------- charge: window vs calendar cell, labels, messages
def test_charge_fenetre_et_charge_du_mois_d_ouverture():
    # Plan n° 1 opens mid-July 2027: it overlaps the April slot's window (22/04 -> ~21/08) but not the April calendar cell
    plan = [ligne(1, "2027-07"), ligne(2, "2027-04")]
    r = planifier(plan=plan)
    avril = next(c for c in r["creneaux"] if c["mois"] == "2027-04")
    assert (avril["charge_fenetre"], avril["charge_mois_ouverture"]) == (2, 1)
    assert avril["charge"]["nombre"] == avril["charge_fenetre"]  # kept: the score is based on the window
    cal = o.planning(plan, [], 2027)["mois"]
    for c in r["creneaux"]:  # same definition as GET /planning: the cell of the opening month, same tranche
        m = int(c["ouverture"][5:7])
        assert c["charge_mois_ouverture"] == cal[m - 1]["charge"][r["tranche"]], c["mois"]
    textes = {lg: agent.planning_de([appel(r)], lg, AUJ)["message"]
              for lg in ("fr", "ar", "derja_ar", "en")}
    for lg, phrase in {"fr": "Deux nombres pour la charge", "ar": "عددان للعبء", "derja_ar": "نمرتين", "en": "Two workload figures"}.items():
        assert phrase in textes[lg], lg
    assert "fenêtre du créneau 2 (base du score) ; case du calendrier du mois d'ouverture 1." in textes["fr"]


def test_planning_mois_exclus_interne_afi():
    j = o.planning([], [], 2027)
    assert j["mois"][0]["exclu"] and j["mois"][0]["etiquette"] == "Interne AFI"
    assert {m["etiquette"] for m in j["mois"][1:]} == {"Indicatif"} and j["mois_exclus_etiquette"] == "Interne AFI"
    assert j["etiquette"] == "Indicatif"  # the calendar as a whole stays indicative


def test_route_planning_etiquette_du_mois_exclu(c):
    j = c.get("/api/marches/planning?annee=2027&langue=fr").json()
    assert j["mois"][0]["etiquette"] == "Interne AFI" and j["mois"][1]["etiquette"] == "Indicatif"
    assert j["mois_exclus_etiquette"] == "Interne AFI"


@pytest.mark.parametrize("lg", ["fr", "ar", "derja_ar", "en"])
def test_tous_en_tension_message_et_zone_critique_etiquette(lg):
    tendu = planifier(surcharges={"dates_ca": []})
    loc = o.localiser(tendu, lg, "m")
    lib = gabarits.charger(lg)["libelles"]["plan_tous_en_tension"]
    assert tendu["tous_en_tension"] and loc["tous_en_tension_message"] == lib
    assert lib in agent.planning_de([appel(tendu)], lg, AUJ)["message"]  # one source: the template line shows the same text
    assert loc["zone_critique"] and loc["zone_critique_etiquette"] == "Interne AFI"
    calme = o.localiser(planifier(montant=250_000), lg, "m")
    assert not calme["tous_en_tension"] and calme["tous_en_tension_message"] is None
    assert not calme["zone_critique"] and calme["zone_critique_etiquette"] is None


def test_route_planifier_nouveaux_champs(c):
    j = c.post(f"/api/marches/planifier?aujourdhui={AUJ}", json={"objet": "Travaux d'aménagement de la zone",
                                                                 "montant_estime_ttc": 450000, "ttc": True, "langue": "ar"}).json()
    assert j["zone_critique_etiquette"] == "Interne AFI" and j["tous_en_tension_message"] is None
    assert all(isinstance(x["charge_fenetre"], int) and isinstance(x["charge_mois_ouverture"], int) for x in j["creneaux"])
    assert all(x["charge_fenetre"] == x["charge"]["nombre"] for x in j["creneaux"])


@pytest.mark.parametrize("lg,mot", [("fr", "Hypothèses"), ("ar", "الفرضيات"), ("derja_ar", "الفرضيات"), ("en", "Assumptions")])
def test_ligne_vide_avant_les_hypotheses(lg, mot):
    texte = agent.planning_de([appel(planifier())], lg, AUJ)["message"]
    assert f"\n\n{mot}" in texte and f"\n\n\n{mot}" not in texte


def test_emplacements_du_gabarit_planifier_identiques_dans_les_4_langues():
    def cles(lg):
        txt = str(gabarits.charger(lg)["planifier"])
        return set(re.findall(r"\{\{@?([^{}]+)\}\}", txt))
    base = cles("fr")
    for lg in ("ar", "derja_ar", "en"):
        assert cles(lg) == base, (lg, cles(lg) ^ base)


@pytest.mark.parametrize("q", ["برمجلنا مشروع أشغال تهيئة بـ 450 000 دينار", "نحب نبرمجو مشروع أشغال تهيئة بـ 450 000 دينار",
                               "وقتاش نبرمجو مشروع أشغال تهيئة بـ 450 ألف دينار"])
def test_lexique_derja_brmjlna_nbrmjw(q):
    from app.marches import intent_router as ir
    assert ir.router(q)["intention"] == "planifier"


# ---------------------------------------------------------------- chat, 5 languages
QUESTIONS = {
    "fr": "Quand lancer le projet de travaux d'aménagement de 450 000 DT TTC ?",
    "ar": "متى يتم الإعلان عن مشروع أشغال تهيئة بقيمة 450 000 دينار؟",
    "derja_ar": "وقتاش نعلنو على مشروع أشغال تهيئة بـ 450 000 دينار؟",
    "arabizi": "waktech n3elnou el projet mta3 travaux amenagement b 450 000 dinar?",
    "en": "When should we launch the works project for 450,000 DT?",
}


@pytest.mark.parametrize("langue", list(QUESTIONS))
def test_chat_planifier_cinq_langues(c, langue):
    r = c.post("/api/marches/chat", json={"message": QUESTIONS[langue]})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["intention"] == "planifier" and j["langue"] == langue, (j["intention"], j["langue"])
    assert j["parametres"]["montant"] == 450000 and j["parametres"]["nature"] == "travaux"
    p = j["planning"]
    assert p and len(p["creneaux"]) == 3 and p["tranche"] == "simplifiee" and "|---|" in j["reponse"]
    assert j["repli"] is None  # template answer by design (GABARIT_DIRECT), the fake LLM was never called


def test_chat_objet_et_mois_souhaite(c):
    j = c.post("/api/marches/chat", json={"message": "Planifie le projet de travaux d'aménagement de 450 000 DT en juin 2027"}).json()
    assert j["intention"] == "planifier" and j["parametres"]["objet"] == "travaux d'aménagement"
    assert j["planning"]["mois_souhaite"] == "2027-06"


def test_chat_montant_manquant_puis_complete(c):
    j = c.post("/api/marches/chat", json={"message": "Quand lancer le projet de travaux d'aménagement ?",
                                          "conversation_id": "plan-1"}).json()
    assert j["intention"] == "planifier" and j["planning"] is None and "valeur estimée" in j["reponse"]
    j = c.post("/api/marches/chat", json={"message": "450 000 DT TTC", "conversation_id": "plan-1"}).json()
    assert j["intention"] == "planifier" and j["planning"]["montant_estime_ttc"] == 450000


def test_lexique_planifier_ne_vole_pas_les_autres_intentions():
    from app.marches import intent_router as ir
    assert ir.router("Combien de marchés planifiés sont en évaluation ?")["intention"] != "planifier"
    assert ir.router("Aide-moi à préparer ce marché de 50 ordinateurs")["intention"] == "preparer_marche"
    assert ir.mois_souhaite("may we launch it?") is None and ir.mois_souhaite("launch in May 2027") == "2027-05"
    assert ir.duree_preparation("avec une préparation de 6 mois") == 6


# ---------------------------------------------------------------- admin action ajouter_plan
AJOUT = "Ajoute au plan le projet « Aménagement de la zone industrielle de Sbikha », 450 000 DT TTC"


def test_action_ajouter_plan_proposer_confirmer_revenir(c):
    j = c.post("/api/marches/chat", json={"message": AJOUT, "role": "admin_juridique"}).json()
    assert j["intention"] == "action_proposee", j["reponse"]
    a = j["action_proposee"]
    assert a["type"] == "ajouter_plan" and a["donnees"]["creneau"] == 1
    attendu = o.planifier_marche(*charger(), "Aménagement de la zone industrielle de Sbikha", 450000, "travaux", True,
                                 aujourdhui=date.today()).resultat["creneaux"][0]
    assert a["donnees"]["mois_lancement"] == attendu["mois"] and a["donnees"]["procedure_prevue"] == "simplifiee"
    assert any("Créneau n° 1" in x for x in a["controles"])
    assert not [p for p in charger()[0] if p.source != "excel"]  # nothing written before the PIN
    r = c.post("/api/marches/admin/executer-action", json={"action_id": a["id"]}, headers=ADMIN)
    assert r.status_code == 200, r.text
    ajout = [p for p in charger()[0] if p.source != "excel"]
    assert len(ajout) == 1 and ajout[0].badge == actions.BADGE and ajout[0].numero > actions.NUMERO_PLAN
    assert ajout[0].dates_prevues["annonce"] == attendu["mois"]
    assert c.post(f"/api/marches/admin/revenir/{a['id']}", headers=ADMIN).status_code == 200
    assert not [p for p in charger()[0] if p.source != "excel"]


def test_action_ajouter_plan_creneau_2_et_roles(c):
    j = c.post("/api/marches/chat", json={"message": AJOUT + ", créneau 2", "role": "admin_juridique"}).json()
    assert j["action_proposee"]["donnees"]["creneau"] == 2
    assert c.post("/api/marches/chat", json={"message": AJOUT, "role": "dg"}).json()["intention"] == "lecture_seule"
    j = c.post("/api/marches/chat", json={"message": "Ajoute au plan le projet « Aménagement »", "role": "admin_juridique"}).json()
    assert j["intention"] == "action_incomplete"
