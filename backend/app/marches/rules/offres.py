"""Comparison of offers: arithmetic control, ranking by price, potentially abnormally low offers.

Pure function. NEVER eliminates, NEVER awards: the evaluation commission decides (Art. 63) and the buyer proposes
a rejection of an abnormally low offer only after written clarifications (Art. 65). Verified in the decree:
Art. 63 (calculation errors corrected by the commission, financial offers ranked in increasing order) and Art. 65
(no numeric threshold for an abnormally low offer).

The ranking only covers offers the commission declared compliant (`conforme is True`); without that decision there is
no ranking. The « abnormally low » reading (price below the mean of the OTHER priced offers by more than
`seuil_bas_pct`) is a tool benchmark [Indicatif], not a legal threshold.
"""
from app.marches.models import ResultatRegle, Source

TOLERANCE = 0.001  # one millime: amounts are in DT with 3 decimals
SEUIL_BAS_PCT = 20  # ponytail: benchmark of the tool (Art. 65 gives no number); AFI to validate
MIN_OFFRES_MOYENNE = 3  # the mean of the others needs at least 2 other priced offers
SOURCE = Source(texte="Comparatif des offres — calcul AFI-Pilot : aucune élimination, aucune attribution (décision de la commission)")


def _egal(a: float, b: float) -> bool:
    return abs(a - b) <= TOLERANCE + 1e-9


def controle_arithmetique(o: dict) -> dict:
    """Recomputes an offer: lines (quantity × unit price = amount), sum of the lines = total HT, HT × (1 + VAT) = TTC.
    Lines are taken as HT amounts (ponytail: no per-line VAT)."""
    erreurs, ht_calc, lignes = [], None, o.get("lignes") or []
    if lignes:
        total = 0.0
        for i, l in enumerate(lignes, 1):
            q, pu, m = l.get("quantite"), l.get("prix_unitaire"), l.get("montant")
            calc = round(q * pu, 3) if q is not None and pu is not None else None
            if calc is not None and m is not None and not _egal(calc, m):
                erreurs.append({"code": "ligne", "ligne": i, "designation": l.get("designation"),
                                "quantite": q, "prix_unitaire": pu, "attendu": calc, "lu": m})
            valeur = calc if calc is not None else m
            if valeur is None:
                erreurs.append({"code": "ligne_incomplete", "ligne": i, "designation": l.get("designation")})
            else:
                total += valeur
        if not any(e["code"] == "ligne_incomplete" for e in erreurs):
            ht_calc = round(total, 3)
            if o.get("montant_ht") is not None and not _egal(ht_calc, o["montant_ht"]):
                erreurs.append({"code": "total_ht", "attendu": ht_calc, "lu": o["montant_ht"]})
    ht_ref = ht_calc if ht_calc is not None else o.get("montant_ht")
    ttc_calc = round(ht_ref * (1 + o["tva_pct"] / 100), 3) if ht_ref is not None and o.get("tva_pct") is not None else None
    if ttc_calc is not None and o.get("montant_ttc") is not None and not _egal(ttc_calc, o["montant_ttc"]):
        erreurs.append({"code": "ttc", "attendu": ttc_calc, "lu": o["montant_ttc"], "tva_pct": o["tva_pct"]})
    return {"erreurs": erreurs, "ht_recalcule": ht_calc, "ttc_recalcule": ttc_calc}


def _choisir_base(offres: list[dict], base: str | None) -> str:
    if base:
        return base
    for b in ("ttc", "ht"):
        if all(o.get(f"montant_{b}") is not None for o in offres):
            return b
    raise ValueError("bases HT / TTC mélangées ou montants manquants : préciser la base de comparaison (ht ou ttc)")


