"""Finishing fixes of 29/11: languages, tranches, deadlines, derja."""
import re

import pytest
from fastapi.testclient import TestClient

from app.main import app

c = TestClient(app)
LATIN = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]")  # letters only: « × » is a symbol
SCENARIO_2 = {"nature": "tic", "montant": 239829.03, "procedure_choisie": "simplifiee", "valeur_estimee": False, "ttc": None}


def simuler(**corps):
    return c.post("/api/marches/simuler-seuil", json={**SCENARIO_2, **corps}).json()


# ---------------------------------------------------------------- A0a: HT / TTC in the verdict message
BASE = {  # message key -> (unknown basis, declared HT, declared TTC)
    "fr": ("n'est pas connue", "ce montant est HT", "déclarée : TTC"),
    "ar": ("ولا يعرف إن كان", "دون اعتبار الأداءات", "المصرح به : باعتبار"),
    "tn": ("ما نعرفوش", "بلاش أداءات", "المصرّح بيه : بالأداءات"),
}


@pytest.mark.parametrize("langue", ["fr", "ar", "tn"])
@pytest.mark.parametrize("ttc,attendu", [(None, 0), (False, 1), (True, 2)])
def test_message_dit_la_base_declaree(langue, ttc, attendu):
    message = simuler(ttc=ttc, valeur_estimee=True, procedure_choisie="simplifiee", langue=langue)["verification"]["message"][langue]
    for i, texte in enumerate(BASE[langue]):
        assert (texte in message) == (i == attendu), message


@pytest.mark.parametrize("ttc,attendu", [(None, "is not known"), (False, "excludes taxes"), (True, "basis of the amount")])
def test_message_anglais_dit_la_base_declaree(ttc, attendu):
    from app.marches import gabarits
    from app.marches.rules import seuils
    r = seuils.verifier_procedure("tic", 239829.03, "simplifiee", True, ttc)
    appel = {"nom": "verifier_procedure", "entrees": r.entrees,
             "sortie": {**r.model_dump(mode="json"), "base_ttc_declaree": ttc is True}}
    from datetime import date
    from app.marches import emplacements
    texte = gabarits.rendre("seuil_procedure", "en", [appel], emplacements.catalogue([appel], date.today()), [])
    assert attendu in texte, texte


# ---------------------------------------------------------------- A0c: details of the competent bodies
PROCEDURES_TEST = {"consultation": 150000, "simplifiee": 350000, "appel_offres": 900000}


@pytest.mark.parametrize("langue", ["ar", "tn", "en"])
@pytest.mark.parametrize("montant", PROCEDURES_TEST.values())
def test_details_des_organes_localises(langue, montant):
    from app.marches import gardes
    organes = simuler(nature="travaux", montant=montant, procedure_choisie=None, langue=langue)["organes"]["resultat"]["organes"]
    francais = simuler(nature="travaux", montant=montant, procedure_choisie=None)["organes"]["resultat"]["organes"]
    for o, fr in zip(organes, francais):
        assert (o["details"] is None) == (fr["details"] is None)
        if not o["details"]:
            continue
        assert o["details"] != fr["details"]
        if langue != "en":  # « CM / CSM » is the column name of the AFI tracking table
            assert not LATIN.search(o["details"].replace("CM / CSM", "").replace("CSM", "").replace("CM", "")), o["details"]
        if langue == "tn":
            assert not gardes.marqueurs_non_tunisiens(o["details"])


# ---------------------------------------------------------------- A1: classification and justification
SCENARIO_1 = {"nature": "travaux", "montant": 350000, "procedure_choisie": "consultation", "valeur_estimee": True, "ttc": True}


def sans_sigles(s):
    for x in ("AFI-Pilot", "DCAF", "legislation-securite.tn", "AFI"):
        s = s.replace(x, "")
    return s


def affiches(regle, langue):
    out = [regle["formules"][langue], regle["source"]["textes"][langue]]
    out += [v[langue] for v in regle["libelles_entrees"].values()] + [v[langue] for v in regle["valeurs_entrees"].values()]
    if regle["source"]["version"]:
        out.append(regle["source"]["versions"][langue])
    return out


