"""Night fixes of 29/11: nature answered after the question (ajouter_plan), procedure of an added plan line, objet
extraction (neutral objet), English planning intent, zone-critique text in English, derja labels, tranche commission
label, remaining French in ar / tn. Database copy, fake LLM never called."""
import shutil

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import actions, agent, api
from app.marches.ingest_excel import db_path

PIN = "4821"
_VRAI_CLIENT_LLM = agent._client_llm  # before any fixture replaces it
ADMIN = {"x-role": "admin_juridique", "x-admin-pin": PIN}


@pytest.fixture
def c(tmp_path, monkeypatch):
    copie = tmp_path / "afi.db"
    shutil.copy(db_path(), copie)
    monkeypatch.setenv("AFI_DB", str(copie))
    monkeypatch.setenv("ADMIN_PIN", PIN)
    monkeypatch.setattr(api, "ECHECS_PIN", {"n": 0, "jusqua": 0.0})
    monkeypatch.setattr(actions, "ATTENTE_NATURE", {})
    api.CACHE_CHAT.update(empreinte=None, items={})

    class SansAppel:
        mode = "faux"

        def complete(self, **kw):
            raise AssertionError("LLM appelé")
    monkeypatch.setattr(agent, "_client_llm", lambda *a, **k: SansAppel())
    return TestClient(app)


def chat(c, message, cid, role="admin_juridique"):
    r = c.post("/api/marches/chat", json={"message": message, "conversation_id": cid, "role": role})
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- 1. nature answered after the question
DEMANDES = {"fr": "Ajoute au plan le projet « Test fusion », 450 000 DT",
            "ar": "أضف إلى المخطط المشروع « اختبار الدمج »، 450 000 دينار",
            "tn": "عيشك سجل في المخطط المشروع « تجربة الدمج » متاع 450 ألف دينار",
            "en": "Add to the plan the project « Test fusion », 450,000 DT"}
REPONSES = [("fr", "travaux", "travaux"), ("fr", "fournitures", "fournitures_services"),
            ("fr", "services", "fournitures_services"), ("fr", "études", "etudes"),
            ("ar", "أشغال", "travaux"), ("ar", "تزوّد", "fournitures_services"), ("ar", "اقتناء", "fournitures_services"),
            ("ar", "خدمات", "fournitures_services"), ("ar", "دراسات", "etudes"),
            ("tn", "أشغال", "travaux"), ("tn", "تزوّد", "fournitures_services"), ("tn", "خدمات", "fournitures_services"),
            ("tn", "دراسات", "etudes"),
            ("en", "works", "travaux"), ("en", "supplies", "fournitures_services"), ("en", "services", "fournitures_services"),
            ("en", "studies", "etudes")]


@pytest.mark.parametrize("lg, mot, nature", REPONSES)
def test_nature_donnee_apres_la_question(c, lg, mot, nature):
    j = chat(c, DEMANDES[lg], f"nat-{lg}-{mot}")
    assert j["intention"] == "action_incomplete" and j["action_proposee"] is None, j["reponse"]
    langue = j["langue"]
    assert langue == {"fr": "fr", "ar": "ar", "tn": "derja_ar", "en": "en"}[lg]
    j = chat(c, mot, f"nat-{lg}-{mot}")
    assert j["intention"] == "action_proposee", j["reponse"]
    a = j["action_proposee"]
    assert a["type"] == "ajouter_plan" and a["donnees"]["nature"] == nature
    assert a["donnees"]["objet"] == actions._cite(DEMANDES[lg]) and a["donnees"]["montant_estime"] == 450000
    assert j["langue"] == langue  # the language of the request, not of the one-word answer


def test_nature_apres_question_scenario_complet(c):
    j = chat(c, "Ajoute au plan le projet « Test fusion », 450 000 DT", "nat-1")
    assert j["intention"] == "action_incomplete" and "nature" in j["reponse"].lower()
    j = chat(c, "travaux", "nat-1")
    a = j["action_proposee"]
    assert a["donnees"]["procedure_prevue"] == "simplifiee" and a["donnees"]["objet"] == "Test fusion"
    assert c.post("/api/marches/admin/executer-action", json={"action_id": a["id"]}, headers=ADMIN).status_code == 200
    assert c.post(f"/api/marches/admin/revenir/{a['id']}", headers=ADMIN).status_code == 200