def comparer_offres(offres: list[dict], base: str | None = None, seuil_bas_pct: float = SEUIL_BAS_PCT) -> ResultatRegle:
    """offres: dicts {soumissionnaire, ordre?, montant_ht?, tva_pct?, montant_ttc?, lignes?, conforme: bool | None}
    in deposit order. base: "ht" | "ttc" (default: TTC if every offer gives it, else HT)."""
    if not offres:
        raise ValueError("aucune offre à comparer")
    ordres = [o.get("ordre") or i for i, o in enumerate(offres, 1)]
    if len(set(ordres)) != len(ordres):
        raise ValueError("deux offres portent le même ordre de dépôt")
    if base not in (None, "ht", "ttc"):
        raise ValueError("base : ht ou ttc")
    if any(o.get(f"montant_{b}") is not None and o[f"montant_{b}"] < 0 for o in offres for b in ("ht", "ttc")):
        raise ValueError("montant négatif")
    base_demandee = base
    base = _choisir_base(offres, base)
    lues = []
    for ordre, o in sorted(zip(ordres, offres), key=lambda x: x[0]):
        ctl = controle_arithmetique(o)
        recalcule = ctl["ttc_recalcule"] if base == "ttc" else ctl["ht_recalcule"]
        declare = o.get(f"montant_{base}")
        retenu = declare if declare is not None and not ctl["erreurs"] else recalcule if recalcule is not None else declare
        lues.append({"ordre": ordre, "soumissionnaire": o.get("soumissionnaire") or f"Offre {ordre}",
                     "montant_declare": declare, "montant_recalcule": recalcule, "montant_retenu": retenu,
                     "erreurs_calcul": ctl["erreurs"], "conforme": o.get("conforme"), "rang": None, "egalite": False,
                     "ecart_moyenne_pct": None, "potentiellement_anormalement_basse": False})
    # ranking: only offers declared compliant by the commission, increasing price (deposit order inside a tie)
    classables = sorted((l for l in lues if l["conforme"] is True and l["montant_retenu"] is not None),
                        key=lambda l: (l["montant_retenu"], l["ordre"]))
    for i, l in enumerate(classables):
        prec = classables[i - 1] if i else None
        l["rang"] = prec["rang"] if prec and _egal(prec["montant_retenu"], l["montant_retenu"]) else i + 1
    for l in classables:
        l["egalite"] = sum(_egal(x["montant_retenu"], l["montant_retenu"]) for x in classables) > 1
    n_vrai = sum(l["conforme"] is True for l in lues)
    n_none = sum(l["conforme"] is None for l in lues)
    raison = (None if classables else "aucun_prix" if n_vrai else "decision_non_renseignee" if n_none else "aucune_offre_conforme")
    # potentially abnormally low: below the mean of the other priced offers (all offers, whatever their compliance)
    chiffrees = [l for l in lues if l["montant_retenu"] is not None]
    evaluable = len(chiffrees) >= MIN_OFFRES_MOYENNE
    if evaluable:
        for l in chiffrees:
            autres = [x["montant_retenu"] for x in chiffrees if x is not l]
            moy = sum(autres) / len(autres)
            if moy > 0:
                l["ecart_moyenne_pct"] = round((l["montant_retenu"] / moy - 1) * 100, 1)
                l["potentiellement_anormalement_basse"] = l["ecart_moyenne_pct"] <= -seuil_bas_pct
    moyenne = round(sum(l["montant_retenu"] for l in chiffrees) / len(chiffrees), 3) if chiffrees else None
    r = {"base": base, "base_deduite": base_demandee is None, "nombre": len(lues),
         "conformes": n_vrai, "non_conformes": sum(l["conforme"] is False for l in lues), "non_renseignees": n_none,
         "offres": lues, "classement_possible": bool(classables), "raison_sans_classement": raison,
         "classement": [l["ordre"] for l in classables],
         "moyenne_prix": moyenne, "seuil_bas_pct": seuil_bas_pct, "comparaison_moyenne_evaluable": evaluable,
         "anormalement_basses": [l["ordre"] for l in lues if l["potentiellement_anormalement_basse"]],
         "avec_erreur_calcul": [l["ordre"] for l in lues if l["erreurs_calcul"]],
         "mention": "la décision revient à la commission"}
    formule = (f"prix retenu = montant {base.upper()} (recalculé si erreur de calcul) ; classement croissant parmi les "
               f"offres déclarées conformes ; basse si prix ≤ moyenne des autres × (1 − {seuil_bas_pct:g} %)")
    return ResultatRegle(resultat=r, formule=formule, entrees={"offres": offres, "base": base_demandee,
                                                              "seuil_bas_pct": seuil_bas_pct},
                         source=SOURCE, etiquette="Indicatif")
