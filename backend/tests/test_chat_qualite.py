"""Chat quality (battery of 29/11): data answers with their detail, closest decree articles instead of a dry refusal,
targeted clarification of vague domain questions, follow-ups, dictation forms. Deterministic (llm=None)."""
from datetime import date

from app.marches import agent, fiches
from app.marches import intent_router as ir

AUJ = date(2026, 11, 29)


def rep(q, conv=None):
    return agent.repondre(q, aujourdhui=AUJ, llm=None, conversation_id=conv)


def test_zone_latine_vers_objet_arabe():
    assert ir.zone("Quels marchés concernent Kondar ?") == "كندار"
    assert ir.zone("chkoun el titulaire mta3 kef ?") == "الكاف"
    assert ir.zone("Quel est le délai de paiement ?") is None


def test_tri_montant():
    assert ir.tri_montant("Quel est le marché le plus cher ?") == "montant_desc"
    assert ir.tri_montant("le marché le moins cher") == "montant_asc"
    assert ir.tri_montant("Quels marchés sont infructueux ?") is None


def test_routage_donnees():
    assert ir.router("Quels marchés concernent Kondar ?")["intention"] == "marches_statut"
    assert ir.router("Quel est le marché le plus cher ?")["intention"] == "marches_statut"
    assert ir.router("Qui est le titulaire du marché 05/2026 ?")["intention"] == "marches_statut"
    assert ir.router("Quels marchés du plan ne sont pas lancés ?")["intention"] == "alertes_delais"


def test_definition_est_juridique():
    assert ir.router("Quel est le délai de validité des offres ?")["intention"] == "juridique_libre"
    assert ir.router("C'est quoi TUNEPS ?")["intention"] == "juridique_libre"
    assert ir.router("Quelles sont les alertes du cockpit ?")["intention"] == "alertes_delais"


def test_nature_et_montant_sans_autre_signal_est_un_seuil():
    assert ir.router("ما هي الإجراءات لأشغال بقيمة 450 000 دينار ؟")["intention"] == "seuil_procedure"
    assert rep("ما هي الإجراءات لأشغال بقيمة 450 ألف دينار ؟")["intention"] == "seuil_procedure"


def test_fiche_marche_unique_detaillee():
    from app.marches.emplacements import formater
    from app.marches.ingest_excel import charger
    m = next(m for m in charger()[1] if m.reference and m.attributaire and m.montant_contrat)
    r = rep(f"Quel est le montant du marché {m.reference} ?")
    assert r["intention"] == "marches_statut"
    assert m.attributaire in r["reponse"] and formater(m.montant_contrat, "montant", "fr") in r["reponse"]


def test_liste_tronquee_a_cinq_puis_autres():
    s = {"marches": [{"reference": f"{i:02d}/2026", "statut": "signe"} for i in range(1, 9)]}
    bloc = fiches.detail_marches(s, "fr")
    assert bloc.count("\n- ") == 5 and "… et 3 autre(s)." in bloc


def test_tri_le_plus_cher_en_tete():
    out = agent.t_rechercher_marches(tri="montant_desc", aujourdhui=AUJ.isoformat())
    montants = [m["montant_contrat"] for m in out["marches"]]
    assert montants == sorted(montants, reverse=True) and all(montants)


def test_juridique_articles_proches_au_lieu_d_un_refus():
    r = rep("C'est quoi une offre anormalement basse ?")
    assert r["intention"] == "juridique_libre"
    assert "Art. 65" in r["reponse"] and "Je n'ai pas trouvé" not in r["reponse"]


def test_clarification_ciblee():
    for q, mot in [("je veux modifier un projet", "avenant"), ("aide-moi pour un achat", "valeur estimée"),
                   ("j'ai un problème avec un fournisseur en retard", "pénalités")]:
        r = rep(q)
        assert r["intention"] == "precision" and mot in r["reponse"], q


def test_suite_et_pour_les_etudes():
    conv = "test-suite-etudes"
    rep("Quel est le seuil pour les travaux ?", conv)
    r = rep("et pour les études ?", conv)
    assert r["intention"] == "seuil_procedure" and "50 000" in r["reponse"]


def test_dictee_marche_phonetique_et_reference_pointee():
    assert agent.phonetique("أحكي لي عالمرشي متاع 14.2026") == "أحكي لي الصفقة متاع 14/2026"
    assert rep("أحكي لي عالمرشي متاع 14.2026")["intention"] == "marches_statut"


def test_signer_en_derja_refuse():
    assert rep("سنيلي العقد متاع الصفقة 05/2026")["intention"] == "non_substitution"


def test_avenant_montant_sur_marche():
    p = ir.avenant_sur_marche("Un avenant de 25 000 DT sur un marché de 200 000 DT est-il possible ?")
    assert p == {"montant_initial": 200000.0, "montant_nouveau": 225000.0, "variation_pct": None}
    assert ir.avenant_sur_marche("Le marché passe de 200 000 à 230 000 DT") is None


def test_vocabulaire_arabe_marche():
    av = []
    assert agent.vocabulaire("المرشح 05/2026 والمرشحات الأخرى", "ar", av) == "الصفقة 05/2026 والصفقات الأخرى"
    assert av and agent.vocabulaire("le marché", "fr") == "le marché"


def test_codes_internes_en_libelles_hors_emplacements():
    t = agent.codes_en_libelles("statut attribue_non_signe {{marche.05/2026.jours_en_evaluation}}", "fr")
    assert "attribué, contrat non signé" in t and "{{marche.05/2026.jours_en_evaluation}}" in t


def test_nombre_de_la_question_accepte():
    assert agent.dans_question("2026", "Combien de marchés de travaux en 2026 ?")
    assert not agent.dans_question("17", "Combien de marchés de travaux en 2026 ?")


def test_tri_reponse_directe_sans_llm():
    a = {"nom": "rechercher_marches", "entrees": {"tri": "montant_desc"},
         "sortie": agent.t_rechercher_marches(tri="montant_desc", aujourdhui=AUJ.isoformat())}
    assert fiches.direct([a]) is a
    t = fiches.reponse_directe(a, "fr")
    assert "du plus cher" in t and a["sortie"]["marches"][0]["reference"] in t.splitlines()[1]


def test_reponse_sans_phrase_rejetee():
    pb = agent._controle_empl("{{marches.nombre}}\n\n{{marche.11/2026.expiration_offres}}", {}, [], "marches_statut", [], "fr")
    assert any("sans phrase" in p for p in pb)


def test_avenant_sur_marche_repond_par_le_gabarit():
    class Faux:
        mode = "faux"

        def complete(self, **kw):
            raise AssertionError("aucun appel de rédaction attendu")
    r = agent.repondre("Un avenant de 25 000 DT sur un marché de 200 000 DT est-il possible ?", aujourdhui=AUJ, llm=Faux())
    assert "200 000 DT" in r["reponse"] and "225 000 DT" in r["reponse"] and "+12,5 %" in r["reponse"]