def test_nature_seule_sans_demande_en_attente(c):
    # one try: another message drops the pending request; another conversation never completes it
    chat(c, DEMANDES["fr"], "nat-2")
    assert chat(c, "travaux", "nat-autre")["intention"] != "action_proposee"
    chat(c, "Bonjour", "nat-2")
    assert chat(c, "travaux", "nat-2")["intention"] != "action_proposee"


def test_nature_apres_question_role_lecture_seule(c):
    chat(c, DEMANDES["fr"], "nat-3")
    j = chat(c, "travaux", "nat-3", role="dg")
    assert j["intention"] == "lecture_seule" and j["action_proposee"] is None


# ---------------------------------------------------------------- 2. procedure of the added plan line (thresholds engine)
@pytest.mark.parametrize("montant, attendu, tranche", [("450 000", "Procédure simplifiée (Art. 50)", "simplifiee"),
                                                       ("650 000", "Appel d'offres (Art. 41)", "appel_offres"),
                                                       ("150 000", "Consultation (Art. 5)", "consultation")])
def test_ligne_ajoutee_au_plan_porte_la_procedure_du_moteur(c, montant, attendu, tranche):
    from app.marches.rules import seuils
    assert seuils.recommander_procedure("travaux", float(montant.replace(" ", ""))).resultat["procedure"] == tranche
    j = chat(c, f"Ajoute au plan le projet « Test fusion », {montant} DT TTC, travaux", f"proc-{tranche}")
    a = j["action_proposee"]
    assert a["donnees"]["procedure_prevue"] == tranche
    assert c.post("/api/marches/admin/executer-action", json={"action_id": a["id"]}, headers=ADMIN).status_code == 200
    p = c.get(f"/api/marches/planning?annee={a['donnees']['mois_lancement'][:4]}").json()
    ids = [o["id"] for o in p["occupations"] if o["source"] == "saisie"]
    assert len(ids) == 1 and ids[0].endswith("— " + attendu) and "(AO)" not in ids[0], ids
    assert next(o for o in p["occupations"] if o["source"] == "saisie")["tranche"] == tranche
    assert c.post(f"/api/marches/admin/revenir/{a['id']}", headers=ADMIN).status_code == 200
    p = c.get(f"/api/marches/planning?annee={a['donnees']['mois_lancement'][:4]}").json()
    assert not [o for o in p["occupations"] if o["source"] == "saisie"]


# ---------------------------------------------------------------- 3. objet: never the whole sentence nor a truncated one
from app.marches import intent_router as ir, textes  # noqa: E402

PLANIFIER_SANS_OBJET = {
    "fr": ("Planifie un projet de travaux à 450 000 DT TTC", "Projet de travaux (450 000 DT)", "Objet non précisé"),
    "ar": ("متى يتم الإعلان عن مشروع أشغال بقيمة 450 000 دينار؟", "مشروع أشغال (450 000 د)", "لم يتم تحديد الموضوع"),
    "tn": ("وقتاش نبرمجو مشروع أشغال بـ 450 ألف دينار", "مشروع أشغال (450 000 د)", "الموضوع ما تحددش"),
    "en": ("When should we launch the works project for 450,000 DT incl. VAT?", "Works project (450 000 DT)",
           "Subject not given"),
}


@pytest.mark.parametrize("lg", list(PLANIFIER_SANS_OBJET))
def test_planifier_sans_objet_titre_neutre_signale(c, lg):
    q, neutre, avis = PLANIFIER_SANS_OBJET[lg]
    j = chat(c, q, None, role=None)
    assert j["intention"] == "planifier" and j["parametres"]["objet"] is None
    assert j["langue"] == {"fr": "fr", "ar": "ar", "tn": "derja_ar", "en": "en"}[lg]
    assert j["planning"]["objet"] == neutre, j["planning"]["objet"]
    entete = j["reponse"].split("\n")[0]
    assert f"« {neutre} »" in entete and avis in j["reponse"]
    assert "أشغال بـ" not in entete and "incl" not in entete and "Planifie" not in entete


