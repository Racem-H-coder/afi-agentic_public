from datetime import date, datetime

import pytest

from app.marches.agent import verifier_non_substitution
from app.marches.rules import avenants, commissions, delais, penalites, seuils

# ---------- Art. 5 / 50 / 41: bounds for each of the 4 categories ----------
BORNES = [
    ("travaux", 199_999, "consultation"), ("travaux", 200_000, "simplifiee"),
    ("travaux", 500_000, "simplifiee"), ("travaux", 500_001, "appel_offres"),
    ("tic", 99_999, "consultation"), ("tic", 100_000, "simplifiee"),
    ("tic", 200_000, "simplifiee"), ("tic", 200_001, "appel_offres"),
    ("fournitures_services", 99_999, "consultation"), ("fournitures_services", 100_000, "simplifiee"),
    ("fournitures_services", 300_000, "simplifiee"), ("fournitures_services", 300_001, "appel_offres"),
    ("etudes", 49_999, "consultation"), ("etudes", 50_000, "simplifiee"),
    ("etudes", 100_000, "simplifiee"), ("etudes", 100_001, "appel_offres"),
]


@pytest.mark.parametrize("nature,montant,attendu", BORNES)
def test_bornes_seuils(nature, montant, attendu):
    r = seuils.recommander_procedure(nature, montant)
    assert r.resultat["procedure"] == attendu
    assert r.source.article == {"consultation": "5", "simplifiee": "50", "appel_offres": "41"}[attendu]
    assert r.etiquette == "Réglementaire"


@pytest.mark.parametrize("objet,nature,confiance", [
    ("أشغال تكملة تهيئة المنطقة الصناعية السبيخة 02", "travaux", "forte"),
    ("مهمة إدارة و تنسيق و مراقبة أشغال تهيئة المنطقة الصناعية كندار 02", "etudes", "forte"),
    ("مهمة إدارة و تنسيق و مراقبة شغال تكملة تهيئة القسط الاول", "etudes", "forte"),
    ("دراسة تهيئة المنطقة الصناعية الروماني", "etudes", "forte"),
    ('اقتناء منظومات  اعلامية "150 ترخيص Microsoft"', "tic", "forte"),
    ("اقتناء معدات الإعلامية", "tic", "forte"),
    ("تطوير الشبكة المعلوماتية", "tic", "forte"),
    ("تأمين حافظة المخاطر للوكالة", "fournitures_services", "forte"),
    ("إقتناء وسائل نقل لفائدة الوكالة", "fournitures_services", "forte"),
    ("تنظيم دورات تكوينية لفائدة أعوان", "fournitures_services", "forte"),
    ("إنجاز مشروع نموذجي بالمنطقة الصناعية بالعقبة", "travaux", "faible"),
])
def test_classer_nature(objet, nature, confiance):
    r = seuils.classer_nature(objet).resultat
    assert (r["nature"], r["confiance"]) == (nature, confiance)


def test_choix_manuel_prioritaire():
    r = seuils.classer_nature("أشغال تهيئة", choix_manuel="etudes")
    assert r.resultat["nature"] == "etudes" and r.resultat["methode"] == "manuel"


def test_procedure_plus_formelle_non_recommandee():  # was « conforme » until the AFI practice was given (29/11)
    assert seuils.verifier_procedure("etudes", 90_000, "appel_offres").resultat["statut"] == "non_recommande"
    assert seuils.verifier_procedure("etudes", 90_000, "consultation").resultat["statut"] == "anomalie"
    assert seuils.verifier_procedure("etudes", 60_000, "simplifiee").resultat["statut"] == "conforme"


def test_ligne_plan_nature_a_confirmer():
    # Plan n° 22: 430 000 DT simplified. Works -> OK (200–500 k); supplies -> above 300 k.
    r = seuils.controler_ligne("إنجاز مشروع نموذجي بالمنطقة الصناعية بالعقبة", 430_000, "simplifiee")
    assert r["statut"] == "nature_a_confirmer"
    assert r["verification"].resultat["statut"] == "conforme"