@pytest.mark.parametrize("langue", ["ar", "tn"])
@pytest.mark.parametrize("demande", [SCENARIO_1, SCENARIO_2])
def test_classification_et_justification_localisees(demande, langue):
    from app.marches import gardes
    r = c.post("/api/marches/simuler-seuil", json={**demande, "langue": langue}).json()
    cls = r["classification"]["resultat"]
    for texte in [cls["methodes"][langue], cls["confiances"][langue], cls["libelles"][langue]]:
        assert not LATIN.search(texte), texte
    for regle in (r["verification"], r["recommandation"], r["classification"]):
        assert set(regle["libelles_entrees"]) == set(regle["entrees"]), regle["entrees"]
        for texte in affiches(regle, langue):
            assert not LATIN.search(sans_sigles(texte)), texte
            if langue == "tn":
                assert not gardes.marqueurs_non_tunisiens(texte), texte


def test_version_consolidee_localisee():
    s = simuler(**SCENARIO_1)["verification"]["source"]
    assert s["version"] == "consolidée 2018-416"
    assert s["versions"] == {"fr": "consolidée 2018-416", "ar": "صيغة محيّنة بالأمر 2018-416",
                             "tn": "نسخة محيّنة بالأمر 2018-416"}


def test_formules_gardent_les_chiffres_et_les_symboles():
    f = simuler(**SCENARIO_1)["verification"]["formules"]
    assert f["ar"] == "200 000,000 ≤ 350 000,000 ≤ 500 000,000 ← الإجراءات المبسطة"


@pytest.mark.parametrize("langue", ["ar", "tn"])
def test_sources_des_autres_routes(langue):
    p = c.post("/api/marches/penalites", json={"montant_ht": 1000000, "taux": "1/1000", "jours_retard": 80}).json()
    assert set(p["libelles_entrees"]) == set(p["entrees"])
    for texte in affiches(p, langue):
        assert not LATIN.search(sans_sigles(texte)), texte
    d = c.post("/api/marches/documents/preparation", json={"objet": "أشغال تهيئة", "montant_estime_ttc": 350000}).json()
    for f in d["fondements"]:
        if f["version"]:
            assert f["versions"][langue] and "consolidée" not in f["versions"][langue]


# ---------------------------------------------------------------- A2: tranche of the procedure of the verdict
@pytest.mark.parametrize("nature,montant,procedure,bas,haut", [
    ("travaux", 199999.999, "consultation", None, 200000),
    ("travaux", 200000, "simplifiee", 200000, 500000),
    ("travaux", 500000, "simplifiee", 200000, 500000),
    ("travaux", 500000.001, "appel_offres", 500000, None),
    ("tic", 99999.999, "consultation", None, 100000),
    ("tic", 200000.001, "appel_offres", 200000, None),
    ("fournitures_services", 300000, "simplifiee", 100000, 300000),
    ("etudes", 100000.001, "appel_offres", 100000, None),
])
def test_tranche_aux_bornes(nature, montant, procedure, bas, haut):
    t = simuler(nature=nature, montant=montant, procedure_choisie=None)["tranche"]
    assert (t["procedure"], t["min"], t["max"]) == (procedure, bas, haut)


@pytest.mark.parametrize("langue", ["fr", "ar", "tn", "en"])
@pytest.mark.parametrize("montant", [150000, 350000, 900000])
def test_tranche_localisee(langue, montant):
    r = simuler(nature="travaux", montant=montant, procedure_choisie=None, langue=langue)
    t = r["tranche"]
    assert t["libelle"] == t["libelles"][langue] and t["procedure"] == r["recommandation"]["resultat"]["procedure"]
    if langue in ("ar", "tn"):
        assert not LATIN.search(t["libelle"]), t["libelle"]


def test_tranche_en_francais_pour_les_trois_procedures():
    libelles = [simuler(nature="travaux", montant=m, procedure_choisie=None)["tranche"]["libelle"]
                for m in (150000, 350000, 900000)]
    assert libelles == ["moins de 200 000 DT", "200 000 DT → 500 000 DT", "au-delà de 500 000 DT"]