@pytest.mark.parametrize("q, objet", [
    ("Planifie le projet « Aménagement de la zone de Sbikha », 450 000 DT TTC", "Aménagement de la zone de Sbikha"),
    ("Planifie un projet, objet : Aménagement de la zone de Sbikha, 450 000 DT TTC, travaux", "Aménagement de la zone de Sbikha"),
    ("Quand lancer le projet de travaux d'aménagement de 450 000 DT TTC ?", "travaux d'aménagement"),
    ("وقتاش نبرمجو مشروع أشغال تهيئة بـ 450 000 دينار", "أشغال تهيئة"),
])
def test_planifier_objet_identifiable_garde(c, q, objet):
    assert ir.objet_projet(q) == objet
    j = chat(c, q, None, role=None)
    assert j["planning"]["objet"] == objet and "Objet non précisé" not in j["reponse"]


AJOUT_SANS_OBJET = {"fr": "Ajoute au plan un projet de travaux à 450 000 DT TTC",
                    "ar": "أضف إلى المخطط مشروع أشغال بـ 450 000 دينار",
                    "tn": "عيشك سجل في المخطط مشروع أشغال متاع 450 ألف دينار",
                    "en": "Add to the plan a works project at 450,000 DT incl. VAT"}


@pytest.mark.parametrize("lg", list(AJOUT_SANS_OBJET))
def test_ajouter_plan_sans_objet_titre_neutre_signale(c, lg):
    j = chat(c, AJOUT_SANS_OBJET[lg], f"obj-{lg}")
    assert j["intention"] == "action_proposee", j["reponse"]
    a, L = j["action_proposee"], actions._l(j["langue"])
    assert L == {"fr": "fr", "ar": "ar", "tn": "derja_ar", "en": "en"}[lg]
    assert a["donnees"]["objet"] == textes.objet_neutre("travaux", 450000, L) and a["donnees"]["nature"] == "travaux"
    assert a["controles"][0] == textes.avis_objet_neutre(L)
    assert "بـ" not in a["donnees"]["objet"] and "incl" not in a["donnees"]["objet"] and "450 000 DT TTC" not in a["titre"]


def test_ajouter_plan_objet_cite_ou_marche_garde(c):
    a = chat(c, "Ajoute au plan le projet « Test fusion », 450 000 DT, travaux", "obj-1")["action_proposee"]
    assert a["donnees"]["objet"] == "Test fusion" and textes.avis_objet_neutre("fr") not in a["controles"]
    a = chat(c, "Ajoute au plan le marché de nettoyage des locaux, 120 000 DT TTC, services", "obj-2")["action_proposee"]
    assert a["donnees"]["objet"] == "nettoyage des locaux"


# ---------------------------------------------------------------- 4. English planning intent
@pytest.mark.parametrize("q", ["Plan a works project at 450,000 DT incl. VAT", "plan a new works project for 450,000 DT",
                               "Please schedule a works project at 450,000 DT incl. VAT",
                               "Could you plan this project: works, 450,000 DT"])
def test_planifier_anglais_imperatif(c, q):
    assert ir.router(q)["intention"] == "planifier"
    j = chat(c, q, None, role=None)
    assert j["intention"] == "planifier" and j["langue"] == "en" and len(j["planning"]["creneaux"]) == 3
    assert j["planning"]["objet"] == "Works project (450 000 DT)" and j["planning"]["tranche"] == "simplifiee"


@pytest.mark.parametrize("q", ["Can I plan a project under the simplified procedure?",
                               "What does the decree say about the annual procurement plan?",
                               "Is the procurement plan published before the call for tenders?",
                               "Who approves the plan of the purchasing commission?",
                               "Does the plan have to be published 30 days before?"])
def test_questions_juridiques_avec_plan_restent_juridiques(q):
    assert ir.router(q)["intention"] != "planifier"