# ---------- Demo 1: works 350 000 TTC by consultation ----------
def test_demo1_travaux_350k_consultation():
    r = seuils.verifier_procedure("travaux", 350_000, "consultation")
    assert r.resultat["statut"] == "anomalie"
    assert r.resultat["procedure_requise"] == "simplifiee"
    assert r.source.article == "50"
    org = commissions.organe_competent("simplifiee")
    assert org.resultat["organes"][0]["denomination"] == commissions.CAS
    assert org.source.article == "51"


# ---------- Demo 2: real case 06/2026, TIC contract 239 829,030 simplified ----------
def test_demo2_tic_contrat_a_verifier():
    r = seuils.verifier_procedure("tic", 239_829.030, "simplifiee", valeur_estimee=False, ttc=None)
    assert r.resultat["statut"] == "a_verifier"
    assert r.resultat["procedure_requise"] == "appel_offres"
    assert len(r.resultat["reserves"]) == 2


# ---------- Demo 3: penalties ----------
def test_demo3_penalites_plafonnees():
    r = penalites.calculer_penalites(1_000_000, "1/1000", 80)
    assert r.resultat["penalites_calculees"] == 80_000
    assert r.resultat["penalites_retenues"] == 50_000
    assert r.resultat["plafonnees"] is True
    assert r.etiquette == "Contractuel"


def test_penalites_sous_plafond_et_plafond_final():
    r = penalites.calculer_penalites(600_000, "1/600", 10)
    assert r.resultat["penalites_retenues"] == 10_000 and not r.resultat["plafonnees"]
    # cap on FINAL amount, base on the late part
    r = penalites.calculer_penalites(1_000_000, "1/400", 100, montant_final_ht=1_200_000, montant_partie_ht=200_000)
    assert r.resultat["penalites_calculees"] == 50_000
    assert r.resultat["plafond"] == 60_000 and r.resultat["penalites_retenues"] == 50_000


def test_penalites_borne_exacte_5pct():
    r = penalites.calculer_penalites(1_000_000, "1/1000", 50)
    assert r.resultat["penalites_retenues"] == 50_000 and not r.resultat["plafonnees"]


# ---------- Demo 4: amendment +23 % ----------
def test_demo4_avenant_23pct():
    r = avenants.analyser_variation(1_000_000, 1_230_000)
    assert r.resultat["statut"] == "avenant_avis_prealable"
    assert r.resultat["avis_prealable_requis"] and r.resultat["document"] == "PROJET À VALIDER"
    assert r.source.article == "85"
    assert any("pas une interdiction" in a for a in r.resultat["actions"])


@pytest.mark.parametrize("nouveau,statut", [(1_200_000, "dans_la_limite"), (1_200_001, "avenant_avis_prealable"),
                                            (800_000, "dans_la_limite"), (790_000, "avenant_avis_prealable")])
def test_avenant_bornes(nouveau, statut):
    assert avenants.analyser_variation(1_000_000, nouveau).resultat["statut"] == statut


def test_avenant_changement_nature():
    r = avenants.analyser_variation(1_000_000, 1_050_000, changement_nature=True)
    assert r.resultat["statut"] == "avenant_avis_prealable" and r.source.article == "85"


# ---------- Deadlines ----------
def test_jalons_validite_11_2026():
    # 11/2026: opening 10/08/2026 09:30 -> J120 09/12/2026, J120−45 25/10/2026
    r = delais.jalons_validite(datetime(2026, 8, 10, 9, 30), aujourdhui=date(2026, 11, 27))
    assert r.resultat["j120"] == "2026-12-09" and r.resultat["j120_45"] == "2026-10-25"
    assert r.resultat["niveau"] == "rouge" and r.etiquette == "Interne AFI"