# ---------------------------------------------------------------- A3: preparation sheet in Arabic
def sans_sigles_document(s):
    for x in ("AFI-Pilot", "AFI", "DCAF", "legislation-securite.tn", "CDC", "J120", "BF18 / XI.1", "TUNEPS"):
        s = s.replace(x, "")
    return s


@pytest.mark.parametrize("corps", [{"objet": "اقتناء 50 حاسوب", "montant_estime_ttc": 180000, "ttc": True},
                                   {"objet": "أشغال تهيئة"}])
def test_fiche_de_preparation_sans_francais_en_arabe(corps):
    d = c.post("/api/marches/documents/preparation", json={**corps, "langue": "ar"}).json()
    textes_ = [d["analyse"]["formule"], d["analyse"]["source"]["texte"], d["analyse"]["source"]["version"] or ""]
    for f in d["fondements"]:
        textes_ += [f["texte"], f["version"] or "", f["article"] or ""]
    for s in d["sections"]:
        if s["titre"].startswith("المقابلة") or s["titre"].startswith("التجزئة"):
            continue  # object titles read from the AFI files, shown as written
        textes_ += [s["titre"], s["texte"] or ""] + [x for ch in s["champs"] for x in (ch["libelle"], ch["valeur"] or "")]
    for t in textes_:
        assert not LATIN.search(sans_sigles_document(t)), t


def test_fiche_en_francais_inchangee_et_sources_partagees_intactes():
    corps = {"objet": "أشغال تهيئة", "montant_estime_ttc": 350000}
    c.post("/api/marches/documents/preparation", json={**corps, "langue": "ar"})
    d = c.post("/api/marches/documents/preparation", json=corps).json()
    assert d["analyse"]["source"]["texte"] == "Décret 2014-1039"
    assert any(f["texte"].startswith("Heuristique AFI-Pilot") for f in d["fondements"])
    assert any(ch["libelle"].endswith("[Indicatif]") for s in d["sections"] for ch in s["champs"])


# ---------------------------------------------------------------- A4: /avenant input names
@pytest.mark.parametrize("langue", ["ar", "tn"])
def test_avenant_entrees_et_formule_localisees(langue):
    r = c.post("/api/marches/avenant", json={"montant_initial": 100000, "montant_nouveau": 123000}).json()
    assert set(r["libelles_entrees"]) == {"montant_initial", "montant_nouveau", "changement_nature", "limite_cdc_pct"}
    for texte in affiches(r, langue):
        assert not LATIN.search(sans_sigles(texte)), texte
    assert "= +23,00 %" in r["formules"][langue] and r["entrees"]["montant_initial"] == 100000


# ---------------------------------------------------------------- A5: document analysis and comparison in derja
def analyser(langue):
    return c.post("/api/marches/documents/analyser", params={"langue": langue, "exemple": "cdc_anomalies.pdf"}).json()


def test_analyse_de_document_en_derja():
    tn, ar, fr = analyser("tn"), analyser("ar"), analyser("fr")
    assert tn["langue"] == "tn" and tn["sections"][0]["titre"] != ar["sections"][0]["titre"]  # derja templates
    assert not LATIN.search(tn["titre"] + tn["analyse"]["source"]["textes"]["tn"].split(":")[0])
    assert tn["controles"] and not any(x["message"] == y["message"] for x, y in zip(tn["controles"], fr["controles"]))
    assert tn["articles"] and tn["articles"][0]["langue"] == "ar"  # no derja version of the decree
    assert fr["langue"] == "fr" and fr["analyse"]["source"]["texte"].startswith("Document analysé : ")
    assert fr["analyse"]["formule"].startswith("valeurs extraites")


def comparer(langue):
    offres = [{"soumissionnaire": "A", "montant_ttc": 100000, "conforme": True},
              {"soumissionnaire": "B", "montant_ttc": 120000, "conforme": True}]
    return c.post("/api/marches/offres/comparer", json={"offres": offres, "langue": langue})