# ---------------------------------------------------------------- 5. zone-critique warning in the language of the answer
@pytest.mark.parametrize("langue, attendu", [("en", "Estimate close to the threshold"), ("fr", "Estimation proche du seuil"),
                                             ("ar", "التقدير قريب من العتبة"), ("derja_ar", "التقدير قريب من العتبة")])
def test_zone_critique_dans_la_langue_de_la_reponse(langue, attendu):
    from datetime import date
    from app.marches import emplacements
    auj = date(2026, 11, 29)
    appels, _ = agent.flux("seuil_procedure", {"montant": 450000, "nature": "travaux", "ttc": True}, "", auj, langue)
    assert any(a["sortie"]["resultat"].get("zone_critique") for a in appels)
    francais = "proche du seuil"
    for msgs in (agent._messages_redaction("q", appels, [], auj, langue),
                 agent._messages_empl("q", appels, [], emplacements.catalogue(appels, auj), langue)):
        tout = msgs[0]["content"] + msgs[1]["content"]
        assert attendu in tout and "{{seuil.zone_borne}}" in msgs[0]["content"]
        assert (francais in tout) == (langue == "fr"), langue


# ---------------------------------------------------------------- 6. derja labels = labels of the front badges in tn
def test_etiquettes_derja_alignees_sur_le_front_tn():
    import json
    from pathlib import Path
    from app.marches import comparatif, emplacements, gabarits
    racine = Path(__file__).resolve().parents[2]
    front = json.loads((racine / "frontend/src/i18n/locales/tn.json").read_text(encoding="utf-8"))
    badges = next(v for v in front.values() if isinstance(v, dict) and "Indicatif" in v)
    lib = emplacements.LIBELLE_ETIQUETTE["derja_ar"]
    for e in ("Indicatif", "Réglementaire", "Contractuel"):
        assert lib[e] == badges[e] and gabarits.charger("derja_ar")["libelles"][e] == f"[{badges[e]}]"
    assert badges["Interne AFI"].startswith(lib["Interne AFI"])  # « داخلي » / « داخلي AFI »: left to Rayan
    assert emplacements.LIBELLE_ETIQUETTE["ar"]["Indicatif"] == "استرشادي"  # Arabic unchanged
    assert "[استرشادي]" not in (racine / "backend/app/marches/templates/derja_ar.yaml").read_text(encoding="utf-8")
    assert "[استرشادي]" not in str(comparatif.T["tn"]) and "[للتوجيه]" in str(comparatif.T["tn"])
    assert "[استرشادي]" not in actions.T["derja_ar"]["c_creneau"] + actions.T["derja_ar"]["c_offre_ecart"]
    descriptions_tn = [v[1] for v in textes.DESCRIPTIONS.values()]
    assert not [d for d in descriptions_tn if "[استرشادي]" in d] and any("[للتوجيه]" in d for d in descriptions_tn)
    assert any("[استرشادي]" in v[0] for v in textes.DESCRIPTIONS.values())  # ar unchanged


def test_planifier_et_ajout_au_plan_en_derja_disent_lil_tawjih(c):
    j = chat(c, "وقتاش نبرمجو مشروع أشغال تهيئة بـ 450 000 دينار", None, role=None)
    assert j["langue"] == "derja_ar" and "[للتوجيه]" in j["reponse"] and "[استرشادي]" not in j["reponse"]
    j = chat(c, "عيشك سجل في المخطط مشروع أشغال متاع 450 ألف دينار", "tn-lab")
    tout = "\n".join(j["action_proposee"]["controles"])
    assert "[للتوجيه]" in tout and "[استرشادي]" not in tout


# ---------------------------------------------------------------- 7. tranche commission label: no tag, fluent; in /simuler-seuil
def test_libelle_commission_tranche_sans_etiquette():
    for lg, t in agent.COMMISSION_TRANCHE_TXT.items():
        assert "[" not in t and "Interne" not in t and "داخلي" not in t and "internal" not in t, (lg, t)
    assert set(agent.COMMISSION_TRANCHE_TXT) == {"fr", "ar", "derja_ar", "en"}


