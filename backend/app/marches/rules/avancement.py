"""Progress analysis of a marché in execution: physical progress vs elapsed contractual time.

Pure function. Linear projection at the observed pace [Indicatif]; projected penalties through
penalites.calculer_penalites (Art. 171 cap) when the amount and the rate are known; actions to PROPOSE, never
decided. Verified in the decree: Art. 83 (an execution period is changed only by an avenant after the opinion of the
competent control commission), Art. 86 (compensation of a delay attributable to the buyer, under the specifications),
Art. 171 (penalties without formal notice, 5 % cap). Service orders and suspensions are not in the decree: CCAG /
CCAP of the marché [Contractuel].
"""
import math

from app.marches.models import ResultatRegle, Source
from app.marches.rules import penalites

# ponytail: risk bands of the tool on the performance index (progress / elapsed time), not regulatory; AFI to validate
SEUIL_FAIBLE, SEUIL_MODERE = 0.9, 0.75
SOURCE = Source(texte="Analyse d'avancement — projection linéaire au rythme constaté (outil AFI-Pilot)")
OPTIONNELS = ["delai_contractuel_jours", "montant_ht", "taux"]

# action code -> (label, article or None). Proposals only: the contracting authority decides.
ACTIONS = {
    "suivi_rapproche": ("Indicatif", None),
    "planning_rattrapage": ("Contractuel", None),
    "ordre_service": ("Contractuel", None),
    "verifier_suspension": ("Contractuel", None),
    "retard_imputable_acheteur": ("Réglementaire", "86"),
    "avenant_delai": ("Réglementaire", "83"),
    "penalites": ("Réglementaire", "171"),
    "suivi_normal": ("Indicatif", None),
}


def analyser_avancement(pct_realise: float, pct_delai_ecoule: float, delai_contractuel_jours: int | None = None,
                        montant_ht: float | None = None, taux: str | None = None) -> ResultatRegle:
    """pct in [0, 100] for the progress, > 0 for the elapsed time (> 100 = contractual period exceeded).
    Projected penalties (Art. 171 cap) on the projected delay when the period, the amount and the rate are known."""
    if not 0 <= pct_realise <= 100 or not 0 < pct_delai_ecoule <= 1000:
        raise ValueError("pourcentages hors bornes")
    indice = round(pct_realise / pct_delai_ecoule, 2)
    r = {"pct_realise": pct_realise, "pct_delai_ecoule": pct_delai_ecoule,
         "ecart_points": round(pct_delai_ecoule - pct_realise, 1), "indice": indice,
         "en_retard": pct_realise < pct_delai_ecoule, "delai_depasse": pct_delai_ecoule > 100 and pct_realise < 100,
         "duree_projetee_pct": round(100 * pct_delai_ecoule / pct_realise, 1) if pct_realise else None}
    if delai_contractuel_jours and pct_realise:
        duree = math.ceil(delai_contractuel_jours * pct_delai_ecoule / pct_realise - 1e-9)
        r.update(delai_contractuel_jours=delai_contractuel_jours,
                 jours_ecoules=round(delai_contractuel_jours * pct_delai_ecoule / 100),
                 duree_projetee_jours=duree, retard_projete_jours=max(0, duree - delai_contractuel_jours))
    pen = None
    if r.get("retard_projete_jours") and montant_ht and taux:
        pen = penalites.calculer_penalites(montant_ht, taux, r["retard_projete_jours"]).model_dump(mode="json")
    r["penalites"] = pen
    r["manquants"] = [k for k, v in zip(OPTIONNELS, (delai_contractuel_jours, montant_ht, taux)) if not v]
    plafonnees = bool(pen and pen["resultat"]["plafonnees"])
    if not r["en_retard"]:
        niveau = "faible"
    elif r["delai_depasse"] or plafonnees or indice < SEUIL_MODERE:
        niveau = "eleve"
    else:
        niveau = "modere" if indice < SEUIL_FAIBLE else "faible"
    codes = (["suivi_rapproche", "planning_rattrapage", "ordre_service", "verifier_suspension",
              "retard_imputable_acheteur", "avenant_delai", "penalites"] if r["en_retard"] else ["suivi_normal"])
    r.update(niveau_risque=niveau, actions=[{"code": c, "etiquette": ACTIONS[c][0], "article": ACTIONS[c][1]}
                                            for c in codes],
             hypothese="rythme d'avancement constant jusqu'à la fin (projection linéaire)",
             seuils_risque={"faible_si_indice_au_moins": SEUIL_FAIBLE, "modere_si_indice_au_moins": SEUIL_MODERE})
    formule = f"indice = {pct_realise:g} / {pct_delai_ecoule:g} = {indice:g}"
    if r.get("duree_projetee_jours") is not None:
        formule += (f" ; durée projetée = {delai_contractuel_jours} × {pct_delai_ecoule:g} / {pct_realise:g} = "
                    f"{r['duree_projetee_jours']} j ; retard projeté = {r['retard_projete_jours']} j")
    return ResultatRegle(resultat=r, formule=formule,
                         entrees={"pct_realise": pct_realise, "pct_delai_ecoule": pct_delai_ecoule,
                                  "delai_contractuel_jours": delai_contractuel_jours, "montant_ht": montant_ht,
                                  "taux": taux},
                         source=SOURCE, etiquette="Indicatif")
