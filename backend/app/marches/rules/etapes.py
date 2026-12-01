"""Procedure steps (CDC AFI, section V: the 9 phases of the contract life cycle) and next steps of a marché.

Pure functions. Each step carries its actor, its legal basis and, when there is one, its deadline with its label
(Réglementaire / Interne AFI / Contractuel / Indicatif). When the decree sets no deadline, the step says so.
"""
from datetime import date

from app.marches.models import Marche, ResultatRegle, Source
from app.marches.rules import delais

SOURCE_CDC = Source(texte="CDC AFI — Agent IA marchés publics", article="section V (cycle de vie fonctionnel du marché)")
PHASES = range(1, 10)

# Figures used by the steps' texts, as {placeholder: (days, meaning)}: decree values, or the delais engine's
CHIFFRES = {
    "plan_publication_jours": (30, "publication du plan prévisionnel avant le début des procédures"),
    "publicite_ao_jours": (30, "publication de l'avis d'appel d'offres avant la date limite des offres"),
    "publicite_ao_urgence_jours": (15, "délai de publicité réduit en cas d'urgence dûment justifiée"),
    "convocation_jours": (3, "convocation de la commission avant l'ouverture, en jours ouvrables"),
    "rapport_interne_jours": (delais.DELAIS["interne_rapport_evaluation"][0],
                              "délai interne AFI du rapport d'évaluation, en jours ouvrables (note DG, non légal)"),
    "avis_controle_jours": (delais.DELAIS["art72_avis_controle"][0], "avis de la commission de contrôle"),
    "reglement_definitif_jours": (delais.DELAIS["art104_soumission_reglement_definitif"][0],
                                  "soumission du règlement définitif après la réception définitive"),
}
# deadline code -> label
DELAIS_ETAPES = {"aucun": None, "plan_afi": "Interne AFI", "art8_plan": "Réglementaire",
                 "art51_raisonnable": "Réglementaire", "art53_publicite": "Réglementaire",
                 "art58_convocation": "Réglementaire", "cdc_convocation": "Interne AFI",
                 "interne_rapport": "Interne AFI", "art72_avis": "Réglementaire", "j120": "Interne AFI",
                 "art104_reglement": "Réglementaire", "contractuel": "Contractuel"}

# procedure -> phase -> (actor, articles, deadline code). Articles as in the CDC table (section V).
_BESOIN = ("acheteur_public", ["16", "29", "30"], "aucun")
ETAPES = {
    "consultation": {1: ("acheteur_public", [], "plan_afi"), 2: ("acheteur_public", ["5"], "aucun"),
                     3: ("acheteur_public", ["5"], "aucun"), 4: ("acheteur_public", ["5"], "aucun"),
                     5: ("commission_achats_afi", [], "aucun"), 6: ("commission_achats_afi", [], "aucun"),
                     7: ("pdg", [], "aucun"), 8: ("acheteur_public", [], "aucun"),
                     9: ("acheteur_public", [], "contractuel")},
    "simplifiee": {1: ("acheteur_public", ["8"], "art8_plan"), 2: _BESOIN, 3: ("acheteur_public", ["50", "51"], "aucun"),
                   4: ("acheteur_public", ["51"], "art51_raisonnable"),
                   5: ("commission_achats_specifique", ["51"], "cdc_convocation"),
                   6: ("commission_achats_specifique", ["51"], "interne_rapport"), 7: ("acheteur_public", ["51"], "aucun"),
                   8: ("acheteur_public", ["30"], "j120"), 9: ("acheteur_public", ["83", "104"], "art104_reglement")},
    "appel_offres": {1: ("acheteur_public", ["8"], "art8_plan"), 2: _BESOIN, 3: ("acheteur_public", ["41"], "aucun"),
                     4: ("acheteur_public", ["53"], "art53_publicite"),
                     5: ("commission_ouverture", ["58", "59-60"], "art58_convocation"),
                     6: ("commission_evaluation", ["63-67"], "interne_rapport"),
                     7: ("commission_controle", ["70-73"], "art72_avis"), 8: ("acheteur_public", ["30"], "j120"),
                     9: ("acheteur_public", ["83", "104"], "art104_reglement")},
}


def etapes_procedure(procedure: str) -> ResultatRegle:
    etapes = [{"id": str(n), "phase": n, "acteur": a, "articles": arts, "delai": d, "etiquette_delai": DELAIS_ETAPES[d],
               "etiquette": "Réglementaire" if arts else "Interne AFI"}
              for n, (a, arts, d) in ETAPES[procedure].items()]
    return ResultatRegle(
        resultat={"procedure": procedure, "etapes": etapes, "chiffres": CHIFFRES},
        formule="9 phases du cycle de vie (CDC AFI, section V) ; acteur, base et délai par phase pour la procédure",
        entrees={"procedure": procedure}, source=SOURCE_CDC, etiquette="Interne AFI")