def test_comparatif_en_derja():
    from app.marches import comparatif
    r = comparer("tn")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["titre"] == comparatif.T["tn"]["titre"]
    assert [s["titre"] for s in d["sections"]][0] == comparatif.T["tn"]["sec_offres"]
    assert not LATIN.search(d["analyse"]["formule"].replace("TTC", "").replace("HT", "")), d["analyse"]["formule"]
    assert d["signatures"][0]["role"] == "لجنة تقييم العروض — القرار"
    assert comparer("fr").json()["analyse"]["formule"].startswith("prix retenu = montant TTC")


# ---------------------------------------------------------------- A6: urgency level of the deadlines
@pytest.mark.parametrize("jours,niveau", [(0, "critique"), (7, "critique"), (8, "attention"), (30, "attention"),
                                          (31, "normal"), (200, "normal")])
def test_niveau_d_une_echeance_aux_bornes(jours, niveau):
    from app.marches import kpis
    assert kpis.niveau_echeance(jours, {"critique_jours": 7, "attention_jours": 30}) == niveau


def test_echeances_portent_un_niveau_et_les_seuils_de_la_configuration():
    from app.marches import kpis
    r = c.get("/api/marches/echeances", params={"horizon_jours": 366, "aujourdhui": "2026-09-01"}).json()
    assert r, "synthetic data: deadlines expected"
    for e in r:
        assert e["niveau_seuils"] == {"critique_jours": 7, "attention_jours": 30}
        assert e["niveau"] == kpis.niveau_echeance(e["jours_restants"], e["niveau_seuils"])


def test_seuils_de_niveau_lus_dans_la_configuration(monkeypatch, tmp_path):
    from app.marches import kpis
    conf = tmp_path / "config.yaml"
    conf.write_text("echeances_niveaux:\n  critique_jours: 3\n", encoding="utf-8")
    monkeypatch.setattr(kpis, "CONFIG", conf)
    assert kpis.seuils_niveaux_echeance() == {"critique_jours": 3, "attention_jours": 30}


# ---------------------------------------------------------------- A7: derja requests
@pytest.mark.parametrize("texte", [
    "برمجلي مشروع أشغال بـ 450 ألف", "سجللي في المخطط مشروع أشغال بـ 450 ألف", "زيد للمخطط مشروع « تجربة »، أشغال، 450 ألف",
    "زيدلي في المخطط مشروع أشغال بـ 450 ألف", "برمجلنا مشروع تهيئة"])
def test_demandes_en_derja_detectees_comme_derja(texte):
    from app.marches import gardes
    assert gardes.detecter_langue(texte) == "derja_ar"


@pytest.mark.parametrize("texte", [
    "برمج مشروع أشغال بقيمة 450 000 دينار", "سجل في المخطط مشروع أشغال بقيمة 450 000 دينار",
    "ما هي مراحل الإجراءات المبسطة ؟", "أضف إلى المخطط مشروع أشغال بقيمة 450 000 دينار"])
def test_arabe_standard_reste_de_l_arabe(texte):
    from app.marches import gardes
    assert gardes.detecter_langue(texte) == "ar"


@pytest.mark.parametrize("texte", [
    "زيد للمخطط مشروع « تجربة »، أشغال، 450 ألف", "زيدلي للمخطط مشروع أشغال بـ 450 ألف",
    "زيد في المخطط مشروع أشغال بـ 450 ألف", "عيشك زيد مشروع أشغال بـ 450 ألف للمخطط",
    "زيد إلى المخطط التقديري مشروع أشغال بـ 450 ألف"])
def test_zide_au_plan_est_une_demande_d_ajout(texte):
    from app.marches import actions
    assert actions.detecter(texte)["type"] == "ajouter_plan"


@pytest.mark.parametrize("texte", [
    "زيد فسرلي المخطط", "زيد فسرلي شنوة في المخطط", "زيد قلي على المشروع اللي في المخطط", "زيد فسرلي الفصل 50",
    "زيد شنوة المشاريع في المخطط ؟", "زيد مشروع آخر فسرلي"])