@pytest.mark.parametrize("langue, cle", [("fr", "fr"), ("ar", "ar"), ("tn", "derja_ar"), ("en", "en")])
def test_simuler_seuil_libelle_commission_de_la_tranche(c, langue, cle, monkeypatch):
    j = c.post("/api/marches/simuler-seuil", json={"nature": "travaux", "montant": 350000, "procedure_choisie": "appel_offres",
                                                   "langue": langue}).json()
    assert j["verification"]["resultat"]["statut"] == "non_recommande" and j["commission_de_la_tranche"] is True
    assert j["commission_de_la_tranche_libelle"] == agent.COMMISSION_TRANCHE_TXT[cle]
    assert j["commission_de_la_tranche_libelles"]["tn"] == agent.COMMISSION_TRANCHE_TXT["derja_ar"]
    assert set(j["commission_de_la_tranche_libelles"]) == {"fr", "ar", "tn", "en"}
    # same computation as the chat
    monkeypatch.setattr(agent, "_client_llm", lambda *a, **k: None)  # deterministic template answer
    s = agent.repondre("Travaux de 350 000 DT TTC en appel d'offres : est-ce conforme aux seuils ?", llm=None)["seuil"]
    assert s["commission_de_la_tranche"] is True and s["commission_de_la_tranche_libelle"] == agent.COMMISSION_TRANCHE_TXT["fr"]


def test_simuler_seuil_sans_commission_de_la_tranche(c):
    j = c.post("/api/marches/simuler-seuil", json={"nature": "travaux", "montant": 350000, "procedure_choisie": "simplifiee"}).json()
    assert j["commission_de_la_tranche"] is False and j["commission_de_la_tranche_libelle"] is None
    assert j["commission_de_la_tranche_libelles"] is None


# ---------------------------------------------------------------- 8. French left in ar / tn
@pytest.fixture
def sans_llm(monkeypatch):
    from app.marches import llm
    from app.marches.llm import LLMIndisponible

    def indisponible(*a, **k):
        raise LLMIndisponible("test")
    monkeypatch.setattr(llm, "client", indisponible)


@pytest.mark.parametrize("langue, delai", [("fr", "90 jours"), ("ar", "90 يوماً")])
def test_analyse_document_duree_et_mention_localisees(c, sans_llm, langue, delai):
    j = c.post(f"/api/marches/documents/analyser?exemple=cdc_anomalies.pdf&langue={langue}").json()
    assert next(v for v in j["valeurs"] if v["champ"] == "delai")["valeur"] == delai
    d2 = next(x for x in j["controles"] if x["code"] == "delai_penalites")["message"]
    assert f"({delai})" in d2 and (langue == "fr" or "jours" not in d2)
    assert j["mention"] == "PROJET À VALIDER" and set(j["mentions"]) == {"fr", "ar", "tn", "en"}
    assert j["mentions"]["ar"] == textes.MENTIONS_DOCUMENT["ar"] and "AFI-Pilot" in j["avertissements"]["tn"]


def test_formater_duree():
    from app.marches.emplacements import formater
    assert formater("90 jours", "duree", "ar") == "90 يوماً" and formater("90 jours", "duree", "derja_ar") == "90 يوم"
    assert formater("90 jours", "duree", "en") == "90 days" and formater("90 jours", "duree", "fr") == "90 jours"
    assert formater("12 mois", "duree", "ar") == "12 شهرا" and formater("3 mois", "duree", "en") == "3 months"
    assert formater("deux semaines", "duree", "ar") == "deux semaines"  # unknown form: kept as read


def test_comparatif_mentions_localisees(c):
    offres = {"offres": [{"soumissionnaire": "A", "montant_ttc": 100000, "conforme": True},
                         {"soumissionnaire": "B", "montant_ttc": 60000, "conforme": True}], "langue": "ar", "base": "ttc"}
    r = c.post("/api/marches/offres/comparer", json=offres)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["mentions"]["ar"] == "مشروع للمصادقة" and j["mentions"]["en"] == "DRAFT FOR VALIDATION"