def prochaines_etapes(m: Marche, statut: str, auj: date) -> ResultatRegle:
    """What remains to be done for a marché, from its status and milestones in the AFI tracking table."""
    ao = m.nature_ao != "simplifiee"
    proc = "appel_offres" if ao else "simplifiee"
    eval_ = ("commission_evaluation", ["63-67"]) if ao else ("commission_achats_specifique", ["51"])
    ouv = ("commission_ouverture", ["58"]) if ao else ("commission_achats_specifique", ["51"])
    etapes, regles = [], []

    def et(phase, action, acteur, articles=(), echeance=None, etiquette="Réglementaire"):
        etapes.append({"id": str(len(etapes) + 1), "phase": phase, "action": action, "acteur": acteur,
                       "articles": list(articles), "echeance": echeance.isoformat() if echeance else None,
                       "depassee": bool(echeance and echeance < auj), "etiquette": etiquette})

    jal = delais.jalons_validite(m.date_ouverture, auj) if m.date_ouverture else None
    if jal:
        regles.append(jal.model_dump(mode="json"))
    j120 = date.fromisoformat(jal.resultat["j120"]) if jal else None
    j45 = date.fromisoformat(jal.resultat["j120_45"]) if jal else None
    if statut != "infructueux" and any(l.infructueux for l in m.lots):
        et(4, "relance_lots", "acheteur_public", (), None, "Indicatif")
    if statut == "infructueux":
        et(4, "relance", "acheteur_public", (), None, "Indicatif")
    elif statut == "non_lance":
        et(4, "publicite_ao" if ao else "publicite_simplifiee", "acheteur_public", ["53"] if ao else ["51"])
        et(5, "ouverture", *ouv, None, "Réglementaire" if ao else "Interne AFI")
    elif statut == "en_publication":
        conv = delais.date_limite_convocation(m.date_ouverture, proc)
        regles.append(conv.model_dump(mode="json"))
        et(5, "convocation", ouv[0], ouv[1], date.fromisoformat(conv.resultat["date_limite_convocation"]), conv.etiquette)
        et(5, "ouverture", *ouv, m.date_ouverture.date(), "Réglementaire" if ao else "Interne AFI")
    elif statut == "ouvert":
        et(6, "envoi_evaluation", *eval_, None, "Réglementaire")
        et(8, "validite_offres", "acheteur_public", (), j120, "Interne AFI")
    elif statut == "en_evaluation":
        if m.date_envoi_evaluation:
            r = delais.echeance("interne_rapport_evaluation", m.date_envoi_evaluation, auj)
            regles.append(r.model_dump(mode="json"))
            et(6, "rapport_evaluation", *eval_, date.fromisoformat(r.resultat["echeance"]), "Interne AFI")
        else:
            et(6, "rapport_evaluation", *eval_, None, "Interne AFI")
        et(6, "cloture_j120_45", eval_[0], (), j45, "Interne AFI")
        if ao and m.date_soumission_cm and not m.avis_cm:
            r = delais.echeance("art72_avis_controle", m.date_soumission_cm, auj)
            regles.append(r.model_dump(mode="json"))
            et(7, "avis_controle", "commission_controle", ["72"], date.fromisoformat(r.resultat["echeance"]))
        elif ao:
            et(7, "transmission_controle", "acheteur_public", ["70", "72"])
        else:
            et(7, "proposition_attribution", "commission_achats_specifique", ["51"])
        et(7, "decision_ca", "conseil_administration", (), None, "Interne AFI")
        et(8, "signature", "acheteur_public", ["30"], j120, "Interne AFI")
    elif statut == "attribue":
        et(7, "decision_ca", "conseil_administration", (), j120, "Interne AFI")
        et(8, "signature", "acheteur_public", ["30"], j120, "Interne AFI")
    elif statut == "attribue_non_signe":
        if j120 and j120 < auj:
            et(8, "verifier_validite", "acheteur_public", (), j120, "Interne AFI")
            et(8, "signature_apres_verification", "acheteur_public", ["30"])
        else:
            et(8, "signature", "acheteur_public", ["30"], j120, "Interne AFI")
        et(9, "execution", "titulaire", ["83"], None, "Contractuel")
    elif statut == "signe":
        et(9, "execution", "titulaire", ["83"], None, "Contractuel")
        et(9, "paiements", "acheteur_public", ["101-103"])
        et(9, "penalites_avenants", "acheteur_public", ["85", "171"])
        et(9, "reglement_definitif", "acheteur_public", ["104"])
    return ResultatRegle(
        resultat={"reference": m.reference, "statut": statut, "procedure": proc, "etapes": etapes, "chiffres": CHIFFRES,
                  "regles": regles, "filtre": f"reference={m.reference}", "nombre": 1},
        formule="statut et jalons du suivi AFI -> étapes restantes (CDC AFI, section V) ; échéances par le moteur de délais",
        entrees={"reference": m.reference, "statut": statut, "aujourdhui": auj.isoformat()},
        source=SOURCE_CDC, etiquette="Interne AFI")