def test_zide_sans_ajout_au_plan_reste_une_question(texte):
    from app.marches import actions
    assert actions.detecter(texte) is None


def test_zide_au_plan_refuse_un_champ_interdit():
    from app.marches import actions
    d = actions.detecter("زيد للمخطط مشروع أشغال بـ 450 ألف، صاحب الصفقة شركة س")
    assert d["type"] is None and d["interdits"] == ["titulaire"]


# ---------------------------------------------------------------- A8: identifiers of the plan lines
@pytest.mark.parametrize("id_,ar,en", [
    ("Plan n° 5 (AO)", "المخطط عدد 5 (طلبات العروض)", "Plan no. 5 (calls for tenders)"),
    ("Plan n° 2 (consultations)", "المخطط عدد 2 (الاستشارات)", "Plan no. 2 (consultations)"),
    ("n° 12", "عدد 12", "no. 12"),
    ("05/2026", "05/2026", "05/2026")])
def test_identifiant_de_ligne_du_plan(id_, ar, en):
    from app.marches import textes
    assert [textes.libelle_id_plan(id_, x) for x in ("fr", "ar", "derja_ar", "en")] == [id_, ar, ar, en]


def test_identifiant_d_une_ligne_ajoutee_par_l_assistant():
    from app.marches import textes
    id_ = "Plan n° 1001 — Procédure simplifiée (Art. 50)"
    assert textes.libelle_id_plan(id_, "fr") == id_
    assert textes.libelle_id_plan(id_, "ar") == "المخطط عدد 1001 — الإجراءات المبسطة (الفصل 50)"
    assert textes.libelle_id_plan(id_, "en").startswith("Plan no. 1001 — ")


@pytest.mark.parametrize("langue", ["fr", "ar", "tn", "en"])
def test_planning_et_planifier_donnent_le_libelle_dans_la_langue(langue):
    from app.marches import textes
    r = c.get("/api/marches/planning", params={"annee": 2026, "langue": langue}).json()
    cles = {o["id"] for o in r["occupations"]}
    assert any(o["id"].startswith("Plan n° ") for o in r["occupations"])
    assert all(o["id_libelle"] == textes.libelle_id_plan(o["id"], langue) for o in r["occupations"])
    assert {i for m in r["mois"] for ids in m["marches"].values() for i in ids} >= cles  # keys unchanged
    p = c.post("/api/marches/planifier", json={"objet": "أشغال تهيئة", "nature": "travaux", "montant_estime_ttc": 450000,
                                              "langue": langue}).json()
    marches = [o for cr in p["creneaux"] for o in cr["charge"]["marches"]]
    assert all(o["id_libelle"] == textes.libelle_id_plan(o["id"], langue) for o in marches)


# ---------------------------------------------------------------- A9: scenario 24 in English
def test_scenario_24_a_un_message_en_anglais_compris_par_le_chat(monkeypatch):
    monkeypatch.setenv("ADMIN_PIN", "pin-de-test")
    s = next(x for x in c.get("/api/marches/demo-scenarios").json() if x["id"] == 24)
    assert "printers" in s["messages"]["en"]
    r = c.post(s["endpoint"], json={**s["payload"], "message": s["messages"]["en"]}).json()
    assert r["intention"] == "action_proposee" and r["langue"] == "en", r["reponse"]
    assert r["action_proposee"]["type"] == "ajouter_marche" and r["action_proposee"]["donnees"]["nature"] == "tic"
    assert r["action_proposee"]["donnees"]["montant_estime"] == 60000


@pytest.mark.parametrize("langue", ["fr", "ar"])
def test_version_de_l_article_en_trois_langues(langue):
    a = c.get("/api/marches/articles/50", params={"langue": langue}).json()
    assert a["versions"]["fr"] == a["version"] and a["version"].startswith("consolidée 2018-416")
    assert a["versions"]["ar"].startswith("صيغة محيّنة بالأمر 2018-416")
    assert a["versions"]["tn"].startswith("نسخة محيّنة بالأمر 2018-416")