@pytest.mark.parametrize("initial, nouveau, nature, codes", [
    (1_000_000, 1_230_000, False, ["avis_variation", "hausse", "art87"]),
    (1_000_000, 750_000, False, ["avis_variation", "baisse", "art87"]),
    (1_000_000, 1_100_000, False, ["dans_limite", "art87"]),
    (1_000_000, 1_100_000, True, ["avis_nature", "dans_limite", "art87"])])
def test_avenant_suites_a_donner_en_quatre_langues(c, initial, nouveau, nature, codes):
    j = c.post("/api/marches/avenant", json={"montant_initial": initial, "montant_nouveau": nouveau,
                                            "changement_nature": nature}).json()
    r = j["resultat"]
    assert r["actions_codes"] == codes and r["actions_messages"]["fr"] == r["actions"]
    for lg in ("ar", "tn", "en"):
        assert len(r["actions_messages"][lg]) == len(r["actions"])
    for lg in ("ar", "tn"):
        tout = " ".join(r["actions_messages"][lg])
        assert not [w for w in ("Préparer", "titulaire", "cahier", "commission", "Art.") if w in tout], tout
    if codes[0] == "avis_variation":
        assert "+23 %" in r["actions_messages"]["ar"][0] if nouveau == 1_230_000 else "-25 %" in r["actions_messages"]["en"][0]


@pytest.mark.parametrize("lg, langue", [("fr", "fr"), ("ar", "ar"), ("tn", "derja_ar"), ("en", "en")])
def test_chat_avertissements_dans_la_langue_de_la_reponse(c, lg, langue, monkeypatch):
    j = chat(c, AJOUT_SANS_OBJET[lg], f"av-{lg}")
    assert j["action_proposee"] and agent.AVERT_TXT["proposition_stockee"][langue] in j["avertissements"]
    if lg != "fr":
        assert not [a for a in j["avertissements"] if "Proposition stockée" in a]
    from app.marches.llm import LLMIndisponible

    def indisponible(*a, **k):
        raise LLMIndisponible("hors ligne")
    from app.marches import llm
    monkeypatch.setattr(agent, "_client_llm", _VRAI_CLIENT_LLM)  # the real one, with no LLM reachable
    monkeypatch.setattr(llm, "client", indisponible)
    q = {"fr": "Quel est le délai de l'avis de la commission de contrôle ?", "ar": "ما هو أجل رأي لجنة مراقبة الصفقات ؟",
         "tn": "قداش أجل رأي لجنة مراقبة الصفقات ؟", "en": "What is the deadline for the opinion of the control committee?"}[lg]
    j = chat(c, q, None, role=None)
    attendus = {agent.avert_txt("llm_indisponible", j["langue"], e="hors ligne"), agent.avert_txt("llm_absent", j["langue"])}
    assert attendus & set(j["avertissements"]), j["avertissements"]
    if j["langue"] not in ("fr", "arabizi"):
        assert not [a for a in j["avertissements"] if "LLM indisponible" in a]



def test_scenario_24_imprimantes_dans_les_trois_langues(c):
    s = next(x for x in c.get("/api/marches/demo-scenarios").json() if x["id"] == 24)
    assert "imprimantes" in s["payload"]["message"]
    for lg in ("ar", "tn"):
        m = s["messages"][lg]
        assert "طابعة" in m and "حاسوب" not in m, m
        j = chat(c, m, f"s24-{lg}")
        assert j["intention"] == "action_proposee" and j["action_proposee"]["donnees"]["nature"] == "tic"
        assert j["action_proposee"]["donnees"]["objet"] == "اقتناء 20 طابعة"


def test_simuler_seuil_langue_optionnelle(c):
    j = c.post("/api/marches/simuler-seuil", json={"nature": "travaux", "montant": 350000,
                                                   "procedure_choisie": "appel_offres"}).json()
    assert j["commission_de_la_tranche_libelle"] == agent.COMMISSION_TRANCHE_TXT["fr"]
    schema = c.get("/openapi.json").json()["components"]["schemas"]["SimulationSeuil"]
    assert "langue" not in schema.get("required", [])