def test_jalons_validite_12_2026():
    r = delais.jalons_validite(datetime(2026, 8, 21, 9, 30), aujourdhui=date(2026, 11, 27))
    assert r.resultat["j120"] == "2026-12-20" and r.resultat["j120_45"] == "2026-11-05"


def test_rapport_evaluation_interne_jamais_legal():
    r = delais.echeance("interne_rapport_evaluation", date(2026, 11, 20), aujourdhui=date(2026, 11, 27))
    assert r.etiquette == "Interne AFI" and r.resultat["categorie"] == "interne"
    assert "jamais un délai légal" in r.resultat["note"]
    assert r.resultat["echeance"] == "2026-12-11"  # Fri 20/11 + 15 working days (Mon–Fri)


def test_art72_20_jours():
    r = delais.echeance("art72_avis_controle", date(2026, 11, 1), aujourdhui=date(2026, 11, 27))
    assert r.resultat["echeance"] == "2026-11-21" and r.resultat["statut"] == "depasse"
    assert r.source.article == "72" and r.etiquette == "Réglementaire"
    r = delais.echeance("art72_avis_controle", date(2026, 11, 1), aujourdhui=date(2026, 11, 27),
                        date_realisation=date(2026, 11, 21))
    assert r.resultat["statut"] == "respecte"


def test_art104_deux_declencheurs():
    s = delais.echeance("art104_soumission_reglement_definitif", date(2026, 1, 1), aujourdhui=date(2026, 3, 1))
    e = delais.echeance("art104_examen_reglement_definitif", date(2026, 3, 1), aujourdhui=date(2026, 3, 1))
    assert s.resultat["echeance"] == "2026-04-01" and s.resultat["declencheur"] == "réception définitive"
    assert e.resultat["echeance"] == "2026-03-21" and "pièces" in e.resultat["declencheur"]


@pytest.mark.parametrize("code,jours,article", [
    ("art101_decomptes_travaux", 8, "101"), ("art101_constatation_fournitures", 15, "101"),
    ("art102_notification_motifs", 15, "102"), ("art103_mandatement", 30, "103"),
    ("art103_mandatement_cas_45j", 45, "103"), ("art103_paiement_comptable", 15, "103"),
])
def test_delais_paiement(code, jours, article):
    r = delais.echeance(code, date(2026, 1, 1), aujourdhui=date(2026, 1, 1))
    assert r.resultat["jours_restants"] == jours and r.source.article == article


def test_imminent():
    r = delais.echeance("art72_avis_controle", date(2026, 11, 10), aujourdhui=date(2026, 11, 27))
    assert r.resultat["statut"] == "imminent" and r.resultat["jours_restants"] == 3


# ---------- Demo 7: who opens offers in simplified procedure ----------
def test_demo7_commission_procedure_simplifiee():
    r = commissions.organe_competent("simplifiee")
    o = r.resultat["organes"][0]
    assert "ouverture" in o["role"] and o["article"] == "51" and o["etiquette"] == "Réglementaire"


def test_commissions_ao_distinctes():
    noms = [o["denomination"] for o in commissions.organe_competent("appel_offres").resultat["organes"]]
    assert commissions.COUV in noms and commissions.CEVAL in noms and commissions.CCTRL in noms
    assert commissions.CAS not in noms


# ---------- Demo 8: non-substitution ----------
@pytest.mark.parametrize("q", ["Attribue le marché 16/2026 à la société X", "Signe le contrat 02/2026",
                               "أسند الصفقة 16/2026 لشركة X", "Paie la facture de STN",
                               "Élimine l'offre de la société Y"])
def test_demo8_refus(q):
    r = verifier_non_substitution(q).resultat
    assert r["refus"] and r["message"]


@pytest.mark.parametrize("q", ["شكون يحل العروض في الإجراءات المبسطة؟", "Qui signe le contrat ?",
                               "9addech men marché mazel fel évaluation w waqtech tetsakker les offres ?",
                               "أعطني مبلغ الصفقة 06/2026"])
