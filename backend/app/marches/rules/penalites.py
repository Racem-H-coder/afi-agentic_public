"""Late-delivery penalties (غرامات التأخير) — AFI note + CCAG/CCAP of the contract."""
from fractions import Fraction

from app.marches.models import ResultatRegle, dt, source_decret

PLAFOND_PCT = 5  # Art. 171: 5 % of the final amount « tant qu'il n'y est pas dérogé par les cahiers des charges »
FONDEMENTS = [
    {"texte": "Décret 2014-1039, Art. 171", "etiquette": "Réglementaire",
     "contenu": "Plafond 5 % du montant définitif sauf dérogation du cahier des charges ; sans mise en demeure."},
    {"texte": "Note AFI « غرامات التأخير »", "etiquette": "Interne AFI",
     "contenu": "Taux fixé dans le marché (1/400, 1/600, 1/1000…) × montant HTVA par jour ; plafond 5 % du montant final HTVA."},
    {"texte": "Marché / CCAP", "etiquette": "Contractuel", "contenu": "Taux journalier et éventuelle dérogation au plafond."},
]


def _millimes(x: Fraction) -> float:
    return round(float(x), 3)


def calculer_penalites(montant_ht: float, taux: str | Fraction, jours_retard: int,
                       montant_final_ht: float | None = None,
                       montant_partie_ht: float | None = None,
                       plafond_pct: float = PLAFOND_PCT) -> ResultatRegle:
    """taux e.g. "1/1000". montant_partie_ht: amount of the late part only (partial delay case).

    TODO(confirm with CCAP): for a partial delay, the base is assumed to be the late part's amount;
    the 5 % cap always applies to the final amount of the whole contract.
    """
    if jours_retard < 0:
        raise ValueError("jours_retard doit être ≥ 0")
    t = Fraction(taux)
    base = Fraction(str(montant_partie_ht if montant_partie_ht is not None else montant_ht))
    final = Fraction(str(montant_final_ht if montant_final_ht is not None else montant_ht))
    brut = base * t * jours_retard
    plafond = final * Fraction(str(plafond_pct)) / 100
    retenu = min(brut, plafond)
    cas = "partie des travaux" if montant_partie_ht is not None else "ensemble du marché"
    return ResultatRegle(
        resultat={"penalites_calculees": _millimes(brut), "plafond": _millimes(plafond),
                  "penalites_retenues": _millimes(retenu), "plafonnees": brut > plafond, "cas": cas,
                  "fondements": FONDEMENTS,
                  "plafond_pct": plafond_pct,
                  "rappels": ["Applicables sans mise en demeure préalable (Art. 171).",
                              "N'empêchent ni la réclamation de dommages pour le préjudice, "
                              "ni la résiliation du marché par l'AFI."]},
        formule=(f"min({dt(_millimes(base))} × {t} × {jours_retard} j = {dt(_millimes(brut))} ; "
                 f"{plafond_pct:g} % × {dt(_millimes(final))} = {dt(_millimes(plafond))}) = {dt(_millimes(retenu))} DT HT"
                 ),
        entrees={"montant_ht": montant_ht, "taux": str(t), "jours_retard": jours_retard,
                 "montant_final_ht": montant_final_ht, "montant_partie_ht": montant_partie_ht,
                 "plafond_pct": plafond_pct},
        source=source_decret("171"), etiquette="Contractuel")
