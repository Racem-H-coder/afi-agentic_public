"""Art. 84 / 85 / 87: variation in the mass of services and amendments (avenants)."""
from app.marches.models import ResultatRegle, dt, source_decret

SEUIL_ART85_PCT = 20  # trigger for prior opinion of the control commission, NOT a cap


def analyser_variation(montant_initial: float, montant_nouveau: float,
                       changement_nature: bool = False, limite_cdc_pct: float = 20) -> ResultatRegle:
    variation_pct = (montant_nouveau - montant_initial) / montant_initial * 100
    v = abs(variation_pct)  # Art. 85 « زيادة أو نقصان ... يفوق نسبة 20% »: both directions, strict >
    actions, codes = [], []  # codes: the same actions for the texts in ar / tn / en (textes.ACTIONS_AVENANT)
    if v > SEUIL_ART85_PCT or changement_nature:
        article = "85"
        statut = "avenant_avis_prealable"
        motif = "changement de la nature des prestations" if changement_nature and v <= SEUIL_ART85_PCT \
            else f"variation de {variation_pct:+.2f} % > {SEUIL_ART85_PCT} %"
        actions.append(f"Préparer un projet d'avenant ({motif}) et le soumettre à l'avis préalable de la "
                       "commission de contrôle des marchés compétente avant toute mise en œuvre. "
                       "Ce n'est pas une interdiction.")
        codes.append("avis_nature" if changement_nature and v <= SEUIL_ART85_PCT else "avis_variation")
    else:
        article = "84"
        statut = "dans_la_limite"
    if v <= limite_cdc_pct:
        actions.append(f"Variation dans la limite du cahier des charges ({limite_cdc_pct:g} %) : "
                       "le titulaire ne peut s'y opposer (Art. 84).")
        codes.append("dans_limite")
    elif variation_pct > 0:
        actions.append(f"Augmentation au-delà de la limite du cahier des charges ({limite_cdc_pct:g} %) : le "
                       "titulaire peut demander la résiliation sans indemnités, par demande écrite à l'acheteur "
                       "public dans les 45 jours de la réception de l'acte entraînant l'augmentation (Art. 84).")
        codes.append("hausse")
    else:
        actions.append(f"Diminution au-delà de la limite du cahier des charges ({limite_cdc_pct:g} %) : le "
                       "titulaire peut demander soit la résiliation (mêmes conditions), soit une indemnité "
                       "fixée à l'amiable ou par la juridiction compétente (Art. 84).")
        codes.append("baisse")
    actions.append("Toute modification des clauses du marché nécessite un avenant écrit, après accord de "
                   "la commission de contrôle des marchés compétente (Art. 87).")
    codes.append("art87")
    return ResultatRegle(
        resultat={"statut": statut, "variation_pct": round(variation_pct, 2),
                  "avis_prealable_requis": statut == "avenant_avis_prealable", "actions": actions,
                  "actions_codes": codes,
                  "document": "PROJET À VALIDER" if statut == "avenant_avis_prealable" else None},
        formule=f"variation = ({dt(montant_nouveau)} − {dt(montant_initial)}) / {dt(montant_initial)} "
                f"= {variation_pct:+.2f} % ; déclencheur Art. 85 si |variation| > {SEUIL_ART85_PCT} % "
                f"ou changement de nature",
        entrees={"montant_initial": montant_initial, "montant_nouveau": montant_nouveau,
                 "changement_nature": changement_nature, "limite_cdc_pct": limite_cdc_pct},
        source=source_decret(article), etiquette="Réglementaire")