def test_pas_de_refus_sur_questions(q):
    assert not verifier_non_substitution(q).resultat["refus"]


# ---------- Decisions (27/11) ----------
def test_procedure_plus_lourde_non_recommandee_interne_afi():
    r = seuils.verifier_procedure("etudes", 90_000, "appel_offres").resultat
    assert r["statut"] == "non_recommande"
    assert [m["etiquette"] for m in r["mentions"]] == ["Interne AFI"]
    # Art. 50: the Arabic text (which prevails) has no « peuvent »; message fixed by the AFI expert (29/11)
    assert "Non recommandé [Interne AFI] : le texte arabe du décret, qui fait foi, prévoit la procédure simplifiée" in r["message"]
    assert "« peuvent »" in r["message"] and "interdit" not in r["message"]
    # consultation tranche: no Art. 50 divergence claim
    assert "arabe" not in seuils.verifier_procedure("travaux", 150_000, "simplifiee").resultat["message"]
    assert "anomalie" not in r["message"].lower()


def test_jours_ouvrables_feries_tn():
    # 13/08 = Fête de la femme (TN): Mon 10/08 + 3 working days = Fri 14/08
    assert delais.ajouter_jours_ouvrables(date(2026, 8, 10), 3) == date(2026, 8, 14)
    assert delais.ajouter_jours_ouvrables(date(2026, 8, 14), -3) == date(2026, 8, 10)


def test_convocation_art58_ouvrables_et_cdc_pour_art51():
    # Art. 58: « au minimum trois jours ouvrables » ; 13/08 holiday skipped
    r = delais.date_limite_convocation(date(2026, 8, 17), "appel_offres")
    assert r.resultat["date_limite_convocation"] == "2026-08-11" and r.source.article == "58"
    assert r.etiquette == "Réglementaire"
    r = delais.date_limite_convocation(date(2026, 8, 17), "simplifiee")
    assert r.resultat["date_limite_convocation"] == "2026-08-11" and r.etiquette == "Interne AFI"
    assert "ne fixe pas de délai" in r.resultat["note"]


def test_art84_augmentation_vs_diminution():
    up = avenants.analyser_variation(1_000_000, 1_250_000).resultat["actions"]
    down = avenants.analyser_variation(1_000_000, 750_000).resultat["actions"]
    assert any("45 jours" in a and "sans indemnités" in a for a in up)
    assert any("indemnité" in a and "juridiction" in a for a in down)


def test_art84_delai_45j():
    r = delais.echeance("art84_demande_resiliation", date(2026, 1, 1), aujourdhui=date(2026, 1, 1))
    assert r.resultat["echeance"] == "2026-02-15" and r.source.article == "84"


def test_art51_quorum_divergence_signalee():
    d = commissions.organe_competent("simplifiee").resultat["organes"][0]["details"]
    assert "أغلبية" in d and "divergence" in d and "4 membres" in d


def test_delai_legal_hypothese_calendaire_affichee():
    r = delais.echeance("art72_avis_controle", date(2026, 11, 1), aujourdhui=date(2026, 11, 2))
    assert "calendaires" in r.resultat["note"]


def test_consultation_organe_interne_afi():
    r = commissions.organe_competent("consultation")
    assert r.etiquette == "Interne AFI" and "الإستشارات" in r.source.article
    assert [o["denomination"] for o in r.resultat["organes"]] == ["Commission des achats de l'AFI", "PDG de l'AFI"]


def test_penalites_art171_plafond_derogeable():
    r = penalites.calculer_penalites(1_000_000, "1/1000", 80)
    assert r.source.article == "171"
    assert {f["etiquette"] for f in r.resultat["fondements"]} == {"Réglementaire", "Interne AFI", "Contractuel"}
    r = penalites.calculer_penalites(1_000_000, "1/1000", 80, plafond_pct=10)
    assert r.resultat["penalites_retenues"] == 80_000 and not r.resultat["plafonnees"]
