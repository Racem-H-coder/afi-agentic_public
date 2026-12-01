"""Criticality of the tracked marchés: a transparent score (sum of documented points), the top N for the cockpit, the
chat and the DG note. Weights are [Indicatif] (set by the tool, to be validated by AFI); the data behind each criterion
comes from the same functions as the alerts (kpis, delais). Nothing here decides anything: it only orders attention."""
from datetime import date

from app.marches import kpis as k
from app.marches.models import Marche, ResultatRegle, Source

PHASES = ("en_evaluation", "attribue_non_signe")
# code -> {condition: points}, "*" = any phase. ponytail: constants, to validate with the AFI (then config.yaml).
# Principle: what can still be acted upon weighs more. An evaluation not closed near / after J120 (offers about to
# lapse, still preventable) outweighs an attributed marché whose J120 has passed (to check against the CDC).
POIDS = {
    "validite_expiree": {"en_evaluation": 50, "attribue_non_signe": 25},
    "validite_rouge": {"en_evaluation": 45, "attribue_non_signe": 30},    # after J120−45, J120 not reached yet
    "validite_orange": {"en_evaluation": 20, "attribue_non_signe": 10},   # after J60
    "attribue_non_signe": {"*": 15},
    "infructueux": {"*": 10},                                             # whole marché or some lots
    "relance": {"2": 5, "3+": 10},                                        # launch n° 2 / n° 3 or more
    "ecart_estimation": {"*": 10},                                        # |attributed − plan estimate| > 20 %
    "delai_interne": {"*": 10},                                           # internal 15 working days report deadline
    "donnees_incoherentes": {"*": 5},                                     # not in the plan, inconsistent dates
}
SEUIL_ECART_PCT = 20
FORMULE = ("score = somme des points des critères satisfaits (validité des offres, attribué non signé, infructuosité, "
           "relances, écart estimation/attribution > 20 %, délai interne dépassé, données incohérentes) ; "
           "égalité : plus de critères, puis échéance J120 la plus proche")
SOURCE = Source(texte="Critères de criticité AFI-Pilot (pondérations indicatives, à valider par l'AFI) sur les données AFI")


def _critere(code: str, points: int, **detail) -> dict:
    return {"code": code, "points": points, "etiquette": "Indicatif", "detail": detail}


def _criteres(m: Marche, statut: str, rap: dict, alertes: dict, auj: date) -> tuple[list[dict], int | None]:
    """-> (criteria satisfied, days before J120 or None)."""
    out, urgence = [], None
    if statut in PHASES and m.date_ouverture:
        from app.marches.rules import delais
        v = delais.jalons_validite(m.date_ouverture, auj).resultat
        urgence = v["jours_avant_j120"]
        code = {"expiree": "validite_expiree", "rouge": "validite_rouge", "orange": "validite_orange"}.get(v["niveau"])
        if code:
            d = {"expiration": v["j120"]}
            d.update(jours_depasses=-urgence) if urgence < 0 else d.update(jours_restants=urgence)
            out.append(_critere(code, POIDS[code][statut], **d))
    if statut == "attribue_non_signe":
        out.append(_critere("attribue_non_signe", POIDS["attribue_non_signe"]["*"]))
    lots_inf = sum(l.infructueux for l in m.lots)
    if m.infructueux or lots_inf:
        out.append(_critere("infructueux", POIDS["infructueux"]["*"], total=m.infructueux,
                            lots_infructueux=lots_inf or None, lots=len(m.lots) or None))
    n = k.numero_relance(m.objet)
    if n > 1:
        out.append(_critere("relance", POIDS["relance"]["2" if n == 2 else "3+"], lancement=n))
    ecart = rap.get("ecart_pct")
    if ecart is not None and abs(ecart) > SEUIL_ECART_PCT:
        out.append(_critere("ecart_estimation", POIDS["ecart_estimation"]["*"], ecart_pct=ecart))
    a = alertes.get((m.reference, "RAPPORT_EVALUATION_INTERNE"))
    if a is not None:
        out.append(_critere("delai_interne", POIDS["delai_interne"]["*"], echeance=a.regle.resultat["echeance"]))
    motifs = []
    if rap.get("plan_numero") is None:
        motifs.append("sans_plan")
    if (m.date_ouverture and m.date_insertion_tuneps and m.date_ouverture.date() < m.date_insertion_tuneps) or (
            m.date_signature_pdg and m.date_ca and m.date_signature_pdg < m.date_ca):
        motifs.append("dates")
    if motifs:
        out.append(_critere("donnees_incoherentes", POIDS["donnees_incoherentes"]["*"], motifs=motifs))
    return out, urgence


def criticite_marches(plan, marches: list[Marche], aujourdhui: date | None = None, limite: int = 5) -> ResultatRegle:
    auj = aujourdhui or date.today()
    rap = {r["reference"]: r for r in k.rapprochement(plan, marches) if r.get("reference")}
    alertes = {(a.reference, a.code): a for a in k.alertes(marches, auj)}
    notes = []
    for m in marches:
        if not m.reference:  # not launched: nothing to rank
            continue
        statut = k.statut_marche(m, auj)
        criteres, urgence = _criteres(m, statut, rap.get(m.reference, {}), alertes, auj)
        if criteres:
            notes.append({"reference": m.reference, "objet": m.objet, "statut": statut,
                          "score": sum(c["points"] for c in criteres), "criteres": criteres, "_urgence": urgence})
    notes.sort(key=lambda x: (-x["score"], -len(x["criteres"]), x["_urgence"] if x["_urgence"] is not None else 10 ** 6,
                              x["reference"]))
    classement = [{"rang": i, **{c: v for c, v in x.items() if c != "_urgence"}} for i, x in enumerate(notes[:limite], 1)]
    return ResultatRegle(
        resultat={"date_reference": auj.isoformat(), "evalues": sum(1 for m in marches if m.reference),
                  "critiques": len(notes), "limite": limite, "seuil_ecart_pct": SEUIL_ECART_PCT, "classement": classement,
                  "ponderations": [{"code": c, "points": p} for c, p in POIDS.items()],
                  "a_valider": "Pondérations indicatives fixées par l'outil : à valider par l'AFI."},
        formule=FORMULE, entrees={"aujourdhui": auj.isoformat(), "limite": limite}, source=SOURCE, etiquette="Indicatif")


def libelles(code: str) -> dict:
    """Criterion label in the three UI languages (templates `libelles`: crit_<code>)."""
    from app.marches import gabarits
    return {c: gabarits.charger(f)["libelles"][f"crit_{code}"] for c, f in (("fr", "fr"), ("ar", "ar"), ("tn", "derja_ar"))}
